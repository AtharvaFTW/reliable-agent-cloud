"""The hash of a text stays in the event log forever, so it must not give the text away."""

import hashlib
from uuid import UUID

import pytest

from agentcloud.core.text_hash import text_hash

KEY = b"k" * 32
MAYA, OMAR = UUID(int=1), UUID(int=2)
TEXT = "My door code is 482913"


def test_the_recipe_does_not_change() -> None:
    assert text_hash(KEY, MAYA, TEXT) == (
        "f5ed02b047cf1abf9314db08bccbf56750354a181fc892f2158944e1777ccd25"
    )


def test_i10_erased_text_cannot_be_guessed() -> None:
    stolen = text_hash(KEY, MAYA, TEXT)
    assert stolen != hashlib.sha256(TEXT.encode()).hexdigest()
    assert stolen != text_hash(b"x" * 32, MAYA, TEXT)


@pytest.mark.parametrize("key", [b"", b"k" * 31], ids=["empty", "too_short"])
def test_i10_weak_key_is_refused(key: bytes) -> None:
    with pytest.raises(ValueError, match=r"^The secret key needs at least 32 bytes\.$"):
        text_hash(key, MAYA, TEXT)


def test_i8_same_text_has_a_different_hash_for_each_tenant() -> None:
    assert text_hash(KEY, MAYA, TEXT) != text_hash(KEY, OMAR, TEXT)
