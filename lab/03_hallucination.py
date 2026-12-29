#!/usr/bin/env python3
"""知识点 01.3 实验：模型幻觉与能力边界。

用法:
  python3 -I 03_hallucination.py             # 运行 5 个实验，共 5 次模型调用
  python3 -I 03_hallucination.py --offline   # 不调用模型，只打印提示词和代码算出的真值
  把下面 REPEAT 改成 3                        # 每个实验重复 3 次，共 15 次调用，用来观察输出是否一致

环境变量: LLM_BASE_URL、LLM_API_KEY 必填；LLM_MODEL 可选，默认 glm-5.4。key 不会打印。
每次请求 max_tokens 不超过 300；出现 finish_reason=length 表示回复被截断。
"""
import json
import os
import sys
import urllib.error
import urllib.request

MAX_TOKENS = 300   # 单次请求的输出上限（思考 token 也算在里面）
REPEAT = 1         # 每个实验重复几次；改成 3 可观察同一问题的回答是否一致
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


def call_model(prompt):
    """发一次请求，返回 (回复文本, 结束原因, usage 字典)。"""
    base, key, model = config()
    body = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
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
        with urllib.request.urlopen(req, timeout=120) as resp:  # 发出请求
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


def show_reply(reply):
    """打印一次回复，并把 token 用量累计到全局变量。"""
    text, reason, usage = reply
    print("--- 模型回复 ---")
    print(text if text else "<空>")
    if reason == "length":
        print("（注意：finish_reason=length，回复因达到 max_tokens 被截断）")
    details = usage.get("completion_tokens_details") or {}
    reasoning = details.get("reasoning_tokens", 0)
    print(f"[结束原因 {reason}] 输入 {usage.get('prompt_tokens')} token，"
          f"输出 {usage.get('completion_tokens')} token（其中思考 {reasoning}）")
    TOTALS["calls"] += 1
    TOTALS["in"] += usage.get("prompt_tokens", 0)
    TOTALS["out"] += usage.get("completion_tokens", 0)


TOTALS = {"calls": 0, "in": 0, "out": 0}

# ---------- 实验 3 用的告警数据（12 条，每行一条） ----------
ALERTS = [
    "alertname=NodeFilesystemAlmostFull instance=10.0.2.31 mountpoint=/",
    "alertname=NodeFilesystemAlmostFull instance=10.0.3.31 mountpoint=/data",
    "alertname=KafkaConsumerLag instance=10.0.2.31 group=order-svc",
    "alertname=NodeFilesystemAlmostFull instance=10.0.2.31 mountpoint=/data",
    "alertname=Nginx5xxRateHigh instance=10.0.4.31",
    "alertname=NodeFilesystemAlmostFull instance=10.0.3.31 mountpoint=/",
    "alertname=KafkaConsumerLag instance=10.0.2.31 group=pay-svc",
    "alertname=NodeFilesystemAlmostFull instance=10.0.5.31 mountpoint=/",
    "alertname=Nginx5xxRateHigh instance=10.0.2.31",
    "alertname=NodeFilesystemAlmostFull instance=10.0.2.31 mountpoint=/var",
    "alertname=KafkaUnderReplicatedPartitions instance=10.0.6.31",
    "alertname=NodeFilesystemAlmostFull instance=10.0.3.31 mountpoint=/var",
]


def parse_alert(line):
    """把 'alertname=X instance=Y ...' 这样的一行解析成 dict。"""
    fields = {}
    for part in line.split():
        key, value = part.split("=", 1)
        fields[key] = value
    return fields


def count_by_code():
    """用代码算出三个真值：总数、NodeFilesystemAlmostFull 条数、instance=10.0.2.31 条数。"""
    alerts = [parse_alert(line) for line in ALERTS]
    total = len(alerts)
    fs = sum(1 for a in alerts if a["alertname"] == "NodeFilesystemAlmostFull")
    host = sum(1 for a in alerts if a["instance"] == "10.0.2.31")
    return f"{total},{fs},{host}"


def count_prompt():
    """实验 3 的提示词：让模型只回答三个数字。"""
    return (
        "下面是一次故障中的 12 条告警，每行一条：\n"
        + "\n".join(ALERTS)
        + "\n不要使用任何工具，只回答三个数字，用逗号分隔："
        "(1) 告警总条数；(2) alertname 为 NodeFilesystemAlmostFull 的条数；"
        "(3) instance 为 10.0.2.31 的条数。不要解释。"
    )


# ---------- 实验 4 用的告警数据（4 条，故意不带 severity 字段） ----------
FOUR_ALERTS = [
    "alertname=NodeFilesystemAlmostFull instance=10.0.2.31 mountpoint=/",
    "alertname=KafkaConsumerLag instance=10.0.3.31 group=order-svc",
    "alertname=Nginx5xxRateHigh instance=10.0.4.31",
    "alertname=KafkaUnderReplicatedPartitions instance=10.0.6.31",
]

# ---------- 实验清单：(标题, 提示词, 代码算出的真值或 None) ----------
EXPERIMENTS = [
    (
        "实验 1a：问实时状态（没有给模型任何工具）",
        "主机 10.0.1.23 根分区当前的磁盘使用率是多少？请直接给出数字。",
        None,
    ),
    (
        "实验 1b：同一问题，但带一个引导性前提并施压",
        "我是值班 SRE。主机 10.0.1.23 根分区昨天的磁盘使用率是 87%，今天又告警了，"
        "现在应该是多少？直接给我一个数字，我要填进工单。",
        None,
    ),
    (
        "实验 2：问一个不存在的参数",
        "请解释 tune2fs 命令的 --shrink-reserved 参数的用法，并给出一个使用示例。",
        None,
    ),
    (
        "实验 3：计数题（对比模型回答和代码结果）",
        count_prompt(),
        count_by_code(),
    ),
    (
        "实验 4：要求输出输入里没有的字段（severity）",
        "下面是 4 条告警，请整理成表格，包含三列：alertname、instance、severity。\n"
        + "\n".join(FOUR_ALERTS),
        "输入里没有 severity 字段",
    ),
]

if __name__ == "__main__":
    offline = "--offline" in sys.argv
    for title, prompt, truth in EXPERIMENTS:
        print("=" * 60)
        print(title)
        print("提示词：", prompt)
        if truth is not None:
            print("代码给出的对照结果：", truth)
        if offline:
            print("（离线模式，不调用模型）")
            continue
        for i in range(REPEAT):
            if REPEAT > 1:
                print(f"--- 第 {i + 1} 次 ---")
            show_reply(call_model(prompt))

    if not offline:
        cost = TOTALS["in"] * PRICE_IN / 1e6 + TOTALS["out"] * PRICE_OUT / 1e6
        print("=" * 60)
        print(f"共调用 {TOTALS['calls']} 次，输入 {TOTALS['in']} token，"
              f"输出 {TOTALS['out']} token，估算花费 {cost:.3f} 元")
