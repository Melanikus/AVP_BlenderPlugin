# SPDX-License-Identifier: GPL-3.0-or-later
"""Scene proof: a level from zero in OUR plugin's UI, the Blender side of "hello" (Frost, 2026-11-28, P3 of Drake's design,
AvP-docs/director/design-drake-blendavp-scratch-export.md).

It checks, in a background Blender with only this add-on (scratch/ui.py):
  - the "AvP: New level" section and Add > AvP are there, and nothing registered keeps an upstream (AdiJager's) name;
  - Place Room makes a 10 x 8 x 4 m box you stand inside: 8 corners, 6 faces, every face turned inward, its floor at the cursor's
    height, a UV map, and three slots, Floor (the one face looking up), Walls (four) and Ceiling (the one looking down);
  - the room's size is held to 0.5..200 m whatever is asked;
  - one single-player start and one Global Generator Data a level (a second is refused), and any number of multiplayer starts;
  - Validate Level and Export From Scratch can't be run yet (they wait on the ported writer);
  - with the game's data: Load Game Textures lists the game's level textures from its packs, read in memory; a texture set on the
    Floor slot gives the material an image node with that texture and names it in RIM_PATH (what AdiJager's writer reads), and a
    name the packs didn't offer is refused; and while the textures are read and set, no file is opened to write and no folder is
    made (NoWrites, which a control shows does see a write).

Run headlessly with -- <game data folder> (only read; this proof writes nothing anywhere but its own proof folder, which it prints):
  blender -b --factory-startup --python-exit-code 1 --python tests/test_scratch_new_level.py -- <game data>
"""

import importlib.util
import os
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
PROOF = proof_folder("scratch-new-level")
WORK = Path(globals().get("addon_folder", Path(__file__).resolve().parents[1]))
spec = importlib.util.spec_from_file_location("avp_blender_plugin", WORK / "__init__.py",
                                            submodule_search_locations=[str(WORK)])
addon = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = addon
spec.loader.exec_module(addon)
addon.register()

from avp_blender_plugin.scratch import ui

UPSTREAM = ("export_scene.rif", "object.rif_", "rif.", "RIF_")


class NoWrites:
    """While it's on, every file Python opens to write, and every folder it makes, is recorded (and still done): the texture
    steps must do neither. (A check on the game folder's files would be fooled by its owner saving a map meanwhile.)"""

    def __enter__(self):
        import builtins
        self.writes = []
        self._open, self._makedirs, self._mkdir = builtins.open, os.makedirs, os.mkdir

        def watched_open(file, mode="r", *rest, **named):
            if any(letter in mode for letter in "wax+"):
                self.writes.append(("open", str(file), mode))
            return self._open(file, mode, *rest, **named)

        def watched_makedirs(name, *rest, **named):
            self.writes.append(("makedirs", str(name), ""))
            return self._makedirs(name, *rest, **named)

        def watched_mkdir(name, *rest, **named):
            self.writes.append(("mkdir", str(name), ""))
            return self._mkdir(name, *rest, **named)

        builtins.open, os.makedirs, os.mkdir = watched_open, watched_makedirs, watched_mkdir
        return self

    def __exit__(self, *exc):
        import builtins
        builtins.open, os.makedirs, os.mkdir = self._open, self._makedirs, self._mkdir
        return False


def kind(name):
    return [obj for obj in bpy.context.scene.objects if obj.get(ui.KIND) == name]


class NewLevelProof(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        bpy.context.scene.cursor.location = (2.0, 3.0, 1.0)

    def test_1_the_ui_is_ours(self):
        names = [c.bl_idname for c in ui.classes if hasattr(c, "bl_idname")]
        self.assertEqual(len(names), len(set(names)))
        for c in ui.classes:
            self.assertTrue(c.__name__.startswith("AVP_SCRATCH_"), c.__name__)
            idname = getattr(c, "bl_idname", "")
            self.assertFalse(idname.startswith(UPSTREAM), idname)
        for op in (ui.AVP_SCRATCH_OT_place_room, ui.AVP_SCRATCH_OT_player_start, ui.AVP_SCRATCH_OT_mp_start,
                   ui.AVP_SCRATCH_OT_global_generator, ui.AVP_SCRATCH_OT_validate, ui.AVP_SCRATCH_OT_export):
            self.assertTrue(op.bl_idname.startswith("avp_blender_plugin.scratch_"), op.bl_idname)
        self.assertEqual(ui.AVP_SCRATCH_PT_new_level.bl_category, "AvP")
        self.assertEqual(ui.AVP_SCRATCH_PT_new_level.bl_region_type, 'UI')
        self.assertTrue(hasattr(bpy.types, "AVP_SCRATCH_PT_new_level") and hasattr(bpy.types, "AVP_SCRATCH_MT_add"))
        self.assertIn(ui._add_menu, bpy.types.VIEW3D_MT_add._dyn_ui_initialize())

    def test_2_place_room(self):
        self.assertEqual(bpy.ops.avp_blender_plugin.scratch_place_room(), {'FINISHED'})
        room = bpy.context.active_object
        self.assertEqual(room.get(ui.KIND), ui.ROOM)
        mesh = room.data
        self.assertEqual((len(mesh.vertices), len(mesh.polygons)), (8, 6))
        xs = sorted({round(v.co.x, 4) for v in mesh.vertices})
        ys = sorted({round(v.co.y, 4) for v in mesh.vertices})
        zs = sorted({round(v.co.z, 4) for v in mesh.vertices})
        self.assertEqual((xs, ys, zs), ([-5.0, 5.0], [-4.0, 4.0], [0.0, 4.0]))
        self.assertEqual(tuple(round(c, 4) for c in room.location), (2.0, 3.0, 1.0))
        self.assertEqual([m.name for m in mesh.materials], ["Room Floor", "Room Walls", "Room Ceiling"])
        self.assertIn("UVMap", mesh.uv_layers)
        by_slot = {0: [], 1: [], 2: []}
        for face in mesh.polygons:
            by_slot[face.material_index].append(face)
            # inward: the face's normal points from its centre toward the room's middle
            to_middle = (0.0 - face.center.x, 0.0 - face.center.y, 2.0 - face.center.z)
            self.assertGreater(sum(a * b for a, b in zip(face.normal, to_middle)), 0.0, f"face {face.index} faces outward")
        self.assertEqual([len(by_slot[i]) for i in range(3)], [1, 4, 1])
        self.assertAlmostEqual(by_slot[0][0].center.z, 0.0)
        self.assertAlmostEqual(by_slot[2][0].center.z, 4.0)

    def test_3_room_size_is_bounded(self):
        bpy.ops.avp_blender_plugin.scratch_place_room(width=1000.0, depth=0.01, height=3.0)
        mesh = bpy.context.active_object.data
        xs = sorted({round(v.co.x, 4) for v in mesh.vertices})
        ys = sorted({round(v.co.y, 4) for v in mesh.vertices})
        self.assertEqual((xs, ys), ([-100.0, 100.0], [-0.25, 0.25]))

    def refused(self, call, words, **settings):
        """A refusal: the operator reports an error, which bpy.ops raises from a script, with the operator's own words."""
        with self.assertRaises(RuntimeError) as caught:
            call(**settings)
        self.assertIn(words, str(caught.exception))

    def test_4_one_start_one_generator_many_mp_starts(self):
        self.assertEqual(bpy.ops.avp_blender_plugin.scratch_player_start(), {'FINISHED'})
        self.refused(bpy.ops.avp_blender_plugin.scratch_player_start, "one single-player start")
        self.assertEqual(bpy.ops.avp_blender_plugin.scratch_global_generator(), {'FINISHED'})
        self.refused(bpy.ops.avp_blender_plugin.scratch_global_generator, "one Global Generator Data")
        for _ in range(3):
            self.assertEqual(bpy.ops.avp_blender_plugin.scratch_mp_start(), {'FINISHED'})
        self.assertEqual([len(kind(k)) for k in (ui.PLAYER_START, ui.GENERATOR, ui.MP_START)], [1, 1, 3])
        self.assertTrue(all(obj.type == 'EMPTY' for obj in kind(ui.MP_START) + kind(ui.PLAYER_START)))

    def test_5_validate_and_export_wait_on_the_writer(self):
        self.assertFalse(bpy.ops.avp_blender_plugin.scratch_validate.poll())
        self.assertFalse(bpy.ops.avp_blender_plugin.scratch_export.poll())

    def test_6_game_textures_in_memory(self):
        settings = bpy.context.scene.avp_scratch
        settings.game_data = str(DATA)
        with NoWrites() as watch:
            self.assertEqual(bpy.ops.avp_blender_plugin.scratch_load_textures(), {'FINISHED'})
        self.assertEqual(watch.writes, [], "Load Game Textures wrote or made something")
        names = [item.name for item in settings.textures]
        self.assertTrue(100 < len(names) <= ui.MAX_TEXTURE_NAMES, len(names))
        self.assertTrue(all(name.replace("\\", "/").lower().startswith(("graphics/envrnmts/", "graphics/mission pack/envrnmts/"))
                            for name in names))
        bpy.ops.avp_blender_plugin.scratch_place_room()
        room = bpy.context.active_object
        floor = next(name for name in names if "floor" in name.lower())
        settings.floor = floor
        with NoWrites() as watch:
            self.assertEqual(bpy.ops.avp_blender_plugin.scratch_set_texture(slot='FLOOR'), {'FINISHED'})
        self.assertEqual(watch.writes, [], "setting a texture wrote or made something")
        material = room.data.materials[0]
        self.assertEqual(material.get(ui.RIM_PATH), floor)
        images = [node.image for node in material.node_tree.nodes if node.type == 'TEX_IMAGE' and node.image is not None]
        self.assertEqual(len(images), 1)
        self.assertTrue(images[0].size[0] > 0 and images[0].size[1] > 0)
        self.assertIsNotNone(images[0].packed_file)
        # a name the packs didn't offer is never looked up
        settings.walls = "graphics\\Envrnmts\\Nowhere\\not a texture.RIM"
        self.refused(bpy.ops.avp_blender_plugin.scratch_set_texture, "Choose a texture from the list", slot='WALLS')
        self.assertNotIn(ui.RIM_PATH, room.data.materials[1])

    def test_7_the_write_watch_sees_a_write(self):
        # the positive control: NoWrites does see a file opened to write (here, one in this proof's own folder)
        with NoWrites() as watch:
            with open(PROOF / "control.txt", "w", encoding="ascii") as handle:
                handle.write("x")
        self.assertEqual([kind for kind, _, _ in watch.writes], ["open"])


if __name__ == "__main__":
    result = unittest.main(argv=["test_scratch_new_level"], exit=False).result
    print(f"SCRATCH NEW LEVEL: {result.testsRun} tests, {len(result.failures)} failures, {len(result.errors)} errors", flush=True)
    sys.exit(0 if result.wasSuccessful() else 1)
