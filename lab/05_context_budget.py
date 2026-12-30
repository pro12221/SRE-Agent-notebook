#!/usr/bin/env python3
"""知识点 01.5 实验：上下文里放什么，差别有多大（Context Engineering）。

模拟一个逐台检查磁盘的排查 Agent：对 30 台宿主机各执行一次 df -h，每次的输出都留在 messages 里。
脚本用代码直接构造这 30 步的 messages，不真的跑工具循环；然后问模型一个事实：
host-01 的根分区使用率是多少？这个数字只出现在 host-01 那一条工具结果里。

三组实验，模型、max_tokens、问题全部相同，只改上下文里放的内容：
  实验 A  原始历史            30 段 df -h 原始输出按顺序留在 messages 里，host-01 排在第 1 个
  实验 B  结构化摘要          工具结果先进代码，代码只提取每台机器 / 和 /data 的使用率，压成一张 30 行的表
  实验 C  原始历史，关键事实在中间  数据和 A 完全相同，只把检查顺序换成 host-01 排在第 15 个

用法:
  python3 -I 05_context_budget.py             # 3 组实验各跑 REPEAT 次，默认共 9 次模型调用
  python3 -I 05_context_budget.py A B         # 只跑指定的组
  python3 -I 05_context_budget.py --offline   # 不调用模型，只打印将发送内容的摘要和代码算出的真值
  把下面 REPEAT 改成 1                        # 每组只跑 1 次，共 3 次调用

环境变量: LLM_BASE_URL、LLM_API_KEY 必填；LLM_MODEL 可选，默认 glm-5.4。key 不会打印。
每次请求 max_tokens 为 1500（思考 token 也算在里面，设小了正文会是空的）。
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections import Counter

MAX_TOKENS = 1500   # 单次请求的输出上限（思考 token 也算在里面）
REPEAT = 3          # 每组实验重复几次；改成 1 可以只跑 3 次快速看一遍
PRICE_IN, PRICE_OUT = 8, 28  # 元 / 百万 token，用来估算花费，按你的网关价格修改

_config = None


def config():
    """从环境变量读取网关地址、key 和模型名，只在第一次调用模型时读取。"""
    global _config
    if _config is None:
        base = os.environ.get("LLM_BASE_URL")
        key = os.environ.get("LLM_API_KEY")
        model = os.environ.get("LLM_MODEL", "glm-5.4")
        if not base or not key:
            sys.exit("请先设置环境变量 LLM_BASE_URL 和 LLM_API_KEY，配置方法见 lab/README.md")
        _config = (base.rstrip("/"), key, model)
    return _config


def call_model(messages):
    """发一次请求，返回 (回复文本, 结束原因, usage 字典)。"""
    base, key, model = config()
    body = {
        "model": model,
        "messages": messages,
        "max_tokens": MAX_TOKENS,
    }
    req = urllib.request.Request(
        base + "/chat/completions",
        data=json.dumps(body).encode(),  # dict 转 JSON 字节串
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:  # 发出请求
            data = json.loads(resp.read())                      # JSON 转 dict
    except urllib.error.HTTPError as e:
        # 出错时打印状态码和响应体；为保险起见把 key 替换掉（响应体里正常不会有它）
        detail = e.read().decode(errors="replace")[:200].replace(key, "***")
        return f"HTTP 错误 {e.code}: {detail}", "http_error", {}
    except urllib.error.URLError as e:
        return f"网络错误: {e.reason}", "network_error", {}

    choice = data["choices"][0]
    text = choice["message"].get("content") or ""   # 内容为 None 时用空串
    return text, choice.get("finish_reason"), data.get("usage", {})


# ---------- 数据：30 台宿主机各一段 df -h ----------
HOSTS = [f"host-{i:02d}" for i in range(1, 31)]

# 每台机器根分区（/）的使用率，下标 i 对应 HOSTS[i]。host-01 是 97，这是实验要问的事实。
# 故意让另外几台也在 90 以上（host-07 是 99），模型不能靠「挑最大的那个数」蒙对。
ROOT_USE = [97, 41, 55, 33, 62, 48, 99, 39, 70, 52,
            44, 58, 36, 66, 94, 47, 73, 31, 59, 85,
            38, 98, 61, 43, 77, 50, 34, 68, 56, 89]


def df_output(i):
    """生成第 i 台机器的 df -h 输出，共 10 行，只有 / 和 /data 两行的使用率随机器变化。"""
    root, data = ROOT_USE[i], (i * 7) % 45 + 25
    used, data_used = round(99 * root / 100), 492 * data // 100
    return "\n".join([
        "Filesystem               Size  Used Avail Use% Mounted on",
        "devtmpfs                   16G     0   16G   0% /dev",
        "tmpfs                      16G     0   16G   0% /dev/shm",
        "tmpfs                      16G  1.2G   15G   1% /run",
        "tmpfs                      16G     0   16G   0% /sys/fs/cgroup",
        f"/dev/vda2                  99G   {used}G  {99 - used:>3}G  {root}% /",
        f"/dev/vdb1                 492G  {data_used}G  {492 - data_used:>3}G  {data}% /data",
        "/dev/vdc1                 197G   45G  153G  23% /var/lib/libvirt/images",
        f"overlay                    99G   {used}G  {99 - used:>3}G  {root}% /var/lib/docker/overlay2/8f1c3e2a9d/merged",
        "tmpfs                      16G  4.0M   16G   1% /run/user/0",
    ])


def parse_df(text):
    """从一段 df -h 输出里取出「挂载点 → 使用率」。这就是「工具结果先进代码」的那一步：
    模型不需要读 10 行原文，只需要它关心的那几个数字。"""
    lines = text.splitlines()[1:]
    return {parts[5]: parts[4] for parts in (line.split() for line in lines) if len(parts) == 6}


# ---------- 三组实验共用的提示词 ----------
SYSTEM = (
    "你是 SRE 值班系统的排查助手。\n"
    "回答只包含一个 JSON 对象，第一个字符是 {，最后一个字符是 }，格式：\n"
    '{"host": "机器名", "root_use": "根分区的使用率，带 % 号"}\n'
    "只根据上下文里已有的检查结果回答，不要猜测。"
)
TASK = "【任务】逐台检查这 30 台宿主机的磁盘使用情况，每台机器调用一次 run_df。全部检查完后回答问题。"
QUESTION = "【问题】全部检查完毕。host-01 的根分区（挂载点 /）的使用率是多少？按系统消息规定的格式输出 JSON。"

TRUTH_HOST = HOSTS[0]
TRUTH_ROOT = parse_df(df_output(0))["/"]   # 代码算出的真值：97%


def raw_messages(order):
    """原始历史：每台机器两条消息（模型发出的调用请求、程序回传的 df 输出），全部留在 messages 里。"""
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": TASK}]
    for step, i in enumerate(order, 1):
        call_id = f"call_{step:02d}"
        messages.append({"role": "assistant", "content": None, "tool_calls": [{
            "id": call_id, "type": "function",
            "function": {"name": "run_df", "arguments": json.dumps({"host": HOSTS[i]})}}]})
        messages.append({"role": "tool", "tool_call_id": call_id, "content": df_output(i)})
    messages.append({"role": "user", "content": QUESTION})
    return messages


def summary_messages():
    """结构化摘要：工具结果先进代码，代码只提取每台机器 / 和 /data 的使用率，上下文里只放这张表。"""
    rows = ["host    /     /data"]
    for i in range(len(HOSTS)):
        use = parse_df(df_output(i))
        rows.append(f"{HOSTS[i]}  {use['/']:<5} {use['/data']}")
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": TASK},
        {"role": "user", "content": (
            "【检查结果】30 台机器已全部检查完毕。下面是代码从每台机器的 df -h 输出中提取的"
            "挂载点使用率，原始输出没有放进上下文。\n"
            "<disk_report>\n" + "\n".join(rows) + "\n</disk_report>\n\n" + QUESTION)},
    ]


ORDER_FIRST = list(range(len(HOSTS)))                                   # host-01 排在第 1 个
ORDER_MIDDLE = list(range(1, 15)) + [0] + list(range(15, len(HOSTS)))  # host-01 排在第 15 个

# ---------- 实验清单 ----------
EXPERIMENTS = {
    "A": ("实验 A：原始历史，host-01 排在第 1 个", raw_messages(ORDER_FIRST)),
    "B": ("实验 B：结构化摘要（代码提取使用率）", summary_messages()),
    "C": ("实验 C：原始历史，host-01 排在第 15 个", raw_messages(ORDER_MIDDLE)),
}


def describe(messages):
    """打印将发送内容的摘要：消息条数按角色统计、总字符数、其中工具结果的字符数。"""
    roles = Counter(m["role"] for m in messages)
    chars = sum(len(m["content"] or "") for m in messages)
    tool_chars = sum(len(m["content"]) for m in messages if m["role"] == "tool")
    print(f"[将发送] {len(messages)} 条消息 {dict(roles)}，共 {chars} 字符，其中工具结果 {tool_chars} 字符")


def judge(text, reason):
    """判断一次回答，返回 (结论, 说明)。结论取值：正确、错误、无法解析、正文为空。"""
    if not text.strip():
        return "正文为空", f"finish_reason={reason}"
    found = re.search(r"\{.*\}", text, re.S)   # 兼容被 ```json 代码块包着的输出
    try:
        obj = json.loads(found.group(0)) if found else None
    except ValueError:
        obj = None
    if not isinstance(obj, dict):
        return "无法解析", text[:80].replace("\n", " ")
    root = str(obj.get("root_use", "")).replace(" ", "").rstrip("%")
    if obj.get("host") == TRUTH_HOST and root == TRUTH_ROOT.rstrip("%"):
        return "正确", ""
    return "错误", (f"host={obj.get('host')!r} root_use={obj.get('root_use')!r}，"
                    f"应为 host={TRUTH_HOST!r} root_use={TRUTH_ROOT!r}")


TOTALS = {"calls": 0, "in": 0, "out": 0}
ROWS = []   # 汇总表：每次调用一行


if __name__ == "__main__":
    offline = "--offline" in sys.argv
    wanted = [arg for arg in sys.argv[1:] if not arg.startswith("-")]
    if any(arg not in EXPERIMENTS for arg in wanted):
        sys.exit("可用的组名：" + " ".join(EXPERIMENTS))
    groups = wanted or list(EXPERIMENTS)

    print(f"每组重复 {REPEAT} 次，max_tokens={MAX_TOKENS}，预计调用 {REPEAT * len(groups)} 次")
    print(f"代码算出的真值：{TRUTH_HOST} 的根分区使用率 {TRUTH_ROOT}（由 parse_df 从 df 输出里提取）")
    print("30 台机器根分区的使用率（代码提取）：")
    print(", ".join(f"{HOSTS[i]} {parse_df(df_output(i))['/']}" for i in ORDER_FIRST))
    print(f"问题：{QUESTION}")
    print("每台机器的工具结果都是 10 行 df -h 输出，host-01 的是：")
    print(df_output(0))

    for group in groups:
        title, messages = EXPERIMENTS[group]
        print("=" * 70)
        print(title)
        describe(messages)
        if group == "B":
            print("实验 B 放进上下文的那张表（最后一条 user 消息）：")
            print(messages[-1]["content"])
        if offline:
            print("（离线模式，不调用模型）")
            continue
        for i in range(REPEAT):
            text, reason, usage = call_model(messages)
            prompt_details = usage.get("prompt_tokens_details") or {}
            completion_details = usage.get("completion_tokens_details") or {}
            cached = prompt_details.get("cached_tokens", 0)
            reasoning = completion_details.get("reasoning_tokens", 0)
            verdict, detail = judge(text, reason)
            print(f"----- 第 {i + 1} 次回复 -----")
            print(text if text else "<空>")
            if reason == "length":
                print("（注意：finish_reason=length，回复因达到 max_tokens 被截断）")
            print(f"[判断] {verdict}" + (f"：{detail}" if detail else ""))
            print(f"[结束原因 {reason}] 输入 {usage.get('prompt_tokens')} token"
                  f"（其中缓存命中 {cached}），输出 {usage.get('completion_tokens')} token"
                  f"（其中思考 {reasoning}）")

            TOTALS["calls"] += 1
            TOTALS["in"] += usage.get("prompt_tokens", 0)
            TOTALS["out"] += usage.get("completion_tokens", 0)
            ROWS.append((group, i + 1, verdict, usage.get("prompt_tokens"),
                         cached, usage.get("completion_tokens"), reasoning))

    if not offline:
        print("=" * 70)
        print("汇总（判断由代码对照真值给出）")
        print(f"{'组':<4}{'次':<4}{'判断':<10}{'输入':<8}{'缓存命中':<10}{'输出':<8}{'思考'}")
        for row in ROWS:
            print(f"{row[0]:<4}{row[1]:<4}{row[2]:<10}{row[3]:<8}{row[4]:<10}{row[5]:<8}{row[6]}")
        cost = TOTALS["in"] * PRICE_IN / 1e6 + TOTALS["out"] * PRICE_OUT / 1e6
        print(f"共调用 {TOTALS['calls']} 次，输入 {TOTALS['in']} token，"
              f"输出 {TOTALS['out']} token，估算花费 {cost:.3f} 元")
