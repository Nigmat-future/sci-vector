# Standalone skill templates

The published [Paper Harness skill](https://github.com/Nigmat-future/PaperHarness/tree/codex-native) combines these interface files with the same drawing engine and examples as Sci Vector. To prepare a standalone folder from this repository, run the command below at the repository root and choose a fresh directory.

```sh
python tools/package_harness.py out/paper-harness
python out/paper-harness/scripts/paper_harness.py doctor
```

Use a destination ending in `.zip` for a portable archive, or add `--repository` to include the English README, native samples and regression tests. [The packager](../tools/package_harness.py) copies an explicit file list. Your project folders, private papers, model weights and Python environment stay local.
