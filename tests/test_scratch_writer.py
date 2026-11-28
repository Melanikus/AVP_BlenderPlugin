"""scratch/rif, AdiJager's RIF writer as ported (tools/port_blendavp.py): a box made in Blender, written as a level from nothing, is a
level OUR OWN readers take (raw_rif.read_tree and parsers/shapes.py, which import every level the plugin opens).

The box is the hello room's size, 10 x 8 x 4 m: 8 points, 6 faces. The written level must:
- be one chunk tree whose root (REBINFF2) holds exactly the bytes written, which read_tree refuses otherwise;
- hold one shape (REBSHAPE) and one object (RBOBJECT) for it, the version (RIFVERIN) and the environment (REBENVDT);
- give, in its shape header (SHPHEAD1), the box's 8 points and 6 faces.
RED before scratch/ (2026-11-28): the writer isn't there to import.

In the suite (tests/__init__.py run_all), inside Blender: it makes one mesh object and deletes it again.
"""
import struct
import unittest

import bmesh
import bpy

from ..parsers.shapes import parse_shphead1
from ..raw_rif import read_tree, walk_tree


def box(name, size):
    """A mesh object: an axis-aligned box of `size` (x, y, z) metres, its base on z = 0, linked into the scene."""
    mesh = bpy.data.meshes.new(name)
    built = bmesh.new()
    bmesh.ops.create_cube(built, size=1.0)
    for vertex in built.verts:
        vertex.co.x *= size[0]
        vertex.co.y *= size[1]
        vertex.co.z = (vertex.co.z + 0.5) * size[2]
    built.to_mesh(mesh)
    built.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


class AWriterLevelOurReadersTake(unittest.TestCase):
    def setUp(self):
        self.obj = box("scratch_writer_room", (10.0, 8.0, 4.0))

    def tearDown(self):
        mesh = self.obj.data
        bpy.data.objects.remove(self.obj)
        bpy.data.meshes.remove(mesh)

    def test_the_hello_box(self):
        from ..scratch.rif.builder import build_rif_level   # the ported writer: what this test is about

        data = build_rif_level([self.obj], "hello")
        self.assertIsInstance(data, (bytes, bytearray))
        data = bytes(data)
        self.assertEqual(data[:8], b"REBINFF2")
        self.assertEqual(struct.unpack_from("<i", data, 8)[0], len(data), "the root's size is the whole file")

        tree = read_tree(data)   # refuses a chunk outside its parent, a root that isn't the buffer, too deep or too many
        nodes = list(walk_tree(tree))
        names = [node.identifier for node in nodes]
        for ident, want in ((b"REBSHAPE", 1), (b"RBOBJECT", 1), (b"RIFVERIN", 1), (b"REBENVDT", 1)):
            self.assertEqual(names.count(ident), want, f"{ident.decode()} chunks")

        heads = [node for node in nodes if node.identifier == b"SHPHEAD1"]
        self.assertEqual(len(heads), 1, "one shape header")
        head = parse_shphead1(data[heads[0].offset + 12:heads[0].offset + heads[0].size])
        self.assertIsNotNone(head, "our reader takes its shape header")
        self.assertEqual((head.num_verts, head.num_polys), (8, 6), "the box's points and faces")


if __name__ == "__main__":
    unittest.main()
