# SPDX-License-Identifier: GPL-3.0-or-later
"""The owner's "hello" level, made from zero through OUR operators only (scratch/ui.py), as it was made on 2026-11-21 with AdiJager's
add-on (the team notes: tools/vasquez/blendavp/hello-world.py and hello-sp.py): one 10 x 8 x 4 m room with the same three game textures
(floor pred_orange_floor_test01, walls pred_star_wall_test01, ceiling area52's medceil), a point light 3 m up, the World's ambient
(0.3 grey, strength 1), the Global Generator Data, and a start:
- hello.rif: a multiplayer start;
- hello_sp.rif: that start removed and a single-player start placed instead (as 11-21's hello-sp.py did).
Used by the scene proofs that check what Export From Scratch writes (tests/test_scratch_hello_tree.py). It writes only the two .rif
files, into the proof folder it's given.
"""

from pathlib import Path

import bpy

# 11-21's three, by their whole names as its BMPNAMES spells them (Vasquez, P5 NIT 1: "medceil" alone could be any level's)
PICKS = {"floor": r"mission pack\envrnmts\predship\pred_orange_floor_test01.rim",
         "walls": r"mission pack\envrnmts\predship\pred_star_wall_test01.rim",
         "ceiling": r"envrnmts\area52\medceil.rim"}


def _pick(names, logical):
    """The packs' own name for that texture: the one that is `logical` under graphics, whatever its capitals."""
    found = [name for name in names if name.lower() in (logical, "graphics\\" + logical)]
    if len(found) != 1:
        raise AssertionError(f"the packs give {len(found)} textures named {logical!r}")
    return found[0]


def set_hello_world(scene):
    """The World's ambient as 11-21 set it: its Background node, 0.3 grey, strength 1 (AdiJager's export reads that node; world.color,
    the viewport's, isn't read: 2026-11-28's first run set only that, and the level came out at Blender's default 0.05 grey, 13/255).
    The testbase maker (tests/_scratch_testbase.py) uses it too."""
    world = scene.world or bpy.data.worlds.new("World")
    scene.world = world
    world.use_nodes = True
    background = next(node for node in world.node_tree.nodes if node.type == "BACKGROUND")
    background.inputs["Color"].default_value = (0.3, 0.3, 0.3, 1.0)
    background.inputs["Strength"].default_value = 1.0


def make_hello(data, proof):
    """Both hello levels, made in the current (emptied) scene; returns ({slot: texture name}, hello.rif path, hello_sp.rif path)."""
    scene = bpy.context.scene
    for obj in list(scene.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    settings = scene.avp_scratch
    settings.game_data = str(data)
    assert bpy.ops.avp_blender_plugin.scratch_load_textures() == {'FINISHED'}
    names = [item.name for item in settings.textures]
    picks = {slot: _pick(names, logical) for slot, logical in PICKS.items()}

    scene.cursor.location = (0.0, 0.0, 0.0)
    assert bpy.ops.avp_blender_plugin.scratch_place_room(width=10.0, depth=8.0, height=4.0) == {'FINISHED'}
    for slot, name in picks.items():
        setattr(settings, slot, name)
        assert bpy.ops.avp_blender_plugin.scratch_set_texture(slot=slot.upper()) == {'FINISHED'}, slot

    lamp = bpy.data.objects.new("hello_light", bpy.data.lights.new("hello_light", 'POINT'))
    lamp.data.energy = 2000.0
    lamp.location = (0.0, 0.0, 3.0)
    scene.collection.objects.link(lamp)
    set_hello_world(scene)

    scene.cursor.location = (0.0, 0.0, 0.5)
    assert bpy.ops.avp_blender_plugin.scratch_global_generator() == {'FINISHED'}
    assert bpy.ops.avp_blender_plugin.scratch_mp_start() == {'FINISHED'}
    mp = bpy.context.active_object
    assert bpy.ops.avp_blender_plugin.scratch_validate() == {'FINISHED'}
    hello = Path(proof) / "hello.rif"
    assert bpy.ops.avp_blender_plugin.scratch_export(filepath=str(hello)) == {'FINISHED'}

    bpy.data.objects.remove(mp, do_unlink=True)
    scene.cursor.location = (0.0, 0.0, 0.5)
    assert bpy.ops.avp_blender_plugin.scratch_player_start() == {'FINISHED'}
    assert bpy.ops.avp_blender_plugin.scratch_validate() == {'FINISHED'}
    hello_sp = Path(proof) / "hello_sp.rif"
    assert bpy.ops.avp_blender_plugin.scratch_export(filepath=str(hello_sp)) == {'FINISHED'}
    return picks, hello, hello_sp
