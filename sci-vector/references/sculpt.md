# Sculpted 2.5D illustrations

Use this for any 2.5D figure meant to be looked at: an opened cell, a tissue block, an organ, a vesicle, a device. You model solids in a short Python file. The command lights them together and traces every object as a named group of native paths. `scene` stays the choice for a quick section whose solids the user wants to move in Studio.

Open [the target](sculpt-board.jpg) before you start. That is the level to reach. Ellipsoids and pipes with nice colours do not reach it, whatever the palette. **Form does most of the work, light the rest, colour the least.**

## Work in this order

1. **Facts.** List the parts, what sits inside what, what joins what, and which counts matter. Look up what you are unsure of. A beautiful wrong figure is worthless.
2. **One cut.** Decide what the opening reveals, then choose one: a bowl (level cut, seen from above), a wedge (one octant lifted out), a block (front and side faces) or a half laid on its back. Turn the opening toward the viewer.
3. **Read one ready subject in full**, the one nearest to yours. `sculpt --list` prints the paths. `cell` and `plant` are bowls, `vesicle` a wedge, `tissue` and `villus` blocks, `kidney` a half, `artery` a tube stepped back layer by layer, `alveolus` a cluster with two opened sacs, `bacterium` a rod cut lengthwise, `neuron` an opened body with thin branches, `synapse` a flat section of two cells that runs off the page. Copy its structure, not its anatomy.
4. **Draft the hero alone** with `--only`, then add the rest.
5. **Look, name the three worst things, fix them.** Do this at least three times. Open both `figure.png` and `closeups.png` each time, beside the target. The printed review finds measurable faults only. Passing it is where judging starts. Then review the figure as [art direction](art-direction.md) describes: against the target or an approved figure, never only against your previous draft.
6. **Deliver** without `--draft`. Look again: fine lines and beads change at full size.

```sh
python scripts/sci_vector.py sculpt --list
python scripts/sci_vector.py sculpt my_subject.py --draft -o draft-01
python scripts/sci_vector.py sculpt my_subject.py --draft --only nucleus -o draft-02
python scripts/sci_vector.py sculpt my_subject.py --draft --look nucleus golgi -o draft-03
python scripts/sci_vector.py sculpt my_subject.py --verify -o final-01
python scripts/sci_vector.py sculpt final-01 --verify
```

`--look` puts named parts in the close-ups. `--clear` leaves out paper and shadow for a transparent background. `--verify` tests the slide in desktop PowerPoint after the drawing is saved. If PowerPoint was busy, run the last line on the finished folder. Nothing is drawn again.

## Rules

**Form**
- No bare balls, eggs or pipes above bead size. Open it, give it lobes or surface relief, or join it to a neighbour with `smin`.
- A cut face always shows structure: a pale membrane band, an interior sunk 0.1–0.2 below the rim, folds, fibres, seams or nuclei. Model folds as standing walls, not as a zigzag line on top.
- Neighbouring cells share walls. Build them from planes between seeds (see `tissue`), never as separate eggs.
- Vessels branch step by step and taper. Draw every branch as one `spline` from the root to its tip, so shared stretches coincide and forks come out round. End a free vessel with `bore`.
- Every turn is round. Give a hairpin, such as a capillary loop, three points across its top. Two points make a spike.
- On a block, vessels and ducts lie half sunk in the face, and trunks leave through its edge. A tube on top of a face with loose, pointed ends looks like a sticker.
- Lines thinner than about 0.03 are a `cloud` of splines or a relief in the field. As a `tint` they break into dashes and look like dirt.
- Everything rests in, on or against something. Sink objects 20–40% into a pool or floor.

**Composition**
- Three sizes: one hero at 15–35% of the subject, three to six supporting forms, then one or two layers of fine detail in a single `cloud`.
- Place small things along a story (vesicles from Golgi to membrane) or at random with a minimum distance. Even confetti, rows and diagonals look generated.
- Camera `elevation` 27–41 for objects, 54–62 for something lying flat. `azimuth` walks the viewer to the right, so 28 shows the front and right side of a block.
- Leave out `span` and `target` and the subject is framed for you. The log prints the values. `span` is the height of the page in scene units, `target` the scene point in its middle.
- Cells and axons may run off the page. Set both values and name those sides: `bleed=("left", "top")`.
- Repeated objects differ in size, turn and load. Identical ones look stamped.

**Colour**
- The largest surfaces get the palest, quietest inks. One warm accent, under about 15% of the subject. The darkest ink goes to small parts.
- Same kind of object, same ink. Use named inks. For a colour the user asks for, write five or six hex stops from dark to light in one string, `"7E2E20 A04A34 D8805E F4C7AC FAE0CC"`, shifting hue: cooler and more saturated in the dark, creamier in the light.
- No gloss, white highlights, gradients, outlines, pure black or pure grey.

## Kit

`from sculpt import ...`. Units are arbitrary, Z is up, the viewer looks from -Y. Fields take an `(n, 3)` float32 array and return distances, negative inside.

| Need | Use |
| --- | --- |
| Solids | `ball(p,c,r)` `egg(p,radii,c)` `rod(p,a,b,r)` (`r` may be a pair) `disc(p,radius,thick)` `box(p,half,r)` `plane(p,normal,offset)` |
| Combine | `np.minimum` joins, `np.maximum(a,-b)` cuts, `smin/smax(a,b,k)` do so with a fillet, `merge(a,b,…,k=)` also says which piece each point belongs to |
| Lines and beads | `spline(points,step)`, `tube(points,radius)`, `Cloud(list_of_point_arrays, radius_or_list)`, `lattice(n)` for even points on a sphere, `wave(p,size,seed)` for noise near -1 to 1 |
| Ready objects | `nucleus` `mitochondrion` `golgi` `lysosome` (any opened sac: set `label`, `ink`, `contents`) `centriole` `protein` (`seed`, `lobes`, `stretch`) `cloud` `vessel` |
| Other imports | `numpy`, `scipy.spatial`, `scipy.ndimage`, `scipy.interpolate` and common standard modules work in every installation. |
| Object | `Part(id, label, ink, f, (lo, hi), at=, turn=(x,y,z degrees), size=, tint=, inks=, …)`. `lo, hi` must enclose the solid in its own frame. |

`tint(p, cut)` returns an ink number per point: 0 is the part's own ink, 1 the first of `inks=(("Name","ink"), …)`. `carve=lambda p: p[:,2]-0.3` removes the world above 0.3 and marks the face as `cut`.

Three joints people get wrong. The code is in `synapse`:

- **A hollow that opens outward** (fusion pore, duct, crypt). Take the hollow from the *solid* with `smax(solid, -hollow, k)`, then make the wall from the result: `np.maximum(d, -d - thickness)`. The lining and the outer membrane become one sheet.
- **An opened bag with a floor.** `np.maximum(d, -np.maximum(d + thickness, level - p[:, 2]))` keeps a floor at `level`, so contents can rest on it.
- **A protein through a membrane.** One part whose waist lies in the wall, turned to the local normal. Its feet must show on the far side of the section.

Inks, dark to light: `shell cyto skin head brush pearl teal` (sea greens), `steel slate vein` (blues), `violet lilac chromatin plum mauve indigo`, `coral artery cells blood pyramid` (reds), `peach rose cortex muscle stroma lumen clay` (flesh), `honey goblet plasma tail ochre fat` (golds), `moss sage` (greens), `cream sand`. A colour the list lacks is one string of three or more hex values, dark to light: `"47644A 60835C 84A669 ACCA84 D2E3AA"`.

| Knob on `Part` | Broad wall | Object | Beads, lines |
| --- | --- | --- | --- |
| `tones` | 13–15 | 7–10 | 2–5 |
| `grain` | 0.02–0.03 | 0.03–0.05 | default |
| `least` (smallest wash) | 400–1500, but 20 if objects cross its rim | 3–8 | 1 |
| `detail`, `soften` | 6.5, 0.6 | 4–5, 0.45 | 2.6–3.2, 0.3 |
| `base` (floor, sun, sky) | 0.16, 0.56, 0.30 | default | 0.25, 0.5, 0.3 |
| other | `lift=(0, 0.14)` lights a deep hollow | `floats=True` if it should touch nothing | `casts=False` |

## Smallest example

```python
import numpy as np
from sculpt import Part, cloud, egg, mitochondrion, protein, smax, wave

def shell(p):
    return smax(egg(p, (4, 3.4, 2.8)), -2.0 - p[:, 2], 1.2)  # A flat foot.

def pool(p):
    d = shell(p) + 0.24
    level = -0.5 + 0.06 * wave(p * np.float32((1, 1, 0)), 2.2, 3)
    climb = 0.28 * np.exp(-np.maximum(-d, 0) / 0.22)  # The liquid climbs the wall.
    return smax(d, 0.85 * (p[:, 2] - level - climb), 0.1)

def build():
    box = ((-4.1, -3.5, -2.1), (4.1, 3.5, 0.3))
    band = lambda p, cut: np.where(cut & (abs(shell(p) + 0.12) < 0.04), 2, cut).astype(np.uint8)
    parts = [
        Part("wall", "Envelope", "shell", lambda p: np.maximum(shell(p), -shell(p) - 0.24), box, carve=lambda p: p[:, 2] - 0.25,
             tint=band, inks=(("Section", "cream"), ("Section · core", "skin")), tones=14, grain=0.022, least=900, base=(0.16, 0.56, 0.30)),
        Part("pool", "Cytoplasm", "cyto", pool, box, grain=0.035, base=(0.16, 0.50, 0.34)),
        mitochondrion("mito", (1.4, -0.9, -0.3), (12, 0, 15), 1.1, seed=1),
        protein("enzyme", "Enzyme", (-1.3, 0.2, -0.2), 1.0, "violet", seed=4, lobes=12),
    ]
    rng = np.random.default_rng(2)
    dots = np.column_stack([rng.normal(-0.2, 0.9, 40), rng.normal(-1.7, 0.35, 40), np.full(40, -0.46)])
    parts.append(cloud("dots", "Ribosomes", dots, 0.06, "plum", tones=3, detail=2.6, least=1, soften=0.3, casts=False))
    return dict(title="Opened sac", parts=parts, elevation=40, span=8.4, target=(0, 0, -0.6), floor=-2.0)
```

`build()` may also return `w`, `h`, `azimuth`, `bleed`, `paper` (hex or None) and `reach` (how far hollows darken). `floor` is the table that catches the shadow.

## What you see and what to change

| On the picture | Change |
| --- | --- |
| Camouflage blotches on a broad wall | `grain` down to 0.022, `least` up to 1000 or more. In deep shade also raise the first number of `base` to 0.24 |
| Concentric rings, marble look | It is a bare ball. Change the form. Do not add tones |
| Flat, lifeless hollow | `lift` for that ink, or turn the opening toward upper left |
| A thin band turns dark where objects cross it | `least` is too high for its short pieces. Give that part 20 or less |
| Dotted slits, crumbs along thin sheets | The field is steep. Lower `relax` to 0.45–0.6 |
| Edge cut off straight | `box` is too small |
| Beads lost their light | `least` 1, `soften` 0.3, `detail` below 3 |
| Thin dashes or specks on a surface | A `tint` line that is too thin. Draw it as a `cloud` or leave it out |
| Vessel ends like thorns | Sink the end, end it on another vessel, or let it leave through the edge |
| A tube shows its beads or ripples | Points of the line closer together: at most a third of the radius |
| Vessels look like bent wire | Fork at a shallow angle, narrow each branch (0.8 of its parent) and follow the surface |
| Pores like a golf ball | Smaller, more, shallower: radius about 3% and depth 2% of the sphere |
| Object sits like a sticker | Sink it, or lower the floor. Check that it casts |
| Everything shouts | Repaint the two largest parts paler, keep one accent |
| Slow draft | Tighten `box`, fewer `wave` calls, `--only` |

## Hand over

Say that form, colour and counts are schematic unless they come from data. Name what you simplified. List the design choices you made for the user, as [art direction](art-direction.md#8-report-the-choices-the-brief-left-open) describes. In PowerPoint each part is one group. A moved part keeps its light and the edge where something covered it, so move solids in the Python file and draw again. Run only subject files you or the user wrote.
