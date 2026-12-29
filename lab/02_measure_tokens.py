#!/usr/bin/env python3
"""测量一段文本占多少个输入 token。

用法:    python3 02_measure_tokens.py "要测量的文本"
环境变量: LLM_BASE_URL、LLM_API_KEY 必填；LLM_MODEL 可选，默认 glm-5.4。key 不会打印。
"""
import json
import os
import sys
import urllib.request


def load_config():
    """从环境变量读取网关地址、key 和模型名。"""
    base = os.environ.get("LLM_BASE_URL")
    key = os.environ.get("LLM_API_KEY")
    model = os.environ.get("LLM_MODEL", "glm-5.4")
    if not base or not key:
        sys.exit("请先设置环境变量 LLM_BASE_URL 和 LLM_API_KEY，配置方法见 lab/README.md")
    return base.rstrip("/"), key, model


def count_tokens(text):
    """发一次最小请求，返回 usage 里的 token 统计。"""
    base, key, model = load_config()
    body = {
        "model": model,
        "messages": [{"role": "user", "content": text}],
        "max_tokens": 16,  # 只关心输入 token，把输出限制到最小
    }
    req = urllib.request.Request(
        base + "/chat/completions",
        data=json.dumps(body).encode(),  # dict 转 JSON 字节串
        headers={
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=60) as resp:  # 发出请求
        data = json.loads(resp.read())  # JSON 转 dict
    return data["usage"]


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit('用法: python3 02_measure_tokens.py "要测量的文本"')
    text = sys.argv[1]
    prompt = count_tokens(text)["prompt_tokens"]
    print(f"字符数 {len(text)}  输入 token {prompt}  token/字符 {prompt / len(text):.2f}")
