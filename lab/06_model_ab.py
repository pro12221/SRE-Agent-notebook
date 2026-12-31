#!/usr/bin/env python3
"""知识点 01.6 实验：模型选择与成本控制（Model Selection & Cost Control）。

同一个告警分析任务（13 条告警、6 个问题），用三种配置各跑几次，由代码对照真值自动判分，
每次记录 usage 各字段和耗时。三组的提示词和告警样本完全相同，只改模型或思考开关：
  实验 A  强模型（LLM_MODEL，默认 glm-5.4），默认设置，思考开
  实验 B  弱模型（LLM_MODEL_WEAK，默认 glm-5.3-flash），默认设置
          2026-12-31 从网关模型列表里挑的：候选依次为 glm-5.3-flash、deepseek-v4.1-flash-1214、
          qwen3.8-flash，第 1 个就正常返回 content 和 usage，所以没有试后两个。它的价格未知，
          脚本不替它算费用，只按 token 数和正确率对比
  实验 C  强模型，请求体加 thinking: {"type": "disabled"} 关闭思考；网关返回 4xx 时跳过本组
          2026-12-31 实测网关接受该参数（HTTP 200）

用法:
  python3 -I 06_model_ab.py             # 3 组实验各跑 REPEAT 次，默认共 9 次模型调用
  python3 -I 06_model_ab.py A B         # 只跑指定的组
  python3 -I 06_model_ab.py --offline   # 不调用模型，只打印提示词和代码算出的真值
  把下面 REPEAT 改成 1                        # 每组只跑 1 次，共 3 次调用

环境变量: LLM_BASE_URL、LLM_API_KEY 必填；LLM_MODEL、LLM_MODEL_WEAK 可选。key 不会打印。
每次请求 max_tokens 为 1500（思考 token 也算在里面，设小了正文会是空的）。
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections import Counter

MAX_TOKENS = 1500   # 单次请求的输出上限（思考 token 也算在里面）
REPEAT = 3          # 每组实验重复几次；改成 1 可以只跑 3 次快速看一遍
# 元 / 百万 token：(输入, 缓存读取, 输出)。价格表里没有的模型不计算费用，显示「价格未知」。
# 换模型时按官方价格页修改。
PRICES = {"glm-5.4": (8, 2, 28)}

_config = None


def config():
    """从环境变量读取网关地址、key 和两个模型名，只在第一次调用模型时读取。"""
    global _config
    if _config is None:
        base = os.environ.get("LLM_BASE_URL")
        key = os.environ.get("LLM_API_KEY")
        if not base or not key:
            sys.exit("请先设置环境变量 LLM_BASE_URL 和 LLM_API_KEY，配置方法见 lab/README.md")
        _config = (base.rstrip("/"), key,
                   os.environ.get("LLM_MODEL", "glm-5.4"),
                   os.environ.get("LLM_MODEL_WEAK", "glm-5.3-flash"))
    return _config


def call_model(messages, model, thinking_off=False):
    """发一次请求，返回 (回复文本, 结束原因, usage 字典, 耗时秒数)。"""
    base, key, _, _ = config()
    body = {"model": model, "messages": messages, "max_tokens": MAX_TOKENS}
    if thinking_off:
        body["thinking"] = {"type": "disabled"}
    req = urllib.request.Request(
        base + "/chat/completions",
        data=json.dumps(body).encode(),  # dict 转 JSON 字节串
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
        },
    )
    start = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:  # 发出请求
            data = json.loads(resp.read())                      # JSON 转 dict
    except urllib.error.HTTPError as e:
        # 出错时带上状态码和响应体；为保险起见把 key 替换掉（响应体里正常不会有它）
        detail = e.read().decode(errors="replace")[:200].replace(key, "***")
        return f"HTTP 错误 {e.code}: {detail}", f"http_{e.code}", {}, time.monotonic() - start
    except urllib.error.URLError as e:
        return f"网络错误: {e.reason}", "network_error", {}, time.monotonic() - start

    choice = data["choices"][0]
    text = choice["message"].get("content") or ""   # 内容为 None 时用空串
    return text, choice.get("finish_reason"), data.get("usage", {}), time.monotonic() - start


# ---------- 数据：13 条告警，来自 4 台机器 ----------
# 三台机器的告警交错出现，要数对条数必须把 13 行全部看完。
# 数据故意不留并列：告警最多的是 10.0.3.31（5 条），critical 最多的是 10.0.2.17（3 条），
# 两者不是同一台，模型不能靠「挑出现最多的那台」同时答对两题。
ALERTS = [
    {"alertname": "NodeFilesystemAlmostFull", "instance": "10.0.3.31", "severity": "warning", "mountpoint": "/"},
    {"alertname": "KafkaConsumerLag", "instance": "10.0.3.32", "severity": "critical", "group": "order-svc"},
    {"alertname": "Nginx5xxRateHigh", "instance": "10.0.2.17", "severity": "critical"},
    {"alertname": "NodeFilesystemAlmostFull", "instance": "10.0.3.31", "severity": "warning", "mountpoint": "/data"},
    {"alertname": "NodeLoad5High", "instance": "10.0.2.17", "severity": "warning"},
    {"alertname": "KafkaUnderReplicatedPartitions", "instance": "10.0.3.32", "severity": "warning"},
    {"alertname": "NodeFilesystemAlmostFull", "instance": "10.0.3.31", "severity": "critical", "mountpoint": "/var"},
    {"alertname": "Nginx5xxRateHigh", "instance": "10.0.2.17", "severity": "critical"},
    {"alertname": "KafkaConsumerLag", "instance": "10.0.3.32", "severity": "warning", "group": "pay-svc"},
    {"alertname": "NodeLoad5High", "instance": "10.0.3.31", "severity": "info"},
    {"alertname": "MySQLReplicationLag", "instance": "10.0.2.18", "severity": "critical"},
    {"alertname": "NodeFilesystemAlmostFull", "instance": "10.0.2.17", "severity": "critical", "mountpoint": "/data"},
    {"alertname": "NodeLoad5High", "instance": "10.0.3.31", "severity": "warning"},
]

# 6 个问题的字段名，顺序就是判分顺序
FIELDS = ("total", "hosts", "top_host", "top_host_count", "critical_count", "urgent_host")


def truth(alerts):
    """用代码算出 6 个问题的真值。"""
    per_host = Counter(a["instance"] for a in alerts)
    critical = Counter(a["instance"] for a in alerts if a["severity"] == "critical")
    return {
        "total": len(alerts),
        "hosts": len(per_host),
        "top_host": per_host.most_common(1)[0][0],
        "top_host_count": per_host.most_common(1)[0][1],
        "critical_count": sum(critical.values()),
        "urgent_host": critical.most_common(1)[0][0],
    }


TRUTH = truth(ALERTS)


# ---------- 三组实验共用的提示词 ----------
SYSTEM = (
    "你是 SRE 值班系统的告警分析助手。根据用户消息里的告警列表回答问题。\n"
    "回答只包含一个 JSON 对象，第一个字符是 {，最后一个字符是 }，不要解释，不要用 Markdown 代码块。字段：\n"
    '{"total": 告警总条数, "hosts": 出现告警的机器台数（按 instance 去重）, '
    '"top_host": "告警条数最多的机器 IP", "top_host_count": 这台机器的告警条数, '
    '"critical_count": severity 为 critical 的告警条数, '
    '"urgent_host": "severity 为 critical 的告警条数最多的机器 IP"}\n'
    "数值字段填整数，不带单位。只根据告警列表回答。"
)


def messages():
    """system 放规则和输出格式（每次相同），user 放本次的告警数据。"""
    lines = "\n".join(json.dumps(a, ensure_ascii=False) for a in ALERTS)
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": "【告警列表】每行一条：\n<alerts>\n" + lines
                                    + "\n</alerts>\n【问题】按系统消息规定的格式输出 JSON。"},
    ]


# 组名 → (说明, 用强模型还是弱模型, 是否关闭思考)
GROUPS = {
    "A": ("实验 A：强模型，默认设置（思考开）", "strong", False),
    "B": ("实验 B：弱模型，默认设置", "weak", False),
    "C": ("实验 C：强模型，关闭思考", "strong", True),
}


def judge(text, reason):
    """判断一次回答，返回 (答对的题数, 答错的字段列表, 说明)。
    正文为空或格式不对时按全错处理，不抛异常；数值字段允许模型写成字符串（"13"）。"""
    if not text.strip():
        return 0, list(FIELDS), f"正文为空（finish_reason={reason}）"
    found = re.search(r"\{.*\}", text, re.S)   # 兼容被 ```json 代码块包着的输出
    try:
        obj = json.loads(found.group(0)) if found else None
    except ValueError:
        obj = None
    if not isinstance(obj, dict):
        return 0, list(FIELDS), "无法解析为 JSON，原始回答：" + text[:100].replace("\n", " ")
    wrong = [f for f in FIELDS if str(obj.get(f)).strip() != str(TRUTH[f])]
    detail = "，".join(f"{f}={obj.get(f)!r}（应为 {TRUTH[f]!r}）" for f in wrong)
    return len(FIELDS) - len(wrong), wrong, detail


def cost(model, usage):
    """一次调用的费用（元）：命中的输入 token 按缓存价，其余输入按输入价，输出按输出价。
    价格表里没有的模型返回 None。"""
    price = PRICES.get(model)
    if price is None:
        return None
    cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
    return ((usage["prompt_tokens"] - cached) * price[0] + cached * price[1]
            + usage["completion_tokens"] * price[2]) / 1e6


def main():
    args = sys.argv[1:]
    offline = "--offline" in args
    wanted = [arg for arg in args if not arg.startswith("-")]
    if any(arg not in GROUPS for arg in wanted):
        sys.exit("可用的组名：" + " ".join(GROUPS))
    groups = wanted or list(GROUPS)
    msgs = messages()

    print(f"每组重复 {REPEAT} 次，max_tokens={MAX_TOKENS}，预计调用 {REPEAT * len(groups)} 次")
    print("强模型取 LLM_MODEL（默认 glm-5.4），弱模型取 LLM_MODEL_WEAK（默认 glm-5.3-flash）")
    print("三组共用的提示词：")
    print("[system] " + SYSTEM)
    print("[user]")
    print(msgs[1]["content"])
    print("代码算出的真值（truth 函数从 ALERTS 统计）：" + json.dumps(TRUTH, ensure_ascii=False))
    per_host = Counter(a["instance"] for a in ALERTS)
    crit_host = Counter(a["instance"] for a in ALERTS if a["severity"] == "critical")
    print("每台机器的告警条数：" + "，".join(f"{h} {n}" for h, n in per_host.most_common()))
    print("每台机器的 critical 条数：" + "，".join(f"{h} {n}" for h, n in crit_host.most_common()))

    rows = []   # 汇总表：每次调用一行
    for group in groups:
        title, which, thinking_off = GROUPS[group]
        print("=" * 70)
        print(title)
        if offline:
            print("（离线模式，不调用模型）")
            continue
        model = config()[2 if which == "strong" else 3]
        print(f"模型 {model}" + ("，请求体带 thinking 参数关闭思考" if thinking_off else ""))
        for i in range(REPEAT):
            text, reason, usage, elapsed = call_model(msgs, model, thinking_off)
            if reason == "network_error" or (reason or "").startswith("http_"):
                if group == "C" and reason.startswith("http_4"):
                    print(f"网关不接受 thinking 参数（{text}），跳过实验 C")
                    break
                sys.exit(text)   # 传输错误向上传播：打印原因并以非零状态退出
            cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
            reasoning = (usage.get("completion_tokens_details") or {}).get("reasoning_tokens", 0)
            correct, wrong, detail = judge(text, reason)
            print(f"----- 第 {i + 1} 次回复 -----")
            print(text if text else "<空>")
            if reason == "length":
                print("（注意：finish_reason=length，回复因达到 max_tokens 被截断）")
            print(f"[判断] 答对 {correct}/{len(FIELDS)}" + (f"；答错：{detail}" if wrong else ""))
            print(f"[结束原因 {reason}] 耗时 {elapsed:.1f} 秒，输入 {usage.get('prompt_tokens')} token"
                  f"（其中缓存命中 {cached}），输出 {usage.get('completion_tokens')} token"
                  f"（其中思考 {reasoning}）")
            rows.append((group, i + 1, correct, usage.get("prompt_tokens"), cached,
                         usage.get("completion_tokens"), reasoning, elapsed, cost(model, usage)))

    if not offline:
        print("=" * 70)
        print("汇总（判断由代码对照真值给出）")
        print(f"{'组':<4}{'次':<4}{'答对':<7}{'输入':<8}{'缓存命中':<10}{'输出':<8}{'思考':<8}{'耗时(秒)'}")
        for r in rows:
            print(f"{r[0]:<4}{r[1]:<4}{str(r[2]) + '/' + str(len(FIELDS)):<7}{r[3]:<8}{r[4]:<10}{r[5]:<8}{r[6]:<8}{r[7]:.1f}")
        print("每组平均（费用含缓存折扣，价格表里没有的模型显示「价格未知」）：")
        for group in groups:
            rs = [r for r in rows if r[0] == group]
            if not rs:
                continue
            n = len(rs)
            in_tok, cached, out_tok, reasoning, secs = (sum(r[k] for r in rs) / n for k in (3, 4, 5, 6, 7))
            costs = [r[8] for r in rs]
            price_text = f"{sum(costs) / n:.4f} 元" if costs[0] is not None else "价格未知"
            print(f"  {group}  {GROUPS[group][0]}：{n} 次共答对 {sum(r[2] for r in rs)}/{n * len(FIELDS)} 题；"
                  f"平均输入 {in_tok:.0f} token（缓存命中 {cached:.0f}），"
                  f"平均输出 {out_tok:.0f} token（其中思考 {reasoning:.0f}），"
                  f"平均耗时 {secs:.1f} 秒，平均单次费用 {price_text}")


if __name__ == "__main__":
    main()
