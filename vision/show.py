"""Draws what the trained model detects on the first test pictures: renders/camera-view.png.

    python vision/show.py DATA_DIR

Orange = the model says trash. White corner = a piece of trash it missed.
The pictures are the first twelve of the test set, not a selection.
"""
import json
import sys
from pathlib import Path

import torch
from PIL import Image, ImageDraw

from train import ROOT, load, make_model, scores_of

ZOOM, COLUMNS, COUNT = 4, 4, 12


def main(folder):
    images, labels, mask = load(Path(folder) / "test")
    model = make_model()
    model.load_state_dict(torch.load(Path(folder) / "model.pt"))
    threshold = json.loads((ROOT / "vision/results.json").read_text())["threshold"]
    scores = scores_of(model, images[:COUNT], mask)
    side, gap = 96 * ZOOM, 8
    rows = COUNT // COLUMNS
    sheet = Image.new("RGB", (COLUMNS * (side + gap) - gap, rows * (side + gap) - gap), "white")
    for i in range(COUNT):
        picture = Image.fromarray(images[i].permute(1, 2, 0).numpy()).resize((side, side), Image.BICUBIC)
        draw = ImageDraw.Draw(picture)
        cell = 8 * ZOOM
        near = torch.nn.functional.max_pool2d(scores[i][None, None], 3, 1, 1)[0, 0]
        for row in range(12):
            for col in range(12):
                x, y = col * cell, row * cell
                if scores[i, row, col] > threshold:
                    draw.rectangle((x, y, x + cell - 1, y + cell - 1), outline=(255, 120, 20), width=3)
                elif labels[i, row, col] == 1 and near[row, col] <= threshold:
                    draw.line((x, y + 12, x, y, x + 12, y), fill="white", width=3)
        sheet.paste(picture, (i % COLUMNS * (side + gap), i // COLUMNS * (side + gap)))
    sheet.save(ROOT / "renders/camera-view.png")


if __name__ == "__main__":
    main(sys.argv[1])
