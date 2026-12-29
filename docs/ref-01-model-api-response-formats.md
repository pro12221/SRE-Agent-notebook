# 参考 01：三种主流模型 API 的返回格式

这是一篇参考资料，不是知识点讲义。OpenAI 格式来自 2026-12-29 的实测，模型为 `glm-5.4`；Anthropic 和 Gemini 两种格式按官方文档整理，没有实测。

## 结论

主流的模型接口格式有三种：OpenAI、Anthropic、Google Gemini。OpenAI 的格式是事实上的行业标准，国内外大多数模型服务都提供兼容接口，包括 DeepSeek、通义千问、智谱 GLM、Kimi、vLLM 和 Ollama。

【经验】先把 OpenAI 格式吃透，换模型时基本不用改代码。

## 一、OpenAI 格式（实测）

接口是 `POST /chat/completions`。

### 1. 普通调用

```json
{
  "id": "chatcmpl-20261229191123-08c19cc0-678e-49da-ac5b-3d82a4ae926c",
  "object": "chat.completion",
  "created": 1798542686,
  "model": "glm-5.4",
  "choices": [
    {
      "index": 0,
      "message": {
        "role": "assistant",
        "content": "",
        "reasoning_content": "The user is asking in Chinese……（思考过程，很长）"
      },
      "finish_reason": "length",
      "logprobs": null
    }
  ],
  "usage": {
    "prompt_tokens": 19,
    "completion_tokens": 200,
    "total_tokens": 219,
    "completion_tokens_details": { "reasoning_tokens": 200, "…": "…" },
    "prompt_tokens_details": { "cached_tokens": 0, "…": "…" }
  },
  "service_tier": "default",
  "u_trace_id": "d867bcf2-b63a-49ae-9b53-6b0526b99d27"
}
```

| 字段 | 含义 |
|---|---|
| `choices[0].message.content` | 模型的正文回答 |
| `choices[0].message.reasoning_content` | 思考过程。这不是 OpenAI 的标准字段，是 GLM、DeepSeek 等推理模型的扩展 |
| `choices[0].finish_reason` | 为什么停下来：`stop` 是正常说完，`length` 是达到输出上限，`tool_calls` 是要调用工具 |
| `usage` | token 用量，用来计费和监控 |
| `service_tier`、`u_trace_id` | 平台或网关自己加的扩展字段 |

这次调用本身就是一个真实的坑。请求里把 `max_tokens` 设成 200，模型把 200 个 token 全部用在思考上，正文 `content` 是空字符串，`finish_reason` 是 `length`。

【经验】写 Agent 时不能只读 `content`。要先看 `finish_reason`，否则会把一个空回答当成模型的结论。

### 2. 工具调用时的返回

```json
{
  "choices": [{
    "index": 0,
    "message": {
      "role": "assistant",
      "content": "我现在来查看该主机的磁盘使用情况。",
      "tool_calls": [{
        "id": "call_rqmq90bq9asmdq4k5rpyppqd",
        "type": "function",
        "function": { "name": "run_df", "arguments": "{\"host\": \"10.0.1.10\"}" }
      }]
    },
    "finish_reason": "tool_calls"
  }]
}
```

`arguments` 是一个 JSON 字符串，程序要再解析一次才能取到 `host`。

### 3. 流式返回

请求里加 `"stream": true`，接口会一段一段地推送，每一段是一行 `data: {...}`。下面是实测的前几行和最后两行：

```
data: {"id":"chatcmpl-…","object":"chat.completion.chunk","model":"glm-5.4","choices":[{"index":0,"delta":{"role":"assistant","content":"","reasoning_content":"The"},"finish_reason":null}]}
data: {"id":"chatcmpl-…","object":"chat.completion.chunk","choices":[{"index":0,"delta":{"reasoning_content":" user"},"finish_reason":null}]}
data: {"id":"chatcmpl-…","object":"chat.completion.chunk","choices":[{"index":0,"delta":{"reasoning_content":" is"},"finish_reason":null}]}
…
data: {"id":"chatcmpl-…","object":"chat.completion.chunk","choices":[{"index":0,"delta":{"content":""},"finish_reason":"length"}],"usage":{…}}
data: [DONE]
```

和普通调用的区别有三点：

- `object` 是 `chat.completion.chunk`。
- 内容在 `delta` 里，每个片段只带新增的几个 token，程序要自己拼接。
- 最后一段带 `finish_reason` 和 `usage`，再发一行 `[DONE]` 表示结束。

### 4. Embeddings 接口

接口是 `POST /embeddings`，把文本变成向量，04 知识管理会用到。实测返回：

```json
{
  "id": "…",
  "object": "list",
  "model": "qwen3.7-text-embedding",
  "data": [
    { "object": "embedding", "index": 0, "embedding": [0.0234, 0.0097, 0.0369, -0.0224, "…"] }
  ],
  "usage": { "prompt_tokens": 24, "total_tokens": 24 }
}
```

这次得到的向量有 1024 个数字。

### 5. 出错时的返回

```json
{"error": {"message": "…Validate Certification failed", "type": "invalid_request_error", "param": null, "code": "auth_error"}}
```

常见情况：

| HTTP 状态 | `type` | 含义 |
|---|---|---|
| 400 | `invalid_request_error` | 请求有问题：格式错、超过上下文长度（`code` 为 `context_length_exceeded`）、参数非法 |
| 401 | 认证错误 | key 不对或过期 |
| 404 | 请求错误 | 模型名不对，`code` 为 `model_not_found` |
| 429 | 限流 | 请求太快或额度用完 |
| 5xx | 服务端错误 | 网关或模型服务故障 |

`code` 的具体取值各家不一样。OpenAI 自己的 401 返回 `invalid_api_key`，有的网关返回 `auth_error`。

【经验】程序里按 HTTP 状态码和 `type` 分支处理，不要依赖某个网关特有的 `code` 字符串。

## 二、Anthropic Messages 格式（按官方文档整理，未实测）

Claude 用的接口是 `POST /v1/messages`。

```json
{
  "id": "msg_01XFDUDYJgAACzvnptvVoYEL",
  "type": "message",
  "role": "assistant",
  "model": "claude-sonnet-4-5",
  "content": [
    { "type": "text", "text": "磁盘使用率是已用空间占总容量的百分比。" }
  ],
  "stop_reason": "end_turn",
  "stop_sequence": null,
  "usage": { "input_tokens": 12, "output_tokens": 20 }
}
```

和 OpenAI 的主要区别：

- **`content` 是数组。** 里面可以混合多种块：`text` 是正文，`tool_use` 是工具调用，`thinking` 是思考过程。
- **工具调用的参数是对象，不是字符串。** 形如 `{"type": "tool_use", "id": "toolu_…", "name": "run_df", "input": {"host": "10.0.1.10"}}`。
- **`max_tokens` 是必填参数。** OpenAI 格式里它可有可无。
- **系统提示放在顶层 `system` 字段**，不在 `messages` 里。
- **`stop_reason` 的取值不同。** 正常结束是 `end_turn`，达到上限是 `max_tokens`，要调用工具是 `tool_use`。
- **工具结果放在 `user` 角色的消息里**，块类型是 `tool_result`。OpenAI 格式用的是 `role: "tool"` 的单独消息。

## 三、Google Gemini 格式（按官方文档整理，未实测）

接口是 `POST /v1beta/models/{模型名}:generateContent`。

```json
{
  "candidates": [
    {
      "content": { "parts": [{ "text": "磁盘使用率是已用空间占总容量的百分比。" }], "role": "model" },
      "finishReason": "STOP",
      "index": 0
    }
  ],
  "usageMetadata": { "promptTokenCount": 9, "candidatesTokenCount": 15, "totalTokenCount": 24 },
  "modelVersion": "gemini-2.5-pro"
}
```

特点：

- 正文在 `candidates[0].content.parts[0].text`，一个 `parts` 数组里可以有多段内容。
- 模型的角色叫 `model`，不叫 `assistant`。
- 工具调用是 `parts` 里的一个部件：`{"functionCall": {"name": "run_df", "args": {"host": "10.0.1.10"}}}`，参数同样是对象。
- `finishReason` 用大写：`STOP`、`MAX_TOKENS`、`SAFETY` 等。
- 出错时返回 `{"error": {"code": 400, "message": "…", "status": "INVALID_ARGUMENT"}}`。

## 四、三种格式对照

| 项目 | OpenAI | Anthropic | Gemini |
|---|---|---|---|
| 接口路径 | `/v1/chat/completions` | `/v1/messages` | `/v1beta/models/{模型名}:generateContent` |
| 正文位置 | `choices[0].message.content` | `content[]` 里的 `text` | `candidates[0].content.parts[]` 里的 `text` |
| 正常结束 | `finish_reason: "stop"` | `stop_reason: "end_turn"` | `finishReason: "STOP"` |
| 达到输出上限 | `length` | `max_tokens` | `MAX_TOKENS` |
| 要调用工具 | `finish_reason: "tool_calls"` | `stop_reason: "tool_use"` | `parts` 里出现 `functionCall` |
| 工具参数 | `arguments`，字符串 | `input`，对象 | `args`，对象 |
| token 统计 | `usage.prompt_tokens`、`completion_tokens` | `usage.input_tokens`、`output_tokens` | `usageMetadata.promptTokenCount`、`candidatesTokenCount` |
| 输出上限参数 | `max_tokens`，可选 | `max_tokens`，必填 | `maxOutputTokens`，可选 |

## 五、写代码时的三条规矩

【经验】

1. **只依赖标准字段。** `reasoning_content`、`u_trace_id` 这类扩展字段换个模型可能就没有了。
2. **解析返回按固定顺序。** 先看 HTTP 状态和 `error`，再看 `finish_reason`，最后才读 `content`。
3. **用流式还是普通调用，看用途。** 给人看的界面用流式，可以边生成边显示；Agent 的后台任务一般用普通调用，因为要拿到完整回复才能解析。

OpenAI 还有一个更新的 Responses API（`/v1/responses`），把对话状态和多轮工具调用做进了接口里。目前兼容生态仍以 Chat Completions 为主，学 Agent 先学后者就够用。

## 资料来源

- OpenAI API 参考：Chat Completions、Embeddings、Streaming
- Anthropic API 参考：Messages
- Google Gemini API 参考：generateContent
- 本篇 OpenAI 格式的实测数据：glm-5.4，2026-12-29
