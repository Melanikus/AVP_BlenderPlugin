# SPDX-License-Identifier: GPL-3.0-or-later

"""Tracks written back on Export, with only the sections the game needs (Frost, 2026-11-22; the owner: "so I can edit anims/create anims (if
I added a keyframe and moved it already exports as a track object)", "fewest that match"; new tracks "wait for a trigger").

- A track as imported (track_import.py) whose keys, loop modifiers and ticks are untouched is written back byte for byte: nothing is done.
- An edited track: the object's motion is played in Blender frame by frame (scene.frame_set, so constraints and IK count), each frame turned
  back into the game's place and turn (the inverse of track_import.pose_matrix), and track_math.fit chooses the fewest sections whose play by
  the GAME's own interpolation stays within 0.5 mm and 0.1 degree of every frame (0.5 mm, so that rounding the pivots to whole game units
  keeps it within 1 mm). A track that was smooth is fitted smooth, unless linear needs fewer sections (the result says why). The ticks give
  the flags; the start time is the scene's first frame.
- A NEW track (an object that moves in Blender and has no track): the game's own kinds that play one get an OBJTRAK2 added; a plain or
  simple placed object becomes a Track object (strategy 72, the editor's own new-strategy bytes: model MakeNewStrategy, 32 bytes, kind at +8)
  with one. Its ticks start off: no Playing at start, no Loop (the owner: wait for a trigger). A module, or an object the game moves its own
  way (a door, a lift, a light...), is refused by name.
- What the game demands of what is written, at avpx 0de2af86 and in Rebellion's game: sections take at least 65 (a 0 hangs Rebellion's
  game), at most 5825 a track, pivots inside the level (|x|, |y|, |z| <= 2^24, chunk.hpp CheckPlace), unit turns.
"""

from __future__ import annotations

import json
import math
import struct

from mathutils import Matrix, Vector

from . import track_math as tm
from .avp_fields import classify
from .geometry import quat_to_mat
from .raw_rif import walk_tree
from .track_import import (PROP, TICKS, TRACK_KINDS, _AXIS, fingerprint, game_track, iter_fcurves, placement)

TRANSFORM_PATHS = {"location", "rotation_quaternion", "rotation_euler", "rotation_axis_angle", "scale", "delta_location",
                   "delta_rotation_quaternion", "delta_rotation_euler", "delta_scale"}
PLAIN_KINDS = {"object", "simple", "legacy_simple"}   # placed objects (no strategy, or a simple object, 62 or 53) that can become a Track object
FARTHEST = 1 << 24                          # chunk.hpp FarthestPlace
WRITE_MM = 0.5                              # the fit's own tolerance, so the pivots' rounding to whole units stays inside 1 mm
NEW_TRACK_STRATEGY = struct.pack("<8i", 0, 0, 72, 0, 0, 0, 0, 0)


def moving(obj):
    """True when the object's place, turn or size is keyed: it is a track object in Blender, and Export doesn't judge it as moved."""
    action = obj.animation_data.action if obj.animation_data else None
    return action is not None and any(fc.data_path in TRANSFORM_PATHS and len(fc.keyframe_points) for fc in iter_fcurves(action))


def flags_of(obj):
    return sum(flag for name, flag, _ in TICKS if obj.get(name, False))


def _key_span(obj):
    frames = [kp.co[0] for fc in iter_fcurves(obj.animation_data.action) if fc.data_path in TRANSFORM_PATHS for kp in fc.keyframe_points]
    return min(frames), max(frames)


def game_pose(matrix, head, scale, rest):
    """The game's (place, turn) for the object's Blender matrix: track_import.pose_matrix backwards."""
    relative = matrix @ rest.inverted()
    rotation = relative.to_3x3()
    rotation = Matrix([row.normalized() for row in rotation.transposed()]).transposed()   # drop any rounding off a pure turn
    to_blender = lambda point: (_AXIS @ Vector(point)) * scale
    place = _AXIS.inverted() @ ((relative.to_translation() + rotation @ to_blender(head.pos)) / scale)
    turn_matrix = _AXIS.inverted() @ rotation @ _AXIS @ quat_to_mat(*head.quat)
    return tuple(place), tm.quat_from_matrix([list(row) for row in turn_matrix])


def _samples(scene, obj, head, scale, rest, fps, first, last):
    frames = [first + k for k in range(int(math.floor(last - first)) + 1)]
    if frames[-1] < last:
        frames.append(last)
    out = []
    for frame in frames:
        whole = int(math.floor(frame))
        scene.frame_set(whole, subframe=frame - whole)
        place, turn = game_pose(obj.matrix_world.copy(), head, scale, rest)
        out.append((int(round((frame - first) * tm.FIXED / fps)), place, turn))
    return out


def payload(track):
    """OBJTRAK2's bytes (chunk_object.hpp:374-421): the count, 76 bytes a section, then flags and start time."""
    parts = [struct.pack("<i", len(track.sections))]
    for s in track.sections:
        pivots = [tuple(int(round(v)) for v in p) for p in (s.pivot_start, s.pivot_end, s.offset)]
        if any(abs(v) > FARTHEST for p in pivots for v in p):
            raise ValueError("a place on its track is outside the level (the game allows 2^24 from its middle)")
        parts.append(struct.pack("<4f", *tm.quat_to_file(tm.qnormal(s.quat_start))) + struct.pack("<4f", *tm.quat_to_file(tm.qnormal(s.quat_end)))
                     + struct.pack("<3i", *pivots[0]) + struct.pack("<3i", *pivots[1]) + struct.pack("<3i", *pivots[2])
                     + struct.pack("<2i", s.time, 0))
    parts.append(struct.pack("<2i", track.flags, track.timer_start))
    return b"".join(parts)


def _fitted(scene, obj, head, scale, rest, flags, smooth, hint_times, frame_zero):
    fps = scene.render.fps / scene.render.fps_base
    first, last = _key_span(obj)
    if last <= first:
        raise ValueError("its keys don't span any time")
    samples = _samples(scene, obj, head, scale, rest, fps, first, last)
    hint = [min(range(len(samples)), key=lambda k: abs(samples[k][0] - t)) for t in hint_times] if hint_times else None
    track = tm.fit(samples, smooth=smooth, flags=flags, millimetres=WRITE_MM, hint=hint)
    track.flags = (flags & ~tm.FLAG_SMOOTH) | (track.flags & tm.FLAG_SMOOTH)
    track.timer_start = max(0, min(track.total_time(), int(round((frame_zero - first) * tm.FIXED / fps))))
    return track


def plan_tracks(scene, original, tree, record, text, skipped, warnings):
    """({chunk offset: new payload}, {object chunk offset: chunk bytes to put in front of its children}, [objects whose layout changed])."""
    nodes = {node.offset: node for node in walk_tree(tree)}
    scale = record.get("scale")
    placements = record.get("placements", {})
    payloads, prepend, edited = {}, {}, []
    current = scene.frame_current, scene.frame_subframe
    try:
        for obj in sorted(scene.objects, key=lambda o: o.name):
            if obj.type != 'MESH' or obj.get("avp_blender_plugin_source_text") != text.name:
                continue
            offset = obj.get("avp_blender_plugin_object_chunk_offset")
            node = nodes.get(offset)
            record_words = obj.get(PROP)
            if record_words is None and not moving(obj):
                continue
            if node is None or node.identifier != b"RBOBJECT" or not isinstance(placements.get(str(offset)), dict):
                continue
            if record_words is not None and obj.get(PROP + "_fingerprint") == fingerprint(obj):
                continue   # untouched: its track is written back exactly as it was
            heads = [c for c in node.children or () if c.identifier == b"OBJHEAD1"]
            tracks = [c for c in node.children or () if c.identifier == b"OBJTRAK2"]
            if len(heads) != 1:
                skipped.append(f"{obj.name}: its placement can't be read, so its motion is not exported")
                continue
            head = placement(original, heads[0])
            rest = Matrix([placements[str(offset)]["matrix"][row * 4:row * 4 + 4] for row in range(4)])
            kind = classify(node, original)
            is_module = any(c.identifier == b"MODULEDT" for c in walk_tree(node))
            if record_words is not None:
                if not moving(obj):
                    skipped.append(f"{obj.name}: its keys were removed; its track is kept as it was (the game needs one for a "
                                   f"{kind.replace('_', ' ')})")
                    continue
                saved = json.loads(record_words)
                old = game_track(original, nodes[saved["chunk"]])
                hint, total = [0], 0
                for section in old.sections:
                    total += section.time
                    hint.append(total)
                track = _fitted(scene, obj, head, scale, rest, flags_of(obj), bool(obj.get(TICKS[3][0], False)),
                                hint, saved.get("frame_zero", scene.frame_start))
                payloads[saved["chunk"]] = payload(track)
                words = f"{obj.name}: its track written again, {len(track.sections)} section(s) (it had {len(old.sections)})"
                warnings.append(words + (f"; {track.note}" if track.note else ""))
                edited.append(obj)
                continue
            # a NEW track
            if is_module:
                skipped.append(f"{obj.name}: a module can't move in the game; its keys are not exported (make it a placed object in "
                               "Open Inteng to animate it)")
                continue
            if kind not in TRACK_KINDS | PLAIN_KINDS:
                skipped.append(f"{obj.name}: the game moves a {kind.replace('_', ' ')} its own way, so its keys are not exported")
                continue
            if tracks:
                skipped.append(f"{obj.name}: it has a track the game doesn't play for it; its keys are not exported")
                continue
            track = _fitted(scene, obj, head, scale, rest, flags_of(obj), bool(obj.get(TICKS[3][0], False)), None, scene.frame_start)
            chunk = b"OBJTRAK2" + struct.pack("<i", 12 + len(payload(track))) + payload(track)
            added = chunk
            if kind in PLAIN_KINDS:
                strategies = [c for c in walk_tree(node) if c.identifier == b"AVPSTRAT"]
                if strategies:
                    payloads[strategies[0].offset] = NEW_TRACK_STRATEGY
                else:
                    strategy = b"AVPSTRAT" + struct.pack("<i", 12 + len(NEW_TRACK_STRATEGY)) + NEW_TRACK_STRATEGY
                    added = b"OBJPRJDT" + struct.pack("<i", 12 + len(strategy)) + strategy + chunk
                warnings.append(f"{obj.name}: now a Track object, {len(track.sections)} section(s); it waits for a trigger unless "
                                "Playing at start is ticked" + (f"; {track.note}" if track.note else ""))
            else:
                warnings.append(f"{obj.name}: its new track, {len(track.sections)} section(s)" + (f"; {track.note}" if track.note else ""))
            prepend[node.offset] = added
            edited.append(obj)
    finally:
        scene.frame_set(current[0], subframe=current[1])
    return payloads, prepend, edited
