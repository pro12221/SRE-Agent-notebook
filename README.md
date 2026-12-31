# SRE Agent Notebook

一名 SRE 学习 AI Agent 开发的笔记：知识地图、逐个知识点的讲义，以及可以直接运行的实验。

每一篇讲义都从真实的运维问题出发，先讲清楚机制，再用实验验证。实验数据来自真实调用，并注明模型和日期。

## 学习路径

| 模块 | 必学 | 进阶 | 选学 |
|---|---|---|---|
| 01 AI 基础认知 | LLM 大语言模型、Token 与上下文窗口、Prompt Engineering、Context Engineering、模型幻觉与能力边界 | 模型选择与成本控制 | — |
| 02 AI 高效使用 | AI 辅助问题分析 | AI 辅助编程、个人 Skills 建设 | AI 辅助技术学习、技术调研、文档编写 |
| 03 Agent 核心开发 | LLM API、Structured Output、Function Calling、Agent Loop | Planning 任务规划、Memory 记忆管理、MCP 工具接入 | — |
| 04 知识管理 | Markdown 知识库、Embedding、RAG 检索增强生成 | 文档切分与检索、知识更新与引用 | — |
| 05 Agent 工程化 | Workflow 工作流、状态管理、Human-in-the-loop、权限控制、Tracing 调用追踪 | Evaluation 效果评估 | 多 Agent 协作 |
| 06 SRE AI Agent | 告警分析、日志分析、故障诊断、运维知识助手 | 自动化巡检、变更评审、故障复盘 | — |

三点说明：

- **02 不单独排期。** 这一节的内容放到后面每个模块里边学边用。
- **「Workflow 与 Agent 的区分」提前到 03 开头先建立初步概念。** 它决定每个实验的形状，也是避免「一上来就做全自动 Agent」这种过度设计的关键，到 05 时再深入。
- **06 是项目，不是知识点。** 每个条目都是 01 到 05 的组合应用，其中告警分析和运维知识助手适合作为贯穿项目。

## 进度

- [x] 01.1 [LLM API 是一个无状态的「文本 → 文本」函数](docs/01-01-llm-api-stateless.md)
- [x] 01.2 [Token 与上下文窗口](docs/01-02-token-context-window.md)
- [x] 01.3 [模型幻觉与能力边界](docs/01-03-hallucination-boundaries.md)
- [x] 01.4 [Prompt Engineering](docs/01-04-prompt-engineering.md)
- [x] 01.5 [Context Engineering](docs/01-05-context-engineering.md)
- [x] 01.6 [模型选择与成本控制](docs/01-06-model-selection-cost.md)（讲义已完成；实测数字待补，原因见讲义第 4 节）
- [ ] 02 AI 高效使用
- [ ] 03 Agent 核心开发
- [ ] 04 知识管理
- [ ] 05 Agent 工程化
- [ ] 06 SRE AI Agent

## 参考资料

- [三种主流模型 API 的返回格式](docs/ref-01-model-api-response-formats.md)：OpenAI、Anthropic、Gemini 的返回结构、工具调用、流式和出错格式，附对照表。

## 目录结构

```
docs/   讲义（每个知识点一篇）和参考资料（ref- 开头）
lab/    实验脚本，只依赖 Python 标准库
```

## 运行实验

需要 Python 3.8 以上版本，不需要安装第三方包。脚本通过环境变量读取模型网关地址和 key，配置方法见 [lab/README.md](lab/README.md)。

## 写作约定

每篇讲义的结构固定为：工程问题、核心机制、运维类比、最小实验、异常场景、验证题、资料来源。

内容按可靠性标注：

- 【事实】来自官方文档或原始论文，或者经过实验验证。
- 【推导】由事实推出。
- 【经验】工程实践，不是定论。
- 【推测】没有经过实测。

验证题的参考答案折叠在题目下方，先自己做，再展开。
