# Install, verify and repair

Extract a trusted package in a temporary folder outside the existing Skill. Respect local installation and network permissions. Check the package's `scripts/version.json` against any existing installation. If the version and environment already work, use them. Do not edit a system Python installation.

- On Windows, run the extracted `Sci Vector.exe --install-skill` or double-click `Install Skill.cmd`. This copies the bundled offline runtime to the Skill. The editor can run separately. The original distribution folder need not stay in place after installation.
- For a light ZIP, from the extracted sci-vector directory run `python scripts/bootstrap.py install` using Python 3.11 with venv and pip. It creates a private environment and downloads the listed dependencies. Use `--use-current` only with a known provisioned interpreter. In that case run `python scripts/bootstrap.py run` with that same interpreter. This option does not install dependencies.
- Both commands accept `--target <path-ending-in-sci-vector>`. By default they use the skills directory under CODEX_HOME or ~/.codex. An earlier Skill goes to sci-vector-backups beside the skills directory. Extra resources are retained. Edits to bundled files stay in the backup. Review them before reapplying.
- For a changed version install from the new extracted copy. A validation failure restores the old directory. If a process was forcibly killed, verify it has stopped, read the install lock's restore.txt in the skills directory, move the partial copy aside and restore the recorded backup before clearing the stale lock.
- Start a new Codex session. Try “Use $sci-vector to draw a schematic vesicle cutaway for a talk and give me an editable PPTX.” The local sample uses no external assets.
- Run the installed launcher with `--version` or `doctor`. Even an unprovisioned Python can run `python -S scripts/sci_vector.py doctor`. Check missing_by_task before repairing. OCR, FFmpeg and desktop Office affect recognition, MP4 and live verification respectively. An optional dependency warning does not invalidate other tasks.
- A cached verification checks the executable, package paths, dependency timestamps and code changes. A runtime error invalidates it. The sample checks PNG, native groups and recipe round trip. Only report live Office verification when actually performed.

## Updates

In Windows Studio choose Tools → Manage → Updates. Checks are off by default. When enabled, Studio contacts GitHub at startup at most once every 24 hours. GitHub sees your IP address and request time. Set `SCI_VECTOR_NO_UPDATE_CHECK=1` to disable every update request. Settings are stored in `%LOCALAPPDATA%\Sci Vector\update.json`. Use `run.cmd update status` offline or `run.cmd update check` on request.

Use the [latest release](https://github.com/Nigmat-future/sci-vector/releases/latest) for manual installation. Verify SHA-256 before opening unsigned packages. Back up projects before rolling back. To update the offline Skill, close Codex and use the new portable package's Install Skill.cmd. For an interrupted installation, read `.sci-vector-install/restore.txt` before retrying. The lightweight Skill needs a separate installation from the new ZIP. The updater never runs pip.
