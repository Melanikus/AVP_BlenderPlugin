# SPDX-License-Identifier: GPL-3.0-or-later
"""Focused Blender proof on THE OWNER'S OWN CASE (Dietrich 2026-11-29): HIS DOOR'S CLOSED POSE EXPORTS WITH BLENDER'S COPIES OF ITS TEXTURES
(the owner: "so this is the underlying dupe texture bug and the door is fine ... we need to dedupe textures"; "I would like the focus on
getting my latest blend BaseHub/BaseHub_MORPH fixed and my dupe textures causing it"), on his AVPStranded .blend of 11-29 06:00.

His BaseHub (a door) has a copy, BaseHub_MORPH, made as INSTALL.md says a door's closed pose is made: its points, some of them moved, its
faces and edges as the door's. Export skipped it: "has changed faces, edges or materials". Nothing about its faces had changed: the copy
holds Blender's own copies of the door's two materials ("..._dropshipbay01t.003", "..._hex_ceiling.003", their pictures copies too, the
same game textures), as Ctrl+C / Ctrl+V makes them (measured in Blender 5.2: Shift+D shares the door's materials). A second pose is only
its points: the game shows every pose with the door's own faces and textures (chunk_load.cpp copies the first pose's items and textures to
every pose). So the pose check now refuses only changed faces or edges, and says so, in a warning, when a pose's textures are really not
the door's (material_copies.py counts Blender's copy of a material, with the same .rim and the same pixels, as that material). On a COPY:
  1. his BaseHub_MORPH as he saved it: Export takes it, with no skip and no warning: BaseHub's second pose, one SHPMORPH (none before),
     the points he moved, each by the distance he moved it (within a game unit);
  2. the copy given a really different game texture: its points are still exported, and a warning says it shows the door's textures;
  3. the copy with a face taken away (the positive control): refused, in words that say faces or edges, and no second pose written;
  4. as a user does: File > Export > the RIF operator writes the level, reports no skipped edit, and the saved file has the pose;
  5. and its last line says so: "BaseHub's closed pose written from BaseHub_MORPH", never "no exportable changes".
RED on fa1fc94: 1, 2, 4 and 5 (the copy skipped: "has changed faces, edges or materials"), 3 (those words, not "faces or edges").

Run headlessly on a COPY of his file, scripts off (-Y), with the add-on loaded from this tree; it takes no path, and writes only into its
own new folder, printed as PROOF FOLDER <path> (tests/_proof_folder.py):
  blender -b <a COPY of his AVPStranded-0600-70b0c146.blend> -Y --python-exit-code 1 --python tests/test_his_stranded_textures.py
"""

import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import bmesh
import bpy

sys.dont_write_bytecode = True
if "--" in sys.argv:
    raise SystemExit("this proof takes no path: it reads the opened .blend (a COPY of his), and writes only into its own folder")
if not bpy.data.filepath:
    raise SystemExit("open a COPY of his AVPStranded .blend: blender -b <copy.blend> -Y --python tests/test_his_stranded_textures.py")
sys.path.insert(0, str(Path(__file__).resolve().parent))   # tests/: the proof folder helper
from _proof_folder import proof_folder
PROOF = proof_folder("his-stranded-textures")   # its own folder, printed: nothing typed is ever written to
WORK = Path(globals().get("addon_folder", Path(__file__).resolve().parents[1]))
spec = importlib.util.spec_from_file_location("avp_blender_plugin", WORK / "__init__.py", submodule_search_locations=[str(WORK)])
addon = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = addon
spec.loader.exec_module(addon)
addon.register()

from avp_blender_plugin import door_morph, vertex_export
from avp_blender_plugin.light_export import plan_lights
from avp_blender_plugin.materials import TEX_PATH_PROP
from avp_blender_plugin.raw_rif import read_tree, source_from_text
from avp_blender_plugin.rif_loader import load_rif_auto

DOOR, COPY = "BaseHub", "BaseHub_MORPH"


def shapes(tree):
    return [node for node in tree.children or () if node.identifier == b"REBSHAPE"]


class HisStrandedTextures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        cls.door, cls.copy = bpy.data.objects[DOOR], bpy.data.objects[COPY]
        cls.text = bpy.data.texts[cls.door["avp_blender_plugin_source_text"]]
        cls.raw, cls.tree, cls.record = source_from_text(cls.text)
        cls.shape_index = [node.offset for node in shapes(cls.tree)].index(cls.door["avp_blender_plugin_shape_chunk_offset"])
        cls.scale = cls.record["scale"]
        # what he saved, checked first: the copy on the door's placement, its materials other names for the door's game textures
        assert cls.copy["avp_blender_plugin_object_chunk_offset"] == cls.door["avp_blender_plugin_object_chunk_offset"]
        assert [m.name for m in cls.copy.data.materials] != [m.name for m in cls.door.data.materials]
        assert [m[TEX_PATH_PROP] for m in cls.copy.data.materials] == [m[TEX_PATH_PROP] for m in cls.door.data.materials]
        assert cls.raw.count(b"SHPMORPH") == 0, "BaseHub has no second pose stored in his level yet"
        cls.world_moves = [(cls.copy.matrix_world @ c.co - cls.door.matrix_world @ d.co).length
                           for c, d in zip(cls.copy.data.vertices, cls.door.data.vertices)]
        cls.moved = sum(1 for move in cls.world_moves if move > 1e-5)
        assert cls.moved > 0, "he moved some of the copy's points"
        print(f"HIS STRANDED TEXTURES: {COPY}'s materials {[m.name for m in cls.copy.data.materials]}; {cls.moved} of "
              f"{len(cls.world_moves)} points moved", flush=True)

    def setUp(self):
        self.mesh = self.copy.data
        self.made = []   # meshes a test made, removed after it (a mesh left over would still use materials)

    def tearDown(self):
        self.copy.data = self.mesh   # given back BEFORE a made mesh is removed: Blender deletes an object whose mesh is removed under it
        for mesh in self.made:
            bpy.data.meshes.remove(mesh)

    def fresh_mesh(self):
        """His copy given its own copy of its mesh to change, for one test."""
        self.copy.data = self.mesh.copy()
        self.made.append(self.copy.data)
        return self.copy.data

    def export(self):
        """The export's own plan and bytes, in memory (what File > Export writes): (bytes, skipped, warnings)."""
        plan = plan_lights(bpy.context.scene, self.text)
        data, _ = vertex_export._export(bpy.context.scene, self.text, plan)
        return bytes(data), list(dict.fromkeys(plan.skipped)), list(plan.warnings)

    def pose_of(self, data):
        shape = shapes(read_tree(data))[self.shape_index]
        poses = door_morph.stored_poses(data, shape)
        if not poses:
            return None
        self.assertEqual(len(poses), 1)
        return door_morph.points_of(data, next(iter(poses.values()))), door_morph.points_of(data, shape)

    def assert_his_pose(self, data):
        self.assertEqual(data.count(b"SHPMORPH"), 1, "one second pose written")
        pose, first = self.pose_of(data)
        self.assertEqual(first, door_morph.points_of(self.raw, shapes(self.tree)[self.shape_index]), "the door itself is unchanged")
        moved = [index for index, (a, b) in enumerate(zip(pose, first)) if a != b]
        self.assertEqual(len(moved), self.moved)
        for index in moved:
            game = sum((a - b) ** 2 for a, b in zip(pose[index], first[index])) ** 0.5 * self.scale
            self.assertAlmostEqual(game, self.world_moves[index], delta=self.scale, msg=f"point {index}")

    def run_export_operator(self, file_name):
        """File > Export > the RIF operator, as a user runs it: the lines it reported."""
        reports = []
        real_report = vertex_export._report
        with patch.object(vertex_export, "_report", side_effect=lambda op, level, message: (
                reports.append((level, message)), real_report(op, level, message))[1]):
            self.assertEqual(bpy.ops.export_scene.avp_blender_plugin(filepath=str(PROOF / file_name), source_text=self.text.name),
                             {'FINISHED'})
        print(f"HIS STRANDED TEXTURES: export said {[message for _, message in reports]}", flush=True)
        return [message for _, message in reports]

    def test_1_his_pose_as_he_saved_it(self):
        data, skipped, warnings = self.export()
        self.assertEqual([s for s in skipped if COPY in s], [])
        self.assertEqual([w for w in warnings if COPY in w], [])
        self.assert_his_pose(data)

    def test_2_another_texture_still_exports_with_a_warning(self):
        self.fresh_mesh()
        doors = {m.get(TEX_PATH_PROP) for m in self.door.data.materials}
        other = next(m for m in bpy.data.materials if m.get(TEX_PATH_PROP) and m.get(TEX_PATH_PROP) not in doors)
        self.copy.data.materials[0] = other
        data, skipped, warnings = self.export()
        self.assertEqual([s for s in skipped if COPY in s], [])
        said = [w for w in warnings if COPY in w]
        print(f"HIS STRANDED TEXTURES: another texture: {said}", flush=True)
        self.assertEqual(len(said), 1, warnings)
        self.assertIn("textures", said[0])
        self.assertIn(other.name, said[0])
        self.assert_his_pose(data)

    def test_3_a_face_taken_away_is_refused(self):
        mesh = bmesh.new()
        mesh.from_mesh(self.fresh_mesh())
        mesh.faces.ensure_lookup_table()
        bmesh.ops.delete(mesh, geom=[mesh.faces[0]], context='FACES_ONLY')
        mesh.to_mesh(self.copy.data)
        mesh.free()
        self.assertEqual(len(self.copy.data.vertices), len(self.mesh.vertices), "the points are all there")
        data, skipped, _ = self.export()
        said = [s for s in skipped if COPY in s]
        self.assertEqual(len(said), 1, skipped)
        self.assertIn("faces or edges", said[0])
        self.assertNotIn("materials", said[0])
        self.assertIsNone(self.pose_of(data), "no second pose written")

    def test_4_written_as_a_user_does(self):
        said = self.run_export_operator("Stranded.rif")
        self.assertEqual([message for message in said if "Skipped edits:" in message], [])
        self.assert_his_pose(load_rif_auto((PROOF / "Stranded.rif").read_bytes()))

    def test_5_the_report_says_the_pose_was_written(self):
        """Export's last line says what it wrote: the door's new closed pose, never "no exportable changes" (it said that on 11-29 for a
        new pose it HAD written: a new pose is no edited module, and the line only counted those)."""
        last = self.run_export_operator("Stranded-said.rif")[-1]
        self.assertNotIn("no exportable changes", last)
        self.assertIn(f"{DOOR}'s closed pose written from {COPY}", last)


if __name__ == "__main__":
    result = unittest.main(argv=["test_his_stranded_textures"], exit=False, verbosity=2).result
    print(f"HIS STRANDED TEXTURES: {result.testsRun} tests, {len(result.failures)} failures, {len(result.errors)} errors", flush=True)
    sys.exit(0 if result.wasSuccessful() else 1)
