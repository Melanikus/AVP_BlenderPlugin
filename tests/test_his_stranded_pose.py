# SPDX-License-Identifier: GPL-3.0-or-later
"""Focused Blender proof on THE OWNER'S OWN CASE (Dietrich 2026-11-29; the owner: "I'm doing exact copies of modules and just moving (not
deleting, not retexturing not nothing) on modules and they fail to export", and of his first name for the copy: "It didn't show me the
preview on blender after I exported and imported, did when I shortened the name"): his AVPStranded .blend as he saved it on 2026-11-29 04:14.

In it, BaseHub (the level's module "base", imported as "Stranded_base": a door, one AVPSTRAT of type 50, no second pose stored yet) has a
copy named BaseHub_MORPH, made as INSTALL.md says a door is made ("duplicate the module in place, rename the copy <module>_MORPH, move its
vertices"): its 120 points, 60 of them moved 1.6 m in Edit Mode. His first name for it was "Stranded_Base_MORPH", with a capital B, for a door
named "Stranded_base". The match was case-sensitive (door_morph.pose_name_matches), so that copy was no pose: the door panel showed none, and
Export stopped the whole level with "missing or duplicated preserved placement", so nothing was saved. On a COPY of his file:
  1. his first names, "Stranded_base" and "Stranded_Base_MORPH": the copy is the door's pose (the door panel finds it), and Export writes
     it: one SHPMORPH (none before), 60 of its 120 points moved, each by the distance he moved it (within a game unit). The copy is
     given the door's own materials here: his copies of them are another bug, tested on their own;
  2. the copy under a plain name (BaseHub.001, as Shift+D or Ctrl+V names it): Export stops, saying both names, that one of them is a
     copy, that Export can't add a module to a level, and how a door's second pose is named.
A copy named <something>_MORPH that pairs with no door is said so by name, with the closest door and why (the owner, 11-29: "let's make it
smart to tell you that"): Export skips it, saying so in its report (the rest of the level is still written), no second pose is written, and
the AvP Door Poses panel says the same, on the copy and on the door it names:
  3. a typo, "Stranded_bse_MORPH" for the door "Stranded_base": "no door is named Stranded_bse: did you mean Stranded_base?";
  4. a copy of another module (Stranded_grd5, as Shift+D makes one) named BaseHub_MORPH: "BaseHub is a door, but this copy isn't at its
     place: it is a copy of Stranded_grd5";
  5. a copy named for a placed object (Stranded_minigun0_MORPH): "Stranded_minigun0 is not a door".
RED on 825ba49: 1 (not paired: "Stranded_Base_MORPH: missing or duplicated preserved placement"), 2 (those words), and 3, 4 and 5 (the
whole export stopped, "missing or duplicated preserved placement", and the panel not shown).

Run headlessly on a COPY of his file, scripts off (-Y), with the add-on loaded from this tree; it takes no path, and writes only into its
own new folder, printed as PROOF FOLDER <path> (tests/_proof_folder.py):
  blender -b <a COPY of his AVPStranded-0414.blend> -Y --python-exit-code 1 --python tests/test_his_stranded_pose.py
"""

import importlib.util
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

import bpy

sys.dont_write_bytecode = True
if "--" in sys.argv:
    raise SystemExit("this proof takes no path: it reads the opened .blend (a COPY of his), and writes only into its own folder")
if not bpy.data.filepath:
    raise SystemExit("open a COPY of his AVPStranded .blend: blender -b <copy.blend> -Y --python tests/test_his_stranded_pose.py")
sys.path.insert(0, str(Path(__file__).resolve().parent))   # tests/: the proof folder helper
from _proof_folder import proof_folder
PROOF = proof_folder("his-stranded-pose")   # its own folder, printed: nothing typed is ever written to (this proof writes nothing)
WORK = Path(globals().get("addon_folder", Path(__file__).resolve().parents[1]))
spec = importlib.util.spec_from_file_location("avp_blender_plugin", WORK / "__init__.py", submodule_search_locations=[str(WORK)])
addon = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = addon
spec.loader.exec_module(addon)
addon.register()

from avp_blender_plugin import avp_panels, door_morph, vertex_export
from avp_blender_plugin.light_export import plan_lights
from avp_blender_plugin.raw_rif import read_tree, source_from_text

DOOR, COPY = "BaseHub", "BaseHub_MORPH"
MOVED = 60   # of the copy's 120 points, the ones he moved (measured on his 04:14 save)


class Layout:
    """A stand-in for a panel's layout that keeps the words drawn on it (labels and buttons)."""
    def __init__(self):
        self.texts = []

    def label(self, text="", icon='NONE'):
        self.texts.append(text)

    def operator(self, operator, text="", **settings):
        self.texts.append(text)
        return SimpleNamespace()

    def box(self):
        return self

    def column(self, **settings):
        return self

    def row(self, **settings):
        return self


def shapes(tree):
    return [node for node in tree.children or () if node.identifier == b"REBSHAPE"]


class HisStrandedPose(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if bpy.context.mode != 'OBJECT':
            bpy.ops.object.mode_set(mode='OBJECT')
        cls.door, cls.copy = bpy.data.objects[DOOR], bpy.data.objects[COPY]
        cls.text = bpy.data.texts[cls.door["avp_blender_plugin_source_text"]]
        cls.raw, cls.tree, cls.record = source_from_text(cls.text)
        # the door's shape by its place among the level's shapes: an export adds inside a shape, never moves one
        cls.shape_index = [node.offset for node in shapes(cls.tree)].index(cls.door["avp_blender_plugin_shape_chunk_offset"])
        cls.scale = cls.record["scale"]
        # what he saved, checked first: the copy on the door's own placement, and no second pose stored for the door yet
        assert cls.copy["avp_blender_plugin_object_chunk_offset"] == cls.door["avp_blender_plugin_object_chunk_offset"]
        assert cls.raw.count(b"SHPMORPH") == 0, "BaseHub has no second pose stored in his level yet"
        cls.world_moves = [(cls.copy.matrix_world @ c.co - cls.door.matrix_world @ d.co).length
                           for c, d in zip(cls.copy.data.vertices, cls.door.data.vertices)]
        print(f"HIS STRANDED POSE: {COPY} on {DOOR}'s placement; {sum(1 for m in cls.world_moves if m > 1e-5)} of "
              f"{len(cls.world_moves)} points moved", flush=True)

    def setUp(self):
        self.mesh, self.names = self.copy.data, (self.door.name, self.copy.name)

    def tearDown(self):
        self.tearDown_made()
        self.copy.data = self.mesh
        self.door.name, self.copy.name = self.names

    def export(self):
        """The export's own plan and bytes, in memory (what File > Export writes): (bytes, skipped)."""
        plan = plan_lights(bpy.context.scene, self.text)
        data, _ = vertex_export._export(bpy.context.scene, self.text, plan)
        return bytes(data), list(dict.fromkeys(plan.skipped))

    def test_1_his_first_names_pair(self):
        self.copy.data = self.mesh.copy()
        for slot, material in enumerate(self.door.data.materials):
            self.copy.data.materials[slot] = material   # the door's own: his pasted copies of them are tested on their own
        self.door.name, self.copy.name = "Stranded_base", "Stranded_Base_MORPH"
        self.assertEqual(self.door.name, "Stranded_base")
        self.assertIs(door_morph.find_pose(self.door), self.copy, "the door panel finds the copy as the door's pose")
        self.assertIs(door_morph.find_door(self.copy), self.door)
        data, skipped = self.export()
        self.assertEqual([s for s in skipped if "Stranded_Base_MORPH" in s], [])
        self.assertEqual(data.count(b"SHPMORPH"), 1, "one second pose written")
        shape = shapes(read_tree(data))[self.shape_index]
        poses = door_morph.stored_poses(data, shape)
        self.assertEqual(len(poses), 1)
        pose, first = door_morph.points_of(data, next(iter(poses.values()))), door_morph.points_of(data, shape)
        self.assertEqual(first, door_morph.points_of(self.raw, shapes(self.tree)[self.shape_index]), "the door itself is unchanged")
        moved = [index for index, (a, b) in enumerate(zip(pose, first)) if a != b]
        self.assertEqual(len(moved), MOVED)
        for index in moved:
            game = sum((a - b) ** 2 for a, b in zip(pose[index], first[index])) ** 0.5 * self.scale
            self.assertAlmostEqual(game, self.world_moves[index], delta=self.scale, msg=f"point {index}")

    def test_2_a_plain_copy_says_what_it_is(self):
        self.copy.name = "BaseHub.001"
        with self.assertRaises(ValueError) as stop:
            self.export()
        words = str(stop.exception)
        print(f"HIS STRANDED POSE: plain copy: {words}", flush=True)
        for part in ("BaseHub.001", "BaseHub ", "copy", "can't add a module", "_MORPH"):
            self.assertIn(part, words)

    def panel_says(self, obj):
        """What the AvP Door Poses panel shows for `obj` (None when it isn't shown): its labels' words, one line."""
        context = SimpleNamespace(object=obj)
        if not avp_panels.AVP_BLENDER_PLUGIN_PT_door_poses.poll(context):
            return None
        layout = Layout()
        avp_panels.AVP_BLENDER_PLUGIN_PT_door_poses.draw(SimpleNamespace(layout=layout), context)
        return " ".join(layout.texts)

    def assert_told(self, copy, words, about=()):
        """Export skips `copy` (and stops nothing), saying `words`; no second pose is written; the door panel says the same on the copy
        and on every object of `about`."""
        data, skipped = self.export()
        said = [s for s in skipped if s.startswith(copy.name + ":")]
        print(f"HIS STRANDED POSE: {copy.name}: {said}", flush=True)
        self.assertEqual(len(said), 1, skipped)
        self.assertIn(words, said[0])
        self.assertEqual(data.count(b"SHPMORPH"), 0, "no second pose written")
        for obj in (copy, *about):
            shown = self.panel_says(obj)
            self.assertIsNotNone(shown, f"the door panel is shown on {obj.name}")
            self.assertIn(" ".join(words.split()), shown, f"the door panel on {obj.name}")

    def test_3_a_typo_names_the_door_he_meant(self):
        self.door.name, self.copy.name = "Stranded_base", "Stranded_bse_MORPH"
        self.assert_told(self.copy, "no door is named Stranded_bse: did you mean Stranded_base?", about=(self.door,))

    def stand_aside(self):
        """His copy out of the scene for one test (kept, put back by tearDown), so another copy can take its name."""
        self.copy.name = "his copy, aside"
        self.aside = list(self.copy.users_collection)
        for collection in self.aside:
            collection.objects.unlink(self.copy)

    def copy_of(self, name, called):
        """A copy of the level's module `name`, as Shift+D makes one (its object, its mesh, its plugin properties), named `called`."""
        module = bpy.data.objects[name]
        made = module.copy()
        made.data = module.data.copy()
        for collection in module.users_collection:
            collection.objects.link(made)
        made.name = called
        self.made = made
        return made

    def test_4_a_copy_of_another_module_says_whose_copy_it_is(self):
        self.stand_aside()
        made = self.copy_of("Stranded_grd5", COPY)
        self.assertEqual(made.name, COPY)
        self.assert_told(made, f"{DOOR} is a door, but this copy isn't at its place: it is a copy of Stranded_grd5", about=(self.door,))

    def test_5_a_copy_named_for_a_placed_object_says_it_is_no_door(self):
        self.stand_aside()   # his own BaseHub_MORPH exports as BaseHub's pose since the textures' copies count (2a): only this copy is asked about
        made = self.copy_of("Stranded_grd5", "Stranded_minigun0_MORPH")
        self.assert_told(made, "Stranded_minigun0 is not a door", about=(bpy.data.objects["Stranded_minigun0"],))

    def tearDown_made(self):
        made = getattr(self, "made", None)
        if made is not None:
            mesh = made.data
            bpy.data.objects.remove(made)
            bpy.data.meshes.remove(mesh)
            self.made = None
        for collection in getattr(self, "aside", ()):
            collection.objects.link(self.copy)
        self.aside = ()


if __name__ == "__main__":
    result = unittest.main(argv=["test_his_stranded_pose"], exit=False, verbosity=2).result
    print(f"HIS STRANDED POSE: {result.testsRun} tests, {len(result.failures)} failures, {len(result.errors)} errors", flush=True)
    sys.exit(0 if result.wasSuccessful() else 1)
