# Painting Breaker on the TFDi MD-11F

Approved design: [breaker_v7.png](breaker_v7.png) (revision 7). Measurements: [breaker_md11f_template.png](breaker_md11f_template.png).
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

1. Create a project for the TFDi MD-11F, then add a livery called `NWC New Wave Cargo MD-11F M11`.
2. Select the textures `TF_MD11_FUSE1_F`, `TF_MD11_FUSE2_F`, `TF_MD11_FUSE3_F`, `TF_MD11_TAIL_GE`, `TF_MD11_NACELLES_GE` and `TF_MD11_WINGS_MAIN` (each ends in `_ALBD`).
3. Select **Add livery**, then **Extract the aircraft's textures**.

## 2. Fill the base colours

Select all of these textures, then **Paint texture**.

1. With **Fill** (G), click the fuselage pieces with white.
2. Fill the fin, rudder, the whole centre engine under the fin, both wing engine cowlings and the winglets in navy. Leave the metal engine lips as they are.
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

Use **Add mesh decal... > From image...** and set **Width (metres)** under **Placement**. The fin and the engines use the same artwork.

| Where | File | Width | Centre |
|---|---|---|---|
| Fin, left side | `nwc_emblem_left.svg` | 4.79 m | 55.0 m aft, 11.7 m up |
| Fin, right side | `nwc_emblem_right.svg` | 4.79 m | 55.0 m aft, 11.7 m up |
| Left engine, outer side | `nwc_emblem_left.svg` | 2.35 m | 25.6 m aft, 0.1 m up |
| Right engine, outer side | `nwc_emblem_right.svg` | 2.35 m | 25.6 m aft, 0.1 m up |

- On the fin, select both the fin and the rudder under **Part scope**, so the emblem crosses the hinge.
- Check the gaps on the fin: about 27 cm to the leading edge, 15 cm to the trailing edge and 20 cm to the bottom of the fin. If the emblem touches an edge, move it before you resize it.
- On the engine, centre it on the navy part of the cowling, not counting the metal lip. Under **Part scope**, keep only that engine, so the emblem can't also land on the fuselage behind it.
- Give the emblems and all lettering a higher **Draw order** than 5.

## 5. Add the lettering

Use **Add mesh decal... > Add text**.

| Text | Font | Letter height | Colour | Baseline |
|---|---|---|---|---|
| NEW WAVE | Segoe UI Black, italic | 121 cm | Navy | 3.4 m up |
| CARGO | Segoe UI Black, italic | 121 cm | Teal | 3.4 m up |
| NWC-M11 | Segoe UI Black | 48 cm | White | 3.8 m up |

Where each text starts and ends, metres aft of the nose. On the right side you read from the tail towards the nose, so the text starts at the larger number:

| Text | Left side | Right side |
|---|---|---|
| NEW WAVE | 9.7 to 19.6 | 26.2 to 16.3 |
| CARGO | 20.1 to 26.2 | 15.8 to 9.7 |
| NWC-M11 | 46.5 to 50.1 | 50.1 to 46.5 |

- If the font list has no italic, use **Skew** to lean the letters.
- For the right side, use **Copy to other side**, don't flip the text, then move each word to its place in the table.
- `NWC-M11` is a placeholder. Use your real registration if you have one.

## 6. Check, compile and fly

1. Turn the aircraft in 3D. Check that the bands join across the belly and roof, all emblems curl towards the tail, and all text reads correctly.
2. Select **Check LODs** on the **Mesh decals** folder.
3. Close MSFS, then select **Compile > Compile project**.
4. Load the livery in MSFS, look at it by day and at dusk, and open the doors.
