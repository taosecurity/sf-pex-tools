# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Richard Bejtlich
"""Read a Starfield model (a .nif and the .mesh files it names) and report its parts.

  python -I model_render.py <model.nif> [--data <folder>]

--data is the folder that holds the `geometries` folder. Without it, it is the folder above the `meshes`
folder the model is in. Loose files only.

Skipped: hidden objects, editor markers (anything with EditorMarker in its name), and every child of a
switch node but the active one. Skinned parts are read as
stored (no skeleton). Starfield models only, with their geometry in .mesh files.
Exit codes: 0 OK, 2 bad arguments or a model that can't be read. It only reads files.
"""
import importlib.util
import math
import os
import struct
import sys
from collections import namedtuple


def _load_ba2():
    """ba2_extract.py from this script's folder (python -I leaves that folder off the import path)."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ba2_extract.py")
    spec = importlib.util.spec_from_file_location("ba2_extract", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ba2_extract = _load_ba2()
name_key = ba2_extract.name_key
say = ba2_extract.say

VERSION = "0.3.0"

MAX_FILE = 64 * 1024 * 1024       # one .nif or .mesh
MAX_TRIANGLES = 2_000_000         # one model
MAX_VERTICES = 6_000_000          # one model
MAX_MESH_VERTICES = 65536         # triangle corners are 16-bit, so no triangle can use more

# vertices: world (x, y, z) in metres; triangles: (a, b, c) indexes into vertices
Part = namedtuple("Part", "vertices triangles material skinned")

_IDENTITY = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0)


class ModelError(Exception):
    """The model can't be read. One line that names the file."""


class _Reader:
    """Bounds-checked little-endian reads from data[pos:end]. Every count is checked against the bytes left
    before anything is made from it."""

    def __init__(self, data, label, pos=0, end=None):
        self.data, self.label, self.pos = data, label, pos
        self.end = len(data) if end is None else end

    def damaged(self, why):
        return ModelError(f"{self.label}: damaged ({why})")

    def raw(self, n):
        if n > self.end - self.pos:
            raise self.damaged("it ends too soon, or a count in it is too large")
        s = self.data[self.pos:self.pos + n]
        self.pos += n
        return s

    def unpack(self, fmt):
        return struct.unpack("<" + fmt, self.raw(struct.calcsize("<" + fmt)))

    def one(self, fmt):
        return self.unpack(fmt)[0]

    def numbers(self, count, code):
        return struct.unpack(f"<{count}{code}", self.raw(count * struct.calcsize(code)))

    def text(self, fmt="I"):
        return self.raw(self.one(fmt)).decode("utf-8", "replace")

    def finite(self, values):
        if not all(map(math.isfinite, values)):
            raise self.damaged("a position, rotation or scale is not a number")
        return values


def _check_size(data, label):
    if len(data) > MAX_FILE:
        raise ModelError(f"{label}: over {MAX_FILE // 1048576} MB, too large for a model file")


def parse_mesh(data, label):
    """(vertices, triangles) of one .mesh file, in its own space."""
    _check_size(data, label)
    r = _Reader(data, label)
    version = r.one("I")
    if version > 2:
        raise ModelError(f"{label}: .mesh version {version} is not supported (0 to 2 are)")
    count = r.one("I")
    if count % 3:
        raise r.damaged("its index count is not a whole number of triangles")
    if count // 3 > MAX_TRIANGLES:
        raise ModelError(f"{label}: over {MAX_TRIANGLES:,} triangles, too many to draw")
    indices = r.numbers(count, "H")
    scale, _weights, n = r.unpack("fII")
    r.finite((scale,))
    if n > MAX_MESH_VERTICES:
        raise r.damaged(f"it says {n:,} vertices")
    if indices and max(indices) >= n:
        raise r.damaged("a triangle uses a vertex that isn't there")
    k = scale / 32767.0
    xyz = [v * k for v in r.numbers(3 * n, "h")]
    # Everything after the positions (UVs, normals, LODs, meshlets) isn't needed to draw the shape.
    return (list(zip(xyz[0::3], xyz[1::3], xyz[2::3])),
            list(zip(indices[0::3], indices[1::3], indices[2::3])))


def _mesh_key(path):
    """A mesh path as a NIF spells it -> the archive's or folder's name key. Some paths already start with
    geometries\\ or end in .mesh."""
    key = name_key(path)
    if not key.startswith("GEOMETRIES/"):
        key = "GEOMETRIES/" + key
    return key if key.endswith(".MESH") else key + ".MESH"


class _Nif:
    """The header of a NIF: each block's type, place and size, and the string table."""

    def __init__(self, data, label):
        _check_size(data, label)
        newline = data.find(b"\n", 0, 128)
        if newline < 0 or not data.startswith(b"Gamebryo File Format"):
            raise ModelError(f"{label}: not a NIF model")
        self.data, self.label = data, label
        r = _Reader(data, label, newline + 1)
        version, endian, _user, blocks, bs = r.unpack("IBIII")
        if version != 0x14020007 or endian != 1 or bs < 170:
            raise ModelError(f"{label}: not a Starfield model (version {version:#010x}, stream {bs})")
        r.text("B")                                 # author
        r.one("I")
        r.text("B")                                 # export script
        r.text("B")                                 # max file path
        types = [r.text() for _ in range(r.one("H"))]
        which = [i & 0x7FFF for i in r.numbers(blocks, "H")]
        sizes = r.numbers(blocks, "I")
        strings, _longest = r.unpack("II")
        self.strings = [r.text() for _ in range(strings)]
        r.numbers(r.one("I"), "I")                  # groups
        if any(i >= len(types) for i in which):
            raise r.damaged("a block has a type that isn't listed")
        self.types = [types[i] for i in which]
        self.places = []
        for size in sizes:
            self.places.append((r.pos, r.pos + size))
            r.raw(size)
        r.numbers(r.one("I"), "i")                  # footer: the root blocks
        if r.pos != len(data):
            raise r.damaged("there are bytes after its end")

    def block(self, i):
        return _Reader(self.data, self.label, *self.places[i])

    def string(self, i):
        """String i of the table, or "" when there is none."""
        return self.strings[i] if 0 <= i < len(self.strings) else ""

    def name_of(self, i):
        """The name string of block i, or "" when there is none."""
        return self.string(self.block(i).one("i")) if 0 <= i < len(self.types) else ""


def _walk(nif):
    """Each visible BSGeometry block as (reader at its own fields, rotation, translation, scale, flags)."""
    if not nif.types:
        return
    seen = set()
    todo = [(0, _IDENTITY, (0.0, 0.0, 0.0), 1.0)]   # a list, not recursion: a deep tree is only long
    while todo:
        i, rp, tp, sp = todo.pop()
        kind = nif.types[i]
        if kind != "BSGeometry" and "Node" not in kind:
            continue
        r = nif.block(i)
        if i in seen:
            raise r.damaged("a block is in the tree twice")
        seen.add(i)
        name = nif.string(r.one("i"))
        r.numbers(r.one("I"), "i")                  # extra data
        r.one("i")                                  # controller
        flags = r.one("I")
        t = r.finite(r.unpack("3f"))
        m = r.finite(r.unpack("9f"))                # row-major, applied as M @ v
        s = r.finite(r.unpack("f"))[0]
        r.one("i")                                  # collision
        if flags & 1 or "editormarker" in name.lower():   # not shown in game, nor anything under it
            continue
        rot = tuple(rp[a] * m[b] + rp[a + 1] * m[3 + b] + rp[a + 2] * m[6 + b] for a in (0, 3, 6) for b in range(3))
        pos = tuple(tp[k] + sp * (rp[3 * k] * t[0] + rp[3 * k + 1] * t[1] + rp[3 * k + 2] * t[2]) for k in range(3))
        scale = sp * s
        if kind == "BSGeometry":
            yield r, rot, pos, scale, flags
            continue
        children = r.numbers(r.one("I"), "i")
        if kind == "NiSwitchNode":
            _flags, active = r.unpack("HI")
            children = children[active:active + 1]
        for c in reversed(children):
            if c >= len(nif.types) or c < -1:
                raise r.damaged("a child block that isn't there")
            if c >= 0:
                todo.append((c, rot, pos, scale))


def read_model(data, label, find_mesh):
    """The visible parts of a NIF, in world space. find_mesh(key) returns (bytes, label) for a name key such
    as "GEOMETRIES/A/B.MESH", or None when there is no such file."""
    nif = _Nif(data, label)
    parts, meshes = [], {}
    triangles = vertices = 0
    for r, m, t, s, flags in _walk(nif):
        if flags & 512:
            raise ModelError(f"{label}: its geometry is stored inside the NIF, which is not supported")
        r.raw(16 + 24)                              # bounding sphere and box
        skin, shader, _alpha = r.unpack("3i")
        path = None
        for _slot in range(4):                      # the first level of detail that has a mesh
            if r.one("B") == 1:
                r.unpack("III")
                path = r.text()
                break
        if path is None:
            continue
        key = _mesh_key(path)
        if key not in meshes:
            found = find_mesh(key)
            if found is None:
                raise ModelError(f"{label}: its mesh file {key.lower()} was not found. "
                                 f"Name the folder that holds it with --data <folder>.")
            meshes[key] = parse_mesh(*found)
        verts, tris = meshes[key]
        triangles += len(tris)
        vertices += len(verts)
        if triangles > MAX_TRIANGLES or vertices > MAX_VERTICES:
            raise ModelError(f"{label}: over {MAX_TRIANGLES:,} triangles or {MAX_VERTICES:,} vertices, "
                             f"too many to draw")
        world = [(s * (m[0] * x + m[1] * y + m[2] * z) + t[0],
                  s * (m[3] * x + m[4] * y + m[5] * z) + t[1],
                  s * (m[6] * x + m[7] * y + m[8] * z) + t[2]) for x, y, z in verts]
        parts.append(Part(world, tris, nif.name_of(shader), skin >= 0))
    if not any(p.triangles for p in parts):
        if "BSGeometry" not in nif.types and "BSWeakReferenceNode" in nif.types:
            raise ModelError(f"{label}: it has no geometry of its own, only references to other models. "
                             f"Give one of those models.")
        raise ModelError(f"{label}: it has no visible geometry (hidden parts and editor markers are not drawn)")
    return parts


def _read_file(path):
    with open(path, "rb") as f:
        return f.read(MAX_FILE + 1)   # one byte over is enough for the size refusal


def loose_meshes(folder):
    """A find_mesh for the loose files in folder's `geometries` folder, matched without case."""
    files = {}
    for entry in os.listdir(folder):
        if name_key(entry) != "GEOMETRIES":
            continue
        for here, _dirs, names in os.walk(os.path.join(folder, entry)):
            for n in names:
                full = os.path.join(here, n)
                files[name_key(os.path.relpath(full, folder))] = full
    return lambda key: (_read_file(files[key]), files[key]) if key in files else None


def data_folder_of(model):
    """The folder above the last `meshes` folder on the model's path, or None."""
    here = os.path.dirname(os.path.abspath(model))
    while os.path.dirname(here) != here:
        if name_key(os.path.basename(here)) == "MESHES":
            return os.path.dirname(here)
        here = os.path.dirname(here)
    return None


def main(argv=None):
    p = ba2_extract._Parser(prog="model_render.py", description="Read a Starfield model and report its parts.",
                            epilog="Exit codes: 0 OK, 2 bad arguments or a model that can't be read.")
    p.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    p.add_argument("model", help="a .nif file")
    p.add_argument("--data", metavar="FOLDER",
                   help="the folder that holds `geometries` (default: the one above the model's `meshes` folder)")
    args = p.parse_args(argv)
    try:
        data = args.data or data_folder_of(args.model)
        if data is None:
            raise ModelError(f"{args.model}: it isn't under a `meshes` folder, so name the folder that holds "
                             f"`geometries` with --data <folder>")
        parts = read_model(_read_file(args.model), args.model, loose_meshes(data))
    except (ModelError, OSError) as e:
        say(f"error: {e}", file=sys.stderr)
        return 2
    points = [v for part in parts for v in part.vertices]
    size = [max(axis) - min(axis) for axis in zip(*points)]
    for part in parts:
        say(f"{len(part.triangles):>9} triangles  {part.material or '(no material)'}"
            + ("  (skinned)" if part.skinned else ""))
    if any(part.skinned for part in parts):
        say("note: skinned parts are read as stored, without a skeleton")
    say(f"{len(parts)} part(s), {sum(len(part.triangles) for part in parts)} triangles, "
        f"size {size[0]:.2f} x {size[1]:.2f} x {size[2]:.2f} m")
    return 0


if __name__ == "__main__":
    sys.exit(main())
