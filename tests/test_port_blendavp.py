"""tools/port_blendavp.py, the tool that makes scratch/ from AdiJager's BlendAvP: each of its steps on small inputs of our own, then
the files it made (when his pinned files are in .upstream/BlendAvP: on a machine without them the check says so and passes nothing).

Each case below is a way the tool could be wrong, and the first two it actually was (2026-11-28):
- a form feed in his file made Python's str.splitlines() count one line too many, so a patch git applies didn't;
- format-patch's closing "-- " line was read as a removed line;
- a hunk that doesn't match must stop the run (no fuzz), never apply somewhere near;
- renaming must touch only code names and strings, never a comment or a longer name;
- extraction must refuse code that needs a definition it didn't take, or imports a module of his that isn't ported;
- his module-level bpy.types properties must come out inside register_properties() / unregister_properties().

Stdlib only: `python -I tests/test_port_blendavp.py`, or in the suite (tests/__init__.py).
"""
import ast
import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("port_blendavp", ROOT / "tools" / "port_blendavp.py")
port = importlib.util.module_from_spec(spec)
spec.loader.exec_module(port)


class PathGuard(unittest.TestCase):
    """inside(), the tool's one path guard: every path it reads or writes is the manifest's, held under a fixed folder (P6 SHOULD 2)."""

    def test_refuses_what_is_not_a_plain_relative_path(self):
        for bad in ("..", "../x.py", "a/../../x.py", "a:b", "C:/x.py", "", "a//b", "./a"):
            with self.assertRaises(port.PortError, msg=repr(bad)):
                port.inside(port.SCRATCH.parent, bad)

    def test_takes_a_plain_one_under_its_folder(self):
        self.assertEqual(port.inside(port.SCRATCH.parent, "scratch/rif/types.py"), port.SCRATCH / "rif" / "types.py")


class Lines(unittest.TestCase):
    def test_a_form_feed_is_not_a_line_end(self):
        text = "a\n\x0cb\nc"
        self.assertEqual(port.lines_of(text), ["a\n", "\x0cb\n", "c"])   # 3 lines, as git counts them
        self.assertEqual(len(text.splitlines()), 4)                        # what str.splitlines() makes of it: one too many


PATCH = (
    "From 0000000000000000000000000000000000000000 Mon Sep 17 00:00:00 2001\n"
    "Subject: [PATCH] a test\n"
    "---\n"
    "diff --git a/x.py b/x.py\n"
    "--- a/x.py\n"
    "+++ b/x.py\n"
    "@@ -2,2 +2,3 @@\n"
    " b\n"
    "-c\n"
    "+C\n"
    "+D\n"
    "-- \n"
    "2.56.0\n"
)


class Patches(unittest.TestCase):
    def test_the_signature_is_not_a_removed_line(self):
        hunks = port.patch_sections(PATCH)["x.py"]
        self.assertEqual(hunks, [(2, [(" ", "b\n"), ("-", "c\n"), ("+", "C\n"), ("+", "D\n")])])

    def test_a_hunk_applies_exactly(self):
        self.assertEqual(port.apply_hunks("x.py", "a\nb\nc\nd\n", port.patch_sections(PATCH)["x.py"]), "a\nb\nC\nD\nd\n")

    def test_a_hunk_that_does_not_match_stops(self):
        with self.assertRaises(port.PortError):
            port.apply_hunks("x.py", "a\nb\nX\nd\n", port.patch_sections(PATCH)["x.py"])

    def test_lines_after_a_form_feed_are_counted_as_git_counts_them(self):
        text = "a\n\x0c\nb\nc\nd\n"   # the form feed's line is one line, so "b" is line 3
        patch = PATCH.replace("@@ -2,2 +2,3 @@", "@@ -3,2 +3,3 @@")
        self.assertEqual(port.apply_hunks("x.py", text, port.patch_sections(patch)["x.py"]), "a\n\x0c\nb\nC\nD\nd\n")


class Renaming(unittest.TestCase):
    def test_only_names_and_strings(self):
        source = ("# RIF_OT_x and 'object.rif_go' in a comment stay\n"
                  "class RIF_OT_x:\n    bl_idname = 'object.rif_go'\n    other = 'export_scene.rif'\n    RIF_OT_xy = 1\n")
        out = port.rename(source, {"RIF_OT_x": "AVP_SCRATCH_OT_x"}, {"export_scene.rif": "avp_blender_plugin.scratch_export"},
                          {"object.rif_": "avp_blender_plugin.scratch_"})
        self.assertIn("# RIF_OT_x and 'object.rif_go' in a comment stay", out)
        self.assertIn("class AVP_SCRATCH_OT_x:", out)
        self.assertIn("bl_idname = 'avp_blender_plugin.scratch_go'", out)
        self.assertIn("other = 'avp_blender_plugin.scratch_export'", out)
        self.assertIn("RIF_OT_xy = 1", out)   # a longer name isn't touched


HIS_FILE = (
    "import bpy\nimport math\nfrom .rif import builder\n\n"
    "LIMIT = 3\n\n"
    "def used():\n    return math.pi * LIMIT\n\n"
    "def needs_other():\n    return other()\n\n"
    "def other():\n    return 1\n\n"
    "def imports_his_sounds():\n    from .sounds import play\n    return play\n\n"
    "bpy.types.Object.rif_flag = bpy.props.BoolProperty(name='Flag')\n"
)


class Extraction(unittest.TestCase):
    def test_takes_the_names_and_the_imports_they_use(self):
        out = port.extract("his.py", HIS_FILE, {"names": ["used", "LIMIT"]}, ["rif"])
        self.assertIn("import math", out)
        self.assertNotIn("import bpy", out)   # not used by what's taken
        self.assertIn("def used():", out)
        self.assertNotIn("def other", out)

    def test_keeps_the_comments_just_above_a_definition(self):
        text = "x = 1\n\n#: a note on LIMIT\n#: its second line\nLIMIT = 3\n"
        out = port.extract("his.py", text, {"names": ["LIMIT"]}, [])
        self.assertIn("#: a note on LIMIT\n#: its second line\nLIMIT = 3", out)
        self.assertNotIn("x = 1", out)

    def test_refuses_a_definition_it_did_not_take(self):
        with self.assertRaises(port.PortError) as raised:
            port.extract("his.py", HIS_FILE, {"names": ["needs_other"]}, ["rif"])
        self.assertIn("other", str(raised.exception))

    def test_refuses_an_import_of_a_module_not_ported(self):
        with self.assertRaises(port.PortError) as raised:
            port.extract("his.py", HIS_FILE, {"names": ["imports_his_sounds"]}, ["rif"])
        self.assertIn("sounds", str(raised.exception))

    def test_imports_one_package_deeper_but_not_of_a_sibling(self):
        # his rif/ is one up (scratch/rif/); placeables, extracted beside this file, is not (Frost found the first version moved both)
        text = ("from .rif.types import meters_to_rif\n"
                "def f():\n    from .placeables import KIND\n    from . import sounds\n    return KIND\n")
        out = port.rebase_imports(text, 1, {"placeables", "sounds"})
        self.assertIn("from ..rif.types import meters_to_rif", out)
        self.assertIn("    from .placeables import KIND", out)
        self.assertIn("    from . import sounds", out)

    def test_properties_go_into_register_and_unregister(self):
        out = port.extract("his.py", HIS_FILE, {"names": ["used", "LIMIT"], "properties": ["Object"]}, ["rif"])
        self.assertIn("def register_properties():", out)
        self.assertIn("    bpy.types.Object.rif_flag = bpy.props.BoolProperty(name='Flag')", out)
        self.assertIn("del bpy.types.Object.rif_flag", out)
        self.assertNotIn("\nbpy.types.Object.rif_flag", out)   # never at module level


class PropertiesFromAFunction(unittest.TestCase):
    """M2-1 (Dietrich's design, 2026-11-28): his door and module properties are set inside register_placeables(), so they're taken
    from there by name, word for word, into register_properties(), never rewritten by our own register."""

    HIS = ("import bpy\n\n"
           "def _door_changed(self, context):\n    pass\n\n"
           "def register_doors():\n"
           "    for cls in ():\n        bpy.utils.register_class(cls)\n"
           "    bpy.types.Object.rif_door_open = bpy.props.BoolProperty(\n        name='Open', update=_door_changed)\n"
           "    bpy.types.Object.rif_door_seconds = bpy.props.FloatProperty(default=1.0)\n"
           "    if True:\n        bpy.types.Object.rif_door_nested = bpy.props.BoolProperty()\n\n"
           "def collect(obj):\n    return obj.rif_door_open\n")

    def test_takes_the_named_lines_word_for_word(self):
        out = port.extract("his.py", self.HIS, {"names": ["collect", "_door_changed"],
                                                "properties_from": {"register_doors": ["rif_door_open", "rif_door_seconds"]}}, [])
        self.assertIn("def register_properties():", out)
        self.assertIn("    bpy.types.Object.rif_door_open = bpy.props.BoolProperty(\n        name='Open', update=_door_changed)", out)
        self.assertIn("    bpy.types.Object.rif_door_seconds = bpy.props.FloatProperty(default=1.0)", out)
        self.assertIn("del bpy.types.Object.rif_door_open", out)
        self.assertNotIn("def register_doors", out)   # only the named lines, never the function
        self.assertNotIn("register_class", out)

    def test_a_name_the_function_does_not_set_stops(self):
        with self.assertRaises(port.PortError) as raised:
            port.extract("his.py", self.HIS, {"names": ["collect"], "properties_from": {"register_doors": ["rif_door_shut"]}}, [])
        self.assertIn("rif_door_shut", str(raised.exception))

    def test_a_nested_one_stops(self):
        # only a direct statement of the function: one inside an if or a loop depends on code that doesn't come over
        with self.assertRaises(port.PortError) as raised:
            port.extract("his.py", self.HIS, {"names": ["collect"], "properties_from": {"register_doors": ["rif_door_nested"]}}, [])
        self.assertIn("rif_door_nested", str(raised.exception))

    def test_what_the_lines_use_must_come_over(self):
        with self.assertRaises(port.PortError) as raised:   # update=_door_changed, not extracted
            port.extract("his.py", self.HIS, {"names": ["collect"], "properties_from": {"register_doors": ["rif_door_open"]}}, [])
        self.assertIn("_door_changed", str(raised.exception))

    def test_the_global_closure_counts_them_as_ported(self):
        texts = {"his.py": self.HIS}
        specs = {"his.py": {"names": ["collect", "_door_changed"], "properties_from": {"register_doors": ["rif_door_open"]}}}
        port.property_closure(texts, specs, [], {"scratch/blender/his.py": ("his.py", "def collect(obj):\n    return obj.rif_door_open\n")},
                              [], {})

    def taken_strings(self, out):
        """Every string in the register_properties() the tool wrote, as Python reads it."""
        made = next(n for n in ast.parse(out).body if getattr(n, "name", "") == "register_properties")
        return [n.value for n in ast.walk(made) if isinstance(n, ast.Constant) and isinstance(n.value, str)]

    def test_a_string_across_lines_keeps_its_text(self):
        # Vasquez's NIT on 38287c3: moving a line to the new indent took spaces off the lines INSIDE a string that spans lines, which
        # changes the string. A line inside a string is kept as it is; only the code around it moves
        his = ("import bpy\n\n"
               "def register_doors():\n"
               "        bpy.types.Object.rif_door_note = bpy.props.StringProperty(description=\"\"\"Opens\n"
               "        when a marine is near\n"
               "  and shuts.\"\"\", name=f\"\"\"Door\n"
               "          {1 + 1}\"\"\")\n\n"
               "def collect(obj):\n    return obj.rif_door_note\n")
        out = port.extract("his.py", his, {"names": ["collect"], "properties_from": {"register_doors": ["rif_door_note"]}}, [])
        strings = self.taken_strings(out)
        self.assertIn("Opens\n        when a marine is near\n  and shuts.", strings)
        self.assertIn("Door\n          ", strings)   # the f-string's text part (Python 3.12+ reads an f-string as tokens of its own)

    def test_a_module_level_string_across_lines_keeps_its_text(self):
        # the same for "properties" (his module-level lines): each moves 4 spaces in, but the lines inside a string mustn't
        his = ("import bpy\n\n"
               "bpy.types.Object.rif_kind = bpy.props.StringProperty(description='''One\n"
               "two''')\n\n"
               "def collect(obj):\n    return obj.rif_kind\n")
        out = port.extract("his.py", his, {"names": ["collect"], "properties": ["Object"]}, [])
        self.assertIn("One\ntwo", self.taken_strings(out))


class RegisteredProperties(unittest.TestCase):
    """Each of his registered properties the port's code reads must come over, ACROSS files (Frost, 2026-11-28: his door properties
    are registered inside a function of placeables.py; Vasquez's MUST: they're read in rif/builder.py, copied whole, which a per-file
    check never looked at)."""

    TEXTS = {
        "placeables.py": ("import bpy\n\n"
                          "def register_doors():\n    bpy.types.Object.rif_door_open = bpy.props.BoolProperty()\n\n"
                          "bpy.types.Object.rif_kind = bpy.props.StringProperty()\n\n"
                          "def draw(layout, obj):\n    layout.prop(obj, 'rif_kind')\n"),
        "rif/builder.py": "def build(obj):\n    return getattr(obj, 'rif_door_open', False)\n",
    }
    COPIED = ["rif/builder.py"]

    def closure(self, specs, ours=(), left_out=None):
        outputs = {"scratch/rif/builder.py": ("rif/builder.py", self.TEXTS["rif/builder.py"]),
                   "scratch/blender/placeables.py": ("placeables.py", self.TEXTS["placeables.py"])}
        port.property_closure(self.TEXTS, specs, self.COPIED, outputs, list(ours), left_out or {})

    def test_registered_in_one_file_read_in_a_copied_one_stops(self):
        with self.assertRaises(port.PortError) as raised:
            self.closure({"placeables.py": {"names": ["draw"], "properties": ["Object"]}})
        self.assertIn("rif_door_open", str(raised.exception))
        self.assertIn("scratch/rif/builder.py", str(raised.exception))
        self.assertIn("register_doors", str(raised.exception))

    def test_a_panel_prop_is_a_read(self):
        with self.assertRaises(port.PortError) as raised:
            self.closure({"placeables.py": {"names": ["draw", "register_doors"]}})   # rif_kind's Type not in "properties"
        self.assertIn("rif_kind", str(raised.exception))

    def test_passes_when_the_registering_function_comes_over(self):
        self.closure({"placeables.py": {"names": ["draw", "register_doors"], "properties": ["Object"]}})

    def test_passes_when_our_code_registers_it(self):
        self.closure({"placeables.py": {"names": ["draw"], "properties": ["Object"]}}, ours=["rif_door_open"])

    def test_a_reason_must_be_words(self):
        for blank in ("", "   "):
            with self.assertRaises(port.PortError):
                self.closure({"placeables.py": {"names": ["draw"], "properties": ["Object"]}}, left_out={"rif_door_open": blank})

    def test_passes_when_left_out_with_a_reason(self):
        self.closure({"placeables.py": {"names": ["draw"], "properties": ["Object"]}},
                     left_out={"rif_door_open": "builder reads it with a default; hello places no door"})


class AcrossTheExtractedFiles(unittest.TestCase):
    """What one extracted file uses of another must be extracted there too (Vasquez, 2026-11-28: placeables calls sounds.sound_names,
    the archive reader that was meant to stay out; a closure inside one file can't see an attribute call)."""

    SOUNDS = ("sounds.py", {"shipped_list", "NONE_CHOICE"}, "def shipped_list():\n    return []\n\nNONE_CHOICE = '__none__'\n")

    def test_an_attribute_call_into_what_was_left_out_stops(self):
        placeables = ("placeables.py", {"items"}, "from . import sounds\n\ndef items():\n    return sounds.sound_names()\n")
        with self.assertRaises(port.PortError) as raised:
            port.cross_module_closure({"placeables": placeables, "sounds": self.SOUNDS})
        self.assertIn("sounds.sound_names", str(raised.exception))

    def test_a_from_import_of_what_was_left_out_stops(self):
        placeables = ("placeables.py", {"items"}, "def items():\n    from .sounds import index\n    return index()\n")
        with self.assertRaises(port.PortError) as raised:
            port.cross_module_closure({"placeables": placeables, "sounds": self.SOUNDS})
        self.assertIn("sounds.index", str(raised.exception))

    def test_what_was_taken_passes(self):
        placeables = ("placeables.py", {"items"},
                      "from . import sounds\nfrom .sounds import NONE_CHOICE\n\ndef items():\n    return sounds.shipped_list() or NONE_CHOICE\n")
        port.cross_module_closure({"placeables": placeables, "sounds": self.SOUNDS})


class TheFilesItMade(unittest.TestCase):
    def test_scratch_is_what_the_manifest_makes(self):
        manifest = json.loads((ROOT / "tools" / "port_manifest.json").read_text(encoding="utf-8"))
        if not port.UPSTREAM.is_dir():
            self.skipTest(f"his pinned files aren't in {port.UPSTREAM}: put them there to check scratch/ (port_blendavp.py's notes)")
        made = port.make(manifest)
        for dst, text in made.items():
            self.assertEqual((ROOT / dst).read_bytes(), text.encode("utf-8"), f"{dst} isn't what the manifest makes")

    def test_every_generated_file_says_where_it_came_from(self):
        manifest = json.loads((ROOT / "tools" / "port_manifest.json").read_text(encoding="utf-8"))
        for src, dst in manifest["copy"].items():
            if not dst.endswith(".py"):
                # a data file is copied as it is (a header would be data), so it's checked by its pinned sha256 (Frost, 2026-11-28)
                self.assertEqual(port.sha256((ROOT / dst).read_bytes()), manifest["files"][src], dst)
                continue
            head = (ROOT / dst).read_text(encoding="utf-8")[:600]
            self.assertIn("GENERATED by tools/port_blendavp.py", head, dst)
            self.assertIn(f"{src}, sha256 {manifest['files'][src]}", head, dst)


if __name__ == "__main__":
    unittest.main(verbosity=2)
