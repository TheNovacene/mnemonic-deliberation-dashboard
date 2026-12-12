"""Checks that run without a model or an API key. Nothing is spent."""
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.metrics import connection_c2, energy_E, impact_I, symbolic_coherence_s
from src.model_reading import Reading, build_prompt, quote_in, read, summarise, verify
from src.policy import load_policies
from src.preprocess import add_basic_fields, parse_transcript
from src.seal import Grant, SealedError, check_grant
from src.signature import assert_content_free, build_signature

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples"

CONNECTED = b"""Amira: Why do our feedback cycles never change anything in the classroom?
Ben: What happens to the feedback after it is written up?
Amira: The feedback goes into a termly report that nobody opens.
Ben: So the feedback is captured but never returned to the learners?
Cara: Learners told me the same. They asked what happened to their survey feedback.
Ben: Could we close the loop with a short note to learners each half term?
Cara: A half-termly note works if each feedback point links to one visible change.
Amira: Then the report becomes the note, written for learners."""

MISREAD = b"""Amira: Why do our feedback cycles never change anything in the classroom?
Ben: Sorry, what do you mean by feedback cycles?
Amira: The termly process. Surveys, reports, that whole cycle.
Ben: I don't understand, which surveys are those?
Cara: Honestly the timetable is the bigger issue. Rooms keep double booking.
Amira: That doesn't make sense, I was talking about reports.
Ben: Could you rephrase the question?
Cara: Thursdays are the real bottleneck for everyone."""


def frame(b: bytes, suffix=".txt"):
    return add_basic_fields(parse_transcript(b, suffix))


def test_impedance_points_the_right_way():
    good, bad = frame(CONNECTED), frame(MISREAD)
    assert connection_c2(good) < connection_c2(bad), "a connected conversation must have lower impedance"
    Ig = impact_I(energy_E(good), symbolic_coherence_s(good), connection_c2(good))
    Ib = impact_I(energy_E(bad), symbolic_coherence_s(bad), connection_c2(bad))
    assert Ig > Ib, "lower impedance must leave more impact"


def test_impact_is_not_capped():
    assert impact_I(0.9, 0.9, 0.05) > 1


def test_vtt_parses_speakers_and_timings():
    df = frame((SAMPLES / "sample_ethics_session.vtt").read_bytes(), ".vtt")
    assert len(df) == 48
    assert df.loc[0, "speaker"] == "Facilitator"
    assert df["duration_s"].sum() > 0


def test_parsing_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    frame((SAMPLES / "sample_ethics_session.vtt").read_bytes(), ".vtt")
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("variant", ["counterfactual", "metric_inverse", "inverse", "noise_injected"])
def test_stress_variants_differ_from_baseline(variant):
    base = (SAMPLES / "sample_ethics_session.vtt").read_bytes()
    assert (SAMPLES / f"sample_ethics_{variant}.vtt").read_bytes() != base


def test_signature_is_content_free():
    data = (SAMPLES / "sample_ethics_session.vtt").read_bytes()
    df = frame(data, ".vtt")
    pol, raw = load_policies(str(ROOT / "policies.json"))
    from src.metrics import impedance_parts
    from src.policy import pp_delta
    sig = build_signature(input_bytes=data, policies_bytes=raw, turns=len(df), speakers=df["speaker"].nunique(),
                          metrics={"E": 0.5, "s": 0.4, "c2": 0.8, "I": 0.25}, parts=impedance_parts(df),
                          pp_delta=pp_delta(df, pol))
    blob = json.dumps(sig).lower()
    for word in ["facilitator", "transparency is a duty", "notice"]:
        assert word not in blob
    assert sig["input_hash"].startswith("sha256:") and sig["policy_version"].startswith("sha256:")
    with pytest.raises(ValueError):
        assert_content_free({"x": {"quote": "words"}})


GRANT = Grant(custodian="K", reader="claude-opus-5-5", purpose="test", action="model.submit",
              expires="2030-01-01T00:00:00Z")


def test_seal_refuses_without_a_current_grant():
    with pytest.raises(SealedError):
        check_grant(None, "claude-opus-5-5")
    with pytest.raises(SealedError):
        check_grant(GRANT, "another-model")
    expired = Grant(**{**GRANT.__dict__, "expires": "2020-01-01T00:00:00Z"})
    with pytest.raises(SealedError):
        check_grant(expired, "claude-opus-5-5", now=datetime(2026, 1, 1, tzinfo=timezone.utc))
    assert check_grant(GRANT, "claude-opus-5-5") is GRANT


def test_sealed_transcript_never_reaches_a_client():
    class Boom:
        def __getattr__(self, _):
            raise AssertionError("a model was called without a grant")
    with pytest.raises(SealedError):
        read(SAMPLES / "sample_ethics_session.vtt", None, str(ROOT / "policies.json"), client=Boom())


def test_quote_check_discards_invented_quotes():
    df = frame(CONNECTED)
    reading = Reading.model_validate({
        "handovers": [
            {"turn": 2, "prior_turn": 1, "verdict": "takes_up", "quote": "What happens to the feedback",
             "prior_quote": "feedback cycles never change", "reason": "asks about it"},
            {"turn": 5, "prior_turn": 4, "verdict": "takes_up", "quote": "words nobody said",
             "prior_quote": "captured", "reason": "invented"},
            {"turn": 6, "prior_turn": 5, "verdict": "cant_tell", "quote": "", "prior_quote": "", "reason": "?"},
        ],
        "duties": [
            {"clause": "TRANSPARENCY_2A", "status": "agreed", "turn": 3, "quote": "a plain-language notice",
             "reason": "invented"},
            {"clause": "DATA_GOVERNANCE_1C", "status": "not_mentioned", "turn": None, "quote": "", "reason": ""},
        ],
    })
    checked = verify(reading, df)
    assert checked["dropped_handovers"] == 1 and checked["dropped_duties"] == 1
    s = summarise(checked, df)
    assert s["takes_up"] == 1 and s["cant_tell"] == 1 and s["dropped_for_unverified_quote"] == 2
    assert quote_in("i don’t understand", "Ben: I don't  understand, which")


def test_model_reading_with_a_scripted_client():
    """The whole path with a stand-in for the model, under a grant."""
    path = SAMPLES / "sample_ethics_session.vtt"
    df = frame(path.read_bytes(), ".vtt")
    t2 = df.loc[1, "text"]
    parsed = Reading.model_validate({
        "handovers": [{"turn": 2, "prior_turn": 1, "verdict": "takes_up", "quote": t2[:20],
                       "prior_quote": df.loc[0, "text"][:20], "reason": "builds on it"}],
        "duties": []})
    calls = {}

    class Messages:
        def parse(self, **kw):
            calls.update(kw)
            return SimpleNamespace(stop_reason="end_turn", parsed_output=parsed, model=kw["model"])

    client = SimpleNamespace(beta=SimpleNamespace(messages=Messages()))
    out = read(path, GRANT, str(ROOT / "policies.json"), client=client)
    assert calls["model"] == "claude-opus-5-5"
    assert "T2 [Teacher]" in calls["messages"][0]["content"]
    assert out["summary"]["takes_up"] == 1
    assert_content_free(out["summary"])
