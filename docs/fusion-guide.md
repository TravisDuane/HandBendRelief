# Fusion 360 guide

## Install

1. Download `HandBendRelief_Fusion_v0.0.66.zip` from [Releases](https://github.com/TravisDuane/HandBendRelief/releases) and unzip it.
2. Copy the `HandBendRelief` folder into your Fusion add-ins folder:
   - **Windows:** `%APPDATA%\Autodesk\Autodesk Fusion 360\API\AddIns\`
   - **Mac:** `~/Library/Application Support/Autodesk/Autodesk Fusion 360/API/AddIns/`
3. In Fusion go **Utilities > Add-Ins**, find **HandBendRelief** and hit **Run**.
   Tick **Run on Startup** if you want it there every time.
4. The **Hand Bend Relief** button shows up under **Solid > Create**.

If you had the old **SheetMetalBendRelief** add-in, stop it and delete that folder. This replaces it.

<!-- screenshot: fusion-addins-dialog.png (Utilities > Add-Ins with HandBendRelief listed) -->

## Use it

### 1. Model it flat

Make the part as a flat body, like a plate. Don't add the bends.

### 2. Draw the bend line

Start a sketch on the top face (or any plane parallel to it). Draw a straight line where you want
the bend. Run it the full width of the part. Normal or construction line, either is fine.
Finish the sketch.

<!-- screenshot: fusion-bend-line.png (sketch line across a flat plate) -->

### 3. Run it

Click **Solid > Create > Hand Bend Relief** and pick your line. You can pick more than one, and
they don't need to be the same length.

Thickness fills itself in from the part. Type your own if you want.

The Summary box at the bottom tells you how many slots, how long, how wide the tabs are and how
much metal comes out. The preview shows the slots on the part.

<!-- screenshot: fusion-dialog.png (the dialog with the Summary box and the preview) -->

### 4. OK

Hit **OK**. Each line gets a sketch and a cut, all in a **Hand Bend Relief** folder in the
timeline.

<!-- screenshot: fusion-result.png (the cut part) -->

### 5. Bend it

Cut the part, clamp it right on the line (a vice or a straight edge works) and bend it.

## Settings

All the settings are explained in [settings.md](settings.md). Leave things at 0 for auto.

The Fusion dialog remembers what you used last time.

## If it goes wrong

| Message | Fix |
|---|---|
| Button isn't there | Utilities > Add-Ins, pick HandBendRelief, Run |
| "the line isn't over any flat face" | The line has to be over the part. It gets dropped straight down onto the face under it |
| "no flat face is parallel to the bend-line sketch" | Draw the line in a sketch on the top face, or a plane parallel to it |
| "no visible solid bodies" | Turn the body back on (the light bulb) |
| "selection is no longer valid" | Pick the line again and rerun |
| "no closed profiles found" | Make the Slot depth bigger, or check the sketch is on the flat face |

For more detail, set `DEBUG = True` near the top of `commands/BendRelief/command.py`. It logs
each step to the Text Commands window.
