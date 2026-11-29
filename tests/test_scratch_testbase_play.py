# SPDX-License-Identifier: GPL-3.0-or-later
"""Scene proof (M2-6 (b) of the team notes: director/design-frost-m2-6.md, Frost 2026-11-28): Hudson's list of steps for testbase_sp,
made from the testbase scene (tests/_scratch_testbase.py, Drake's M2-4) by tests/_scratch_testbase_play.py, beside the levels.

It checks:
  1. every step is a place on the floor of the module it names, read back from the EXPORTED testbase_sp.rif with our reader (each
     module's box is its OBJHEAD1 place plus its SHPRAWVT points), so the step's millimetres are the level's own and not only what
     the maker thinks they are; and no step is in any other module;
  2. the file: every line is a note or "goto X Y Z | name" with the game's limits (tests/_scratch_play.py), the steps in testbase's
     order: laps of a_room, b_corridor, before d_door in c_room, e_room, c_room, laps of c_room;
  3. what the game would refuse is refused here first, in words: a name with a "|", a name too long, a place too far away;
  4. the positive control for check 1: a step moved 10 m on, out of e_room, is found in no module, so check 1 can fail.
The proof folder keeps testbase.rif, testbase_sp.rif and testbase_sp.play: the files M2-6 (c) plays.

Run headlessly with -- <game data folder> (only read). It writes only its own proof folder, which it prints:
  blender -b --factory-startup --python-exit-code 1 --python tests/test_scratch_testbase_play.py -- <game data>
"""

import importlib.util
from pathlib import Path
import re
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
PROOF = proof_folder("scratch-testbase-play")
WORK = Path(globals().get("addon_folder", Path(__file__).resolve().parents[1]))
spec = importlib.util.spec_from_file_location("avp_blender_plugin", WORK / "__init__.py", submodule_search_locations=[str(WORK)])
addon = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = addon
spec.loader.exec_module(addon)
addon.register()

from _scratch_testbase import make_testbase, ROW   # the tests folder, put on the path above
from _scratch_play import StepRefused, goto_line, rif_point
from _scratch_testbase_play import write_testbase_play
from avp_blender_plugin.parsers.shapes import parse_objhead1, parse_shphead1
from avp_blender_plugin.raw_rif import read_tree

# the game's line, as hudson_play_steps.h reads it: a word, three whole numbers of at most 8 digits, " | ", a name
GOTO = re.compile(r"goto (-?\d{1,8}) (-?\d{1,8}) (-?\d{1,8}) \| ([ -{}~]{1,80})")


def module_boxes(path):
    """{module name: ((x, y, z) lowest, (x, y, z) highest)} in the level's millimetres, from the exported file."""
    raw = path.read_bytes()
    root = read_tree(raw)

    def payload(node):
        return raw[node.offset + 12:node.offset + node.size]

    def field(parent, ident):
        (node,) = [n for n in parent.children if n.identifier == ident]
        return payload(node)

    points = {}
    for shape in (n for n in root.children if n.identifier == b"REBSHAPE"):
        head = parse_shphead1(field(shape, b"SHPHEAD1"))
        points[head.file_id_num] = list(struct.iter_unpack("<3i", field(shape, b"SHPRAWVT")))
    boxes = {}
    for obj in (n for n in root.children if n.identifier == b"RBOBJECT"):
        head = parse_objhead1(field(obj, b"OBJHEAD1"))
        world = [tuple(head.pos[k] + p[k] for k in range(3)) for p in points[head.shape_id]]
        boxes[head.tag] = (tuple(min(w[k] for w in world) for k in range(3)), tuple(max(w[k] for w in world) for k in range(3)))
    return boxes


def modules_at(boxes, place):
    """The modules whose box holds the place (a millimetre's give at the faces)."""
    return [name for name, (low, high) in boxes.items() if all(low[k] - 1 <= place[k] <= high[k] + 1 for k in range(3))]


class TestbasePlayProof(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _, cls.made, _, cls.testbase_sp = make_testbase(DATA, PROOF)
        cls.text, cls.steps = write_testbase_play(cls.made, PROOF / "testbase_sp.play")
        cls.boxes = module_boxes(cls.testbase_sp)
        print(f"PROOF FOLDER {PROOF}", flush=True)

    def test_1_each_step_is_on_the_floor_of_its_module_in_the_exported_level(self):
        self.assertEqual(sorted(self.boxes), sorted(name for name, *_ in ROW))
        for point, name in self.steps:
            place = rif_point(point)
            module = name.split(" ")[0]
            self.assertEqual(modules_at(self.boxes, place), [module], f"{name} at {place}")
            # the floor: the game's up is -y, so a module's floor is the highest y of its box
            self.assertEqual(place[1], self.boxes[module][1][1], f"{name} isn't on {module}'s floor")
        self.assertEqual(self.boxes["a_room"], ((0, -4000, 0), (10000, 0, 8000)), "Blender (x, y, z) m is the game's (x, -z, y) mm")

    def test_2_the_file(self):
        lines = self.text.split("\n")
        self.assertEqual(lines[-1], "", "the last line ends")
        steps = [line for line in lines[:-1] if not line.startswith("# ")]
        self.assertEqual(len(steps), len(self.steps))
        for line in steps:
            self.assertTrue(GOTO.fullmatch(line), line)
            self.assertFalse(line.endswith(" "))
        self.assertLessEqual(max(len(line) for line in lines), 300)
        order = [name.split(" ")[0] for _, name in self.steps]
        visits = [module for i, module in enumerate(order) if i == 0 or order[i - 1] != module]
        self.assertEqual(visits, ["a_room", "b_corridor", "c_room", "e_room", "c_room"])
        self.assertEqual([name for _, name in self.steps if not name.split(" ")[1:2] == ["lap"]],
                         ["b_corridor", "c_room before d_door", "e_room", "c_room"])
        self.assertEqual((PROOF / "testbase_sp.play").read_bytes(), self.text.encode("ascii"))
        print(f"STEPS: {len(steps)}, the first {steps[0]!r}", flush=True)

    def test_3_what_the_game_would_refuse_is_refused_first(self):
        for point, name, words in (((0, 0, 0), "a | b", "no '|'"), ((0, 0, 0), "x" * 81, "1 to 80"),
                                   ((0, 0, 0), "", "1 to 80"), ((0, 0, 0), "end ", "no space at its end"),
                                   ((64001.0, 0, 0), "far", "further than the game takes")):
            with self.assertRaises(StepRefused) as caught:
                goto_line(point, name)
            self.assertIn(words, str(caught.exception))

    def test_4_positive_control_a_step_out_of_its_module_is_caught(self):
        (x, y, z), _ = next(step for step in self.steps if step[1] == "e_room")
        self.assertEqual(modules_at(self.boxes, rif_point((x, y, z))), ["e_room"])
        self.assertEqual(modules_at(self.boxes, rif_point((x + 10.0, y, z))), [], "10 m on, past e_room's far wall: no module")


if __name__ == "__main__":
    result = unittest.main(argv=["test_scratch_testbase_play"], exit=False).result
    print(f"SCRATCH TESTBASE PLAY: {result.testsRun} tests, {len(result.failures)} failures, {len(result.errors)} errors", flush=True)
    sys.exit(0 if result.wasSuccessful() else 1)
