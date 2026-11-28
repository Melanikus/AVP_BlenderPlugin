# SPDX-License-Identifier: GPL-3.0-or-later
"""Scene proof (P5 of AvP-docs/director/design-drake-blendavp-scratch-export.md): the owner's "hello" made from zero with OUR plugin is
the level AdiJager's add-on made on 2026-11-21, which Open Inteng opened, Validated, and the game loaded as a custom map.

The 11-21 files are kept in tests/data/hello-1121/ (hello.rif sha256 d41612ca..., hello_sp.rif 6bf2aa96...: made by his BlendAvP at
our cleared 7bcc8cd from hello-world.py and hello-sp.py). tests/_scratch_hello.py makes the same scene through our operators, and:
  1. each made file's chunk tree, read by OUR reader (raw_rif.read_tree), has the 11-21 file's chunks, in its order and nesting:
     the room's shape (REBSHAPE: SHPHEAD1, SHPCENTR, SHPRAWVT, SHPVNORM, SHPPNORM, SHPPOLYS, SHPUVCRD), its object (RBOBJECT: OBJHEAD1,
     OBINTDT, MODULEDT, SHPVTINT), and the environment (REBENVDT: the names, BMPNAMES, SPECLOBJ with AVPGENER for hello and AVPSTART
     for hello_sp, GLOGENDC, the LIGHTSET, AVPENVIR). A chunk the port writes that 11-21's didn't is named on the console, and a
     chunk it doesn't write that 11-21's did fails;
  2. both name the three textures in BMPNAMES;
  3. OUR importer opens each (with the game's data for its textures) into a module of 8 points and 6 faces, its faces taking the
     three textures.
RED before the export is wired (2026-11-28: Export From Scratch couldn't run yet).

Run headlessly with -- <game data folder> (only read). It writes only its own proof folder, which it prints:
  blender -b --factory-startup --python-exit-code 1 --python tests/test_scratch_hello_tree.py -- <game data>
"""

import importlib.util
from pathlib import Path
import sys
import unittest

import bpy

sys.dont_write_bytecode = True
args = sys.argv[sys.argv.index("--") + 1:]
sys.path.insert(0, str(Path(__file__).resolve().parent))   # tests/: the proof folder helper and the hello maker
from _proof_folder import no_typed_proof_folder, proof_folder
no_typed_proof_folder(args, "-- <game-data-folder>")
DATA = Path(args[0])   # the game's data: only read
PROOF = proof_folder("scratch-hello-tree")
WORK = Path(globals().get("addon_folder", Path(__file__).resolve().parents[1]))
spec = importlib.util.spec_from_file_location("avp_blender_plugin", WORK / "__init__.py", submodule_search_locations=[str(WORK)])
addon = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = addon
spec.loader.exec_module(addon)
addon.register()

from _scratch_hello import make_hello   # the tests folder, put on the path above
from avp_blender_plugin.raw_rif import read_tree

REFERENCE = Path(__file__).resolve().parent / "data" / "hello-1121"


def shape(node):
    """A chunk tree as (identifier, (children...)): the sizes left out, since names and sizes of text may differ."""
    return (node.identifier, tuple(shape(child) for child in node.children or ()))


def missing_from(made, reference, path=""):
    """Each chunk of `reference` that `made` doesn't have at the same place (in order); and each extra one `made` has, separately."""
    missing, extra = [], []
    made_children = list(made[1])
    for child in reference[1]:
        match = next((index for index, other in enumerate(made_children) if other[0] == child[0]), None)
        where = f"{path}/{child[0].decode('latin-1')}"
        if match is None:
            missing.append(where)
            continue
        more_missing, more_extra = missing_from(made_children[match], child, where)
        missing += more_missing
        extra += more_extra
        extra += [f"{path}/{other[0].decode('latin-1')}" for other in made_children[:match]]
        made_children = made_children[match + 1:]
    extra += [f"{path}/{other[0].decode('latin-1')}" for other in made_children]
    return missing, extra


class HelloAsOn1121(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.picks, cls.hello, cls.hello_sp = make_hello(DATA, PROOF)

    def check_tree(self, made_path, reference_name):
        made = shape(read_tree(made_path.read_bytes()))
        reference = shape(read_tree((REFERENCE / reference_name).read_bytes()))
        missing, extra = missing_from(made, reference)
        print(f"     {made_path.name}: {len(missing)} of 11-21's chunks missing, {len(extra)} new: {', '.join(extra) or 'none'}")
        self.assertEqual(missing, [], f"{made_path.name} lacks 11-21's chunks")

    def test_1_hello_has_1121s_chunks(self):
        self.check_tree(self.hello, "hello.rif")

    def test_2_hello_sp_has_1121s_chunks(self):
        self.check_tree(self.hello_sp, "hello_sp.rif")

    def test_3_both_name_the_three_textures(self):
        for path in (self.hello, self.hello_sp):
            raw = path.read_bytes()
            for slot, name in self.picks.items():
                logical = name[len("graphics\\"):] if name.lower().startswith("graphics\\") else name
                self.assertIn(logical.encode("latin-1"), raw, f"{path.name}: {slot}'s texture {name}")

    def test_4_our_importer_opens_each(self):
        for path in (self.hello, self.hello_sp):
            before = set(bpy.data.objects)
            self.assertEqual(bpy.ops.import_scene.avp_blender_plugin(filepath=str(path), game_data=str(DATA)), {'FINISHED'}, path.name)
            meshes = [obj for obj in set(bpy.data.objects) - before if obj.type == 'MESH']
            rooms = [obj for obj in meshes if len(obj.data.vertices) == 8 and len(obj.data.polygons) == 6]
            self.assertEqual(len(rooms), 1, f"{path.name}: one module of 8 points and 6 faces ({[o.name for o in meshes]})")
            used = {rooms[0].data.materials[p.material_index].name for p in rooms[0].data.polygons if rooms[0].data.materials}
            for slot, name in self.picks.items():
                stem = Path(name.replace("\\", "/")).stem.lower()
                self.assertTrue(any(stem in material.lower() for material in used), f"{path.name}: {slot}'s {stem} on a face ({used})")


if __name__ == "__main__":
    result = unittest.main(argv=[sys.argv[0]], exit=False, verbosity=2).result
    print(f"PROOF FOLDER {PROOF}")
    sys.exit(0 if result.wasSuccessful() else 1)
