# Coding Agent

面向课堂和外部体验者的网页 Coding Agent Demo。当前已支持三个预置案例：

- LeetCode 两数之和：生成 Python 解法，自动安全检查并运行测试。
- 贪吃蛇小游戏：生成可直接游玩的单文件 HTML/CSS/JS，并在沙箱 iframe 中预览。
- 排序算法动画：生成可交互排序可视化，支持算法切换、速度控制和比较/交换计数。

Demo 使用 FastAPI + 原生 HTML/CSS/JavaScript，通过 SSE 实时展示 `queued → analyzing → planning → editing → testing → completed / failed`。

当前模型选择：

- `deepseek-v4-pro`：默认模型。注：`deepseek-v4-rpo` 经实测会返回 `Model not exist`，因此这里使用可用的 `pro`。
- `deepseek-v4-flash`：响应较快，适合现场演示。
- `qwen3.7-plus`：通义千问，通过百炼多模态生成接口调用。
- `glm-5.2`：智谱 GLM，通过文本生成接口调用。
- `MiniMax/MiniMax-M3`：MiniMax，通过文本生成接口调用。

## 本地启动（推荐 Conda）

要求已安装 Conda。首次运行时，在项目根目录创建独立的 `agent` 环境并安装依赖：

```powershell
conda create -n agent python=3.12 -y
conda env config vars set -n agent PYTHONNOUSERSITE=1
conda activate agent
python -m pip install -r requirements.txt
```

`PYTHONNOUSERSITE=1` 用于隔离 Windows 用户目录中的全局 Python 包，避免污染项目环境。若 PowerShell 无法执行 `conda activate`，先运行：

```powershell
conda init powershell
```

然后重新打开终端。

复制 `.env.example` 为 `.env`，仅在本地填写阿里云百炼 API Key：

```dotenv
DASHSCOPE_API_KEY=your-api-key
```

启动服务：

```powershell
conda activate agent
python -m uvicorn app.main:app --reload
```

浏览器访问：

```text
http://127.0.0.1:8000
```

也可以不激活环境直接执行：

```powershell
conda run -n agent python -m uvicorn app.main:app --reload
conda run -n agent python -m pytest -q
```

## MVP API

- `GET /api/examples`：返回三个示例及配置描述。
- `GET /api/models`：返回可选模型、厂商和前端 logo 标识。
- `POST /api/jobs`：创建任务。
- `GET /api/jobs/{id}`：读取任务与结果。
- `GET /api/jobs/{id}/events`：订阅 SSE 执行事件。

## 安全说明

- API Key 只保存在服务端 `.env`，不要写入源码、文档、日志或提交记录。
- `.env` 及其变体已被 Git 忽略。
- 当前 Runner 只用于本地 MVP 验证，不应直接对公网开放。
- 视觉类产物在 `sandbox="allow-scripts"` iframe 中预览，并进行静态安全检查；正式部署前仍应替换为无网络、无密钥的 Docker Runner。

## API 连通性

2026-06-22 测试通过的模型：

- `qwen3.7-plus`
- `deepseek-v4-flash`
- `glm-5.2`
- `MiniMax/MiniMax-M3`

详细结果见 [docs/api-connectivity.md](docs/api-connectivity.md)。

## 项目文档

- [Demo 开发与部署计划](docs/demo-development-plan.md)
- [API 连通性测试](docs/api-connectivity.md)
