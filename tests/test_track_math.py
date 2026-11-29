"""THE GAME'S TRACK MATH, and the fitter that writes the fewest sections (Frost, 2026-11-22; the owner: "fewest that match").

track_math.py is plain Python (no bpy), so these run anywhere: in Blender through tests/__init__.py's run_all, or python -m unittest.
What the game does, at avpx 0de2af86 (and in Rebellion's AvP_Classic.exe, the same code; the team's design note blendavp-tracks-design.md):
- a section's turn is a SLERP the short way (track.cpp:459-468 negates quat_end when the dot is below 0), at constant angular speed;
- its pivot moves LINEARLY at constant speed, and the object sits at pivot + turn x offset (track.cpp:355-380);
- with flag 0x8 and 3 or more sections, the place is a uniform Catmull-Rom through the pivots (offset ignored; track.cpp:597-703) and the
  turn is squad (track.cpp:705-717, MakeControlQuat);
- times are 16.16 fixed-point seconds; each section takes at least 65 (chunk_object.cpp), and a track has at most 5825 sections (one 1 MiB
  pool block of 180-byte sections, mempool.cpp).
"""
import math
import time
import unittest

from avp_blender_plugin import track_math as tm


def turn_about(axis, degrees):
    """A unit quaternion (w, x, y, z) for a turn about an axis."""
    half = math.radians(degrees) / 2
    length = math.sqrt(sum(a * a for a in axis))
    return (math.cos(half),) + tuple(math.sin(half) * a / length for a in axis)


def angle_between(q0, q1):
    d = abs(tm.qdot(tm.qnormal(q0), tm.qnormal(q1)))
    return math.degrees(2 * math.acos(min(1.0, d)))


class GameInterpolation(unittest.TestCase):
    def test_slerp_takes_the_short_way(self):
        start = turn_about((0, 1, 0), 0)
        end = tm.qneg(turn_about((0, 1, 0), 90))   # the same turn, the other sign: the game negates it and goes the short way
        half = tm.game_slerp(start, end, 0.5)
        self.assertAlmostEqual(angle_between(half, turn_about((0, 1, 0), 45)), 0, places=6)

    def test_slerp_constant_angular_speed(self):
        start, end = turn_about((1, 2, 3), 10), turn_about((1, 2, 3), 130)
        for k in range(11):
            self.assertAlmostEqual(angle_between(tm.game_slerp(start, end, k / 10), turn_about((1, 2, 3), 10 + 12 * k)), 0, places=5)

    def test_linear_section_place_is_pivot_plus_turned_offset(self):
        section = tm.Section(quat_start=turn_about((0, 1, 0), 0), quat_end=turn_about((0, 1, 0), 90),
                             pivot_start=(0, 0, 0), pivot_end=(1000, 0, 0), offset=(500, 0, 0), time=65536)
        place, turn = tm.section_pose(section, 0.5)
        expected_turn = turn_about((0, 1, 0), 45)
        self.assertAlmostEqual(angle_between(turn, expected_turn), 0, places=6)
        turned = tm.rotate(expected_turn, (500, 0, 0))
        for got, want in zip(place, (500 + turned[0], turned[1], turned[2])):
            self.assertAlmostEqual(got, want, places=6)

    def test_catmull_rom_matches_the_games_formula(self):
        p0, p1, p2, p3 = (0, 0, 0), (1000, 0, 0), (2000, 1000, 0), (3000, 1000, 500)
        for u in (0, 0.25, 0.5, 0.75, 1):
            got = tm.catmull_rom(p0, p1, p2, p3, u)
            for axis in range(3):   # SmoothTrackPosition, track.cpp:686-703, in floats
                a = -p0[axis] + 3 * p1[axis] - 3 * p2[axis] + p3[axis]
                b = 2 * p0[axis] - 5 * p1[axis] + 4 * p2[axis] - p3[axis]
                c = -p0[axis] + p2[axis]
                self.assertAlmostEqual(got[axis], (a * u ** 3 + b * u ** 2 + c * u) / 2 + p1[axis], places=6)

    def test_squad_passes_through_its_keys(self):
        keys = [turn_about((0, 0, 1), d) for d in (0, 40, 100, 130)]
        sections = [tm.Section(quat_start=keys[i], quat_end=keys[i + 1], pivot_start=(i * 1000, 0, 0), pivot_end=((i + 1) * 1000, 0, 0),
                               offset=(0, 0, 0), time=65536) for i in range(3)]
        track = tm.Track(sections=sections, flags=tm.FLAG_SMOOTH)
        for i, key in enumerate(keys):
            _, turn = tm.track_pose(track, min(i * 65536, 3 * 65536))
            self.assertAlmostEqual(angle_between(turn, key), 0, places=4, msg=f"key {i}")

    def test_smooth_needs_three_sections(self):
        two = tm.Track(sections=[tm.Section(turn_about((0, 0, 1), 0), turn_about((0, 0, 1), 0), (0, 0, 0), (1000, 0, 0), (0, 0, 0), 65536),
                                 tm.Section(turn_about((0, 0, 1), 0), turn_about((0, 0, 1), 0), (1000, 0, 0), (1000, 1000, 0), (0, 0, 0), 65536)],
                       flags=tm.FLAG_SMOOTH)
        place, _ = tm.track_pose(two, 32768)   # linear, as the game plays a smooth flag under 3 sections
        self.assertAlmostEqual(place[0], 500, places=6)
        self.assertAlmostEqual(place[1], 0, places=6)


class FileQuaternions(unittest.TestCase):
    def test_file_order_and_back(self):
        q = turn_about((1, -2, 0.5), 77)
        self.assertEqual(tm.quat_from_file(tm.quat_to_file(q)), q)

    def test_conjugate_math_agrees_for_slerp(self):
        # the game slerps the CONJUGATE of the file's quaternions (object_setup.cpp:293-300); for slerp that is the same turn, conjugated
        a, b = turn_about((0, 1, 0), 20), turn_about((1, 0, 0), 70)
        direct = tm.game_slerp(a, b, 0.3)
        via_game = tm.qconj(tm.game_slerp(tm.qconj(a), tm.qconj(b), 0.3))
        self.assertAlmostEqual(angle_between(direct, via_game), 0, places=9)


def sampled(pose_of, seconds, fps=60):
    """(time in 16.16 seconds, place, turn) at every frame of a motion."""
    frames = int(round(seconds * fps))
    return [(int(round(k * 65536 / fps)),) + pose_of(k / fps) for k in range(frames + 1)]


class Fitter(unittest.TestCase):
    def assertFollows(self, track, samples, millimetres=1.0, degrees=0.1):
        for time, place, turn in samples:
            got_place, got_turn = tm.track_pose(track, time)
            self.assertLessEqual(math.dist(got_place, place), millimetres + 1e-6, f"place at {time}")
            self.assertLessEqual(angle_between(got_turn, turn), degrees + 1e-6, f"turn at {time}")

    def test_a_straight_constant_move_is_one_section(self):
        samples = sampled(lambda s: ((1000 * s, 0, -250 * s), turn_about((0, 1, 0), 0)), 2)
        track = tm.fit(samples)
        self.assertEqual(len(track.sections), 1)
        self.assertFollows(track, samples)

    def test_a_spin_is_split_under_180_degrees_and_exact(self):
        samples = sampled(lambda s: ((0, 0, 0), turn_about((0, 1, 0), 120 * s)), 3)   # 360 degrees in 3 s, constant speed
        track = tm.fit(samples)
        self.assertEqual(len(track.sections), 3)   # each under 180 degrees (track_math.MOST_TURN_IN_A_SECTION): a steady spin is exact at any size
        for section in track.sections:
            self.assertLess(angle_between(section.quat_start, section.quat_end), 180)
        self.assertFollows(track, samples)

    def test_easing_costs_sections_and_stays_within_tolerance(self):
        def eased(s):
            u = s * s * (3 - 2 * s)   # Blender's default ease in and out
            return ((2000 * u, 0, 0), turn_about((0, 0, 1), 0))
        samples = sampled(eased, 1)
        track = tm.fit(samples)
        self.assertGreater(len(track.sections), 1)
        self.assertFollows(track, samples)

    def test_times_add_up_exactly_and_respect_the_shortest(self):
        samples = sampled(lambda s: ((math.sin(s * 7) * 3000, s * 500, 0), turn_about((0, 1, 0), 200 * s)), 2.5)
        track = tm.fit(samples)
        self.assertEqual(sum(section.time for section in track.sections), samples[-1][0])
        self.assertTrue(all(section.time >= tm.SHORTEST_SECTION for section in track.sections))
        self.assertFollows(track, samples)

    def test_too_many_sections_is_refused(self):
        samples = sampled(lambda s: ((math.sin(s * 300) * 5000, 0, 0), turn_about((0, 1, 0), 0)), 120, fps=60)
        with self.assertRaises(ValueError):
            tm.fit(samples, most_sections=10)

    def test_an_arc_round_an_offset_pivot_is_one_section_with_that_offset(self):
        # a door: the object 1.5 m from a pivot that stays still, 90 degrees in a second. The game stores it as ONE section with that
        # offset; fitted with the same offset it comes back as one, and without it (the object's own origin as the pivot) it can't
        door = tm.Track(sections=[tm.Section(turn_about((0, 1, 0), 0), turn_about((0, 1, 0), 90), (0, 0, 0), (0, 0, 0), (1500, 0, 0), 65536)])
        samples = tm.track_samples(door, 60)
        self.assertEqual(len(tm.fit(samples, offset=(1500, 0, 0)).sections), 1)
        self.assertGreater(len(tm.fit(samples).sections), 1)
        self.assertFollows(tm.fit(samples, offset=(1500, 0, 0)), samples)

    def test_a_smooth_tracks_own_motion_comes_back_smooth_in_as_few_sections(self):
        # five sections of the game's own smooth track (a curving path, turning as it goes), played at 60 frames a second, fitted again
        # with its knots as the hint: the game's spline is recovered, in no more sections than it had
        places = [(0, 0, 0), (2000, 0, 500), (3000, 1500, 500), (2500, 3000, 0), (500, 3500, -500), (-1000, 2500, 0)]
        turns = [turn_about((0, 0, 1), d) for d in (0, 30, 75, 120, 160, 200)]
        source = tm.Track(sections=[tm.Section(turns[i], turns[i + 1], places[i], places[i + 1], (0, 0, 0), 39322) for i in range(5)],
                          flags=tm.FLAG_SMOOTH)
        samples = tm.track_samples(source, 60)
        hint = [min(range(len(samples)), key=lambda k: abs(samples[k][0] - i * 39322)) for i in range(6)]
        track = tm.fit(samples, smooth=True, hint=hint)
        self.assertTrue(track.flags & tm.FLAG_SMOOTH)
        self.assertLessEqual(len(track.sections), 5)
        self.assertFollows(track, samples)

    def test_smooth_is_dropped_for_linear_when_linear_needs_fewer(self):
        # a steady circle: the game's smooth spline halves the speed at its first and last knots (track.cpp:610-627), so it would need knots
        # every frame or two at the ends; linear does it in fewer, so linear is written, and the result says why
        samples = sampled(lambda s: ((3000 * math.cos(s), 3000 * math.sin(s), 400 * s), turn_about((0, 0, 1), math.degrees(s))), 3)
        linear = tm.fit(samples)
        track = tm.fit(samples, smooth=True)
        self.assertLessEqual(len(track.sections), len(linear.sections))
        if not track.flags & tm.FLAG_SMOOTH:
            self.assertIn("smooth", track.note)
        self.assertFollows(track, samples)


class BlenderKeys(unittest.TestCase):
    """The import keys a track on its object: its section boundaries, and only the extra frames Blender's linear keys need to stay on the
    game's path (an arc from an offset, slerp's steady speed against Blender's four-number lerp)."""

    def blender_play(self, keys, times, places, turns, k):
        before = max(i for i in keys if times[i] <= times[k])
        after = min(i for i in keys if times[i] >= times[k])
        t = 0 if after == before else (times[k] - times[before]) / (times[after] - times[before])
        place = tuple(places[before][a] + (places[after][a] - places[before][a]) * t for a in range(3))
        return place, tm.blender_lerp(turns[before], turns[after], t)

    def check(self, track, fps=60):
        samples = tm.track_samples(track, fps)
        times = [s[0] for s in samples]
        places, turns = [s[1] for s in samples], [s[2] for s in samples]
        boundaries, total = [], 0
        for section in track.sections:
            total += section.time
            boundaries.append(times.index(total) if total in times else None)
        keys, turns = tm.choose_keys(times, places, turns, required=[b for b in boundaries if b is not None])
        for b in boundaries:
            self.assertIn(b, keys)
        for k in range(len(times)):
            place, turn = self.blender_play(keys, times, places, turns, k)
            self.assertLessEqual(math.dist(place, places[k]), tm.TOLERANCE_MM + 1e-6)
            self.assertLessEqual(angle_between(turn, turns[k]), tm.TOLERANCE_DEGREES + 1e-6)
        return keys, samples

    def test_a_straight_section_needs_only_its_two_ends(self):
        section = tm.Section(turn_about((0, 1, 0), 0), turn_about((0, 1, 0), 0), (0, 0, 0), (3000, 0, 0), (0, 0, 0), 2 * 65536)
        keys, samples = self.check(tm.Track(sections=[section]))
        self.assertEqual(keys, [0, len(samples) - 1])

    def test_a_turn_about_an_offset_pivot_gets_the_keys_its_arc_needs(self):
        # a door-like swing: the object 1.5 m from its pivot, 90 degrees in a second; its place runs on an arc, which straight keys
        # can only follow with more of them
        section = tm.Section(turn_about((0, 1, 0), 0), turn_about((0, 1, 0), 90), (0, 0, 0), (0, 0, 0), (1500, 0, 0), 65536)
        keys, samples = self.check(tm.Track(sections=[section]))
        self.assertGreater(len(keys), 2)
        self.assertLess(len(keys), len(samples))


class HowLongATrackMayBe(unittest.TestCase):
    """Vasquez's MEDIUM on 8a373eb (11-29), measured: a track is sampled at every frame of its length, at import and on every .blend
    opened, and a section's time is any int32 (32,767 s). One such section took about 2 minutes and 0.8 GB before any pose; 4,096 of them
    can never finish, so a crafted level hangs Blender as it opens. The length is now checked first, from the sections' own times."""

    def test_one_int32_section_is_refused_at_once_before_any_sampling(self):
        section = tm.Section(turn_about((0, 1, 0), 0), turn_about((0, 1, 0), 90), (0, 0, 0), (0, 0, 0), (0, 0, 0), 2 ** 31 - 1)
        track = tm.Track(sections=[section])
        started = time.perf_counter()
        with self.assertRaises(ValueError) as refused:
            tm.check_length(track)
        with self.assertRaises(ValueError):
            tm.track_samples(track, 60)   # the sampler checks it too, so nothing reaches it unchecked
        self.assertLess(time.perf_counter() - started, 1.0, "refused at once, not after sampling")
        self.assertIn("s, more than the", str(refused.exception))

    def test_the_bound_keeps_every_ordinary_stock_track(self):
        # MEASURED 11-29 over the 663 stock tracks: the longest but two is 54 s (Genshd1 radar01/02); two outliers, Temple_M distant
        # (20,008.5 s) and Furyall outsideA (5,000.7 s), aren't played here, in words, and keep their own bytes
        self.assertGreaterEqual(tm.MOST_TRACK_SECONDS, 10 * 54)
        self.assertLess(tm.MOST_TRACK_SECONDS, 5000)
        long_enough = tm.Track(sections=[tm.Section(turn_about((0, 1, 0), 0), turn_about((0, 1, 0), 0), (0, 0, 0), (0, 0, 0), (0, 0, 0),
                                                    54 * tm.FIXED)])
        tm.check_length(long_enough)   # no refusal

    def test_a_level_may_play_so_many_seconds_of_tracks_in_all(self):
        # MEASURED 11-29: the stock level with the most played seconds is Area52, 402 s; the budget is 1,200
        budget = tm.TrackBudget()
        self.assertEqual(budget.left, tm.MOST_LEVEL_TRACK_SECONDS)
        self.assertGreaterEqual(tm.MOST_LEVEL_TRACK_SECONDS, 2 * 402)
        self.assertTrue(budget.take(500 * tm.FIXED))
        self.assertTrue(budget.take(500 * tm.FIXED))
        self.assertFalse(budget.take(300 * tm.FIXED), "over the level's budget: not taken")
        self.assertEqual(budget.left, tm.MOST_LEVEL_TRACK_SECONDS - 1000)


if __name__ == "__main__":
    unittest.main()
