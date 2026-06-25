from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


DEFAULT_MODEL = "deepseek-v4-pro"
SUPPORTED_MODELS = (
    "deepseek-v4-pro",
    "deepseek-v4-flash",
    "qwen3.7-plus",
    "glm-5.2",
    "MiniMax/MiniMax-M3",
)

ModelName = Literal[
    "deepseek-v4-pro",
    "deepseek-v4-flash",
    "qwen3.7-plus",
    "glm-5.2",
    "MiniMax/MiniMax-M3",
]
ExampleId = Literal["two-sum", "snake-game", "sorting-animation"]


class CustomTest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    nums: list[int] = Field(min_length=2, max_length=50)
    target: int = Field(ge=-1_000_000, le=1_000_000)
    expected: list[int] | None = Field(default=None, min_length=2, max_length=2)

    @field_validator("nums")
    @classmethod
    def validate_numbers(cls, nums: list[int]) -> list[int]:
        if any(abs(number) > 1_000_000 for number in nums):
            raise ValueError("数组元素必须位于 -1000000 到 1000000 之间")
        return nums

    @model_validator(mode="after")
    def validate_expected(self) -> "CustomTest":
        if self.expected is None:
            return self
        left, right = self.expected
        if left == right or min(left, right) < 0 or max(left, right) >= len(self.nums):
            raise ValueError("expected 必须是两个不同且有效的数组下标")
        if self.nums[left] + self.nums[right] != self.target:
            raise ValueError("expected 指向的两个数之和必须等于 target")
        return self


class JobCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    example_id: ExampleId = "two-sum"
    model: ModelName = DEFAULT_MODEL
    include_complexity: bool = True
    custom_tests: list[CustomTest] = Field(default_factory=list, max_length=5)
    extra_requirements: str = Field(default="", max_length=200)

    difficulty: Literal["easy", "normal", "hard"] = "normal"
    speed: Literal["slow", "normal", "fast"] = "normal"
    theme: Literal["green", "neon", "retro"] = "green"
    board_size: Literal["small", "medium", "large"] = "medium"

    algorithm: Literal["bubble", "selection", "insertion"] = "bubble"
    item_count: Literal[10, 20, 30] = 20
    animation_speed: Literal["slow", "normal", "fast"] = "normal"
    palette: Literal["blue", "purple", "sunset"] = "blue"

    @field_validator("extra_requirements")
    @classmethod
    def clean_requirements(cls, value: str) -> str:
        return value.strip()


class AgentOutput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    code: str = Field(default="", max_length=30_000)
    html: str = Field(default="", max_length=30_000)
    explanation: str = Field(default="", max_length=2_000)
    complexity: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def require_artifact(self) -> "AgentOutput":
        if not self.code.strip() and not self.html.strip():
            raise ValueError("模型输出必须包含 code 或 html")
        return self


class JobEvent(BaseModel):
    id: int
    status: str
    message: str
    timestamp: float
    data: dict[str, Any] = Field(default_factory=dict)


class JobPublic(BaseModel):
    id: str
    status: str
    model: str
    created_at: float
    started_at: float | None
    completed_at: float | None
    elapsed_seconds: float
    queue_position: int
    events: list[JobEvent]
    result: dict[str, Any] | None
    error: str | None
