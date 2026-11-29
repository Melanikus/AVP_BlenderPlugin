# SPDX-License-Identifier: GPL-3.0-or-later
"""Scene proof: A LEVEL SAVED BY AN OLDER ADD-ON PLAYS ITS TRACKS WHEN IT IS OPENED (Frost, 2026-11-29; the owner: "everything must work on
new versions on already saved .blends"; until now tracks were keyed only at import, so his saved Stranded showed nothing).

The input is a COPY of a .blend an older add-on imported and saved (tests/_make_old_track_fixture.py makes one with the alpha.5 release:
Genshd1, a lever keyed by hand, another moved). Opened with this add-on (its load_post handler), with Animate Level Tracks on:
  1. every track the game plays is keyed on its object from the level kept in the file (no re-import), but for the two he changed;
  2. at frames across each, a few of each object's points are where the GAME puts them (track_math, as tests/test_track_import.py checks);
  3. the lever he keyed keeps his own keys, untouched, and isn't counted as played;
  4. the lever he moved stays where he put it, with no keys;
  5. one log line says what was keyed and what was left alone;
  6. opened again after a save, nothing is keyed twice: the same actions, the same keys (its record and fingerprint say it's done).
A fresh import is checked by tests/test_track_import.py, unchanged.

Run headlessly on a COPY of the old .blend, opened by Blender itself with scripts off (-Y), so this add-on, registered after it is open, has
not touched it yet: the file as it was saved. It takes no path (as tests/test_his_kens_pick.py), saves its own copy into its own new folder,
printed as PROOF FOLDER <path> (tests/_proof_folder.py), and opens that one as a user would:
  blender -b <a COPY of a .blend an older add-on saved> -Y --python-exit-code 1 --python tests/test_track_open.py
"""

import importlib.util
import json
import math
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
if "--" in sys.argv:
    raise SystemExit("this proof takes no path: Blender opens the old .blend (a COPY), and it writes only into its own folder")
if not bpy.data.filepath:
    raise SystemExit("open a COPY of a .blend an older add-on saved: blender -b <copy.blend> -Y --python tests/test_track_open.py")
sys.path.insert(0, str(Path(__file__).resolve().parent))   # tests/: the proof folder helper and the fixture's names
from _proof_folder import proof_folder
from _make_old_track_fixture import HIS_KEYED, HIS_MOVED
PROOF = proof_folder("track-open")
WORK = Path(globals().get("addon_folder", Path(__file__).resolve().parents[1]))
spec = importlib.util.spec_from_file_location("avp_blender_plugin", WORK / "__init__.py", submodule_search_locations=[str(WORK)])
addon = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = addon
spec.loader.exec_module(addon)
addon.register()

from avp_blender_plugin import track_import as ti
from avp_blender_plugin import track_math as tm
from avp_blender_plugin.raw_rif import source_from_text, walk_tree
from avp_blender_plugin.utils import apply_axis

PLAYED_ON_GENSHD1 = 23   # the tracks the game plays on Genshd1 (tests/test_track_import.py keys these 23 at import)


def opened(path):
    """Opens the .blend as a user does (load_post runs); returns the info lines the add-on logged while it opened."""
    said = []
    real = ti.log.info
    with patch.object(ti.log, "info", side_effect=lambda message, *a: (said.append(message % a if a else message), real(message, *a))):
        bpy.ops.wm.open_mainfile(filepath=str(path))
    return said


def level_objects():
    return [o for o in bpy.context.scene.objects if o.type == 'MESH' and o.get("avp_blender_plugin_source_text")
            and o.get("avp_blender_plugin_pose_target") is None]


def played_names():
    names = set()
    for obj in level_objects():
        raw, tree, _ = source_from_text(bpy.data.texts[obj["avp_blender_plugin_source_text"]])
        if ti.track_owner(raw, {n.offset: n for n in walk_tree(tree)}, obj) is not None:
            names.add(obj.name)
    return names


def motion(obj):
    """(action name, [(data path, index, [(frame, value)])]) of the object's keys, or None."""
    action = obj.animation_data.action if obj.animation_data else None
    if action is None:
        return None
    return action.name, sorted((fc.data_path, fc.array_index, [(round(k.co[0], 4), round(k.co[1], 6)) for k in fc.keyframe_points])
                               for fc in ti.iter_fcurves(action))


class TrackOpen(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # the file as he saved it (Blender opened it before this add-on was registered): his two levers, and nothing keyed by us
        cls.his_keys = motion(bpy.data.objects[HIS_KEYED])
        cls.his_place = tuple(bpy.data.objects[HIS_MOVED].matrix_basis.translation)
        cls.keyed_before = {o.name for o in level_objects() if o.get(ti.PROP)}
        cls.copy = PROOF / "opened.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(cls.copy), copy=True)   # its own copy, as it was; the opened file is left as it is
        cls.said = opened(cls.copy)
        cls.played = played_names()
        cls.keyed = {o.name for o in level_objects() if o.get(ti.PROP)}
        cls.motions = {name: motion(bpy.data.objects[name]) for name in cls.keyed}

    def test_1_the_tracks_play_after_opening(self):
        self.assertEqual(self.keyed_before, set(), "the old add-on keyed nothing (a level saved before tracks were played)")
        self.assertEqual(len(self.played), PLAYED_ON_GENSHD1)
        self.assertEqual(self.keyed, self.played - {HIS_KEYED, HIS_MOVED}, "every played track but the two he changed")
        for name in self.keyed:
            self.assertIsNotNone(self.motions[name], f"{name} has its track's keys")

    def test_2_points_are_where_the_game_puts_them(self):
        scene = bpy.context.scene
        checked = 0
        for name in sorted(self.keyed):
            obj = bpy.data.objects[name]
            raw, tree, record = source_from_text(bpy.data.texts[obj["avp_blender_plugin_source_text"]])
            nodes = {n.offset: n for n in walk_tree(tree)}
            _, track_node, head_node = ti.track_owner(raw, nodes, obj)
            track = ti.game_track(raw, track_node)
            shape = nodes.get(obj.get("avp_blender_plugin_shape_chunk_offset"))
            points = [c for c in shape.children or () if c.identifier == b"SHPRAWVT"] if shape else []
            if len(points) != 1:
                continue
            stored = list(struct.iter_unpack("<3i", raw[points[0].offset + 12:points[0].offset + points[0].size]))
            if len(stored) != len(obj.data.vertices):
                continue
            fps = json.loads(obj[ti.PROP])["fps"]
            total = track.total_time()
            for f in (0.0, 0.37, 0.71, 1.0):
                frame = scene.frame_start + round(f * (total - track.timer_start) / tm.FIXED * fps)
                time = track.timer_start + (frame - scene.frame_start) * tm.FIXED / fps
                if not 0 <= time <= total:
                    continue
                scene.frame_set(frame)
                place, turn = tm.track_pose(track, time)
                for i in sorted({0, len(stored) // 2, len(stored) - 1}):
                    game = [place[a] + tm.rotate(turn, stored[i])[a] for a in range(3)]
                    expected = Vector(apply_axis(*game)) * record["scale"]
                    got = obj.matrix_world @ obj.data.vertices[i].co
                    reach = math.dist(stored[i], (0, 0, 0))
                    allowed = (tm.TOLERANCE_MM + reach * math.tan(math.radians(tm.TOLERANCE_DEGREES))) * record["scale"] + 1e-4
                    self.assertLessEqual((got - expected).length, allowed, f"{name} point {i} at frame {frame}")
                    checked += 1
        scene.frame_set(scene.frame_start)
        self.assertGreater(checked, 50)

    def test_3_his_own_keys_are_left_alone(self):
        obj = bpy.data.objects[HIS_KEYED]
        self.assertIsNotNone(self.his_keys, "the fixture keyed it")
        self.assertEqual(motion(obj), self.his_keys, "his keys, unchanged")
        self.assertIsNone(obj.get(ti.PROP))

    def test_4_his_move_is_left_alone(self):
        obj = bpy.data.objects[HIS_MOVED]
        self.assertIsNone(motion(obj), "no keys put on it")
        self.assertIsNone(obj.get(ti.PROP))
        self.assertEqual(tuple(round(c, 6) for c in obj.matrix_world.translation), tuple(round(c, 6) for c in self.his_place))

    def test_5_one_log_line_says_what_was_keyed(self):
        lines = [line for line in self.said if "played on opening" in line]
        self.assertEqual(len(lines), 1, self.said)
        self.assertIn(f"{len(self.keyed)} keyed", lines[0])
        self.assertIn(HIS_KEYED, lines[0])
        self.assertIn(HIS_MOVED, lines[0])
        print(f"LOG: {lines[0]}", flush=True)

    def test_6_opened_again_nothing_is_keyed_twice(self):
        again = PROOF / "again.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(again), copy=True)
        actions_before = sorted(a.name for a in bpy.data.actions)
        said = opened(again)
        self.assertEqual({o.name for o in level_objects() if o.get(ti.PROP)}, self.keyed)
        self.assertEqual({name: motion(bpy.data.objects[name]) for name in self.keyed}, self.motions, "the same actions and keys")
        self.assertEqual(sorted(a.name for a in bpy.data.actions), actions_before, "no new action")
        lines = [line for line in said if "played on opening" in line]
        self.assertEqual(len(lines), 1, said)
        self.assertIn("0 keyed", lines[0])
        self.assertIn(f"{len(self.keyed)} already", lines[0])


if __name__ == "__main__":
    result = unittest.main(argv=["test_track_open"], exit=False).result
    print(f"TRACK OPEN: {result.testsRun} tests, {len(result.failures)} failures, {len(result.errors)} errors", flush=True)
    sys.exit(0 if result.wasSuccessful() else 1)
