from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.schemas import CustomTest


class UnsafeCodeError(ValueError):
    """Generated code violates the MVP safety policy."""


@dataclass
class TestResult:
    passed: int
    total: int
    cases: list[dict[str, Any]]
    stdout: str = ""


@dataclass
class HtmlValidationResult:
    passed: int
    total: int
    cases: list[dict[str, Any]]


BLOCKED_NAMES = {
    "__import__",
    "breakpoint",
    "compile",
    "eval",
    "exec",
    "globals",
    "help",
    "input",
    "locals",
    "open",
    "print",
    "setattr",
    "getattr",
    "delattr",
    "vars",
}

BLOCKED_NODES = (
    ast.Import,
    ast.ImportFrom,
    ast.Attribute,
    ast.ClassDef,
    ast.AsyncFunctionDef,
    ast.Lambda,
    ast.With,
    ast.AsyncWith,
    ast.Try,
    ast.Raise,
    ast.Global,
    ast.Nonlocal,
    ast.Delete,
    ast.Yield,
    ast.YieldFrom,
    ast.Await,
)


DEFAULT_TESTS = [
    CustomTest(nums=[2, 7, 11, 15], target=9, expected=[0, 1]),
    CustomTest(nums=[3, 3], target=6, expected=[0, 1]),
    CustomTest(nums=[-3, 4, 3, 90], target=0, expected=[0, 2]),
    CustomTest(nums=[0, 4, 3, 0], target=0, expected=[0, 3]),
    CustomTest(nums=[1, 2, 3], target=99, expected=None),
]


def validate_code(code: str) -> None:
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        raise UnsafeCodeError(f"生成代码存在语法错误：第 {exc.lineno} 行") from exc

    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
    if len(tree.body) != 1 or len(functions) != 1 or functions[0].name != "two_sum":
        raise UnsafeCodeError("代码只能包含一个名为 two_sum 的函数")
    function = functions[0]
    if function.decorator_list or len(function.args.args) != 2:
        raise UnsafeCodeError("two_sum 必须接收 nums 和 target 两个参数，且不能使用装饰器")

    for node in ast.walk(tree):
        if isinstance(node, BLOCKED_NODES):
            raise UnsafeCodeError(f"不允许使用语法：{type(node).__name__}")
        if isinstance(node, ast.Name):
            if node.id in BLOCKED_NAMES or node.id.startswith("__"):
                raise UnsafeCodeError(f"不允许使用名称：{node.id}")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name):
                raise UnsafeCodeError("只允许调用安全的内置函数")
            if node.func.id not in {"enumerate", "len", "range", "list", "dict", "set", "tuple", "abs"}:
                raise UnsafeCodeError(f"不允许调用函数：{node.func.id}")


def _canonical_expected(test: CustomTest) -> list[int] | None:
    if test.expected is not None:
        return test.expected
    for left in range(len(test.nums)):
        for right in range(left + 1, len(test.nums)):
            if test.nums[left] + test.nums[right] == test.target:
                return [left, right]
    return None


def run_tests(code: str, custom_tests: list[CustomTest], timeout: float = 3.0) -> TestResult:
    validate_code(code)
    tests = DEFAULT_TESTS + custom_tests
    serializable = [
        {"nums": test.nums, "target": test.target, "expected": _canonical_expected(test)}
        for test in tests
    ]
    harness = f"""
import json

TESTS = {serializable!r}
results = []
for case in TESTS:
    actual = two_sum(list(case["nums"]), case["target"])
    expected = case["expected"]
    valid = False
    if expected is None:
        valid = actual is None or actual == []
    elif isinstance(actual, (list, tuple)) and len(actual) == 2:
        i, j = actual
        valid = (
            isinstance(i, int) and isinstance(j, int) and i != j
            and 0 <= i < len(case["nums"]) and 0 <= j < len(case["nums"])
            and case["nums"][i] + case["nums"][j] == case["target"]
        )
    results.append({{"nums": case["nums"], "target": case["target"], "actual": actual, "passed": valid}})
print(json.dumps(results, ensure_ascii=False))
"""

    with tempfile.TemporaryDirectory(prefix="coding-agent-") as temp_dir:
        script = Path(temp_dir) / "solution.py"
        script.write_text(code + "\n" + harness, encoding="utf-8")
        clean_env = {
            "PATH": os.environ.get("PATH", ""),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
            "PYTHONIOENCODING": "utf-8",
            "PYTHONUTF8": "1",
        }
        try:
            completed = subprocess.run(
                [sys.executable, "-I", str(script)],
                cwd=temp_dir,
                env=clean_env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("生成代码执行超过 3 秒限制") from exc

    if completed.returncode != 0:
        detail = completed.stderr.strip().splitlines()[-1] if completed.stderr.strip() else "未知错误"
        raise RuntimeError(f"生成代码运行失败：{detail[:200]}")
    output = completed.stdout.strip()
    if len(output) > 20_000:
        raise RuntimeError("生成代码输出超过限制")
    try:
        cases = json.loads(output)
    except json.JSONDecodeError as exc:
        raise RuntimeError("测试执行器无法解析生成代码的输出") from exc
    passed = sum(1 for case in cases if case.get("passed"))
    return TestResult(passed=passed, total=len(cases), cases=cases, stdout=output[:500])


BLOCKED_HTML_PATTERNS = {
    "外链脚本": r"<script\b[^>]*\bsrc\s*=",
    "外链样式": r"<link\b[^>]*\bhref\s*=",
    "网络地址": r"https?://|(?:src|href)\s*=\s*['\"]//|['\"]//[A-Za-z0-9]",
    "fetch 网络请求": r"\bfetch\s*\(",
    "XMLHttpRequest": r"\bXMLHttpRequest\b",
    "WebSocket": r"\bWebSocket\b",
    "eval": r"\beval\s*\(",
    "Function 构造器": r"\b(?:new\s+)?Function\s*\(",
    "动态 import": r"\bimport\s*\(",
    "localStorage": r"\blocalStorage\b",
    "sessionStorage": r"\bsessionStorage\b",
    "document.cookie": r"\bdocument\s*\.\s*cookie\b",
    "sendBeacon": r"\bsendBeacon\b",
    "iframe": r"<iframe\b",
    "object/embed": r"<(?:object|embed)\b",
    "form": r"<form\b",
    "base": r"<base\b",
}


def validate_html(html: str) -> HtmlValidationResult:
    text = html.strip()
    if len(text) < 200:
        raise UnsafeCodeError("生成的 HTML 太短，无法作为可演示作品")
    if len(text) > 30_000:
        raise UnsafeCodeError("生成的 HTML 超过 30000 字符限制")
    if not re.search(r"<!doctype html|<html\b", text, re.IGNORECASE):
        raise UnsafeCodeError("生成结果必须是完整的单文件 HTML")
    if not re.search(r"<script\b", text, re.IGNORECASE):
        raise UnsafeCodeError("视觉化案例必须包含内联 JavaScript 交互")

    cases: list[dict[str, Any]] = []
    for name, pattern in BLOCKED_HTML_PATTERNS.items():
        flags = 0 if name == "Function 构造器" else re.IGNORECASE
        matched = re.search(pattern, text, flags) is not None
        cases.append({"name": name, "passed": not matched})
        if matched:
            raise UnsafeCodeError(f"HTML 安全检查失败：禁止使用{name}")

    cases.append({"name": "完整 HTML", "passed": True})
    cases.append({"name": "内联交互脚本", "passed": True})
    return HtmlValidationResult(passed=len(cases), total=len(cases), cases=cases)
