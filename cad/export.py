"""Writes the files other programs open: cad/skimmer.step, cad/parts/ and cad/parts.csv.

Run: python cad/export.py
     python cad/export.py picture.npz     (surfaces and edges for cad/picture.py instead)

STEP is the format every engineering program reads, SolidWorks, Fusion and FreeCAD included. The assembly keeps
the names and colours of its parts. GitHub shows the STL files in 3D, and a printer needs them.
"""
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from build123d import Align, Box, Compound, GeomType, Pos, export_step, export_stl

import skimmer as cad

HERE = Path(__file__).resolve().parent


def write_parts():
    folder = HERE / "parts"
    folder.mkdir(exist_ok=True)
    for name, shape in cad.made_parts().items():
        size = shape.bounding_box()
        shape = Pos(-size.center().X, -size.center().Y, -size.min.Z) * shape  # stands in the middle of the print bed
        shape.label = name
        export_step(shape, str(folder / f"{name}.step"))
        if name in cad.PRINTED:
            export_stl(shape, str(folder / f"{name}.stl"), tolerance=0.05, angular_tolerance=0.2)


def write_list(pieces):
    """One row for each kind of part, the heaviest first."""
    rows = defaultdict(list)
    for piece in pieces:
        rows[piece.name.split(",")[0], piece.material].append(piece.weight)
    with open(HERE / "parts.csv", "w", newline="") as file:
        table = csv.writer(file, lineterminator="\n")
        table.writerow(["Part", "Count", "Material", "Grams each", "Grams together"])
        for (name, material), weights in sorted(rows.items(), key=lambda row: -sum(row[1])):
            table.writerow([name, len(weights), material, round(weights[0] * 1000), round(sum(weights) * 1000)])
        table.writerow(["All parts", len(pieces), "", "", round(sum(p.weight for p in pieces) * 1000)])


def lines_of(shape):
    """The edges as points. A seam, where a round surface closes on itself, is no real edge and belongs to one face only."""
    faces_at = Counter(edge for face in shape.faces() for edge in face.edges())
    for edge, faces in faces_at.items():
        if faces > 1:
            steps = 2 if edge.geom_type == GeomType.LINE else max(8, min(120, int(edge.length / 3)))
            yield np.array([tuple(edge @ t) for t in np.linspace(0, 1, steps)], "f4")


def write_picture_data(pieces, path):
    """Surfaces and edges for cad/picture.py: the whole device, and the half behind a cut through the camera arm."""
    half = Box(4000, 4000, 4000, align=(Align.MAX, Align.CENTER, Align.CENTER))
    data = {}
    for view in ("whole", "cut"):
        for i, piece in enumerate(pieces):
            shape = piece.shape if view == "whole" else piece.shape & half
            if not shape:
                continue
            points, triangles = shape.tessellate(0.15, 0.15)
            lines = list(lines_of(shape))
            key = f"{view}/{i}/"
            data[key + "points"], data[key + "triangles"] = np.array([tuple(p) for p in points], "f4"), np.array(triangles, "i4")
            data[key + "lines"], data[key + "ends"] = np.concatenate([np.zeros((0, 3), "f4"), *lines]), np.cumsum([len(line) for line in lines], dtype=int)
            data[key + "about"] = np.array([piece.name, piece.material])
    np.savez_compressed(path, **data)


if __name__ == "__main__":
    everything = cad.build()
    if len(sys.argv) > 1:
        write_picture_data(everything, sys.argv[1])
    else:
        write_parts()
        write_list(everything)
        export_step(Compound(label="Skimmer", children=[p.shape for p in everything]), str(HERE / "skimmer.step"))
