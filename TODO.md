# Coding Agent 进度

## 第一阶段 MVP：两数之和闭环

目标：在本地跑通“两数之和”从提交、模型生成、代码测试到网页展示的完整闭环。

- [x] 建立 FastAPI 项目骨架和依赖文件
- [x] 实现两数之和示例与请求校验
- [x] 实现阿里云 DeepSeek 调用
- [x] 实现内存任务状态与 SSE
- [x] 实现受限 Python 测试执行器
- [x] 实现网页配置、执行时间线和结果展示
- [x] 编写 API、SSE、模型异常和执行器测试
- [x] 完成真实 API 端到端验证
- [x] 更新 README 启动说明
- [x] 检查 `.env` 未被 Git 跟踪

## 第二阶段：贪吃蛇小游戏与排序算法动画

目标：把 Demo 从单一算法题扩展为三案例首页，并补齐两个视觉化 HTML/JS 功能演示。

- [x] 将首页改为三张同等权重案例卡片
- [x] 实现案例选择后的动态配置表单
- [x] 扩展 `GET /api/examples` 返回两数之和、贪吃蛇和排序动画
- [x] 扩展 `POST /api/jobs` 支持三个 `example_id`
- [x] 拆分两数之和、贪吃蛇、排序动画的模型 Prompt
- [x] 实现视觉类单文件 HTML 输出解析
- [x] 实现 HTML 静态安全检查器
- [x] 实现视觉类 iframe 沙箱预览
- [x] 更新 API、SSE、视觉安全和参数校验测试
- [x] 更新 README 三案例体验说明
- [x] 检查 `.env` 未被 Git 跟踪

## 第三阶段：模型选择、生成反馈与预览修复

目标：降低生成阶段刷屏，加入多模型选择，并修复 `deepseek-v4-flash` 排序动画只交付 `index.html` 而无法在线预览的问题。

- [x] 将生成阶段心跳从 3 秒调整为 10 秒
- [x] 前端将生成中心跳显示为等待环，不再反复刷时间线
- [x] 新增 `GET /api/models` 返回模型、厂商和 logo 标识
- [x] 前端添加模型选择卡片，默认选择 DeepSeek V4 Pro
- [x] 支持 `deepseek-v4-pro`、`deepseek-v4-flash`、`qwen3.7-plus`、`glm-5.2`、`MiniMax/MiniMax-M3`
- [x] Qwen 走百炼多模态生成接口，其余模型走文本生成接口
- [x] 视觉类结果兼容模型把 HTML 放在 `code` 字段的情况
- [x] 视觉类预览改为 Blob URL iframe，避免只显示文件名或源码文本
- [x] 验证 `deepseek-v4-flash` 排序动画可产生在线预览 HTML

## 验证记录

> 仅记录无敏感信息的命令、状态与摘要；不记录 API Key、Authorization 请求头或模型完整原始响应。

- 已建立 FastAPI、原生网页、单任务队列和 SSE 事件流。
- 已实现 DeepSeek 结构化输出解析、AST 检查、独立 Python 子进程测试执行器。
- 第一阶段真实 API 端到端：完整六阶段，默认测试 5/5 通过，约 2.28 秒。
- 已创建 Conda `agent` 环境（Python 3.12.13），开启用户包隔离；此前 12 项测试全部通过。
- 第二阶段新增三案例元数据、视觉类任务分流、HTML 静态安全检查和沙箱 iframe 预览。
- 自动化测试：`C:\Users\29079\.conda\envs\agent\python.exe -m pytest -q`，23 项全部通过。
- 静态资源/API 冒烟测试：`GET /api/examples` 返回 `two-sum`、`snake-game`、`sorting-animation`；`/`、`/app.js`、`/styles.css` 均返回 200。
- 真实 DeepSeek 视觉案例端到端：贪吃蛇完成，约 35.52 秒，HTML 安全检查 19/19；排序动画完成，约 28.08 秒，HTML 安全检查 19/19。记录不包含模型原文或生成 HTML。
- 第三阶段自动化测试：`C:\Users\29079\.conda\envs\agent\python.exe -m pytest -q`，25 项全部通过。
- 默认模型验证：`deepseek-v4-rpo` 实测返回 `Model not exist`，已纠正为可用的 `deepseek-v4-pro`；默认两数之和端到端完成，约 4.83 秒，测试 5/5。
- Qwen 验证：`qwen3.7-plus` 两数之和端到端完成，约 3.70 秒，测试 5/5。
- 排序动画预览修复验证：`deepseek-v4-flash` 排序动画端到端完成，约 18.52 秒，HTML 安全检查 19/19，`preview_html` 以完整 HTML 开头。
- 等待上限调整：单任务强制终止时间与前端倒计时已从 120 秒改为 180 秒；视觉案例预计耗时展示调整为 60–180 秒。
- 安全检查：`git status --short --ignored` 显示 `.env` 为 ignored；密钥扫描仅命中占位符、变量名和请求头模板，未发现真实 API Key。
