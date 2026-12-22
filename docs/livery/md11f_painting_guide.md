# Painting Breaker on the TFDi MD-11F

Approved design: [breaker_design.png](breaker_design.png). Measurements: [breaker_md11f_template.png](breaker_md11f_template.png).
Keep the template open beside the toolkit. Menu names come from the MSFS Livery Toolkit documentation.

All distances are metres aft of the nose and metres above the belly (the lowest point of the straight fuselage).

## Colours

| Name | Hex | Used for |
|---|---|---|
| Navy | `#20384A` | Fin, centre engine, winglets, rear fuselage, wing engines, "NEW WAVE" |
| Teal | `#1FA6A0` | Band, emblem, "CARGO" |
| Aqua | `#8FE0DA` | Front band, emblem |
| Pink | `#F2789F` | Band next to the navy, emblem |
| White | `#F7F9FA` | Fuselage, gap between the bands, emblem, registration |

## 1. Create the livery

1. Create a project for the TFDi MD-11F, then add a livery called `NWC New Wave Cargo MD-11F T2-NWM`.
2. Select the textures `TF_MD11_FUSE1_F`, `TF_MD11_FUSE2_F`, `TF_MD11_FUSE3_F`, `TF_MD11_TAIL_GE`, `TF_MD11_NACELLES_GE` and `TF_MD11_WINGS_MAIN` (each ends in `_ALBD`).
3. Select **Add livery**, then **Extract the aircraft's textures**.

## 2. Fill the base colours

Select all of these textures, then **Paint texture**.

1. With **Fill** (G), click the fuselage pieces with white.
2. Fill the fin, rudder, the whole centre engine under the fin, both wing engine cowlings and the winglets in navy. Leave the metal engine lips and the metal leading edges of the winglets as they are.
3. If a fill hides panel lines or door markings you want to keep, set that layer's blend mode to **Multiply**.
4. Select **Done**.

For this aircraft:

- The guide is for the freighter with GE engines. The Pratt & Whitney version uses different engine and tail textures.
- Leave the tailplane, the wings and all engine exhausts grey, as on the approved board.
- The centre engine is plain navy, with no emblem.

## 3. Add the sweep

Under **Model > Mesh decals**, make five areas. Each one covers everything behind its line, and the next sits on top. What stays visible is aqua, white, teal, pink, then navy.

1. Select **Add mesh decal... > Draw area**, and set **View** to **Left**.
2. With the **Pen** (P), click points from the belly centre line up to the roof centre line, following the table. Both ends must be on the centre line, so that the two sides join.
3. If the front of the aircraft fills instead of the rear, select **Flip fill**.
4. Select **Done**, set the **Colour**, then set **Draw order** under **Advanced**.
5. Under **Part scope**, use **Add parts** for any fuselage part or door left out. Keep the wings out of it.

Metres aft of the nose where each colour starts, by height above the belly:

| Draw order | Colour | Hex | 0.0 | 0.5 | 1.0 | 2.0 | 3.0 | 4.0 | 5.0 | Roof |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Aqua | `#8FE0DA` | 30.1 | 33.0 | 35.0 | 38.2 | 40.7 | 42.8 | 44.6 | 45.8 |
| 2 | White | `#F7F9FA` | 31.3 | 33.9 | 35.8 | 38.9 | 41.4 | 43.5 | 45.3 | 46.5 |
| 3 | Teal | `#1FA6A0` | 32.0 | 34.4 | 36.3 | 39.4 | 41.9 | 44.0 | 45.8 | 47.0 |
| 4 | Pink | `#F2789F` | 33.6 | 35.8 | 37.6 | 40.6 | 43.1 | 45.2 | 47.0 | 48.1 |
| 5 | Navy | `#20384A` | 34.2 | 36.4 | 38.2 | 41.2 | 43.6 | 45.8 | 47.6 | 48.6 |

Carry each line on in the same direction until it reaches the belly centre line.

Two things matter most:

- Navy reaches the roof exactly where the centre engine's pylon begins, 48.6 m aft.
- The bands narrow evenly towards the belly. Pink is the thinnest.

## 4. Add the emblems

All the artwork is in the [decals](decals) folder. The fin and the engines use the same artwork.

Paint the emblems into the fin and engine textures instead of using mesh decals. Decals on these parts only appear close up, and disappear when you zoom out. In **Paint texture**, use **Sticker** (K), with the sticker's own **Mirror** off. Leave the sticker layer's blend mode on **Normal**: over the navy, **Multiply** would turn the emblem dark.

| Where | File | Width | Centre |
|---|---|---|---|
| Fin, left side | `decals/nwc_emblem_left.svg` | 4.79 m | 55.0 m aft, 11.7 m up |
| Fin, right side | `decals/nwc_emblem_right.svg` | 4.79 m | 55.0 m aft, 11.7 m up |
| Left engine, outer side | `decals/nwc_emblem_left.svg` | 2.35 m | 25.6 m aft, 0.1 m up |
| Right engine, outer side | `decals/nwc_emblem_right.svg` | 2.35 m | 25.6 m aft, 0.1 m up |

- The model file has the rudder turned to one side, so a sticker placed in 3D doesn't line up across the hinge. Line it up for a straight rudder, then check it in the simulator.
- Check the gaps on the fin: about 27 cm to the leading edge, 15 cm to the trailing edge and 20 cm to the bottom of the fin. If the emblem touches an edge, move it before you resize it.
- On the engine, centre it on the navy part of the cowling, not counting the metal lip.

## 5. Add the lettering and the flag

These are SVG files too, so you don't need any fonts. Use **Add mesh decal... > From image...** and set **Width (metres)** under **Placement**. Give them a higher **Draw order** than 5.

| What | File | Width | Centre, both sides |
|---|---|---|---|
| Title | `decals/nwc_title.svg` | 16.56 m | 15.12 m aft, 4.41 m up |
| T2-NWM, with MD-11F below | `decals/nwc_md11f_registration.svg` | 2.50 m | 46.71 m aft, 3.30 m up |
| Name, Vaitupu | `decals/nwc_md11f_name.svg` | 1.40 m | 2.98 m aft, 2.78 m up |
| Flag, left side | `decals/nwc_flag_tuvalu_left.svg` | 1.00 m | 7.40 m aft, 2.94 m up |
| Flag, right side | `decals/nwc_flag_tuvalu_right.svg` | 1.00 m | 7.40 m aft, 2.94 m up |

- The title, registration and name use the same file on both sides. Use **Copy to other side**, and don't flip them. Check that they read correctly.
- The flag has a file for each side, because the pole side always faces the nose.
- The title starts 1.4 m behind the front door, and the flag sits below it, lined up with its first letter. Keep both clear of the door.
- The registration sits just behind the pink band, a little above mid-height, and well clear of the tailplane.
- The registration is white, so it's hard to see in a file preview. It shows up on the navy.
- Vaitupu is the aircraft's name, after one of the nine islands of Tuvalu. The nose curves there, so check it in 3D and move it slightly if it looks stretched.

Two more aren't on the template, so place them by eye:

| What | File | Width | Where |
|---|---|---|---|
| T2-NWM | `decals/nwc_md11f_registration_wing.svg` | 6.37 m | Under the left wing only, centred about 19 m out from the fuselage centre line |
| M11 | `decals/nwc_md11f_nose_gear.svg` | 0.73 m | Nose gear doors, both sides |

- Under the wing, the tops of the letters point towards the front edge of the wing. Keep the text clear of the flaps and the flap fairings.
- If the nose gear doors are too small for the code, make it smaller. Don't let it cross an edge.

For another aircraft of the same type, use **Add text** for its registration: Segoe UI Black, 38 cm letters, 6% spacing. `T2-` is Tuvalu's prefix, so change only the letters after it. The type below it is Segoe UI Semibold, 21 cm.

## 6. Check, compile and fly

1. Turn the aircraft in 3D. Check that the bands join across the belly and roof, all emblems curl towards the tail, and all text reads correctly.
2. Select **Check LODs** on the **Mesh decals** folder. In the simulator, zoom out slowly and check that no marking disappears.
3. Close MSFS, then select **Compile > Compile project**.
4. Load the livery in MSFS, look at it by day and at dusk, and open the doors.
