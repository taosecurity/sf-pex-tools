# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Richard Bejtlich
"""Write the made-up model the README draws: a table with a mug and a label (a decal), in fixtures/model.

  python -I tests/fixtures/make_model.py

The tests check that the committed files are what this writes.
"""
import importlib.util
import os

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("nif_writer", os.path.join(HERE, "..", "nif_writer.py"))
nw = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(nw)

# The six faces of a box, two triangles each, over corners numbered x + 2*y + 4*z.
BOX = [i for a, b, c, d in ((0, 1, 3, 2), (4, 5, 7, 6), (0, 1, 5, 4), (2, 3, 7, 6), (0, 2, 6, 4), (1, 3, 7, 5))
       for i in (a, b, c, a, c, d)]


def box(x, y, z):
    """A .mesh of a box of x by y by z metres, centred on its own origin."""
    scale = max(x, y, z) / 2
    hx, hy, hz = (round(v / 2 / scale * 32767) for v in (x, y, z))
    corners = [(cx, cy, cz) for cz in (-hz, hz) for cy in (-hy, hy) for cx in (-hx, hx)]
    return nw.mesh(corners, BOX, scale)


def files():
    """path below the model folder -> bytes"""
    legs = [nw.geometry("made\\leg", at=(x, y, 0.35)) for x in (-0.54, 0.54) for y in (-0.29, 0.29)]
    parts = [nw.geometry("made\\top", at=(0, 0, 0.73)), *legs,
             nw.geometry("made\\mug", at=(0.35, 0.1, 0.81)),
             nw.geometry("made\\label", shader=8, at=(-0.2, 0, 0.761))]
    blocks = [nw.node(range(1, len(parts) + 1)), *parts, nw.shader(0)]
    return {"meshes/made/table.nif": nw.nif(blocks, ["made\\label_decal.mat"]),
            "geometries/made/top.mesh": box(1.2, 0.7, 0.06),
            "geometries/made/leg.mesh": box(0.08, 0.08, 0.7),
            "geometries/made/mug.mesh": box(0.1, 0.1, 0.1),
            "geometries/made/label.mesh": box(0.3, 0.2, 0.002)}


def main(out=os.path.join(HERE, "model")):
    for name, data in files().items():
        path = os.path.join(out, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
        print(f"wrote {name} ({len(data)} bytes)")


if __name__ == "__main__":
    main()
