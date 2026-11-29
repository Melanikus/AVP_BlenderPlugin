# SPDX-License-Identifier: GPL-3.0-or-later
"""Scene proof: milestone 2's new-level UI, the pieces "testbase" is built from (Frost, 2026-11-28, M2-2 and M2-3 of Dietrich's
design, the team notes: director/design-dietrich-blendavp-m2.md).

It checks, in a background Blender with only this add-on, through our operators only:
  - Place Room with doorways in the walls chosen: each doorway a hole (the shape itself is checked in tests/test_scratch_geometry.py),
    and a doorway that doesn't fit refused in words;
  - Place Corridor: open at both ends;
  - Place Door: the solid slab, its leaf a child made from a copy of the same mesh (the same corners, the same count), raised by the
    door's height, sharing the slab's material; and his door's settings on it once they are registered (the port of his
    register_placeables() lines, Drake's M2-1): rif_module_door on, and SHUT and UNLOCKED, opening on approach (the owner's ruling,
    11-28 16:4x; his Add > AvP > Door makes it open, and his Locked defaults to on);
  - testbase's row, as Dietrich's design lays it out (a_room, b_corridor, c_room, d_door, e_room along x): each module meets the next
    face to face over a region two axes wide (y 3..5, z 0..3), which is what his writer's AI links need (modules.neighbours).

Run headlessly with -- <game data folder> (only read; nothing is written but this proof's own folder):
  blender -b --factory-startup --python-exit-code 1 --python tests/test_scratch_modules.py -- <game data>
"""

import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
args = sys.argv[sys.argv.index("--") + 1:]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _proof_folder import no_typed_proof_folder, proof_folder
no_typed_proof_folder(args, "-- <game-data-folder>")
DATA = Path(args[0])
PROOF = proof_folder("scratch-modules")
WORK = Path(globals().get("addon_folder", Path(__file__).resolve().parents[1]))
spec = importlib.util.spec_from_file_location("avp_blender_plugin", WORK / "__init__.py",
                                            submodule_search_locations=[str(WORK)])
addon = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = addon
spec.loader.exec_module(addon)
addon.register()

from avp_blender_plugin.scratch import ui


def world_box(obj):
    corners = [obj.matrix_world @ Vector(v.co) for v in obj.data.vertices]
    return (tuple(min(c[k] for c in corners) for k in range(3)), tuple(max(c[k] for c in corners) for k in range(3)))


def clear():
    for obj in list(bpy.context.scene.objects):
        bpy.data.objects.remove(obj)


def place(op, at, **settings):
    bpy.context.scene.cursor.location = at
    assert op(**settings) == {'FINISHED'}
    return bpy.context.active_object


class ModulesProof(unittest.TestCase):
    def refused(self, call, words, **settings):
        with self.assertRaises(RuntimeError) as caught:
            call(**settings)
        self.assertIn(words, str(caught.exception))

    def test_1_a_room_with_doorways(self):
        clear()
        room = place(bpy.ops.avp_blender_plugin.scratch_place_room, (0, 0, 0), doorways={'PX', 'NX'})
        self.assertEqual(room.get(ui.KIND), ui.ROOM)
        self.assertEqual(room.rif_object_type, 'MODULE')
        self.assertEqual([m.name for m in room.data.materials], ["Room Floor", "Room Walls", "Room Ceiling"])
        # no wall face covers either doorway (x = +-5, y -1..1, z 0..3)
        for face in room.data.polygons:
            c = face.center
            if abs(abs(c.x) - 5) < 1e-6:
                self.assertFalse(-1 < c.y < 1 and 0 < c.z < 3, "a face covers a doorway")
        self.assertTrue(all(len(face.vertices) == 4 for face in room.data.polygons))
        self.refused(bpy.ops.avp_blender_plugin.scratch_place_room, "doesn't fit", doorways={'PY'}, doorway_width=10.0)

    def test_2_a_corridor_open_at_both_ends(self):
        clear()
        corridor = place(bpy.ops.avp_blender_plugin.scratch_place_corridor, (0, 0, 0), length=6.0, width=2.0, height=3.0, along='X')
        self.assertEqual(corridor.get(ui.KIND), ui.CORRIDOR)
        self.assertEqual(corridor.rif_object_type, 'MODULE')
        self.assertEqual(len(corridor.data.polygons), 4, "floor, ceiling, two sides; no ends")
        for face in corridor.data.polygons:
            self.assertLess(abs(face.center.x), 3 - 1e-6)

    def test_3_a_door_and_its_leaf(self):
        clear()
        door = place(bpy.ops.avp_blender_plugin.scratch_place_door, (0, 0, 0), thickness=2.0, width=2.0, height=3.0, along='X')
        self.assertEqual(door.get(ui.KIND), ui.DOOR)
        leaves = [child for child in door.children if child.type == 'MESH']
        self.assertEqual(len(leaves), 1)
        leaf = leaves[0]
        self.assertEqual(leaf.get(ui.KIND), ui.DOOR_LEAF)
        self.assertIsNot(leaf.data, door.data, "the leaf has its own copy of the mesh")
        self.assertEqual(len(leaf.data.vertices), len(door.data.vertices), "his morph needs the same count (builder.py :985)")
        self.assertEqual([tuple(v.co) for v in leaf.data.vertices], [tuple(v.co) for v in door.data.vertices])
        self.assertEqual(tuple(round(c, 6) for c in (leaf.matrix_world.translation - door.matrix_world.translation)), (0.0, 0.0, 3.0))
        self.assertIs(leaf.data.materials[0], door.data.materials[0], "slab and leaf share the door's material")
        # the slab looks outward: each face's normal points away from the slab's middle (z 1.5)
        for face in door.data.polygons:
            away = face.center - Vector((0, 0, 1.5))
            self.assertGreater(face.normal.dot(away), 0)
        if ui.door_settings_ready():
            self.assertTrue(door.rif_module_door)
            # the owner's ruling (11-28 16:4x): it starts SHUT and UNLOCKED, so it opens when someone walks up to it
            self.assertFalse(door.rif_module_door_open, "a placed door starts shut")
            self.assertFalse(door.rif_module_door_locked, "and unlocked (a locked door ignores Opens on approach)")
            self.assertTrue(door.rif_module_door_proximity, "and opens on approach")
        else:
            self.assertFalse(hasattr(door, "rif_module_door"))
        print(f"DOOR SETTINGS READY: {ui.door_settings_ready()}", flush=True)

    def test_4_testbase_modules_meet_face_to_face(self):
        clear()
        a = place(bpy.ops.avp_blender_plugin.scratch_place_room, (5, 4, 0), doorways={'PX'})
        b = place(bpy.ops.avp_blender_plugin.scratch_place_corridor, (13, 4, 0), length=6.0, width=2.0, height=3.0, along='X')
        c = place(bpy.ops.avp_blender_plugin.scratch_place_room, (21, 4, 0), doorways={'PX', 'NX'})
        d = place(bpy.ops.avp_blender_plugin.scratch_place_door, (27, 4, 0), thickness=2.0, width=2.0, height=3.0, along='X')
        e = place(bpy.ops.avp_blender_plugin.scratch_place_room, (33, 4, 0), doorways={'NX'})
        row = [a, b, c, d, e]
        boxes = [world_box(obj) for obj in row]
        expected = [((0, 0, 0), (10, 8, 4)), ((10, 3, 0), (16, 5, 3)), ((16, 0, 0), (26, 8, 4)), ((26, 3, 0), (28, 5, 3)),
                    ((28, 0, 0), (38, 8, 4))]
        for box, want in zip(boxes, expected):
            self.assertEqual(tuple(tuple(round(v, 6) for v in corner) for corner in box), want)
        for left, right in zip(boxes, boxes[1:]):
            self.assertAlmostEqual(left[1][0], right[0][0], msg="they meet at one x")
            shared = [(max(left[0][k], right[0][k]), min(left[1][k], right[1][k])) for k in (1, 2)]
            self.assertEqual([tuple(round(v, 6) for v in s) for s in shared], [(3, 5), (0, 3)], "over y 3..5, z 0..3")
        # and each doorway lines up with what it meets: the room's hole is exactly the corridor's (or door's) end
        for room_obj, x in ((a, 10), (c, 16), (c, 26), (e, 28)):
            for face in room_obj.data.polygons:
                centre = room_obj.matrix_world @ face.center
                if abs(centre.x - x) < 1e-6:
                    self.assertFalse(3 < centre.y < 5 and 0 < centre.z < 3, f"{room_obj.name}'s wall covers the way at x {x}")


    def test_5_an_alien_generator(self):
        """M2-6 (a), Frost's design director/design-frost-m2-6.md: his type-0 "NPC Generator" (KIND_WEIGHTED) with no weights, so the
        game makes GLOGENDC's default creature, aliens (object_setup.cpp:3262-3335 at avpx_main 0a57a97d); NOT his "Alien Drone", a
        type-1 creature placed once at load. Any number of them; exported as an AVPGENER with its extended settings (GENEXSET)."""
        from avp_blender_plugin.scratch.blender import placeables as his
        from avp_blender_plugin.raw_rif import read_tree, walk_tree

        clear()
        place(bpy.ops.avp_blender_plugin.scratch_place_room, (0, 0, 0))
        place(bpy.ops.avp_blender_plugin.scratch_player_start, (0, 0, 0.5))
        place(bpy.ops.avp_blender_plugin.scratch_global_generator, (1, 1, 0.5))
        generators = [place(bpy.ops.avp_blender_plugin.scratch_alien_generator, (2, 2, 0.5)),
                      place(bpy.ops.avp_blender_plugin.scratch_alien_generator, (-2, 2, 0.5))]
        for obj in generators:
            self.assertEqual(obj.get(ui.KIND), ui.ALIEN_GENERATOR)
            self.assertEqual(obj.get(his.PLACEABLE_PROP), his.KIND_WEIGHTED)
            self.assertEqual(obj.rif_placeable.kind, his.KIND_WEIGHTED)
            self.assertEqual(obj.rif_placeable.npc_type, "0", "type 0: a generator, not a creature")
            weights = [getattr(obj.rif_placeable, name) for name in dir(obj.rif_placeable) if name.startswith("mix_")]
            self.assertTrue(weights and all(w == 0 for w in weights), "no weights: the level's default creature")
            self.assertFalse(obj.rif_placeable.inactive)
        if bpy.context.scene.world is None:
            bpy.context.scene.world = bpy.data.worlds.new("World")
        self.assertEqual(bpy.ops.avp_blender_plugin.scratch_export(filepath=str(PROOF / "generators.rif")), {'FINISHED'})
        raw = (PROOF / "generators.rif").read_bytes()
        ids = [node.identifier for node in walk_tree(read_tree(raw))]
        self.assertGreaterEqual(raw.count(b"AVPGENER"), 2, "both generators (no multiplayer start in this level)")
        self.assertGreaterEqual(raw.count(b"GENEXSET"), 2, "each with its extended settings, its weights all zero")
        self.assertIn(b"GLOGENDC", raw)
        self.assertEqual(ids[0], b"REBINFF2")

    def test_6_a_blend_saved_with_the_old_key(self):
        """The release fix of 1.0.0-alpha.6 (Bishop's ruling on Dietrich's MUST 2, 2026-11-29): the key that says what a placed object is
        was "avp_scratch_kind", which the gate's identity case refuses (every key we write starts with avp_blender_plugin_); it is now
        ui.KIND. A .blend saved with a test build has the old key only: saved and opened again here, its pieces are still known (the
        texture slots, the door's leaf, the one-a-level markers), the old key is never rewritten, and what is placed now gets the new key."""
        clear()
        room = place(bpy.ops.avp_blender_plugin.scratch_place_room, (0, 0, 0))
        door = place(bpy.ops.avp_blender_plugin.scratch_place_door, (20, 0, 0), thickness=2.0, width=2.0, height=3.0, along='X')
        leaf = next(child for child in door.children if child.type == 'MESH')
        start = place(bpy.ops.avp_blender_plugin.scratch_player_start, (0, 0, 0.5))
        placed = (room, door, leaf, start)
        for obj in placed:
            self.assertIn(ui.KIND, obj.keys())
            self.assertNotIn(ui.OLD_KIND, obj.keys(), "nothing writes the old key")
        # what a test build wrote: the same kinds under the old key alone, saved to a .blend and opened again
        names = [obj.name for obj in placed]
        for obj in placed:
            obj[ui.OLD_KIND] = obj[ui.KIND]
            del obj[ui.KIND]
        saved = PROOF / "old-key.blend"
        self.assertEqual(bpy.ops.wm.save_as_mainfile(filepath=str(saved)), {'FINISHED'})
        self.assertEqual(bpy.ops.wm.open_mainfile(filepath=str(saved)), {'FINISHED'})
        room, door, leaf, start = (bpy.data.objects[name] for name in names)
        self.assertEqual([ui.kind_of(obj) for obj in (room, door, leaf, start)], [ui.ROOM, ui.DOOR, ui.DOOR_LEAF, ui.PLAYER_START])
        # the room's texture slots: Set is offered on it
        bpy.context.view_layer.objects.active = room
        self.assertTrue(bpy.ops.avp_blender_plugin.scratch_set_texture.poll())
        # one single-player start a level: the old start is counted, so a second is refused
        self.refused(bpy.ops.avp_blender_plugin.scratch_player_start, "has it already")
        # the panel, with the leaf chosen, shows its door's textures and settings
        layout = Mock()
        layout.box.return_value = layout
        layout.row.return_value = layout
        layout.column.return_value = layout
        ui.AVP_SCRATCH_PT_new_level.draw(SimpleNamespace(layout=layout),
                                         SimpleNamespace(scene=bpy.context.scene, active_object=leaf))
        labels = [call.kwargs.get("text") for call in layout.label.call_args_list]
        self.assertIn(f"{door.name}'s textures", labels)
        self.assertIn(f"{door.name}, the door", labels)
        # read, never rewritten: the saved objects keep the old key alone
        for obj in (room, door, leaf, start):
            self.assertNotIn(ui.KIND, obj.keys())
        # a value that isn't a word (anyone can type a property into a .blend) is no kind at all: nothing is offered for it, nothing raises
        for typed in (7, {"kind": ui.ROOM}, [1, 2]):
            room[ui.OLD_KIND] = typed
            self.assertIsNone(ui.kind_of(room))
            self.assertFalse(bpy.ops.avp_blender_plugin.scratch_set_texture.poll())
        # and what is placed now gets the new key alone
        corridor = place(bpy.ops.avp_blender_plugin.scratch_place_corridor, (40, 0, 0), length=6.0, width=2.0, height=3.0, along='X')
        self.assertEqual(corridor.get(ui.KIND), ui.CORRIDOR)
        self.assertNotIn(ui.OLD_KIND, corridor.keys())


if __name__ == "__main__":
    result = unittest.main(argv=["test_scratch_modules"], exit=False).result
    print(f"SCRATCH MODULES: {result.testsRun} tests, {len(result.failures)} failures, {len(result.errors)} errors", flush=True)
    sys.exit(0 if result.wasSuccessful() else 1)
