"""Trains the small trash detector and writes it as C for the firmware.

    python vision/train.py DATA_DIR

DATA_DIR holds train/, tune/, test/ and unseen/ made by make_dataset.py.
Writes firmware/vision_weights.h, firmware/vision_samples.bin (to check the C code
gives the same answers) and vision/results.json.
"""
import json
import math
import sys
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

ROOT = Path(__file__).resolve().parent.parent
EPOCHS, BATCH = 40, 64
FALSE_ALARM_LIMIT = 0.01  # more would use up the solar energy left over, see design/budget.py


def load(folder):
    parts = [np.load(f) for f in sorted(Path(folder).glob("*.npz"))]
    images = torch.from_numpy(np.concatenate([p["images"] for p in parts])).permute(0, 3, 1, 2)
    labels = torch.from_numpy(np.concatenate([p["labels"] for p in parts])).float()
    return images, labels, torch.from_numpy(parts[0]["mask"]).bool()


def block(a, b, stride):
    return nn.Sequential(nn.Conv2d(a, b, 3, stride, 1), nn.BatchNorm2d(b), nn.ReLU())


def make_model():
    """96 x 96 picture in, 12 x 12 grid of scores out (one score per 8 x 8 pixels)."""
    return nn.Sequential(block(3, 12, 2), block(12, 20, 2), block(20, 32, 2), block(32, 32, 1), nn.Conv2d(32, 1, 1))


def prepare(images):
    return images.float() / 255 - 0.5


def augment(x):
    n = len(x)
    x = x * (0.6 + 0.8 * torch.rand(n, 1, 1, 1)) + 0.3 * (torch.rand(n, 1, 1, 1) - 0.5)
    x = x * (0.85 + 0.3 * torch.rand(n, 3, 1, 1)) + 0.04 * torch.rand(n, 1, 1, 1) * torch.randn_like(x)
    return x.clamp(-0.5, 0.5)


def loss_of(scores, labels, mask):
    hit = (labels == 1).float()
    near = F.max_pool2d((labels > 0).float()[:, None], 3, 1, 1)[:, 0]
    use = ((hit == 1) | (near == 0)) & ~mask  # cells next to trash are neither right nor wrong
    loss = F.binary_cross_entropy_with_logits(scores, hit, pos_weight=torch.tensor(8.0), reduction="none")
    return loss[use].mean()


def scores_of(model, images, mask):
    model.eval()
    with torch.no_grad():
        scores = torch.cat([model(prepare(b))[:, 0] for b in images.split(200)])
    return scores.masked_fill(mask, -99)


def measure(scores, labels, threshold):
    """Per picture: should the pump start? Per object: was this piece of trash seen?"""
    clear = (labels == 1).flatten(1).any(1) | (labels == 0).flatten(1).all(1)
    truth = (labels == 1).flatten(1).any(1)[clear]
    says = (scores.flatten(1).amax(1) > threshold)[clear]
    near = F.max_pool2d(scores[:, None], 3, 1, 1)[:, 0]
    found = near[labels == 1] > threshold
    right = int((truth & says).sum())
    return {
        "pictures": len(truth), "with_trash": int(truth.sum()), "without_trash": int((~truth).sum()),
        "trash_pictures_caught": round(right / max(int(truth.sum()), 1), 3),
        "false_alarms": round(int((says & ~truth).sum()) / max(int((~truth).sum()), 1), 3),
        "objects": len(found), "objects_found": round(found.float().mean().item(), 3),
    }


def pick_threshold(scores, labels):
    """The lowest threshold that keeps false alarms within the limit on the tuning set."""
    empty = (labels == 0).flatten(1).all(1)
    highest = scores[empty].flatten(1).amax(1).sort(descending=True).values
    return math.ceil(highest[int(FALSE_ALARM_LIMIT * len(highest))].item() * 100) / 100


def fold(conv, norm):
    """Merges batch normalisation into the convolution, so the C code needs no extra step."""
    scale = norm.weight / torch.sqrt(norm.running_var + norm.eps)
    return conv.weight * scale[:, None, None, None], (conv.bias - norm.running_mean) * scale + norm.bias


def export(model, threshold, mask, results):
    layers = [(b[0].stride[0], *fold(b[0], b[1])) for b in model[:-1]] + [(1, model[-1].weight, model[-1].bias)]
    out = ["/* Written by vision/train.py. Do not edit. */", "#ifndef VISION_WEIGHTS_H", "#define VISION_WEIGHTS_H", ""]
    out += [f"#define VISION_THRESHOLD {threshold:.4f}f", f"#define VISION_LAYERS {len(layers)}", ""]

    def array(kind, name, values, text):
        out.append(f"static const {kind} {name}[{len(values)}] = {{")
        out.extend("    " + ", ".join(map(text, values[i:i + 8])) + "," for i in range(0, len(values), 8))
        out.append("};\n")

    def number(v):
        return f"{v:.8e}f"

    table = []
    for i, (stride, weight, bias) in enumerate(layers):
        o, n, k, _ = weight.shape
        array("float", f"WEIGHT_{i}", weight.permute(0, 2, 3, 1).flatten().tolist(), number)
        array("float", f"BIAS_{i}", bias.tolist(), number)
        table.append(f"    {{{n}, {o}, {k}, {stride}, WEIGHT_{i}, BIAS_{i}}},")
    array("unsigned char", "VISION_IGNORE", mask.flatten().int().tolist(), str)
    out += ["static const struct {", "    int inputs, outputs, kernel, stride;", "    const float *weight, *bias;",
            "} VISION_LAYER[VISION_LAYERS] = {", *table, "};", "", "#endif", ""]
    (ROOT / "firmware/vision_weights.h").write_text("\n".join(out))
    results["numbers_in_model"] = sum(w.numel() + b.numel() for _, w, b in layers)


def save_samples(images, scores):
    """16 test pictures with the scores PyTorch gives them."""
    with open(ROOT / "firmware/vision_samples.bin", "wb") as f:
        for picture, score in zip(images[:16], scores[:16]):
            f.write(picture.permute(1, 2, 0).numpy().tobytes())
            f.write(score.numpy().astype("<f4").tobytes())


def finish(model, folder):
    """Sets the threshold, measures the model on new pictures and writes the C files."""
    x, y, mask = load(Path(folder) / "tune")
    threshold = pick_threshold(scores_of(model, x, mask), y)
    results = {"training_pictures": len(load(Path(folder) / "train")[0]), "threshold": threshold}
    for name in ("test", "unseen"):
        x, y, _ = load(Path(folder) / name)
        scores = scores_of(model, x, mask)
        results[name] = measure(scores, y, threshold)
        if name == "test":
            save_samples(x, scores)
    export(model, threshold, mask, results)
    (ROOT / "vision/results.json").write_text(json.dumps(results, indent=2) + "\n")
    print(json.dumps(results, indent=2))


def main(folder):
    torch.manual_seed(1)
    torch.set_num_threads(8)
    images, labels, mask = load(Path(folder) / "train")
    tune_images, tune_labels, _ = load(Path(folder) / "tune")
    model = make_model()
    steps = EPOCHS * (len(images) // BATCH)
    optimiser = torch.optim.AdamW(model.parameters(), 3e-3, weight_decay=1e-3)
    schedule = torch.optim.lr_scheduler.OneCycleLR(optimiser, 6e-3, total_steps=steps)
    for epoch in range(EPOCHS):
        model.train()
        total = 0
        for pick in torch.randperm(len(images))[:steps // EPOCHS * BATCH].split(BATCH):
            x, y = augment(prepare(images[pick])), labels[pick]
            if torch.rand(1) < 0.5:  # the bin is symmetrical, so a mirrored picture is also valid
                x, y = x.flip(3), y.flip(2)
            loss = loss_of(model(x)[:, 0], y, mask)
            optimiser.zero_grad()
            loss.backward()
            optimiser.step()
            schedule.step()
            total += loss.item()
        if epoch % 5 == 4:
            tuned = scores_of(model, tune_images, mask)
            print(epoch + 1, round(total / (steps // EPOCHS), 4), measure(tuned, tune_labels, pick_threshold(tuned, tune_labels)), flush=True)

    torch.save(model.state_dict(), Path(folder) / "model.pt")
    finish(model, folder)


if __name__ == "__main__":
    main(sys.argv[1])
