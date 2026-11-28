# SPDX-License-Identifier: GPL-3.0-or-later
"""The game texture names memory_textures.py takes from a pack (Frost, 2026-11-28, on Vasquez's Low on 58949f5).

A pack's own spelling of a texture's name (MemoryTextures.names) goes into a new level's RIM_PATH, and from there into the level's
BMPNAMES (scratch/ui.py). So a name is refused when it holds an ASCII control character (0x00-0x1f, 0x7f), as it already was for a drive,
a leading slash, or an empty, "." or ".." part; and a name that passes keeps its pack's spelling (letters' case and backslashes).
No stock name holds a control character (2,548 member names in the Steam copy's packs, 2026-11-28).
"""

import os
import struct
import tempfile
import unittest

from avp_blender_plugin.memory_textures import MemoryTextures, game_path


def pack(names):
    """A tiny RFFL pack: each member 12 bytes of nothing, named as given."""
    directory = b""
    for index, name in enumerate(names):
        entry = struct.pack("<II", index * 12, 12) + name.encode("latin-1") + b"\0"
        directory += entry + b"\0" * ((-len(entry)) % 4)
    data = b"\0" * (12 * len(names))
    return struct.pack("<4sIIII", b"RFFL", 0, len(names), len(directory), len(data)) + directory + data


class GamePathControlCharacters(unittest.TestCase):
    def test_every_control_character_is_refused(self):
        for code in list(range(0x00, 0x20)) + [0x7f]:
            with self.subTest(code=code), self.assertRaises(ValueError):
                game_path("graphics\\Envrnmts\\Derelict\\Blue" + chr(code) + ".RIM")

    def test_a_stock_name_passes(self):
        self.assertEqual(game_path("graphics\\Envrnmts\\Derelict\\Frame & Panels.RIM"), "graphics/envrnmts/derelict/frame & panels.rim")


class PackNames(unittest.TestCase):
    def test_a_name_keeps_its_packs_spelling(self):
        with tempfile.TemporaryDirectory() as root:
            os.mkdir(os.path.join(root, "fastfile"))
            with open(os.path.join(root, "fastfile", "Tex1.FFL"), "wb") as handle:
                handle.write(pack(["graphics\\Envrnmts\\Derelict\\Agrill floor.RIM"]))
            textures = MemoryTextures(root)
        self.assertEqual(textures.names, {"graphics/envrnmts/derelict/agrill floor.rim": "graphics\\Envrnmts\\Derelict\\Agrill floor.RIM"})

    def test_a_pack_with_a_control_character_in_a_name_is_refused(self):
        with tempfile.TemporaryDirectory() as root:
            os.mkdir(os.path.join(root, "fastfile"))
            with open(os.path.join(root, "fastfile", "Tex1.FFL"), "wb") as handle:
                handle.write(pack(["graphics\\Envrnmts\\Derelict\\Blue\x1b[31m.RIM"]))
            with self.assertRaises(ValueError):
                MemoryTextures(root)


if __name__ == "__main__":
    unittest.main()
