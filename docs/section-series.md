# Three vesicle sections

[Open the browser study](https://sci-vector.pages.dev/sections) or [start with the hatched detail](https://sci-vector.pages.dev/sections?cut=deep&style=etched).
The page loads the same fixed views prepared by Studio. Switch cuts below the
figure and choose **Enlarge detail** to inspect the observation field. Exports
retain the entire plate, including the overview.

Open **Tools → Cutaway studies → Compare three vesicle cuts** in Studio.
The preset uses the bundled vesicle model, independently of the current drawing
and the controls for a custom study. Return with **Back to custom study** or
**Escape**. An unfinished custom study and its pending preview stay in place.

The **deep** cut appears first so you can see cargo 06 while the other views
render. Select any finished cut below the figure. A first run can take tens of
seconds. Studio renders the three views in sequence and reuses them when
you change the rendering style. **Cancel task** stops the current job.

## Reading the figure

All three views use the same 17 model parts, camera (0° azimuth, 27° elevation),
framing and illumination from the left. The offset changes the lower edge of
the opening in model units. Each cut is a new rendering of the same schematic.
The sequence carries no information about time, motion or physical size.

| Slide | Cut | Offset | Expected appearance of cargo 06 |
| --- | --- | ---: | --- |
| 1 | Shallow | +0.55 | Covered by the membrane |
| 2 | Middle | 0 | Still covered |
| 3 | Deep | −0.55 | Partly exposed at the lower rim |

The fixed circle identifies an observation field. Its line connects the field
to the **3× detail**. Only the small dark dot with a light rim marks cargo 06
(`cargo-6`). It disappears when the particle is covered. The default **Two-tone
focus** reserves orange for this particle. **Full colour** retains the model's
material colours. **Hatched detail** adds vector hatching inside the enlarged
field while keeping the overview in two tones.

## Saving and editing

- **PDF** and **SVG** save the selected view at 183 mm width. Check type,
  stroke widths and colour against the intended journal's requirements.
- **Three slides · PPTX** saves the full sequence in the selected style with
  editable shapes, live text and speaker notes. The slide order always runs
  from shallow to deep. In the PowerPoint selection pane, names beginning with
  `detail-` identify the enlarged shapes. The `field` and `cargo-marker`
  layers are separate shapes or groups.
- These are projected drawings. Moving a foreground shape can uncover paint
  underneath it. Changes in a slide do not update the other views, light,
  visibility or marker. Render the preset again for the original alignment.

## How the view is built

The worker renders each section at the standard full resolution of `sculpt`.
It paints the target white and other parts black in a temporary copy, in the
original drawing order. Pixels above 200 on this 2880 × 2160 mask count as
visible target paint. The marker sits in the widest clear part inside the
field, with enough room for its rim. A hidden layer can still contain paths
behind the membrane, so its presence alone cannot establish visibility.

The detail clips the same ordered vector washes to a circle centred at
(680, 754) with a radius of 103 in the 1440 × 1080 source drawing. It samples
curved contours before clipping and scales the result by three. The downloads
contain native paths and text. Studio keeps a `sections.json` record alongside
the generated files with the base recipe, offsets, field, mask settings,
visible pixel counts and marker positions.
