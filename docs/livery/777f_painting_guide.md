# Painting Breaker on the PMDG 777F

Approved design: [breaker_v7.png](breaker_v7.png) (revision 7). Measurements: [breaker_777f_template.png](breaker_777f_template.png).
Keep the template open beside the toolkit. Menu names come from the MSFS Livery Toolkit documentation.

All distances are metres aft of the nose and metres above the belly (the lowest point of the straight fuselage).

## Colours

| Name | Hex | Used for |
|---|---|---|
| Navy | `#20384A` | Fin, tailplane, rear fuselage, engines, "NEW WAVE" |
| Teal | `#1FA6A0` | Band, emblem, "CARGO" |
| Aqua | `#8FE0DA` | Front band, emblem |
| Pink | `#F2789F` | Band next to the navy, emblem |
| White | `#F7F9FA` | Fuselage, gap between the bands, emblem, registration |

## 1. Create the livery

1. Create a project for the PMDG 777F, then add a livery called `NWC New Wave Cargo 777F B01`.
2. Select the textures `77F1_A`, `77F2_A`, `77F3_A`, `77TAIL_A` and `77ENG_A`.
3. Select **Add livery**, then **Extract the aircraft's textures**.

## 2. Fill the base colours

Select all of these textures, then **Paint texture**.

1. With **Fill** (G), click the fuselage pieces with white.
2. Fill the fin, rudder, tailplane and engine cowlings in navy. Leave the metal engine lips as they are.
3. If a fill hides panel lines or door markings you want to keep, set that layer's blend mode to **Multiply**.
4. Select **Done**.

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
| 1 | Aqua | `#8FE0DA` | 28.8 | 32.0 | 34.6 | 38.1 | 40.9 | 43.1 | 45.1 | 47.1 |
| 2 | White | `#F7F9FA` | 30.0 | 33.1 | 35.5 | 38.9 | 41.6 | 43.9 | 45.8 | 47.9 |
| 3 | Teal | `#1FA6A0` | 30.8 | 33.8 | 36.0 | 39.4 | 42.1 | 44.4 | 46.3 | 48.3 |
| 4 | Pink | `#F2789F` | 32.6 | 35.3 | 37.4 | 40.7 | 43.4 | 45.6 | 47.6 | 49.6 |
| 5 | Navy | `#20384A` | 33.4 | 36.0 | 38.0 | 41.3 | 43.9 | 46.2 | 48.2 | 50.1 |

Around the wing the belly fairing hangs about 25 cm below height 0. Carry each line on in the same direction until it reaches the belly centre line.

Two things matter most:

- Navy reaches the roof exactly where the fin begins, 50.1 m aft.
- The bands narrow evenly towards the belly. Pink is the thinnest.

## 4. Add the emblems

Use **Add mesh decal... > From image...** and set **Width (metres)** under **Placement**. The fin and the engines use the same artwork.

| Where | File | Width | Centre |
|---|---|---|---|
| Fin, left side | `nwc_emblem_left.svg` | 6.47 m | 56.6 m aft, 9.5 m up |
| Fin, right side | `nwc_emblem_right.svg` | 6.47 m | 56.6 m aft, 9.5 m up |
| Left engine, outer side | `nwc_emblem_left.svg` | 3.38 m | 22.9 m aft, 0.4 m up |
| Right engine, outer side | `nwc_emblem_right.svg` | 3.38 m | 22.9 m aft, 0.4 m up |

- On the fin, select both the fin and the rudder under **Part scope**, so the emblem crosses the hinge.
- Check the gaps on the fin: about 38 cm to the leading edge, 30 cm to the trailing edge and 88 cm to the bottom of the fin. If the emblem touches an edge, move it before you resize it.
- On the engine, centre it on the navy part of the cowling, not counting the metal lip. Under **Part scope**, keep only that engine, so the emblem can't also land on the fuselage behind it.
- Give the emblems and all lettering a higher **Draw order** than 5.

## 5. Add the lettering

Use **Add mesh decal... > Add text**.

| Text | Font | Letter height | Colour | Baseline |
|---|---|---|---|---|
| NEW WAVE | Segoe UI Black, italic | 124 cm | Navy | 3.5 m up |
| CARGO | Segoe UI Black, italic | 124 cm | Teal | 3.5 m up |
| NWC-B01 | Segoe UI Black | 50 cm | White | 3.9 m up |

Where each text starts and ends, metres aft of the nose. On the right side you read from the tail towards the nose, so the text starts at the larger number:

| Text | Left side | Right side |
|---|---|---|
| NEW WAVE | 9.9 to 20.1 | 26.9 to 16.8 |
| CARGO | 20.7 to 26.9 | 16.2 to 9.9 |
| NWC-B01 | 47.2 to 50.7 | 50.7 to 47.2 |

- If the font list has no italic, use **Skew** to lean the letters.
- For the right side, use **Copy to other side**, don't flip the text, then move each word to its place in the table.
- `NWC-B01` is a placeholder. Use your real registration if you have one.

## 6. Check, compile and fly

1. Turn the aircraft in 3D. Check that the bands join across the belly and roof, all emblems curl towards the tail, and all text reads correctly.
2. Select **Check LODs** on the **Mesh decals** folder.
3. Close MSFS, then select **Compile > Compile project**.
4. Load the livery in MSFS, look at it by day and at dusk, and open the doors.
