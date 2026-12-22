# SPDX-License-Identifier: MIT
# SPDX-FileCopyrightText: 2026 Richard Bejtlich
"""A small NIF and .mesh writer for the tests only. Every shape in the tests is made up. Not part of the tool."""
import struct

IDENTITY = (1, 0, 0, 0, 1, 0, 0, 0, 1)
TRIANGLE = [(0, 0, 0), (32767, 0, 0), (0, 32767, 0)]   # with scale 1: 1 m along X and along Y


def mesh(vertices=TRIANGLE, indices=(0, 1, 2), scale=1.0, version=2):
    out = struct.pack("<II", version, len(indices)) + struct.pack(f"<{len(indices)}H", *indices)
    out += struct.pack("<fII", scale, 0, len(vertices))
    out += b"".join(struct.pack("<3h", *v) for v in vertices)
    return out + struct.pack("<7I", 0, 0, 0, 0, 0, 0, 0)   # the arrays the reader doesn't need


def _object(flags=0, at=(0, 0, 0), rot=IDENTITY, scale=1.0, name=-1):
    return struct.pack("<iIiI3f9ffi", name, 0, -1, flags, *at, *rot, scale, -1)


def node(children=(), kind="NiNode", **where):
    return kind, _object(**where) + struct.pack(f"<I{len(children)}i", len(children), *children)


def switch(children, active):
    kind, body = node(children, "NiSwitchNode")
    return kind, body + struct.pack("<HI", 0, active)


def geometry(path="made\\up", shader=-1, skin=-1, inside=None, flags=0, **where):
    """inside: the bytes of a mesh to keep in the block itself (flag 512), in place of the path of a .mesh file."""
    body = _object(flags=flags | (512 if inside is not None else 0), **where)
    body += struct.pack("<10f3i", *([0] * 10), skin, shader, -1)
    if inside is None:
        p = path.encode("utf-8")
        inside = struct.pack("<I", len(p)) + p
    return "BSGeometry", body + struct.pack("<BIII", 1, 3, 3, 0) + inside + b"\0\0\0"


def shader(string_index):
    return "BSLightingShaderProperty", struct.pack("<i", string_index)


def nif(blocks, strings=(), bs=175, version=0x14020007):
    """blocks: [(type name, body)], block 0 the root."""
    def text(s, fmt="<I"):
        b = s.encode("utf-8")
        return struct.pack(fmt, len(b)) + b

    types = list(dict.fromkeys(kind for kind, _ in blocks))
    out = b"Gamebryo File Format, Version 20.2.0.7\n"
    out += struct.pack("<IBIII", version, 1, 12, len(blocks), bs)
    out += b"\0" + struct.pack("<I", 0) + b"\0\0"
    out += struct.pack("<H", len(types)) + b"".join(text(t) for t in types)
    out += b"".join(struct.pack("<H", types.index(kind)) for kind, _ in blocks)
    out += b"".join(struct.pack("<I", len(body)) for _, body in blocks)
    out += struct.pack("<II", len(strings), 64) + b"".join(text(s) for s in strings)
    out += struct.pack("<I", 0)
    out += b"".join(body for _, body in blocks)
    return out + struct.pack("<Ii", 1, 0)
