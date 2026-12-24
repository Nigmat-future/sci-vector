# Animate a layered figure

## Direct a sequence in words

![A vesicle approaches the cell membrane. A membrane pocket encloses it. The red RNA stays inside the vesicle.](media/motion-uptake.gif)

[Offline player](media/motion-uptake.html?raw=true) · [Silent video](media/motion-uptake.mp4?raw=true) · [Editable slides](media/motion-uptake.pptx?raw=true) · [Drawing code](../examples/motion/uptake.py)

The [uptake example](../examples/motion/uptake.py) uses the following instruction by default. The English command below produces the same timeline.

> 让这个囊泡缓慢靠近细胞膜，随后展示摄取过程，最后突出内部的 RNA。

```bash
python examples/motion/uptake.py -o out/uptake --formats html gif mp4 pptx --width 800 --fps 18
python sci-vector/scripts/sci_vector.py animate out/uptake --say "Let this vesicle slowly approach the cell membrane, then show uptake, finally highlight the RNA inside." -o out/english
```

This is a schematic section. The timing, sizes and spacing are illustrative. The membrane crossfades between a flat drawing and an open pocket. A separate closed compartment appears at the end. RNA remains inside the vesicle. The example shows no cargo release. The renderer does not bend paths, simulate membrane mechanics or generate missing artwork.

On the Studio vesicle sample, try `Pulse the second receptor, then highlight the RNA.` That sample depicts one vesicle in section. It has no separate cell membrane or uptake sequence.

### Writing a motion request

Name one existing layer per action. Use a stable ID when a name is ambiguous. Separate actions with commas or “then”. Use “slowly” or “quickly” to adjust the pace. The local parser accepts up to 24 actions in 1,600 characters. Unsupported or incomplete requests stop before export.

| Request | Effect |
| --- | --- |
| `Show the ligand, then fade it out.` | Reveal the layer from zero opacity and hide it again. |
| `Move the ligand toward the receptor, then bind it to the receptor.` | Approach, pause, then move to contact between the bounding boxes. |
| `Release the ligand from the receptor.` | Separate nearby objects along their line of centres. |
| `Move the particle along guide.` | Follow one open stroke from its first point. Use a separate guide for complex paths. |
| `Swap closed for open.` | Crossfade two existing states in place. |
| `Focus on the nucleus.` | Enlarge the layer in place. Other layers stay fixed. |

In Python, `motion.language.describe(scene, text)` returns a `Timeline`. To inspect the plan first, call `motion.language.storyboard(scene, text)`, then `motion.storyboard.direct(scene, board)`. Each `Beat` has an action, a subject ID, an optional target ID, a pace and an optional caption. Captions extend short beats to allow reading time. The actions are `appear`, `fade`, `approach`, `enter`, `leave`, `move-along`, `bind`, `release`, `highlight`, `grow`, `pulse`, `swap` and `focus`.

Travel follows layer bounds. For a long, narrow membrane strip, entry crosses to the opposite side. For a closed body it moves to the centre. For a more specific drawing, give a layer the role `cargo` and set its `owner` to the moving layer ID. It will translate with that layer. The optional roles `uptake` and `enclosure` point to the membrane ID through `owner`. Draw the resting, open and closed states in their actual positions. The frozen source contains all states. Preview the timed player to see their visibility.

Use `--ask DIR` with `--say` to export the layer inventory and storyboard schema. Save a response as `DIR/reply.json`, then repeat the request with `--reply DIR -o OUT`. The optional `--model` connection sends one request to the chosen provider. See [data and review limits](local-model.md#explicit-cli-model-requests). Inspect the HTML player before rendering other formats.

## One group in 475 pieces

[![One blue receptor opens into its 475 vector shapes, then returns to its original form.](media/receptor-parts.gif)](media/receptor-parts.pptx?raw=true)

[Download the editable PowerPoint](media/receptor-parts.pptx?raw=true) · [Read the example](../examples/motion/receptor.py) · [Unfold a group in Studio](studio.md#unfold-a-group)

The second receptor from the vesicle drawing contains 475 shapes. Each keeps its own path, colour, paint order and name. A small rendering of the group measures the ink density at each grid position. A minimum-cost assignment matches each shape to a position of similar tone, with a penalty for moving long strokes too far. The animation uses only translation and uniform scaling of the original paths. No raster enters the deck.

On the first and last slides, the shapes form the receptor. On the middle slide, each has its own cell. This is a study of drawing technique. The grid has no biological interpretation.

```bash
python examples/motion/receptor.py -o out/parts --formats html pptx
python sci-vector/scripts/sci_vector.py animate out/parts --timeline out/parts/timeline.json --width 1080 --fps 30 --formats mp4 -o out/receptor-video
```

## Equal areas in equal times

[Download the offline Kepler player](../examples/motion/kepler.html) and open it locally. Pause midway and compare how far each marker has travelled.

![Two equal intervals on one elliptical orbit. The shorter radius sweeps through a larger angle.](../examples/motion/kepler.gif)

The [original drawing](../examples/motion/kepler.py) shows the same planet twice, near perihelion and aphelion. Each interval spans one eighth of an orbital period. Both sectors therefore cover one eighth of the ellipse. The markers and the Sun are enlarged. This is an ideal two-body model with illustrative eccentricity 0.6. The generator solves [Kepler’s equation](https://ssd.jpl.nasa.gov/planets/approx_pos.html) at equal time steps and approximates the swept areas with narrow vector sectors. See [NASA’s explanation of the second law](https://science.nasa.gov/solar-system/orbits-and-keplers-laws/).

## Run from the repository root

```bash
python examples/motion/kepler.py -o out/kepler
python sci-vector/scripts/sci_vector.py animate out/kepler --timeline out/kepler/timeline.json --formats html gif mp4 pptx --width 960 --fps 25 -o out/replay
python sci-vector/scripts/sci_vector.py animate docs/harness/cell-states.pptx --formats html pptx -o out/walkthrough
```

Use a new output directory each time. Input goes through Studio’s `load_scene`, which accepts a graph file, a directory containing `graph.json`, a figure pack, a Studio project or the first slide of a supported PPTX. Existing Office animation timing is not imported. Check imported shapes and labels before presentation.

Without `--timeline` or `--say`, the player reveals layers in drawing order, keeping background, title and legend in view. It uses existing detail text or labels for captions and groups adjacent fragments into at most 12 steps. Check this sequence against your scientific argument.

Every bundle contains the frozen `graph.json`, static `source.svg`, replayable `timeline.json` and the requested `animation.*` files. To reproduce the motion, supply the graph and timeline together. Use the same fonts, width and frame rate for comparable raster output. If the renderer cannot find a CJK font, set `SCIVECTOR_CJK_FONT` to a compatible local font file. HTML and Office use the viewer’s installed fonts.

## Author a timeline

With `sci-vector/scripts` on the Python path, use stable layer IDs from the graph. The example below starts from the generated orbit and writes only an offline player.

```python
from pathlib import Path
from motion import Timeline, animate, reveal
from studio.document import load_scene

scene = load_scene(Path("out/kepler/graph.json"))
timeline = Timeline.model_validate_json(Path("out/kepler/timeline.json").read_bytes())
result = animate(scene, Path("out/player"), timeline)
print(result["files"]["html"])
```

`reveal(scene)` returns a new `Timeline`. Save edits with `timeline.model_dump_json(indent=2, exclude_none=True)`. For a custom layer called `probe`, a minimal JSON file looks like this.

```json
{
  "duration": 3,
  "tracks": {
    "probe": [
      {"t": 0, "opacity": 0.3},
      {"t": 1, "opacity": 1, "ease": "ease-out"},
      {"t": 2.4, "x": 90, "y": -12, "scale": 1.2, "rotation": 30, "ease": "ease-in-out"}
    ]
  },
  "pivots": {"probe": [150, 80]},
  "captions": [
    {"start": 0, "end": 1, "text": "Locate the probe."},
    {"start": 1, "end": 3, "text": "Follow the tip as the probe turns."}
  ]
}
```

- Times increase strictly in seconds. Poses use absolute offsets from the original layer in scene units. Positive y points down. Rotation is clockwise in degrees. Scale is positive, opacity ranges from 0 to 1. Omitted channels retain their last value. A missing zero-time key starts at the original pose.
- Scale and rotation act about the layer’s mark bounds centre or an explicit pivot in source coordinates. Translation follows. Untracked layers stay fixed.
- The destination key chooses `linear`, `ease-in`, `ease-out`, `ease-in-out` or `hold`. A hold jumps at the key. Captions cannot overlap. Video and slides reserve a band below the figure so subtitles never cover the drawing.

## Playback and compatibility

- **HTML** embeds native SVG, controls and transcript in one file. Drag to pause and seek. Use Space or K to toggle playback, R to replay, ←/→ to move half a second, Shift + ←/→ for keyframes and Home/End for endpoints. Reduced motion starts paused and steps between poses. The player treats labels as text and needs no network access.
- **GIF** loops with a shared 256-colour palette. Delays round to centiseconds. Use up to 50 fps. **MP4** needs `ffmpeg` with `libx264` on PATH. It produces silent H.264 with `yuv420p` and pads odd dimensions by one pixel. Both render the SVG geometry over white. Defaults are 960 pixels wide and 24 fps.
- **PPTX** contains native curves, text and editable groups on successive key slides. Start Slide Show with timings enabled. The last slide stays on screen. [PowerPoint Morph](https://support.microsoft.com/en-us/powerpoint/training/use-the-morph-transition-in-powerpoint) matches objects by [`!!` names](https://support.microsoft.com/en-us/powerpoint/morph-transition-tips-and-tricks) in the Selection Pane. Keep those names when editing. Older viewers may use the fade fallback or show individual slides. Office controls interpolation and can crossfade complex groups. Opacity applies per shape, so overlapping translucent marks may differ from SVG. Use HTML or video for precise easing. Split sequences requiring more than 500 slides.
