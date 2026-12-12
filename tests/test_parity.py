"""The page (docs/js/engine.js) and the Python reference (src/) must agree."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from src.metrics import energy_E, impact_I, impedance_from_parts, impedance_parts, per_block_timeline, symbolic_coherence_s
from src.policy import load_policies, pp_delta
from src.preprocess import add_basic_fields, parse_transcript

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = sorted((ROOT / "samples").glob("*.vtt"))
NODE = shutil.which("node")


def python_numbers(path):
    df = add_basic_fields(parse_transcript(path.read_bytes(), path.suffix))
    E, s, parts = energy_E(df), symbolic_coherence_s(df), impedance_parts(df)
    c2 = impedance_from_parts(parts["uptake"], parts["clarity"], parts["unanswered_rate"])
    policies, _ = load_policies(ROOT / "policies.json")
    return {"turns": len(df), "E": E, "s": s, "c2": c2, "I": impact_I(E, s, c2), "parts": parts,
            "timeline": per_block_timeline(df).to_dict("records"), "delta": pp_delta(df, policies)}


@pytest.mark.skipif(NODE is None, reason="node is not installed")
@pytest.mark.parametrize("path", SAMPLES, ids=lambda p: p.name)
def test_browser_engine_matches_python(path):
    js = json.loads(subprocess.run([NODE, str(ROOT / "tests" / "parity.mjs"), str(path)],
                                   capture_output=True, text=True, check=True).stdout)
    py = python_numbers(path)
    assert js["turns"] == py["turns"]
    for k in ("E", "s", "c2", "I"):
        assert js[k] == pytest.approx(py[k], abs=1e-9), k
    for k, v in py["parts"].items():
        assert js["parts"][k] == pytest.approx(v, abs=1e-9), k
    assert len(js["timeline"]) == len(py["timeline"])
    for a, b in zip(js["timeline"], py["timeline"]):
        for k in ("E", "s", "c2", "I"):
            assert a[k] == pytest.approx(b[k], abs=1e-9)
    assert js["delta"] == py["delta"]


def test_site_serves_the_same_samples_and_policies():
    for p in list(SAMPLES) + [ROOT / "samples" / "sample_mentimeter.csv"]:
        assert (ROOT / "docs" / "samples" / p.name).read_bytes() == p.read_bytes(), p.name
    assert (ROOT / "docs" / "policies.json").read_bytes() == (ROOT / "policies.json").read_bytes()
