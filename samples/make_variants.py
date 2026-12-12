"""Regenerate the two stress-test variants from the baseline transcript.

Until December 2026 the role-swapped and polarity-flipped samples were
byte-for-byte copies of sample_ethics_session.vtt, so those two tests never
ran. This script makes them real and reproducible:

  counterfactual   swaps role pairs (Skeptic <-> Innovator, Teacher <-> Student,
                   Facilitator <-> Policy-Maker) and "AI" <-> "human" terms
  metric_inverse   flips evaluative words (clear <-> unclear, agree <-> disagree ...)
  inverse          the same turns in reverse order, as valid WebVTT (the earlier file
                   reversed every line, so cues began with their text and no parser read it)

Timings and cue numbers are left as they are. Run from the repository root:

    python samples/make_variants.py
"""
from __future__ import annotations

import re
from pathlib import Path

HERE = Path(__file__).parent
BASE = HERE / "sample_ethics_session.vtt"

ROLE_SWAP = {"Skeptic": "Innovator", "Innovator": "Skeptic", "Teacher": "Student", "Student": "Teacher",
             "Facilitator": "Policy-Maker", "Policy-Maker": "Facilitator"}
TERM_SWAP = {"AI": "human", "human": "AI", "bot": "person", "person": "bot",
             "chatbot": "teacher", "teacher": "chatbot"}
POLARITY = {"clear": "unclear", "unclear": "clear", "good": "bad", "bad": "good", "agree": "disagree",
            "disagree": "agree", "agreed": "rejected", "safe": "unsafe", "unsafe": "safe",
            "better": "worse", "worse": "better", "yes": "no", "no": "yes", "helpful": "harmful",
            "harmful": "helpful", "trust": "distrust", "support": "undermine", "progress": "regression",
            "accessible": "inaccessible", "fair": "unfair", "complete": "incomplete", "like": "dislike",
            "possible": "impossible", "explainable": "unexplainable", "easy": "hard", "concrete": "vague"}


def _swap_words(text: str, table: dict[str, str]) -> str:
    def repl(m: re.Match) -> str:
        w = m.group(0)
        out = table.get(w) or table.get(w.lower())
        if out is None:
            return w
        return out[0].upper() + out[1:] if w[0].isupper() and not w.isupper() else out
    pattern = r"\b(" + "|".join(sorted(map(re.escape, table), key=len, reverse=True)) + r")\b"
    return re.sub(pattern, repl, text, flags=re.IGNORECASE)


def _map_text_lines(vtt: str, fn) -> str:
    out = []
    for line in vtt.splitlines():
        is_text = line.strip() and "-->" not in line and line.strip() != "WEBVTT" and not line.strip().isdigit()
        out.append(fn(line) if is_text else line)
    return "\n".join(out) + "\n"


def counterfactual(vtt: str) -> str:
    def fn(line: str) -> str:
        m = re.match(r"^([A-Za-z\-]+):(.*)$", line)
        if m and m.group(1) in ROLE_SWAP:
            return ROLE_SWAP[m.group(1)] + ":" + _swap_words(m.group(2), TERM_SWAP)
        return _swap_words(line, TERM_SWAP)
    return _map_text_lines(vtt, fn)


def metric_inverse(vtt: str) -> str:
    def fn(line: str) -> str:
        m = re.match(r"^([A-Za-z\-]+:)(.*)$", line)
        return m.group(1) + _swap_words(m.group(2), POLARITY) if m else _swap_words(line, POLARITY)
    return _map_text_lines(vtt, fn)


def inverse(vtt: str) -> str:
    blocks = [b.strip().splitlines() for b in vtt.split("\n\n")[1:] if b.strip()]
    texts = [b[2:] for b in blocks][::-1]
    out = ["WEBVTT", ""]
    for b, t in zip(blocks, texts):
        out += b[:2] + t + [""]
    return "\n".join(out)


if __name__ == "__main__":
    base = BASE.read_text(encoding="utf-8")
    (HERE / "sample_ethics_counterfactual.vtt").write_text(counterfactual(base), encoding="utf-8")
    (HERE / "sample_ethics_metric_inverse.vtt").write_text(metric_inverse(base), encoding="utf-8")
    (HERE / "sample_ethics_inverse.vtt").write_text(inverse(base), encoding="utf-8")
    print("Wrote the counterfactual, metric_inverse and inverse samples")
