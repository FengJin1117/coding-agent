from __future__ import annotations

import asyncio
import difflib
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, AsyncIterator

from app.agent import AgentError, DeepSeekClient
from app.runner import UnsafeCodeError, run_tests
from app.schemas import JobCreate, JobEvent, JobPublic


TERMINAL_STATUSES = {"completed", "failed", "cancelled"}
STARTER_CODE = """def two_sum(nums: list[int], target: int) -> list[int]:
    # TODO: implement
    return []
"""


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
        await self._emit(job, "queued", "任务已进入执行队列", {"queue_position": self.queue.qsize() + 1})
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
                await asyncio.wait_for(self._run(job), timeout=120.0)
            except asyncio.TimeoutError:
                await self._fail(job, "任务执行超过 120 秒，已强制终止")
            finally:
                self.active_job_id = None
                self.queue.task_done()

    async def _run(self, job: Job) -> None:
        job.started_at = time.time()
        try:
            await self._emit(job, "analyzing", "正在解析题目、约束和自定义测试")
            await asyncio.sleep(0)
            await self._emit(job, "planning", "已制定计划：生成哈希表解法并运行边界测试")
            await self._emit(job, "editing", "正在调用 DeepSeek 生成受限 Python 函数")

            model_task = asyncio.create_task(self.agent.generate(job.request))
            while not model_task.done():
                try:
                    output, tokens = await asyncio.wait_for(asyncio.shield(model_task), timeout=3.0)
                    break
                except asyncio.TimeoutError:
                    await self._emit(job, "editing", "模型仍在生成代码，请稍候", {"heartbeat": True})
            else:
                output, tokens = await model_task

            await self._emit(job, "testing", "代码生成完成，正在进行安全检查和测试")
            test_result = await asyncio.to_thread(run_tests, output.code, job.request.custom_tests)
            if test_result.passed != test_result.total:
                raise RuntimeError(f"测试未全部通过：{test_result.passed}/{test_result.total}")

            diff = "".join(
                difflib.unified_diff(
                    STARTER_CODE.splitlines(keepends=True),
                    output.code.rstrip().splitlines(keepends=True),
                    fromfile="starter.py",
                    tofile="solution.py",
                )
            )
            job.result = {
                "generated_files": [{"path": "solution.py", "content": output.code}],
                "code": output.code,
                "diff": diff,
                "explanation": output.explanation,
                "complexity": output.complexity,
                "tests": {
                    "passed": test_result.passed,
                    "total": test_result.total,
                    "cases": test_result.cases,
                },
                "token_usage": tokens,
                "elapsed_seconds": round(time.time() - (job.started_at or time.time()), 2),
            }
            job.completed_at = time.time()
            await self._emit(
                job,
                "completed",
                f"任务完成，{test_result.passed}/{test_result.total} 个测试全部通过",
                {"passed": test_result.passed, "total": test_result.total},
            )
        except (AgentError, UnsafeCodeError, RuntimeError, ValueError) as exc:
            await self._fail(job, str(exc))
        except Exception:
            await self._fail(job, "任务发生未预期错误，请查看服务端日志")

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
