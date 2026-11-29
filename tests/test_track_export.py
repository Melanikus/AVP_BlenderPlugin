"""Headless real-level proof: TRACKS EXPORT WITH ONLY THE SECTIONS THE GAME NEEDS (Frost, 2026-11-22; the owner: "so I can edit anims/create
anims (if I added a keyframe and moved it already exports as a track object)", "fewest that match", new tracks "wait for a trigger").

On stock Genshd1, imported the editable way with its tracks played on their objects (tests/test_track_import.py):
- untouched, Export gives the level back byte for byte, and says nothing about moved objects;
- an imported track with one key moved: its OBJTRAK2 is written again, and the game's own interpolation of what was written (track_math, the
  game's slerp and lerp) follows what Blender shows, frame by frame, within 1 mm and 0.1 degree; its flags are kept; every section takes at
  least 65; nothing else in the level changes but that object's track;
- a plain placed object keyed to move becomes a Track object (strategy 72) with an OBJTRAK2: no Playing at start, no Loop (a trigger plays it);
- a keyed module is refused by name, and the level is written as it was.
Run headlessly with -- <game-data-folder> (it writes only into its own new folder, printed as PROOF FOLDER <path>), as the other scene proofs (test-blender52.sh, a test profile).
"""
import importlib.util
import json
import math
from pathlib import Path
import struct
import sys
import time
import unittest

import bpy

sys.dont_write_bytecode = True
args = sys.argv[sys.argv.index("--") + 1:]
sys.path.insert(0, str(Path(__file__).resolve().parent))   # tests/: the proof folder helper
from _proof_folder import no_typed_proof_folder, proof_folder
no_typed_proof_folder(args, "-- <game-data-folder>")
DATA = Path(args[0])   # the game's data: only read
PROOF = proof_folder("track-export")   # its own folder, printed: nothing typed is ever written to (tests/_proof_folder.py)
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
from avp_blender_plugin.track_import import PROP, fingerprint, iter_fcurves, placement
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
        before = set(bpy.data.texts)
        assert bpy.ops.import_scene.avp_blender_plugin(
            filepath=str(DATA / "avp_rifs" / "Genshd1.RIF"), game_data=str(DATA), animate_objects=True, animation_fps=FPS) == {'FINISHED'}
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
        saved, _, words = export_with_words(bpy.context.scene, self.text)
        # the level byte for byte, as the import read it and the file keeps it (decoded; Export writes it packed as the game's own files
        # are). Not read again from the typed data folder: a typed path read by hand is Snyk's python/PT/test
        self.assertEqual(saved, self.raw)
        self.assertEqual([w for w in words if "transform" in w or "track" in w.lower()], [])

    def test_2_an_edited_track_is_written_and_followed(self):
        scene = bpy.context.scene
        candidates = [obj for obj in self.meshes if obj.get(PROP) and not json.loads(obj[PROP])["smooth"]]
        self.assertTrue(candidates)
        obj = candidates[0]
        action = obj.animation_data.action
        x = [fc for fc in iter_fcurves(action) if fc.data_path == "location" and fc.array_index == 0][0]
        self.assertGreaterEqual(len(x.keyframe_points), 2)
        index = len(x.keyframe_points) // 2 if len(x.keyframe_points) > 2 else len(x.keyframe_points) - 1
        was = x.keyframe_points[index].co[1]
        x.keyframe_points[index].co[1] += 500 * self.record["scale"]   # half a metre: the import scale is Blender units per millimetre
        x.update()   # (this reallocates the keys: a key is fetched again by its index after it, never kept)
        old_track = read_track(self.raw, [c for c in self.node_of(obj).children if c.identifier == b"OBJTRAK2"][0])
        try:
            saved, _, words = export_with_words(scene, self.text)
            self.assertTrue(any(obj.name in w and "track written again" in w for w in words), words)
            self.check_followed(scene, obj, action, saved, old_track)
        finally:
            x.keyframe_points[index].co[1] = was
            x.update()
        self.assertEqual(obj[PROP + "_fingerprint"], fingerprint(obj), "the key restored, the track is untouched again")

    def test_2b_a_tick_on_an_imported_track_keeps_its_sections(self):
        # Loop ticked on a track from the level: the flags change, so it is written again; its key poses are the game's own, fitted with
        # its own offset, so it comes back in as many sections as it had (the import's extra preview keys add none)
        scene = bpy.context.scene
        obj = [obj for obj in self.meshes if obj.get(PROP) and not json.loads(obj[PROP])["smooth"]][0]
        old_track = read_track(self.raw, [c for c in self.node_of(obj).children if c.identifier == b"OBJTRAK2"][0])
        was = obj.get("avp_blender_plugin_track_loop", False)
        obj["avp_blender_plugin_track_loop"] = not was
        try:
            saved, _, words = export_with_words(scene, self.text)
        finally:
            obj["avp_blender_plugin_track_loop"] = was
        track = read_track(saved, [c for c in named_objects(saved)[self.name_of(obj)].children if c.identifier == b"OBJTRAK2"][0])
        self.assertEqual(len(track.sections), len(old_track.sections), words)
        self.assertEqual(track.flags & 0xFFFFFFFF, (old_track.flags ^ tm.FLAG_LOOP) & 0xFFFFFFFF)

    def check_followed(self, scene, obj, action, saved, old_track):
        written = named_objects(saved)[self.name_of(obj)]
        track = read_track(saved, [c for c in written.children if c.identifier == b"OBJTRAK2"][0])
        self.assertEqual(track.flags, old_track.flags)
        self.assertTrue(all(s.time >= tm.SHORTEST_SECTION for s in track.sections))
        head = placement(self.raw, [c for c in self.node_of(obj).children if c.identifier == b"OBJHEAD1"][0])
        rest = Matrix([self.record["placements"][str(obj["avp_blender_plugin_object_chunk_offset"])]["matrix"][r * 4:r * 4 + 4] for r in range(4)])
        keys = sorted({kp.co[0] for fc in iter_fcurves(action) for kp in fc.keyframe_points})
        first, last = keys[0], keys[-1]
        # AT EVERY KEY the game passes through the key's pose: the fit's 0.5 mm plus rounding the pivots to whole units (at most 0.87 mm)
        for frame in keys:
            whole = int(math.floor(frame))
            scene.frame_set(whole, subframe=frame - whole)
            place, turn = game_pose(obj.matrix_world.copy(), head, self.record["scale"], rest)
            got_place, got_turn = tm.track_pose(track, (frame - first) * 65536 / FPS)
            self.assertLessEqual(math.dist(place, got_place), 0.5 + 0.87 + 1e-3, f"key at frame {frame}")
            self.assertLessEqual(tm.angle_degrees(turn, got_turn), tm.TOLERANCE_DEGREES + 1e-3, f"key at frame {frame}")
        # BETWEEN KEYS the game moves as the game moves; these keys are Linear, so Blender shows the same within the import's own keys'
        # tolerance (1 mm, 0.1 degree) plus the above
        checked = 0
        for frame in range(int(math.ceil(first)), int(math.floor(last)) + 1):
            scene.frame_set(frame)
            place, turn = game_pose(obj.matrix_world.copy(), head, self.record["scale"], rest)
            got_place, got_turn = tm.track_pose(track, (frame - first) * 65536 / FPS)
            self.assertLessEqual(math.dist(place, got_place), tm.TOLERANCE_MM + 0.5 + 0.87 + 1e-3, f"frame {frame}")
            self.assertLessEqual(tm.angle_degrees(turn, got_turn), 2 * tm.TOLERANCE_DEGREES + 1e-3, f"frame {frame}")
            checked += 1
        self.assertGreater(checked, 10)
        # nothing else changed: every other object is byte for byte the source's
        before = named_objects(self.raw)
        for name, node in named_objects(saved).items():
            if name != self.name_of(obj):
                old = before[name]
                self.assertEqual(saved[node.offset:node.offset + node.size], self.raw[old.offset:old.offset + old.size], name)

    def plain_object(self):
        plain = [obj for obj in self.meshes if classify(self.node_of(obj), self.raw) in ("object", "simple", "legacy_simple")
                 and not any(c.identifier == b"MODULEDT" for c in walk_tree(self.node_of(obj)))]
        self.assertTrue(plain, "Genshd1 has plain placed objects")
        return plain[0]

    def key_a_move(self, obj, linear):
        scene = bpy.context.scene
        start = obj.location.copy()
        obj.keyframe_insert("location", frame=scene.frame_start)
        obj.location = start + type(start)((2000 * self.record["scale"], 0, 0))   # 2 m: the import scale is Blender units per millimetre
        obj.keyframe_insert("location", frame=scene.frame_start + 60)
        if linear:
            for fc in iter_fcurves(obj.animation_data.action):
                for kp in fc.keyframe_points:
                    kp.interpolation = 'LINEAR'
        return start

    def test_3_a_plain_object_keyed_becomes_a_track_object_waiting_for_a_trigger(self):
        scene = bpy.context.scene
        obj = self.plain_object()
        start = self.key_a_move(obj, linear=True)
        try:
            saved, _, words = export_with_words(scene, self.text)
        finally:
            obj.animation_data_clear()
            obj.location = start
        self.assertTrue(any(obj.name in w and "now a Track object" in w for w in words), words)
        self.assertFalse(any(obj.name in w and "ease" in w for w in words), words)
        written = named_objects(saved)[self.name_of(obj)]
        tracks = [c for c in written.children if c.identifier == b"OBJTRAK2"]
        self.assertEqual(len(tracks), 1)
        track = read_track(saved, tracks[0])
        self.assertEqual(track.flags & (tm.FLAG_LOOP | tm.FLAG_PLAYING_AT_START | tm.FLAG_BACK_AND_FORTH), 0)
        # bit 31, so the game's reader takes the turns as written (without it, it rewrites them as an old track's: chunk_object.cpp:1045)
        self.assertTrue(track.flags & 0xFFFFFFFF & tm.FLAG_QUAT_SORTED)
        self.assertEqual(len(track.sections), 1)   # two LINEAR keys: one section
        self.assertEqual(track.sections[0].time, 65536)
        strategies = [n for n in walk_tree(written) if n.identifier == b"AVPSTRAT"]
        self.assertEqual(struct.unpack_from("<i", saved, strategies[0].offset + 20)[0], 72)

    def test_3b_eased_keys_are_still_one_section_and_the_report_says_so(self):
        # the owner: the keys are the poses, the game interpolates. Blender's default keys ease; the game can't ease inside a section, so
        # the two key poses are one section at a steady speed, and the report says Blender eases where the game won't
        scene = bpy.context.scene
        obj = self.plain_object()
        start = self.key_a_move(obj, linear=False)
        try:
            saved, _, words = export_with_words(scene, self.text)
        finally:
            obj.animation_data_clear()
            obj.location = start
        self.assertTrue(any(obj.name in w and "eases" in w and "Linear" in w for w in words), words)
        track = read_track(saved, [c for c in named_objects(saved)[self.name_of(obj)].children if c.identifier == b"OBJTRAK2"][0])
        self.assertEqual(len(track.sections), 1)

    def test_5_scale_keys_are_said_not_dropped(self):
        # a game track only moves and turns an object: scale keys can't be in it. Its move is still exported, and the report says the
        # scale isn't, by name (Bishop's rule, 11-29: what can't be exported is said, never dropped silently)
        scene = bpy.context.scene
        obj = self.plain_object()
        start, size = self.key_a_move(obj, linear=True), obj.scale.copy()
        obj.keyframe_insert("scale", frame=scene.frame_start)
        obj.scale = size * 2
        obj.keyframe_insert("scale", frame=scene.frame_start + 60)
        try:
            saved, _, words = export_with_words(scene, self.text)
        finally:
            obj.animation_data_clear()
            obj.location, obj.scale = start, size
        self.assertTrue(any(obj.name in w and "scale" in w and "not exported" in w for w in words), words)
        written = named_objects(saved)[self.name_of(obj)]
        self.assertTrue([c for c in written.children if c.identifier == b"OBJTRAK2"], "its move is still its track")

    def test_6_keys_that_cant_be_a_track_are_said_and_the_rest_exports(self):
        # two keys a hair apart: shorter than the game's shortest section (track_math.SHORTEST_SECTION). The fit refuses it; the export
        # says so by name and still writes the level, that object as it was
        scene = bpy.context.scene
        obj = self.plain_object()
        start = obj.location.copy()
        obj.keyframe_insert("location", frame=scene.frame_start)
        obj.location = start + type(start)((2000 * self.record["scale"], 0, 0))
        obj.keyframe_insert("location", frame=scene.frame_start + 0.01)
        try:
            saved, _, words = export_with_words(scene, self.text)
        finally:
            obj.animation_data_clear()
            obj.location = start
        self.assertTrue(any(obj.name in w and "can't be written as a game track" in w for w in words), words)
        name = self.name_of(obj)
        node, old = named_objects(saved)[name], named_objects(self.raw)[name]
        self.assertEqual(saved[node.offset:node.offset + node.size], self.raw[old.offset:old.offset + old.size], "that object as it was")

    def test_7_keys_too_far_apart_are_said_and_the_rest_exports(self):
        # Vasquez's MEDIUM on 8a373eb, its export half: Export samples his motion frame by frame between his keys, so keys an hour apart
        # would be sampled for an hour. Keys spanning more than a track may last (track_math.MOST_TRACK_SECONDS) are named, not sampled
        scene = bpy.context.scene
        obj = self.plain_object()
        start = obj.location.copy()
        obj.keyframe_insert("location", frame=scene.frame_start)
        obj.location = start + type(start)((2000 * self.record["scale"], 0, 0))
        obj.keyframe_insert("location", frame=scene.frame_start + (tm.MOST_TRACK_SECONDS + 1) * FPS)
        try:
            started = time.perf_counter()
            saved, _, words = export_with_words(scene, self.text)
            took = time.perf_counter() - started
        finally:
            obj.animation_data_clear()
            obj.location = start
        self.assertTrue(any(obj.name in w and "can't be written as a game track" in w and "more than the" in w for w in words), words)
        self.assertLess(took, 30.0, "named before any sampling")

    def test_9_a_scene_rate_over_120_writes_no_track_and_costs_nothing(self):
        # Vasquez's MEDIUM 1 on 1959c98, its Export half: _fitted bounded the keys' span in SECONDS, but _samples sets every FRAME between
        # them, and Blender takes a frame rate up to 32,767 with a base down to 0.00001 (3.28e9 a second): keys 300,000 frames apart then
        # read as a twentieth of a second, under both bounds, and were sampled frame by frame. A scene over 120 a second (the import's top
        # rate) writes no track, in words, at once
        scene = bpy.context.scene
        obj = self.plain_object()
        start, base = obj.location.copy(), scene.render.fps_base
        scene.render.fps_base = 0.00001
        obj.keyframe_insert("location", frame=scene.frame_start)
        obj.location = start + type(start)((2000 * self.record["scale"], 0, 0))
        obj.keyframe_insert("location", frame=scene.frame_start + 300000)
        try:
            started = time.perf_counter()
            saved, _, words = export_with_words(scene, self.text)
            took = time.perf_counter() - started
        finally:
            scene.render.fps_base = base
            obj.animation_data_clear()
            obj.location = start
        self.assertTrue(any(obj.name in w and "can't be written as a game track" in w and "frames a second" in w for w in words), words)
        self.assertLess(took, 30.0, f"refused before any sampling ({took:.1f} s)")

    def test_8_a_keyed_module_moved_says_its_move_is_not_kept(self):
        # Vasquez's SHOULD 1 on 8a373eb: Export judged every keyed object unmoved, but a module's keys are never written, so a keyed module
        # moved lost its move with no word; now its move is judged as any module's (its keys are still refused by name, test_4)
        scene = bpy.context.scene
        module = next(obj for obj in self.meshes if any(c.identifier == b"MODULEDT" for c in walk_tree(self.node_of(obj)))
                      and not obj.get(PROP))
        start = module.location.copy()
        module.keyframe_insert("location", frame=scene.frame_start)
        module.location.x += 1
        module.keyframe_insert("location", frame=scene.frame_start + 30)
        scene.frame_set(scene.frame_start + 30)   # where he left it: moved by its own keys
        try:
            saved, data, words = export_with_words(scene, self.text)
        finally:
            module.animation_data_clear()
            module.location = start
            scene.frame_set(scene.frame_start)
        self.assertTrue(any(module.name in w and "module can't move" in w for w in words), words)
        self.assertTrue(any(module.name in w and "transform ignored" in w for w in words), words)

    def test_4_a_keyed_module_is_refused_by_name(self):
        scene = bpy.context.scene
        module = [obj for obj in self.meshes if any(c.identifier == b"MODULEDT" for c in walk_tree(self.node_of(obj)))][0]
        start = module.location.copy()
        module.keyframe_insert("location", frame=scene.frame_start)
        module.location.x += 1
        module.keyframe_insert("location", frame=scene.frame_start + 30)
        try:
            saved, data, words = export_with_words(scene, self.text)
        finally:
            module.animation_data_clear()
            module.location = start
        self.assertTrue(any(module.name in w and "module can't move" in w for w in words), words)
        before = named_objects(self.raw)
        changed = [name for name, node in named_objects(saved).items()
                   if name not in before or saved[node.offset:node.offset + node.size] != self.raw[before[name].offset:before[name].offset + before[name].size]]
        self.assertEqual(saved, self.raw, f"changed objects {changed}; words {words}")


try:
    if __name__ == "__main__":
        result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(TrackExport))
        if not result.wasSuccessful():
            raise AssertionError("Track export proof failed")
        print("TRACK EXPORT PASS; session log:", session_log.path(), flush=True)
finally:
    addon.unregister()
