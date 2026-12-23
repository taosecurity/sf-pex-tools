# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Richard Bejtlich
"""Draw a picture of a Starfield model (a .nif, and the .mesh files it names) as a shaded PNG.

  python -I model_render.py <model> <picture.png> [--view <view>] [--data <folder or .ba2>]...

<model> is a .nif file, or a stored name such as meshes\\folder\\thing.nif, looked up in the places below.

Where files are looked for: the folder above the `meshes` folder the model is in, then each --data, in the
order given. A --data is a folder (its loose files and its .ba2 archives) or one .ba2 archive. Without
--data, the game's Data folder is searched in its place (the first one `ba2_extract.py where` shows). A loose
file beats an archive, as in the game. Among archives, the earlier place wins. Inside one folder the game's
own `Starfield - ` archives come after all others, and then the name that sorts last wins (the game's load
order isn't read).

Options: --view three-quarter (default), front, side, top, or all (the four in one sheet); --size <pixels>
(the picture is square; default 1024, 64 to 4096); --background <color name or "#rrggbb", in quotes>; --force (replace an
existing picture); --verbose (log to stderr); --log <file> (log to a file).
"front" is the side that faces +Y, the way actors face.

It is a shape picture, not a game screenshot: one gray, no textures. Decals and see-through glass are left out
and counted, told by the material's name: a path with decal; or a file name with glass, or with clear or
transparent in a glass folder, and no opaque in the path. Names that only happen to hold the word don't count:
fiberglass, hourglass, ScienceGlass (lab glassware), magnifying glass, eyeglass, sunglass, spyglass.
Skipped: hidden objects, editor markers (anything with EditorMarker
in its name), and every child of a switch node but the active one. Skinned parts are drawn as stored (no
skeleton). Starfield models only. Their geometry can be in .mesh files or inside the .nif.

Drawing needs two packages:  python -m pip install numpy==2.4.6 pillow==13.0.0
Exit codes: 0 OK, 2 bad arguments, a missing package, a model that can't be read, or output closed early.
It writes only the
picture (and the --log file).
"""
import argparse
import importlib.util
import io
import math
import os
import re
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
log = ba2_extract.log

VERSION = "0.5.2"

MAX_FILE = 64 * 1024 * 1024       # one .nif or .mesh
MAX_TRIANGLES = 2_000_000         # one model
MAX_VERTICES = 6_000_000          # one model
MAX_MESH_VERTICES = 65536         # triangle corners are 16-bit, so no triangle can use more
MIN_SIZE, MAX_SIZE = 64, 4096     # picture side in pixels

# Objects and sets named "glass" that have solid parts: a magnifying glass's handle, a ScienceGlass bottle's cap.
_NOT_GLASS = re.compile(r"(fiber|hour|science|magnifying|eye|sun|spy)[ _]?glass")

# name -> (yaw, pitch) in degrees. Yaw 180 looks along -Y, at the side that faces +Y.
VIEWS = {"three-quarter": (210, 20), "front": (180, 0), "side": (90, 0), "top": (180, 90)}
INSTALL = "drawing needs numpy and Pillow. Install them with:  python -m pip install numpy==2.4.6 pillow==13.0.0"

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
        raise ModelError(f"{label}: .mesh version {version} is not supported (0 to 2 are). {ba2_extract.NEWER_VERSION}")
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
            newer = f". {ba2_extract.NEWER_VERSION}" if version > 0x14020007 else ""
            raise ModelError(f"{label}: not a Starfield model (version {version:#010x}, stream {bs}){newer}")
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
        if i in seen:                               # some mods' models list a child twice: draw it once
            continue
        seen.add(i)
        r = nif.block(i)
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
        r.raw(16 + 24)                              # bounding sphere and box
        skin, shader, _alpha = r.unpack("3i")
        for _slot in range(4):                      # the first level of detail that has a mesh
            if r.one("B") == 1:
                r.unpack("III")
                break
        else:
            continue
        if flags & 512:                             # the mesh itself is here, not the path of its file
            verts, tris = parse_mesh(r.raw(r.end - r.pos), label)
        else:
            key = _mesh_key(r.text())
            if key not in meshes:
                found = find_mesh(key)
                if found is None:
                    raise ModelError(f"{label}: its mesh file {key.lower()} was not found. "
                                     f"Name the folder or .ba2 archive that holds it with --data.")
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


def data_folder_of(model):
    """The folder above the last `meshes` folder on the model's path, or None."""
    here = os.path.dirname(os.path.abspath(model))
    while os.path.dirname(here) != here:
        if name_key(os.path.basename(here)) == "MESHES":
            return os.path.dirname(here)
        here = os.path.dirname(here)
    return None


class GameFiles:
    """The model and mesh files in some folders and .ba2 archives, found by name key without regard to case.
    Loose files beat archives, and an earlier place beats a later one. Archives are only opened when a name
    isn't among the loose files."""

    def __init__(self, places):
        for place in places:
            if not os.path.isdir(place) and not (os.path.isfile(place) and place.lower().endswith(".ba2")):
                raise ModelError(f"{place}: not a folder or a .ba2 archive (--data takes one of the two, by its "
                                 f"path; a bare archive name isn't looked up)")
        self.places = places
        self.archives = []
        self._loose = None
        self._packed = {}                   # name key -> (archive, entry), from the archives opened so far
        self._waiting = self._archive_paths()

    def close(self):
        for a in self.archives:
            a.close()
        self.archives = []

    def _index_loose(self):
        files = {}
        for folder in filter(os.path.isdir, self.places):
            for entry in sorted(os.listdir(folder)):
                if name_key(entry) not in ("GEOMETRIES", "MESHES"):
                    continue
                for here, _dirs, names in os.walk(os.path.join(folder, entry)):
                    for n in names:
                        full = os.path.join(here, n)
                        files.setdefault(name_key(os.path.relpath(full, folder)), full)
        log(f"{len(files)} loose model and mesh file(s)")
        return files

    def _archive_paths(self):
        for place in self.places:
            if not os.path.isdir(place):
                yield place
                continue
            # The game's own archives last, so a mod's or an update's copy of a file wins over them.
            for n in sorted(os.listdir(place), reverse=True,
                            key=lambda n: (not n.lower().startswith("starfield - "), name_key(n))):
                if n.lower().endswith(".ba2"):
                    yield os.path.join(place, n)

    def _open_next(self):
        """Index the next archive in order of precedence. False when there are none left."""
        path = next(self._waiting, None)
        if path is None:
            return False
        with open(path, "rb") as f:
            if f.read(12)[8:] == b"DX10":
                return True                             # textures only
        try:
            archive = ba2_extract.Archive(path)
        except ba2_extract.BA2Error as e:
            newer = isinstance(e, ba2_extract.UnsupportedError)
            named = path in self.places                 # with --data
            if named and not newer:
                raise
            message = str(e) if newer else f"{e}."     # a newer format's message ends with NEWER_VERSION
            if not named:
                message += ((" If there is none, the file may be damaged." if newer else "")
                            + " If it belongs to the game or an official add-on, verify the game files in Steam or "
                            "the Xbox app. If it is a mod's, move it out of the folder. Then run again.")
            raise ModelError(message)
        kept = 0
        for e in archive.entries:
            if e["key"].startswith(("MESHES/", "GEOMETRIES/")) and e["key"] not in self._packed:
                self._packed[e["key"]] = (archive, e)   # the first archive to hold a name keeps it
                kept += 1
        if kept:
            self.archives.append(archive)
        else:
            archive.close()
        return True

    def find(self, key):
        """(bytes, where they came from) for a name key, or None."""
        if self._loose is None:
            self._loose = self._index_loose()
        if key in self._loose:
            path = self._loose[key]
            log(f"{key.lower()}: {path}")
            return _read_file(path), path
        while key not in self._packed:
            if not self._open_next():
                return None
        archive, e = self._packed[key]
        label = f"{archive.path}: {e['name']}"
        if e["size"] > MAX_FILE:
            raise ModelError(f"{label}: over {MAX_FILE // 1048576} MB, too large for a model file")
        log(f"{key.lower()}: {archive.path}")
        return archive.read(e), label


def load_model(model, data):
    """(parts, label) of a model given as a file path or a stored name. data: the --data list, or None."""
    on_disk = os.path.isfile(model)
    own = data_folder_of(model) if on_disk else None
    places = ([own] if own else []) + (data if data else ba2_extract.find_data_folders()[:1])
    files = GameFiles(places)
    try:
        if on_disk:
            return read_model(_read_file(model), model, files.find), model
        key = name_key(model)
        if not key.startswith("MESHES/"):
            key = "MESHES/" + key
        found = files.find(key)
        if found is None:
            where = ", ".join(places) if places else "no Starfield Data folder was found"
            raise ModelError(f"{model}: no such file here, and no stored file {key.lower()} in: {where}. "
                             f"Name the folder or .ba2 archive that holds it with --data.")
        return read_model(found[0], found[1], files.find), found[1]
    finally:
        files.close()


def _imaging():
    """(numpy, PIL.Image, PIL.ImageColor, PIL.ImageDraw, PIL.ImageFont), or ModelError saying what to install."""
    if os.name == "nt":
        # Pillow's font module loads fribidi.dll by its bare name, which Windows also looks for in the working
        # folder. That may be a mod's folder, so take it out of the DLL search.
        import ctypes
        ctypes.WinDLL("kernel32").SetDllDirectoryW("")
    try:
        import numpy
        from PIL import Image, ImageColor, ImageDraw, ImageFont
    except ImportError:
        hidden = ("  If pip says they are already there, run without -I, which hides packages installed for your "
                  "account only.") if sys.flags.no_user_site else ""
        raise ModelError(INSTALL + hidden)
    return numpy, Image, ImageColor, ImageDraw, ImageFont


def _rasterize(np, triangles, yaw, pitch, side, background):
    """A side x side RGB array of world-space triangles (N, 3, 3) seen from yaw and pitch, framed to fit."""
    cy, sy = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    cp, sp = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))
    turn = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]])
    tilt = np.array([[1, 0, 0], [0, cp, -sp], [0, sp, cp]])
    view = triangles @ (tilt @ turn).T             # screen right = x, up = z, away from the camera = y
    right, depth, up = view[:, :, 0], view[:, :, 1], view[:, :, 2]
    wide, high = right.max() - right.min(), up.max() - up.min()
    k = 0.86 * side / (max(wide, high) or 1.0)
    px = side / 2 + (right - (right.max() + right.min()) / 2) * k
    py = side / 2 - (up - (up.max() + up.min()) / 2) * k

    normal = np.cross(view[:, 1] - view[:, 0], view[:, 2] - view[:, 0])
    length = np.linalg.norm(normal, axis=1)
    light = np.array([-0.45, -0.75, 0.55])          # fixed to the camera: upper left, in front
    light /= np.linalg.norm(light)
    lit = np.abs(normal @ light) / np.where(length > 0, length, 1.0)
    grey = (55 + 160 * lit).astype(np.uint8)

    # The pixels whose centres each triangle's box covers. Most triangles of a detailed model cover none.
    x0 = np.clip(np.ceil(px.min(1) - 0.5), 0, side).astype(np.int64)
    x1 = np.clip(np.floor(px.max(1) - 0.5), -1, side - 1).astype(np.int64)
    y0 = np.clip(np.ceil(py.min(1) - 0.5), 0, side).astype(np.int64)
    y1 = np.clip(np.floor(py.max(1) - 0.5), -1, side - 1).astype(np.int64)
    area = (py[:, 1] - py[:, 2]) * (px[:, 0] - px[:, 2]) + (px[:, 2] - px[:, 1]) * (py[:, 0] - py[:, 2])

    image = np.empty((side, side, 3), np.uint8)
    image[:] = background
    nearest = np.full((side, side), np.inf)
    for i in np.flatnonzero((x1 >= x0) & (y1 >= y0) & (np.abs(area) > 1e-9)):
        x, y, z = px[i], py[i], depth[i]
        gx = np.arange(x0[i], x1[i] + 1) + 0.5 - x[2]
        gy = (np.arange(y0[i], y1[i] + 1) + 0.5 - y[2])[:, None]
        a = ((y[1] - y[2]) * gx + (x[2] - x[1]) * gy) / area[i]
        b = ((y[2] - y[0]) * gx + (x[0] - x[2]) * gy) / area[i]
        c = 1 - a - b
        zz = a * z[0] + b * z[1] + c * z[2]
        rows, cols = slice(y0[i], y1[i] + 1), slice(x0[i], x1[i] + 1)
        behind = nearest[rows, cols]
        win = (a >= -1e-6) & (b >= -1e-6) & (c >= -1e-6) & (zz < behind)
        behind[win] = zz[win]
        image[rows, cols][win] = grey[i]
    return image


def draw(parts, view, size, background):
    """A Pillow picture of the parts, size x size. view: a VIEWS name, or "all" for the four in one sheet."""
    np, Image, _color, ImageDraw, ImageFont = _imaging()
    triangles = np.concatenate([np.array(p.vertices, float)[np.array(p.triangles, np.int64)]
                                for p in parts if p.triangles])
    names = list(VIEWS) if view == "all" else [view]
    side = size // 2 if view == "all" else size
    finer = 2 if side <= 2048 else 1                # drawn twice as large, then shrunk, to smooth the edges
    pictures = []
    for name in names:
        pixels = _rasterize(np, triangles, *VIEWS[name], side * finer, background)
        pictures.append(Image.fromarray(pixels).resize((side, side), Image.BOX))
    if view != "all":
        return pictures[0]
    sheet = Image.new("RGB", (size, size), background)
    ink = (0, 0, 0) if sum(background) > 382 else (255, 255, 255)
    try:
        font = ImageFont.load_default(size=max(10, side // 24))
    except TypeError:                               # a Pillow older than 10.1
        raise ModelError("--view all needs a newer Pillow. Install it with:  python -m pip install pillow==13.0.0")
    for n, (name, picture) in enumerate(zip(names, pictures)):
        corner = (n % 2 * side, n // 2 * side)
        sheet.paste(picture, corner)
        ImageDraw.Draw(sheet).text((corner[0] + side // 50, corner[1] + side // 50), name, fill=ink, font=font)
    return sheet


def _left_out(material):
    """A decal or see-through glass, by the material's name. Glass is told by the file name, since the game also
    keeps solid things in folders called glass; opaque glass is drawn, and so is a part whose name only happens to
    hold the word (NOT_GLASS)."""
    name = _NOT_GLASS.sub("", material.lower().replace("/", "\\"))
    file = name.rsplit("\\", 1)[-1]
    glass = "glass" in file or ("glass" in name and ("clear" in file or "transparent" in file))
    return "decal" in name or (glass and "opaque" not in name)


def _render(args):
    _np, _image, ImageColor, _draw, _font = _imaging()      # before any reading, so the message comes at once
    out = os.path.abspath(args.picture)
    if not out.lower().endswith(".png"):
        raise ModelError(f"{args.picture}: the picture is a PNG, so its name must end in .png")
    if os.path.isdir(out):
        raise ModelError(f"{args.picture}: that is a folder. Give the picture another name.")
    if os.path.lexists(out) and not args.force:
        raise ModelError(f"{args.picture}: already there. Use --force to replace it, or give another name.")
    if not os.path.isdir(os.path.dirname(out)):
        raise ModelError(f"{args.picture}: its folder isn't there. Make the folder first, or give another name.")
    if not MIN_SIZE <= args.size <= MAX_SIZE:
        raise ModelError(f"--size {args.size}: it must be {MIN_SIZE} to {MAX_SIZE} pixels")
    try:
        background = ImageColor.getrgb(args.background)[:3]
        bytes(background)                       # Pillow lets rgb(300,0,0) through
    except ValueError:
        raise ModelError(f'--background {args.background}: not a color. Give a name such as white, or "#rrggbb" in quotes.')

    parts, label = load_model(args.model, args.data)
    for part in parts:
        log(f"{len(part.triangles)} triangles, material {part.material or '(none)'}"
            + (", skinned" if part.skinned else ""))
    solid = [p for p in parts if not _left_out(p.material)]
    drawn = [p for p in solid if p.triangles]
    if not drawn:
        raise ModelError(f"{label}: all its parts are decals or glass, which are not drawn")
    picture = draw(drawn, args.view, args.size, background)
    data = io.BytesIO()
    picture.save(data, "PNG")
    if args.force:
        ba2_extract._replace_with(out, data.getvalue(), ba2_extract._umask() if os.name == "posix" else 0)
    else:
        ba2_extract._write_exclusive(out, data.getvalue())

    # Only what the picture shows: some game meshes hold vertices that no triangle uses.
    points = [part.vertices[i] for part in drawn for i in {i for t in part.triangles for i in t}]
    size = [max(axis) - min(axis) for axis in zip(*points)]
    if len(solid) < len(parts):
        say(f"note: {len(parts) - len(solid)} decal or glass part(s) left out")
    if any(part.skinned for part in drawn):
        say("note: skinned parts are drawn as stored, without a skeleton")
    say(f"wrote {args.picture} ({picture.width} x {picture.height}, view {args.view}): {len(drawn)} part(s), "
        f"{sum(len(part.triangles) for part in drawn)} triangles, "
        f"size {size[0]:.2f} x {size[1]:.2f} x {size[2]:.2f} m")


def main(argv=None):
    p = ba2_extract._Parser(prog="model_render.py", description="Draw a picture of a Starfield model.",
                            formatter_class=argparse.RawDescriptionHelpFormatter,
                            epilog="example:\n"
                                   "  python model_render.py tests/fixtures/model/meshes/made/table.nif table.png\n\n"
                                   "Needs: python -m pip install numpy==2.4.6 pillow==13.0.0\n"
                                   "Exit codes: 0 OK, 2 bad arguments, a missing package, a model that "
                                   "can't be read,\nor output closed early.")
    p.add_argument("--version", action="version", version=f"%(prog)s {VERSION}")
    p.add_argument("model", help="a .nif file, or a stored name such as meshes\\folder\\thing.nif")
    p.add_argument("picture", help="the .png file to write")
    p.add_argument("--view", choices=[*VIEWS, "all"], default="three-quarter",
                   help="default: three-quarter; all draws the four in one sheet")
    p.add_argument("--size", type=int, default=1024, metavar="PIXELS",
                   help=f"side of the square picture, {MIN_SIZE} to {MAX_SIZE} (default 1024)")
    p.add_argument("--background", default="#e8e8e8", metavar="COLOR",
                   help="a color name, or \"#rrggbb\" in quotes (default \"#e8e8e8\")")
    p.add_argument("--data", action="append", metavar="PLACE",
                   help="a folder or .ba2 archive to search; repeat it, the first given wins (default: the game's "
                        "Data folder)")
    p.add_argument("--force", action="store_true", help="replace the picture if it is already there")
    p.add_argument("--verbose", action="store_true", help="log what was read and decided to stderr")
    p.add_argument("--log", metavar="FILE", help="append the same log to FILE")
    args = p.parse_args(argv)
    try:
        if args.log and args.log.lower().endswith((".nif", ".mesh", ".ba2", ".png")):
            raise ModelError(f"--log {args.log}: that is a model, archive or picture name, and the log is added "
                             f"to the end of its file, so give another name")
        ba2_extract.open_log(args)
        log(f"model_render {VERSION}: {args.model}")
        _render(args)
    except (ModelError, ba2_extract.BA2Error, OSError) as e:
        say(f"error: {e}", file=sys.stderr)
        log(f"failed: {e!r}")
        return 2
    finally:
        ba2_extract.close_log()
    return 0


if __name__ == "__main__":
    sys.exit(ba2_extract.run(main))
