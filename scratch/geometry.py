# SPDX-License-Identifier: GPL-3.0-or-later
"""The shapes the new-level UI places (scratch/ui.py), made in plain Python, no Blender: a room you stand in, with doorways cut in its
walls; a corridor, a room with its two ends open; and a door's solid slab (Frost, 2026-11-28, milestone 2, Dietrich's design
the team notes: director/design-dietrich-blendavp-m2.md, M2-2 and M2-3).

HOW A ROOM IS MADE: its floor, its ceiling and its four walls are cut along the same lines, and the cells that fall in a doorway are left
out. The lines are every corner of the room and every edge of every doorway, so where a wall meets the floor, another wall or the ceiling,
both sides have the same corners. That leaves no corner of one face lying along the edge of another (a "T-junction", where the game can
show a thin crack), and every face is a four-cornered one, which is what the game's polygons are. A corridor is the same room with its two
end walls left out whole.

THE BOX: x from -width/2 to +width/2, y from -depth/2 to +depth/2, z from 0 (the floor) to height; in metres, Blender's z up. A room's faces
look inward (you stand inside it), a door slab's outward (it's a solid thing in the doorway). Each face has a slot: 0 the floor, 1 the
walls, 2 the ceiling (a door slab has one, 0), and a UV of each corner, so that one texture covers each surface whole (a wall as one
picture, its doorway cut out of it).

A WALL is named by the way it faces out of the room: "PX" is the wall at x = +width/2, "NX" at -width/2, "PY" at y = +depth/2, "NY" at
-depth/2. Along a wall, u runs along its length (y for the x walls, x for the y walls), from -length/2 to +length/2, and v goes up from 0.
"""

WALLS = ("PX", "NX", "PY", "NY")
FLOOR, WALL, CEILING = 0, 1, 2

# The smallest size anything here may have, in metres: under this a face would be a sliver (and the game's units are millimetres)
SMALLEST = 0.01


class ShapeRefused(ValueError):
    """What was asked can't be made: its words say why, for the artist."""


def _wall_length(wall, width, depth):
    return depth if wall in ("PX", "NX") else width


def doorway(wall, width, height, offset, room_width, room_depth, room_height):
    """A doorway in a room's wall, checked: (wall, u0, u1, v0, v1). It stands on the floor, `width` wide and `height` high, its middle
    `offset` along the wall from the wall's middle. It must leave the wall whole around it, though it may reach the ceiling."""
    if wall not in WALLS:
        raise ShapeRefused(f"{wall!r} isn't a wall (one of {', '.join(WALLS)})")
    length = _wall_length(wall, room_width, room_depth)
    if width < SMALLEST or height < SMALLEST:
        raise ShapeRefused("a doorway needs a width and a height")
    u0, u1 = offset - width / 2.0, offset + width / 2.0
    if u0 < -length / 2.0 + SMALLEST or u1 > length / 2.0 - SMALLEST:
        raise ShapeRefused(f"the doorway ({width:g} m wide, {offset:g} m off the middle) doesn't fit in the {length:g} m wall: "
                           "it must leave some wall on both sides")
    if height > room_height + 1e-9:
        raise ShapeRefused(f"the doorway ({height:g} m) is higher than the room ({room_height:g} m)")
    return (wall, u0, u1, 0.0, min(height, room_height))


def _key(point):
    return tuple(round(c, 6) for c in point)


class _Builder:
    def __init__(self):
        self.verts, self.faces, self.slots, self.uvs, self._index = [], [], [], [], {}

    def vert(self, point):
        key = _key(point)
        if key not in self._index:
            self._index[key] = len(self.verts)
            self.verts.append(key)
        return self._index[key]

    def finished(self):
        """(verts, faces, slots, uvs), the corners numbered in order of (x, y, z): the order P3's first Place Room had (bmesh's
        create_cube), so a plain room's baked light per corner (SHPVTINT) is still 11-21's byte for byte (Drake's P5 test_5)."""
        order = sorted(range(len(self.verts)), key=lambda i: self.verts[i])
        new_index = {old: new for new, old in enumerate(order)}
        verts = [self.verts[i] for i in order]
        faces = [tuple(new_index[i] for i in face) for face in self.faces]
        return verts, faces, self.slots, self.uvs

    def quad(self, corners, normal, slot, uvs):
        """A face of four corners, turned so that it faces `normal` (their order reversed if it doesn't)."""
        a, b, c = corners[0], corners[1], corners[2]
        ab = [b[i] - a[i] for i in range(3)]
        ac = [c[i] - a[i] for i in range(3)]
        cross = (ab[1] * ac[2] - ab[2] * ac[1], ab[2] * ac[0] - ab[0] * ac[2], ab[0] * ac[1] - ab[1] * ac[0])
        if sum(cross[i] * normal[i] for i in range(3)) < 0:
            corners, uvs = corners[::-1], uvs[::-1]
        self.faces.append(tuple(self.vert(p) for p in corners))
        self.slots.append(slot)
        self.uvs.append(tuple(uvs))


def room(width, depth, height, holes=(), inward=True):
    """A room's shell: (verts, faces, slots, uvs). `holes` are doorway()s, or whole walls left out (corridor()). Its faces look inward,
    or outward if `inward` is False. Everything is checked first; a hole that overlaps another on the same wall is refused."""
    for size, name in ((width, "width"), (depth, "depth"), (height, "height")):
        if size < SMALLEST:
            raise ShapeRefused(f"the room's {name} must be at least {SMALLEST} m")
    by_wall = {wall: [] for wall in WALLS}
    for hole in holes:
        wall, u0, u1, v0, v1 = hole
        for other in by_wall[wall]:
            if u0 < other[1] and other[0] < u1 and v0 < other[3] and other[2] < v1:
                raise ShapeRefused(f"two doorways overlap on the {wall} wall")
        by_wall[wall].append((u0, u1, v0, v1))

    hx, hy = width / 2.0, depth / 2.0
    xs = sorted({-hx, hx} | {u for w in ("PY", "NY") for h in by_wall[w] for u in h[:2]})
    ys = sorted({-hy, hy} | {u for w in ("PX", "NX") for h in by_wall[w] for u in h[:2]})
    zs = sorted({0.0, height} | {v for w in WALLS for h in by_wall[w] for v in h[2:]})
    sign = 1.0 if inward else -1.0
    shape = _Builder()

    def open_cell(wall, u0, u1, v0, v1):
        return any(h[0] <= u0 + 1e-9 and u1 <= h[1] + 1e-9 and h[2] <= v0 + 1e-9 and v1 <= h[3] + 1e-9 for h in by_wall[wall])

    # the walls first, then the floor, then the ceiling (P3's first Place Room's order, bmesh's create_cube: -X, +Y, +X, -Y), each
    # wall as (the cut lines along it, its point at (u, v), the way into the room, u's way as seen from inside)
    walls = {
        "PX": (ys, lambda u, v: (hx, u, v), (-sign, 0, 0), lambda u: (hy - u) / depth),
        "NX": (ys, lambda u, v: (-hx, u, v), (sign, 0, 0), lambda u: (u + hy) / depth),
        "PY": (xs, lambda u, v: (u, hy, v), (0, -sign, 0), lambda u: (u + hx) / width),
        "NY": (xs, lambda u, v: (u, -hy, v), (0, sign, 0), lambda u: (hx - u) / width),
    }
    for wall in ("NX", "PY", "PX", "NY"):
        cuts, at, normal, across = walls[wall]
        for i in range(len(cuts) - 1):
            for k in range(len(zs) - 1):
                u0, u1, v0, v1 = cuts[i], cuts[i + 1], zs[k], zs[k + 1]
                if open_cell(wall, u0, u1, v0, v1):
                    continue
                corners = [at(u0, v0), at(u1, v0), at(u1, v1), at(u0, v1)]
                uv = [(across(u), v / height) for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))]
                shape.quad(corners, normal, WALL, uv)

    # the floor, then the ceiling, cell by cell, each one texture across the whole
    for z, normal, slot in ((0.0, (0, 0, sign), FLOOR), (height, (0, 0, -sign), CEILING)):
        for i in range(len(xs) - 1):
            for j in range(len(ys) - 1):
                x0, x1, y0, y1 = xs[i], xs[i + 1], ys[j], ys[j + 1]
                uv = [((x + hx) / width, (y + hy) / depth) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
                shape.quad([(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], normal, slot, uv)
    return shape.finished()


def corridor(length, width, height, along="X"):
    """A corridor: a room `length` long along x (or y), its two end walls left out whole, so a room's doorway can open into it."""
    if along not in ("X", "Y"):
        raise ShapeRefused(f"a corridor runs along X or Y, not {along!r}")
    size_x, size_y = (length, width) if along == "X" else (width, length)
    ends = ("PX", "NX") if along == "X" else ("PY", "NY")
    across = _wall_length(ends[0], size_x, size_y)
    holes = [(wall, -across / 2.0, across / 2.0, 0.0, height) for wall in ends]
    return room(size_x, size_y, height, holes)


def slab(thickness, width, height, along="X"):
    """A door's slab: a solid box `thickness` through (along x, or y), `width` across and `height` high, its faces looking OUTWARD
    (his Door: a door is a solid, not a room), all in its one slot."""
    if along not in ("X", "Y"):
        raise ShapeRefused(f"a door's thickness goes along X or Y, not {along!r}")
    size_x, size_y = (thickness, width) if along == "X" else (width, thickness)
    verts, faces, slots, uvs = room(size_x, size_y, height, inward=False)
    return verts, faces, [0] * len(slots), uvs
