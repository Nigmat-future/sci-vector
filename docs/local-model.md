# Optional local model assistance

[Studio](studio.md) can ask a model on your computer for edit proposals, tentative object names, diagram outlines or manuscript relationships. Every action requires an explicit request. Opening a project, parsing a command, rebuilding an image and applying a reviewed edit work without a model. A failed command never sends your data to a model automatically.

## Connect an existing local server

Use a trusted offline server that supports OpenAI-compatible chat completions and strict JSON Schema output. Picture requests also require a vision model that accepts inline PNG images. Studio supplies no server, weights, credentials or download mechanism.

For example, with a recent `llama.cpp` build and a compatible pair of local GGUF files, run the following command in one terminal. Substitute your own file paths. Keep the server on the loopback address. For text-only assistance, omit the projector and use a compatible text model.

```powershell
llama-server --host 127.0.0.1 --port 8181 --alias studio-local -m .\weights\model.gguf --mmproj .\weights\mmproj.gguf
```

In a separate PowerShell window, start Studio from the repository root. Match both values to the server.

```powershell
$env:SCI_VECTOR_MODEL_PORT = "8181"
$env:SCI_VECTOR_MODEL_ID = "studio-local"
python sci-vector/scripts/sci_vector.py studio serve
```

The port must be a decimal integer from 1 to 65535. Use a short model alias, up to 128 ASCII characters. Letters, digits, dots, underscores and hyphens are supported, with `/` or `:` between components. Each component starts with a letter or digit. The configuration check reads only these two variables. It cannot tell whether a server is running or whether it supports images.

To disable assistance, close Studio and restart it without either variable. Stop the model server separately when you finish.

## Cursor Swarm

In local Studio choose **Swarm**, follow the link **Use an API or local model for a simple three-part figure** and select **Local model** to use the loopback server configured above. The shared live canvas needs Codex or Claude Code. The three illustrators and the caption writer submit four independent requests, which the server may queue. A review submits four more. For signed-in clients or a separately configured API, see the [connection guide](../sci-vector/references/swarm.md). The swarm sends the drawing brief and native tool choices. The optional review also includes the team draft.

## Review an edit

1. Select the layers to change. If the ordinary command parser cannot express your request, enter an instruction such as “Give the selected circles a softer orange tint and lift them by 12 pixels.”
2. Choose **Local model → Request preview**. Inspect each change card. Check the target IDs, distances, colors and any connectors that would follow the edited objects. Reject unexpected changes.
3. Apply only the reviewed proposal to that same revision. If the figure has changed, request a fresh preview.

Each request contains up to 1,600 characters of instruction, canvas dimensions, selected IDs and a small layer inventory. Each entry includes an ID, short label and role, primary color and bounding box. Text-only labels and labels copied from text marks are omitted. Names and instructions may still contain sensitive information. No image, vector paths, full graph, manuscript or project history accompany this request.

The inventory covers up to 32 visible, unlocked foreground layers. A selection restricts the request to that exact group. On a larger drawing, select a smaller group first. Ask for one change per property for the same group, up to five steps. Use separate previews to give different objects different edits.

Studio looks for explicit actions and values in English or Chinese before asking the model. It restricts the response format to those actions and checks the returned values and targets again. An extra or missing action, a contradictory direction or a mismatch with a recognized value cancels the proposal. The model can still misinterpret a description or fill in an unspecified amount. Use digits and explicit units when precision matters.

| Operation | Limits |
| --- | --- |
| Move | Relative offsets in canvas units. The target center must stay on the canvas. |
| Scale | 0.25× to 4× |
| Rotate | −360° to 360°, clockwise positive |
| Recolor | Six hexadecimal RGB digits |
| Opacity | 10% to 100% |

For familiar color names, Studio starts from its drawing palette. Dark shades mix in black, muted shades add neutral gray and light shades add white. These are design choices. Use a specific RGB value to match an existing palette. Transparency is the complement of opacity, so 40% transparency gives 60% opacity.

The bridge rejects unknown or locked targets, changes to locked connectors, extra arguments and all other operations. One invalid step rejects the whole proposal. Valid structure cannot guarantee that the model understood the request.

## Review a name

Select one to six visible, unlocked graphics in an [image reconstruction](reconstruction.md). Check the boundaries in **Review**, then open **Identify with a local model** and choose **Suggest names**. Each target must have an original reconstruction record. A new copy, text-only layer or imported slide has no eligible crop.

The bridge reads the original ink box from the selected revision, even if the object has since moved. It sends the ID, original color, allowed names and visual cues, and one 192 × 192 PNG thumbnail per target. The thumbnail includes nearby context and can show neighboring labels or most of the diagram for a large object. Transparent pixels are composited on white and original file metadata is omitted.

For a simple shape, the model can confirm the geometric fit or abstain. Studio also checks solid convex outlines against the visible ink in the crop. For other contours, the model can suggest shapes or diagram symbols. A specific scientific name is eligible only when a single associated OCR label inside the object or linked by a leader matches a known term. Verify the lettering and association yourself.

Each suggestion pairs an English name from a fixed vocabulary with a category and a visual cue. An empty name and category mean the model abstained. The color comes from the reconstruction. The cue and suggested identity can be wrong. A shape resembling a cell provides no evidence of its biological identity, measurements or occluded regions. Compare each proposed name with the original. Check only the names you approve and choose **Rename checked layers**. Requesting names alone never changes the drawing or the reconstruction record.

## Read a diagram or paper

Choose **Review → Read objects and labels** for a reconstructed picture or **Read the source again** under the manuscript compositions. **Preview with local model** appears when the server is configured. These readers use the same connection as `reconstruct --model local` and `narratives --paper FILE --model local`. A full diagram or several manuscript passages can reveal sensitive material.

The diagram reader sends one PNG and requests up to 16 named rectangles in coordinates from 0 to 1,000. Check each outline against the source. The manuscript reader sends numbered sentences, reconstructs up to seven citations from those numbers and checks the resulting plan. Verify the scientific interpretation before choosing a view. The readers allow 2,048 generated tokens, a 512 KiB reply and a ten-minute HTTP timeout. They make one request without retries or a remote fallback. The server needs enough context for the input and reply.

## Use the CLI

In the configured shell, substitute your existing Studio project paths and layer IDs. Use `studio inspect` to find the IDs. Both example requests are read-only.

```powershell
python sci-vector/scripts/sci_vector.py studio edit out/project --select receptor-2 --say "Lift this by 12 pixels and give it a dark blue tint." --assist --preview
python sci-vector/scripts/sci_vector.py studio suggest-names out/reconstructed --select obj_001 obj_002
```

An assisted edit requires `--preview`. Review the returned steps, affected IDs and revision before applying a separate, explicit edit. The local model does not run during that edit.

## Privacy and failures

The bridge sends a single HTTP POST directly to `http://127.0.0.1:<port>/v1/chat/completions`. It uses no proxies, redirects, tools, remote fallback, retries or analytics. The local server can see and retain the submitted data. Confirm that it runs inference locally and that its logging and network settings suit the material before sharing sensitive information.

For the edit and selected-object naming controls, allow up to three seconds to connect and another 90 seconds for a response. The request limit is 1,100,000 bytes. The reply limit is 64 KiB with a generation budget of 640 tokens. If the server is unavailable, check the port and alias. For rejected requests, check JSON Schema support and the vision projector, or try fewer targets. Truncated, malformed and out-of-scope replies produce no edits. You can always continue with Studio’s regular controls.

Development checks used Qwen3-VL-2B-Instruct through `llama.cpp` with synthetic English and Chinese edits and schematic crops. These checks cover the local integration. They do not establish accuracy on real scientific figures.

## Explicit CLI model requests

The Studio local edit and naming controls and `studio edit --assist --preview` use only the configured loopback server. The separate `studio edit --say` and `animate --say` commands run locally by default. A parse failure never triggers a network request.

To request a proposal through files, choose a new folder. The first command writes `task.json` and stops. Review its contents before sharing it with a coding agent. Put the answer in `reply.json` beside it, then run the second command.

```bash
python sci-vector/scripts/sci_vector.py studio edit out/project --say "Give the second receptor a quarter turn clockwise" --ask out/question
python sci-vector/scripts/sci_vector.py studio edit out/project --say "Give the second receptor a quarter turn clockwise" --reply out/question
```

Only an explicit `--model local`, `--model api`, `--model codex` or `--model claude` request contacts the chosen connection. A remote provider may receive the instruction, canvas size, selected IDs and up to 256 foreground layer records with names, roles, kinds, colours, bounds and links. A selection restricts an edit proposal to those visible, unlocked layers. Text-only names and names copied from text marks are omitted. No image, paths or revision history are sent. Names and instructions can still contain sensitive information.

The model edit path always returns a preview. It accepts movement, resizing, rotation, recolouring, opacity, renaming, grouping and connections. Unknown IDs, locked targets and invalid steps stop the entire proposal. Check intent, spelling, values and dependent edits. To save, copy the reviewed `steps` array into a JSON file and use `studio edit PROJECT --steps FILE --expected REVISION` with the preview revision. The command does not ask the model again.

In Python, `studio.language.edit_task(sheet, prompt, selection)` returns the question. Use `studio.language.edit_steps(sheet, reply, selection)` with the same sheet and selection to validate its reply. For motion, use `motion.language.storyboard_task(scene, text)` and `motion.storyboard.direct(scene, reply)`. Structural validation cannot verify the scientific meaning of a proposal.
