from __future__ import annotations

import json
import re
from typing import Any

import httpx

from app.schemas import AgentOutput, JobCreate


ALIYUN_TEXT_ENDPOINT = (
    "https://llm-ebexw78k6nsrne5g.cn-beijing.maas.aliyuncs.com/api/v1/"
    "services/aigc/text-generation/generation"
)


class AgentError(RuntimeError):
    """A user-safe model invocation error."""


class DeepSeekClient:
    def __init__(self, api_key: str | None, timeout: float = 75.0) -> None:
        self.api_key = api_key
        self.timeout = timeout

    async def generate(self, request: JobCreate) -> tuple[AgentOutput, dict[str, int]]:
        if not self.api_key:
            raise AgentError("未配置 DASHSCOPE_API_KEY，请检查本地 .env 文件")

        prompt = self._build_prompt(request)
        payload = {
            "model": request.model,
            "input": {
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "你是 Coding Agent。严格返回一个 JSON 对象，不要使用 Markdown 代码围栏，"
                            "不要输出 JSON 之外的文字。"
                        ),
                    },
                    {"role": "user", "content": prompt},
                ]
            },
            "parameters": {
                "result_format": "message",
                "max_tokens": 1200,
                "temperature": 0.1,
                "enable_thinking": False,
            },
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(ALIYUN_TEXT_ENDPOINT, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise AgentError("模型响应超时，请稍后重试") from exc
        except httpx.HTTPError as exc:
            raise AgentError("无法连接模型服务，请检查网络后重试") from exc

        try:
            data: dict[str, Any] = response.json()
        except ValueError as exc:
            raise AgentError("模型服务返回了无法解析的响应") from exc

        if response.status_code != 200:
            code = data.get("code", f"HTTP {response.status_code}")
            message = str(data.get("message", "模型调用失败"))[:180]
            raise AgentError(f"模型调用失败（{code}）：{message}")

        choices = data.get("output", {}).get("choices", [])
        if not choices:
            raise AgentError("模型没有返回候选答案")
        content = choices[0].get("message", {}).get("content", "")
        parsed = self._parse_json(content)
        usage = data.get("usage", {})
        tokens = {
            "input_tokens": int(usage.get("input_tokens", 0) or 0),
            "output_tokens": int(usage.get("output_tokens", 0) or 0),
            "total_tokens": int(usage.get("total_tokens", 0) or 0),
        }
        if not tokens["total_tokens"]:
            tokens["total_tokens"] = tokens["input_tokens"] + tokens["output_tokens"]
        return AgentOutput.model_validate(parsed), tokens

    @staticmethod
    def _build_prompt(request: JobCreate) -> str:
        complexity = "提供时间和空间复杂度" if request.include_complexity else "complexity 字段留空"
        extra = request.extra_requirements or "无"
        return f"""
完成经典 Two Sum 任务：实现 `def two_sum(nums: list[int], target: int)`。
找到两个不同下标，使对应数字之和等于 target；找到时返回 `[i, j]`，无解时返回空列表。

安全与格式要求：
1. 代码只能包含一个名为 two_sum 的普通函数。
2. 禁止 import、文件、网络、系统、反射、eval、exec 和第三方库。
3. 使用 Python 内置容器实现，优先 O(n) 解法。
4. {complexity}。
5. 用户补充要求：{extra}

严格返回：
{{"code":"完整 Python 函数源码","explanation":"简短解法说明","complexity":"复杂度说明"}}
""".strip()

    @staticmethod
    def _parse_json(content: Any) -> dict[str, Any]:
        if isinstance(content, list):
            content = "".join(
                str(item.get("text", "")) if isinstance(item, dict) else str(item)
                for item in content
            )
        text = str(content).strip()
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE)
        try:
            value = json.loads(text)
        except json.JSONDecodeError as exc:
            raise AgentError("模型输出不是有效的结构化 JSON") from exc
        if not isinstance(value, dict):
            raise AgentError("模型输出格式错误：需要 JSON 对象")
        return value
