from __future__ import annotations

import json
import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.agent import DeepSeekClient
from app.jobs import JobManager
from app.schemas import DEFAULT_MODEL, JobCreate, JobPublic


ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def create_app(agent: DeepSeekClient | None = None) -> FastAPI:
    manager = JobManager(agent or DeepSeekClient(os.getenv("DASHSCOPE_API_KEY")))

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        await manager.start()
        yield
        await manager.stop()

    application = FastAPI(
        title="Coding Agent Demo",
        version="0.2.0",
        lifespan=lifespan,
    )
    application.state.jobs = manager

    @application.get("/api/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/api/examples")
    async def examples() -> list[dict[str, object]]:
        return [
            {
                "id": "two-sum",
                "title": "LeetCode 两数之和",
                "kind": "代码题",
                "description": "生成 Python 哈希表解法，自动运行公开、边界和自定义测试。",
                "language": "Python",
                "estimated_seconds": "30–60",
                "model": DEFAULT_MODEL,
                "artifact_type": "python_solution",
                "config": {
                    "custom_tests": True,
                    "include_complexity": True,
                    "max_custom_tests": 5,
                    "max_extra_requirements": 200,
                },
            },
            {
                "id": "snake-game",
                "title": "贪吃蛇小游戏",
                "kind": "小游戏",
                "description": "生成可直接游玩的单文件 HTML 小游戏，包含开始、暂停、重开、计分和碰撞。",
                "language": "HTML/CSS/JS",
                "estimated_seconds": "60–180",
                "model": DEFAULT_MODEL,
                "artifact_type": "html_game",
                "config": {
                    "difficulty": ["easy", "normal", "hard"],
                    "speed": ["slow", "normal", "fast"],
                    "theme": ["green", "neon", "retro"],
                    "board_size": ["small", "medium", "large"],
                    "max_extra_requirements": 200,
                },
            },
            {
                "id": "sorting-animation",
                "title": "排序算法动画",
                "kind": "可视化",
                "description": "生成可交互的排序柱状动画，支持切换算法、调速和查看比较/交换次数。",
                "language": "HTML/CSS/JS",
                "estimated_seconds": "60–180",
                "model": DEFAULT_MODEL,
                "artifact_type": "html_visualization",
                "config": {
                    "algorithm": ["bubble", "selection", "insertion"],
                    "item_count": [10, 20, 30],
                    "animation_speed": ["slow", "normal", "fast"],
                    "palette": ["blue", "purple", "sunset"],
                    "max_extra_requirements": 200,
                },
            },
        ]

    @application.get("/api/models")
    async def models() -> list[dict[str, object]]:
        return [
            {
                "id": "deepseek-v4-pro",
                "label": "DeepSeek V4 Pro",
                "vendor": "DeepSeek",
                "logo": "DS",
                "default": True,
            },
            {
                "id": "deepseek-v4-flash",
                "label": "DeepSeek V4 Flash",
                "vendor": "DeepSeek",
                "logo": "DS",
                "default": False,
            },
            {
                "id": "qwen3.7-plus",
                "label": "Qwen 3.7 Plus",
                "vendor": "通义千问",
                "logo": "QW",
                "default": False,
            },
            {
                "id": "glm-5.2",
                "label": "GLM 5.2",
                "vendor": "智谱 GLM",
                "logo": "GLM",
                "default": False,
            },
            {
                "id": "MiniMax/MiniMax-M3",
                "label": "MiniMax M3",
                "vendor": "MiniMax",
                "logo": "MM",
                "default": False,
            },
        ]

    @application.post("/api/jobs", status_code=202)
    async def create_job(payload: JobCreate) -> dict[str, object]:
        job = await manager.create(payload)
        return {"job_id": job.id, "status": job.status, "queue_position": manager.public(job).queue_position}

    @application.get("/api/jobs/{job_id}", response_model=JobPublic)
    async def get_job(job_id: str) -> JobPublic:
        job = manager.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="任务不存在")
        return manager.public(job)

    @application.get("/api/jobs/{job_id}/events")
    async def events(
        job_id: str,
        request: Request,
        last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    ) -> StreamingResponse:
        job = manager.get(job_id)
        if job is None:
            raise HTTPException(status_code=404, detail="任务不存在")
        try:
            cursor = int(last_event_id or request.query_params.get("last_event_id", "0"))
        except ValueError:
            raise HTTPException(status_code=400, detail="Last-Event-ID 必须是整数") from None

        async def stream() -> AsyncIterator[str]:
            async for event in manager.iter_events(job, cursor):
                if await request.is_disconnected():
                    return
                if event is None:
                    yield ": heartbeat\n\n"
                    continue
                payload = event.model_dump()
                yield f"id: {event.id}\nevent: {event.status}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"

        return StreamingResponse(
            stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
            },
        )

    static_dir = ROOT / "static"
    application.mount("/", StaticFiles(directory=static_dir, html=True), name="static")
    return application


app = create_app()
