"""Headless real-level proof: TRACKS EXPORT WITH ONLY THE SECTIONS THE GAME NEEDS (Frost, 2026-11-22; the owner: "so I can edit anims/create
anims (if I added a keyframe and moved it already exports as a track object)", "fewest that match", new tracks "wait for a trigger").

On stock Genshd1, imported the editable way with its tracks played on their objects (tests/test_track_import.py):
- untouched, Export gives the level back byte for byte, and says nothing about moved objects;
- an imported track with one key moved: its OBJTRAK2 is written again, and the game's own interpolation of what was written (track_math, the
  game's slerp and lerp) follows what Blender shows, frame by frame, within 1 mm and 0.1 degree; its flags are kept; every section takes at
  least 65; nothing else in the level changes but that object's track;
- a plain placed object keyed to move becomes a Track object (strategy 72) with an OBJTRAK2: no Playing at start, no Loop (a trigger plays it);
- a keyed module is refused by name, and the level is written as it was.
Run headlessly with -- <game-data-folder> <proof-folder>, as the other scene proofs (test-blender52.sh, a test profile).
"""
import importlib.util
import json
import math
from pathlib import Path
import struct
import sys
import unittest

import bpy

sys.dont_write_bytecode = True
args = sys.argv[sys.argv.index("--") + 1:]
DATA, PROOF = map(Path, args[:2])
WORK = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("avp_blender_plugin", WORK / "__init__.py",
                                            submodule_search_locations=[str(WORK)])
addon = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = addon
spec.loader.exec_module(addon)
addon.register()

from avp_blender_plugin import session_log
from avp_blender_plugin import track_math as tm
from avp_blender_plugin.avp_fields import classify
from avp_blender_plugin.light_export import plan_lights
from avp_blender_plugin.raw_rif import read_tree, source_from_text, walk_tree
from avp_blender_plugin.rif_loader import load_rif_auto
from avp_blender_plugin.parsers.shapes import parse_objhead1
from avp_blender_plugin.track_export import game_pose
from avp_blender_plugin.track_import import PROP, iter_fcurves, placement
from avp_blender_plugin.vertex_export import _export, export_bytes
from mathutils import Matrix

FPS = 60


def object_name(raw, node):
    heads = [c for c in node.children or () if c.identifier == b"OBJHEAD1"]
    return parse_objhead1(raw[heads[0].offset + 12:heads[0].offset + heads[0].size]).tag if heads else None


def named_objects(raw):
    """{object name: RBOBJECT node} of a decoded level."""
    return {object_name(raw, node): node for node in read_tree(raw).children or () if node.identifier == b"RBOBJECT"}


def export_with_words(scene, text):
    """The saved bytes (decoded) and everything Export said it skipped or did."""
    plan = plan_lights(scene, text)
    data = _export(scene, text, plan)[0]
    return load_rif_auto(data), data, plan.skipped + plan.warnings


def read_track(raw, node):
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


class TrackExport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = PROOF / "track-export-session-logs"
        folder.mkdir(parents=True, exist_ok=True)
        session_log.open_in(str(folder))
        cls.input = DATA / "avp_rifs" / "Genshd1.RIF"
        before = set(bpy.data.texts)
        assert bpy.ops.import_scene.avp_blender_plugin(
            filepath=str(cls.input), game_data=str(DATA), animate_objects=True, animation_fps=FPS) == {'FINISHED'}
        cls.text = next(iter(set(bpy.data.texts) - before))
        cls.raw, tree, cls.record = source_from_text(cls.text)
        cls.nodes = {node.offset: node for node in walk_tree(tree)}
        cls.meshes = sorted((obj for obj in bpy.context.scene.objects
                             if obj.get("avp_blender_plugin_source_text") == cls.text.name and obj.type == 'MESH'
                             and obj.get("avp_blender_plugin_object_chunk_offset") in cls.nodes
                             and obj.get("avp_blender_plugin_pose_target") is None), key=lambda obj: obj.name)

    def node_of(self, obj):
        return self.nodes[obj["avp_blender_plugin_object_chunk_offset"]]

    def name_of(self, obj):
        return object_name(self.raw, self.node_of(obj))

    def test_1_untouched_is_byte_for_byte_and_quiet(self):
        _, data, words = export_with_words(bpy.context.scene, self.text)
        self.assertEqual(data, self.input.read_bytes())
        self.assertEqual([w for w in words if "transform" in w or "track" in w.lower()], [])

    def test_2_an_edited_track_is_written_and_followed(self):
        scene = bpy.context.scene
        candidates = [obj for obj in self.meshes if obj.get(PROP) and not json.loads(obj[PROP])["smooth"]]
        self.assertTrue(candidates)
        obj = candidates[0]
        action = obj.animation_data.action
        x = [fc for fc in iter_fcurves(action) if fc.data_path == "location" and fc.array_index == 0][0]
        self.assertGreaterEqual(len(x.keyframe_points), 2)
        moved = x.keyframe_points[len(x.keyframe_points) // 2] if len(x.keyframe_points) > 2 else x.keyframe_points[-1]
        was = moved.co[1], moved.handle_left[1], moved.handle_right[1]
        moved.co[1] += 500 * self.record["scale"]   # half a metre: the import scale is Blender units per game unit (a millimetre)
        moved.handle_left[1] = moved.handle_right[1] = moved.co[1]
        x.update()
        old_track = read_track(self.raw, [c for c in self.node_of(obj).children if c.identifier == b"OBJTRAK2"][0])
        try:
            saved, _, words = export_with_words(scene, self.text)
            self.assertTrue(any(obj.name in w and "track written again" in w for w in words), words)
            self.check_followed(scene, obj, action, saved, old_track)
        finally:
            moved.co[1], moved.handle_left[1], moved.handle_right[1] = was
            x.update()

    def check_followed(self, scene, obj, action, saved, old_track):
        written = named_objects(saved)[self.name_of(obj)]
        track = read_track(saved, [c for c in written.children if c.identifier == b"OBJTRAK2"][0])
        self.assertEqual(track.flags, old_track.flags)
        self.assertTrue(all(s.time >= tm.SHORTEST_SECTION for s in track.sections))
        head = placement(self.raw, [c for c in self.node_of(obj).children if c.identifier == b"OBJHEAD1"][0])
        rest = Matrix([self.record["placements"][str(obj["avp_blender_plugin_object_chunk_offset"])]["matrix"][r * 4:r * 4 + 4] for r in range(4)])
        frames = [kp.co[0] for fc in iter_fcurves(action) for kp in fc.keyframe_points]
        first, last = min(frames), max(frames)
        checked = 0
        for frame in range(int(math.ceil(first)), int(math.floor(last)) + 1):
            scene.frame_set(frame)
            place, turn = game_pose(obj.matrix_world.copy(), head, self.record["scale"], rest)
            got_place, got_turn = tm.track_pose(track, (frame - first) * 65536 / FPS)
            self.assertLessEqual(math.dist(place, got_place), tm.TOLERANCE_MM + 1e-3, f"frame {frame}")
            self.assertLessEqual(tm.angle_degrees(turn, got_turn), tm.TOLERANCE_DEGREES + 1e-3, f"frame {frame}")
            checked += 1
        self.assertGreater(checked, 10)
        # nothing else changed: every other object is byte for byte the source's
        before = named_objects(self.raw)
        for name, node in named_objects(saved).items():
            if name != self.name_of(obj):
                old = before[name]
                self.assertEqual(saved[node.offset:node.offset + node.size], self.raw[old.offset:old.offset + old.size], name)

    def test_3_a_plain_object_keyed_becomes_a_track_object_waiting_for_a_trigger(self):
        scene = bpy.context.scene
        plain = [obj for obj in self.meshes if classify(self.node_of(obj), self.raw) in ("object", "simple", "legacy_simple")
                 and not any(c.identifier == b"MODULEDT" for c in walk_tree(self.node_of(obj)))]
        self.assertTrue(plain, "Genshd1 has plain placed objects")
        obj = plain[0]
        start = obj.location.copy()
        obj.keyframe_insert("location", frame=scene.frame_start)
        obj.location = start + type(start)((2.0 * self.record["scale"] * 1000, 0, 0))
        obj.keyframe_insert("location", frame=scene.frame_start + 60)
        try:
            saved, _, words = export_with_words(scene, self.text)
        finally:
            obj.animation_data_clear()
            obj.location = start
        self.assertTrue(any(obj.name in w and "now a Track object" in w for w in words), words)
        written = named_objects(saved)[self.name_of(obj)]
        tracks = [c for c in written.children if c.identifier == b"OBJTRAK2"]
        self.assertEqual(len(tracks), 1)
        track = read_track(saved, tracks[0])
        self.assertEqual(track.flags & (tm.FLAG_LOOP | tm.FLAG_PLAYING_AT_START | tm.FLAG_BACK_AND_FORTH), 0)
        self.assertEqual(len(track.sections), 1)
        self.assertEqual(track.sections[0].time, 65536)
        strategies = [n for n in walk_tree(written) if n.identifier == b"AVPSTRAT"]
        self.assertEqual(struct.unpack_from("<i", saved, strategies[0].offset + 20)[0], 72)

    def test_4_a_keyed_module_is_refused_by_name(self):
        scene = bpy.context.scene
        module = [obj for obj in self.meshes if any(c.identifier == b"MODULEDT" for c in walk_tree(self.node_of(obj)))][0]
        module.keyframe_insert("location", frame=scene.frame_start)
        module.location.x += 1
        module.keyframe_insert("location", frame=scene.frame_start + 30)
        try:
            _, data, words = export_with_words(scene, self.text)
        finally:
            module.animation_data_clear()
        self.assertTrue(any(module.name in w and "module can't move" in w for w in words), words)
        self.assertEqual(data, self.input.read_bytes())


try:
    if __name__ == "__main__":
        result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(TrackExport))
        if not result.wasSuccessful():
            raise AssertionError("Track export proof failed")
        print("TRACK EXPORT PASS; session log:", session_log.path(), flush=True)
finally:
    addon.unregister()
