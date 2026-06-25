from __future__ import annotations

import asyncio
import difflib
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

from app.agent import AgentError, DeepSeekClient
from app.runner import UnsafeCodeError, run_tests, validate_html
from app.schemas import JobCreate, JobEvent, JobPublic


TERMINAL_STATUSES = {"completed", "failed", "cancelled"}
STARTER_CODE = """def two_sum(nums: list[int], target: int) -> list[int]:
    # TODO: implement
    return []
"""

EXAMPLE_TITLES = {
    "two-sum": "两数之和",
    "snake-game": "贪吃蛇小游戏",
    "sorting-animation": "排序算法动画",
}


@dataclass
class Job:
    id: str
    request: JobCreate
    status: str = "queued"
    created_at: float = field(default_factory=time.time)
    started_at: float | None = None
    completed_at: float | None = None
    events: list[JobEvent] = field(default_factory=list)
    result: dict[str, Any] | None = None
    error: str | None = None
    changed: asyncio.Condition = field(default_factory=asyncio.Condition)


class JobManager:
    def __init__(self, agent: DeepSeekClient) -> None:
        self.agent = agent
        self.jobs: dict[str, Job] = {}
        self.queue: asyncio.Queue[str] = asyncio.Queue()
        self.worker_task: asyncio.Task[None] | None = None
        self.active_job_id: str | None = None

    async def start(self) -> None:
        if self.worker_task is None or self.worker_task.done():
            self.worker_task = asyncio.create_task(self._worker(), name="coding-agent-worker")

    async def stop(self) -> None:
        if self.worker_task is not None:
            self.worker_task.cancel()
            try:
                await self.worker_task
            except asyncio.CancelledError:
                pass
            self.worker_task = None

    async def create(self, request: JobCreate) -> Job:
        job = Job(id=uuid.uuid4().hex, request=request)
        self.jobs[job.id] = job
        await self._emit(
            job,
            "queued",
            f"{EXAMPLE_TITLES[request.example_id]} 已进入执行队列",
            {"queue_position": self.queue.qsize() + 1, "example_id": request.example_id},
        )
        await self.queue.put(job.id)
        return job

    def get(self, job_id: str) -> Job | None:
        return self.jobs.get(job_id)

    def public(self, job: Job) -> JobPublic:
        now = job.completed_at or time.time()
        start = job.started_at or job.created_at
        queue_ids = list(self.queue._queue)  # read-only snapshot for display
        queue_position = queue_ids.index(job.id) + 1 if job.id in queue_ids else 0
        return JobPublic(
            id=job.id,
            status=job.status,
            model=job.request.model,
            created_at=job.created_at,
            started_at=job.started_at,
            completed_at=job.completed_at,
            elapsed_seconds=round(max(0.0, now - start), 2),
            queue_position=queue_position,
            events=job.events,
            result=job.result,
            error=job.error,
        )

    async def iter_events(self, job: Job, last_event_id: int = 0) -> AsyncIterator[JobEvent | None]:
        cursor = max(0, last_event_id)
        while True:
            while cursor < len(job.events):
                event = job.events[cursor]
                cursor += 1
                yield event
            if job.status in TERMINAL_STATUSES:
                return
            try:
                async with job.changed:
                    await asyncio.wait_for(job.changed.wait(), timeout=3.0)
            except asyncio.TimeoutError:
                yield None

    async def _worker(self) -> None:
        while True:
            job_id = await self.queue.get()
            job = self.jobs.get(job_id)
            if job is None:
                self.queue.task_done()
                continue
            self.active_job_id = job_id
            try:
                await asyncio.wait_for(self._run(job), timeout=180.0)
            except asyncio.TimeoutError:
                await self._fail(job, "任务执行超过 180 秒，已强制终止")
            finally:
                self.active_job_id = None
                self.queue.task_done()

    async def _run(self, job: Job) -> None:
        job.started_at = time.time()
        try:
            await self._emit(job, "analyzing", self._analyzing_message(job.request))
            await asyncio.sleep(0)
            await self._emit(job, "planning", self._planning_message(job.request))
            await self._emit(job, "editing", f"正在调用 {job.request.model} 生成结构化结果")

            output, tokens = await self._generate_with_heartbeats(job)

            if job.request.example_id == "two-sum":
                await self._complete_two_sum(job, output.code, output.explanation, output.complexity, tokens)
            else:
                await self._complete_html(job, output.html or output.code, output.explanation, tokens)
        except (AgentError, UnsafeCodeError, RuntimeError, ValueError) as exc:
            await self._fail(job, str(exc))
        except Exception:
            await self._fail(job, "任务发生未预期错误，请查看服务端日志")

    async def _generate_with_heartbeats(self, job: Job) -> Any:
        model_task = asyncio.create_task(self.agent.generate(job.request))
        while not model_task.done():
            try:
                return await asyncio.wait_for(asyncio.shield(model_task), timeout=10.0)
            except asyncio.TimeoutError:
                await self._emit(job, "editing", "模型仍在生成结果，请稍候", {"heartbeat": True})
        return await model_task

    async def _complete_two_sum(
        self,
        job: Job,
        code: str,
        explanation: str,
        complexity: str,
        tokens: dict[str, int],
    ) -> None:
        if not code.strip():
            raise ValueError("模型没有返回 Python 代码")
        await self._emit(job, "testing", "代码生成完成，正在进行安全检查和测试")
        test_result = await asyncio.to_thread(run_tests, code, job.request.custom_tests)
        if test_result.passed != test_result.total:
            raise RuntimeError(f"测试未全部通过：{test_result.passed}/{test_result.total}")

        diff = "".join(
            difflib.unified_diff(
                STARTER_CODE.splitlines(keepends=True),
                code.rstrip().splitlines(keepends=True),
                fromfile="starter.py",
                tofile="solution.py",
            )
        )
        elapsed = round(time.time() - (job.started_at or time.time()), 2)
        job.result = {
            "artifact_type": "python_solution",
            "generated_files": [{"path": "solution.py", "content": code}],
            "code": code,
            "diff": diff,
            "explanation": explanation,
            "complexity": complexity,
            "tests": {
                "passed": test_result.passed,
                "total": test_result.total,
                "cases": test_result.cases,
            },
            "token_usage": tokens,
            "elapsed_seconds": elapsed,
        }
        job.completed_at = time.time()
        await self._emit(
            job,
            "completed",
            f"任务完成：{test_result.passed}/{test_result.total} 个测试全部通过",
            {"passed": test_result.passed, "total": test_result.total},
        )

    async def _complete_html(
        self,
        job: Job,
        html: str,
        explanation: str,
        tokens: dict[str, int],
    ) -> None:
        if not html.strip():
            raise ValueError("模型没有返回 HTML")
        await self._emit(job, "testing", "作品生成完成，正在进行 HTML 安全检查和预览准备")
        validation = await asyncio.to_thread(validate_html, html)
        elapsed = round(time.time() - (job.started_at or time.time()), 2)
        artifact_type = "html_game" if job.request.example_id == "snake-game" else "html_visualization"
        job.result = {
            "artifact_type": artifact_type,
            "generated_files": [{"path": "index.html", "content": html}],
            "code": html,
            "preview_html": html,
            "explanation": explanation,
            "complexity": "",
            "tests": {
                "passed": validation.passed,
                "total": validation.total,
                "cases": validation.cases,
            },
            "token_usage": tokens,
            "elapsed_seconds": elapsed,
        }
        job.completed_at = time.time()
        await self._emit(
            job,
            "completed",
            f"任务完成：HTML 安全检查 {validation.passed}/{validation.total} 项通过",
            {"passed": validation.passed, "total": validation.total},
        )

    @staticmethod
    def _analyzing_message(request: JobCreate) -> str:
        if request.example_id == "two-sum":
            return "正在解析题目、约束和自定义测试"
        if request.example_id == "snake-game":
            return "正在解析小游戏参数、交互要求和沙箱限制"
        return "正在解析排序算法、数据规模、动画速度和沙箱限制"

    @staticmethod
    def _planning_message(request: JobCreate) -> str:
        if request.example_id == "two-sum":
            return "已制定计划：生成哈希表解法并运行边界测试"
        if request.example_id == "snake-game":
            return "已制定计划：生成单文件 HTML 贪吃蛇，并检查按钮、计分、碰撞与安全限制"
        return "已制定计划：生成单文件 HTML 排序动画，并检查算法切换、计数器与安全限制"

    async def _fail(self, job: Job, message: str) -> None:
        job.error = message[:300]
        job.completed_at = time.time()
        await self._emit(job, "failed", job.error)

    async def _emit(
        self,
        job: Job,
        status: str,
        message: str,
        data: dict[str, Any] | None = None,
    ) -> None:
        job.status = status
        event = JobEvent(
            id=len(job.events) + 1,
            status=status,
            message=message,
            timestamp=time.time(),
            data=data or {},
        )
        job.events.append(event)
        async with job.changed:
            job.changed.notify_all()
