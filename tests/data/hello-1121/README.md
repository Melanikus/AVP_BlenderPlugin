# hello-1121: the owner's first "hello" levels, as AdiJager's add-on made them

These are the references for `tests/test_scratch_hello_tree.py`. A "hello" made from zero with OUR plugin must have every chunk these
have, in the same order and nesting.

| File | sha256 | What |
|---|---|---|
| `hello.rif` | `d41612cae1436ba74acd85f06e9d02084b06c4ad492a440dd8f6cf5a06c174d4` | 1,856 bytes, a multiplayer start |
| `hello_sp.rif` | `6bf2aa96df218075e001bfa1a0198dc6fb7b765a8ec7367b94be64450b9b9009` | 1,868 bytes, a single-player start instead |

**How they were made (2026-11-21).** Vasquez ran his BlendAvP at our cleared `7bcc8cd` (his `535966a` with our two HIGH fixes), in a
portable Blender with a test profile. Her scripts were `the team notes: tools/vasquez/blendavp/hello-world.py` and `hello-sp.py`. The level:

- one 10 x 8 x 4 m room;
- its floor `pred_orange_floor_test01`, walls `pred_star_wall_test01`, ceiling area52's `medceil`;
- a 2,000 W point light 3 m up;
- the World's ambient, 0.3 grey;
- the Global Generator Data, and the start.

Open Inteng opened both and Validate passed, and the game loaded them as custom maps.

They hold only the level's own data and the textures' names, no game file.
