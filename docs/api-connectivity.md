# 阿里云模型 API 连通性测试

测试日期：2026-06-22
测试目标：确认本地 `.env` 中的 `DASHSCOPE_API_KEY` 能否通过项目说明书给出的阿里云百炼专属服务访问各模型。

## 测试结果

| 模型 | 接口类型 | HTTP 状态 | 是否返回内容 | 耗时（单次） | 结论 |
|---|---|---:|---|---:|---|
| `qwen3.7-plus` | 多模态生成 | 200 | 是 | 9.67 秒 | 连通 |
| `deepseek-v4-flash` | 文本生成 | 200 | 是 | 2.17 秒 | 连通 |
| `glm-5.2` | 文本生成 | 200 | 是 | 8.25 秒 | 连通 |
| `MiniMax/MiniMax-M3` | 文本生成 | 200 | 是 | 3.84 秒 | 连通 |

耗时是本次最小请求的观测值，只用于确认连通性，不代表稳定性能。

## 接口差异

- `qwen3.7-plus` 需要使用多模态生成接口：`/services/aigc/multimodal-generation/generation`。
- DeepSeek、GLM 和 MiniMax 使用文本生成接口：`/services/aigc/text-generation/generation`。
- 使用文本接口调用 `qwen3.7-plus` 会返回 HTTP 400 `InvalidParameter`（URL 类型不匹配）；切换至多模态接口后成功。

## 安全说明

- 测试过程仅从本地 `.env` 读取 API Key，没有输出密钥或模型回复正文。
- `.env` 和 `.env.*` 已加入 `.gitignore`。
- 本文档不包含 API Key、请求头或其他认证信息。
