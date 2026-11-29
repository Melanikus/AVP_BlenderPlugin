# SPDX-License-Identifier: GPL-3.0-or-later
"""Focused Blender proof: A MODULE WITH SEVERAL POINTS MOVED, AND NONE ADDED OR TAKEN AWAY, EXPORTS (Frost, 2026-11-29; the owner's
Stranded_base3a, saved 11-28 23:46 with 2 points moved: Export refused it, "This testable case exports exactly one moved vertex").

Points moved with the counts unchanged used to take the vertex path, which writes exactly one moved point. Now more than one goes to the
whole-shape writer (whole_shape.needs_rebuild), as a reshaped module does. On a private import of Genshd1, on one plain module:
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
        whole = needs_rebuild(self.obj, self.saved_of(self.obj))   # read before Export, which makes what it wrote the new baseline
        edited = sorted(tuple(round(c / self.unit) for c in (self.obj.matrix_world @ v.co)) for v in self.obj.data.vertices)
        output = PROOF / "moved-two.rif"
        try:
            result = bpy.ops.export_scene.avp_blender_plugin(filepath=str(output), source_text=self.text.name)
        except RuntimeError as refused:
            self.fail(f"Export refused two moved points: {refused}")
        self.assertEqual(result, {'FINISHED'})
        self.assertTrue(whole, "two points moved: the whole-shape writer takes it")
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


if __name__ == "__main__":
    result = unittest.main(argv=["test_moved_points_export"], exit=False).result
    print(f"MOVED POINTS EXPORT: {result.testsRun} tests, {len(result.failures)} failures, {len(result.errors)} errors", flush=True)
    sys.exit(0 if result.wasSuccessful() else 1)
