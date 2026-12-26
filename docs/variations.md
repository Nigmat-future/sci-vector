# Editions, Orbit and Layer Explorer

## Choose a source

In Studio for Windows, choose **File → 2.5D scene**. The scene list and the CLI use the same ten recipes. A finished illustration opens as a separate drawing. Add “spatial recipe” or “空间配方” to a brief to open the camera controls for a matching recipe.

| Starter | English brief | Chinese brief |
| --- | --- | --- |
| cell | Animal cell | 动物细胞 |
| tissue | Epithelial tissue block | 上皮组织块 |
| kidney | Kidney | 肾脏 |
| vesicle | Vesicle | 囊泡 |
| chloroplast | Chloroplast | 叶绿体 |
| mitochondrion | Mitochondrion | 线粒体 |
| planet | Rocky planet | 岩质行星 |
| cable | Seven-conductor cable | 七芯电缆 |
| spiral | Logarithmic spiral | 对数螺旋 |
| weave | Plain weave | 平纹织物 |

Use **Camera** to change the projection. The scene finish applies to objects with no material override. **Object** lists the selected object's override. Camera drafts are saved separately for each starter and project. **Save recipe** preserves the geometry. **Editions** or **Orbit** can take the current camera draft without changing a saved projection. Both tools also accept a local spatial `scene.json` from **Open recipe**.

The brief “比较叶绿体材质” opens Editions. “Batch recolour” opens Colour, “Animate the lighting” opens Orbit and “生成分子图谱” opens Atlas. References to a previous version or an existing PowerPoint file take priority and prompt you to edit a copy.

## Compare editions

1. In **Tools → Editions**, choose Chloroplast. Select Gouache, Halo, Lacquer and Contour. Select Original and Marine. The eight results are ordered by palette, then finish, in the preview, the deck and the PDF. A study accepts at most 24 combinations.
2. Under **Protect objects**, choose the outer envelope. This preserves its base colour, section colour and material. Lighting and an overlapping object can still change displayed pixels. Each unprotected object uses the selected study finish. Switching the material on the original scene preserves object-level overrides.
3. Choose **Compare editions**. Pin a reference and select a second view from the strip. **Split view** moves a divider across the images. These are draft projections. The final copy uses full-quality curves.
4. Check shared category colours against the legend before accepting a version. A non-original palette maps the first eight distinct base and section colours to eight slots, then repeats. Collisions with protected colours are checked too.
5. Choose **Create editable copy**. Studio opens a new project in **Colour**. Exact map keys address projected pigments. A layer may contain several paint colours. Check the affected IDs before applying one revision. **Selection** limits changes to the selected layers. Protected IDs stay excluded until the protection switch is cleared. A saved map can also be used on a different drawing with matching source pigments.

**Prepare comparison files** creates a comparison ZIP with the source recipe, ordered gallery, PDF, slides and per-edition folders. Extract the complete archive before opening the gallery. These comparison slides are for comparison and manual editing. To return a PowerPoint edit to Studio, use a full project export from the chosen copy and retain its checkout. The copy records the source recipe, protected and projected IDs, palette, finish, parent revision and prior study exports in `scene-source.json`. The project history stores subsequent edits to the flat projection separately. An earlier view remains available under **Before Editions**. A new rendering starts from the chosen spatial recipe.

## Animate and explain

In **Tools → Orbit**, choose the movement and endpoints. Camera and light moves use degrees. Section moves require an existing plane and use spatial offsets. A complete turn plays each sample once. A partial sweep returns through the interior samples. For 32 samples the resulting counts are 32 and 62 playback frames respectively. Studio displays the actual duration at the nearest supported integer frame rate from 1 to 30 fps. This is illustrative timing.

- **Preview orbit** renders draft geometry and provides playback and single-frame inspection. Check hidden or tiny objects, edge contact and the first reported empty frame. A visibility flag may reflect the camera, a cut or occlusion. Go to the listed frame and adjust the recipe.
- Mixed quality uses draft playback and full editable keys. Inspect changes in visibility, edge flags and mark counts. Full quality uses final geometry throughout. Cancellation stops at a safe stage boundary and publishes no partial result.
- **Narrated sequence** accepts an ordered list of key numbers, spatial object IDs, captions, zoom factors and durations. For an example, use the rocky planet, rotate the light from −45° to 45° and select three keys. Add a chapter on the crust at key 1 and another on the inner core at key 3. Missing or hidden targets stop publication and identify the chapter. Select another visible object or adjust the section.
- Extract the ZIP to access the offline viewer, GIF, editable keyframe deck, static key projections, recipes and visibility reports. Open **story/animation.html** for a narrated sequence and inspect **story/chapters.json** to follow the link between a spatial object and a projected layer. The companion 2D graph and timeline are reusable. Use **Open recipe** with **playback.json** to restore a Studio movement and its narration. Silent MP4 export additionally needs ffmpeg and libx264.

## Explore a drawing offline

In **Export → Layer Explorer** or **Tools → Layer Explorer**, check the visible and excluded IDs. The self-contained page includes visible paths, text, IDs and names. Original reference files, hidden layers and the project journal stay private. A reader can isolate covered artwork and save a layer as SVG. Review all visible labels and credits before sharing.

Choose the opening language and download the HTML. The reader can switch between English and Chinese. Press **/** to search labels, IDs and text, **Enter** to select, **↑** or **↓** to step, **I** to isolate or restore, and **Esc** to reset. The recognition quiz uses the names in the drawing. It does not validate the scientific content.

See [CLI examples and formats](../sci-vector/references/editions.md).
