# Painting Breaker on the Just Flight RJ100 QT

Approved design: [breaker_v7.png](breaker_v7.png) (revision 7). Measurements: [breaker_rj100_template.png](breaker_rj100_template.png).
Keep the template open beside the toolkit. Menu names come from the MSFS Livery Toolkit documentation.

All distances are metres aft of the nose and metres above the belly (the lowest point of the straight fuselage).

## Colours

| Name | Hex | Used for |
|---|---|---|
| Navy | `#20384A` | Fin, tailplane, rear fuselage, engines and pylons, "NEW WAVE" |
| Teal | `#1FA6A0` | Band, emblem, "CARGO" |
| Aqua | `#8FE0DA` | Front band, emblem |
| Pink | `#F2789F` | Band next to the navy, emblem |
| White | `#F7F9FA` | Fuselage, gap between the bands, emblem, registration |

## 1. Create the livery

1. Create a project for the Just Flight RJ100 QT, then add a livery called `NWC New Wave Cargo RJ100 QT R01`.
2. Select the textures `BAE146_EXT01_MSFS_300QT` to `BAE146_EXT07_MSFS_300QT` (all seven, each ends in `_ALBEDO`).
3. Select **Add livery**, then **Extract the aircraft's textures**.

## 2. Fill the base colours

Select all of these textures, then **Paint texture**.

1. With **Fill** (G), click the fuselage pieces with white.
2. Fill the fin, rudder, tailplane, and all four engine cowlings with their pylons in navy. Leave the metal engine lips as they are.
3. If a fill hides panel lines or door markings you want to keep, set that layer's blend mode to **Multiply**.
4. Select **Done**.

For this aircraft:

- The engines are on sheet 06, and the fin and tailplane on sheet 07.
- The raised spine along the roof is on the tail sheet. Fill it with white in front of the bands, and include it in the bands under **Part scope**.
- The title is stacked on two lines here, because the engines sit so far forward.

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
| 1 | Aqua | `#8FE0DA` | 9.0 | 12.1 | 14.6 | 16.3 | 17.6 | 18.8 | 19.8 | 21.0 |
| 2 | White | `#F7F9FA` | 9.7 | 12.8 | 15.1 | 16.7 | 18.1 | 19.2 | 20.2 | 21.5 |
| 3 | Teal | `#1FA6A0` | 10.1 | 13.2 | 15.4 | 17.0 | 18.4 | 19.5 | 20.5 | 21.8 |
| 4 | Pink | `#F2789F` | 11.2 | 14.1 | 16.2 | 17.8 | 19.1 | 20.2 | 21.2 | 22.6 |
| 5 | Navy | `#20384A` | 11.6 | 14.5 | 16.5 | 18.1 | 19.4 | 20.5 | 21.6 | 23.0 |

Around the wing the belly fairing hangs about 15 cm below height 0. Carry each line on in the same direction until it reaches the belly centre line.

Two things matter most:

- Navy reaches the roof exactly where the fin begins, 23.0 m aft.
- The bands narrow evenly towards the belly. Pink is the thinnest.

## 4. Add the emblems

Use **Add mesh decal... > From image...** and set **Width (metres)** under **Placement**. The fin and the engines use the same artwork.

| Where | File | Width | Centre |
|---|---|---|---|
| Fin, left side | `nwc_emblem_left.svg` | 3.58 m | 27.2 m aft, 5.2 m up |
| Fin, right side | `nwc_emblem_right.svg` | 3.58 m | 27.2 m aft, 5.2 m up |
| Left outer engine, outer side | `nwc_emblem_left.svg` | 1.56 m | 11.7 m aft, 1.9 m up |
| Right outer engine, outer side | `nwc_emblem_right.svg` | 1.56 m | 11.7 m aft, 1.9 m up |
| Left inner engine, outer side | `nwc_emblem_left.svg` | 1.56 m | 11.0 m aft, 2.0 m up |
| Right inner engine, outer side | `nwc_emblem_right.svg` | 1.56 m | 11.0 m aft, 2.0 m up |

- On the fin, select both the fin and the rudder under **Part scope**, so the emblem crosses the hinge.
- Check the gaps on the fin: about 106 cm to the leading edge, 28 cm to the trailing edge and 28 cm to the bottom of the fin. If the emblem touches an edge, move it before you resize it.
- On the engine, centre it on the navy part of the cowling, not counting the metal lip. Under **Part scope**, keep only that engine, so the emblem can't also land on the fuselage behind it.
- Give the emblems and all lettering a higher **Draw order** than 5.

## 5. Add the lettering

Use **Add mesh decal... > Add text**.

| Text | Font | Letter height | Colour | Baseline |
|---|---|---|---|---|
| NEW WAVE | Segoe UI Black, italic | 52 cm | Navy | 2.5 m up |
| CARGO | Segoe UI Black, italic | 52 cm | Teal | 1.8 m up |
| NWC-R01 | Segoe UI Black | 29 cm | White | 2.3 m up |

Where each text starts and ends, metres aft of the nose. On the right side you read from the tail towards the nose, so the text starts at the larger number:

| Text | Left side | Right side |
|---|---|---|
| NEW WAVE | 5.0 to 9.4 | 9.4 to 5.0 |
| CARGO | 5.0 to 7.7 | 9.4 to 6.7 |
| NWC-R01 | 20.7 to 22.8 | 22.8 to 20.7 |

- If the font list has no italic, use **Skew** to lean the letters.
- For the right side, use **Copy to other side**, don't flip the text, then move each word to its place in the table.
- `NWC-R01` is a placeholder. Use your real registration if you have one.

## 6. Check, compile and fly

1. Turn the aircraft in 3D. Check that the bands join across the belly and roof, all emblems curl towards the tail, and all text reads correctly.
2. Select **Check LODs** on the **Mesh decals** folder.
3. Close MSFS, then select **Compile > Compile project**.
4. Load the livery in MSFS, look at it by day and at dusk, and open the doors.
