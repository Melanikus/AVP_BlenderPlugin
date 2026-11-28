# SPDX-License-Identifier: GPL-3.0-or-later
"""A level from zero, in OUR plugin's UI (the owner, 2026-11-28: "I need to make a map from zero to fully test"; Drake's design,
AvP-docs/director/design-drake-blendavp-scratch-export.md, piece P3; written by Frost).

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

import bmesh
import bpy
from bpy_extras.io_utils import ExportHelper

from ..materials import _new_principled
from ..memory_textures import MemoryTextures
from .blender import export as _his
from .blender import placeables as _his_placeables
from .rif import lighting as _his_lighting
from .rif.builder import build_rif_level

# The owner's Steam copy, the usual place of the game's data (the importer's default too, operator.py STEAM_AVP)
STEAM_AVP = r"C:\Program Files (x86)\Steam\steamapps\common\Aliens versus Predator Classic"

# What each object we place is, kept on the object (an ID property), so the panel and the checks know it without guessing
KIND = "avp_scratch_kind"
ROOM, PLAYER_START, MP_START, GENERATOR = "ROOM", "PLAYER_START", "MP_START", "GLOBAL_GENERATOR"

# The room's three material slots, in slot order
SLOTS = (("FLOOR", "Floor"), ("WALLS", "Walls"), ("CEILING", "Ceiling"))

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
             GENERATOR: _his_placeables.KIND_GLOBAL_GENERATOR}


def _his_schema(obj, kind):
    """Give an object AdiJager's own properties, as his own Add > AvP entries set them (his placeables.py _make_operator, :3001-3260
    at e637f19), so his collectors find it when exporting. A room is geometry, not a placeable: it's a module by its object type.
    The single-player start also carries his older marker, which is what his _resolve_player_start looks for."""
    if kind == ROOM:
        obj.rif_object_type = 'MODULE'
        return
    his = _HIS_KIND[kind]
    obj[_his_placeables.PLACEABLE_PROP] = his
    obj.rif_placeable.kind = his
    obj.rif_placeable.npc_type = "0"
    if kind == PLAYER_START:
        obj[_his.MARKER_PROP] = _his.PLAYER_START_MARKER
    if kind == MP_START:
        obj.rif_placeable.race_alien = False   # his preset: Marine + Predator, the commonest in retail


def _rooms_kind(obj):
    return obj is not None and obj.get(KIND) == ROOM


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


def _new_room_mesh(name, width, depth, height):
    """A box of the size asked, its floor at z 0, its faces turned inward, each face UV-mapped to the whole texture, and each
    face's material slot set by where it faces: up (the floor), down (the ceiling), else a wall."""
    bm = bmesh.new()
    try:
        bmesh.ops.create_cube(bm, size=1.0)
        for vert in bm.verts:
            vert.co.x *= width
            vert.co.y *= depth
            vert.co.z = (vert.co.z + 0.5) * height
        bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
        bm.normal_update()
        uv = bm.loops.layers.uv.new("UVMap")
        for face in bm.faces:
            face.material_index = 0 if face.normal.z > 0.5 else (2 if face.normal.z < -0.5 else 1)
            for loop, corner in zip(face.loops, ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))):
                loop[uv].uv = corner
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
    finally:
        bm.free()
    return mesh


class AVP_SCRATCH_OT_place_room(bpy.types.Operator):
    """Add a room: a box module you stand inside, with Floor, Walls and Ceiling slots for the game's textures"""
    bl_idname = "avp_blender_plugin.scratch_place_room"
    bl_label = "Place Room"
    bl_options = {'REGISTER', 'UNDO'}

    width: bpy.props.FloatProperty(name="Width", default=10.0, min=ROOM_SIZE_MIN, max=ROOM_SIZE_MAX, unit='LENGTH')
    depth: bpy.props.FloatProperty(name="Depth", default=8.0, min=ROOM_SIZE_MIN, max=ROOM_SIZE_MAX, unit='LENGTH')
    height: bpy.props.FloatProperty(name="Height", default=4.0, min=ROOM_SIZE_MIN, max=ROOM_SIZE_MAX, unit='LENGTH')

    def execute(self, context):
        mesh = _new_room_mesh("Room", self.width, self.depth, self.height)
        obj = bpy.data.objects.new("Room", mesh)
        for _, label in SLOTS:
            material = bpy.data.materials.new(f"{obj.name} {label}")
            _new_principled(material)
            mesh.materials.append(material)
        obj.location = context.scene.cursor.location
        obj[KIND] = ROOM
        _his_schema(obj, ROOM)
        context.collection.objects.link(obj)
        for other in context.selected_objects:
            other.select_set(False)
        obj.select_set(True)
        context.view_layer.objects.active = obj
        return {'FINISHED'}


class AVP_SCRATCH_OT_set_texture(bpy.types.Operator):
    """Give the active room's slot the game texture chosen above it"""
    bl_idname = "avp_blender_plugin.scratch_set_texture"
    bl_label = "Set"
    bl_options = {'REGISTER', 'UNDO'}

    slot: bpy.props.EnumProperty(items=[(key, label, "") for key, label in SLOTS])

    @classmethod
    def poll(cls, context):
        return _rooms_kind(context.active_object)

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
        index = [key for key, _ in SLOTS].index(self.slot)
        materials = context.active_object.data.materials
        if index >= len(materials) or materials[index] is None:
            self.report({'ERROR'}, f"This room has no {self.slot.lower()} slot any more: place a new room")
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
    return sum(1 for obj in context.scene.objects if obj.get(KIND) == kind)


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
        try:
            with open(self.filepath, "wb") as handle:
                handle.write(data)
        except OSError as error:
            self.report({'ERROR'}, f"The level can't be written: {error}")
            return {'CANCELLED'}
        self.report({'INFO'}, f"{stem}.rif written ({len(data)} bytes)")
        return {'FINISHED'}


# --------------------------------------------------------------------------------------------------------------------------------
# The N panel's section and the Add menu
# --------------------------------------------------------------------------------------------------------------------------------

PLACE = (AVP_SCRATCH_OT_place_room, AVP_SCRATCH_OT_player_start, AVP_SCRATCH_OT_mp_start, AVP_SCRATCH_OT_global_generator)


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
        if _rooms_kind(obj):
            box = layout.box()
            box.label(text=f"{obj.name}'s textures")
            for index, (key, label) in enumerate(SLOTS):
                row = box.row(align=True)
                row.prop_search(settings, key.lower(), settings, "textures", text=label)
                row.operator(AVP_SCRATCH_OT_set_texture.bl_idname, text="Set").slot = key
                material = obj.data.materials[index] if index < len(obj.data.materials) else None
                box.label(text=f"   now: {material.get(RIM_PATH, 'none') if material else 'no slot'}")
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
           AVP_SCRATCH_OT_set_texture, AVP_SCRATCH_OT_player_start, AVP_SCRATCH_OT_mp_start, AVP_SCRATCH_OT_global_generator,
           AVP_SCRATCH_OT_validate, AVP_SCRATCH_OT_export, AVP_SCRATCH_PT_new_level, AVP_SCRATCH_MT_add)


# His settings groups, registered here as his register() did (his operators.register :3707-3716 and placeables.register_placeables
# :3936-4105 at e637f19): only the ones his collectors read. A group used inside another is registered first.
_HIS_CLASSES = (_his_placeables.AVP_SCRATCH_SwitchTarget, _his_placeables.AVP_SCRATCH_PlaceableSettings, _his.AVP_SCRATCH_LightSettings)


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
