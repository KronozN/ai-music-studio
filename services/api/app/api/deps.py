from typing import Annotated

from fastapi import Header


def get_actor(x_actor: Annotated[str | None, Header()] = None) -> str:
    # PLACEHOLDER: there is no authentication yet, so this is only a label for the audit log.
    # Anyone can send any value. Replace with the verified user (e.g. a Supabase JWT subject).
    value = (x_actor or "").strip()
    return value[:120] if len(value) >= 2 else "anonymous"