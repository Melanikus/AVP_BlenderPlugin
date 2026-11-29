# SPDX-License-Identifier: GPL-3.0-or-later
"""Hudson's list of steps for a level made here: the file `<level>.play` that the game's test player Hudson reads from its
HudsonChains folder with play=yes, and walks, step by step, on his own feet (Frost, 2026-11-28, M2-6 (b) of
the team notes: director/design-frost-m2-6.md). For a custom map the game names the level "Custom/<name>", so the file goes in
HudsonChains\\Custom\\<name>.play in the game's folder.

Each step here is a "goto": walk to a place, and nothing else. (A "walk" step is for a walk-in switch and needs an object of its
name; without one Hudson says "there's nothing called ... here" and the step doesn't count: hudson_play.cpp:4457 at avpx_main
0a57a97d.) A goto worked if his way on the grid went all the way there.

THE PLACE is the level's own: millimetres, the game's axes, converted from Blender's metres by the very functions the export uses
(scratch/rif/types.py: blender_to_rif_axis, Blender (x, y, z) is the game's (x, -z, y); meters_to_rif, a metre is 1000). So a
point on a floor in Blender is a point on the same floor in the game.

THE GAME'S RULES for the file, each one checked here first, so a list made here is never refused (3dc/avp/hudson_play_steps.h at
0a57a97d): a line is the word, three whole numbers, " | " and a name; a name is 1 to 80 plain characters (space to ~) with no "|"
and no space at its end; a number has at most 8 digits and is at most 64 km (64,000,000 mm) from the middle; a line is at most 300
characters; there are 1 to 256 steps; the file is at most 256 KiB. Lines end with "\\n" (the game also takes "\\r\\n").
"""

from avp_blender_plugin.scratch.rif.types import blender_to_rif_axis, meters_to_rif

LONGEST_NAME = 80            # kHudsonPlayLongestName
LONGEST_LINE = 300           # kHudsonPlayLongestLine
MOST_STEPS = 256             # kHudsonPlayMostSteps
MOST_BYTES = 256 * 1024      # kHudsonPlayMostBytes
FURTHEST = 64000000          # kHudsonPlayFurthest, in millimetres
MOST_DIGITS = 8              # HudsonPlay_ReadWholeNumber


class StepRefused(ValueError):
    """A step the game would refuse: its words say why."""


def rif_point(point):
    """A Blender point, in metres, as the level's place: whole millimetres on the game's axes."""
    return tuple(meters_to_rif(c) for c in blender_to_rif_axis(*point))


def goto_line(point, name):
    """One "goto" step to the Blender point `point` (metres), named `name` (only for the log)."""
    if not name or len(name) > LONGEST_NAME:
        raise StepRefused(f"a step's name is 1 to {LONGEST_NAME} characters, not {len(name)}")
    if any(not " " <= letter <= "~" or letter == "|" for letter in name) or name.endswith(" "):
        raise StepRefused(f"the name {name!r} can only have plain characters, no '|', and no space at its end")
    place = rif_point(point)
    for number in place:
        if abs(number) > FURTHEST or len(str(abs(number))) > MOST_DIGITS:
            raise StepRefused(f"{name}: {number} mm is further than the game takes ({FURTHEST} mm)")
    line = "goto {} {} {} | {}".format(*place, name)
    if len(line) > LONGEST_LINE:
        raise StepRefused(f"{name}: the line is {len(line)} characters, more than {LONGEST_LINE}")
    return line


def play_text(notes, steps):
    """The whole file: each note a "# " line, then one goto line per (point, name) in `steps`."""
    if not 1 <= len(steps) <= MOST_STEPS:
        raise StepRefused(f"a list has 1 to {MOST_STEPS} steps, not {len(steps)}")
    lines = [f"# {note}" for note in notes] + [goto_line(point, name) for point, name in steps]
    for line in lines[:len(notes)]:
        if len(line) > LONGEST_LINE or "\n" in line or "\r" in line:
            raise StepRefused("a note is one line of at most 300 characters")
    text = "\n".join(lines) + "\n"
    if len(text.encode("ascii")) > MOST_BYTES:
        raise StepRefused(f"the list is more than {MOST_BYTES} bytes")
    return text


def write_play(path, notes, steps):
    """Writes the list to `path`, a new file ("x": one that's there already is never written over)."""
    text = play_text(notes, steps)
    with open(path, "xb") as handle:
        handle.write(text.encode("ascii"))
    return text
