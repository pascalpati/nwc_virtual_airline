# Painting Breaker on the PMDG 737-800BCF

Approved design: [breaker_design.png](breaker_design.png). Measurements: [breaker_737bcf_template.png](breaker_737bcf_template.png).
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

1. Create a project for the PMDG 737-800BCF, then add a livery called `NWC New Wave Cargo 737-800BCF T2-NWT`.
2. Select the textures `PMDG_NG3_F1`, `PMDG_NG3_F2`, `PMDG_NG3_F3`, `PMDG_NG3_TAIL` and `PMDG_NG3_ENG` (each ends in `_ALBD`).
3. Select **Add livery**, then **Extract the aircraft's textures**.

## 2. Fill the base colours

Select all of these textures, then **Paint texture**.

1. With **Fill** (G), click the fuselage pieces with white.
2. Fill the fin, rudder, tailplane, winglets and engine cowlings in navy. Leave the metal engine lips as they are, and a bare metal strip along the leading edges: about 8 cm wide on the fin and tailplane, 5 cm on the winglets.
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

All the artwork is in the [decals](decals) folder. The fin and the engines use the same artwork.

**Fin:** paint the emblems into the fin texture. Don't put mesh decals on the fin or rudder. PMDG adds the tail as a separate part, and with decals on it the toolkit saves it in the wrong place, so the fin floats behind the aircraft in the simulator. In **Paint texture**, use **Sticker** (K), with the sticker's own **Mirror** off. Leave the sticker layer's blend mode on **Normal**: over the navy, **Multiply** would turn the emblem dark.

**Engines:** use **Add mesh decal... > From image...** and set **Width (metres)** under **Placement**.

| Where | File | Width | Centre |
|---|---|---|---|
| Fin, left side | `decals/nwc_emblem_left.svg` | 4.41 m | 35.3 m aft, 6.5 m up |
| Fin, right side | `decals/nwc_emblem_right.svg` | 4.41 m | 35.3 m aft, 6.5 m up |
| Left engine, outer side | `decals/nwc_emblem_left.svg` | 1.77 m | 15.5 m aft, 0.3 m up |
| Right engine, outer side | `decals/nwc_emblem_right.svg` | 1.77 m | 15.5 m aft, 0.3 m up |

- On the fin, make sure the emblem covers both the fin and the rudder, so it crosses the hinge.
- Check the gaps on the fin: about 15 cm to the leading edge, 32 cm to the trailing edge and 80 cm to the bottom of the fin. If the emblem touches an edge, move it before you resize it.
- On the engine, centre it on the navy part of the cowling, not counting the metal lip. Under **Part scope**, keep only that engine, so the emblem can't also land on the fuselage behind it.
- After compiling, check that the curves look smooth on both engines. The toolkit cuts down decals that are too detailed for the part they sit on, so use the emblem files as they are: they're light enough to fit.
- Give the engine emblems and all lettering a higher **Draw order** than 5.

## 5. Add the lettering and the flag

These are SVG files too, so you don't need any fonts. Place them with **From image...**, as you did the engine emblems. The width sets the size.

| What | File | Width | Centre, both sides |
|---|---|---|---|
| Title | `decals/nwc_title.svg` | 11.02 m | 11.90 m aft, 2.93 m up |
| T2-NWT, with 737-800BCF below | `decals/nwc_737bcf_registration.svg` | 1.66 m | 27.29 m aft, 2.19 m up |
| Name, Nanumea | `decals/nwc_737bcf_name.svg` | 1.18 m | 3.07 m aft, 1.94 m up |
| Flag, left side | `decals/nwc_flag_tuvalu_left.svg` | 0.67 m | 6.77 m aft, 1.96 m up |
| Flag, right side | `decals/nwc_flag_tuvalu_right.svg` | 0.67 m | 6.77 m aft, 1.96 m up |

- The title, registration and name use the same file on both sides. Use **Copy to other side**, and don't flip them. Check that they read correctly.
- The flag has a file for each side, because the pole side always faces the nose.
- The title starts 0.9 m behind the front door, and the flag sits below it, lined up with its first letter. Keep both clear of the door.
- The registration sits behind the pink band, a little above mid-height. The bands start further forward on this aircraft, so leave a wider gap than on the others: about 1.4 m from the pink band. That keeps it in the same place relative to the tail as on the 777F and MD-11F.
- The registration is white, so it's hard to see in a file preview. It shows up on the navy.
- Nanumea is the aircraft's name, after one of the nine islands of Tuvalu. The nose curves there, so check it in 3D and move it slightly if it looks stretched.

Two more aren't on the template, so place them by eye:

| What | File | Width | Where |
|---|---|---|---|
| T2-NWT | `decals/nwc_737bcf_registration_wing.svg` | 3.96 m | Under the left wing only, centred about 11 m out from the fuselage centre line |
| T11 | `decals/nwc_737bcf_nose_gear.svg` | 0.41 m | Nose gear doors, both sides |

- Under the wing, the tops of the letters point towards the front edge of the wing. Keep the text clear of the flaps and the flap fairings.
- If the nose gear doors are too small for the code, make it smaller. Don't let it cross an edge.

For another aircraft of the same type, use **Add text** for its registration: Segoe UI Black, 27 cm letters, 6% spacing. `T2-` is Tuvalu's prefix, so change only the letters after it. The type below it is Segoe UI Semibold, 15 cm.

## 6. Check, compile and fly

1. Turn the aircraft in 3D. Check that the bands join across the belly and roof, all emblems curl towards the tail, and all text reads correctly.
2. Select **Check LODs** on the **Mesh decals** folder.
3. Close MSFS, then select **Compile > Compile project**.
4. Load the livery in MSFS, look at it by day and at dusk, and open the doors. Check that the fin sits on the fuselage.
