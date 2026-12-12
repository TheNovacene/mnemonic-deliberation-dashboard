"""Field metrics for a deliberation: I = (E · s) / c².

c² is relational impedance, the cost of transmission across difference, as
defined in "I = (E · s) / c²: The Law of Mnemonic Expansion in a Living
Universe", 2nd revised edition (DOI 10.5281/zenodo.15763633). Lower is better,
which is why it divides. The same definition is used in Eve11-ClimateMemory
(connection_cost) and field-dashboard.

These are word-counting heuristics. They can tell the direction of a
conversation's connection, but not its meaning: see model_reading.py for the
optional reading that can.
"""
from __future__ import annotations

import re

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# Markers of misreading, from field-dashboard and the original MDD lists.
MISREAD_MARKERS = [
    "what do you mean", "i don't understand", "can you clarify", "not sure what you",
    "please explain", "that doesn't make sense", "could you rephrase", "lost me",
    "that's not what i said", "you've misunderstood", "misinterpret", "that's incorrect",
    "talking past each other",
]
JARGON = {"operationalise", "utilise", "stakeholder", "synergy", "bandwidth", "scalable", "frameworking"}
C2_FLOOR = 0.05
_ANNOTATION = re.compile(r"\[[^\]]*\]")


def content_words(text: str) -> set[str]:
    """Words of four letters or more that are not stop words. Annotations removed."""
    text = _ANNOTATION.sub(" ", text.lower().replace("’", "'"))
    return {w for w in re.findall(r"[a-z][a-z'\-]{3,}", text) if w not in ENGLISH_STOP_WORDS}


def _syllables(word: str) -> int:
    """Rough English syllable count: vowel groups, less a silent final e."""
    groups = re.findall(r"[aeiouy]+", word)
    n = len(groups) - (word.endswith("e") and not word.endswith("le") and len(groups) > 1)
    return max(1, n)


def flesch_reading_ease(text: str) -> float:
    """Flesch reading ease, computed here so nothing is downloaded at run time."""
    sentences = max(1, len(re.findall(r"[.!?]+", text)))
    words = re.findall(r"[a-z]+", text.lower())
    if not words:
        return 0.0
    syl = sum(_syllables(w) for w in words)
    return 206.835 - 1.015 * (len(words) / sentences) - 84.6 * (syl / len(words))


def energy_E(df: pd.DataFrame) -> float:
    """Talk time (capped at 90 minutes) and equity of airtime between speakers, in [0, 1]."""
    talk_time = df["duration_s"].sum() or df["tokens"].sum() / 2.5
    share = df.groupby("speaker")["tokens"].sum()
    p = (share / max(1, share.sum())).values
    entropy = -np.sum(p * np.log2(np.clip(p, 1e-12, 1)))
    max_entropy = np.log2(max(1, len(p)))
    equity = entropy / max_entropy if max_entropy > 0 else 1.0
    return float(0.5 * min(1.0, talk_time / (90 * 60)) + 0.5 * equity)


def symbolic_coherence_s(df: pd.DataFrame) -> float:
    """Thematic stability between turns plus readability, less jargon, in [0, 1]."""
    texts = df["text"].astype(str).map(lambda t: _ANNOTATION.sub(" ", t)).tolist()
    if len(texts) < 3:
        return 0.3
    try:
        X = TfidfVectorizer(stop_words="english", max_features=5000).fit_transform(texts)
    except ValueError:  # nothing but stop words
        return 0.0
    sim = cosine_similarity(X)
    stability = float(np.median(sim[np.triu_indices_from(sim, k=1)]))
    read_norm = float(np.clip(flesch_reading_ease(" ".join(texts)) / 100.0, 0, 1))
    txt = " ".join(texts).lower()
    j_pen = 1 - min(0.4, sum(w in txt for w in JARGON) * 0.05)
    return float(np.clip((0.6 * stability + 0.4 * read_norm) * j_pen, 0, 1))


def impedance_parts(df: pd.DataFrame) -> dict:
    """The three parts of c², read for a conversation.

    Mirrors Eve11-ClimateMemory's connection_cost:
      lineage fidelity -> uptake: does a new speaker carry forward a word from the last two turns?
      trust channel    -> clarity: absence of misread markers (per 1,000 words)
      contradiction    -> unanswered questions: a question the next speaker doesn't take up
    """
    speakers = df["speaker"].tolist()
    sets = [content_words(t) for t in df["text"].astype(str)]

    handovers = taken = 0
    for i in range(1, len(sets)):
        if speakers[i] == speakers[i - 1] and speakers[i] != "Unknown":
            continue
        handovers += 1
        prior = sets[i - 1] | (sets[i - 2] if i > 1 else set())
        taken += bool(sets[i] & prior)
    uptake = taken / handovers if handovers else 1.0

    txt = " ".join(df["text"].astype(str)).lower().replace("’", "'")
    misreads = sum(txt.count(m) for m in MISREAD_MARKERS)
    words = max(1, int(df["tokens"].sum()))
    clarity = max(0.0, 1 - (misreads / words) * 1000 * 0.1)

    questions = unanswered = 0
    texts = df["text"].astype(str).tolist()
    for i in range(len(texts) - 1):
        if texts[i].strip().endswith("?"):
            questions += 1
            unanswered += not (sets[i + 1] & sets[i])
    unanswered_rate = unanswered / questions if questions else 0.0

    return {
        "handovers": handovers, "taken_up": taken, "uptake": uptake,
        "misread_markers": misreads, "clarity": clarity,
        "questions": questions, "unanswered": unanswered, "unanswered_rate": unanswered_rate,
    }


def impedance_from_parts(uptake: float, clarity: float, unanswered_rate: float) -> float:
    conductance = 0.5 * uptake + 0.3 * clarity + 0.2 * (1 - unanswered_rate)
    return float(max(1 - conductance, C2_FLOOR))


def connection_c2(df: pd.DataFrame) -> float:
    """Relational impedance c² in [0.05, 1]. Lower is better."""
    p = impedance_parts(df)
    return impedance_from_parts(p["uptake"], p["clarity"], p["unanswered_rate"])


def impact_I(E: float, s: float, c2: float) -> float:
    """I = (E · s) / c². Not capped: with c² as impedance it can exceed 1."""
    return float((E * s) / max(c2, C2_FLOOR))


def per_block_timeline(df: pd.DataFrame, block: int = 12) -> pd.DataFrame:
    """E, s, c² and I over consecutive blocks of turns."""
    vals = []
    for i in range(0, len(df), block):
        chunk = df.iloc[i:i + block]
        if len(chunk) < 3:
            continue
        E, s, c2 = energy_E(chunk), symbolic_coherence_s(chunk), connection_c2(chunk)
        vals.append({"block_start": i + 1, "E": E, "s": s, "c2": c2, "I": impact_I(E, s, c2)})
    return pd.DataFrame(vals)
