import pytest

from scripts.check_mutants import problem

ALL_CAUGHT = {"total": 6, "killed": 6, "survived": 0, "no_tests": 0, "suspicious": 0}


def test_all_bugs_caught_is_fine() -> None:
    assert problem(ALL_CAUGHT) is None


def test_no_code_yet_is_fine() -> None:
    assert problem(dict.fromkeys(ALL_CAUGHT, 0)) is None


@pytest.mark.parametrize("escape", ["survived", "no_tests", "suspicious"])
def test_one_escaped_bug_is_a_problem(escape: str) -> None:
    message = problem(ALL_CAUGHT | {"killed": 5, escape: 1})

    assert message is not None
    assert "1 of 6" in message
