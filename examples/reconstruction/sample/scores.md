# Visible objects in synthetic diagrams

Seed 73. OCR enabled. All scores use uncorrected results.

| Case | Matched / truth | Predicted | Precision | Recall | Mean IoU | Correct direction / arrows | Exact text / labels | Correct group | RGB MAE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [mechanism](mechanism/source.png) · [Render](mechanism/comparison.png) · [Masks](mechanism/ownership.png) | 13 / 13 | 13 | 1.000 | 1.000 | 0.944 | 4 / 4 | 5 / 5 | 5 | 0.635 |
| [contacts](contacts/source.png) · [Render](contacts/comparison.png) · [Masks](contacts/ownership.png) | 30 / 30 | 30 | 1.000 | 1.000 | 0.941 | — | — | — | 1.419 |
| [occlusion](occlusion/source.jpg) · [Render](occlusion/comparison.png) · [Masks](occlusion/ownership.png) | 9 / 9 | 10 | 0.900 | 1.000 | 0.932 | 1 / 1 | — | — | 0.662 |
| [directions](directions/source.png) · [Render](directions/comparison.png) · [Masks](directions/ownership.png) | 12 / 12 | 12 | 1.000 | 1.000 | 0.862 | 12 / 12 | — | — | 0.311 |
| [joined](joined/source.png) · [Render](joined/comparison.png) · [Masks](joined/ownership.png) | 3 / 6 | 4 | 0.750 | 0.500 | 0.479 | 1 / 1 | — | — | 0.592 |
| [monochrome](monochrome/source.png) · [Render](monochrome/comparison.png) · [Masks](monochrome/ownership.png) | 29 / 29 | 29 | 1.000 | 1.000 | 0.918 | 4 / 4 | — | — | 1.866 |

The 98 automatic objects matched 96 of 99 visible reference masks. Direction was correct for 22 of 22 arrows (22 candidates). Text and group both matched for 5 of 5 labels (5 editable lines).

One-to-one matches require mask IoU ≥ 0.50. Mean IoU includes unmatched truth as zero.
An arrow also needs a direction within 15°. Exact text is case-sensitive. Grouping requires the matched object.
RGB MAE uses white paper and 0–255 channels. No scientific data or identities are evaluated.
The interrupted bar tests ambiguity. Its two visible pieces share one reference ID.
The joined case has three adjacent identical tiles. No internal boundary survives rasterization.
