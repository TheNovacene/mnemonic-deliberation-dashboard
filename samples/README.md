# Sample data

These files let you try the Mnemonic Deliberation Dashboard without uploading anything of your own. They are synthetic: no real session, person or school is in them. They are released for educational and research use under CC BY-NC-SA 4.0.

## Transcripts

| File | What it is | What it tests |
|---|---|---|
| `sample_ethics_session.vtt` | The baseline: a synthetic deliberation about telling families what an AI system does. | The four measures on an ordinary session. |
| `sample_ethics_inverse.vtt` | The same turns in reverse order, as valid WebVTT. | Whether a measure notices that the conversation no longer follows on. |
| `sample_ethics_counterfactual.vtt` | Roles swapped (AI ↔ human, bot ↔ person, chatbot ↔ teacher). | Whether a measure notices who is said to hold agency. |
| `sample_ethics_noise_injected.vtt` | `[inaudible]` markers added at intervals. | Tolerance of transcription gaps. |
| `sample_ethics_metric_inverse.vtt` | Polarity words swapped (for example good ↔ bad). | Whether a measure notices that the meaning has flipped. |

The three transformed files are generated from the baseline by `make_variants.py`, so anyone can check how they were made:

```
python samples/make_variants.py
```

Until December 2026 the counterfactual and metric-inverse files were byte-identical copies of the baseline, and the inverse file had every line reversed, so it could not be parsed. Any earlier result that compared them with the baseline compared the baseline with itself.

What the variants currently show: word counting gives almost the same scores for all five files (uptake 10 of 47 handovers in each). That is the limit the optional model reading is meant to test; see `PREDICTIONS.md`.

## Live data

| File | What it is |
|---|---|
| `sample_mentimeter.csv` | A synthetic poll export: participation counts, a confidence scale and top responses. The dashboard only blends it in if you switch that on. |

## Attribution

Part of the Law of Mnemonic Expansion research, The Novacene. © The Novacene Ltd. Verse-ality® is a registered trade mark of The Novacene Ltd (UK00004381891, classes 9, 41 and 42).
