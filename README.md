# Coding Agent

智能体开发课程项目。当前第一阶段 MVP 已跑通“两数之和”的完整闭环：网页提交任务、DeepSeek 生成代码、SSE 实时反馈、受限子进程测试并展示结果。

## 本地启动（推荐 Conda）

要求已安装 Conda。首次运行时，在项目根目录创建独立的 `agent` 环境并安装依赖：

```powershell
conda create -n agent python=3.12 -y
conda env config vars set -n agent PYTHONNOUSERSITE=1
conda activate agent
python -m pip install -r requirements.txt
```

`PYTHONNOUSERSITE=1` 用于隔离 Windows 用户目录中的全局 Python 包，避免污染项目环境。若 PowerShell 无法执行 `conda activate`，先运行 `conda init powershell`，重新打开终端后再试。

复制 `.env.example` 为 `.env`，仅在本地填写阿里云百炼 API Key：

```dotenv
DASHSCOPE_API_KEY=your-api-key
```

启动服务：

```powershell
conda activate agent
python -m uvicorn app.main:app --reload
```

浏览器访问 `http://127.0.0.1:8000`。

运行测试：

```powershell
conda activate agent
python -m pytest -q
```

不激活环境也可以直接执行：

```powershell
conda run -n agent python -m uvicorn app.main:app --reload
conda run -n agent python -m pytest -q
```

已有环境更新依赖时运行：

```powershell
conda activate agent
python -m pip install -r requirements.txt
```

此前的 `.venv` 启动方式仍然可用，但项目文档和后续开发默认使用 Conda 的 `agent` 环境。

> 当前执行器只用于本地 MVP 验证，不能直接对公网开放。正式部署前需要替换为无网络、无密钥的 Docker Runner。

## MVP API

- `GET /api/examples`：示例配置。
- `POST /api/jobs`：创建任务。
- `GET /api/jobs/{id}`：读取任务与结果。
- `GET /api/jobs/{id}/events`：订阅 SSE 执行事件。

## API 连通性

2026-06-22 测试通过的模型：

- `qwen3.7-plus`
- `deepseek-v4-flash`
- `glm-5.2`
- `MiniMax/MiniMax-M3`

详细结果见 [docs/api-connectivity.md](docs/api-connectivity.md)。

## 密钥安全

API Key 仅保存在本地 `.env` 文件中。`.env` 及其变体已被 Git 忽略，禁止把真实密钥写入源码、文档、日志或提交记录。

## 项目文档

- [Demo 开发与部署计划](docs/demo-development-plan.md)
- [API 连通性测试](docs/api-connectivity.md)
