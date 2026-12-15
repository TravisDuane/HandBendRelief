# What the settings do

Same in Fusion and SolidCraft. Put **0** in anything and it works it out.

![Tab, slot length and slot depth](images/slot-layout.svg)

**Slot shape**
Rounded, Square, Diamond or Wave. Rounded is the default. See the pictures on the
[front page](../README.md#slot-shapes).

**Sheet thickness**
How thick the metal is. It gets measured off the part. The cut always goes right through the part
anyway, so a wrong number here won't leave a skin.

**Bend angle**
How far you're going to bend it. Only used to work out the slot depth. 90 deg is normal.

**Slot length**
Roughly how long each slot is. It gets stretched a little so the tabs come out exactly the size
you asked for. For Wave it's the length of the straight middle part.

**Tab width**
How much metal is left between slots. Wider is stronger but harder to bend.
Auto is 3 mm or 1 x thickness, whichever is bigger (from the SendCutSend hand bending guide).
For Wave it's the thickness of the strip between two cuts.

**Number of slots**
0 fits as many as it can. Put a number in and it stretches the slots to fit that many.

**Slot depth**
How far each slot goes out from the line, each side. Auto is about 1 x thickness at 90 deg.
It never goes past 2 x thickness.

**Gap** (Wave only)
How wide the Wave cut is. Auto is half the thickness. Make it wider if your laser or waterjet has
a fat kerf.

## Limits it won't go under

- Tabs at least 1.5 mm. Any thinner and they tear.
- Slots at least 2 mm long.
