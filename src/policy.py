"""Policy → Practice delta (PPΔ), keyword baseline.

This is a keyword matcher: it says a duty was "addressed" when the duty's name
and enough synonyms appear, whether or not anyone agreed to do anything. Treat
it as a baseline. The optional model reading (model_reading.py) judges each
duty with a quoted turn, and says when it can't tell.
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd


def load_policies(path: str = "policies.json") -> tuple[dict, bytes]:
    raw = Path(path).read_bytes()
    return json.loads(raw), raw


def pp_delta(df: pd.DataFrame, policies: dict) -> dict:
    text = " ".join(df["text"].astype(str)).lower()
    out = {}
    for _corpus, clauses in policies.items():
        for cid, meta in clauses.items():
            score = 0.35 if meta["duty"].replace("_", " ") in text else 0.0
            score += 0.2 * sum(syn.lower() in text for syn in meta.get("synonyms", []))
            status = "addressed" if score >= 0.7 else "ambiguous" if score >= 0.4 else "not mentioned"
            out[cid] = {"duty": meta["duty"], "status": status, "score": round(min(0.99, score), 2)}
    return out
