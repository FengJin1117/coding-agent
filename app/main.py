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
from app.schemas import JobCreate, JobPublic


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
        title="Coding Agent MVP",
        version="0.1.0",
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
                "title": "LeetCode · 两数之和",
                "description": "使用哈希表寻找两个不同下标，使对应数字之和等于目标值。",
                "language": "Python",
                "estimated_seconds": "30–60",
                "model": "deepseek-v4-flash",
                "max_custom_tests": 5,
                "max_extra_requirements": 200,
            }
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
