# SPDX-License-Identifier: GPL-3.0-or-later
"""WHAT HE IS SHOWN WHEN A FILE OPENS (Frost, 2026-11-29; Vasquez's SHOULD 2 on 8a373eb: a frame rate changed on opening was said only in
the console log). track_import.opening_report gives the lines the add-on's load handler shows in a pop-up (__init__._show_on_screen):
what was keyed, what was left alone and why, and every word the opening said, the frame rate it set among them. A file whose tracks were
all keyed before opens quietly.
"""
import unittest

from avp_blender_plugin.track_import import opening_report


class OpeningReport(unittest.TestCase):
    def test_what_was_done_and_the_frame_rate_are_in_the_lines(self):
        lines = opening_report((21, 0, ["Genshd1_genlev01"], ["Genshd1_genlev02"],
                                ["Scene frame rate set to 60 a second, the rate the tracks are keyed at"]))
        self.assertIn("21 keyed", lines[0])
        self.assertTrue(any("Genshd1_genlev01" in line and "keys of their own" in line for line in lines))
        self.assertTrue(any("Genshd1_genlev02" in line and "moved" in line for line in lines))
        self.assertIn("Scene frame rate set to 60 a second, the rate the tracks are keyed at", lines)

    def test_a_track_not_played_is_shown_too(self):
        lines = opening_report((0, 3, [], [], ["Temple_M_distant: its track is not played here: it lasts 20008 s, more than the 600 s"]))
        self.assertTrue(any("not played here" in line for line in lines))

    def test_nothing_new_opens_quietly(self):
        self.assertEqual(opening_report((0, 21, [], [], [])), [])


if __name__ == "__main__":
    unittest.main()
