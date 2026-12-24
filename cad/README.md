# Engineering model

The [3D model for pictures](../model) shows what the device looks like. This one is made to be built: 68 pieces with walls, screw holes, seals, bent tubes and gaps, each with a material and a weight.

![The engineering model](../renders/engineering.png)

## Open it

| File | What it is |
|---|---|
| [skimmer.step](skimmer.step) | The whole device, with the name and colour of every piece. STEP is the format that SolidWorks, Fusion and FreeCAD read |
| [parts/](parts) | The 11 parts that have to be made, one file each. GitHub shows the `.stl` files in 3D, for example the [arm bracket](parts/arm-bracket.stl) |
| [parts.csv](parts.csv) | Parts list: how many, of what, how heavy |
| [arm-bracket.svg](arm-bracket.svg) | Workshop drawing of one part |

The model is written in Python with [build123d](https://github.com/gumyr/build123d). It takes the main sizes from `model/build_cleaner.py`, so both models always have the same size.

## Inside

![Cut through the middle, with names](../renders/section.png)

## What it found

A picture can look right and still be impossible to build. This is what went wrong when the parts became real:

| Found | Changed |
|---|---|
| **The rim did not float where it was drawn.** The foam ring had about 4 kg too much lift and would have jumped out of the bin. The same shape in solid plastic stops with its edge 9 mm above the water, so nothing flows in | A thin ring that hangs from three small floats. Its edge stays 8 to 20 mm under water, from the start to a full bag |
| **Water would have gone around the rim.** The ring needs a 3 mm gap to slide. That gap lets in about 1.3 litres a second, and the pump moves only 0.8 | A rubber seal at the bottom of the ring |
| **Nothing held the motors.** They sat in the middle of their rings without touching them | Three arms in each ring, and a socket for the tube |
| **Nothing held the solar panels.** They were drawn 12 mm above their boxes | Four posts on each lid, cut at the angle of the panel |
| **The weight was only assumed.** | The floats carry 4.9 kg, and `design/budget.py` counts on 6.1 kg. That leaves room for screws, cables and glue |

The first version of this model had mistakes of its own: the camera stood beside its mast, and the propellers had no shaft. The picture showed it and the checks did not. Now a check looks for parts that nothing holds.

## Checks

`python cad/check.py` runs on every change and stops the merge if one of these is wrong:

- Every part is one closed solid, and the printed ones fit a home printer (22 × 22 × 25 cm).
- No two parts are in the same place, also when the rim has moved all the way.
- Every part is held by its neighbours.
- It floats within 15 mm of the drawn line and stays upright, also with the anchor up.
- The edge of the rim stays under water, and its floats do not.
- A clean bag is not taken for a full one.
- `design/budget.py` counts on enough weight.
- The STEP file has the same parts when it is opened again.

Each check was tried with a mistake planted on purpose, such as a ring that is too thick or a part missing in the STEP file. Each one failed as it should.

## Workshop drawing

![Drawing of the arm bracket](arm-bracket.svg)

## Change it

Use Python 3.13.

```bash
python3.13 -m venv .venv && source .venv/bin/activate
pip install --require-hashes -r cad/requirements.txt
python cad/check.py     # about a minute
python cad/export.py    # writes the STEP and STL files and the parts list
python cad/sheet.py     # writes the workshop drawing
```

**Try it:** set `STRUT` to `(30, 1.5)` in `cad/skimmer.py`. The tube no longer fits in its foot, and the check names the parts that are in each other's way.

For the pictures, `cad/export.py` writes the surfaces to a file, and `cad/picture.py` draws them in Blender. The first lines of both say how.

## Limits

- Nothing has been printed, built or put in water. Floating and flow are calculated.
- The files were opened again by a script, not in SolidWorks itself.
- Bought parts (pump, motors, batteries, electronics, camera) are simple blocks with an assumed weight.
- Screws, cables and glue are not drawn.
- **Most uncertain: the seal.** It must let the ring slide and still hold the water back. The bathtub test in [PLAN.md](../PLAN.md) comes first for that reason.
