# Changelog

All notable changes to AvP RIF Importer are documented in this file.
The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.0.0-alpha.6] - 2026-11-29

### Added

- **A level from zero.** The **AvP: New level** panel (the 3D view's **AvP** tab, and **Add > AvP**) places each piece centred on the
  3D cursor: **Place Room** (a box with a doorway on each wall ticked), **Place Corridor** (open at both ends, along X or Y), **Place
  Door** (shut and unlocked, opening on approach; Starts open, Locked, Opens on approach, Open and Close time in its box), **Player
  Start**, **Multiplayer Start**, **Global Generator Data** and **Alien Generator**.
  - **Load Game Textures** reads the game's own textures from its packs; each room's Floor, Walls and Ceiling are picked in its box.
  - **Validate Level** says whether the level can be exported and warns about what won't work.
  - **Export From Scratch** writes the level as a `.rif` named as the game's Custom maps list it.
  - Tested end to end on a one-room and a five-room level: Open Inteng opened, linked, plotted and exported them, and AvPx loaded each
    as a custom map.
- **Level tracks move in Blender.** With **Animate Level Tracks** (on by default, **FPS** 60), every track the game plays moves on its
  own object at the game's time. A track's four ticks (Loop Track, Loop back and forth, Playing at start, Use Track Smoothing) are
  kept on its object and exported. The scene's frame rate and end follow the tracks.
- **A .blend saved with alpha.5 plays its tracks when it is opened**, with no new import. Objects already keyed, with keys, NLA strips
  or drivers of their own, or moved since the import, are left as they are.
- **The tracks you key export.** With **Strict Level Import**, keys added or changed on a track object export as its track, fitted
  from the key poses; untouched tracks are written back exactly. What can't be a track (scale keys, keys on a module, an object the
  game moves its own way) is named in Export's report, and the rest of the level is still written.
- **Use the original textures.** When an object holds Blender's copies of the level's materials, its AvP panel says so and this
  button gives every object of the level the level's own materials back.

### Fixed

- **A module with several points moved exports.** It used to be refused ("This testable case exports exactly one moved vertex"); it
  is now written whole, as a reshaped module is.
- **A door's closed pose made from a copy exports.** A copy made with Ctrl+C / Ctrl+V was skipped ("has changed faces, edges or
  materials") because it gets copies of the door's materials. A pose is refused now only for changed faces or edges; a pose with
  other textures exports its points with a warning (the game shows every pose with the door's textures). Export's last line says
  "`<door>`'s closed pose written from `<door>_MORPH`" instead of "no exportable changes".
- **A pose's name is matched in any letter case** (`Level_Door_MORPH` is `Level_door`'s), and a `_MORPH` copy that pairs with no door
  is named, with the door it meant, in Export's report and in **AvP Door Poses**; the rest of the level is still written.
- **A plain copy of a module says what it is**: "`<copy>` and `<module>` are one module of the level (one is a copy of the other):
  Export can't add a module to a level, so nothing was saved".
- **Copied textures are the level's own.** Blender's copies of a level material (`<name>.001` ..., the same game texture, the same
  pixels) count as the original in every export path; nothing new is written for them. A module holding such copies with a point
  moved used to stop the whole export.

### Known limits

- Only the boxes the New level commands make are tested; a room reshaped by hand before export isn't.
- A track longer than 600 s, or a level whose tracks last more than 1,200 s in all, isn't played in Blender, and is written back as
  it was. A track has at most 5,825 sections; one section turns at most 179.9 degrees.
- Export can't add a module to a level: a copy of a module is only taken as a door's closed pose.

## [1.0.0-alpha.5] - 2026-11-22

### Added

- **Export the shape as it is.** A module edited the way Blender edits (vertices welded, faces extruded, cut or deleted, a
  material slot changed, new faces on a reshaped original) used to be refused at Export ("Append both new vertices and faces; do
  not remove original geometry", "New geometry must preserve all original vertices, faces, UVs and materials"). Export now
  rebuilds such a module whole from its mesh (whole_shape.py). It writes, as one set, the module's points, polygons, UV lists,
  normals, merge pairs, counts, box and radius, and the baked light colours on its object. Everything else in the level is kept
  byte for byte.
  - A record the mesh didn't change keeps its exact bytes, so a module nobody touched comes back identical.
  - A quad is written only when it is flat within 1 game unit and convex, otherwise as triangles. Every polygon has 3 or 4 corners.
  - New or moved points take the baked colour of the nearest original point. That is an approximation until a lighting rebake
    exists.
  - Export names the modules it rebuilt, and says to link their AI again in Open Inteng where a doorway or a floor moved.
  - Still refused, by name:
    - shapes with a door's poses, animation, animated textures, an external bitmap list or a prebuilt header;
    - shapes shared by several placements;
    - a module moved as an object;
    - more than 10000 points.

- **Each imported face says which polygon of the level it came from.** Every face of an imported mesh carries two numbers,
  `avp_blender_plugin_source_polygon` (its polygon's place in the shape's list, plus 1; a quad's two triangles both carry it) and
  `avp_blender_plugin_source_shape` (a token of its shape for this import, also on the object as `avp_blender_plugin_shape_token`).
  Blender carries both through the edits a mapper makes (E on faces and edges, Shift+D, the knife, Alt+J and loop cuts, merges, P
  and Ctrl+J, a .blend saved and opened again), so an export that rebuilds a reshaped module can give each face its polygon's kind,
  and a refusal can name the face. 0 means none: a face made from nothing, or an extruded wall on the module's open edge (Blender
  has no face across that edge to copy from). A module joined in from another import keeps its own token, so it never passes as ours.

### Fixed

- **A texture pick on a reshaped module goes on the faces you selected, original or new.** On a module whose shape changed (faces
  cut, merged or extruded, an original point gone, new faces added), the texture picker and the UV editor's image drop-down used to
  refuse a pick on an original face ("Select only new faces", "New geometry must preserve ..."; the owner, 2026-11-22, on kens_co_op's
  bunker entrance). Such a module is now rebuilt from its faces on Export, so a pick gives the picked level RIM to exactly the selected
  faces, as their material, even a face that was a flat colour, and the UV editor keeps showing it. A module still of its imported shape
  keeps the exact way: whole polygons, their texels kept.

- **A refused texture pick stays on screen and says why.** Picking a level RIM in the UV editor's image drop-down for faces the add-on
  can't give it to used to flash: the refusal went only to the status bar, and "the UV editor follows the selected face's texture" put the
  face's own image back half a second later (the owner, 2026-11-22: "it flashes ... and goes back to previous/does not change"). Now the
  pick stays in the UV editor until another face is selected, and a pop-up says why.

- **The new-geometry refusals say what in the edit did it.** "New geometry must preserve all original vertices, faces, UVs and
  materials" and "Append both new vertices and faces; do not remove original geometry" now name the object and count what changed:
  original vertices gone (welded or deleted), original vertices moved, original faces cut, merged or extruded, a material slot or UVs of
  original faces changed, faces added with no new vertex. When only moved vertices stand in the way, the refusal gives the two-pass way
  that keeps the work. The pick and Export say the same words.

## [1.0.0-alpha.0 to 1.0.0-alpha.4] - up to 2026-11-17

The alpha releases before 1.0.0-alpha.5 had no section of their own; what they changed since 1.3.2 is below.

### Added

- **Every level imports; what can't be loaded is named, kept and saved unchanged.** A texture or bitmap that isn't
  anywhere no longer stops an import: it gets a magenta placeholder material named after it (`<level>_MISSING_<file>`),
  as the game itself draws such a polygon untextured (`chunk_load.cpp` `copy_to_shapeheader`). A shape or object the
  reader can't read is left out of the scene instead of stopping the import. A level with no game data anywhere
  imports with every texture a placeholder. Each item is shown in red in Blender (one line each) and written to
  `<level>-import-log.txt` beside the level. The level's own bytes for all of them are copied through unchanged on
  export, an edit never touches them, and an export that would make a readable part unreadable is refused. All 63 stock
  levels import (19 did not on alpha.3).

- **Linked shape RIFs are followed.** The new **Shape RIFs** import option, and by default the game data's or Steam's
  `Tools\shape_rifs`, supply the bitmaps of a level's linked pickup and weapon shapes (such as `SADAR.rif`). The level's
  own copy of the shape is still what is drawn and saved.

- **Morph doors as two editable meshes.** Every morphing door, lift door and switch door now imports as the door open
  and a hidden `<door>_MORPH` mesh closed (the game's SUBSHAPE; the game takes the shape as open and the stored pose as
  closed, `object_setup.cpp` 1845-1901): the door's faces, UVs and materials with the pose's own vertices. Vertex moves
  in either mesh export, any number of them, with the normals of the faces they touch and the pose's radius and extents
  grown to fit. Only the vertex count has to match between the poses, as in the game, which draws the open door's faces
  in both. **AvP Door Poses** switches between the poses and plays the door between the two meshes as they are now, in
  the straight line the game uses. Only modules get poses: the game never opens a placed object (stock: 760 morph
  shapes in 63 levels, one of them on a placed platform lift, odobenus `DoorLift01`).

- **Make a door from a module.** A copy of a module named `<module>_MORPH`, with the same vertices moved to where the
  door is closed, exports as the module's morph data: one SUBSHAPE and a FRMMORPH from open to closed, laid out as the
  stock doors have them. With no strategy the game makes it a proximity door (`object_setup.cpp`
  `deal_with_module_object`).

- **A log file for every Blender session.** In the extension's own user folder (`logs`, made by Blender for the add-on), one
  `session-<date>-<time>-<id>.log` per Blender session holds, with the time of each line, every message an operator showed
  you, every warning and error the add-on logged, and the traceback of any operator that failed with an error nobody
  caught. Lines are cleaned of control characters, the file stops at 5 MB, a repeating message is written at 1, 10, 100, ...
  times, and the newest 20 session files are kept. The AvP Level Settings panel shows where the file is.

- **One export takes a texture pick, UV moves and a vertex move together.** A RIM texture pick, UV moves on any polygon
  (the picked ones included; they are kept in the new image's space) and a vertex move used to be refused as "export
  separately". They write different bytes, so one export now takes all of them. Picking a texture after moving UVs keeps
  the moves. New geometry is still exported on its own.

- **Recentre Shape (the old editor's Shape > Recentre Shape).** On an AvP Module's panel, Bottom / Middle / Top moves the
  object's origin to that point over the middle of the module's box; the shape stays where it is. Export then writes the new
  centre: the object's position becomes that point and every vertex, the extents, the radius and the stored centre move the
  other way, so nothing moves in the level. One unrotated, unshared module at a time, and not together with other edits.

### Fixed

- **Levels whose textures carry a mip-map record import again.** Stock RIMs such as Caverns_A's `falllift` and Vaults'
  `LIFT01` hold a `LIST MIPM` after the picture. The decoder refused the whole level ("Invalid ILBM container"); like
  the game's RIM reader (`RimLoader.cpp`), it now reads up to the picture's `BODY` and stops there. A mip-map record
  before the picture is still refused, and a mapper's own RIM is still checked whole.

- **Editing goes on after a successful export, without a re-import.** An export compared the objects with a snapshot taken
  at import, so the next edit of another kind was refused until the level was imported again. After a successful export the
  snapshot is now taken again from what was saved (a vertex move, UV moves and texture picks). Exporting new geometry
  still needs a re-import, and the export says so.

## [1.3.2] - 2026-10-26

### Fixed

- **UVs now match the game.** The RIF stores UVs as integer texel
  indices of the bitmap a polygon uses, and the engine draws the texel
  centres with v measured from the top of the image
  (`Kshape.c` shifts the index into 16.16, `d3d_render.cpp` divides by
  the loaded image size and adds half a texel). The importer used to
  divide every UV by a fixed 128 and kept v unflipped, so textures were
  mirrored vertically and 256px bitmaps were tiled at the wrong scale.
  UVs are now converted per polygon with
  `u = (u + 0.5) / width`, `v = 1 - (v + 0.5) / height` using the actual
  size of the resolved texture (falling back to 128 when the bitmap has
  no file); the fixed `/128` scale is gone.

## [1.3.1] - 2026-10-20

### Changed

- **"Import Morph" lives in the Data section** next to the other
  opt-in import types, and its meshes go into a dedicated
  `<level>_Morphs` collection instead of the level geometry, so they
  can be hidden or deleted in one click and never mix with the visible
  mesh. The collection is only created when the option is on. Auto
  Smooth now covers the morph collection too.

## [1.3.0] - 2026-10-20

### Added

- **Morph target import** (`Data > Import Morph`, off by default).
  A shape that morphs carries `SHPMORPH` next to its own geometry; its
  `SUBSHAPE` children are the alternate meshes the game blends to
  (doors, hatches, the xenoborg morph room). With the option on, each
  target is imported as its own mesh placed with the parent shape's
  transform, marked `avp_type = "morph"` with `avp_morph_parent` and
  `avp_morph_index`, and it reuses the parent's materials. Off by
  default because the game never draws these as objects of their own:
  importing them adds hidden duplicates to every level. Targets whose
  parent shape has no placement in the level are skipped and counted.

## [1.2.0] - 2026-10-11

### Changed

- **Converted further towards the Extensions platform requirements.**
  `bl_info` was dropped from `__init__.py` (the manifest is the single
  source of metadata, as the manual's conversion guide asks) and the
  undocumented `tracker` key was removed from the manifest, which keeps
  only documented fields. Verified against every rule on the "How to
  Create Extensions" page: manifest fields, tag list, permission
  wording, `[build]` patterns, package contents and relative imports.
- **Textures are resolved by path, and materials are named after them.**
  The bitmap's stored game path now decides which file is loaded
  (accepting the tree's `graphics/` prefix and the `.rim` extension),
  the bare file name is only used when exactly one file carries it, and
  every ambiguous or missing lookup is counted and printed in the import
  summary. 3,328 of the 3,342 bitmap references in the shipped levels
  resolve by path; the 14 that cannot are `Common/weapon01`, `Common/
  extrs09` and `Common/EdObjects5`, which no archive contains. Material
  names are derived from the texture path (`Stat101_Common_Lights`,
  `Stat101_Envrnmts_Towers03_Lights`), so the two different `lights.rim`
  textures can no longer alias onto one material, and each material
  records its source path in `avp_tex_path`. Two textures that would
  nonetheless collide get a deterministic path hash appended.
- **MATCHIMG rules are parsed and applied correctly.** The
  `ImageDescriptor` record was being read without its 4-byte alignment
  padding, so most rules decoded as garbage or were missed; all 50
  chunks and 2,128 rules now parse, and a substitution uses the rule's
  own path (the engine's behaviour) instead of its bare file name,
  preferring the rule whose RIM name matches the bitmap.

## [1.1.0] - 2026-10-11

### Added

- **Waypoint import** (`Data > Import Waypoints`, off by default). Each
  AI module's Alien navigation volumes (`WAYPOINT` chunks inside
  `MODULEDT`) are imported as cube empties sized to the volume, placed
  at the volume's aim point, with the links to neighbouring volumes
  stored as `avp_wp_link_indices` / `avp_wp_link_flags` properties.
  Objects land in a `<level>_Waypoints` subcollection that is only
  created when the option is on. The ground/marine half of the same
  chunk is not imported: it was superseded by `AVPPATH2` patrol paths
  before release and none of the 664 retail chunks carries the
  `WaypointFlag_FirstGroundWaypoint` marker.

### Fixed

- **AI patrol paths (`Data > Import AVPPATH2`) are placed correctly.**
  A path is an ordered list of AI modules, not of coordinates: the
  per-point location field is zero in all 1116 retail points, and the
  game walks from module to module using each module's world position.
  The curve is now built through the referenced modules' `OBJHEAD1`
  positions instead of through the point records (which stacked every
  point at the level origin). Points whose module has no `OBJHEAD1` in
  the file are skipped, and each path object now carries
  `avp_module_index`, `avp_point_flags` and `avp_flags`.
- Paths whose stored name is empty are imported instead of dropped (one
  such path exists in `Nost03.RIF`), a truncated point list makes the
  parser return "malformed" instead of silently shortening the path, and
  `PathFlag_LoopPath` now actually closes the curve (the cyclic flag was
  being set on the curve datablock instead of the spline).

### Changed

- **Packaging**: the Extensions ZIP is now produced by Blender itself
  (`blender --command extension build`) instead of a hand-rolled zip, so
  the package contains only what the add-on needs at run time (`docs/`,
  `tests/` and `tools/` are excluded in the manifest). Both build
  targets land in `builds/` and carry the version in their file names:
  `avp_rif_importer-<version>.zip` and
  `avp_rif_importer-<version>-legacy.zip`.
- **Versioning**: Blender owns extension versioning, so the import-time
  `_check_version_consistency` self-check was removed; `bl_info`,
  `blender_manifest.toml` and `_version.py` are still updated together
  by hand.

## [1.0.0] - 2026-09-25

Initial public release.

### Added

**Formats**
- Import of AvP (1999, Rebellion) `.RIF` files:
  - `REBCRIF1` - Huffman-compressed container
  - `REBINFF2` - raw container
- Recursive chunk parser with size and bounds validation.

**Geometry**
- Shape geometry (`OBJSHPGRP` / SHAPES subtree): vertex positions,
  polygon colours (unsigned), UV indices, bitmap list, per-shape
  material slots.
- Material creation from bitmap lists with texture assignment.
  `SHPEXTFL` local bitmaps take priority over `ext_bitmaps`.
- Object placements (`RBOBJECTS`) mapped N:N onto imported shapes.

**Character rigs**
- Character hierarchy (`OBJCHIER`) parsing via `parse_objchier_tree`.
  Hierarchy is nesting-based; wrapper chunks without `OBJHIERD` are
  transparent.
- Armature construction with per-bone head/tail derived from shape
  vertices.

**Animation**
- Character animation (`OBANALLS`) baking to Blender Actions.
  Frames are bone-local; root uses `apply_axis(trans)` plus
  axis-mapped quaternion, children use direct translation and
  quaternion.
- Level track animation (`OBJTRAK2`) with pivot travel and
  Catmull-Rom interpolation (76-byte sections, 8-byte trailer).
- NLA track creation with default unmute by
  `(sequence_number, sub_sequence_number)`.

**Extras**
- Marker import (level spawn and camera markers).
- Light import.
- FFL texture extraction (`ffl_extractor/` + `ffl_bridge.py`):
  locates `fastfile/*.ffl`, unpacks ILBM/ByteRun1 to PNG in
  `fastfile/_ffl_unpacked/`, reuses cache on repeat imports.
  `Snd*.ffl` and non-RFFL archives are skipped.

**UI**
- `File -> Import -> Aliens vs Predator RIF (.rif)` operator with
  presets and per-category toggles (geometry, materials, rig,
  animation, markers, lights, FFL extract).
- Import summary panel with counts and timings.

### Notes

- Target renderer: **Eevee**.
- Requires Blender 3.0 or newer. Blender 4.4+ layered Actions
  supported via API fallback; legacy `Action.fcurves` (3.x-5.x)
  also supported.
- Axis conversion `apply_axis(x, y, z) = (x, z, -y)` converts AvP
  Z-up to Blender Z-up throughout.
- AvP `.RIF` uses a Huffman codec. `sum(counts)` in the header
  equals alphabet size (~257), not `us` (byte size).
- `parse_chunks` validates `size >= 12` and bounds before recursing;
  invalid chunks return `None` with `log.debug` (normal recursive
  path can produce false positives).

### Testing

- 184 unit tests, all green. Coverage:
  - binary reader, chunk parser, Huffman codec
  - parsers: shapes, bitmaps, markers, lights, char_anim, level_track
  - pure helpers: geometry, utils, `char_baker` FCurve iteration
  - hardening (sanity caps, rollback, chunk bounds)
  - double-import safety (collection lookup vs
    `bpy.data.objects.get`)

### Packaging

- `blender_manifest.toml` for Blender 4.2+ Extensions platform.
- `bl_info` retained in `__init__.py` as fallback for Blender 3.x-4.1
  (removed again in 1.2.0 - the manifest is the single source of
  metadata).
- Single-file version source: `_version.py` (`__version__`, PEP 396)
  plus `bl_info["version"]` literal; a self-check in `register()` warned
  on mismatch (removed again in 1.1.0 - Blender owns extension
  versioning).

[Unreleased]: https://github.com/AdiJager/BlendRIF/compare/v1.3.2...HEAD
[1.3.2]: https://github.com/AdiJager/BlendRIF/compare/v1.3.1...v1.3.2
[1.3.1]: https://github.com/AdiJager/BlendRIF/compare/v1.3.0...v1.3.1
[1.3.0]: https://github.com/AdiJager/BlendRIF/compare/v1.2.0...v1.3.0
[1.2.0]: https://github.com/AdiJager/BlendRIF/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/AdiJager/BlendRIF/compare/v1.0.0...v1.1.0
[1.0.0]: https://github.com/AdiJager/BlendRIF/releases/tag/v1.0.0