# Cursor Swarm

Many agents draw one editable figure together. Each cursor is a separate agent in the user's own Codex or Claude Code client. All agents share one canvas, draw at the same time, look at the picture as it grows and correct their own work. A cursor moves only when its agent makes a stroke.

Use this workflow for 鼠标蜂群, Cursor Swarm, several cursors, or a team of agents that draws one picture. For three simple subjects from the artwork catalogue, or for an API or local model, use the [three-part mode](#three-part-mode).

## Start from Codex or Claude Code

Install the source Skill into the client that will use it. The installer needs Python 3.11, verifies a sample and backs up an existing Skill.

```bash
python sci-vector/scripts/bootstrap.py install --target ~/.codex/skills/sci-vector
python sci-vector/scripts/bootstrap.py install --target ~/.claude/skills/sci-vector
```

In PowerShell use `"$HOME/.codex/skills/sci-vector"` or `"$HOME/.claude/skills/sci-vector"` for the target. Start a new client session after installing. Below, `<run>` stands for the installed `run.cmd` on Windows or `python scripts/bootstrap.py run` on macOS and Linux.

```text
<run> swarm "T cells attack a tumour. Dark and cinematic." --agents 16 --model codex -o out/storm
<run> swarm "T cells attack a tumour. Dark and cinematic." --agents 16 --model claude -o out/storm-2
<run> swarm
```

The first two commands draw without a window and write a finished folder. The last one opens local Studio, where the user watches the cursors live. Double-clicking `Start-Cursor-Swarm.cmd` in the Windows bundle or source checkout does the same. Prefer the live window when the user wants to see the cursors.

A run usually takes 5 to 10 minutes. The commands start the signed-in client as a child process that needs network access. If the host sandbox blocks this, ask the user to approve it or to run the command in a terminal.

## Draw in Studio

1. Open a project or a blank figure. A 16:9 page of about 2400 by 1350 suits a large team.
2. Choose **Swarm**, describe the picture and set the number of cursors.
3. Choose **Codex** or **Claude Code** and press **Start**. Nothing is sent before that.
4. Watch the team. **Stop** ends every session and keeps the strokes made so far. **Hide** closes the window while the drawing continues. Choose **Swarm** again to return.
5. Press **Apply layers** to add the drawing to the figure, or **Discard**. One **Undo** removes the whole drawing.

**Motion → Cursor swarm** replays the recorded session of an applied drawing.

## Choose the team

| Connection | Cursors | How it runs |
| --- | --- | --- |
| Codex | 2 to 32 | One local Codex process plans the picture, then hosts a separate session for each cursor |
| Claude Code | 2 to 32 | One Claude Code process plans the picture. Another runs a separate subagent for each cursor, and a third retries any that did not start |

Each cursor uses the allowance of the user's account, and larger teams use more. Tell the user before starting a large team unless they chose the number. Use 6 to 12 cursors for a focused figure and 16 or more for a dense scene. The command line starts with 8 and Studio with 12.

## Write the brief

Describe one picture. Name the main subject, what happens, where the eye should land, the palette, the light and the mood. State what must be scientifically correct and whether labels are wanted. An art director session first divides the picture into one part for each cursor, with positions, stacking order, palette and shared outlines. The illustrators then draw at the same time, each on its own layers.

All artwork is made of flat vector shapes with fill, stroke and opacity. Volume comes from nested shapes and texture from many small ones, so a large team can produce over 10,000 marks. Expect big SVG and PowerPoint files.

## Verify delivery

The output folder holds `figure.png`, `figure.svg`, `figure.pdf`, `figure.pptx` and `graph.json`. It also holds these records of the session.

- `agents.json` lists each agent's role, final state, strokes and layers.
- `session.jsonl` is the full event log with real times.
- `swarm.html` replays that log offline at a chosen speed.

Inspect the picture at full size and as a thumbnail. Check the science, seams between agents and stray marks. Fix problems with ordinary Studio edits. Exit code 1 means that at least one agent did not finish, so describe the result as partial. Exit code 2 means that the command could not run. Its message says why.

When presenting a recording, state the playback speed. The replay follows recorded strokes and times. Waiting time while an agent thinks is real and visible at 1×.

## Privacy

The brief, the shared plan and pictures of the canvas go to the account of the chosen client. This includes artwork that is already on the page, so check before using a figure with confidential content. File paths and project history are not sent. The canvas listens on 127.0.0.1 and each session has its own temporary access key. Agents can use the canvas tools only. Shell, web search, plugins and other MCP servers are switched off for these sessions. Studio never changes the provider after a failure.

Point `SCI_VECTOR_CODEX` or `SCI_VECTOR_CLAUDE` to the executable if it is outside PATH. Claude Code plans with your default model and draws with Sonnet. Set `SCI_VECTOR_CLAUDE_ARTIST` to another model name, such as `opus`, to change the illustrators.

## Three-part mode

This quick mode sends one request to each of four agents. Mira, Kai and Sol arrange catalogue artwork for the left, centre and right subject. Iris writes the captions. The cursors in its preview follow the returned layers with illustrative timing.

```text
<run> swarm "Mitochondrion | Chloroplast | Nucleus" --panels --model codex -o out/organelles
<run> swarm "Mitochondrion | Chloroplast | Nucleus" --model api -o out/organelles-2
<run> swarm "Mitochondrion | Chloroplast | Nucleus" --model local -o out/organelles-3
```

In Studio use the link **Use an API or local model for a simple three-part figure** in the Swarm window. Enter three subjects divided by `|` or `｜`. Unsupported subjects can yield an empty proposal.

- `--model api` uses `SCI_VECTOR_API_URL`, `SCI_VECTOR_API_MODEL`, `SCI_VECTOR_API_KEY` and optionally `SCI_VECTOR_API_FORMAT` (`chat`, `responses` or `messages`). Use an HTTPS base URL for a remote provider. Set credentials in the launching environment and keep keys out of prompts, saved commands and project files.
- `--model local` uses a separately running OpenAI-compatible server at `127.0.0.1` with `SCI_VECTOR_MODEL_PORT` and `SCI_VECTOR_MODEL_ID`. It may queue requests.
- The [connected web editor](https://sci-vector.pages.dev/connected?agents=1) can use a browser-compatible API with CORS. A web page cannot start local clients.

**Check together** shares the draft with all four agents in four more requests. **Restore first draft** discards the proposed changes.

The host's own agents can answer through files without any model call from Sci Vector.

```text
<run> swarm "Mitochondrion | Chloroplast | Nucleus" --ask out/questions
<run> swarm "Mitochondrion | Chloroplast | Nucleus" --reply out/questions -o out/figure
```

Have four independent agents read one `task.json` each under `Mira`, `Kai`, `Sol` and `Iris`. Each writes only its own `reply.json` following the supplied schema. Keep the brief identical for collection.
