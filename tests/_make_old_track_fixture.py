# SPDX-License-Identifier: GPL-3.0-or-later
"""Makes tests/test_track_open.py's input: a level imported and SAVED by an OLDER add-on (Frost, 2026-11-29; the owner: "everything must work
on new versions on already saved .blends").

Run it with the OLD add-on's folder (the alpha.5 release zip, extracted: its folder named avp_blender_plugin), never this tree's:
  blender -b --factory-startup --python tests/_make_old_track_fixture.py -- <old add-on folder> <game data>
In a fresh scene it imports Genshd1 as that add-on's defaults do. Then, as the owner might have, it does two things before saving:
  - HIS_KEYED (a lever the game plays a track for) gets keys of his own: location at frames 1 and 40, 1 m up;
  - HIS_MOVED (another lever) is moved 0.5 m along x, with no keys.
It saves the .blend as genshd1-old.blend in its own new folder, printed as PROOF FOLDER <path> (tests/_proof_folder.py), and reads the game
data only.
"""

import importlib.util
from pathlib import Path
import sys

# The two levers the owner changed before saving (tests/test_track_open.py imports these names; importing them runs nothing below)
HIS_KEYED = "Genshd1_genlev01"
HIS_MOVED = "Genshd1_genlev02"


def make(old, data, out):
    import bpy

    if old.name != "avp_blender_plugin":
        raise SystemExit("the old add-on's folder must be named avp_blender_plugin")
    spec = importlib.util.spec_from_file_location("avp_blender_plugin", old / "__init__.py", submodule_search_locations=[str(old)])
    addon = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = addon
    spec.loader.exec_module(addon)
    addon.register()

    for obj in list(bpy.context.scene.objects):
        bpy.data.objects.remove(obj)
    assert bpy.ops.import_scene.avp_blender_plugin(filepath=str(data / "avp_rifs" / "Genshd1.RIF"), game_data=str(data)) == {'FINISHED'}
    keyed, moved = bpy.data.objects[HIS_KEYED], bpy.data.objects[HIS_MOVED]
    assert not (keyed.animation_data and keyed.animation_data.action), f"{HIS_KEYED} already has keys from the old import"
    start = keyed.location.copy()
    keyed.keyframe_insert("location", frame=1)
    keyed.location = start + type(start)((0.0, 0.0, 1.0))
    keyed.keyframe_insert("location", frame=40)
    keyed.location = start
    moved.location.x += 0.5
    old_preview = [o.name for o in bpy.context.scene.objects if o.type == 'EMPTY' and o.animation_data
                   and (o.animation_data.action or o.animation_data.nla_tracks)]
    path = out / "genshd1-old.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True)
    print(f"OLD FIXTURE {path}: imported by {old}; {HIS_KEYED} keyed by hand, {HIS_MOVED} moved 0.5 m; the old preview's animated Empties: "
          f"{len(old_preview)}", flush=True)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(args) != 2:
        raise SystemExit("usage: ... --python tests/_make_old_track_fixture.py -- <old add-on folder> <game data>")
    sys.path.insert(0, str(Path(__file__).resolve().parent))   # tests/: the proof folder helper
    from _proof_folder import proof_folder
    make(Path(args[0]), Path(args[1]), proof_folder("old-track-fixture"))   # the add-on and the data only read
