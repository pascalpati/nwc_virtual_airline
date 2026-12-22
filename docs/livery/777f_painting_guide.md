# Painting Breaker on the PMDG 777F

Approved design: [breaker_design.png](breaker_design.png). Measurements: [breaker_777f_template.png](breaker_777f_template.png).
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

1. Create a project for the PMDG 777F, then add a livery called `NWC New Wave Cargo 777F T2-NWB`.
2. Select the textures `77F1_A`, `77F2_A`, `77F3_A`, `77TAIL_A` and `77ENG_A`.
3. Select **Add livery**, then **Extract the aircraft's textures**.

## 2. Fill the base colours

Select all of these textures, then **Paint texture**.

1. With **Fill** (G), click the fuselage pieces with white.
2. Fill the fin, rudder, tailplane and engine cowlings in navy. Leave the metal engine lips and the metal leading edges of the fin and tailplane as they are.
3. If a fill hides panel lines or door markings you want to keep, set that layer's blend mode to **Multiply**.
4. Select **Done**.

The paint looks too glossy with PMDG's default shine maps. The livery project uses three of its own, `77F1_C`, `77F2_C` and `77F3_C`, with the roughness from PMDG's airline liveries: about 77 on the front and rear fuselage and 40 in the middle, instead of 50 and 23. Keep them when you change the paint.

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

All the artwork is in the [decals](decals) folder. Use **Add mesh decal... > From image...** and set **Width (metres)** under **Placement**. The fin and the engines use the same artwork.

| Where | File | Width | Centre |
|---|---|---|---|
| Fin, left side | `decals/nwc_emblem_left.svg` | 6.47 m | 56.6 m aft, 9.5 m up |
| Fin, right side | `decals/nwc_emblem_right.svg` | 6.47 m | 56.6 m aft, 9.5 m up |
| Left engine, outer side | `decals/nwc_emblem_left.svg` | 3.38 m | 22.9 m aft, 0.4 m up |
| Right engine, outer side | `decals/nwc_emblem_right.svg` | 3.38 m | 22.9 m aft, 0.4 m up |

- On the fin, select both the fin and the rudder under **Part scope**, so the emblem crosses the hinge.
- Check the gaps on the fin: about 38 cm to the leading edge, 30 cm to the trailing edge and 88 cm to the bottom of the fin. If the emblem touches an edge, move it before you resize it.
- On the engine, centre it on the navy part of the cowling, not counting the metal lip. Under **Part scope**, keep only that engine, so the emblem can't also land on the fuselage behind it.
- Keep the engine emblems as mesh decals. The outer side of one engine shares its texture with the inner side of the other, so a painted emblem would also show next to the fuselage.
- After compiling, check that the curves look smooth on both engines. The toolkit cuts down decals that are too detailed for the part they sit on, so use the emblem files as they are: they're light enough to fit.
- Give the emblems and all lettering a higher **Draw order** than 5.

## 5. Add the lettering and the flag

These are SVG files too, so you don't need any fonts. Place them with **From image...**, as you did the emblems. The width sets the size.

| What | File | Width | Centre, both sides |
|---|---|---|---|
| Title | `decals/nwc_title.svg` | 17.02 m | 17.26 m aft, 4.54 m up |
| T2-NWB, with 777F below | `decals/nwc_777f_registration.svg` | 2.57 m | 47.33 m aft, 3.39 m up |
| Name, Funafuti | `decals/nwc_777f_name.svg` | 1.57 m | 2.76 m aft, 2.86 m up |
| Flag, left side | `decals/nwc_flag_tuvalu_left.svg` | 1.03 m | 9.33 m aft, 3.02 m up |
| Flag, right side | `decals/nwc_flag_tuvalu_right.svg` | 1.03 m | 9.33 m aft, 3.02 m up |

- The title, registration and name use the same file on both sides. Use **Copy to other side**, and don't flip them. Check that they read correctly.
- The flag has a file for each side, because the pole side always faces the nose.
- The title starts 1.4 m behind the front door, and the flag sits below it, lined up with its first letter. Keep both clear of the door.
- The registration sits just behind the pink band, a little above mid-height, and well clear of the tailplane.
- The registration is white, so it's hard to see in a file preview. It shows up on the navy.
- Funafuti is the aircraft's name, after one of the nine islands of Tuvalu. The nose curves there, so check it in 3D and move it slightly if it looks stretched.

Two more aren't on the template, so place them by eye:

| What | File | Width | Where |
|---|---|---|---|
| T2-NWB | `decals/nwc_777f_registration_wing.svg` | 6.19 m | Under the left wing only, centred about 22 m out from the fuselage centre line |
| B01 | `decals/nwc_777f_nose_gear.svg` | 0.68 m | Nose gear doors, both sides |

- Under the wing, the tops of the letters point towards the front edge of the wing. Keep the text clear of the flaps and the flap fairings.
- If the nose gear doors are too small for the code, make it smaller. Don't let it cross an edge.

For another aircraft of the same type, use **Add text** for its registration: Segoe UI Black, 41 cm letters, 6% spacing. `T2-` is Tuvalu's prefix, so change only the letters after it. The type below it is Segoe UI Semibold, 23 cm.

## 6. Check, compile and fly

1. Turn the aircraft in 3D. Check that the bands join across the belly and roof, all emblems curl towards the tail, and all text reads correctly.
2. Select **Check LODs** on the **Mesh decals** folder.
3. Close MSFS, then select **Compile > Compile project**.
4. Load the livery in MSFS, look at it by day and at dusk, and open the doors.
