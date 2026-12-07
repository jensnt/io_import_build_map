# BUILD Map Importer – zero-length wall regression fixtures

Synthetic BUILD MAP version 7 files. No game assets are included. Each map contains one sector, five wall records, a closed point2 loop (0→1→2→3→4→0), no sprites, no portals, a spawn inside an 8 × 8 Blender-unit room, and ceiling Z=-32768 / floor Z=0 (4 units base height). All surfaces use tile 0. `textures/tile0000.png` is an original 64×64 diagnostic texture.

| File | Zero-length wall | Floor flags | Purpose |
|---|---|---|---|
| ZV_CONTROL.MAP | none | 0 | Baseline, flat floor, 5 nonzero wall records |
| ZV_WALL.MAP | wall 1 → 2 at (4096,0) | 0 | Primary reproducer, first wall is valid |
| ZV_FIRST.MAP | wall 0 → 1 at (0,0) | 0 | Degenerate first wall, flat absolute mapping |
| ZV_SLOPE_CONTROL.MAP | none | 66 (slope + first-wall alignment), heinum 1024 | Sloped/aligned baseline |
| ZV_FIRST_SLOPE.MAP | wall 0 → 1 at (0,0) | 66, heinum 1024 | Degenerate first wall with slope and relative mapping |

All maps are 226 bytes. Each room has the same XY outline (the control maps subdivide one edge). The degeneracy is intentional; these are not guaranteed playable maps and should not be automatically repaired/resaved in Mapster32 before testing.

## Reproduction (before changing the add-on)

1. Start Blender with the unmodified BUILD Map Importer 1.4.1 (repository archive SHA-256 `f8b00b51346cf362018aafed807259cb8b1e6983ebfb041e58a327f602496482`). Use a fresh scene for each test.
2. Optionally point the normal texture folder in the add-on preferences at `textures/` (or use existing game textures; the parser error happens before texture import). Disable Reuse Materials, enable Split Sectors and Split Walls for easier inspection. Initially disable Heuristic Wall Search and Ignore Map Errors.
3. Import `ZV_CONTROL.MAP`, then `ZV_WALL.MAP` separately, via File > Import > BUILD Map (.map).
4. Expected on the old code: the control imports; the latter fails during `BuildWall.finalize()` with `Parsing file failed! Vector.angle_signed(other): zero length vectors have no valid angle`. Repeat with Ignore Map Errors enabled: the angle exception is not covered by the map-error handling. Then test the first-wall and slope variants.
5. After a fix: the flat-room cases should retain the room and all valid wall surfaces, emit no degenerate wall polygon, and preserve the original wall records/indices. For degenerate first-wall slopes/alignment, the policy must be decided separately; EDuke32's `getflorzofslopeptr` and `getceilzofslopeptr` return the stored base heights if the first wall length is zero, but rendering and relative texture mapping still require review. Do not silently substitute an arbitrary wall direction.

## Verification performed in the creation environment

- All five binary files read successfully using the original add-on's raw parser, with counts and point2 links verified. Each map has exactly the intended zero-length wall, or none for the controls.
- The original parser/postprocessing constructor was exercised with a small stand-in for mathutils.Vector, emulating its documented rejection of zero-length angles. All four combinations of heuristicWallSearch and ignoreErrors: both controls pass, ZV_WALL fails at wall 1, ZV_FIRST and ZV_FIRST_SLOPE fail at wall 0. This is not a real Blender runtime test; Blender and mathutils are unavailable in the creation environment. The exact error and actual mesh generation must be confirmed in Blender.
- Generator is standard-library Python: `python3 generate_maps.py`. It rewrites only the five fixtures and the diagnostic texture beside it.

## Existing map scan (2026-12-06)

144 map occurrences, deduplicated by SHA-256 into 106 maps (51 BUILD, 55 Blood). Checked all 259,433 raw wall records (134,939 BUILD; 124,494 Blood) against point2, including equality after float32 conversion of scaled XY. No zero-length record was found. All Blood maps were independently read to EOF with CRC verified, including old BB9 v6.3. The current add-on parser rejects BB9's version; it also failed the sector count check on E2M7 in BLOOD.RFF (independent read uses sky lognumtiles rather than inferred sky size), and Fireball 2 has overlapping wall ownership between sectors 451 and 452 (four shared wall indices 2545–2548; 5277 referenced vs 5273 records). These are separate findings, not the zero-vector bug. No gameplay or editor-transformed states were simulated.

Reference: https://wiki.eduke32.com/wiki/Mapster32_Map_Checking — zero-length walls are a level-3 corruption warning. Blender API: https://docs.blender.org/api/current/mathutils.html . No exact user-reported map recovered.
