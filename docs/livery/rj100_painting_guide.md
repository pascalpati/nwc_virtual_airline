# Painting Breaker on the Just Flight RJ100 QT

Approved design: [breaker_design.png](breaker_design.png). Measurements: [breaker_rj100_template.png](breaker_rj100_template.png).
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

1. Create a project for the Just Flight RJ100 QT, then add a livery called `NWC New Wave Cargo RJ100 QT T2-NWR`.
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

### Paint the sweep into the textures too

Only the RJ100 needs this. The simulator doesn't draw this aircraft's decals from far away, so without paint underneath, its rear fuselage would turn white.

1. Select all seven textures, then **Paint texture**. Turn the view to look straight at the left side, and turn on **Mirror** (Y).
2. Choose **Polygon lasso** (Shift+L). Turn on **Wrap on model**, and set **Select through** to **To centre plane (YZ)**.
3. Click along the aqua line from the table, but about 10 cm further aft. Then go round the tail and back under the belly to close the shape.
4. With **Fill** (G), turn on **Ignore UV map** and click inside the selection with aqua.
5. Press **Ctrl+D**, then do the same for white, teal, pink and navy, in that order.
6. Check that the wings and engines didn't take any paint. If they did, take them out of the selection with **Subtract** and fill again.

The 10 cm keeps the paint hidden under the decals' sharp edges. To keep the fin emblem visible from far away as well, place the emblem files with **Sticker** (K) at the same size and position, with the sticker's own **Mirror** off.

## 4. Add the emblems

All the artwork is in the [decals](decals) folder. Use **Add mesh decal... > From image...** and set **Width (metres)** under **Placement**. The fin and the engines use the same artwork.

| Where | File | Width | Centre |
|---|---|---|---|
| Fin, left side | `decals/nwc_emblem_left.svg` | 3.58 m | 27.2 m aft, 5.2 m up |
| Fin, right side | `decals/nwc_emblem_right.svg` | 3.58 m | 27.2 m aft, 5.2 m up |
| Left outer engine, outer side | `decals/nwc_emblem_left.svg` | 1.56 m | 11.7 m aft, 1.9 m up |
| Right outer engine, outer side | `decals/nwc_emblem_right.svg` | 1.56 m | 11.7 m aft, 1.9 m up |
| Left inner engine, outer side | `decals/nwc_emblem_left.svg` | 1.56 m | 11.0 m aft, 2.0 m up |
| Right inner engine, outer side | `decals/nwc_emblem_right.svg` | 1.56 m | 11.0 m aft, 2.0 m up |

- On the fin, select both the fin and the rudder under **Part scope**, so the emblem crosses the hinge.
- Check the gaps on the fin: about 106 cm to the leading edge, 28 cm to the trailing edge and 28 cm to the bottom of the fin. If the emblem touches an edge, move it before you resize it.
- On the engine, centre it on the navy part of the cowling, not counting the metal lip. Under **Part scope**, keep only that engine, so the emblem can't also land on the fuselage behind it.
- Give the emblems and all lettering a higher **Draw order** than 5.

## 5. Add the lettering and the flag

These are SVG files too, so you don't need any fonts. Place them with **From image...**, as you did the emblems. The width sets the size.

| What | File | Width | Centre, both sides |
|---|---|---|---|
| Title | `decals/nwc_title_stacked.svg` | 4.32 m | 7.22 m aft, 2.39 m up |
| T2-NWR, with RJ100 QT below | `decals/nwc_rj100_registration.svg` | 1.80 m | 21.64 m aft, 2.23 m up |
| Name, Niulakita | `decals/nwc_rj100_name.svg` | 1.02 m | 3.70 m aft, 1.71 m up |
| Flag, left side | `decals/nwc_flag_tuvalu_left.svg` | 0.57 m | 4.53 m aft, 2.40 m up |
| Flag, right side | `decals/nwc_flag_tuvalu_right.svg` | 0.57 m | 4.53 m aft, 2.40 m up |

- The title, registration and name use the same file on both sides. Use **Copy to other side**, and don't flip them. Check that they read correctly.
- The flag has a file for each side, because the pole side always faces the nose.
- The registration is white, so it's hard to see in a file preview. It shows up on the navy.
- Niulakita is the aircraft's name, after one of the nine islands of Tuvalu. The nose curves there, so check it in 3D and move it slightly if it looks stretched.

Two more aren't on the template, so place them by eye:

| What | File | Width | Where |
|---|---|---|---|
| T2-NWR | `decals/nwc_rj100_registration_wing.svg` | 3.60 m | Under the left wing only, centred about 10 m out from the fuselage centre line |
| R01 | `decals/nwc_rj100_nose_gear.svg` | 0.39 m | Nose gear doors, both sides |

- Under the wing, the tops of the letters point towards the front edge of the wing. Keep the text clear of the flaps and the flap fairings.
- If the nose gear doors are too small for the code, make it smaller. Don't let it cross an edge.
- If a wing is dimmed in the list of parts, it can't take decals on this aircraft. Add the file with **Sticker** (K) in **Paint texture** instead, with the sticker's own **Mirror** off.

For another aircraft of the same type, use **Add text** for its registration: Segoe UI Black, 29 cm letters, 6% spacing. `T2-` is Tuvalu's prefix, so change only the letters after it. The type below it is Segoe UI Semibold, 16 cm.

## 6. Check, compile and fly

1. Turn the aircraft in 3D. Check that the bands join across the belly and roof, all emblems curl towards the tail, and all text reads correctly.
2. Select **Check LODs** on the **Mesh decals** folder.
3. Close MSFS, then select **Compile > Compile project**.
4. Load the livery in MSFS, look at it by day and at dusk, and open the doors.
