# SPDX-License-Identifier: GPL-3.0-or-later
"""Scene proof (M2-4 of the team notes: director/design-dietrich-blendavp-m2.md): the owner's "testbase", five modules in a row, two rooms
joined by a corridor and a third behind a door, made from zero through OUR operators only (tests/_scratch_testbase.py), exported as
testbase.rif (two multiplayer starts) and testbase_sp.rif (one single-player start). Read back with OUR reader, each file has:
  1. five modules, a_room ... e_room, each with a shape of its own (five REBSHAPEs), its point count the placed mesh's, and the door's
     leaf not a module of its own;
  2. the four AI links (ADJMDLEP), a-b, b-c, c-d and d-e, each both ways, and no other: modules that meet face to face;
  3. the door a door: d_door's AVPSTRAT is strategy 50, shut, unlocked, opening on approach (DoorFlags = Proximity), and no other
     module has a strategy;
  4. the door's morph: SHPMORPH in d_door's shape, and in no other;
  5. the visibility script (VMDARRAY) following the row, and every entry that names the door ending at the terminator (branch_no =
     that list's entry count: "closed, stop looking", scratch/rif/modules.py build_vmdarray), so e_room is out of sight while it's shut;
  6. the starts by the game's rule (an AVPGENER per multiplayer start, an AVPSTART for the single-player one), the Global Generator
     Data, a light per room, and hello's three textures.
And the positive control: the same level with one point more in the door's leaf than in its slab writes NO SHPMORPH (the game then
can't move the door, and only the layout warning says so), so check 4 can fail.
RED on the hello milestone's UI (frost-scratch-ui e9d7baa: no Place Corridor, no doorway, no Place Door).

Run headlessly with -- <game data folder> (only read). It writes only its own proof folder, which it prints:
  blender -b --factory-startup --python-exit-code 1 --python tests/test_scratch_testbase.py -- <game data>
"""

import importlib.util
from pathlib import Path
import struct
import sys
import unittest

import bpy

sys.dont_write_bytecode = True
args = sys.argv[sys.argv.index("--") + 1:]
sys.path.insert(0, str(Path(__file__).resolve().parent))   # tests/: the proof folder helper and the level makers
from _proof_folder import no_typed_proof_folder, proof_folder
no_typed_proof_folder(args, "-- <game-data-folder>")
DATA = Path(args[0])   # the game's data: only read
PROOF = proof_folder("scratch-testbase")
WORK = Path(globals().get("addon_folder", Path(__file__).resolve().parents[1]))
spec = importlib.util.spec_from_file_location("avp_blender_plugin", WORK / "__init__.py", submodule_search_locations=[str(WORK)])
addon = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = addon
spec.loader.exec_module(addon)
addon.register()

from _scratch_testbase import make_testbase, ROW   # the tests folder, put on the path above
from avp_blender_plugin.parsers.shapes import parse_objhead1, parse_shphead1
from avp_blender_plugin.raw_rif import read_tree, walk_tree

NAMES = [name for name, *_ in ROW]
# who meets whom, face to face (the AI links) and who sees whom (the AUTO tree: each module's parent is the one before it)
NEIGHBOURS = {"a_room": {"b_corridor"}, "b_corridor": {"a_room", "c_room"}, "c_room": {"b_corridor", "d_door"},
              "d_door": {"c_room", "e_room"}, "e_room": {"d_door"}}
STRATEGY_DOOR = 50
DOOR_FLAG_LOCKED, DOOR_FLAG_PROXIMITY, DOOR_FLAG_OPEN = 0x1, 0x2, 0x4   # Strachnk.hpp:343-347 (scratch/rif/chunks/door.py)


def payload(raw, node):
    return raw[node.offset + 12:node.offset + node.size]


def records(data, size, layout):
    """A u32 count and that many records of `size` bytes, each unpacked by `layout`; the count must fill the payload exactly."""
    (count,) = struct.unpack_from("<I", data, 0)
    if 4 + count * size != len(data):
        raise AssertionError(f"{count} records of {size} bytes don't fill {len(data)} bytes")
    return [struct.unpack_from(layout, data, 4 + i * size) for i in range(count)]


class Level:
    """One exported file, read with OUR reader: its shapes in order, and its modules by name."""

    def __init__(self, path):
        self.name = path.name
        self.raw = raw = path.read_bytes()
        root = read_tree(raw)
        self.shapes = [node for node in root.children if node.identifier == b"REBSHAPE"]
        self.modules = {}
        for obj in (node for node in root.children if node.identifier == b"RBOBJECT"):
            head = next(n for n in obj.children if n.identifier == b"OBJHEAD1")
            parsed = parse_objhead1(payload(raw, head))
            self.modules[parsed.tag] = (parsed, list(walk_tree(obj)))
        self.by_index = {parsed.index_num: name for name, (parsed, _) in self.modules.items()}
        self.all = list(walk_tree(root))

    def chunks(self, module, ident):
        return [payload(self.raw, n) for n in self.modules[module][1] if n.identifier == ident]

    def head_of(self, shape):
        return parse_shphead1(payload(self.raw, next(n for n in shape.children if n.identifier == b"SHPHEAD1")))

    def shape_of(self, module):
        """The module's shape: the REBSHAPE whose SHPHEAD1 file_id_num is its OBJHEAD1 shape_id, as our reader matches them
        (level_validation.py read_object)."""
        wanted = self.modules[module][0].shape_id
        (shape,) = [shape for shape in self.shapes if self.head_of(shape).file_id_num == wanted]
        return shape

    def has_morph(self, module):
        return any(n.identifier == b"SHPMORPH" for n in walk_tree(self.shape_of(module)))

    def links(self, module):
        """ADJMDLEP: (object_index, flags, x, y, z) per entry (scratch/rif/chunks/module.py)."""
        (data,) = self.chunks(module, b"ADJMDLEP")
        return records(data, 20, "<5i")

    def visibility(self, module):
        """VMDARRAY: (object_index, branch_no, flags, spare) per entry."""
        (data,) = self.chunks(module, b"VMDARRAY")
        return records(data, 16, "<4i")

    def count(self, ident):
        return sum(1 for n in self.all if n.identifier == ident)


class TestbaseAsDesigned(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.picks, cls.made, testbase, testbase_sp = make_testbase(DATA, PROOF)
        cls.levels = [Level(testbase), Level(testbase_sp)]
        # the positive control, made last (the scene then has testbase_sp's start): the leaf gets one loose point more than its slab
        leaf = next(child for child in cls.made["d_door"].children if child.type == 'MESH')
        leaf.data.vertices.add(1)
        leaf.data.update()
        control = Path(PROOF) / "testbase_leafcount.rif"
        assert bpy.ops.avp_blender_plugin.scratch_export(filepath=str(control)) == {'FINISHED'}
        cls.control = Level(control)
        for level in cls.levels + [cls.control]:
            print(f"     {level.name}: {len(level.shapes)} shapes, modules {sorted(level.modules)}")

    def test_1_five_modules_each_its_own_shape(self):
        for level in self.levels:
            self.assertEqual(sorted(level.modules), NAMES, f"{level.name}: the modules (the door's leaf isn't one)")
            self.assertEqual(len(level.shapes), 5, level.name)
            # each module names a shape of its own: five different shapes, one each
            self.assertEqual(len({id(level.shape_of(name)) for name in NAMES}), 5, f"{level.name}: a shape each")
            for name in NAMES:
                points = level.head_of(level.shape_of(name)).num_verts
                self.assertEqual(points, len(self.made[name].data.vertices), f"{level.name}: {name}'s shape has its mesh's points")

    def test_2_the_four_ai_links(self):
        for level in self.levels:
            for name in NAMES:
                linked = [level.by_index.get(entry[0], entry[0]) for entry in level.links(name)]
                self.assertEqual(sorted(linked), sorted(NEIGHBOURS[name]), f"{level.name}: {name}'s ADJMDLEP")

    def test_3_the_door_is_a_shut_door_that_opens_on_approach(self):
        for level in self.levels:
            (strategy,) = level.chunks("d_door", b"AVPSTRAT")
            kind, flags = struct.unpack_from("<i", strategy, 8)[0], struct.unpack_from("<i", strategy, 20)[0]
            self.assertEqual(kind, STRATEGY_DOOR, f"{level.name}: d_door's strategy")
            self.assertEqual(flags & (DOOR_FLAG_LOCKED | DOOR_FLAG_PROXIMITY | DOOR_FLAG_OPEN), DOOR_FLAG_PROXIMITY,
                             f"{level.name}: d_door shut, unlocked, opening on approach (flags {flags:#x})")
            for name in NAMES:
                if name != "d_door":
                    self.assertEqual(level.chunks(name, b"AVPSTRAT"), [], f"{level.name}: {name} has a strategy")

    def test_4_the_door_has_its_morph(self):
        for level in self.levels:
            self.assertEqual([name for name in NAMES if level.has_morph(name)], ["d_door"], f"{level.name}: SHPMORPH")

    def test_5_the_visibility_follows_the_row_and_the_shut_door_stops_it(self):
        door = self.levels[0].modules["d_door"][0].index_num
        for level in self.levels:
            for name in NAMES:
                entries = level.visibility(name)
                self.assertEqual(sorted(level.by_index.get(e[0], e[0]) for e in entries), sorted(NEIGHBOURS[name]),
                                 f"{level.name}: {name}'s VMDARRAY")
                for index, branch, _flags, _spare in entries:
                    wanted = len(entries) if index == door else 0
                    self.assertEqual(branch, wanted, f"{level.name}: {name}'s entry for {level.by_index.get(index)}: branch_no")

    def test_6_starts_generator_lights_textures(self):
        testbase, testbase_sp = self.levels
        self.assertEqual((testbase.count(b"AVPGENER"), testbase.count(b"AVPSTART")), (2, 0), "testbase.rif: two multiplayer starts")
        self.assertEqual((testbase_sp.count(b"AVPGENER"), testbase_sp.count(b"AVPSTART")), (0, 1), "testbase_sp.rif: one start")
        for level in self.levels:
            self.assertEqual(level.count(b"GLOGENDC"), 1, f"{level.name}: the Global Generator Data")
            self.assertEqual(level.count(b"STDLIGHT"), 3, f"{level.name}: a light per room")
            (names,) = [payload(level.raw, n) for n in level.all if n.identifier == b"BMPNAMES"]
            for slot, name in self.picks.items():
                logical = name[len("graphics\\"):] if name.lower().startswith("graphics\\") else name
                self.assertIn(logical.encode("latin-1").lower(), names.lower(), f"{level.name}: {slot}'s {name}")

    def test_7_positive_control_a_leaf_of_another_point_count_writes_no_morph(self):
        self.assertEqual(sorted(self.control.modules), NAMES)
        self.assertFalse(self.control.has_morph("d_door"), "a leaf with one point more still wrote a SHPMORPH")


if __name__ == "__main__":
    result = unittest.main(argv=[sys.argv[0]], exit=False, verbosity=2).result
    print(f"PROOF FOLDER {PROOF}")
    sys.exit(0 if result.wasSuccessful() else 1)
