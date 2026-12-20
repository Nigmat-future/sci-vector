# PaperHarness port

This directory documents the source used for the headless Codex workflow. [Figo / PaperHarness](https://github.com/jzx05/PaperHarness/tree/0c33b79bea906a1efc2831415a84cf56a58c0167) by the Figo Contributors is licensed under the [Apache License, Version 2.0](PaperHarness-LICENSE.txt). The [original NOTICE](PaperHarness-NOTICE.txt) is preserved as attribution, including the upstream project's references to its own third-party dependencies.

The schema in [spec.py](../../scripts/harness/spec.py) adapts [figo/figure/spec.py](https://github.com/jzx05/PaperHarness/blob/0c33b79bea906a1efc2831415a84cf56a58c0167/figo/figure/spec.py) with changes called out there. That file remains under Apache-2.0. The local implementation of evidence binding, candidate generation, native PowerPoint drawing, revision storage and validation targets the same workflow. Its SVG identifiers use the [upstream representation contract](https://github.com/jzx05/PaperHarness/blob/0c33b79bea906a1efc2831415a84cf56a58c0167/docs/representation.md).

[regions.py](../../scripts/harness/regions.py) adapts the upstream [region comparison](https://github.com/jzx05/PaperHarness/blob/0c33b79bea906a1efc2831415a84cf56a58c0167/figo/canvas/regions.py) for bounded local images, native scene coordinates and desktop PowerPoint proofing. This file remains under Apache-2.0 as well.

The application, web front end, pi extension, browser machinery, model clients, third-party datasets, icons, templates and fonts mentioned in the upstream notice are not bundled. This port supports a subset of the file conventions. See the skill guide for the differences.
