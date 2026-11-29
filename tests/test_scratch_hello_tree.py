# SPDX-License-Identifier: GPL-3.0-or-later
"""Scene proof (P5 of the team notes: director/design-drake-blendavp-scratch-export.md): the owner's "hello" made from zero with OUR plugin is
the level AdiJager's add-on made on 2026-11-21, which Open Inteng opened, Validated, and the game loaded as a custom map.

The 11-21 files are kept in tests/data/hello-1121/ (hello.rif sha256 d41612ca..., hello_sp.rif 6bf2aa96...: made by his BlendAvP at
our cleared 7bcc8cd from hello-world.py and hello-sp.py). tests/_scratch_hello.py makes the same scene through our operators, and:
  1. each made file's chunk tree, read by OUR reader (raw_rif.read_tree), has the 11-21 file's chunks, in its order and nesting:
     the room's shape (REBSHAPE: SHPHEAD1, SHPCENTR, SHPRAWVT, SHPVNORM, SHPPNORM, SHPPOLYS, SHPUVCRD), its object (RBOBJECT: OBJHEAD1,
     OBINTDT, MODULEDT, SHPVTINT), and the environment (REBENVDT: the names, BMPNAMES, SPECLOBJ with AVPGENER for hello and AVPSTART
     for hello_sp, GLOGENDC, the LIGHTSET, AVPENVIR). A chunk the port writes that 11-21's didn't is named on the console, and a
     chunk it doesn't write that 11-21's did fails;
  2. both name the three textures in BMPNAMES;
  3. OUR importer opens each (with the game's data for its textures) into one module of the room's 8 points, 10 x 8 x 4 m, its faces
     covering the room's 304 square metres (our importer splits each four-sided face in two: 12 triangles, 2026-11-28), and taking
     the three textures.
RED before the export is wired (2026-11-28: Export From Scratch couldn't run yet).

Run headlessly with -- <game data folder> (only read). It writes only its own proof folder, which it prints:
  blender -b --factory-startup --python-exit-code 1 --python tests/test_scratch_hello_tree.py -- <game data>
"""

import importlib.util
import re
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
from avp_blender_plugin.raw_rif import read_tree, walk_tree
from avp_blender_plugin.textures import material_name

REFERENCE = Path(__file__).resolve().parent / "data" / "hello-1121"
EXPECTED_NEW = {}   # a chunk the port writes that 11-21's didn't: {path: why}. None so far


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
        # a new chunk fails too, unless it's named here with its reason (Vasquez, P5 NIT 2): there are none today
        self.assertEqual(sorted(set(extra) - set(EXPECTED_NEW)), [], f"{made_path.name} writes chunks 11-21's didn't")

    def test_1_hello_has_1121s_chunks(self):
        self.check_tree(self.hello, "hello.rif")

    def test_2_hello_sp_has_1121s_chunks(self):
        self.check_tree(self.hello_sp, "hello_sp.rif")

    def test_3_both_name_11_21s_three_textures(self):
        """BMPNAMES names the very textures 11-21's did, in its order: equal but for capitals (the packs spell them in capitals,
        11-21's unpacked tree lowercased them; Windows doesn't tell them apart)."""
        def names(raw):
            node = next(n for n in walk_tree(read_tree(raw)) if n.identifier == b"BMPNAMES")
            payload = raw[node.offset + 12:node.offset + node.size]
            return [m.decode("latin-1").lower() for m in re.findall(rb"[\x20-\x7e]+?\.rim", payload, re.I)]

        for path, reference in ((self.hello, "hello.rif"), (self.hello_sp, "hello_sp.rif")):
            self.assertEqual(names(path.read_bytes()), names((REFERENCE / reference).read_bytes()), path.name)

    def test_3b_both_name_the_picks(self):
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
            rooms = [obj for obj in meshes if len(obj.data.vertices) == 8]
            self.assertEqual(len(rooms), 1, f"{path.name}: one module of 8 points ({[(o.name, len(o.data.vertices)) for o in meshes]})")
            room = rooms[0]
            self.assertEqual(sorted(round(d, 3) for d in room.dimensions), [4.0, 8.0, 10.0], f"{path.name}: the room's size")
            self.assertAlmostEqual(sum(p.area for p in room.data.polygons), 2 * (10 * 8 + 10 * 4 + 8 * 4), places=2, msg=path.name)
            used = {room.data.materials[p.material_index].name for p in room.data.polygons if room.data.materials}
            # each texture on a face, by the name our importer gives its material (textures.material_name: long names are cut and
            # end in a hash of the path, so the name is computed, not searched for); BMPNAMES spells it without "graphics\"
            for slot, name in self.picks.items():
                logical = name[len("graphics\\"):] if name.lower().startswith("graphics\\") else name
                wanted = {material_name(path.stem, spelling) for spelling in (name, logical)}
                self.assertTrue(wanted & used, f"{path.name}: {slot}'s {name} on a face (wanted one of {wanted}, the faces have {used})")


    def test_5_its_light_is_1121s(self):
        """The ambient (AMBIENCE) and every vertex's baked light (SHPVTINT) byte for byte as 11-21's: the same room, the same 2,000 W
        lamp 1 m under the ceiling's middle, the same World. The tree can't see a dim level: on 2026-11-28 a World set the wrong way
        left the ambient at 13/255, with 11-21's at 77/255, in a tree just like 11-21's."""
        def payloads(raw, ident):
            return [raw[n.offset + 12:n.offset + n.size] for n in walk_tree(read_tree(raw)) if n.identifier == ident]

        for path, reference in ((self.hello, "hello.rif"), (self.hello_sp, "hello_sp.rif")):
            made, kept = path.read_bytes(), (REFERENCE / reference).read_bytes()
            # and the environment (AVPENVIR) and the Global Generator Data (GLOGENDC): four of his environment properties (sky colour,
            # stars, jetpack, grappling hook) are read by the writer with a getattr default, so a default that differed from his would
            # show here (2026-11-28: equal)
            for ident in (b"AMBIENCE", b"SHPVTINT", b"AVPENVIR", b"GLOGENDC"):
                self.assertEqual(payloads(made, ident), payloads(kept, ident), f"{path.name}: {ident.decode()} isn't 11-21's")


if __name__ == "__main__":
    result = unittest.main(argv=[sys.argv[0]], exit=False, verbosity=2).result
    print(f"PROOF FOLDER {PROOF}")
    sys.exit(0 if result.wasSuccessful() else 1)
