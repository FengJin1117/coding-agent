import pytest

from app.runner import UnsafeCodeError, run_tests, validate_code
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
