"""Mnemonic Deliberation Dashboard (MDD).

Reads a deliberation transcript in memory and shows the field's state:
E, s, c² (relational impedance, lower is better) and I = (E · s) / c².
Nothing is written to disk. What can leave is a content-free signature.
"""
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from src.metrics import (connection_c2, energy_E, impact_I, impedance_parts,
                         per_block_timeline, symbolic_coherence_s)
from src.policy import load_policies, pp_delta
from src.preprocess import add_basic_fields, load_mentimeter_csv, parse_transcript
from src.signature import build_signature, to_json

INK, ACCENT = "#1d1a2e", "#8a4fbe"
SAMPLES = Path("samples")


def summarise_mentimeter(dfm: pd.DataFrame) -> dict | None:
    """Counts from a Mentimeter export. Heuristic: the audience size of 30 is an assumption."""
    if dfm is None or dfm.empty:
        return None
    cols = {c.lower().strip(): c for c in dfm.columns}
    get = lambda key: dfm[cols[key]] if key in cols else pd.Series(dtype=object)
    votes = float(pd.to_numeric(get("votes"), errors="coerce").fillna(0).sum())
    is_scale = get("type").astype(str).str.contains("scale", case=False, na=False)
    scale_vals = pd.to_numeric(get("top_result")[is_scale], errors="coerce").dropna()
    return {
        "questions": int(len(dfm)),
        "total_votes": int(votes),
        "participation_index": round(min(1.0, votes / 30.0), 3),
        "confidence_mean": round(float(scale_vals.mean()), 3) if len(scale_vals) else None,
    }


st.set_page_config(page_title="Mnemonic Deliberation Dashboard · The Novacene", layout="wide")
st.markdown(
    f"""<p style="letter-spacing:.12em;text-transform:uppercase;font-size:.78rem;color:{ACCENT};margin:0">
    The Novacene · Verse-al research tools</p>""", unsafe_allow_html=True)
st.title("Mnemonic Deliberation Dashboard")
st.markdown(
    "Reads a recorded deliberation and shows the state of its field: **E** energy, **s** symbolic "
    "coherence, **c²** relational impedance and **I** = (E · s) / c². "
    "Reference implementation for the human interpretation surface (Layer 5) in "
    "*Glyphonics and the Next Frontier of Threat Intelligence* "
    "([Zenodo 20233610](https://zenodo.org/records/20233610)).")
st.info(
    "**Maturity: early prototype.** These scores are word-counting heuristics, not verdicts. "
    "They can tell the direction of a conversation's connection but not its meaning. "
    "Your transcript is read in memory and never saved. "
    "[What has and hasn't been tested](https://github.com/TheNovacene/mnemonic-deliberation-dashboard#what-has-been-tested-and-what-has-not)")

colL, colR = st.columns([2, 1])
tfile = colL.file_uploader("Transcript (.vtt, .srt or .txt)", type=["vtt", "srt", "txt"])
mfile = colR.file_uploader("Mentimeter CSV (optional)", type=["csv"])
sample = colL.selectbox("…or try a sample", ["(none)"] + sorted(p.name for p in SAMPLES.glob("*.vtt")))

policies, policies_raw = load_policies("policies.json")

if tfile:
    data, suffix = tfile.getvalue(), Path(tfile.name or "x.txt").suffix
elif sample != "(none)":
    data, suffix = (SAMPLES / sample).read_bytes(), ".vtt"
else:
    data = None

if data:
    df = add_basic_fields(parse_transcript(data, suffix))
    if len(df) < 3:
        st.warning("Fewer than three turns were found. Use 'Name: words' lines, or a .vtt / .srt file.")
        st.stop()

    E, s = energy_E(df), symbolic_coherence_s(df)
    parts = impedance_parts(df)
    c2 = connection_c2(df)

    menti = summarise_mentimeter(load_mentimeter_csv(mfile.getvalue())) if mfile else None
    if menti and st.checkbox("Blend live participation into Energy (15%)", value=False,
                             help="Off by default: an assumption, not a finding."):
        E = min(1.0, 0.85 * E + 0.15 * menti["participation_index"])
    I = impact_I(E, s, c2)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Energy · E", f"{E:.2f}")
    m2.metric("Symbolic coherence · s", f"{s:.2f}")
    m3.metric("Relational impedance · c²", f"{c2:.2f}", help="Lower is better: deep, stable connection is low c².")
    m4.metric("Impact · I", f"{I:.2f}", help="Not capped at 1.")

    with st.expander("How c² was worked out"):
        st.markdown(
            f"- **Uptake:** {parts['taken_up']} of {parts['handovers']} changes of speaker carry a word "
            f"forward from the last two turns → {parts['uptake']:.2f}\n"
            f"- **Clarity:** {parts['misread_markers']} misread markers → {parts['clarity']:.2f}\n"
            f"- **Unanswered questions:** {parts['unanswered']} of {parts['questions']} not taken up "
            f"→ {parts['unanswered_rate']:.2f}\n\n"
            f"c² = 1 − (0.5 × {parts['uptake']:.2f} + 0.3 × {parts['clarity']:.2f} + 0.2 × "
            f"{1 - parts['unanswered_rate']:.2f}) = **{c2:.2f}**\n\n"
            "Word overlap misses answers that don't repeat the question's words. The optional model "
            "reading (run from a terminal, under a grant) judges uptake by meaning and checks every quote.")

    st.subheader("Over the conversation")
    tl = per_block_timeline(df)
    if not tl.empty:
        fig = px.line(tl.melt(id_vars=["block_start"], var_name="metric", value_name="value"),
                      x="block_start", y="value", color="metric",
                      color_discrete_sequence=[INK, "#1f8a70", ACCENT, "#c8502e"])
        fig.update_layout(xaxis_title="Block starting at turn", yaxis_title="", legend_title="",
                          plot_bgcolor="#ffffff", paper_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, width="stretch")
    else:
        st.caption("Too few turns for a timeline.")

    st.subheader("Policy → practice (keyword baseline)")
    st.caption("A keyword match: 'addressed' means the words appeared, not that anyone agreed to act.")
    delta = pp_delta(df, policies)
    st.dataframe(pd.DataFrame([{"clause": k, **v} for k, v in delta.items()]), width="stretch",
                 hide_index=True)

    st.subheader("Mnemonic signature")
    st.caption("Content-free: metrics, counts, versions and a hash of the input. No words, no names.")
    sig = build_signature(input_bytes=data, policies_bytes=policies_raw, turns=len(df),
                          speakers=df["speaker"].nunique(), metrics={"E": E, "s": s, "c2": c2, "I": I},
                          parts=parts, pp_delta=delta, mentimeter=menti)
    st.download_button("Download signature.json", data=to_json(sig), file_name="mdd-signature.json",
                       mime="application/json")
else:
    st.caption("Upload a transcript, or choose a sample, to begin.")

st.divider()
st.markdown(
    "**Canonical source:** Stevens, K. *I = (E · s) / c²: The Law of Mnemonic Expansion in a Living Universe.* "
    "The Novacene Ltd. [DOI 10.5281/zenodo.15763633](https://doi.org/10.5281/zenodo.15763633). "
    "Cite the DOI, not this page.  \n"
    "Not a substitute for professional safeguarding, legal or clinical advice. "
    "Follow your local safeguarding procedures.  \n"
    "© The Novacene Ltd. Verse-ality® is a registered trade mark of The Novacene Ltd "
    "(UK00004381891, classes 9, 41 and 42).")
