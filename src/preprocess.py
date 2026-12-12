"""Transcript parsing, entirely in memory.

Nothing in this module writes to disk. An uploaded transcript is read from
bytes, turned into turns, and dropped when the session ends (Glyphonics paper,
Layer 1: "the system never stores raw text"; Sovereign Opacity: default sealed).
"""
from __future__ import annotations

import io
import re
from typing import Optional

import pandas as pd

_TIMING = re.compile(r"^\s*(\d{1,2}:)?\d{1,2}:\d{2}[.,]\d{1,3}\s*-->\s*(\d{1,2}:)?\d{1,2}:\d{2}[.,]\d{1,3}")
_SPEAKER = re.compile(r"^\s*([A-Za-z][A-Za-z0-9_ '\-]{0,40}):\s*(.*)$")
_ANNOTATION = re.compile(r"\[[^\]]*\]")  # [inaudible], [crosstalk]: not speech


def clean_text(t: str) -> str:
    """Strip simple tags and compress whitespace."""
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _split_speaker(text: str) -> tuple[str, str]:
    m = _SPEAKER.match(text)
    return (m.group(1).strip(), m.group(2).strip()) if m else ("Unknown", text.strip())


def _to_seconds(stamp: Optional[str]) -> Optional[float]:
    if not stamp:
        return None
    parts = stamp.replace(",", ".").split(":")
    try:
        parts = [float(p) for p in parts]
    except ValueError:
        return None
    while len(parts) < 3:
        parts.insert(0, 0.0)
    h, m, s = parts
    return h * 3600 + m * 60 + s


def _parse_cues(text: str) -> list[dict]:
    """Parse WebVTT or SRT cues: a timing line followed by text lines."""
    rows, start, end, buf = [], None, None, []

    def flush():
        if start is not None and buf:
            spk, body = _split_speaker(" ".join(buf))
            rows.append({"ts_start": start, "ts_end": end, "speaker": spk, "text": clean_text(body)})

    for line in text.splitlines():
        if _TIMING.match(line):
            flush()
            a, b = [x.strip().split(" ")[0] for x in line.split("-->")]
            start, end, buf = a, b, []
        elif not line.strip():
            flush()
            start, buf = None, []
        elif start is not None:
            buf.append(line.strip())
    flush()
    return rows


def parse_transcript(data: bytes, suffix: str) -> pd.DataFrame:
    """Parse transcript bytes (.vtt, .srt or .txt) into turns.

    Columns: ts_start, ts_end, speaker, text.
    """
    text = data.decode("utf-8", errors="ignore")
    suffix = suffix.lower()
    if suffix in (".vtt", ".srt") or _TIMING.search(text):
        rows = _parse_cues(text)
    else:
        rows = []
        for line in text.splitlines():
            if line.strip():
                spk, body = _split_speaker(line)
                rows.append({"ts_start": None, "ts_end": None, "speaker": spk, "text": clean_text(body)})
    df = pd.DataFrame(rows, columns=["ts_start", "ts_end", "speaker", "text"])
    return df[df["text"].str.len() > 0].reset_index(drop=True)


def add_basic_fields(df: pd.DataFrame) -> pd.DataFrame:
    """Add duration_s (0.0 when unknown) and tokens (whitespace count, annotations removed)."""
    df = df.copy()
    starts = df["ts_start"].map(_to_seconds)
    ends = df["ts_end"].map(_to_seconds)
    df["duration_s"] = [max(0.0, b - a) if a is not None and b is not None else 0.0 for a, b in zip(starts, ends)]
    df["tokens"] = df["text"].astype(str).map(lambda t: len(_ANNOTATION.sub(" ", t).split()))
    return df


def load_mentimeter_csv(data: bytes) -> pd.DataFrame:
    """Read a Mentimeter CSV export from bytes; empty frame on failure."""
    try:
        return pd.read_csv(io.BytesIO(data))
    except Exception:
        return pd.DataFrame()
