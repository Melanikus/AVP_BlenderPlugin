# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for material_copies.py: which materials count as Blender's copies of a level material (Dietrich, 2026-11-29; the owner's "we need
to dedupe textures"). A copy counts as its original only when its name is the original's with ".NNN", both show the same game texture
(TEX_PATH_PROP) and their pictures have the same size and pixels; anything else is itself. Made here from Blender's own new materials and
images (each removed after its test): no level, no file.
"""

import unittest

import bpy

from avp_blender_plugin import material_copies
from avp_blender_plugin.materials import TEX_PATH_PROP
from avp_blender_plugin.vertex_export import mesh_signature


class Copies(unittest.TestCase):
    def setUp(self):
        self.made = []
        self.original = self.level_material("Lvl_wall", "graphics/envrnmts/x/wall.rim", (0.25, 0.5, 0.75, 1.0))

    def tearDown(self):
        for made in reversed(self.made):
            kind = {bpy.types.Mesh: bpy.data.meshes, bpy.types.Material: bpy.data.materials}.get(type(made), bpy.data.images)
            kind.remove(made)

    def level_material(self, name, texture, colour, size=4, height=None):
        """A material as the import makes one: its game texture's path, one image texture node with a PACKED picture of one colour (the
        import packs its pictures; a copy of a generated, unpacked image would be made again from its generator, not from its pixels)."""
        height = height or size
        image = bpy.data.images.new(name + ".rim", size, height)
        image.pixels[:] = list(colour) * (size * height)
        image.pack()
        material = bpy.data.materials.new(name)
        material.use_nodes = True
        material.node_tree.nodes.new('ShaderNodeTexImage').image = image
        if texture is not None:
            material[TEX_PATH_PROP] = texture
        self.made += [image, material]
        return material

    def pasted(self, material, name=None, paint=False):
        """Blender's copy as Ctrl+C / Ctrl+V makes one: the material and its picture copied (a name may be given, as a copy of a copy)."""
        copy = material.copy()
        node = next(node for node in copy.node_tree.nodes if node.type == 'TEX_IMAGE')
        node.image = node.image.copy()
        self.made += [node.image, copy]
        if name is not None:
            copy.name = name
        if paint:
            pixels = list(node.image.pixels[:4])
            pixels[0] = 1.0 - pixels[0]
            node.image.pixels[:4] = pixels
        return copy

    def test_a_pasted_copy_counts_as_its_original(self):
        copy = self.pasted(self.original)
        self.assertRegex(copy.name, r"^Lvl_wall\.\d{3}$")
        self.assertIs(material_copies.original_of(copy), self.original)
        self.assertEqual(material_copies.counted_name(copy), "Lvl_wall")
        self.assertEqual(material_copies.counted_saved_name(copy.name), "Lvl_wall")

    def test_a_picture_bigger_than_any_level_texture_is_never_compared(self):
        """Vasquez's LOW, 11-29: a picture past the add-on's own bound for a level texture (image_codec: a side of at most 2048) is no
        level texture: its copy is itself, and no pixel array of it is made (16,384 a side would be two arrays of 1 GiB)."""
        big = self.level_material("Lvl_big", "graphics/envrnmts/x/big.rim", (0.25, 0.5, 0.75, 1.0), size=2049, height=1)
        copy = self.pasted(big)
        self.assertIs(material_copies.original_of(copy), copy)
        at_bound = self.level_material("Lvl_edge", "graphics/envrnmts/x/edge.rim", (0.25, 0.5, 0.75, 1.0), size=2048, height=1)
        self.assertIs(material_copies.original_of(self.pasted(at_bound)), at_bound, "a side of 2048 is still a level texture's")

    def test_a_copy_of_a_copy_counts_as_the_first(self):
        first = self.pasted(self.original)
        second = self.pasted(first, name=first.name + ".001")
        self.assertIs(material_copies.original_of(second), self.original)

    def test_anything_else_is_itself(self):
        cases = {
            "another name": self.pasted(self.original, name="Lvl_wall_x"),
            "another game texture": self.level_material("Lvl_wall.007", "graphics/envrnmts/x/floor.rim", (0.25, 0.5, 0.75, 1.0)),
            "a painted picture": self.pasted(self.original, paint=True),
            "another size": self.level_material("Lvl_wall.008", "graphics/envrnmts/x/wall.rim", (0.25, 0.5, 0.75, 1.0), size=8),
            "untextured (no game texture)": self.level_material("Lvl_wall.009", None, (0.25, 0.5, 0.75, 1.0)),
        }
        for what, material in cases.items():
            with self.subTest(what):
                self.assertIs(material_copies.original_of(material), material)
                self.assertEqual(material_copies.counted_name(material), material.name)
        self.assertIsNone(material_copies.original_of(None))
        self.assertEqual(material_copies.counted_name(None), "")
        self.assertEqual(material_copies.counted_saved_name("no such material"), "no such material")

    def test_a_mesh_with_copies_has_its_signature_with_the_originals(self):
        mesh = bpy.data.meshes.new("Lvl_box")
        self.made.append(mesh)
        mesh.from_pydata([(0, 0, 0), (1, 0, 0), (1, 1, 0)], [], [(0, 1, 2)])
        mesh.materials.append(self.original)
        own = mesh_signature(mesh)
        mesh.materials[0] = self.pasted(self.original)
        self.assertEqual(mesh_signature(mesh), own, "a pasted copy changes nothing")
        mesh.materials[0] = self.pasted(self.original, paint=True)
        self.assertNotEqual(mesh_signature(mesh), own, "a painted copy is a material of its own")

    def test_copies_in_lists_each_slot(self):
        mesh = bpy.data.meshes.new("Lvl_box")
        self.made.append(mesh)
        copy = self.pasted(self.original)
        for material in (self.original, copy, None):
            mesh.materials.append(material)
        self.assertEqual(material_copies.copies_in([mesh]), [(mesh, 1, copy, self.original)])


if __name__ == "__main__":
    unittest.main()
