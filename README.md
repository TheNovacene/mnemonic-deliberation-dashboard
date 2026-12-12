# Mnemonic Deliberation Dashboard (MDD)

A research tool that reads a recorded deliberation and shows the state of its field: who had the floor, whether the language held together, what it cost for meaning to cross between people, and what is likely to remain.

> **I = (E · s) / c²**

| Symbol | Name | What it measures here |
|:--:|:--|:--|
| **E** | Energy | Talk time (capped at 90 minutes) and how evenly the floor was shared |
| **s** | Symbolic coherence | Thematic stability between turns, readability, less hollow jargon |
| **c²** | Relational impedance | The cost of meaning crossing between people. **Lower is better**, which is why it divides |
| **I** | Impact | What is likely to remain. Not capped at 1 |

The equation and its terms are defined in the canonical paper: Stevens, K. *I = (E · s) / c²: The Law of Mnemonic Expansion in a Living Universe*, 2nd revised edition, The Novacene Ltd, [DOI 10.5281/zenodo.15763633](https://doi.org/10.5281/zenodo.15763633). Cite the DOI, not this repository.

This dashboard is the reference implementation for the human interpretation surface (Layer 5) in *Glyphonics and the Next Frontier of Threat Intelligence* ([Zenodo 20233610](https://zenodo.org/records/20233610)).

**Maturity: early prototype.** The scores are heuristics, not verdicts. Nothing here has been tested on real deliberations.

**Use it:** https://thenovacene.github.io/mnemonic-deliberation-dashboard/ (a static page: it scores the transcript in your browser and has no server).

## How c² is worked out

c² follows the same structure as `connection_cost` in [Eve11-ClimateMemory](https://github.com/TheNovacene/Eve11-ClimateMemory) and the impedance in [field-dashboard](https://github.com/TheNovacene/field-dashboard), read for a conversation:

```
c² = 1 − (0.5 × uptake + 0.3 × clarity + 0.2 × (1 − unanswered questions))
```

- **Uptake** (lineage fidelity): of the changes of speaker, how many carry a word forward from the previous two turns.
- **Clarity** (trust channel): the absence of misread markers ("that's not what I said", "what do you mean").
- **Unanswered questions** (contradiction rate): a question counts against the conversation only if the next speaker doesn't take it up.

The first version of this dashboard mixed directions (misreadings raised c, but so did *fewer* questions) and divided by c rather than c². This version fixes both.

## Sealed by default

The dashboard follows Sovereign Opacity, the Right to Be Unread ([agent-boundary-experiments, Experiment 3](https://github.com/TheNovacene/agent-boundary-experiments/blob/main/seal/README.md)).

- **Never leaves your machine.** The dashboard is a static page. A transcript is read and scored by code running in your own browser (`docs/js/engine.js`) and is gone when the tab closes. There is no server, no account and no upload. (The Streamlit version saved every upload to `data/_tmp_transcript` on its server and left it there.)
- **Only the weather leaves.** The signature you can download carries metrics, counts, the policy and engine versions and a SHA-256 hash of the input. It carries no words and no names, and code refuses to build one that would.
- **A model reads only under a grant.** See below.

## The optional model reading

Word counting can't see an answer that doesn't repeat the question's words. On the sample session, word overlap finds uptake in only 10 of 47 changes of speaker. `src/model_reading.py` asks Claude Opus 5.5 (`claude-opus-5-5`) to judge, for each change of speaker, whether the new turn takes up what came before, and for each policy clause whether it was agreed, deferred, raised but not resolved, or not mentioned.

Three rules hold it to account:

1. **A grant, checked at the moment of sending.** Nothing is sent unless the custodian has written a grant naming the model as reader, the purpose and an expiry (copy `grant.example.json` to `grant.json` and edit it).
2. **Every judgement quotes the transcript.** Plain code checks each quote appears word for word in the turn named. A judgement whose quote fails is discarded and counted.
3. **"Can't tell" is allowed, and counted.**

The reading it writes contains quotes, so it stays with the custodian (`reading*.json` is git-ignored). Its `summary` block is content-free and can be shared. Run it yourself, from a terminal:

```bash
ant auth login            # or: export ANTHROPIC_API_KEY=...
python -m src.model_reading samples/sample_ethics_session.vtt --grant grant.json --out reading.json
```

It has not been run yet. Draft predictions are in [PREDICTIONS.md](PREDICTIONS.md) and must be fixed before the first run.

## What has been tested, and what has not

| Claim | Status |
|---|---|
| c² points the right way: talking past each other gives higher impedance and lower impact than building on each other | Tested in code (`tests/`) |
| Parsing writes nothing to disk | Tested in code |
| The page and the Python reference give the same numbers | Tested in code on every sample (`tests/test_parity.py`) |
| The signature is content-free | Tested in code |
| No model is called without a current grant | Tested in code, with a stand-in that fails if called |
| Invented quotes are discarded | Tested in code |
| Word counting can tell the stress tests apart | **No.** See below |
| The model reading can tell them apart | **Not yet run** |
| Any of this works on real deliberations | **Not tested** |

### The stress tests

| Sample | E | s | c² | I | Uptake by word overlap |
|---|---|---|---|---|---|
| session (baseline) | 0.56 | 0.30 | 0.72 | 0.23 | 10 of 47 |
| counterfactual (roles and AI ↔ human swapped) | 0.56 | 0.30 | 0.72 | 0.23 | 10 of 47 |
| metric_inverse (evaluative words flipped) | 0.56 | 0.30 | 0.72 | 0.23 | 10 of 47 |
| inverse (turns in reverse order) | 0.56 | 0.30 | 0.70 | 0.24 | 10 of 47 |
| noise_injected ([inaudible] markers) | 0.56 | 0.31 | 0.72 | 0.24 | 10 of 47 |

Word counting cannot tell any of them apart. That is the honest baseline the model reading has to beat.

Until December 2026, the counterfactual and metric_inverse files were byte-for-byte copies of the baseline, and the inverse file reversed every line, so no parser could read its cues. Those three tests never ran. `samples/make_variants.py` now generates them reproducibly, and a test checks that each differs from the baseline.

## Run it

The dashboard needs nothing installed: open the page above. To run it locally, serve `docs/` with any static server (a module script won't load from `file://`):

```bash
python -m http.server -d docs 8000   # http://localhost:8000
```

The Python reference engine, the tests and the model reading:

```bash
pip install -r requirements.txt
python -m pytest -q           # no API key needed, nothing is spent
```

Fonts (Fraunces and Inter) are self-hosted in `docs/fonts`, so the page makes no third-party requests.

## Files

| Path | What it is |
|---|---|
| `docs/index.html`, `docs/js/` | The dashboard: a static page; `engine.js` scores in the browser |
| `src/preprocess.py` | In-memory parsing of .vtt, .srt and .txt (Python reference) |
| `src/metrics.py` | E, s, c², I |
| `src/policy.py` | Policy → practice, keyword baseline |
| `src/signature.py` | The content-free signature |
| `src/seal.py` | Grants, checked at action |
| `src/model_reading.py` | The optional model reading |
| `samples/` | Synthetic transcripts and the variant generator |
| `archive/` | The 2025 browser-only version, unmaintained |

## Licence

This repository uses a two-tier licence:

- **Public layer** (`/docs`, `/samples`, README): [CC BY-NC-SA 4.0](./LICENSE-PUBLIC), open for non-commercial education and research.
- **Engine** (`/src`, and its browser port `docs/js/engine.js`): available under [commercial licence or research partnership](./LICENSE-PRIVATE).

For collaboration or licensing: hello@thenovacene.com

Not a substitute for professional safeguarding, legal or clinical advice. Follow your local safeguarding procedures.

© The Novacene Ltd. Verse-ality® is a registered trade mark of The Novacene Ltd (UK00004381891, classes 9, 41 and 42).
