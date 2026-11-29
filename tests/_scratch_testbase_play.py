# SPDX-License-Identifier: GPL-3.0-or-later
"""testbase's list of steps for Hudson (Frost, 2026-11-28, M2-6 (b) of the team notes: director/design-frost-m2-6.md), made from the
testbase scene (tests/_scratch_testbase.py, Drake's M2-4): where each step goes comes from the modules as they were placed, so a
change to the layout moves the steps with it.

What he does, all on the floor (each a "goto", tests/_scratch_play.py):
  1. laps of a_room, round four points 2 m in from its walls: time for the aliens to be made in e_room, behind the shut door, out
     of sight (a generator never makes one while its module can be seen);
  2. b_corridor's middle;
  3. the floor 1.5 m before d_door, in c_room: the door opens as he comes up to it (it's set to open on approach, unlocked);
  4. e_room's middle, through the door;
  5. c_room's middle, and laps of c_room: time for the aliens to come to him.
How many laps is a setting: the first runs' data says how long a lap takes (M2-6 (d)).
"""

from _scratch_play import write_play

LAPS = 8                  # laps of a_room before the door, and of c_room after it, unless asked otherwise
IN_FROM_THE_WALLS = 2.0   # metres: the lap's corners stand this far from the room's walls
BEFORE_THE_DOOR = 1.5     # metres: where he stands in c_room for the door to open


def world_box(obj):
    """The object's box in the world, in metres: ((x, y, z) lowest, (x, y, z) highest)."""
    corners = [obj.matrix_world @ v.co for v in obj.data.vertices]
    return (tuple(min(c[k] for c in corners) for k in range(3)), tuple(max(c[k] for c in corners) for k in range(3)))


def _middle(box):
    (x0, y0, z0), (x1, y1, _) = box
    return ((x0 + x1) / 2.0, (y0 + y1) / 2.0, z0)


def _laps(box, name, laps):
    (x0, y0, z0), (x1, y1, _) = box
    d = IN_FROM_THE_WALLS
    corners = [(x0 + d, y0 + d, z0), (x1 - d, y0 + d, z0), (x1 - d, y1 - d, z0), (x0 + d, y1 - d, z0)]
    return [(corner, f"{name} lap {lap + 1} corner {k + 1}") for lap in range(laps) for k, corner in enumerate(corners)]


def testbase_steps(made, laps_before=LAPS, laps_after=LAPS):
    """[(Blender point in metres, step name)], from the placed modules `made` ({name: object}, tests/_scratch_testbase.py)."""
    a, b, c, d, e = (world_box(made[name]) for name in ("a_room", "b_corridor", "c_room", "d_door", "e_room"))
    (door_x0, door_y0, _), (_, door_y1, _) = d
    if abs(c[1][0] - door_x0) > 1e-6:
        raise ValueError("c_room doesn't meet d_door at the door's -x face: the layout isn't testbase's")
    before_the_door = (door_x0 - BEFORE_THE_DOOR, (door_y0 + door_y1) / 2.0, c[0][2])
    return (_laps(a, "a_room", laps_before)
            + [(_middle(b), "b_corridor"), (before_the_door, "c_room before d_door"), (_middle(e), "e_room"),
               (_middle(c), "c_room")]
            + _laps(c, "c_room", laps_after))


def write_testbase_play(made, path, laps_before=LAPS, laps_after=LAPS):
    """Writes testbase_sp's list to `path` (a new file); returns (its text, the steps)."""
    steps = testbase_steps(made, laps_before, laps_after)
    notes = ["testbase_sp: Hudson's steps (play=yes), made from the testbase scene by tests/_scratch_testbase_play.py",
             f"{laps_before} laps of a_room while aliens are made behind the shut door, then the corridor, the door,",
             f"e_room, and {laps_after} laps of c_room for the aliens to come. Places: the level's millimetres, on the floor."]
    return write_play(path, notes, steps), steps
