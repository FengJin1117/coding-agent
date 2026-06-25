import pytest

from app.runner import UnsafeCodeError, run_tests, validate_code, validate_html
from app.schemas import CustomTest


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
<head><meta charset="utf-8"><title>安全 HTML</title><style>body{font-family:sans-serif}.box{padding:20px;background:#eef}</style></head>
<body>
<main class="box"><h1>演示</h1><button id="go">开始</button><p id="out">等待</p></main>
<script>
const out = document.getElementById('out');
document.getElementById('go').onclick = () => {
  const values = [5, 1, 3, 2];
  out.textContent = values.sort((a,b) => a - b).join(',');
};
</script>
</body></html>"""


def test_runner_passes_default_and_custom_cases() -> None:
    result = run_tests(
        GOOD_CODE,
        [CustomTest(nums=[5, 1, 8], target=9, expected=[1, 2])],
    )
    assert result.passed == result.total == 6


@pytest.mark.parametrize(
    "code",
    [
        "import os\ndef two_sum(nums, target): return []",
        "def two_sum(nums, target): return open('secret.txt').read()",
        "def two_sum(nums, target): return eval('[]')",
        "def two_sum(nums, target): return __import__('os')",
        "def two_sum(nums, target): return nums.copy()",
    ],
)
def test_runner_rejects_unsafe_code(code: str) -> None:
    with pytest.raises(UnsafeCodeError):
        validate_code(code)


def test_runner_rejects_wrong_function_shape() -> None:
    with pytest.raises(UnsafeCodeError, match="two_sum"):
        validate_code("def solve(values):\n    return []\n")


def test_html_validator_accepts_inline_single_file_html() -> None:
    result = validate_html(GOOD_HTML)
    assert result.passed == result.total


@pytest.mark.parametrize(
    "snippet",
    [
        '<script src="/app.js"></script>',
        '<link href="/style.css" rel="stylesheet">',
        "<script>fetch('/api')</script>",
        "<script>eval('1+1')</script>",
        "<script>Function('return 1')</script>",
        "<script>new WebSocket('ws://example.test')</script>",
        "<script>localStorage.setItem('x','1')</script>",
        "<script>document.cookie='x=1'</script>",
    ],
)
def test_html_validator_rejects_unsafe_patterns(snippet: str) -> None:
    html = f"<!doctype html><html><body><h1>Demo</h1>{snippet}</body></html>" + (" " * 220)
    with pytest.raises(UnsafeCodeError):
        validate_html(html)
