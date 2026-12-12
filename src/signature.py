"""The Mnemonic Signature: content-free by construction.

What leaves the dashboard is derived signal and a hash, never the words
(Glyphonics paper, Layers 1 and 4). The signature carries the fields the
paper's audit ledger asks for: the policy version in force, the engine and
model versions, and a hash of the input. It carries no text and no names.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

ENGINE_VERSION = "mdd-0.2.0"
FORBIDDEN_KEYS = {"text", "speaker", "speakers_named", "quote", "quotes", "transcript"}


def sha256_hex(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def build_signature(*, input_bytes: bytes, policies_bytes: bytes, turns: int, speakers: int,
                    metrics: dict, parts: dict, pp_delta: dict, model: str | None = None,
                    mentimeter: dict | None = None) -> dict:
    sig = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "engine_version": ENGINE_VERSION,
        "model_version": model,  # None: no model read this session
        "policy_version": sha256_hex(policies_bytes),
        "input_hash": sha256_hex(input_bytes),
        "session": {"turns": int(turns), "speakers": int(speakers)},
        "metrics": {k: round(float(v), 4) for k, v in metrics.items()},
        "impedance_parts": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in parts.items()},
        "pp_delta": {k: {"duty": v["duty"], "status": v["status"]} for k, v in pp_delta.items()},
        "mentimeter": mentimeter,
    }
    assert_content_free(sig)
    return sig


def assert_content_free(obj, path: str = "") -> None:
    """Fail loudly if a key that could carry words or names appears anywhere."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in FORBIDDEN_KEYS:
                raise ValueError(f"signature would carry content at {path}/{k}")
            assert_content_free(v, f"{path}/{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            assert_content_free(v, f"{path}[{i}]")


def to_json(sig: dict) -> str:
    return json.dumps(sig, indent=2, sort_keys=True, ensure_ascii=False)
