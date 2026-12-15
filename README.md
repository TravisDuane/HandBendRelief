# HandBendRelief

Cut relief slots along a bend line so you can bend sheet metal by hand. No press brake needed.

Works in **Fusion 360** and **SolidCraft**. Same slots, same settings in both.

![A flat plate with rounded relief slots along the bend line](docs/images/hero.svg)

## Why I made this

I wanted to bend sheet metal parts without a press brake. Sheet doesn't bend clean by hand on its
own, but cut a row of slots along the bend line and it folds right where you want it.

Drawing those slots by hand every time got old fast, so now it's a button.

## How it works

You draw a line where you want the bend. The tool cuts a row of slots along it. Each slot sits half
on each side of the line. The bits left between the slots (the tabs) hold the two sides together.

![Tab, slot length and slot depth along the bend line](docs/images/slot-layout.svg)

Then you clamp it on the line and bend it.

## Slot shapes

![Rounded, Square, Diamond and Wave slots](docs/images/slot-shapes.svg)

- **Rounded** - my go to. Round ends, no sharp corners to crack from.
- **Square** - plain rectangles.
- **Diamond** - pointy ends, leaves more metal near the tabs.
- **Wave** - a thin S shaped cut that runs right off both edges. Bends the easiest, good for a
  laser or waterjet.

## Download

Grab the zips from [Releases](https://github.com/TravisDuane/HandBendRelief/releases).

- `HandBendRelief_Fusion_v0.0.66.zip` - Fusion 360 add-in
- `HandBendRelief_SolidCraft_v0.0.66.zip` - SolidCraft plugin

## Quick start

1. Model your part flat. Don't add the bends.
2. Sketch a straight line on the top face where you want the bend. Run it right across the part.
3. Click **Hand Bend Relief**, pick the line, hit OK / Run.
4. Cut it, clamp it on the line, bend it.

Full guides:

- [Fusion 360 guide](docs/fusion-guide.md)
- [SolidCraft guide](docs/solidcraft-guide.md)
- [What the settings do](docs/settings.md)

## Settings in short

Leave anything at **0** and it works it out for you.

| Setting | 0 means |
|---|---|
| Slot shape | Rounded |
| Thickness | measured off the part |
| Bend angle | 90 deg |
| Slot length | about 20 mm |
| Tab width | 3 mm or 1 x thickness, whichever is bigger |
| Number of slots | as many as fit |
| Slot depth | about 1 x thickness each side at 90 deg |
| Gap (Wave only) | half the thickness |

## What metal works

| Material | Thickness |
|---|---|
| Aluminium 5052 | up to 3.2 mm |
| Mild steel | 1.6 mm is easy, up to 3.2 mm with a good vice |
| Stainless | 1.2 mm and under |
| 6061 / 7075 aluminium | don't. it cracks at the tabs |

From the Fabworks hand bending guide.

## Notes

- Only straight lines. Arcs won't work.
- You can do a few lines at once and they don't have to be the same length.
- Everything goes in one timeline folder, so one undo gets rid of it.
- The SolidCraft one is newer and hasn't had as much use. Tell me if it does something weird.

What changed and when: [NOTES.md](NOTES.md)

## Building it yourself

- Fusion: it's just Python, the add-in is in [`fusion/HandBendRelief`](fusion/HandBendRelief).
- SolidCraft: it's Rust built to WebAssembly. See [`solidcraft/README.md`](solidcraft/README.md).
