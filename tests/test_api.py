from __future__ import annotations

import json
from typing import Any

from fastapi.testclient import TestClient

from app.agent import AgentError
from app.main import create_app
from app.schemas import AgentOutput, JobCreate


GOOD_CODE = """def two_sum(nums: list[int], target: int) -> list[int]:
    seen = {}
    for index, value in enumerate(nums):
        needed = target - value
        if needed in seen:
            return [seen[needed], index]
        seen[value] = index
    return []
"""


class FakeAgent:
    async def generate(self, request: JobCreate) -> tuple[AgentOutput, dict[str, int]]:
        return (
            AgentOutput(
                code=GOOD_CODE,
                explanation="使用哈希表保存已访问数字的下标。",
                complexity="时间 O(n)，空间 O(n)。",
            ),
            {"input_tokens": 100, "output_tokens": 80, "total_tokens": 180},
        )


class FailingAgent:
    async def generate(self, request: JobCreate) -> tuple[AgentOutput, dict[str, int]]:
        raise AgentError("测试模型不可用")


def _create_job(client: TestClient, payload: dict[str, Any] | None = None) -> str:
    response = client.post("/api/jobs", json=payload or {})
    assert response.status_code == 202
    return response.json()["job_id"]


def _read_sse(client: TestClient, job_id: str, last_event_id: int = 0) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    url = f"/api/jobs/{job_id}/events?last_event_id={last_event_id}"
    with client.stream("GET", url) as response:
        assert response.status_code == 200
        for line in response.iter_lines():
            if line.startswith("data: "):
                events.append(json.loads(line[6:]))
    return events


def test_examples_contains_only_two_sum() -> None:
    with TestClient(create_app(FakeAgent())) as client:
        response = client.get("/api/examples")
        assert response.status_code == 200
        assert [item["id"] for item in response.json()] == ["two-sum"]


def test_job_runs_through_sse_and_returns_result() -> None:
    with TestClient(create_app(FakeAgent())) as client:
        job_id = _create_job(client)
        events = _read_sse(client, job_id)
        statuses = [event["status"] for event in events]
        assert statuses == ["queued", "analyzing", "planning", "editing", "testing", "completed"]

        response = client.get(f"/api/jobs/{job_id}")
        job = response.json()
        assert job["status"] == "completed"
        assert job["result"]["tests"]["passed"] == 5
        assert job["result"]["token_usage"]["total_tokens"] == 180

        replay = _read_sse(client, job_id, last_event_id=4)
        assert [event["status"] for event in replay] == ["testing", "completed"]


def test_validation_errors_are_422() -> None:
    with TestClient(create_app(FakeAgent())) as client:
        too_long = client.post("/api/jobs", json={"extra_requirements": "x" * 201})
        unknown_model = client.post("/api/jobs", json={"model": "unknown"})
        invalid_test = client.post(
            "/api/jobs",
            json={"custom_tests": [{"nums": [1], "target": 2}]},
        )
        assert too_long.status_code == 422
        assert unknown_model.status_code == 422
        assert invalid_test.status_code == 422


def test_model_failure_becomes_terminal_event() -> None:
    with TestClient(create_app(FailingAgent())) as client:
        job_id = _create_job(client)
        events = _read_sse(client, job_id)
        assert events[-1]["status"] == "failed"
        job = client.get(f"/api/jobs/{job_id}").json()
        assert job["status"] == "failed"
        assert job["error"] == "测试模型不可用"


def test_missing_job_is_404() -> None:
    with TestClient(create_app(FakeAgent())) as client:
        assert client.get("/api/jobs/not-found").status_code == 404
        assert client.get("/api/jobs/not-found/events").status_code == 404
