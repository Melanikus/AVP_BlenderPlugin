# SPDX-License-Identifier: GPL-3.0-or-later
"""Scene proof on THE OWNER'S OWN FILE: a track door he re-keys in Animate mode exports as its track (Frost, 2026-11-29; the owner: "those
track doors, if I went on animate mode and... added some keys... would they export?", and his rule: "everything must work on new versions on
already saved .blends").

On a COPY of his AVPStranded.blend (kens-co-op imported and saved by an older add-on, so its tracks are keyed only when it is opened:
tests/test_track_open.py), opened with this add-on as he opens it:
  1. its 3 played tracks are keyed on opening (Stranded_Door01, Stranded_Door02, Stranded_switch1), and Export untouched gives the level
     back byte for byte;
  2. Stranded_Door01 re-keyed as he would in Animate mode: its middle key's pose moved half a metre, its last key a second later. Export
     writes its track again (and says so), and read back by our reader, the GAME's own interpolation of the written track (track_math)
     passes through every one of his keys and follows his motion between them; nothing else in the level changes.

Run headlessly on a COPY of his file, opened by Blender itself with scripts off (-Y), so this add-on, registered after, hasn't touched it
yet. It takes no path (as tests/test_his_kens_pick.py), saves its own copy into its own new folder, printed as PROOF FOLDER <path>
(tests/_proof_folder.py), and opens that one as he would:
  blender -b <a COPY of the owner's AVPStranded.blend> -Y --python-exit-code 1 --python tests/test_his_stranded_track.py
"""

import importlib.util
import math
from pathlib import Path
import struct
import sys
import unittest

import bpy
from mathutils import Matrix

sys.dont_write_bytecode = True
if "--" in sys.argv:
    raise SystemExit("this proof takes no path: Blender opens a COPY of his AVPStranded.blend, and it writes only into its own folder")
if not bpy.data.filepath:
    raise SystemExit("open a COPY of his AVPStranded.blend: blender -b <copy.blend> -Y --python tests/test_his_stranded_track.py")
sys.path.insert(0, str(Path(__file__).resolve().parent))   # tests/: the proof folder helper
from _proof_folder import proof_folder
PROOF = proof_folder("his-stranded-track")
WORK = Path(globals().get("addon_folder", Path(__file__).resolve().parents[1]))
spec = importlib.util.spec_from_file_location("avp_blender_plugin", WORK / "__init__.py", submodule_search_locations=[str(WORK)])
addon = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = addon
spec.loader.exec_module(addon)
addon.register()

from avp_blender_plugin import track_import as ti
from avp_blender_plugin import track_math as tm
from avp_blender_plugin.light_export import plan_lights
from avp_blender_plugin.parsers.shapes import parse_objhead1
from avp_blender_plugin.raw_rif import read_tree, source_from_text
from avp_blender_plugin.rif_loader import load_rif_auto
from avp_blender_plugin.track_export import game_pose
from avp_blender_plugin.vertex_export import _export, baseline_coordinates

PLAYED = ["Stranded_Door01", "Stranded_Door02", "Stranded_switch1"]   # kens-co-op's played tracks (measured 11-29 on his file)
DOOR = "Stranded_Door01"
# His own edit that Export can't write today, tracks or not: Stranded_base3a has more than one vertex moved, which the module's vertex path
# refuses ("exactly one moved vertex"; measured 11-29 on alpha.5 too). In this proof's COPY it is put back as the level's record keeps it,
# so the export shows the tracks; his file is never changed
HIS_UNEXPORTABLE_EDIT = "Stranded_base3a"


def named_objects(raw):
    """{object name: RBOBJECT node} of a decoded level."""
    out = {}
    for node in read_tree(raw).children or ():
        heads = [c for c in node.children or () if c.identifier == b"OBJHEAD1"]
        if node.identifier == b"RBOBJECT" and heads:
            out[parse_objhead1(raw[heads[0].offset + 12:heads[0].offset + heads[0].size]).tag] = node
    return out


def read_track(raw, node):
    """An OBJTRAK2 as written, read field by field (its turns as the file holds them: w last)."""
    count = struct.unpack_from("<i", raw, node.offset + 12)[0]
    sections = []
    for i in range(count):
        at = node.offset + 16 + i * 76
        qs, qe = struct.unpack_from("<4f", raw, at), struct.unpack_from("<4f", raw, at + 16)
        ps, pe, off = (struct.unpack_from("<3i", raw, at + 32 + 12 * k) for k in range(3))
        sections.append(tm.Section(tm.qnormal((qs[3],) + qs[:3]), tm.qnormal((qe[3],) + qe[:3]), ps, pe, off,
                                   struct.unpack_from("<i", raw, at + 68)[0]))
    flags, timer = struct.unpack_from("<2i", raw, node.offset + 16 + count * 76)
    return tm.Track(sections=sections, flags=flags, timer_start=timer)


def exported(scene, text):
    """Export's bytes (decoded) and everything it said."""
    plan = plan_lights(scene, text)
    return load_rif_auto(_export(scene, text, plan)[0]), plan.skipped + plan.warnings


def put_back_his_unexportable_edit():
    """In this COPY only: Stranded_base3a's vertices as the level's record keeps them (see HIS_UNEXPORTABLE_EDIT)."""
    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')
    edited = bpy.data.objects[HIS_UNEXPORTABLE_EDIT]
    _, _, record = source_from_text(bpy.data.texts[edited["avp_blender_plugin_source_text"]])
    saved = record["placements"][str(edited["avp_blender_plugin_object_chunk_offset"])]
    for vertex, co in zip(edited.data.vertices, struct.iter_unpack("<3f", baseline_coordinates(saved, len(edited.data.vertices), edited.name))):
        vertex.co = co
    edited.data.update()


def level_text():
    return bpy.data.texts[bpy.data.objects[DOOR]["avp_blender_plugin_source_text"]]


class HisStrandedTrack(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # A: the file as he saved it (Blender opened it before this add-on registered: no track keyed), exported
        put_back_his_unexportable_edit()
        cls.keyed_as_saved = sorted(o.name for o in bpy.data.objects if o.get(ti.PROP))
        cls.export_as_saved, _ = exported(bpy.context.scene, level_text())
        # B: its own copy opened as he opens it: this add-on's load handler keys the tracks
        copy = PROOF / "his-stranded.blend"
        bpy.ops.wm.save_as_mainfile(filepath=str(copy), copy=True)
        bpy.ops.wm.open_mainfile(filepath=str(copy))
        put_back_his_unexportable_edit()
        cls.scene = bpy.context.scene
        cls.door = bpy.data.objects[DOOR]
        cls.text = level_text()
        cls.raw, _, cls.record = source_from_text(cls.text)
        cls.fps = 60
        source = {n.offset: n for n in read_tree(cls.raw).children or ()}[cls.door["avp_blender_plugin_object_chunk_offset"]]
        heads = [c for c in source.children if c.identifier == b"OBJHEAD1"]
        cls.door_tag = parse_objhead1(cls.raw[heads[0].offset + 12:heads[0].offset + heads[0].size]).tag   # its name in the level

    def test_1_its_tracks_play_and_keying_them_changes_no_export_byte(self):
        self.assertEqual(self.keyed_as_saved, [], "as he saved it, nothing keyed")
        self.assertEqual(sorted(o.name for o in bpy.data.objects if o.get(ti.PROP)), PLAYED)
        saved, words = exported(self.scene, self.text)
        self.assertEqual(saved, self.export_as_saved, "with his 3 tracks keyed and untouched, Export writes what it wrote before")
        self.assertEqual([w for w in words if "track" in w.lower()], [], words)

    def test_2_his_rekeyed_door_exports_as_its_track(self):
        scene, door = self.scene, self.door
        action = door.animation_data.action
        curves = list(ti.iter_fcurves(action))
        frames = sorted({kp.co[0] for fc in curves for kp in fc.keyframe_points})
        self.assertGreaterEqual(len(frames), 2, "the door's track has keys")
        # a new pose: the middle key (or the last, with two) half a metre along x; a new time: the last key a second later
        middle = frames[len(frames) // 2] if len(frames) > 2 else frames[-1]
        for fc in curves:
            for kp in fc.keyframe_points:
                if fc.data_path == "location" and fc.array_index == 0 and abs(kp.co[0] - middle) < 1e-6:
                    kp.co[1] += 500 * self.record["scale"]   # the import scale is Blender units per millimetre
            last = max(fc.keyframe_points, key=lambda kp: kp.co[0])
            if abs(last.co[0] - frames[-1]) < 1e-6:
                last.co[0] += self.fps
                last.handle_left[0] += self.fps
                last.handle_right[0] += self.fps
            fc.update()
        keys = sorted({kp.co[0] for fc in ti.iter_fcurves(action) for kp in fc.keyframe_points})
        self.assertEqual(keys[-1], frames[-1] + self.fps)
        scene.frame_end = max(scene.frame_end, int(keys[-1]) + 1)
        saved, words = exported(scene, self.text)
        self.assertTrue(any(DOOR in w and "track written again" in w for w in words), words)

        written = named_objects(saved)[self.door_tag]
        track = read_track(saved, [c for c in written.children if c.identifier == b"OBJTRAK2"][0])
        node = [n for n in named_objects(self.raw).values() if n.offset == door["avp_blender_plugin_object_chunk_offset"]][0]
        head = ti.placement(self.raw, [c for c in node.children if c.identifier == b"OBJHEAD1"][0])
        rest = Matrix([self.record["placements"][str(node.offset)]["matrix"][r * 4:r * 4 + 4] for r in range(4)])
        first = keys[0]
        self.assertAlmostEqual(track.total_time() / 65536, (keys[-1] - first) / self.fps, places=3, msg="the track lasts as his keys do")
        # AT EVERY ONE OF HIS KEYS the game's own interpolation of what was written passes through his pose (the fit's 0.5 mm, plus rounding
        # the pivots to whole millimetres, at most 0.87)
        for frame in keys:
            whole = int(math.floor(frame))
            scene.frame_set(whole, subframe=frame - whole)
            place, turn = game_pose(door.matrix_world.copy(), head, self.record["scale"], rest)
            got_place, got_turn = tm.track_pose(track, (frame - first) * 65536 / self.fps)
            self.assertLessEqual(math.dist(place, got_place), 0.5 + 0.87 + 1e-3, f"his key at frame {frame}")
            self.assertLessEqual(tm.angle_degrees(turn, got_turn), tm.TOLERANCE_DEGREES + 1e-3, f"his key at frame {frame}")
        # BETWEEN his keys the game follows what Blender shows (his keys are the import's Linear ones)
        checked = 0
        for frame in range(int(math.ceil(first)), int(math.floor(keys[-1])) + 1):
            scene.frame_set(frame)
            place, turn = game_pose(door.matrix_world.copy(), head, self.record["scale"], rest)
            got_place, got_turn = tm.track_pose(track, (frame - first) * 65536 / self.fps)
            self.assertLessEqual(math.dist(place, got_place), tm.TOLERANCE_MM + 0.5 + 0.87 + 1e-3, f"frame {frame}")
            self.assertLessEqual(tm.angle_degrees(turn, got_turn), 2 * tm.TOLERANCE_DEGREES + 1e-3, f"frame {frame}")
            checked += 1
        self.assertGreater(checked, 10)
        # nothing else changed: every other object is byte for byte as his file exports it without the re-key (his own edits included)
        before = named_objects(self.export_as_saved)
        for name, other in named_objects(saved).items():
            if name != self.door_tag:
                old = before[name]
                self.assertEqual(saved[other.offset:other.offset + other.size],
                                 self.export_as_saved[old.offset:old.offset + old.size], name)
        print(f"HIS DOOR: {DOOR} keys {len(keys)} over {(keys[-1] - first) / self.fps:.3f} s -> {len(track.sections)} section(s), "
              f"{checked} frames followed", flush=True)


if __name__ == "__main__":
    result = unittest.main(argv=["test_his_stranded_track"], exit=False).result
    print(f"HIS STRANDED TRACK: {result.testsRun} tests, {len(result.failures)} failures, {len(result.errors)} errors", flush=True)
    sys.exit(0 if result.wasSuccessful() else 1)
