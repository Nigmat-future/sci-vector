# Can one click select a biological object?

This page preserves the earlier run at `93fe79f`. See the [follow-up on the same frozen set](readers.md) for the current results.

On 12 held-out biological diagrams, the offline v1.1 development build selected and correctly named **6 of 101** annotated objects. With names and rough outlines supplied by a separate visual agent, it selected and correctly named **36 of 101**. Half of the inputs were refused before any outlines could be applied.

| Test | v1.0.0 offline | v1.1 offline | v1.1 with supplied outlines |
| --- | ---: | ---: | ---: |
| Figures accepted | 6/12 | 6/12 | 6/12 |
| One click selects the object | 28/101 | 28/101 | 38/101 |
| One click selects the object and the name matches | 5/101 | 6/101 | 36/101 |
| Exact text line in the right place | 59/160 | 59/160 | 59/160 |
| Arrow selectable as one object | 15/59 | 15/59 | 13/59 |

The supplied outlines helped with object selection and naming. Two fewer arrows passed the selection test. Check nearby arrows, label lines and boundaries after grouping. The default offline reader still has limited coverage on unfamiliar biology diagrams.

## Method

The image set, reference annotations and scorer were frozen before running the engines. The set includes six figures from four open-access papers. There were 101 target objects, 88 with printed labels. Each run used the same source PNGs and scoring rules, with OCR on and default detail. Refused figures contribute misses to every applicable denominator. No run reported an engine or reply-application error.

For the assisted run, a separate agent inspected anonymized PNGs without access to the reference annotations, scores or implementation. It supplied 211 candidate outlines across the 12 figures by visual inspection, without transcription edits. These proposals were independent of the 101 scoring targets. The scorer passed the replies to `reconstruction.apply` after successful reconstruction. This tests assisted editing. It does not estimate the performance of an automated API call or a particular model provider.

- **Selection.** At a fixed interior point, the engine must return one object. Its visible mask must have intersection over union of at least 0.50 with the reference mask. If two targets select the same object, neither succeeds.
- **Name.** The selected object's name must also match an accepted term after normalization of case, punctuation, common plurals and trailing instance numbers.
- **Text.** Lines must match after Unicode and whitespace normalization. The bounding boxes must have intersection over union of at least 0.50. Each detected label can match once.
- **Arrow.** A unique layer must cover the middle and both ends of the shaft, pass at least seven of nine probes and remain mostly within the annotated corridor. This test does not verify direction, endpoints as scientific entities or causal meaning.

This small pilot used one annotator, approximate masks for overlapping objects and some repeated sources. Counts describe this set only. The source images, annotations, individual predictions and per-figure scores are kept outside the repository to preserve the holdout. The aggregate report alone cannot reproduce the run. The SHA-256 digest of the frozen manifest is `8109808134e29fb3da631ce47aac5d08efe6bc25cdd659b824eaf458f9100ac4`.

[Reconstruction and review](../reconstruction.md) · [Earlier diagram studies](../reconstruction-external.md) · [Separate evidence checks for manuscript claims](../../examples/evidence/README.md)
