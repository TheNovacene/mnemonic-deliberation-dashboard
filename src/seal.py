"""A grant, in the shape of Sovereign Opacity (The Right to Be Unread).

    default = sealed
    custodian = author
    permit model.submit(passage) when grant(reader, purpose, model).is_current
    check grant at action
    release passage only

A transcript is sealed by default. It is sent to a model only when the
custodian has written a grant that names the reader (the model), the purpose
and an expiry, and the grant is checked at the moment of sending. See
https://github.com/TheNovacene/agent-boundary-experiments/blob/main/seal/README.md
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


class SealedError(PermissionError):
    """Raised when there is no current grant for this reader and purpose."""


@dataclass(frozen=True)
class Grant:
    custodian: str
    reader: str       # the model id, e.g. "claude-opus-5-5"
    purpose: str      # e.g. "read uptake and policy duties for the MDD"
    action: str       # "model.submit"
    expires: str      # ISO 8601, UTC

    @classmethod
    def load(cls, path: str | Path) -> "Grant":
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(**{k: d[k] for k in ("custodian", "reader", "purpose", "action", "expires")})

    def is_current(self, now: datetime | None = None) -> bool:
        now = now or datetime.now(timezone.utc)
        exp = datetime.fromisoformat(self.expires.replace("Z", "+00:00"))
        return now < exp


def check_grant(grant: Grant | None, reader: str, action: str = "model.submit",
                now: datetime | None = None) -> Grant:
    """Check the grant at the moment of action. Returns it, or raises SealedError."""
    if grant is None:
        raise SealedError("Sealed: no grant. The custodian must write one before any model reads this.")
    if grant.action != action:
        raise SealedError(f"Sealed: the grant is for {grant.action!r}, not {action!r}.")
    if grant.reader != reader:
        raise SealedError(f"Sealed: the grant names {grant.reader!r} as reader, not {reader!r}.")
    if not grant.purpose.strip():
        raise SealedError("Sealed: the grant names no purpose.")
    if not grant.is_current(now):
        raise SealedError(f"Sealed: the grant expired at {grant.expires}.")
    return grant
