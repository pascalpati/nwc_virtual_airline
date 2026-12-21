# Painting Breaker on the PMDG 737-800BCF

Approved design: [breaker_v7.png](breaker_v7.png) (revision 7). Measurements: [breaker_737bcf_template.png](breaker_737bcf_template.png).
Keep the template open beside the toolkit. Menu names come from the MSFS Livery Toolkit documentation.

All distances are metres aft of the nose and metres above the belly (the lowest point of the straight fuselage).

## Colours

| Name | Hex | Used for |
|---|---|---|
| Navy | `#20384A` | Fin, tailplane, winglets, rear fuselage, engines, "NEW WAVE" |
| Teal | `#1FA6A0` | Band, emblem, "CARGO" |
| Aqua | `#8FE0DA` | Front band, emblem |
| Pink | `#F2789F` | Band next to the navy, emblem |
| White | `#F7F9FA` | Fuselage, gap between the bands, emblem, registration |

## 1. Create the livery

1. Create a project for the PMDG 737-800BCF, then add a livery called `NWC New Wave Cargo 737-800BCF T11`.
2. Select the textures `PMDG_NG3_F1`, `PMDG_NG3_F2`, `PMDG_NG3_F3`, `PMDG_NG3_TAIL` and `PMDG_NG3_ENG` (each ends in `_ALBD`).
3. Select **Add livery**, then **Extract the aircraft's textures**.

## 2. Fill the base colours

Select all of these textures, then **Paint texture**.

1. With **Fill** (G), click the fuselage pieces with white.
2. Fill the fin, rudder, tailplane, winglets and engine cowlings in navy. Leave the metal engine lips as they are.
3. If a fill hides panel lines or door markings you want to keep, set that layer's blend mode to **Multiply**.
4. Select **Done**.

For this aircraft:

- The winglets are on the same texture as the fin. The guide is for the standard blended winglets, not the split ones.
- Fill the long, low ramp in front of the fin with navy too. Navy begins where that ramp meets the roof, not at the tall part of the fin.
- Leave the engine exhausts grey.
- The lower ends of the bands are behind the engine in the template. Turn the aircraft to see them.

## 3. Add the sweep

Under **Model > Mesh decals**, make five areas. Each one covers everything behind its line, and the next sits on top. What stays visible is aqua, white, teal, pink, then navy.

1. Select **Add mesh decal... > Draw area**, and set **View** to **Left**.
2. With the **Pen** (P), click points from the belly centre line up to the roof centre line, following the table. Both ends must be on the centre line, so that the two sides join.
3. If the front of the aircraft fills instead of the rear, select **Flip fill**.
4. Select **Done**, set the **Colour**, then set **Draw order** under **Advanced**.
5. Under **Part scope**, use **Add parts** for any fuselage part or door left out. Keep the wings out of it.

Metres aft of the nose where each colour starts, by height above the belly:

| Draw order | Colour | Hex | 0.0 | 0.5 | 1.0 | 1.5 | 2.0 | 2.5 | 3.0 | Roof |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | Aqua | `#8FE0DA` | 14.5 | 17.6 | 19.7 | 21.3 | 22.6 | 23.7 | 24.8 | 26.5 |
| 2 | White | `#F7F9FA` | 15.2 | 18.2 | 20.2 | 21.8 | 23.1 | 24.2 | 25.2 | 27.0 |
| 3 | Teal | `#1FA6A0` | 15.7 | 18.6 | 20.6 | 22.1 | 23.4 | 24.6 | 25.6 | 27.4 |
| 4 | Pink | `#F2789F` | 16.9 | 19.5 | 21.4 | 22.9 | 24.2 | 25.4 | 26.4 | 28.2 |
| 5 | Navy | `#20384A` | 17.4 | 19.9 | 21.8 | 23.3 | 24.6 | 25.7 | 26.8 | 28.6 |

Around the wing the belly fairing hangs about 15 cm below height 0. Carry each line on in the same direction until it reaches the belly centre line.

Two things matter most:

- Navy reaches the roof exactly where the ramp in front of the fin begins, 28.6 m aft.
- The bands narrow evenly towards the belly. Pink is the thinnest.

## 4. Add the emblems

Use **Add mesh decal... > From image...** and set **Width (metres)** under **Placement**. The fin and the engines use the same artwork.

| Where | File | Width | Centre |
|---|---|---|---|
| Fin, left side | `nwc_emblem_left.svg` | 4.41 m | 35.3 m aft, 6.5 m up |
| Fin, right side | `nwc_emblem_right.svg` | 4.41 m | 35.3 m aft, 6.5 m up |
| Left engine, outer side | `nwc_emblem_left.svg` | 1.77 m | 15.5 m aft, 0.3 m up |
| Right engine, outer side | `nwc_emblem_right.svg` | 1.77 m | 15.5 m aft, 0.3 m up |

- On the fin, select both the fin and the rudder under **Part scope**, so the emblem crosses the hinge.
- Check the gaps on the fin: about 15 cm to the leading edge, 32 cm to the trailing edge and 80 cm to the bottom of the fin. If the emblem touches an edge, move it before you resize it.
- On the engine, centre it on the navy part of the cowling, not counting the metal lip. Under **Part scope**, keep only that engine, so the emblem can't also land on the fuselage behind it.
- Give the emblems and all lettering a higher **Draw order** than 5.

## 5. Add the lettering

Use **Add mesh decal... > Add text**.

| Text | Font | Letter height | Colour | Baseline |
|---|---|---|---|---|
| NEW WAVE | Segoe UI Black, italic | 80 cm | Navy | 2.3 m up |
| CARGO | Segoe UI Black, italic | 80 cm | Teal | 2.3 m up |
| NWC-T11 | Segoe UI Black | 32 cm | White | 2.5 m up |

Where each text starts and ends, metres aft of the nose. On the right side you read from the tail towards the nose, so the text starts at the larger number:

| Text | Left side | Right side |
|---|---|---|
| NEW WAVE | 6.4 to 13.0 | 17.5 to 10.9 |
| CARGO | 13.4 to 17.5 | 10.5 to 6.4 |
| NWC-T11 | 26.6 to 28.7 | 28.7 to 26.6 |

- If the font list has no italic, use **Skew** to lean the letters.
- For the right side, use **Copy to other side**, don't flip the text, then move each word to its place in the table.
- `NWC-T11` is a placeholder. Use your real registration if you have one.

## 6. Check, compile and fly

1. Turn the aircraft in 3D. Check that the bands join across the belly and roof, all emblems curl towards the tail, and all text reads correctly.
2. Select **Check LODs** on the **Mesh decals** folder.
3. Close MSFS, then select **Compile > Compile project**.
4. Load the livery in MSFS, look at it by day and at dusk, and open the doors.
