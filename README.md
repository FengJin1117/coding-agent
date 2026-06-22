# Coding Agent

智能体开发课程项目。当前已完成阿里云百炼专属服务 API 的模型连通性验证。

## API 连通性

2026-06-22 测试通过的模型：

- `qwen3.7-plus`
- `deepseek-v4-flash`
- `glm-5.2`
- `MiniMax/MiniMax-M3`

详细结果见 [docs/api-connectivity.md](docs/api-connectivity.md)。

## 密钥安全

API Key 仅保存在本地 `.env` 文件中。`.env` 及其变体已被 Git 忽略，禁止把真实密钥写入源码、文档、日志或提交记录。
