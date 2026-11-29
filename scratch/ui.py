# SPDX-License-Identifier: GPL-3.0-or-later
"""A level from zero, in OUR plugin's UI (the owner, 2026-11-28: "I need to make a map from zero to fully test"; Drake's design,
the team notes: director/design-drake-blendavp-scratch-export.md, piece P3; written by Frost).

What this file gives the artist:
  - the "AvP: New level" section in the 3D view's AvP tab (the N panel), and Add > AvP in the 3D view;
  - Place Room: a box module (10 x 8 x 4 m unless asked otherwise) with its faces turned inward, so you stand inside it, and three
    material slots, Floor, Walls and Ceiling;
  - each slot's game texture, chosen from the game's own texture packs, read in memory (memory_textures.py: nothing is ever unpacked
    to disk, so no name inside a pack can steer a file);
  - Player Start (single player, one a level), Multiplayer Start (as many as wanted) and Global Generator Data (one a level);
  - Validate Level and Export From Scratch: AdiJager's own from-scratch writer, ported word for word from his BlendAvP by
    tools/port_blendavp.py (scratch/rif/: the writer; scratch/blender/: the pieces of his operators.py, placeables.py and sounds.py that
    read a scene for it). Nothing of his is edited by hand: this file is the edge where his code meets ours.

How the two meet:
  - each material names its game texture in "RIM_PATH", with an image node holding the texture: what his _material_texture_path and
    _material_image_size read;
  - each object we place carries his own properties (_his_schema: rif_object_type MODULE on a room; his placeable kind, and the player
    start's marker, on the starts and the generator): what his _gather_meshes, _resolve_player_start, _collect_spawns and
    _collect_global_generator read;
  - export_level() makes the calls his RIF_OT_export._export_level makes (his operators.py:390-545 at e637f19), in his order, with
    hello's settings fixed (no global scale, prelight on, runtime lights on, link mode AUTO, no shape-flags override) and the kinds a new
    level has none of yet (waypoints, sounds, paths, switches...) left out: Open Inteng places those on his path.
"""

import os
import re

import bpy
from bpy_extras.io_utils import ExportHelper

from ..materials import _new_principled
from ..memory_textures import MemoryTextures
from . import geometry
from .blender import export as _his
from .blender import placeables as _his_placeables
from .rif import lighting as _his_lighting
from .rif.builder import build_rif_level

# The owner's Steam copy, the usual place of the game's data (the importer's default too, operator.py STEAM_AVP)
STEAM_AVP = r"C:\Program Files (x86)\Steam\steamapps\common\Aliens versus Predator Classic"

# What each object we place is, kept on the object (an ID property), so the panel and the checks know it without guessing. The key starts
# with the add-on's id, avp_blender_plugin_, as every key we write does, so it never meets a key of the original BlendRIF's on the same
# object (the gate's identity case refuses any other; Bishop's ruling on Dietrich's MUST 2, 2026-11-29: rename, never loosen the gate)
KIND = "avp_blender_plugin_scratch_kind"
# The key's old name: the .blends saved with a test build of 1.0.0-alpha.6 carry it. It is only READ, never written, so the rooms, doors
# and markers in those .blends are still known; what is placed now gets the new key alone
OLD_KIND = "avp_scratch_kind"


def kind_of(obj):
    """What an object we placed is (ROOM, DOOR_LEAF, ...): the new key, or on a .blend saved before the rename the old one. None for no
    object, for an object we didn't place, and for a value that isn't a word (a .blend is outside input: anyone can type a property in)."""
    kind = obj.get(KIND, obj.get(OLD_KIND)) if obj is not None else None
    return kind if isinstance(kind, str) else None
ROOM, PLAYER_START, MP_START, GENERATOR = "ROOM", "PLAYER_START", "MP_START", "GLOBAL_GENERATOR"
CORRIDOR, DOOR, DOOR_LEAF = "CORRIDOR", "DOOR", "DOOR_LEAF"   # milestone 2 (M2-2, M2-3)
ALIEN_GENERATOR = "ALIEN_GENERATOR"                            # milestone 2 (M2-6 (a))

# The material slots, in slot order: a room's and a corridor's three (scratch/geometry.py FLOOR, WALL, CEILING), a door's one
SLOTS = (("FLOOR", "Floor"), ("WALLS", "Walls"), ("CEILING", "Ceiling"))
DOOR_SLOTS = (("DOOR", "Door"),)
SLOTS_OF = {ROOM: SLOTS, CORRIDOR: SLOTS, DOOR: DOOR_SLOTS}

# The material property AdiJager's writer reads for a slot's texture (his rif/texture_library.py RIM_PATH_PROP)
RIM_PATH = "RIM_PATH"

# Bounds on what an artist can ask for (Tao 3: every value from outside is checked)
ROOM_SIZE_MIN = 0.5      # metres
ROOM_SIZE_MAX = 200.0    # metres: a big hangar is ~60 m
MAX_TEXTURE_NAMES = 5000  # the game ships ~1,000 textures in all

# The texture packs read for this session's levels, by game folder: each one only indexes the packs' directories until a texture is
# picked, and a picked texture is decoded once and kept as a packed image
_packs = {}


def clear_packs():
    """Forget the packs read (a new file is opened, or the add-on is turned off). Images already in the file stay."""
    _packs.clear()


def _game_folder(settings):
    """The game data folder to read, checked: typed by the artist, or the Steam copy when nothing is typed."""
    folder = bpy.path.abspath(settings.game_data) if settings.game_data else STEAM_AVP
    folder = os.path.abspath(folder)
    if not os.path.isdir(os.path.join(folder, "fastfile")):
        raise ValueError(f"No game data here (it needs a fastfile folder): {folder}")
    return folder


def _is_environment_texture(key):
    """A texture made for levels' walls and floors: the game keeps them under graphics/envrnmts (and the mission pack's)."""
    return key.startswith("graphics/envrnmts/") or key.startswith("graphics/mission pack/envrnmts/")


# Our kinds -> his placeable kinds (placeables.py KIND_*), for the objects that are his placeables
_HIS_KIND = {PLAYER_START: _his_placeables.KIND_PLAYER_START_SP, MP_START: _his_placeables.KIND_PLAYER_START_MP,
             GENERATOR: _his_placeables.KIND_GLOBAL_GENERATOR,
             # his "NPC Generator" (placeables.py "gen_weighted"): a type-0 generator; with its weights left at zero (his defaults) the
             # game makes the level's default creature, aliens by the Global Generator Data (object_setup.cpp:3262-3335 at 0a57a97d)
             ALIEN_GENERATOR: _his_placeables.KIND_WEIGHTED}


def _his_schema(obj, kind):
    """Give an object AdiJager's own properties, as his own Add > AvP entries set them (his placeables.py _make_operator, :3001-3260
    at e637f19), so his collectors find it when exporting. A room is geometry, not a placeable: it's a module by its object type.
    The single-player start also carries his older marker, which is what his _resolve_player_start looks for."""
    if kind in (ROOM, CORRIDOR):
        obj.rif_object_type = 'MODULE'
        return
    if kind == DOOR:
        # his Door (placeables.py "module_door": a module with rif_module_door on). Its settings are registered inside his
        # register_placeables(), which the port brings in with Drake's M2-1; until it does, the door is a plain module, and the panel
        # says so (door_settings_ready).
        # SHUT and UNLOCKED, opening when someone walks up to it (the owner's ruling, 11-28 16:4x). His own Add > AvP > Door makes it
        # open, and his Locked defaults to on, and a locked door ignores "Opens on approach" (Objsetup.cpp:1831, 1919): it would sit
        # still until a switch opened it. All three can be changed in the N panel.
        obj.rif_object_type = 'MODULE'
        if door_settings_ready():
            obj.rif_module_door = True
            obj.rif_module_door_open = False
            obj.rif_module_door_locked = False
            obj.rif_module_door_proximity = True
        return
    his = _HIS_KIND[kind]
    obj[_his_placeables.PLACEABLE_PROP] = his
    obj.rif_placeable.kind = his
    obj.rif_placeable.npc_type = "0"
    if kind == PLAYER_START:
        obj[_his.MARKER_PROP] = _his.PLAYER_START_MARKER
    if kind == MP_START:
        obj.rif_placeable.race_alien = False   # his preset: Marine + Predator, the commonest in retail


# His door's settings the N panel shows, in his names (his builder.py _build_door_strategy reads each, with a default)
DOOR_SETTINGS = ("rif_module_door_open", "rif_module_door_locked", "rif_module_door_proximity", "rif_module_door_open_seconds",
                 "rif_module_door_close_seconds")


def door_settings_ready():
    """Whether his door's settings are registered: they come with his register_placeables() lines, through the port (Drake's M2-1)."""
    return all(hasattr(bpy.types.Object, name) for name in ("rif_module_door",) + DOOR_SETTINGS)


def _shell_kind(obj):
    """ROOM, CORRIDOR or DOOR for a shell we placed (one with texture slots), else None."""
    kind = kind_of(obj)
    return kind if kind in SLOTS_OF else None


def _rooms_kind(obj):
    return _shell_kind(obj) in (ROOM, CORRIDOR)


# --------------------------------------------------------------------------------------------------------------------------------
# Settings kept with the scene
# --------------------------------------------------------------------------------------------------------------------------------

class AVP_SCRATCH_TextureName(bpy.types.PropertyGroup):
    """One game texture the picker offers. Its name is the game's own path, as the pack spells it."""


class AVP_SCRATCH_LevelSettings(bpy.types.PropertyGroup):
    game_data: bpy.props.StringProperty(
        name="Game data", subtype='DIR_PATH', default="",
        description="The game's folder, holding fastfile (only read). Empty: the Steam copy")
    textures: bpy.props.CollectionProperty(type=AVP_SCRATCH_TextureName)
    floor: bpy.props.StringProperty(name="Floor", description="The floor's game texture")
    walls: bpy.props.StringProperty(name="Walls", description="The walls' game texture")
    ceiling: bpy.props.StringProperty(name="Ceiling", description="The ceiling's game texture")
    door: bpy.props.StringProperty(name="Door", description="The door's game texture (its slab and its leaf share it)")


# --------------------------------------------------------------------------------------------------------------------------------
# Operators
# --------------------------------------------------------------------------------------------------------------------------------

class AVP_SCRATCH_OT_load_textures(bpy.types.Operator):
    """Read the list of the game's level textures from its packs, in memory (nothing is unpacked)"""
    bl_idname = "avp_blender_plugin.scratch_load_textures"
    bl_label = "Load Game Textures"
    bl_options = {'REGISTER'}

    def execute(self, context):
        settings = context.scene.avp_scratch
        try:
            folder = _game_folder(settings)
            packs = _packs.get(folder) or MemoryTextures(folder)
        except (OSError, ValueError, UnicodeDecodeError) as error:
            self.report({'ERROR'}, f"The game's textures can't be read: {error}")
            return {'CANCELLED'}
        _packs[folder] = packs
        keys = sorted(key for key in packs.entries if _is_environment_texture(key))
        if not keys:
            self.report({'ERROR'}, f"No level textures in the packs of {folder}")
            return {'CANCELLED'}
        if len(keys) > MAX_TEXTURE_NAMES:
            self.report({'ERROR'}, f"{len(keys)} level textures is more than the game ships; not offered")
            return {'CANCELLED'}
        settings.textures.clear()
        for key in keys:
            settings.textures.add().name = packs.names.get(key, key)
        self.report({'INFO'}, f"{len(keys)} level textures ready")
        return {'FINISHED'}


def _mesh_from(name, shape):
    """A Blender mesh from scratch/geometry.py's (verts, faces, slots, uvs): each face's slot and its corners' UVs as made there."""
    verts, faces, slots, uvs = shape
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(v) for v in verts], [], [tuple(f) for f in faces])
    layer = mesh.uv_layers.new(name="UVMap")
    for polygon, slot, corner_uvs in zip(mesh.polygons, slots, uvs):
        polygon.material_index = slot
        for loop_index, uv in zip(polygon.loop_indices, corner_uvs):
            layer.data[loop_index].uv = uv
    mesh.update()
    return mesh


def _place_shell(context, name, kind, shape):
    """A placed room, corridor or door slab: its mesh, its slots' materials (each its own, so each takes its own texture), at the
    cursor, his properties on it, selected."""
    mesh = _mesh_from(name, shape)
    obj = bpy.data.objects.new(name, mesh)
    for _, label in SLOTS_OF[kind]:
        material = bpy.data.materials.new(f"{obj.name} {label}")
        _new_principled(material)
        mesh.materials.append(material)
    obj.location = context.scene.cursor.location
    obj[KIND] = kind
    _his_schema(obj, kind)
    context.collection.objects.link(obj)
    for other in context.selected_objects:
        other.select_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj
    return obj


_WALL_ITEMS = [("PX", "+X", "The wall at +X"), ("NX", "-X", "The wall at -X"), ("PY", "+Y", "The wall at +Y"),
               ("NY", "-Y", "The wall at -Y")]
_AXIS_ITEMS = [("X", "X", "Along X"), ("Y", "Y", "Along Y")]


class AVP_SCRATCH_OT_place_room(bpy.types.Operator):
    """Add a room: a box module you stand inside, with Floor, Walls and Ceiling slots for the game's textures, and doorways in
    the walls you choose (a hole the next room or a corridor joins, face to face)"""
    bl_idname = "avp_blender_plugin.scratch_place_room"
    bl_label = "Place Room"
    bl_options = {'REGISTER', 'UNDO'}

    width: bpy.props.FloatProperty(name="Width", default=10.0, min=ROOM_SIZE_MIN, max=ROOM_SIZE_MAX, unit='LENGTH')
    depth: bpy.props.FloatProperty(name="Depth", default=8.0, min=ROOM_SIZE_MIN, max=ROOM_SIZE_MAX, unit='LENGTH')
    height: bpy.props.FloatProperty(name="Height", default=4.0, min=ROOM_SIZE_MIN, max=ROOM_SIZE_MAX, unit='LENGTH')
    doorways: bpy.props.EnumProperty(name="Doorways", items=_WALL_ITEMS, options={'ENUM_FLAG'}, default=set(),
                                     description="The walls with a doorway in them")
    doorway_width: bpy.props.FloatProperty(name="Doorway width", default=2.0, min=ROOM_SIZE_MIN, max=ROOM_SIZE_MAX, unit='LENGTH')
    doorway_height: bpy.props.FloatProperty(name="Doorway height", default=3.0, min=ROOM_SIZE_MIN, max=ROOM_SIZE_MAX, unit='LENGTH')
    doorway_offset: bpy.props.FloatProperty(name="Doorway offset", default=0.0, min=-ROOM_SIZE_MAX, max=ROOM_SIZE_MAX, unit='LENGTH',
                                            description="How far the doorway's middle is from its wall's middle")

    def execute(self, context):
        try:
            holes = [geometry.doorway(wall, self.doorway_width, self.doorway_height, self.doorway_offset,
                                      self.width, self.depth, self.height) for wall in sorted(self.doorways)]
            shape = geometry.room(self.width, self.depth, self.height, holes)
        except geometry.ShapeRefused as why:
            self.report({'ERROR'}, f"This room can't be made: {why}")
            return {'CANCELLED'}
        _place_shell(context, "Room", ROOM, shape)
        return {'FINISHED'}


class AVP_SCRATCH_OT_place_corridor(bpy.types.Operator):
    """Add a corridor: a module you walk through, its two ends open whole, to join two rooms' doorways face to face"""
    bl_idname = "avp_blender_plugin.scratch_place_corridor"
    bl_label = "Place Corridor"
    bl_options = {'REGISTER', 'UNDO'}

    length: bpy.props.FloatProperty(name="Length", default=6.0, min=ROOM_SIZE_MIN, max=ROOM_SIZE_MAX, unit='LENGTH')
    width: bpy.props.FloatProperty(name="Width", default=2.0, min=ROOM_SIZE_MIN, max=ROOM_SIZE_MAX, unit='LENGTH')
    height: bpy.props.FloatProperty(name="Height", default=3.0, min=ROOM_SIZE_MIN, max=ROOM_SIZE_MAX, unit='LENGTH')
    along: bpy.props.EnumProperty(name="Along", items=_AXIS_ITEMS, default="X")

    def execute(self, context):
        try:
            shape = geometry.corridor(self.length, self.width, self.height, self.along)
        except geometry.ShapeRefused as why:
            self.report({'ERROR'}, f"This corridor can't be made: {why}")
            return {'CANCELLED'}
        _place_shell(context, "Corridor", CORRIDOR, shape)
        return {'FINISHED'}


class AVP_SCRATCH_OT_place_door(bpy.types.Operator):
    """Add a door: a solid slab module in a doorway, and its leaf, the same slab raised by its height, which is where the door goes
    when it opens (the game blends the two shapes corner for corner, so the leaf is made from the very same mesh)"""
    bl_idname = "avp_blender_plugin.scratch_place_door"
    bl_label = "Place Door"
    bl_options = {'REGISTER', 'UNDO'}

    thickness: bpy.props.FloatProperty(name="Thickness", default=2.0, min=ROOM_SIZE_MIN, max=ROOM_SIZE_MAX, unit='LENGTH')
    width: bpy.props.FloatProperty(name="Width", default=2.0, min=ROOM_SIZE_MIN, max=ROOM_SIZE_MAX, unit='LENGTH')
    height: bpy.props.FloatProperty(name="Height", default=3.0, min=ROOM_SIZE_MIN, max=ROOM_SIZE_MAX, unit='LENGTH')
    along: bpy.props.EnumProperty(name="Through", items=_AXIS_ITEMS, default="X",
                                  description="The way through the door: its thickness goes along it")

    def execute(self, context):
        try:
            shape = geometry.slab(self.thickness, self.width, self.height, self.along)
        except geometry.ShapeRefused as why:
            self.report({'ERROR'}, f"This door can't be made: {why}")
            return {'CANCELLED'}
        door = _place_shell(context, "Door", DOOR, shape)
        # the leaf: a copy of the slab's mesh (the same corners, in the same order, and the same materials), as a child of the door,
        # raised by its height; his exporter writes it into the door's shape as SHPMORPH > SUBSHAPE (his builder.py :961)
        leaf = bpy.data.objects.new(f"{door.name} leaf", door.data.copy())
        leaf.parent = door
        leaf.location = (0.0, 0.0, self.height)
        leaf[KIND] = DOOR_LEAF
        context.collection.objects.link(leaf)
        return {'FINISHED'}


class AVP_SCRATCH_OT_set_texture(bpy.types.Operator):
    """Give the active room's, corridor's or door's slot the game texture chosen above it"""
    bl_idname = "avp_blender_plugin.scratch_set_texture"
    bl_label = "Set"
    bl_options = {'REGISTER', 'UNDO'}

    slot: bpy.props.EnumProperty(items=[(key, label, "") for key, label in SLOTS + DOOR_SLOTS])

    @classmethod
    def poll(cls, context):
        return _shell_kind(context.active_object) is not None

    def execute(self, context):
        settings = context.scene.avp_scratch
        name = getattr(settings, self.slot.lower())
        # Only a name the packs offered: a typed name is never looked up
        if not name or name not in settings.textures:
            self.report({'ERROR'}, "Choose a texture from the list (Load Game Textures first)")
            return {'CANCELLED'}
        try:
            packs = _packs[_game_folder(settings)]
            image = packs.resolve(name, name, None).image
        except KeyError:
            self.report({'ERROR'}, "Load Game Textures again: this game folder's packs aren't read yet")
            return {'CANCELLED'}
        except (OSError, ValueError) as error:
            self.report({'ERROR'}, f"That texture can't be read: {error}")
            return {'CANCELLED'}
        slots = [key for key, _ in SLOTS_OF[_shell_kind(context.active_object)]]
        if self.slot not in slots:
            self.report({'ERROR'}, f"A {_shell_kind(context.active_object).lower()} has no {self.slot.lower()} slot")
            return {'CANCELLED'}
        index = slots.index(self.slot)
        materials = context.active_object.data.materials
        if index >= len(materials) or materials[index] is None:
            self.report({'ERROR'}, f"This one has no {self.slot.lower()} slot any more: place a new one")
            return {'CANCELLED'}
        material = materials[index]
        nodes, links, bsdf = _new_principled(material)
        node = nodes.new("ShaderNodeTexImage")
        node.image = image
        links.new(node.outputs["Color"], bsdf.inputs["Base Color"])
        material[RIM_PATH] = name
        return {'FINISHED'}


def _new_marker(context, name, kind, display):
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_type = display
    obj.location = context.scene.cursor.location
    obj[KIND] = kind
    _his_schema(obj, kind)
    context.collection.objects.link(obj)
    for other in context.selected_objects:
        other.select_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj
    return obj


def _count(context, kind):
    return sum(1 for obj in context.scene.objects if kind_of(obj) == kind)


class AVP_SCRATCH_OT_player_start(bpy.types.Operator):
    """Add the single-player start: where the level begins (one a level)"""
    bl_idname = "avp_blender_plugin.scratch_player_start"
    bl_label = "Player Start"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        if _count(context, PLAYER_START):
            self.report({'ERROR'}, "A level has one single-player start, and this one has it already")
            return {'CANCELLED'}
        _new_marker(context, "Player Start", PLAYER_START, 'ARROWS')
        return {'FINISHED'}


class AVP_SCRATCH_OT_mp_start(bpy.types.Operator):
    """Add a multiplayer start: one place a player can begin (a level may have many)"""
    bl_idname = "avp_blender_plugin.scratch_mp_start"
    bl_label = "Multiplayer Start"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        _new_marker(context, "Multiplayer Start", MP_START, 'SINGLE_ARROW')
        return {'FINISHED'}


class AVP_SCRATCH_OT_alien_generator(bpy.types.Operator):
    """Add an alien generator: aliens come from here, at the Global Generator Data's rate, while no player can see this room (a
    level may have many). It is his "NPC Generator" with no weights, so it makes the level's default creature, aliens; not his "Alien
    Drone", which is one alien placed when the level loads"""
    bl_idname = "avp_blender_plugin.scratch_alien_generator"
    bl_label = "Alien Generator"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        _new_marker(context, "Alien Generator", ALIEN_GENERATOR, 'SPHERE')
        return {'FINISHED'}


class AVP_SCRATCH_OT_global_generator(bpy.types.Operator):
    """Add the level's Global Generator Data: how its aliens come (one a level)"""
    bl_idname = "avp_blender_plugin.scratch_global_generator"
    bl_label = "Global Generator Data"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        if _count(context, GENERATOR):
            self.report({'ERROR'}, "A level has one Global Generator Data, and this one has it already")
            return {'CANCELLED'}
        _new_marker(context, "Global Generator Data", GENERATOR, 'CUBE')
        return {'FINISHED'}


# A level's name is its file's name, and a custom map's name follows THE GAME'S OWN RULE (avpx 3dc/custom_map_name.h at 0a57a97d,
# CustomMapName_IsSafe): 1 to 39 letters (kCustomMapNameMost: the game keeps 40 bytes for it), only letters, digits, spaces, "_", "-",
# "(" and ")", no space first or last, and not a name Windows keeps for a device. A name the game would leave out is refused here, with
# the reason, before a byte is written (Tao 3; Drake's catch on 6c32a85: 60 letters exported a level the game never loads)
LEVEL_NAME = re.compile(r"[A-Za-z0-9_()-](?:[A-Za-z0-9 _()-]{0,37}[A-Za-z0-9_()-])?")
DEVICE_NAME = re.compile(r"(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])", re.IGNORECASE)


def level_name_refusal(name):
    """Why the game wouldn't take this as a custom map's name, or None."""
    if not LEVEL_NAME.fullmatch(name):
        return ("1 to 39 letters, digits, spaces, _, -, ( and ) only, with no space first or last "
                "(the game's own rule for a custom map's name)")
    if DEVICE_NAME.fullmatch(name):
        return "a name Windows keeps for a device"
    return None


def mixed_starts_warning(context):
    """The words for a level holding a single-player start AND a multiplayer start, or None. By the game's own rule (avpx
    3dc/level_kind.h, LevelKind_Of) one multiplayer start makes a level a multiplayer one, and the single-player Custom maps page leaves
    it out without a word (custom_maps.cpp); Dietrich's game half found it on the first hello_sp (11-28: the page listed 0 maps)."""
    starts = [obj for obj in context.scene.objects if obj.get(_his_placeables.PLACEABLE_PROP) == _his_placeables.KIND_PLAYER_START_SP]
    multis = [obj for obj in context.scene.objects if obj.get(_his_placeables.PLACEABLE_PROP) == _his_placeables.KIND_PLAYER_START_MP]
    if starts and multis:
        # Bishop's words for mappers (11-28)
        return ("This level has a multiplayer start, so the game treats it as multiplayer only: it won't appear on the single-player "
                "Custom maps page. Remove the multiplayer starts for a single-player level.")
    return None


def export_level(operator, context, level_name):
    """The level in the scene as .rif bytes, or None (the reason reported): his _export_level's calls, in his order, for what a new
    level holds (rooms, starts, the Global Generator Data, lights and the World). His own warnings go to the operator as his do."""
    objs = _his._gather_meshes(context, False)
    if not objs and not _his._has_placeables(context):
        _his._report(operator, {"ERROR"}, "No room to export: Place Room first")
        return None
    player_start = _his._resolve_player_start(context)
    placed_specs = _his._collect_placed_objects(context, objs)
    tex_paths, bitmap_mapping = _his._build_bitmap_mapping(objs, [spec["mesh"] for spec in placed_specs])
    texture_sizes, unknown_sizes = _his._texture_size_table(objs, [spec["mesh"] for spec in placed_specs])
    if unknown_sizes:
        _his._report(operator, {"WARNING"}, f"{len(unknown_sizes)} slot(s) have no texture and are written as 128x128: "
                     + ", ".join(unknown_sizes[:4]) + (" ..." if len(unknown_sizes) > 4 else ""))
    hierarchy = _his._build_hierarchy(objs, "AUTO")
    visibility = _his._visibility_links(objs, "AUTO")
    _his._report_layout(operator, context, objs, hierarchy, visibility)
    placed_objs = [obj for obj in context.scene.objects if any(obj.data is spec["mesh"] for spec in placed_specs)]
    originals = _his._apply_bitmap_indices(objs + placed_objs, bitmap_mapping)
    try:
        world_colour, world_strength = _his._world_color_strength(context)
        if _his._scene_world(context) is not None:
            prelight_colour = _his_lighting.world_ambient_colour(world_colour, world_strength)
            ambient_level = _his_lighting.world_ambient_level(world_colour, world_strength)
        else:
            ambient_level = _his.AMBIENT_WITHOUT_WORLD
            prelight_colour = (ambient_level << 16) | (ambient_level << 8) | ambient_level
            _his._report(operator, {"WARNING"}, "No World in the scene, so the level has no ambient light "
                         f"(using {_his.AMBIENT_WITHOUT_WORLD}/255)")
        lights, skipped, dark = _his._collect_scene_lights(context, _his.DEFAULT_LIGHT_RANGE_MM / 1000.0)
        if skipped:
            _his._report(operator, {"WARNING"}, "Skipped unsupported light types: " + ", ".join(sorted(skipped)))
        if dark:
            _his._report(operator, {"WARNING"}, f"{dark} light(s) had zero Power and were ignored")
        object_intensities = _his._bake_object_lights(objs + placed_objs, lights, prelight_colour)
        by_name = {obj.name: object_intensities[index] for index, obj in enumerate(objs + placed_objs)
                   if index < len(object_intensities)}
        for spec in placed_specs:
            spec["prelight"] = by_name.get(spec["name"])
        _his._report_bake_quality(operator, object_intensities, prelight_colour, len(lights))
        spawns, skipped_spawns = _his._collect_spawns(context, objs)
        _his._report_spawns(operator, spawns, skipped_spawns)
        _his._report_player_start(operator, player_start, spawns)
        mixed = mixed_starts_warning(context)
        if mixed:
            _his._report(operator, {"WARNING"}, mixed)
        return build_rif_level(
            objs, level_name, texture_paths=tex_paths, texture_sizes=texture_sizes, player_start=player_start,
            hierarchy=hierarchy, visibility=visibility, global_scale=None, ambient=ambient_level, include_litscale=False,
            include_prelight=True, prelight_colour=prelight_colour, object_intensities=object_intensities, lights=lights,
            emit_runtime_lights=True, shape_flags_override=None, spawns=spawns,
            global_generator=_his._collect_global_generator(context), placed_objects=placed_specs,
            sound_directory=_his._sound_directory(context), envir=_his._envir_settings(context))
    finally:
        _his._restore_bitmap_indices(originals)


class AVP_SCRATCH_OT_validate(bpy.types.Operator):
    """Check the level: make it in memory, with every warning the export gives, and write nothing"""
    bl_idname = "avp_blender_plugin.scratch_validate"
    bl_label = "Validate Level"

    def execute(self, context):
        data = export_level(self, context, "validate")
        if data is None:
            return {'CANCELLED'}
        self.report({'INFO'}, f"The level can be exported ({len(data)} bytes); see any warnings above")
        return {'FINISHED'}


class AVP_SCRATCH_OT_export(bpy.types.Operator, ExportHelper):
    """Write the level made here as a .rif (its file name is the level's name)"""
    bl_idname = "avp_blender_plugin.scratch_export"
    bl_label = "Export From Scratch"
    filename_ext = ".rif"
    filter_glob: bpy.props.StringProperty(default="*.rif", options={'HIDDEN'})

    def execute(self, context):
        stem = os.path.splitext(os.path.basename(self.filepath))[0]
        why = level_name_refusal(stem)
        if why:
            self.report({'ERROR'}, f"{stem!r} can't be a level's name: {why}")
            return {'CANCELLED'}
        data = export_level(self, context, stem)
        if data is None:
            return {'CANCELLED'}
        # written beside it first, then put in its place in one step, so a write that fails halfway never leaves half a level where
        # the old one was (Vasquez's NIT on e9d7baa; ExportHelper's check_existing already asks before a level is replaced). The file
        # beside it is made new ("x": refused if one is there already), so a .partial this export didn't make (another export's, or
        # anyone's) is never written over, and only the one this export made is deleted if the write fails (Vasquez's NIT on 4b2e6ff)
        partial = self.filepath + ".partial"
        try:
            handle = open(partial, "xb")
        except FileExistsError:
            self.report({'ERROR'}, f"{os.path.basename(partial)} is there already (an export that stopped, or someone's file): "
                                   "it's left as it is; delete it, or export under another name")
            return {'CANCELLED'}
        except OSError as error:
            self.report({'ERROR'}, f"The level can't be written: {error}")
            return {'CANCELLED'}
        try:
            with handle:
                handle.write(data)
            os.replace(partial, self.filepath)
        except OSError as error:
            try:
                os.remove(partial)
            except OSError:
                pass
            self.report({'ERROR'}, f"The level can't be written: {error}")
            return {'CANCELLED'}
        self.report({'INFO'}, f"{stem}.rif written ({len(data)} bytes)")
        return {'FINISHED'}


# --------------------------------------------------------------------------------------------------------------------------------
# The N panel's section and the Add menu
# --------------------------------------------------------------------------------------------------------------------------------

PLACE = (AVP_SCRATCH_OT_place_room, AVP_SCRATCH_OT_place_corridor, AVP_SCRATCH_OT_place_door, AVP_SCRATCH_OT_player_start,
         AVP_SCRATCH_OT_mp_start, AVP_SCRATCH_OT_global_generator, AVP_SCRATCH_OT_alien_generator)


class AVP_SCRATCH_PT_new_level(bpy.types.Panel):
    bl_label = "AvP: New level"
    bl_idname = "AVP_SCRATCH_PT_new_level"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "AvP"

    def draw(self, context):
        layout = self.layout
        settings = context.scene.avp_scratch
        layout.prop(settings, "game_data")
        row = layout.row()
        row.operator(AVP_SCRATCH_OT_load_textures.bl_idname, icon='TEXTURE')
        row.label(text=f"{len(settings.textures)} textures")
        col = layout.column(align=True)
        for op in PLACE:
            col.operator(op.bl_idname)
        obj = context.active_object
        if kind_of(obj) == DOOR_LEAF and obj.parent is not None:
            obj = obj.parent   # a door's leaf: its door's settings and texture (they share it)
        kind = _shell_kind(obj)
        if kind:
            box = layout.box()
            box.label(text=f"{obj.name}'s textures")
            for index, (key, label) in enumerate(SLOTS_OF[kind]):
                row = box.row(align=True)
                row.prop_search(settings, key.lower(), settings, "textures", text=label)
                row.operator(AVP_SCRATCH_OT_set_texture.bl_idname, text="Set").slot = key
                material = obj.data.materials[index] if index < len(obj.data.materials) else None
                box.label(text=f"   now: {material.get(RIM_PATH, 'none') if material else 'no slot'}")
        if kind == DOOR:
            box = layout.box()
            box.label(text=f"{obj.name}, the door")
            if door_settings_ready():
                for name in DOOR_SETTINGS:
                    box.prop(obj, name)
            else:
                box.label(text="Its settings come with the port of his door (M2-1);")
                box.label(text="until then it exports as a plain module.")
        col = layout.column(align=True)
        col.operator(AVP_SCRATCH_OT_validate.bl_idname, icon='CHECKMARK')
        col.operator(AVP_SCRATCH_OT_export.bl_idname, icon='EXPORT')


class AVP_SCRATCH_MT_add(bpy.types.Menu):
    bl_label = "AvP"
    bl_idname = "AVP_SCRATCH_MT_add"

    def draw(self, context):
        for op in PLACE:
            self.layout.operator(op.bl_idname)
        self.layout.separator()
        self.layout.operator(AVP_SCRATCH_OT_validate.bl_idname, icon='CHECKMARK')
        self.layout.operator(AVP_SCRATCH_OT_export.bl_idname, icon='EXPORT')


def _add_menu(self, context):
    self.layout.menu(AVP_SCRATCH_MT_add.bl_idname, icon='MESH_CUBE')


classes = (AVP_SCRATCH_TextureName, AVP_SCRATCH_LevelSettings, AVP_SCRATCH_OT_load_textures, AVP_SCRATCH_OT_place_room,
           AVP_SCRATCH_OT_place_corridor, AVP_SCRATCH_OT_place_door, AVP_SCRATCH_OT_set_texture, AVP_SCRATCH_OT_player_start, AVP_SCRATCH_OT_mp_start, AVP_SCRATCH_OT_global_generator,
           AVP_SCRATCH_OT_alien_generator,
           AVP_SCRATCH_OT_validate, AVP_SCRATCH_OT_export, AVP_SCRATCH_PT_new_level, AVP_SCRATCH_MT_add)


# His settings groups, registered here as his register() did (his operators.register :3707-3716 and placeables.register_placeables
# :3936-4105 at e637f19): only the ones his collectors read. A group used inside another is registered first, and every one before
# register_properties(), whose rif_module_links is a CollectionProperty of ModuleLink (Drake's M2-1 note)
_HIS_CLASSES = (_his_placeables.AVP_SCRATCH_SwitchTarget, _his_placeables.AVP_SCRATCH_ModuleLink,
                _his_placeables.AVP_SCRATCH_PlaceableSettings, _his.AVP_SCRATCH_LightSettings)


def register_extras():
    """What register() adds besides the classes: the scene's settings, the Add menu entry, and his settings groups and properties."""
    bpy.types.Scene.avp_scratch = bpy.props.PointerProperty(type=AVP_SCRATCH_LevelSettings)
    for cls in _HIS_CLASSES:
        bpy.utils.register_class(cls)
    _his_placeables.register_properties()
    bpy.types.Object.rif_placeable = bpy.props.PointerProperty(type=_his_placeables.AVP_SCRATCH_PlaceableSettings)
    bpy.types.Object.rif_light = bpy.props.PointerProperty(type=_his.AVP_SCRATCH_LightSettings)
    bpy.types.VIEW3D_MT_add.append(_add_menu)


def unregister_extras():
    bpy.types.VIEW3D_MT_add.remove(_add_menu)
    del bpy.types.Object.rif_light
    del bpy.types.Object.rif_placeable
    _his_placeables.unregister_properties()
    for cls in reversed(_HIS_CLASSES):
        bpy.utils.unregister_class(cls)
    del bpy.types.Scene.avp_scratch
    clear_packs()
