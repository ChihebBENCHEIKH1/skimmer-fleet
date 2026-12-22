"""Reads the sizes of the 3D model without needing Blender. 1 unit = 10 cm."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def model_sizes():
    sizes = {}
    for node in ast.parse((ROOT / "model/build_cleaner.py").read_text()).body:
        if isinstance(node, ast.Assign) and isinstance(node.value, (ast.Constant, ast.Tuple)):
            sizes[node.targets[0].id] = ast.literal_eval(node.value)
    return sizes
