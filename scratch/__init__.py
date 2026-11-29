"""scratch: making a level from nothing in Blender (the owner, 2026-11-28: "I need to make a map from zero to fully test").

Its parts:
- scratch/rif/: the RIF writer, AdiJager's BlendAvP rif/ package at a pinned commit, made by tools/port_blendavp.py (never edited by
  hand: each file says where it came from, its sha256 and its patches);
- scratch/blender/: the pieces of his operators.py and placeables.py that read a scene for the writer, made by the same tool (named
  extraction, tools/port_manifest.json "extract");
- the rest of scratch/ is ours: the panel, the Add menu and the operators that place a room, a start and the Global Generator Data,
  Validate, and Export From Scratch.

The design: the team notes: director/design-drake-blendavp-scratch-export.md. His add-on and ours never collide: every name Blender registers
is renamed (tools/port_manifest.json "rename"). Game textures come from our memory_textures.py, which reads them out of the game's
archives in memory: nothing of an archive is ever written to disk here.
"""
