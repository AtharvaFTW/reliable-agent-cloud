"""The hash that stands in the event log in place of a text."""

import hmac
from hashlib import sha256
from uuid import UUID


def text_hash(secret_key: bytes, tenant_id: UUID, text: str) -> str:
    """Without the secret key, nobody can guess the text from this hash."""
    if len(secret_key) < 32:
        raise ValueError("The secret key needs at least 32 bytes.")
    return hmac.new(secret_key, tenant_id.bytes + text.encode(), sha256).hexdigest()
