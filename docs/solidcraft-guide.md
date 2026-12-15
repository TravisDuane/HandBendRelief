# SolidCraft guide

## Install

1. Download `HandBendRelief_SolidCraft_v0.0.66.zip` from
   [Releases](https://github.com/TravisDuane/HandBendRelief/releases). Don't unzip it.
2. In SolidCraft open **Preferences > Plugins** (or **File > Plugins...**).
3. Hit **Install plugin...** and pick the zip.
4. It shows what the plugin wants to do. It only uses modelling commands, no files and no
   internet. Hit **Install**.
5. The button shows up in the **Plugins** group on the **Model** tab.

If you tried the older **Sheet Metal Bend Relief** plugin, remove it in Preferences > Plugins.

It works on SolidCraft 0.44 and newer.

<!-- screenshot: solidcraft-install.png (the install screen) -->

## Use it

### 1. Model it flat

Make the part as a flat body. Don't add the bends.

### 2. Draw the bend line

Sketch on the top face (or a plane parallel to it). Draw a straight line where you want the bend,
the full width of the part. Finish the sketch.

### 3. Run it

Click **Hand Bend Relief** and click your line in the view. You can pick a few lines, any lengths.

Leave **Sheet thickness** at 0 and it measures it off the part.

If your SolidCraft has a **Preview** box, you'll see the slots before you run it.

<!-- screenshot: solidcraft-dialog.png (the dialog with a line picked) -->

### 4. Run

Hit **Run**. Each line gets a sketch and a cut, grouped as **Hand Bend Relief** in the timeline.
One undo takes the lot back.

<!-- screenshot: solidcraft-result.png (the cut part) -->

### 5. Bend it

Cut it out, clamp it on the line and bend.

## Settings

Same as Fusion, see [settings.md](settings.md). 0 means auto.

## Stuff that's different from Fusion

- You can only pick sketch lines, not edges of the model.
- No Summary box. Older SolidCraft can't show live text in a plugin window, so check the preview
  or the result.
- It doesn't remember your last settings yet.
- The fields are in name order, and Gap is always there (it only does anything on Wave).
- One run can only do about 250 steps. Rounded, Square and Diamond use 1 per slot, Wave uses 4.
  If you hit it, do fewer lines at a time or use longer slots.
- The slot sketch sits on a fixed plane, it isn't stuck to the face. If you move the face later,
  undo the Hand Bend Relief folder and run it again.

## If it goes wrong

| Message | Fix |
|---|---|
| "no flat face of a body lies under it" | Draw the line in a sketch on or parallel to the top face, and over the part |
| "the sheet's thickness could not be measured here" | Type the thickness in |
| "Line N is not a straight line" | Only straight lines |
| "... slots is more than one run can draw" | Fewer lines per run, or longer slots |
| "invalid manifest" when installing | Let me know your SolidCraft version (Help > About) |
