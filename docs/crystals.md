# Crystal structures

In Studio choose **File → Crystal structure · CIF**. On the [browser page](https://sci-vector.pages.dev/crystals) use **Crystals** next to **Molecules**. The starting example is an excerpt of [COD 7050897](https://www.crystallography.net/cod/7050897.html), aspirin at 100 K, from [Wilson (2002)](https://doi.org/10.1039/b203775k). Both editors process local coordinates on your device.

## Look up a structure

Choose the database before typing a bare number. You can also paste a prefix such as `COD 2006278` or `CCDC 2502324`. The same digits can mean different structures in different archives.

- **COD** accepts seven-digit IDs. Choose **Draw** for a public record. Four public-domain geometry excerpts work offline, [aspirin 7050897 and 7050900](https://doi.org/10.1039/b203775k), [benzene 4501704](https://doi.org/10.1021/cg1002594) and [sucrose 2300557](https://doi.org/10.1107/S1600576715018233). Try [ibuprofen 2006278](https://www.crystallography.net/cod/2006278.html) for an online lookup.
- **CCDC** accepts a deposition number or a data DOI beginning with `10.5517/`. Choose **Find**. If the structure is absent locally, **Open CCDC** takes you to [Access Structures](https://www.ccdc.cam.ac.uk/structures/). Complete the [download checks](https://support.ccdc.cam.ac.uk/support/solutions/articles/103000306188-how-do-i-download-cifs-from-the-access-structures-service-) there. Drop the resulting CIF onto the page or choose **Open CIF**. A multi-block file opens at the matching number or data DOI. Dismiss the lookup to open an unrelated file. A publication DOI can refer to several deposits. Use the archive to search by publication.
- **Local CIF** opens directly without a number or network connection once the editor has loaded. Drawing, rotating, changing style and exporting reuse the loaded coordinates. A failure to find a new ID leaves the previous drawing in place. Check the ID above the title before exporting.

### Reuse a file

On the web, select **Save CIF in browser → Save this CIF** on a private device. The browser stores the entire CIF, including all blocks and any embedded text or reflection data, in IndexedDB. Use **Saved CIFs** or enter an ID from those blocks to reopen it. Matching uses the archive tags inside the file. If several copies match, the open file takes priority, then the most recently saved copy. **Remove** clears that browser copy. Keep your original file. Browser storage is specific to the browser profile and site and can be cleared or unavailable in private browsing. The self-contained HTML works offline for local files and saved records in browsers that allow storage for local pages. In Studio use **Create project** and reopen the project to reuse its CIF.

### Where the data comes from

Studio and [Crystals on Cloudflare Pages](https://sci-vector.pages.dev/crystals) fetch individual records from the [COD archive](https://wiki.crystallography.net/communicatingwithcod/). If COD is temporarily unreachable, the Pages site retries through the [University of Granada mirror](https://qiserver.ugr.es/cod/). It checks the COD number in the returned file and identifies mirror results in the editor. A missing or withdrawn entry does not trigger a retry.

The GitHub Pages and portable editions use the [6 July 2026 CC0 snapshot by LMucko](https://huggingface.co/datasets/LMucko/crystallography-open-database). The compact index contains only COD numbers in snapshot row order. The browser requests one row from Hugging Face on demand, then verifies both the row number field and the CIF identifier. New records, some large row groups and unsupported CIFs may be unavailable. Follow **Open COD** to check the original revision or download the CIF manually. Credit the original authors in all cases. No local CIF is uploaded to these archives.

## Make a drawing

1. Look up a record or select **Open CIF**. If the file contains several coordinate blocks, select the block beside the title. Use **Molecules** for PDBx/mmCIF.
2. Choose a molecule, motif, chain, layer, crystal packing or thermal ellipsoid view where available. Drag the illustration to rotate it. Arrow keys turn five degrees, or one with Shift. Double-click to reset. Select an element in the key to spotlight it.
3. **Porcelain** starts every new session. Change the style without changing the view, rotation, element selection, visible contacts or atom size. **Compare** pins the current style and cycles the other pane through the same camera. Only the active style is exported.
4. On the web, **Export** makes an editable PowerPoint slide, SVG, PNG or Studio graph. In Studio, **Create project** keeps the original local CIF and view settings. Under **Figure → Crystal settings** choose **Change crystal style or view** to create a new drawing from the coordinates. Hand edits stay with the original drawing. A private project archive includes the source file. A standalone graph contains the drawing only.

| 01–04 | 05–08 | 09–12 |
| --- | --- | --- |
| Porcelain | Poster | Halftone |
| Facets | Notation | Cut paper |
| Engraving | Enamel | Chrome |
| Darkfield | Blueprint | Soft clay |

## Crystal packing and thermal ellipsoids

**Crystal packing** outlines the unit cell, marks the origin and the a, b and c axes, and looks close to the shortest axis. Finite molecules stay whole. A closed group of hydrogen-bonded molecules, such as a carboxylic acid dimer, stays together. A group centred on a side face or edge appears on both sides, so molecules can extend beyond the outline. Atoms of an extended network are repeated on opposite faces. Cell edges nearer to the reader are heavier.

In a molecular crystal, molecules are drawn as rods, with small spheres for elements other than carbon and hydrogen. One molecule or hydrogen-bonded group keeps full color and the others fade, so the repeating unit is easy to find. The choice is made among the largest molecules or groups, not solvent or small ions, and favors one that is seen face on, near the middle of the cell and not covered by its neighbors. It has no crystallographic meaning. Clear **Highlight one molecule** or **Highlight one group** to color every molecule alike. Selecting an element in the key replaces the highlight. Structures with an extended network, and simple ionic solids, keep full spheres and have no highlight.

Dashed lines mark likely hydrogen bonds found from the listed H positions, including when H is hidden. The donor is N, O or F. The donor–acceptor distance is at most 3.2 Å for N, O or F, 3.5 Å for Cl and 3.6 Å for Br, and the D–H···A angle is at least 130°. Chlorine or bromine bonded to carbon is not treated as an acceptor. With H hidden the line joins donor and acceptor. Clear **Hydrogen bonds** to remove the lines. These limits are a drawing aid. Compare them with the hydrogen-bond table of the refinement.

**Thermal ellipsoids** appears when the CIF lists anisotropic U or B values. Each ellipsoid encloses 50% probability. Three curves mark its principal planes, and an open octant shows the principal axes. Atoms moved by a symmetry operation use the correspondingly rotated tensor and share a number, such as O1#1. The note lists each operation. The view shows the asymmetric unit with its molecules completed, or the local motif of an extended network. Atom size is fixed because it is measured. Atoms with isotropic values are spheres at the same probability. H atoms without refined ellipsoids are small spheres of fixed size, and a dot marks an atom without a usable tensor. The note under the drawing lists these.

## Follow an atom across views

Select **Linked views** when the CIF block has both a molecular view and crystal packing. Start with the aspirin example. Click an oxygen in the molecule, the 50% ellipsoids or the packing diagram. For overlapping atoms and keyboard access, use the **Pick an atom in any view** list. If the block lacks usable displacement tensors, the plate contains just the molecule and packing.

The blue dot marks one instance. **With copies** also draws open rings around symmetry and translation copies of the same source site. **Instance only** hides those rings. The label identifies the source site within the CIF block. Its wrapped fractional coordinates and three integer translations identify the particular instance.

Try **Original** and **Adjacent +b** with O1 in aspirin. The second window shifts the packing by one cell along *b*. The selected coordinates stay fixed. **Absent** means that the selected instance falls outside that view, even if it contains other copies. Use **Undo** and **Redo** to revisit selections, windows and layouts. Opening another CIF or switching blocks starts a new selection.

Choose **89 mm** for a narrow plate or **183 mm** for a wide one. Each view keeps its caption and marks together in an editable PowerPoint group. Linked views use fixed cameras and omit contact lines. Select an individual view to rotate it or change its style.

In Studio, choose **Create project** to keep the CIF, its file digest, the block and the linked settings. Under **Figure → Crystal settings**, **Change crystal style or view** reopens those settings. Redrawing creates a separate project so manual edits stay with the original. Export the complete plate for a print-sized SVG, PDF or PowerPoint slide. To [bring PowerPoint edits back](studio.md#bring-powerpoint-edits-back), keep the original slide dimensions. Studio recognises the small rounding of page dimensions introduced by PowerPoint.

## Reading a CIF

Use a plain UTF-8 CIF 1.1 file with a unit cell, atom labels and fractional positions, up to 16 MiB. The reader understands explicit symmetry operations in the modern or legacy loop, geometry-table links with symmetry codes on either end, numeric uncertainties and conventional-cell translations. Missing operations do not trigger an online lookup. Unless P1 is explicit, a missing operation list limits the drawing to supplied coordinates. Missing geometry records produce positions only. Hydrogen is off by default. Check the on-screen notes for partial occupancy, disorder, omitted contacts and boundaries.

The dimension of the selected network follows independent [cycle translations](https://www.nature.com/articles/s41524-020-00409-0). A finite molecule is completed across boundaries before packing. Extended networks show bounded fragments. Generic views use the supplied geometry table, omit partial sites, very short heavy-atom contacts and long K–S contacts, and require review. A geometry record does not establish chemical bond order. Material and lighting are illustrative, as is symbol size outside the thermal ellipsoid view. For large views, the editor simplifies highlights and labels. Individual views are limited to 1,600 sites and 4,800 links.

Two optional framing presets for [Cabral et al. (2026)](https://doi.org/10.1021/acsami.6c00401) are applied to matching deposits after checking the relevant connections. [CCDC 2502323](https://doi.org/10.5517/ccdc.csd.cc2pzw3p) shows the local Ag environment, a 2D layer and adjacent layers. [CCDC 2502324](https://doi.org/10.5517/ccdc.csd.cc2pzw4q) shows a silver ladder, a K–sulfonate layer and the 3D framework. Those views omit H, partial K3 and water sites O6 and O7 where applicable. Dashed lines show Ag···Ag contacts. The archive files are not bundled. Open your own files and retain the original citations.

## Maintaining the two editions

The source is in `sci-vector/scripts/studio/web/crystal`. Run `python tools/build_crystals.py` to refresh the static files. With `SCI_VECTOR_BROWSER=chrome`, run `python -m pytest tests/test_crystals.py tests/test_linked_crystals.py` to check both editors, including import, rendering, export and reopening a project.

To publish [Molecules and Crystals together](https://sci-vector.pages.dev/), build a fresh directory from the release checkout. Verify the output contains only public assets, then deploy that directory from a Wrangler session with access to the project.

```sh
python tools/build_cloudflare.py site-output --domain sci-vector.pages.dev
wrangler pages deploy site-output --project-name sci-vector --branch main --no-bundle
```

Only `/api/*` invokes the Pages Worker. The browser keeps saved CIFs on the origin where they were saved. Files saved on another domain need to be opened once on this site.

For a standalone site that reads the current COD archive, run `python tools/build_crystals.py --pages Crystals-Pages.zip` with a new output name. This produces a [Cloudflare Pages advanced-mode site](https://developers.cloudflare.com/pages/functions/advanced-mode/) with a fixed, same-origin COD endpoint and a one-hour public cache. Deploy only on a host that runs the included `_worker.js`. The editor in `docs/play` continues to work on static hosting.

To rebuild the static index, use `python tools/build_cod_index.py cod_full.parquet` with pyarrow and the CC0 snapshot at revision `7d0b1c92860e8092ac469c6d3780f9666c305692`. Recheck the row count, snapshot date and retrieval tests before switching snapshots.
