# Painting Breaker on the Just Flight RJ100 QT

Approved design: [breaker_design.png](breaker_design.png). Measurements: [breaker_rj100_template.png](breaker_rj100_template.png).
Keep the template open beside the toolkit. Menu names come from the MSFS Livery Toolkit documentation.

All distances are metres aft of the nose and metres above the belly (the lowest point of the straight fuselage).

## Colours

| Name | Hex | Used for |
|---|---|---|
| Navy | `#20384A` | Fin, tailplane, rear fuselage, engine cowlings, "NEW WAVE" |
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
2. Fill the fin, rudder, tailplane, and all four engine cowlings in navy. Leave the engine mounts (pylons) and exhausts in their original finish. Leave these as bare metal: the engine lips, the leading edges of the fin and tailplane, and the elevators.
3. If a fill hides panel lines or door markings you want to keep, set that layer's blend mode to **Multiply**.
4. Select **Done**.

For this aircraft:

- The engines are on sheet 06, and the fin and tailplane on sheet 07.
- The raised spine along the roof is on the tail sheet. Fill it with white in front of the bands and carry the bands across it.
- The title is stacked on two lines here, because the engines sit so far forward.

## 3. Paint the sweep

On this aircraft, paint the bands into the textures instead of using mesh decals. The fuselage, wings and fin are one part in the model, so decals this large would also land on the wings. The simulator also doesn't draw this aircraft's decals from far away.

Each band runs from its own line in the table to the next colour's line. From front to back they are aqua, white, teal, pink, then navy, which covers everything behind its line.

1. Select all seven textures, then **Paint texture**. Turn the view to look straight at the left side, and turn on **Mirror** (Y).
2. Choose **Polygon lasso** (Shift+L). Turn on **Wrap on model**, and set **Select through** to **To centre plane (YZ)**.
3. Click along the aqua line from the belly centre line up to the roof centre line, then back down along the white line to close the shape.
4. With **Fill** (G), turn on **Ignore UV map** and click inside the selection with aqua. Set the layer's blend mode to **Multiply**, so the dirt and panel lines show through.
5. Press **Ctrl+D**, then do the same for white, teal and pink. For navy, go from its line round the tail and back under the belly. Don't let the areas overlap, because Multiply darkens where two colours meet.
6. Check that the wings and engines didn't take any paint. If they did, take them out of the selection with **Subtract** and fill again.

Metres aft of the nose where each colour starts, by height above the belly:

| Order | Colour | Hex | 0.0 | 0.5 | 1.0 | 1.5 | 2.0 | 2.5 | 3.0 | Roof |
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

All the artwork is in the [decals](decals) folder. The fin and the engines use the same artwork.

Paint all the emblems into the textures instead of using mesh decals. In **Paint texture**, use **Sticker** (K), with the sticker's own **Mirror** off.

- **Fin:** the model file has the rudder turned to one side, so a decal or sticker placed in 3D doesn't line up across the hinge. Line it up for a straight rudder, then check it in the simulator.
- **Engines:** all four engines are one part in the model, so a decal can't be kept to a single engine.

| Where | File | Width | Centre |
|---|---|---|---|
| Fin, left side | `decals/nwc_emblem_left.svg` | 3.58 m | 27.2 m aft, 5.2 m up |
| Fin, right side | `decals/nwc_emblem_right.svg` | 3.58 m | 27.2 m aft, 5.2 m up |
| Left outer engine, outer side | `decals/nwc_emblem_left.svg` | 1.56 m | 11.74 m aft, 1.55 m up |
| Right outer engine, outer side | `decals/nwc_emblem_right.svg` | 1.56 m | 11.74 m aft, 1.55 m up |
| Left inner engine, outer side | `decals/nwc_emblem_left.svg` | 1.56 m | 10.99 m aft, 1.68 m up |
| Right inner engine, outer side | `decals/nwc_emblem_right.svg` | 1.56 m | 10.99 m aft, 1.68 m up |

- Check the gaps on the fin: about 106 cm to the leading edge, 28 cm to the trailing edge and 28 cm to the bottom of the fin. If the emblem touches an edge, move it before you resize it.
- On the engines, the emblem sits a little below the middle of the cowling, so that the pylon doesn't cut off its top. Keep it off the metal lip.

## 5. Add the lettering and the flag

These are SVG files too, so you don't need any fonts. Use **Add mesh decal... > From image...** and set **Width (metres)** under **Placement**.

The left registration is the exception: paint it into the texture with **Sticker** (K), as you did the emblems. It sits on the cargo door, which has a different name in the model's simpler versions, so a decal there disappears when you zoom out.

| What | File | Width | Centre, both sides |
|---|---|---|---|
| Title | `decals/nwc_title_stacked.svg` | 4.32 m | 7.22 m aft, 2.39 m up |
| T2-NWR, with RJ100 QT below | `decals/nwc_rj100_registration.svg` | 1.49 m | 20.77 m aft, 1.97 m up |
| Name, Niulakita | `decals/nwc_rj100_name.svg` | 1.02 m | 3.70 m aft, 1.71 m up |
| Flag, left side | `decals/nwc_flag_tuvalu_left.svg` | 0.57 m | 4.34 m aft, 2.40 m up |
| Flag, right side | `decals/nwc_flag_tuvalu_right.svg` | 0.57 m | 4.34 m aft, 2.40 m up |

- The title, registration and name use the same file on both sides. For the title and name, use **Copy to other side**. Don't flip any of them. Check that they read correctly.
- The flag has a file for each side, because the pole side always faces the nose.
- The title crosses the front door, as in the approved design. The flag sits just in front of the door. Keep it clear of the door's edge.
- The registration sits just behind the pink band, a little above mid-height.
- The registration is white, so it's hard to see in a file preview. It shows up on the navy.
- Niulakita is the aircraft's name, after one of the nine islands of Tuvalu. The nose curves there, so check it in 3D and move it slightly if it looks stretched.

Two more aren't on the template:

| What | File | Width | Where |
|---|---|---|---|
| T2-NWR | `decals/nwc_rj100_registration_wing.svg` | 3.60 m | Under the left wing only, centred 9.8 m out from the fuselage centre line and 14.68 m aft, rotated 18° to follow the wing |
| R01 | `decals/nwc_rj100_nose_gear.svg` | 0.39 m | Nose gear doors, both sides, centred 1.48 m aft, 0.38 m up |

- Under the wing, the tops of the letters point towards the front edge of the wing. Keep the text clear of the flaps and the flap fairings.
- If the nose gear doors are too small for the code, make it smaller. Don't let it cross an edge.

For another aircraft of the same type, use **Add text** for its registration: Segoe UI Black, 24 cm letters, 6% spacing. `T2-` is Tuvalu's prefix, so change only the letters after it. The type below it is Segoe UI Semibold, 13 cm.

## 6. Check, compile and fly

1. Turn the aircraft in 3D. Check that the bands join across the belly and roof, all emblems curl towards the tail, and all text reads correctly.
2. Select **Check LODs** on the **Mesh decals** folder. In the simulator, zoom out slowly and check that no marking disappears.
3. Close MSFS, then select **Compile > Compile project**.
4. Load the livery in MSFS, look at it by day and at dusk, and open the doors.
