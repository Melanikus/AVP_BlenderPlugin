# SPDX-License-Identifier: GPL-3.0-or-later
"""The owner's "testbase" level (milestone 2, the team notes: director/design-dietrich-blendavp-m2.md), made from zero through OUR operators
only (scratch/ui.py): five modules in a row along x, each meeting the next face to face over y 3..5 m, z 0..3 m:

  a_room      x 0..10,  y 0..8, z 0..4   a 2 x 3 m doorway in its +x wall
  b_corridor  x 10..16, y 3..5, z 0..3   both ends open
  c_room      x 16..26, y 0..8, z 0..4   doorways in its -x and +x walls
  d_door      x 26..28, y 3..5, z 0..3   his Door: a solid slab, and its leaf (the same mesh, 3 m up), shut, unlocked, opens on approach
  e_room      x 28..38, y 0..8, z 0..4   a doorway in its -x wall, behind the door

Each room has hello's three textures (tests/_scratch_hello.py PICKS) and a point light 3 m up its middle; the World's ambient is hello's.
The Global Generator Data stands in e_room, behind the shut door: with the door shut, e_room is out of sight from the rooms before it,
so aliens can spawn there (his check; a generator always in sight never spawns). The names sort in the row's order, so the export's
AUTO tree gives each module the one before it as its parent.

Two files, by the game's rule:
- testbase.rif: two multiplayer starts, in a_room and c_room;
- testbase_sp.rif: those removed and one single-player start in a_room.
Used by tests/test_scratch_testbase.py. It writes only its .rif files, into the proof folder it's given.
"""

from pathlib import Path

import bpy

from _scratch_hello import PICKS, _pick, set_hello_world

# (name, operator, the cursor's point, the operator's settings): the boxes sit around the cursor in x and y, the floor at its z
# (scratch/geometry.py THE BOX)
ROW = (
    ("a_room", "scratch_place_room", (5.0, 4.0, 0.0), dict(width=10.0, depth=8.0, height=4.0, doorways={'PX'})),
    ("b_corridor", "scratch_place_corridor", (13.0, 4.0, 0.0), dict(length=6.0, width=2.0, height=3.0, along='X')),
    ("c_room", "scratch_place_room", (21.0, 4.0, 0.0), dict(width=10.0, depth=8.0, height=4.0, doorways={'NX', 'PX'})),
    ("d_door", "scratch_place_door", (27.0, 4.0, 0.0), dict(thickness=2.0, width=2.0, height=3.0, along='X')),
    ("e_room", "scratch_place_room", (33.0, 4.0, 0.0), dict(width=10.0, depth=8.0, height=4.0, doorways={'NX'})),
)
DOORWAY = dict(doorway_width=2.0, doorway_height=3.0, doorway_offset=0.0)   # each room's doorways: 2 x 3 m, in the wall's middle
ROOM_MIDDLES = {"a_room": (5.0, 4.0), "c_room": (21.0, 4.0), "e_room": (33.0, 4.0)}


def _place(operator, at, settings):
    bpy.context.scene.cursor.location = at
    assert getattr(bpy.ops.avp_blender_plugin, operator)(**settings) == {'FINISHED'}, operator
    return bpy.context.active_object


def _texture(obj, slots):
    """Give each of the active object's slots its texture (the operator works on the active object)."""
    bpy.context.view_layer.objects.active = obj
    for slot in slots:
        assert bpy.ops.avp_blender_plugin.scratch_set_texture(slot=slot) == {'FINISHED'}, (obj.name, slot)


def make_row(data):
    """The five modules, their textures, lights and World, and the generator, in the current (emptied) scene; returns
    ({slot: texture name}, {name: object})."""
    scene = bpy.context.scene
    for obj in list(scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    settings = scene.avp_scratch
    settings.game_data = str(data)
    assert bpy.ops.avp_blender_plugin.scratch_load_textures() == {'FINISHED'}
    names = [item.name for item in settings.textures]
    picks = {slot: _pick(names, logical) for slot, logical in PICKS.items()}
    for slot, name in picks.items():
        setattr(settings, slot, name)
    settings.door = picks["walls"]   # the door's slab and its leaf: the walls' texture

    made = {}
    for name, operator, at, extra in ROW:
        obj = _place(operator, at, dict(extra, **DOORWAY) if operator == "scratch_place_room" else extra)
        obj.name = name
        made[name] = obj
        _texture(obj, ("DOOR",) if operator == "scratch_place_door" else ("FLOOR", "WALLS", "CEILING"))
    door = made["d_door"]
    leaves = [child for child in door.children if child.type == 'MESH']
    assert len(leaves) == 1, f"Place Door made {len(leaves)} leaves"
    leaves[0].name = "d_door leaf"
    # his Door's preset is OPEN (Frost, 2026-11-28); testbase's is shut, so e_room is out of sight until it opens. And unlocked, so it
    # opens when someone walks up to it (his Locked defaults to on, and a locked door ignores "Opens on approach": placeables.py's
    # rif_module_door_locked); the walk through it is M2-6's
    door.rif_module_door_open = False
    door.rif_module_door_locked = False
    door.rif_module_door_proximity = True

    for name, (x, y) in ROOM_MIDDLES.items():
        lamp = bpy.data.objects.new(f"{name}_light", bpy.data.lights.new(f"{name}_light", 'POINT'))
        lamp.data.energy = 2000.0
        lamp.location = (x, y, 3.0)
        scene.collection.objects.link(lamp)
    set_hello_world(scene)

    scene.cursor.location = (33.0, 4.0, 0.5)
    assert bpy.ops.avp_blender_plugin.scratch_global_generator() == {'FINISHED'}
    return picks, made


def _export(proof, stem):
    assert bpy.ops.avp_blender_plugin.scratch_validate() == {'FINISHED'}, stem
    path = Path(proof) / f"{stem}.rif"
    assert bpy.ops.avp_blender_plugin.scratch_export(filepath=str(path)) == {'FINISHED'}, stem
    return path


def make_testbase(data, proof):
    """Both testbase levels; returns ({slot: texture name}, {name: object}, testbase.rif path, testbase_sp.rif path)."""
    picks, made = make_row(data)
    starts = []
    for x, y in (ROOM_MIDDLES["a_room"], ROOM_MIDDLES["c_room"]):
        bpy.context.scene.cursor.location = (x, y, 0.5)
        assert bpy.ops.avp_blender_plugin.scratch_mp_start() == {'FINISHED'}
        starts.append(bpy.context.active_object)
    testbase = _export(proof, "testbase")

    for start in starts:
        bpy.data.objects.remove(start, do_unlink=True)
    x, y = ROOM_MIDDLES["a_room"]
    bpy.context.scene.cursor.location = (x, y, 0.5)
    assert bpy.ops.avp_blender_plugin.scratch_player_start() == {'FINISHED'}
    testbase_sp = _export(proof, "testbase_sp")
    return picks, made, testbase, testbase_sp
