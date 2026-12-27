# Moiré patterns

[Open the browser study](https://sci-vector.pages.dev/moire) or [try a 9° twist](https://sci-vector.pages.dev/moire?angle=9&layer=both).
The browser and Studio share the same geometry, measuring line and 4× detail.

In Studio, open **Tools → Draw & compare → Moiré patterns**. The teaching plate opens over the current figure. Close it with **Close** or Escape to return to the same project.

1. Start with **Both** at 5°. The blue lower lattice stays fixed. The orange upper lattice turns about the common centre. Use the slider or its arrow keys to vary the twist from 0° to 12° in 0.1° steps.
2. Compare **Lower** and **Upper**. Each consists of the same triangular array of dots. The slider is disabled while the fixed lower layer is shown alone. The central ring and the **4× detail** always show the same layers at the same twist.
3. Return to **Both**. Change the twist from 5° to 9°. The bright regions move closer together, and the envelope length decreases from about 11.46 to 6.37 dot spacings.

## Reading the scale

Let *a* be the distance between nearest neighbours within one lattice. At a distance *r* from the centre, the relative displacement caused by a twist *θ* has magnitude 2*r* sin(*θ*/2). A displacement of one lattice spacing along a primitive translation gives the characteristic envelope length *L*.

For these two rigid lattices of equal spacing and 0° < *θ* ≤ 12°,

$$
\frac{L}{a}=\frac{1}{2\sin(\theta/2)}.
$$

The line joins two neighbouring centres of the geometric envelope. When either end would run off the drawing, Studio hides the line and keeps the numerical estimate. If *L* exceeds the field diameter, the readout says so. At 0° the lattices coincide and no finite moiré length exists. A single layer has no moiré readout.

This is a geometry demonstration. The envelope length need not be an exact atomic supercell period. The model does not predict lattice relaxation or electronic properties.

## Editing the slide

**Download PowerPoint** saves one slide with both layers at the selected twist, even when only one is visible. The magnifier and measuring line stay in the interactive view.

In PowerPoint, open the **Selection Pane** and select **Upper lattice**. In **Format Shape → Size & Properties**, set **Rotation** to 9° and then to 0°. Keep **Lower lattice** at 0°. Both native groups share one pivot. Each row is an editable compound path. The formula, reference values and notes are static text. Return to Studio for a live calculation.
