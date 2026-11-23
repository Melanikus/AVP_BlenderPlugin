"""Headless real-level proof: THE LEVEL'S TRACKS PLAY 1:1 ON THEIR OWN OBJECTS (Frost, 2026-11-22; the owner: "I wanted those played ... and
I wanted a 1-1 time conversion based on track/anim length into blender keyframes").

On stock Genshd1 (27 tracks, 6 of them smooth: the team's tool stock-track-flags.cjs), imported the editable way (Strict Level
Import, Animate Level Tracks on):
- every object the game plays a track for is keyed, and nothing else: not a platform lift (the game reads only its travel), not a module;
- at frames spread over each track, each of a few of its points is where the GAME puts it: P + R x v, with v the point as the level stores
  it (its shape's SHPRAWVT) and P, R the game's own place and turn for that moment (track_math, the game's interpolation, linear or smooth),
  within the keys' promise (1 mm, plus 0.1 degree at the point's distance from the object's origin);
- the scene's first frame is the game's first frame, and the keys run at the game's time (fps x seconds).
This checks the import against the game's rule for a point, not against the import's own formula.
Run headlessly with -- <game data folder> (only read), as the other scene proofs, in a test profile. It writes only its own proof
folder, which it prints (tests/_proof_folder.py):
  blender -b --factory-startup --python-exit-code 1 --python tests/test_track_import.py -- <game data>
"""
import importlib.util
import json
import math
from pathlib import Path
import struct
import sys
import unittest

import bpy
from mathutils import Vector

sys.dont_write_bytecode = True
args = sys.argv[sys.argv.index("--") + 1:]
sys.path.insert(0, str(Path(__file__).resolve().parent))   # tests/: the proof folder helper
from _proof_folder import no_typed_proof_folder, proof_folder
no_typed_proof_folder(args, "-- <game-data-folder>")
DATA = Path(args[0])   # the game's data: only read
PROOF = proof_folder("track-import")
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
from avp_blender_plugin.raw_rif import source_from_text, walk_tree
from avp_blender_plugin.utils import apply_axis

FPS = 60
PLAYED = {"track", "destruct_track", "fan", "binary_switch", "multi_switch", "area_switch", "linked_switch"}


def game_track(raw, node):
    count = struct.unpack_from("<i", raw, node.offset + 12)[0]
    sections = []
    for i in range(count):
        at = node.offset + 16 + i * 76
        qs, qe = struct.unpack_from("<4f", raw, at), struct.unpack_from("<4f", raw, at + 16)
        ps, pe, off = (struct.unpack_from("<3i", raw, at + 32 + 12 * k) for k in range(3))
        time = struct.unpack_from("<i", raw, at + 68)[0]
        sections.append(tm.Section(tm.qnormal((qs[3],) + qs[:3]), tm.qnormal((qe[3],) + qe[:3]), ps, pe, off, time))
    flags, timer = struct.unpack_from("<2i", raw, node.offset + 16 + count * 76)
    return tm.Track(sections=sections, flags=flags, timer_start=timer)


class TrackImport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = PROOF / "track-import-session-logs"
        folder.mkdir(parents=True, exist_ok=True)
        session_log.open_in(str(folder))
        before = set(bpy.data.texts)
        assert bpy.ops.import_scene.avp_blender_plugin(
            filepath=str(DATA / "avp_rifs" / "Genshd1.RIF"), game_data=str(DATA), animate_objects=True,
            animation_fps=FPS) == {'FINISHED'}
        cls.text = next(iter(set(bpy.data.texts) - before))
        cls.raw, tree, cls.record = source_from_text(cls.text)
        cls.nodes = {node.offset: node for node in walk_tree(tree)}
        cls.scale = cls.record["scale"]
        cls.meshes = [obj for obj in bpy.context.scene.objects
                      if obj.get("avp_blender_plugin_source_text") == cls.text.name and obj.type == 'MESH'
                      and obj.get("avp_blender_plugin_object_chunk_offset") in cls.nodes
                      and obj.get("avp_blender_plugin_pose_target") is None]

    def played(self, obj):
        node = self.nodes[obj["avp_blender_plugin_object_chunk_offset"]]
        if any(child.identifier == b"MODULEDT" for child in walk_tree(node)) or classify(node, self.raw) not in PLAYED:
            return None
        tracks = [child for child in node.children or () if child.identifier == b"OBJTRAK2"]
        return tracks[0] if len(tracks) == 1 else None

    def test_exactly_the_played_tracks_are_keyed(self):
        keyed = {obj.name for obj in self.meshes if obj.animation_data and obj.animation_data.action}
        played = {obj.name for obj in self.meshes if self.played(obj) is not None}
        self.assertTrue(played, "Genshd1 has track objects")
        self.assertEqual(keyed, played)
        lifts = [obj for obj in self.meshes if classify(self.nodes[obj["avp_blender_plugin_object_chunk_offset"]], self.raw) == "lift"]
        self.assertTrue(lifts and not any(obj.animation_data and obj.animation_data.action for obj in lifts), "platform lifts are not keyed")

    def test_points_are_where_the_game_puts_them(self):
        scene = bpy.context.scene
        checked = smooth_seen = 0
        for obj in self.meshes:
            node = self.played(obj)
            if node is None:
                continue
            track = game_track(self.raw, node)
            record = json.loads(obj["avp_blender_plugin_track"])
            # flags as 32-bit numbers: bit 31 (QuatProblemSorted) is set on every stock track and on every track the import reads
            self.assertEqual((record["flags"] & 0xFFFFFFFF, record["timer_start"], record["fps"]),
                             ((track.flags | tm.FLAG_QUAT_SORTED) & 0xFFFFFFFF, track.timer_start, FPS))
            shape = self.nodes.get(obj.get("avp_blender_plugin_shape_chunk_offset"))
            points = [child for child in shape.children or () if child.identifier == b"SHPRAWVT"] if shape else []
            if len(points) != 1:
                continue
            stored = list(struct.iter_unpack("<3i", self.raw[points[0].offset + 12:points[0].offset + points[0].size]))
            if len(stored) != len(obj.data.vertices):
                continue
            smooth_seen += track.smooth
            picks = sorted({0, len(stored) // 2, len(stored) - 1})
            total = track.total_time()
            for frame in sorted({scene.frame_start + round(f * total / 65536 * FPS) for f in (0.0, 0.13, 0.37, 0.5, 0.71, 0.94, 1.0)}):
                time = track.timer_start + (frame - scene.frame_start) * 65536 / FPS
                if not 0 <= time <= total:
                    continue
                scene.frame_set(frame)
                place, turn = tm.track_pose(track, time)
                for i in picks:
                    game = [place[a] + tm.rotate(turn, stored[i])[a] for a in range(3)]
                    expected = Vector(apply_axis(*game)) * self.scale
                    got = obj.matrix_world @ obj.data.vertices[i].co
                    reach = math.dist(stored[i], (0, 0, 0))   # the point's distance from the object's own origin, which it turns about
                    allowed = (tm.TOLERANCE_MM + reach * math.tan(math.radians(tm.TOLERANCE_DEGREES))) * self.scale + 1e-4
                    self.assertLessEqual((got - expected).length, allowed,
                                         f"{obj.name} point {i} at frame {frame}: {tuple(got)} against the game's {tuple(expected)}")
                    checked += 1
        self.assertGreater(checked, 100)
        self.assertGreater(smooth_seen, 0, "a smooth track was checked too")


try:
    if __name__ == "__main__":
        result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(TrackImport))
        if not result.wasSuccessful():
            raise AssertionError("Track import proof failed")
        print("TRACK IMPORT PASS; session log:", session_log.path(), flush=True)
finally:
    addon.unregister()
