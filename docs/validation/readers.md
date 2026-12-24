# Reading a diagram and a manuscript

These results cover the local 1.1 review build. The two evaluations used frozen inputs, annotations and scorers. Only aggregate results were returned to the developers. The previous implementation was `93fe79f`. Each pilot used a small sample and a single reference annotator. The sources, individual predictions and scoring files remain outside the distribution to preserve the evaluation sets. The aggregates alone cannot reproduce either run.

## 01 · Selecting objects in biological diagrams

| Fixed test | Previous offline | Current offline | Previous with outlines | Current with outlines |
| --- | ---: | ---: | ---: | ---: |
| Figures accepted | 6/12 | 6/12 | 6/12 | 6/12 |
| One click selects the object | 28/101 | 28/101 | 38/101 | 38/101 |
| One click selects the object and its name matches | 6/101 | 4/101 | 36/101 | 36/101 |
| Exact line in the right place | 59/160 | 62/160 | 59/160 | 62/160 |
| Arrow selectable as one object | 15/59 | 15/59 | 13/59 | 13/59 |

The offline reader matched three more lines but selected two fewer correctly named objects. Supplying outlines improved naming on this sample at the cost of two whole arrows. Neither route solved the six refusals. No engine or application errors were recorded.

The [original protocol](biology-pilot.md#method) counts refused figures as misses. Selection requires a unique object at a fixed point and mask intersection over union (IoU) of at least 0.50. The assisted runs reused the same 211 outlines and names from a separate visual agent. It saw anonymized images without the target annotations and supplied no transcription edits. These results do not measure the automatic output of a local vision model. The manifest SHA-256 is `8109808134e29fb3da631ce47aac5d08efe6bc25cdd659b824eaf458f9100ac4`.

### Development checks

On 22 hand-outlined objects with the same initial paint partitions, mean best single-object IoU increased from 0.544 to 0.588. Fourteen objects reached 0.60, up from nine. This test searches for the best match, so it is easier than the fixed-point test above. The second mitochondrion improved from 0.316 to 0.814. The Golgi apparatus dropped from 0.719 to 0.636 as possible line fragments stayed separate. Six of eight dense crops could be reconstructed, up from zero. Very dense backgrounds with many holes can still exceed the path limit.

The animal cell example used offline recognition without supplied outlines. The second mitochondrion inherited its name from a labelled neighbour. A Chinese recolour command changed only `obj_141` in the exported graph. Desktop PowerPoint opened both decks with 136 top-level objects each. A temporary copy preserved the 35 children of the second mitochondrion after a move, save and reopen. The other 135 bounding boxes stayed within 0.05 pt. These checks establish editability of this example. The inferred name still requires review.

## 04 · Extracting relations from unfamiliar text

The sample comprises English excerpts from ten CC BY articles outside the project examples, with 36 annotated directed relations. Sixteen separate controls test abstention. The scorer uses one-to-one matching and checks direction, intervention, required conditions, causality and source support. The manifest SHA-256 is `3d847ab554aa13b2f28e829682c42e56fd6c8e983fde5ce8c19c0544b036ce6b`.

| Fixed test | Previous offline | Current offline | Independent reader with current checks |
| --- | ---: | ---: | ---: |
| Articles with any arrow | 0/10 | 0/10 | 9/10 |
| Articles with a verified match | 0/10 | 0/10 | 7/10 |
| Arrows proposed | 0 | 0 | 26 |
| Reference relations matched | 0/36 | 0/36 | 14/36 |
| Controls without arrows | 16/16 | 16/16 | 16/16 |

Both offline versions abstained on every input. This gives no estimate of fidelity. A separate reading agent received only the exported questions and could correct a rejected plan once using the normal validation message. Twenty-three of the 26 tasks passed validation initially and all passed after review. The replies were fixed before scoring. This is an assisted workflow with a reader and a correction opportunity. It does not measure a single unattended request.

Of 26 assisted arrows, 14 matched a reference, six omitted a required condition and six remained unresolved. Of the 20 adjudicated arrows, 14 matched (70%). Across all 36 targets, coverage was 38.9%. The mean across articles was 35.3%. Unresolved arrows are excluded from the adjudicated denominator. Read the experimental conditions before accepting even a structurally valid quotation.

### Development checks

The seven [public article excerpts](../../examples/evidence/README.md#article-credits) yielded 20 offline relations across all seven articles, up from five across two articles. Each quote was located in its cited passage. All 28 exported compositions passed the geometry checks with no detected connector crossings. The [64 constructed evidence pairs](../../examples/evidence/README.md) test review of an existing arrow. The current checker raised a high-risk flag on 63 altered arrows and none of their correct counterparts. All these examples were available during development.

### Local model checks

A loopback Qwen3-VL-2B-Instruct server returned both relationships in a two-sentence synthetic text and proposals for two sample diagrams. Studio previewed the results without advancing the saved revision. A diagram proposal can still bundle several shapes or name the wrong group. This is a transport and review check only. Weights and model servers are excluded from the packages.

## Integration checks

The Windows run passed 747 tests, including Chrome, development images and the public coordinate download. Ubuntu under WSL passed 739 with eight optional tests skipped for fonts, sample assets, codecs, colour profiles, model weights or network access. The unpacked, unsigned Windows application opened a disposable workspace, previewed and applied a source-bound text correction, and added and removed a cited arrow across four views. Desktop PowerPoint opened all 28 article layouts and both cell decks. Each passed a move, save and reopen test on a temporary copy. The macOS build and live remote model providers were not tested in this run.

[Reconstruct a diagram](../reconstruction.md) · [Read a manuscript](../narratives.md) · [Review changes in Studio](../studio.md#check-a-reading-before-editing)
