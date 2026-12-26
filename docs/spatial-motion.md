# Spatial sweeps

`orbit` takes a built-in scene, a local `sci-vector.spatial/1` JSON file or a folder containing `scene.json`. It recalculates depth, shadows, section faces and visible groups at every sample. All solids, transforms, camera targets and units stay in the spatial recipe. This is a view of a schematic, without time or size measurements.

From the repository root, use the Python environment with Sci Vector's usual dependencies.

```sh
python sci-vector/scripts/sci_vector.py orbit vesicle --turn -47 --elevation-to 36 --cut-from 3.96 --cut-to 0.45 --light-turn 38 --frames 32 --fps 13 --size 820 --keys 4 -o motion-vesicle
python sci-vector/scripts/sci_vector.py orbit planet --turn 360 --frames 36 --fps 12 --keys 4 -o motion-planet
python sci-vector/scripts/sci_vector.py orbit motion-vesicle/keys/011 --cut-to 0.25 --linear --draft -o motion-detail
```

Use a new output directory each time. The renderer stages the whole bundle first. A completely empty view stops the export with its frame number. When you see this, check the section direction or camera target.

## Controls

| Option | Effect |
| --- | --- |
| `--turn` | Signed camera travel from −360 to 360 degrees. The default is 90 degrees for a plain orbit and 0 when another motion is supplied. |
| `--elevation-to` | Final absolute camera elevation, −90 to 90 degrees. |
| `--light-turn` | Signed light azimuth travel from −360 to 360 degrees, independent of the camera. |
| `--cut-plane` | Choose an existing section plane by number, starting with 1. The other planes retain their original offsets and normals. |
| `--cut-from`, `--cut-to` | Initial and final offsets in the scene's world units. An omitted end uses the original offset. Objects with `cut: false` stay whole. |
| `--finish` | Change the scene surface treatment. Per-object finishes take priority. |
| `--frames`, `--keys` | Render 3–96 sampled views, 24 by default. Keep 2–12 editable views, 3 by default, up to the sample count. |
| `--fps`, `--size` | Use 1–30 fps and a 240–1200 px preview long edge. Defaults are 12 fps and 720 px. |
| `--linear` | Use constant speed along a partial sweep. By default the camera eases into and out of each turn. |
| `--mp4` | Also write `orbit.mp4`, a silent H.264 video of one complete playback cycle. Requires ffmpeg with libx264 on PATH. |
| `--draft`, `--full` | By default all preview frames use draft geometry sampling and editable views use final sampling. Use one flag to set all outputs to the same quality. |

A complete camera or lighting revolution uses constant speed and omits the duplicate final view. This applies when all moving angles complete a full turn and elevation and plane offsets finish where they started. Other sweeps return through the intermediate views, for a loop length of `2 × frames − 2` samples. The GIF rounds timing to centiseconds. Identical consecutive images may be merged by the GIF encoder.

## Deliverables

- Open `index.html` locally to play, pause, scrub, adjust speed, jump to a key or save a PNG. It embeds all preview images and works offline as a single file. It respects reduced-motion preferences.
- `orbit.gif` is a looping preview with a shared palette. `contact.png` shows up to six evenly spaced samples. Transparent backgrounds are shown on white in previews.
- `keyframes.pptx` contains one slide per editable view. Native PowerPoint paths retain that view's lighting and occlusion. The notes record the view and any visibility issues. For a different angle, reopen the corresponding spatial recipe.
- `keys/NNN/` includes `scene.json`, `graph.json`, `source.json` and individual PPTX, SVG, PDF and PNG figures. Numbers start at 001.
- `scene.json` at the root is the original spatial recipe. `orbit.json` stores all settings, playback order, key indices, viewing angles, section offset and preview visibility flags. `never_clear` lists parts hidden or below the renderer's visibility threshold in every sampled preview. `edge_frames` flags projected subject bounds near the page edge. Inspect key-specific `source.json` when final sampling differs.

To reproduce a sweep programmatically, add `sci-vector/scripts` to the import path and use the stored parameters.

```python
import json
from pathlib import Path

from spatial_motion.flight import Plan, load
from spatial_motion.output import build

source = Path("motion-vesicle")
report = json.loads((source / "orbit.json").read_text(encoding="utf8"))
build(load(source), Plan.model_validate(report["plan"]), Path("motion-replay"))
```

Spatial sweeps and the existing `animate` command serve different workflows. Use `animate` for a timeline of flat artwork and caption changes. A PowerPoint edit belongs to its projected view and does not change the spatial recipe.
