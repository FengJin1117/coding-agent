from __future__ import annotations

import json
import re
from typing import Any

import httpx

from app.schemas import AgentOutput, JobCreate


ALIYUN_BASE_ENDPOINT = "https://llm-ebexw78k6nsrne5g.cn-beijing.maas.aliyuncs.com/api/v1"
ALIYUN_TEXT_ENDPOINT = f"{ALIYUN_BASE_ENDPOINT}/services/aigc/text-generation/generation"
ALIYUN_MULTIMODAL_ENDPOINT = f"{ALIYUN_BASE_ENDPOINT}/services/aigc/multimodal-generation/generation"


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
        payload = self._build_payload(request, prompt)
        endpoint = ALIYUN_MULTIMODAL_ENDPOINT if request.model == "qwen3.7-plus" else ALIYUN_TEXT_ENDPOINT
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(endpoint, headers=headers, json=payload)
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

        content = self._extract_content(data)
        parsed = self._parse_json(content)
        tokens = self._extract_tokens(data)
        return AgentOutput.model_validate(parsed), tokens

    @staticmethod
    def _build_payload(request: JobCreate, prompt: str) -> dict[str, Any]:
        system = (
            "你是 Coding Agent。严格返回一个 JSON 对象，不要使用 Markdown 代码围栏，"
            "不要输出 JSON 之外的文字。"
        )
        parameters = {
            "result_format": "message",
            "max_tokens": 4500 if request.example_id != "two-sum" else 1200,
            "temperature": 0.18 if request.example_id != "two-sum" else 0.1,
            "enable_thinking": False,
        }
        if request.model == "qwen3.7-plus":
            return {
                "model": request.model,
                "input": {
                    "messages": [
                        {"role": "system", "content": [{"text": system}]},
                        {"role": "user", "content": [{"text": prompt}]},
                    ]
                },
                "parameters": parameters,
            }
        return {
            "model": request.model,
            "input": {
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ]
            },
            "parameters": parameters,
        }

    @staticmethod
    def _build_prompt(request: JobCreate) -> str:
        if request.example_id == "snake-game":
            return _snake_prompt(request)
        if request.example_id == "sorting-animation":
            return _sorting_prompt(request)
        return _two_sum_prompt(request)

    @staticmethod
    def _extract_content(data: dict[str, Any]) -> Any:
        choices = data.get("output", {}).get("choices", [])
        if not choices:
            raise AgentError("模型没有返回候选答案")
        message = choices[0].get("message", {})
        return message.get("content", "")

    @staticmethod
    def _extract_tokens(data: dict[str, Any]) -> dict[str, int]:
        usage = data.get("usage", {})
        tokens = {
            "input_tokens": int(usage.get("input_tokens", 0) or 0),
            "output_tokens": int(usage.get("output_tokens", 0) or 0),
            "total_tokens": int(usage.get("total_tokens", 0) or 0),
        }
        if not tokens["total_tokens"]:
            tokens["total_tokens"] = tokens["input_tokens"] + tokens["output_tokens"]
        return tokens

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


def _two_sum_prompt(request: JobCreate) -> str:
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

严格返回：{{"code":"完整 Python 函数源码","explanation":"简短解法说明","complexity":"复杂度说明"}}
""".strip()


def _snake_prompt(request: JobCreate) -> str:
    extra = request.extra_requirements or "无"
    size_map = {"small": "16x16", "medium": "20x20", "large": "24x24"}
    speed_map = {"slow": "慢速", "normal": "中速", "fast": "快速"}
    difficulty_map = {"easy": "宽松碰撞节奏", "normal": "标准难度", "hard": "更快节奏和更小容错"}
    return f"""
生成一个可直接在浏览器沙箱 iframe 中运行的单文件 HTML 贪吃蛇小游戏。

配置：
- 难度：{difficulty_map[request.difficulty]}
- 初始速度：{speed_map[request.speed]}
- 主题色：{request.theme}
- 棋盘尺寸：{size_map[request.board_size]}
- 用户补充要求：{extra}

必须实现：
1. 完整 HTML/CSS/JavaScript 都内联在一个文件里，不要把文件名当作内容返回。
2. 有开始、暂停、重新开始按钮。
3. 支持方向键和 WASD。
4. 正确处理吃食物、计分、自撞、撞墙和游戏结束。
5. 页面有清晰的标题、操作说明、分数和状态提示。

安全限制：
- 禁止任何外链脚本、外链样式、图片、字体或网络请求。
- 禁止 fetch、XMLHttpRequest、WebSocket、eval、Function、localStorage、sessionStorage、document.cookie。
- 不要包含 iframe、form、object、embed、base。

严格返回：{{"html":"完整单文件 HTML 源码，不是 index.html 文件名","explanation":"简短说明你实现了哪些交互"}}
""".strip()


def _sorting_prompt(request: JobCreate) -> str:
    extra = request.extra_requirements or "无"
    algorithm_map = {
        "bubble": "冒泡排序",
        "selection": "选择排序",
        "insertion": "插入排序",
    }
    speed_map = {"slow": "慢速", "normal": "中速", "fast": "快速"}
    return f"""
生成一个可直接在浏览器沙箱 iframe 中运行的单文件 HTML 排序算法动画。

配置：
- 默认算法：{algorithm_map[request.algorithm]}
- 数据数量：{request.item_count}
- 动画速度：{speed_map[request.animation_speed]}
- 配色：{request.palette}
- 用户补充要求：{extra}

必须实现：
1. 完整 HTML/CSS/JavaScript 都内联在一个文件里，不要把文件名当作内容返回。
2. 支持 bubble、selection、insertion 三种算法切换。
3. 有开始、重置、随机数据按钮。
4. 有速度控制，并在界面显示比较次数和交换/移动次数。
5. 用柱状条展示数据，当前比较项和已排序项要有明显颜色变化。

安全限制：
- 禁止任何外链脚本、外链样式、图片、字体或网络请求。
- 禁止 fetch、XMLHttpRequest、WebSocket、eval、Function、localStorage、sessionStorage、document.cookie。
- 不要包含 iframe、form、object、embed、base。

严格返回：{{"html":"完整单文件 HTML 源码，不是 index.html 文件名","explanation":"简短说明你实现了哪些交互"}}
""".strip()
