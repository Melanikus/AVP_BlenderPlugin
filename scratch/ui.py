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
  - Validate Level and Export From Scratch, shown but not usable yet: they wait on the from-scratch writer, which is ported from
    AdiJager's BlendAvP by tools/port_blendavp.py into scratch/rif/ (Drake's P2).

What it writes for that writer: each material names its game texture in "RIM_PATH" with an image node holding the texture, which is
what his _material_texture_path and _material_image_size read (operators.py at his e637f19), so his code is used as it is. The objects
get his own properties (rif_object_type and the rest) once his placeables are ported and registered: _his_schema below says where.
"""

import os

import bmesh
import bpy

from ..materials import _new_principled
from ..memory_textures import MemoryTextures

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


def _his_schema(obj, kind):
    """Give an object AdiJager's own properties, which his collectors read when exporting (operators.py _collect_spawns,
    _collect_global_generator; placeables.py: rif_object_type MODULE for a room, his start and generator kinds for the others).
    They exist only once his placeables are ported and registered (scratch/blender/, P3's second step); until then the object
    carries only our KIND, and Export From Scratch stays off."""
    if kind == ROOM and hasattr(bpy.types.Object, "rif_object_type"):
        obj.rif_object_type = 'MODULE'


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
        material = context.active_object.data.materials[index]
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


_WAITS = "Waits on the from-scratch writer (ported from AdiJager's BlendAvP into scratch/rif/, not in yet)"


class AVP_SCRATCH_OT_validate(bpy.types.Operator):
    """Check the level before export"""
    bl_idname = "avp_blender_plugin.scratch_validate"
    bl_label = "Validate Level"

    @classmethod
    def poll(cls, context):
        cls.poll_message_set(_WAITS)
        return False

    def execute(self, context):
        self.report({'ERROR'}, _WAITS)
        return {'CANCELLED'}


class AVP_SCRATCH_OT_export(bpy.types.Operator):
    """Write the level made here as a .rif"""
    bl_idname = "avp_blender_plugin.scratch_export"
    bl_label = "Export From Scratch"

    @classmethod
    def poll(cls, context):
        cls.poll_message_set(_WAITS)
        return False

    def execute(self, context):
        self.report({'ERROR'}, _WAITS)
        return {'CANCELLED'}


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


def register_extras():
    """What register() adds besides the classes: the scene's settings and the Add menu entry."""
    bpy.types.Scene.avp_scratch = bpy.props.PointerProperty(type=AVP_SCRATCH_LevelSettings)
    bpy.types.VIEW3D_MT_add.append(_add_menu)


def unregister_extras():
    bpy.types.VIEW3D_MT_add.remove(_add_menu)
    del bpy.types.Scene.avp_scratch
    clear_packs()
