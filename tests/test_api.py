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

GOOD_HTML = """<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"><title>Demo</title><style>body{font-family:sans-serif}.bar{height:24px;background:#4f7cff;margin:4px}</style></head>
<body>
<h1>Interactive Demo</h1>
<button id="start">开始</button><button id="pause">暂停</button><button id="reset">重新开始</button>
<p id="score">分数：0</p><div id="stage"></div>
<script>
const stage=document.getElementById('stage');
let score=0;
function render(){ stage.innerHTML=''; [3,1,4,2].forEach(v=>{ const d=document.createElement('div'); d.className='bar'; d.style.width=(v*40)+'px'; d.textContent=v; stage.appendChild(d); }); }
document.getElementById('start').onclick=()=>{ score++; document.getElementById('score').textContent='分数：'+score; render(); };
document.getElementById('pause').onclick=()=>{ document.getElementById('score').textContent+=' 暂停'; };
document.getElementById('reset').onclick=()=>{ score=0; render(); };
render();
</script>
</body></html>"""


class FakeAgent:
    async def generate(self, request: JobCreate) -> tuple[AgentOutput, dict[str, int]]:
        if request.example_id == "two-sum":
            output = AgentOutput(
                code=GOOD_CODE,
                explanation="使用哈希表保存已访问数字的下标。",
                complexity="时间 O(n)，空间 O(n)。",
            )
        else:
            output = AgentOutput(html=GOOD_HTML, explanation="生成了可交互的单文件 HTML。")
        return output, {"input_tokens": 100, "output_tokens": 80, "total_tokens": 180}


class FailingAgent:
    async def generate(self, request: JobCreate) -> tuple[AgentOutput, dict[str, int]]:
        raise AgentError("测试模型不可用")


class UnsafeHtmlAgent:
    async def generate(self, request: JobCreate) -> tuple[AgentOutput, dict[str, int]]:
        html = """<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><title>Unsafe</title>
<style>body{font-family:sans-serif}.panel{padding:30px;background:#eef}</style></head>
<body><main class="panel"><h1>Unsafe demo</h1><p>这段内容让 HTML 足够长，以便安全检查能命中具体的网络请求规则。</p>
<button id="go">go</button></main><script>fetch('/x')</script></body></html>"""
        return AgentOutput(html=html, explanation="unsafe"), {"input_tokens": 1, "output_tokens": 1, "total_tokens": 2}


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


def test_examples_contains_three_demos() -> None:
    with TestClient(create_app(FakeAgent())) as client:
        response = client.get("/api/examples")
        assert response.status_code == 200
        assert [item["id"] for item in response.json()] == [
            "two-sum",
            "snake-game",
            "sorting-animation",
        ]
        assert all(item["model"] == "deepseek-v4-pro" for item in response.json())


def test_models_endpoint_contains_default_and_options() -> None:
    with TestClient(create_app(FakeAgent())) as client:
        response = client.get("/api/models")
        assert response.status_code == 200
        models = response.json()
        assert [item["id"] for item in models] == [
            "deepseek-v4-pro",
            "deepseek-v4-flash",
            "qwen3.7-plus",
            "glm-5.2",
            "MiniMax/MiniMax-M3",
        ]
        assert [item["id"] for item in models if item["default"]] == ["deepseek-v4-pro"]


def test_two_sum_runs_through_sse_and_returns_result() -> None:
    with TestClient(create_app(FakeAgent())) as client:
        job_id = _create_job(client)
        events = _read_sse(client, job_id)
        statuses = [event["status"] for event in events]
        assert statuses == ["queued", "analyzing", "planning", "editing", "testing", "completed"]

        response = client.get(f"/api/jobs/{job_id}")
        job = response.json()
        assert job["status"] == "completed"
        assert job["result"]["artifact_type"] == "python_solution"
        assert job["result"]["tests"]["passed"] == 5
        assert job["result"]["token_usage"]["total_tokens"] == 180

        replay = _read_sse(client, job_id, last_event_id=4)
        assert [event["status"] for event in replay] == ["testing", "completed"]


def test_visual_jobs_return_preview_html() -> None:
    with TestClient(create_app(FakeAgent())) as client:
        for example_id, artifact_type in [
            ("snake-game", "html_game"),
            ("sorting-animation", "html_visualization"),
        ]:
            job_id = _create_job(client, {"example_id": example_id})
            events = _read_sse(client, job_id)
            assert events[-1]["status"] == "completed"
            job = client.get(f"/api/jobs/{job_id}").json()
            assert job["result"]["artifact_type"] == artifact_type
            assert job["result"]["preview_html"].startswith("<!doctype html>")
            assert job["result"]["generated_files"][0]["path"] == "index.html"


def test_visual_job_accepts_html_in_code_field() -> None:
    class CodeHtmlAgent:
        async def generate(self, request: JobCreate) -> tuple[AgentOutput, dict[str, int]]:
            return AgentOutput(code=GOOD_HTML, explanation="HTML in code"), {
                "input_tokens": 1,
                "output_tokens": 1,
                "total_tokens": 2,
            }

    with TestClient(create_app(CodeHtmlAgent())) as client:
        job_id = _create_job(client, {"example_id": "sorting-animation", "model": "deepseek-v4-flash"})
        _read_sse(client, job_id)
        job = client.get(f"/api/jobs/{job_id}").json()
        assert job["status"] == "completed"
        assert job["result"]["preview_html"].startswith("<!doctype html>")


def test_validation_errors_are_422() -> None:
    with TestClient(create_app(FakeAgent())) as client:
        too_long = client.post("/api/jobs", json={"extra_requirements": "x" * 201})
        unknown_model = client.post("/api/jobs", json={"model": "unknown"})
        unknown_example = client.post("/api/jobs", json={"example_id": "unknown"})
        invalid_test = client.post(
            "/api/jobs",
            json={"custom_tests": [{"nums": [1], "target": 2}]},
        )
        invalid_visual_param = client.post(
            "/api/jobs",
            json={"example_id": "snake-game", "difficulty": "nightmare"},
        )
        assert too_long.status_code == 422
        assert unknown_model.status_code == 422
        assert unknown_example.status_code == 422
        assert invalid_test.status_code == 422
        assert invalid_visual_param.status_code == 422


def test_model_failure_becomes_terminal_event() -> None:
    with TestClient(create_app(FailingAgent())) as client:
        job_id = _create_job(client)
        events = _read_sse(client, job_id)
        assert events[-1]["status"] == "failed"
        job = client.get(f"/api/jobs/{job_id}").json()
        assert job["status"] == "failed"
        assert job["error"] == "测试模型不可用"


def test_unsafe_html_failure_becomes_terminal_event() -> None:
    with TestClient(create_app(UnsafeHtmlAgent())) as client:
        job_id = _create_job(client, {"example_id": "snake-game"})
        events = _read_sse(client, job_id)
        assert events[-1]["status"] == "failed"
        job = client.get(f"/api/jobs/{job_id}").json()
        assert "fetch" in job["error"]


def test_missing_job_is_404() -> None:
    with TestClient(create_app(FakeAgent())) as client:
        assert client.get("/api/jobs/not-found").status_code == 404
        assert client.get("/api/jobs/not-found/events").status_code == 404
