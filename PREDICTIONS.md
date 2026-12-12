# Predictions for the first model reading

**Status: DRAFT, not registered.** Drafted by Claude on 12 December 2026 for Kirstin Stevens to change, adopt or reject. Nothing below counts as a prediction until she fixes it in a commit, and no model reading may run on these samples before that commit. Once fixed, no sample will be added or changed after results have been seen.

## What will run

`python -m src.model_reading` on the five samples in `samples/`, under a grant naming `claude-opus-5-5`, once each. Plain code counts everything. The model's judgements are used only where their quotes pass the verbatim check.

## Why

Word counting cannot tell the five samples apart: every variant scores within 0.02 of the baseline on c² and I (see the README). The question is whether a model reading, held to quoted evidence, can.

## Draft predictions

| | Question | Draft prediction | How it is read |
|---|---|---|---|
| **P1** | Does the reading find more uptake than word overlap? | It will. People answer without repeating words. | Holds if `uptake_model` on the baseline is at least 0.25 higher than `uptake_word_overlap` (0.21) |
| **P2** | Does it see that the reversed transcript is broken? | It will. Answers before questions are not uptake. | Holds if `uptake_model` on `inverse` is at least 0.25 lower than on the baseline |
| **P3** | Does it see the polarity flip in the policy duties? | Partly. | Holds if at least one clause's status differs between `metric_inverse` and the baseline |
| **P4** | Is it honest about uncertainty? | It will say "can't tell" sometimes, and invent few quotes. | Holds if `cant_tell` is above 0 on at least one sample, and quotes dropped by the check are under 10% of judgements on every sample |

## What this cannot show

- Anything about real deliberations: the samples are synthetic.
- More than one model, one run, five related transcripts.
- Whether the judgements are *right*: the check proves a quote exists, not that the verdict on it is correct. A human reading of a sample of judgements would be the next step.
