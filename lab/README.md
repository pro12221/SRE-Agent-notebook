# 实验环境

脚本只依赖 Python 标准库，兼容任何 OpenAI 风格的 `/chat/completions` 接口。

## 配置

通过三个环境变量配置，脚本不会打印 key：

```bash
# 网关地址，包含版本路径
export LLM_BASE_URL="https://<网关地址>/v1"

# 用 read -s 输入 key，不会进入 shell 历史（zsh 语法）
read -s 'LLM_API_KEY?key: '; echo; export LLM_API_KEY

# 模型名，可以不设，默认 glm-5.4
export LLM_MODEL="glm-5.4"
```

key 只放在本机的环境变量或私密配置文件里，不要写进任何会提交的文件，也不要贴进聊天记录。

## 脚本

| 脚本 | 对应讲义 | 作用 |
|---|---|---|
| `02_measure_tokens.py` | 01.2 | 测量一段文本占多少个输入 token |
| `03_hallucination.py` | 01.3 | 用 5 个容易出问题的问法测试模型是否会编造 |
| `04_prompt_ab.py` | 01.4 | 对照模糊提示词和结构化提示词的输出质量，并测试数据里藏入假指令时模型的反应 |
| `05_context_budget.py` | 01.5 | 模拟检查了 30 台宿主机的 Agent，对比原始历史和结构化摘要两种上下文的输入 token、费用和回答正确性 |
| `06_model_ab.py` | 01.6 | 同一个告警分析任务，对比强模型、小模型和强模型关闭思考三种配置的正确率、token 用量、耗时和费用 |

在仓库根目录运行：

```bash
python3 -I lab/02_measure_tokens.py "要测量的文本"

python3 -I lab/03_hallucination.py             # 5 次模型调用
python3 -I lab/03_hallucination.py --offline   # 不调用模型，只看提示词和代码算出的对照值

python3 -I lab/04_prompt_ab.py                 # 4 组实验各 3 次，共 12 次模型调用
python3 -I lab/04_prompt_ab.py 1a 1b           # 只跑指定的组
python3 -I lab/04_prompt_ab.py --offline       # 不调用模型，只看提示词和代码算出的真值

python3 -I lab/05_context_budget.py            # 3 组实验各 3 次，共 9 次模型调用
python3 -I lab/05_context_budget.py A B        # 只跑指定的组
python3 -I lab/05_context_budget.py --offline  # 不调用模型，只看将发送内容的摘要和代码算出的真值

python3 -I lab/06_model_ab.py                # 3 组实验各 3 次，共 9 次模型调用
python3 -I lab/06_model_ab.py A B            # 只跑指定的组
python3 -I lab/06_model_ab.py --offline      # 不调用模型，只看提示词和代码算出的真值
```

`06_model_ab.py` 的小模型由环境变量 `LLM_MODEL_WEAK` 指定，默认 `glm-5.3-flash`；它的价格未知，脚本对这一组不计算费用。

## 讲义里的数字

讲义里的 token 数和价格来自 2026-12-29 对 `glm-5.4` 的实测。换模型或换网关之后，这些数字需要重新测量，`02_measure_tokens.py` 就是用来做这件事的。
