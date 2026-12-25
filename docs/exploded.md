# Pull a structure apart

[![Five assemblies pulled apart along one axis: a clathrin-coated vesicle, ATP synthase, the nuclear pore, a rotavirus and a nucleosome.](media/exploded.jpg)](media/exploded.jpg)

`explode` draws an exploded axonometric in matte gouache. The layers of an assembly stand above each other on one axis, all at the same scale. The view is a parallel projection, so a layer keeps its size and its angle wherever it moves on the slide. You can close the stack, spread it or reorder it in PowerPoint without a redraw.

Clone the repository, install the dependencies with Python 3.11 and run the commands from the repository root.

```bash
python -m pip install -r sci-vector/requirements.txt
```

```bash
python sci-vector/scripts/sci_vector.py explode --list
python sci-vector/scripts/sci_vector.py explode motor -o out/motor
python sci-vector/scripts/sci_vector.py explode 7K00 --layers
python sci-vector/scripts/sci_vector.py explode 7K00 -o out/7k00 --draft
python sci-vector/scripts/sci_vector.py explode my-recipe.json -o out/mine
```

Give a recipe from `--list`, a PDB ID, a local mmCIF file or a recipe file of your own. `--layers` prints the layers without drawing them. `--draft` works at half the resolution for a quick look. Coordinates are downloaded once and kept in `~/.cache/sci-vector/structures`. `--offline` uses local and cached files only.

| Recipe | Layers | PDB ID |
| --- | --- | --- |
| `coat` | Clathrin coat, upper membrane with adaptors, transferrin receptor, lower membrane, lower coat | 1XI4, 2VGL, 3S9L |
| `motor` | Catalytic head, central stalk, c-ring and stator of human ATP synthase in a membrane patch | 8H9S |
| `pore` | Cytoplasmic ring, outer nuclear membrane, inner ring, inner nuclear membrane, nuclear ring | 7R5K |
| `virus` | Spikes and three shells of a rotavirus, over the lower half still nested | 4V7Q |
| `nucleosome` | Two H2A and H2B dimers, the H3 and H4 tetramer and the DNA | 1AOI |

## The files

| File | Use |
| --- | --- |
| `figure.pptx`, `.svg`, `.pdf`, `.png` | The labelled figure. Every chain is one group. In a large assembly a group is one copy, and in a nested half it is one protein. The far and near walls of a shell are separate groups. |
| `open-close.pptx` | Two slides, open and closed. The Morph transition slides every layer along the axis. A layer is one group, or a few with the same name where it interlocks with its neighbours. |
| `open-close.html` | One page with a slider. It needs no network. |
| `parts/` | Every layer alone, as SVG and PNG on a transparent page |
| `art.svg`, `closed.svg` | The open and the closed drawing without labels |
| `graph.json` | The labelled figure for Studio. Choose **File → Open PPTX, PNG, JPEG or JSON**. |
| `source.json` | Entries and articles, the axis, the chains of each layer, and what was left out |

Layers never cut each other, so taking a whole layer away leaves no hole. Within a layer a group is complete under the ones drawn over it, and cut only where a group drawn before it lies in front. Taking one chain out of a tightly interlocked layer can leave a gap.

A slide keeps one drawing order, while in space two layers can cover each other in turn. The command picks the order that serves the open and the closed view best. `source.json` records the share of overlaps that the closed slide still draws the wrong way round. `closed.svg` is drawn on its own and has the right depth everywhere. Morph needs a PowerPoint version that supports it. Others show a fade.

## Without a recipe

For a PDB ID the command looks for the direction along which the chains fall into the cleanest layers. A symmetry axis wins a close call. Layers may not reach far into each other, and a ring of equal chains stays whole where it can. Closed shells, such as a virus capsid, come off as caps over the lower half. Layer names come from the entity names in the file.

Some assemblies have no layers. Single chains and tightly wound complexes, such as the SARS-CoV-2 spike in 6VXX, stop with a message. A recipe can still separate parts that you name.

## Write a recipe

A recipe is a JSON file. This is the ring and shaft of ATP synthase, from the top of the page down.

```json
{
  "title": "ATP synthase, head and ring",
  "pdb": "8H9S",
  "axis": {"along": "fold", "of": "1 2 3 4 5 6 7 8"},
  "up": "O",
  "omit": "K L M N P Q R S T",
  "layers": [
    {"name": "Catalytic head", "detail": "alpha, beta and OSCP",
     "parts": [{"chains": "A B C O J", "ink": "slate"}, {"chains": "D E F", "ink": "teal"}]},
    {"name": "Central stalk",
     "parts": [{"match": ["subunit gamma", "subunit delta", "subunit epsilon"], "ink": "clay"}]},
    {"name": "c-ring", "parts": [{"chains": "1 2 3 4 5 6 7 8", "ink": "ochre"}],
     "membrane": {"through": "1 2 3 4 5 6 7 8"}}
  ],
  "accent": {"chain": "G", "head": "Subunit gamma"}
}
```

| Field | Meaning |
| --- | --- |
| `pdb`, `assembly` | PDB ID or path to an mmCIF file, and the biological assembly, `1` if omitted |
| `axis` | `along` is `fold` for a rotation axis, `long` for the longest direction or `flat` for the shortest. `of` limits the search to some chains. Three numbers give a direction in the file's coordinates. |
| `up` | Chains that belong at the top |
| `turn`, `elevation` | Degrees about the axis, and the height of the viewer above the horizon, `31` if omitted |
| `omit` | Chains to leave out. A chain that no layer names and `omit` does not list is an error. |
| `accent` | One chain in vermilion with its own label |
| `drawn` | A sentence for `source.json` on what is schematic |

A layer has a `name`, an optional `detail` for the label and its `parts`. Set `note` to `false` to leave out the label. `group` makes one group per `chain`, `copy`, `part` or `layer`. Without it a layer has one group per chain, up to 60. `nested` keeps shells inside each other.

A part names chains with `chains`, or with `match` for a piece of the entity name. Chain names are the author's, as in the article. The second copy of chain A in an assembly is `A-2`, and `A` means all copies. `residues` takes ranges such as `1-120 150`. `half` keeps the `upper` or `lower` half of a shell, and `"keep": "copy"` stops it from splitting a trimer. `set` puts chains in a group of their own. `ink` is `slate`, `teal`, `indigo`, `ochre`, `sand`, `clay`, `sage`, `skin`, `mauve` or `vermilion`.

A `membrane` patch goes through the chains in `through`. It lies at their most hydrophobic stretch unless `middle` gives a height in angstroms. The lipids leave room for the protein. `radius` sets its size. The `pore` kind is a double membrane that turns through an opening, with `radius`, `middle`, `pore`, `bend` and `gap` in angstroms.

## What a drawing shows

Every chain has its deposited shape and size, softened to a few angstroms. Above 90,000 atoms one point stands for each residue. Closed, the layers of a single entry take their deposited places. The distance between open layers, the order of the page and all colours are chosen for the picture. Ligands and waters are left out.

No membrane comes from a PDB entry. In `motor` it is a flat patch, placed by hydrophobicity. In `pore` the waist and the bend are fitted to the membrane helices of NDC1 and gp210, and the envelope is schematic farther out. Lipids are drawn larger than life.

`coat` combines three entries. The size of the vesicle membrane, the number and places of the adaptors, the single receptor, its stalk and its membrane span are illustrative. Entry 2VGL is the closed form of AP2. In 1XI4 one chain name covers stretches of three different legs, and the recipe joins each stretch to the neighbour that continues it.

Cite the PDB ID and the article. `source.json` lists both, and so do the [credits](../CREDITS.md#molecular-structures).
