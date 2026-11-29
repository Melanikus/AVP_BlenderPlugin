# SPDX-License-Identifier: GPL-3.0-or-later
"""Focused Blender proof: A MODULE WITH SEVERAL POINTS MOVED, AND NONE ADDED OR TAKEN AWAY, EXPORTS (Frost, 2026-11-29; the owner's
Stranded_base3a, saved 11-28 23:46 with 2 points moved: Export refused it, "This testable case exports exactly one moved vertex").

Points moved with the counts unchanged take the vertex path, which writes exactly one moved point. Now, at the vertex path's own place
(after the door, placed-object and shared-shape routes have had their say), more than one is handed to the whole-shape writer, as a
reshaped module is written; whole_shape.needs_rebuild still says no, since nothing was added or taken away (Vasquez's MUST 1 on 1959c98:
asking it first sent doors and placed objects there too). On a private import of Genshd1, on one plain module:
  1. two of its points moved 10 cm: Export writes the level; only that module's object and shape differ from the source; the written
     module keeps the retail rules (tests/retail_shape_rules.py); read back, every point is where it was moved, within a game unit;
  2. one point moved: still the vertex path's own smaller write (needs_rebuild says no), and Export writes it, as before.
RED on 97992bf (Export refuses test 1).

Run headlessly with -- <game-data-folder>. It writes only into its own new folder, printed as PROOF FOLDER <path> (tests/_proof_folder.py):
  blender -b --factory-startup --python-exit-code 1 --python tests/test_moved_points_export.py -- <game data>
"""

import importlib.util
from pathlib import Path
import sys
import unittest

import bpy

sys.dont_write_bytecode = True
args = sys.argv[sys.argv.index("--") + 1:]
sys.path.insert(0, str(Path(__file__).resolve().parent))   # tests/: the proof folder helper
from _proof_folder import no_typed_proof_folder, proof_folder
no_typed_proof_folder(args, "-- <game-data-folder>")
DATA = Path(args[0])   # the game's data: only read
PROOF = proof_folder("moved-points-export")
WORK = Path(globals().get("addon_folder", Path(__file__).resolve().parents[1]))
spec = importlib.util.spec_from_file_location("avp_blender_plugin", WORK / "__init__.py", submodule_search_locations=[str(WORK)])
addon = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = addon
spec.loader.exec_module(addon)
addon.register()

from retail_shape_rules import check_module   # the tests folder, put on the path above
from avp_blender_plugin.avp_fields import classify
from avp_blender_plugin.raw_rif import read_tree, rebuild_tree, source_from_text, walk_tree
from avp_blender_plugin.rif_loader import load_rif_auto
from avp_blender_plugin.whole_shape import needs_rebuild

PLAIN = (b"SHPHEAD1", b"SHPCENTR", b"SHPRAWVT", b"SHPVNORM", b"SHPPNORM", b"SHPPOLYS", b"SHPUVCRD", b"SHPMRGDT")


def import_level(path):
    before = set(bpy.data.texts)
    assert bpy.ops.import_scene.avp_blender_plugin(filepath=str(path), game_data=str(DATA)) == {'FINISHED'}
    return next(iter(set(bpy.data.texts) - before))


class MovedPointsExport(unittest.TestCase):
    def setUp(self):
        # each test on a fresh import: an Export makes what it wrote the level's new starting point, so one test's export would be the
        # next one's baseline
        for obj in list(bpy.data.objects):
            bpy.data.objects.remove(obj)
        for text in list(bpy.data.texts):
            bpy.data.texts.remove(text)
        self.begin(self)

    @staticmethod
    def begin(cls):
        cls.text = import_level(DATA / "avp_rifs" / "Genshd1.RIF")
        cls.raw, cls.tree, record = source_from_text(cls.text)
        cls.unit = record["scale"]
        cls.saved_of = lambda obj: record["placements"][str(obj["avp_blender_plugin_object_chunk_offset"])]
        nodes = {node.offset: node for node in walk_tree(cls.tree)}
        objects = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.get("avp_blender_plugin_source_text") == cls.text.name
                   and o.get("avp_blender_plugin_pose_target") is None]
        # the module test_whole_shape_export edits: a module, 20 faces or more, a plain shape, placed once
        cls.obj = next(o for o in objects
                       if classify(nodes[o["avp_blender_plugin_object_chunk_offset"]], cls.raw) == "module" and len(o.data.polygons) >= 20
                       and all(n.identifier in PLAIN for n in nodes[o["avp_blender_plugin_shape_chunk_offset"]].children or ())
                       and sum(x["avp_blender_plugin_shape_chunk_offset"] == o["avp_blender_plugin_shape_chunk_offset"] for x in objects) == 1)
        cls.object_offset = cls.obj["avp_blender_plugin_object_chunk_offset"]
        cls.shape_offset = cls.obj["avp_blender_plugin_shape_chunk_offset"]
        cls.tag = cls.obj.get("avp_blender_plugin_tag")

    def move(self, indices):
        for i in indices:
            self.obj.data.vertices[i].co.z += 100 * self.unit   # 10 cm: the import scale is Blender units per millimetre
        self.obj.data.update()

    def test_1_two_points_moved_export_whole(self):
        self.move([0, 1])
        edited = sorted(tuple(round(c / self.unit) for c in (self.obj.matrix_world @ v.co)) for v in self.obj.data.vertices)
        output = PROOF / "moved-two.rif"
        try:
            result = bpy.ops.export_scene.avp_blender_plugin(filepath=str(output), source_text=self.text.name)
        except RuntimeError as refused:
            self.fail(f"Export refused two moved points: {refused}")
        self.assertEqual(result, {'FINISHED'})
        saved = load_rif_auto(output.read_bytes())
        tree = read_tree(saved)
        top_before = [rebuild_tree(self.raw, node) for node in self.tree.children]
        top_after = [rebuild_tree(saved, node) for node in tree.children]
        changed = {index for index, (x, y) in enumerate(zip(top_before, top_after)) if x != y}
        expected = {index for index, node in enumerate(self.tree.children) if node.offset in (self.object_offset, self.shape_offset)}
        self.assertLessEqual(changed, expected, "nothing but the moved module's object and shape differs from the source")
        shape_index = [n.offset for n in self.tree.children].index(self.shape_offset)
        self.assertIn(shape_index, changed, "its shape is written again (a pure move can leave its object's own chunk as it was)")
        shape_after = tree.children[[n.offset for n in self.tree.children].index(self.shape_offset)]
        object_after = tree.children[[n.offset for n in self.tree.children].index(self.object_offset)]
        self.assertEqual(check_module(rebuild_tree(saved, shape_after), rebuild_tree(saved, object_after)), [], "the retail rules")
        text = import_level(output)
        again = next(o for o in bpy.context.scene.objects if o.get("avp_blender_plugin_source_text") == text.name
                     and o.type == 'MESH' and o.get("avp_blender_plugin_tag") == self.tag)
        points = sorted(tuple(round(c / self.unit) for c in (again.matrix_world @ v.co)) for v in again.data.vertices)
        self.assertEqual(len(points), len(edited))
        worst = max(max(abs(p - q) for p, q in zip(x, y)) for x, y in zip(points, edited))
        self.assertLessEqual(worst, 1, f"every point back where it was moved, within a game unit (worst {worst})")
        print(f"MOVED TWO: {self.obj.name} exported whole, read back within {worst} unit(s)", flush=True)

    def test_2_one_point_moved_keeps_the_vertex_path(self):
        self.move([0])
        self.assertFalse(needs_rebuild(self.obj, self.saved_of(self.obj)), "one point moved: the vertex path's own write")
        result = bpy.ops.export_scene.avp_blender_plugin(filepath=str(PROOF / "moved-one.rif"), source_text=self.text.name)
        self.assertEqual(result, {'FINISHED'})

    # VASQUEZ'S MUST 1 on 1959c98 (0c7de98 asked needs_rebuild FIRST for every object, so 2+ moved points went to the whole writer ahead of the
    # door branch and every skip, and its refusal stopped the WHOLE export): each route that came before keeps its own way

    def nodes_and_objects(self):
        nodes = {node.offset: node for node in walk_tree(self.tree)}
        objects = [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.get("avp_blender_plugin_source_text") == self.text.name
                   and o.get("avp_blender_plugin_pose_target") is None and o.get("avp_blender_plugin_object_chunk_offset") in nodes]
        return nodes, objects

    def morph_door(self):
        from avp_blender_plugin import door_morph
        nodes, objects = self.nodes_and_objects()
        return next(o for o in objects if nodes.get(o.get("avp_blender_plugin_shape_chunk_offset")) is not None
                    and door_morph.morph_container(nodes[o["avp_blender_plugin_shape_chunk_offset"]]) is not None
                    and door_morph.is_module(self.raw, nodes[o["avp_blender_plugin_object_chunk_offset"]]) and len(o.data.vertices) >= 3)

    def exported_words(self):
        from avp_blender_plugin.light_export import plan_lights
        from avp_blender_plugin.vertex_export import _export
        plan = plan_lights(bpy.context.scene, self.text)
        data = _export(bpy.context.scene, self.text, plan)[0]   # raises if the whole export is refused
        return load_rif_auto(data), plan.skipped + plan.warnings

    def move_two(self, obj):
        obj.data.vertices[0].co.z += 100 * self.unit
        obj.data.vertices[1].co.z += 100 * self.unit
        obj.data.update()

    def test_3_a_morph_door_with_two_points_moved_still_exports_its_first_pose(self):
        door = self.morph_door()
        self.move_two(door)
        saved, words = self.exported_words()   # on 0c7de98 the whole writer refused it, and the whole export with it
        shape_offset = door["avp_blender_plugin_shape_chunk_offset"]
        before = [n for n in self.tree.children if n.offset == shape_offset][0]
        after = read_tree(saved).children[[n.offset for n in self.tree.children].index(shape_offset)]
        self.assertNotEqual(rebuild_tree(saved, after), rebuild_tree(self.raw, before), f"{door.name}'s first pose is written ({words})")

    def test_4_a_door_previewing_a_pose_is_skipped_by_name(self):
        door = self.morph_door()
        door["avp_blender_plugin_morph_preview"] = 1   # as the door panel's preview leaves it: its mesh shows a stored pose
        self.move_two(door)
        _, words = self.exported_words()
        self.assertTrue(any(door.name in w and "previewed or played" in w for w in words), words)

    def test_5_a_placed_object_with_two_points_moved_is_skipped_by_name(self):
        nodes, objects = self.nodes_and_objects()
        placed = next(o for o in objects if classify(nodes[o["avp_blender_plugin_object_chunk_offset"]], self.raw) != "module"
                      and not any(c.identifier == b"MODULEDT" for c in walk_tree(nodes[o["avp_blender_plugin_object_chunk_offset"]]))
                      and len(o.data.vertices) >= 3 and not (o.animation_data and o.animation_data.action))
        self.move_two(placed)
        _, words = self.exported_words()
        self.assertTrue(any(placed.name in w and "not supported" in w for w in words), words)

    # VASQUEZ'S MUST on ee849fa (30a9507): the branch for 2+ moved points came AFTER the module's own in-place writes (a texture pick's and a
    # UV move's bytes, written into the result), so a module the whole writer refused was saved half edited while the words said "kept as it
    # was", and one it took had the rebuilt shape laid over those writes. A module that goes whole is written by the whole writer alone

    def top_chunk(self, data, offset):
        """The saved level's top chunk that stands where the source's top chunk at <offset> stood, as bytes."""
        index = [n.offset for n in self.tree.children].index(offset)
        return rebuild_tree(data, read_tree(data).children[index])

    def test_6_a_uv_move_two_points_and_a_changed_modifier_keep_the_module_as_it_was(self):
        for corner in self.obj.data.uv_layers[0].data:   # a UV move: every corner shifted alike, so corners that share a UV list move together
            corner.uv = (corner.uv[0] + 0.25, corner.uv[1])
        self.move([0, 1])
        self.obj.modifiers.new("Bevel", 'BEVEL')         # the whole writer refuses a changed modifier ("apply or remove them first")
        saved, words = self.exported_words()
        self.assertTrue(any(self.obj.name in w and "kept as it was" in w for w in words), words)
        for offset, what in ((self.object_offset, "object"), (self.shape_offset, "shape")):
            self.assertEqual(self.top_chunk(saved, offset), rebuild_tree(self.raw, next(n for n in self.tree.children if n.offset == offset)),
                             f"{self.obj.name}'s {what} is saved as it was: nothing of the UV move or the points ({words})")

    def test_7_a_texture_pick_and_two_points_are_both_in_the_saved_shape(self):
        from avp_blender_plugin import texture_picker
        from avp_blender_plugin.geometry import extract_polygons

        def polygons_of(data, shape):
            node = next(n for n in shape.children if n.identifier == b"SHPPOLYS")
            return extract_polygons(data[node.offset + 12:node.offset + node.size])

        shape = next(n for n in self.tree.children if n.offset == self.shape_offset)
        polygons = polygons_of(self.raw, shape)
        mapping = self.saved_of(self.obj)["uv_mapping"]
        # a face whose source polygon is textured, and one of the level's textures that no polygon of this shape names
        face = next(p for p in self.obj.data.polygons if polygons[mapping[p.loop_start * 5]]["engine_type"] in texture_picker.TEXTURED_TYPES)
        named = {p["poly_colour"] & 0x7fff for p in polygons}
        bitmap = next(b for b in sorted(texture_picker.catalogue(self.text)["images"]) if b not in named)
        for p in self.obj.data.polygons:
            p.select = p.index == face.index
        self.obj.select_set(True)
        bpy.context.view_layer.objects.active = self.obj
        self.assertEqual(texture_picker.assign_texture(bpy.context, bitmap), 1, "the pick takes the one selected face")
        self.move([0, 1])
        edited = sorted(tuple(round(c / self.unit) for c in (self.obj.matrix_world @ v.co)) for v in self.obj.data.vertices)
        output = PROOF / "pick-and-two.rif"
        self.assertEqual(bpy.ops.export_scene.avp_blender_plugin(filepath=str(output), source_text=self.text.name), {'FINISHED'})
        saved = load_rif_auto(output.read_bytes())
        shape_after = read_tree(saved).children[[n.offset for n in self.tree.children].index(self.shape_offset)]
        drawn = {p["poly_colour"] & 0x7fff for p in polygons_of(saved, shape_after) if p["engine_type"] in texture_picker.TEXTURED_TYPES}
        self.assertIn(bitmap, drawn, f"the saved shape draws the picked texture {bitmap}")
        text = import_level(output)
        again = next(o for o in bpy.context.scene.objects if o.get("avp_blender_plugin_source_text") == text.name
                     and o.type == 'MESH' and o.get("avp_blender_plugin_tag") == self.tag)
        points = sorted(tuple(round(c / self.unit) for c in (again.matrix_world @ v.co)) for v in again.data.vertices)
        self.assertEqual(len(points), len(edited))
        worst = max(max(abs(p - q) for p, q in zip(x, y)) for x, y in zip(points, edited))
        self.assertLessEqual(worst, 1, f"and every point where it was moved, within a game unit (worst {worst})")
        print(f"PICK AND TWO: {self.obj.name}: texture {bitmap} drawn, points within {worst} unit(s)", flush=True)


if __name__ == "__main__":
    result = unittest.main(argv=["test_moved_points_export"], exit=False).result
    print(f"MOVED POINTS EXPORT: {result.testsRun} tests, {len(result.failures)} failures, {len(result.errors)} errors", flush=True)
    sys.exit(0 if result.wasSuccessful() else 1)
