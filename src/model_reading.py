"""Optional model reading of a transcript, under a grant.

The word-counting metrics can't see an answer that doesn't repeat the
question's words. A model can. This module asks Claude Opus 5.5 to judge two
things, each with a quote copied from the transcript:

  1. Uptake: at each change of speaker, does the new turn take up what came before?
  2. Policy duties: for each clause in policies.json, was it agreed, deferred,
     raised but not resolved, or not mentioned?

Then plain code checks every quote really appears, word for word, in the turn
the model named. A judgement whose quote fails the check is discarded and
counted, never used. The model may answer "cant_tell", and that is counted too.

Sealed by default: nothing is sent unless a current grant names the model as
reader, the purpose and an expiry (see seal.py). Run it yourself, from a
terminal, with your own credentials:

    ant auth login            # or: export ANTHROPIC_API_KEY=...
    python -m src.model_reading samples/sample_ethics_session.vtt --grant grant.json

The reading it writes contains quotes, so it stays with the custodian. Only
the content-free summary in it is meant to be shared.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel

from .metrics import impedance_from_parts, impedance_parts
from .policy import load_policies
from .preprocess import add_basic_fields, parse_transcript
from .seal import Grant, check_grant
from .signature import sha256_hex

MODEL = "claude-opus-5-5"


class HandoverJudgement(BaseModel):
    turn: int
    prior_turn: int
    verdict: Literal["takes_up", "does_not", "cant_tell"]
    quote: str        # words copied exactly from `turn`
    prior_quote: str  # words copied exactly from `prior_turn`
    reason: str


class DutyJudgement(BaseModel):
    clause: str
    status: Literal["agreed", "deferred", "raised_not_resolved", "not_mentioned", "cant_tell"]
    turn: Optional[int]
    quote: str        # words copied exactly from `turn`; empty when not_mentioned
    reason: str


class Reading(BaseModel):
    handovers: list[HandoverJudgement]
    duties: list[DutyJudgement]


SYSTEM = """You read meeting transcripts for a research dashboard. You judge two things and nothing else.

Uptake: for each pair you are given, decide whether the later turn takes up what the earlier turn said: answers it, builds on it, disagrees with it, or asks about it. "does_not" means the later turn ignores it or changes the subject. Shared words do not matter; meaning does.

Policy duties: for each clause, decide whether the group agreed to act on it, deferred it, raised it without resolving it, or did not mention it.

Rules:
- Every quote must be copied exactly, character for character, from the turn you name. Short quotes are best: a phrase of 3 to 15 words. A program will check each quote and discard any judgement whose quote is not found.
- If you are not sure, answer "cant_tell". An honest "cant_tell" is better than a confident guess.
- Judge only what is in the transcript. Do not infer what people meant to say."""


def normalise(s: str) -> str:
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return re.sub(r"\s+", " ", s).strip().lower()


def quote_in(quote: str, text: str) -> bool:
    q = normalise(quote)
    return bool(q) and q in normalise(text)


def handover_pairs(df) -> list[tuple[int, int]]:
    """1-based (turn, prior_turn) pairs where the speaker changes."""
    sp = df["speaker"].tolist()
    return [(i + 1, i) for i in range(1, len(sp)) if sp[i] != sp[i - 1] or sp[i] == "Unknown"]


def build_prompt(df, policies: dict) -> str:
    turns = "\n".join(f"T{i + 1} [{r.speaker}]: {r.text}" for i, r in enumerate(df.itertuples()))
    pairs = ", ".join(f"(T{a} after T{b})" for a, b in handover_pairs(df))
    clauses = "\n".join(f"- {cid}: {meta['text']}" for corpus in policies.values() for cid, meta in corpus.items())
    return (f"<transcript>\n{turns}\n</transcript>\n\n"
            f"Judge uptake for each of these pairs: {pairs}\n\n"
            f"Judge each policy clause:\n{clauses}")


def verify(reading: Reading, df) -> dict:
    """Plain-code check of every quote. Returns kept judgements and counts."""
    texts = df["text"].astype(str).tolist()
    get = lambda n: texts[n - 1] if n and 1 <= n <= len(texts) else ""
    kept_h, dropped_h = [], 0
    for h in reading.handovers:
        ok = quote_in(h.quote, get(h.turn)) and quote_in(h.prior_quote, get(h.prior_turn))
        if ok or h.verdict == "cant_tell":
            kept_h.append(h)
        else:
            dropped_h += 1
    kept_d, dropped_d = [], 0
    for d in reading.duties:
        ok = d.status in ("not_mentioned", "cant_tell") or quote_in(d.quote, get(d.turn or 0))
        kept_d.append(d) if ok else None
        dropped_d += not ok
    return {"handovers": kept_h, "duties": kept_d, "dropped_handovers": dropped_h, "dropped_duties": dropped_d}


def summarise(checked: dict, df) -> dict:
    """The content-free part of a reading: counts and derived values only."""
    hs = checked["handovers"]
    yes = sum(h.verdict == "takes_up" for h in hs)
    no = sum(h.verdict == "does_not" for h in hs)
    cant = sum(h.verdict == "cant_tell" for h in hs)
    parts = impedance_parts(df)
    model_uptake = yes / (yes + no) if (yes + no) else None
    c2_model = (impedance_from_parts(model_uptake, parts["clarity"], parts["unanswered_rate"])
                if model_uptake is not None else None)
    return {
        "handovers_judged": len(hs), "takes_up": yes, "does_not": no, "cant_tell": cant,
        "dropped_for_unverified_quote": checked["dropped_handovers"] + checked["dropped_duties"],
        "uptake_model": model_uptake, "uptake_word_overlap": parts["uptake"],
        "c2_with_model_uptake": c2_model,
        "duties": {d.clause: d.status for d in checked["duties"]},
    }


def read(path: Path, grant: Grant, policies_path: str = "policies.json", client=None) -> dict:
    data = path.read_bytes()
    df = add_basic_fields(parse_transcript(data, path.suffix))
    policies, policies_raw = load_policies(policies_path)
    check_grant(grant, reader=MODEL)  # checked at the moment of action, before any client exists

    if client is None:
        import anthropic
        client = anthropic.Anthropic()
    response = client.beta.messages.parse(
        model=MODEL,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "high"},
        system=SYSTEM,
        messages=[{"role": "user", "content": build_prompt(df, policies)}],
        output_format=Reading,
    )
    if response.stop_reason == "refusal" or response.parsed_output is None:
        raise RuntimeError(f"No reading: stop_reason={response.stop_reason}")

    checked = verify(response.parsed_output, df)
    return {
        "input_hash": sha256_hex(data),
        "policy_version": sha256_hex(policies_raw),
        "model_version": getattr(response, "model", MODEL),
        "grant": {"reader": grant.reader, "purpose": grant.purpose, "expires": grant.expires},
        "summary": summarise(checked, df),  # content-free: shareable
        "judgements": {  # contains quotes: stays with the custodian
            "handovers": [h.model_dump() for h in checked["handovers"]],
            "duties": [d.model_dump() for d in checked["duties"]],
        },
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("transcript", type=Path)
    ap.add_argument("--grant", type=Path, help="grant JSON written by the custodian (see grant.example.json)")
    ap.add_argument("--out", type=Path, help="where to write the reading (it contains quotes)")
    args = ap.parse_args(argv)
    grant = Grant.load(args.grant) if args.grant else None
    try:
        result = read(args.transcript, grant)
    except PermissionError as e:
        print(e, file=sys.stderr)
        return 2
    out = json.dumps(result, indent=2, ensure_ascii=False)
    if args.out:
        args.out.write_text(out, encoding="utf-8")
        print(json.dumps(result["summary"], indent=2))
    else:
        print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
