# DubVision QC Report — VisionGuard product demo (English to Urdu)

- Direction: `en` -> `ur`
- Segments: **12** (FIT 8, TIGHT 1, OVERFLOW 2, UNDERFLOW 1)
- Fit rate: **66.7%**
- Mean expansion ratio: **0.9713** (max 1.5154)
- Glossary violations: **1**
- Readiness: **NOT READY** — 2 overflow segment(s) and 1 glossary violation(s) must be fixed first.

| # | Speaker | Slot (s) | Est. target (s) | Ratio | Verdict | SSML rate |
|---|---------|----------|-----------------|-------|---------|-----------|
| 1 | NARRATOR | 4.90 | 4.76 | 0.97 | FIT | 97% |
| 2 | NARRATOR | 4.20 | 3.77 | 0.90 | FIT | 90% |
| 3 | NARRATOR | 4.70 | 4.52 | 0.96 | FIT | 96% |
| 4 | NARRATOR | 4.40 | 2.62 | 0.60 | UNDERFLOW | 90% |
| 5 | NARRATOR | 3.80 | 5.00 | 1.32 | OVERFLOW | 110% |
| 6 | MANAGER | 4.60 | 3.93 | 0.85 | FIT | 90% |
| 7 | NARRATOR | 4.60 | 4.18 | 0.91 | FIT | 91% |
| 8 | NARRATOR | 4.80 | 4.06 | 0.85 | FIT | 90% |
| 9 | NARRATOR | 4.00 | 6.06 | 1.52 | OVERFLOW | 110% |
| 10 | MANAGER | 4.60 | 3.93 | 0.85 | FIT | 90% |
| 11 | NARRATOR | 4.70 | 5.00 | 1.06 | TIGHT | 106% |
| 12 | NARRATOR | 4.80 | 4.18 | 0.87 | FIT | 90% |

## Worst offenders

- Segment 9: OVERFLOW at ratio 1.5154
- Segment 5: OVERFLOW at ratio 1.3171
- Segment 11: TIGHT at ratio 1.0631

## Fixes required

- Segment 2 glossary: source term 'real time' requires target term 'ریئل ٹائم', which is missing.
- Segment 5 `number_spoken_form`: Digit token(s) 10 will be spoken in full by TTS and usually take longer than they look; confirm the shortest natural spoken form before recording.
- Segment 5 `shorten_target`: Target budget for this 3.80s slot is about 47 chars / 9 words; current line is 47 chars / 15 words, so cut roughly 0 chars / 6 words without changing meaning.
- Segment 5 `split_segment`: Split at a clause boundary; needs a visual cut or a longer slot because the two halves still exceed the original slot.
- Segment 9 `drop_filler`: Remove filler(s) دراصل; estimated ratio improves from 1.52 to 1.41.
- Segment 9 `shorten_target`: Target budget for this 4.00s slot is about 50 chars / 9 words; current line is 63 chars / 17 words, so cut roughly 13 chars / 8 words without changing meaning.
- Segment 9 `split_segment`: Split at a clause boundary; needs a visual cut or a longer slot because the two halves still exceed the original slot.

_Expansion ratio = estimated target speech seconds / source slot seconds. Suggestions are advisory; DubVision never rewrites meaning._
