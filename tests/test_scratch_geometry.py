# SPDX-License-Identifier: GPL-3.0-or-later
"""The new-level shapes, in plain Python (scratch/geometry.py; Frost, 2026-11-28, milestone 2: M2-2 and M2-3).

What a mapper and the game need of them, checked on the shapes themselves:
- every face has four corners, and each face's corners are in the order that makes it look the way asked (into a room, out of a slab);
- no corner of a face lies along the middle of another face's edge (a "T-junction", where the game can show a crack);
- a room is closed but for its doorways: every edge is shared by two faces, except the edges round a doorway, which are each one
  face's edge (the doorway's rim);
- a doorway is a hole: no face covers it; a corridor's two ends are open whole;
- the UVs run 0..1 across each surface;
- a doorway that doesn't fit, or overlaps another, or a size of nothing, is refused in words.
"""

import unittest

from avp_blender_plugin.scratch import geometry as g


def normal_of(verts, face):
    a, b, c = (verts[i] for i in face[:3])
    ab = [b[k] - a[k] for k in range(3)]
    ac = [c[k] - a[k] for k in range(3)]
    return (ab[1] * ac[2] - ab[2] * ac[1], ab[2] * ac[0] - ab[0] * ac[2], ab[0] * ac[1] - ab[1] * ac[0])


def centre_of(verts, face):
    return tuple(sum(verts[i][k] for i in face) / len(face) for k in range(3))


def edges(faces):
    count = {}
    for face in faces:
        for i in range(len(face)):
            edge = tuple(sorted((face[i], face[(i + 1) % len(face)])))
            count[edge] = count.get(edge, 0) + 1
    return count


def t_junctions(verts, faces):
    """Corners lying strictly inside another face's edge."""
    found = []
    for edge in edges(faces):
        a, b = verts[edge[0]], verts[edge[1]]
        length2 = sum((b[k] - a[k]) ** 2 for k in range(3))
        for index, p in enumerate(verts):
            if index in edge:
                continue
            t = sum((p[k] - a[k]) * (b[k] - a[k]) for k in range(3)) / length2
            if 1e-6 < t < 1 - 1e-6:
                closest = [a[k] + t * (b[k] - a[k]) for k in range(3)]
                if sum((p[k] - closest[k]) ** 2 for k in range(3)) < 1e-10:
                    found.append((index, edge))
    return found


class Shapes(unittest.TestCase):
    def check_room(self, verts, faces, slots, uvs, middle, inward=True):
        self.assertTrue(all(len(face) == 4 for face in faces), "every face has four corners")
        for face in faces:
            n = normal_of(verts, face)
            to_middle = [middle[k] - centre_of(verts, face)[k] for k in range(3)]
            facing = sum(n[k] * to_middle[k] for k in range(3))
            self.assertGreater(facing if inward else -facing, 0, f"face {face} looks the wrong way")
        self.assertEqual(t_junctions(verts, faces), [], "no corner lies along another face's edge")
        for corner_uvs in uvs:
            for u, v in corner_uvs:
                self.assertTrue(-1e-9 <= u <= 1 + 1e-9 and -1e-9 <= v <= 1 + 1e-9, (u, v))
        self.assertEqual(len(faces), len(slots))
        self.assertEqual(len(faces), len(uvs))

    def test_a_plain_room(self):
        verts, faces, slots, uvs = g.room(10, 8, 4)
        self.assertEqual((len(verts), len(faces)), (8, 6))
        self.check_room(verts, faces, slots, uvs, (0, 0, 2))
        self.assertTrue(all(count == 2 for count in edges(faces).values()), "closed")
        self.assertEqual(sorted(slots), [0, 1, 1, 1, 1, 2])

    def test_a_doorway_is_a_hole_and_its_rim_the_only_open_edges(self):
        door = g.doorway("PX", 2, 3, 0, 10, 8, 4)
        self.assertEqual(door, ("PX", -1.0, 1.0, 0.0, 3.0))
        verts, faces, slots, uvs = g.room(10, 8, 4, [door])
        self.check_room(verts, faces, slots, uvs, (0, 0, 2))
        # nothing covers the doorway: no wall face on x = 5 with its middle inside y -1..1, z 0..3
        for face, slot in zip(faces, slots):
            c = centre_of(verts, face)
            if slot == g.WALL and abs(c[0] - 5) < 1e-9:
                self.assertFalse(-1 < c[1] < 1 and 0 < c[2] < 3, f"a face {face} covers the doorway")
        # the open edges are the doorway's rim: its two sides (0..3 high), its top (2 wide) and its threshold (2 wide)
        open_edges = [e for e, n in edges(faces).items() if n == 1]
        rim = sorted(round(sum((verts[e[0]][k] - verts[e[1]][k]) ** 2 for k in range(3)) ** 0.5, 6) for e in open_edges)
        self.assertEqual(rim, [2.0, 2.0, 3.0, 3.0])
        for e in open_edges:
            for i in e:
                self.assertAlmostEqual(verts[i][0], 5.0)
        self.assertTrue(all(n in (1, 2) for n in edges(faces).values()))

    def test_two_doorways_one_each_x_wall_and_one_reaching_the_ceiling(self):
        doors = [g.doorway("PX", 2, 3, 0, 10, 8, 4), g.doorway("NX", 2, 4, 1.5, 10, 8, 4), g.doorway("NY", 3, 2.5, -2, 10, 8, 4)]
        verts, faces, slots, uvs = g.room(10, 8, 4, doors)
        self.check_room(verts, faces, slots, uvs, (0, 0, 2))
        self.assertTrue(all(n in (1, 2) for n in edges(faces).values()))

    def test_a_corridor_is_open_at_both_ends(self):
        verts, faces, slots, uvs = g.corridor(6, 2, 3, "X")
        self.check_room(verts, faces, slots, uvs, (0, 0, 1.5))
        self.assertEqual(sorted(slots), [0, 1, 1, 2])
        for face in faces:
            c = centre_of(verts, face)
            self.assertLess(abs(c[0]), 3 - 1e-9, "no face on either end")
        open_edges = [e for e, n in edges(faces).items() if n == 1]
        self.assertEqual(len(open_edges), 8, "each end's rim: floor, ceiling and two sides")
        along_y = g.corridor(6, 2, 3, "Y")
        xs = sorted({round(v[0], 6) for v in along_y[0]})
        ys = sorted({round(v[1], 6) for v in along_y[0]})
        self.assertEqual((xs, ys), ([-1.0, 1.0], [-3.0, 3.0]))

    def test_a_door_slab_is_solid_and_looks_outward(self):
        verts, faces, slots, uvs = g.slab(2, 2, 3, "X")
        self.assertEqual((len(verts), len(faces)), (8, 6))
        self.check_room(verts, faces, slots, uvs, (0, 0, 1.5), inward=False)
        self.assertEqual(set(slots), {0})
        self.assertTrue(all(n == 2 for n in edges(faces).values()), "closed")
        xs = sorted({round(v[0], 6) for v in verts})
        self.assertEqual(xs, [-1.0, 1.0])

    def test_what_cant_be_made_is_refused_in_words(self):
        for args, words in (
                (("PX", 8, 3, 0, 10, 8, 4), "doesn't fit"),       # as wide as the wall: no wall left beside it
                (("PX", 2, 3, 3.5, 10, 8, 4), "doesn't fit"),     # off the end
                (("PX", 2, 5, 0, 10, 8, 4), "higher than the room"),
                (("PX", 0, 3, 0, 10, 8, 4), "needs a width"),
                (("UP", 2, 3, 0, 10, 8, 4), "isn't a wall")):
            with self.subTest(args=args):
                with self.assertRaises(g.ShapeRefused) as caught:
                    g.doorway(*args)
                self.assertIn(words, str(caught.exception))
        overlapping = [g.doorway("PX", 2, 3, 0, 10, 8, 4), g.doorway("PX", 2, 3, 1, 10, 8, 4)]
        with self.assertRaises(g.ShapeRefused):
            g.room(10, 8, 4, overlapping)
        with self.assertRaises(g.ShapeRefused):
            g.room(0, 8, 4)
        with self.assertRaises(g.ShapeRefused):
            g.corridor(6, 2, 3, "Z")


if __name__ == "__main__":
    unittest.main()
