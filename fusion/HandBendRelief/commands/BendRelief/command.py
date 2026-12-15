"""
Hand Bend Relief - command.py
v0.0.66
=====================================
Draws bend relief slots along selected sketch lines (or straight edges),
then cuts them through the sheet.

Four slot shapes are supported: Square, Rounded, Diamond, and Wave.

Coordinate handling
-------------------
Bend lines and bodies can live in the root component or inside any
component. Everything is converted to root ("world") space to find the face
under the line, then converted into the target body's own component space
to draw the slot sketch and cut. The bend-line sketch does not need to be on
the sheet face: the line is projected straight down onto the face beneath it.
"""

import adsk.core
import adsk.fusion
import traceback
import json
import math
import os
import sys

_lib = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "..", "lib"))
if _lib not in sys.path:
    sys.path.insert(0, _lib)

try:
    from ...lib import bend_math as bm   # this add-in's own copy
except ImportError:
    import bend_math as bm

# Set DEBUG = True to log every step to the Text Commands palette
DEBUG = False

_handlers           = []
_thickness_user_set = False   # stop auto-filling once the user types a value

_SETTINGS_FILE = os.path.normpath(
    os.path.join(os.path.dirname(__file__), "..", "..", "settings.json"))
_DEFAULTS = {
    "thickness":   1.6,
    "bend_angle":  90.0,
    "slot_length": 20.0,
    "tab_width":   0.0,
    "num_slots":   0,
    "slot_depth":  0.0,
    "gap":         0.0,
    "slot_style":  "Rounded",
}
_STYLES = ("Square", "Rounded", "Diamond", "Wave")

FACE_TOL_CM = 0.2   # a sketch within 2 mm of a face counts as "on" it


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

def _log(msg):
    if not DEBUG:
        return
    try:
        app = adsk.core.Application.get()
        pal = app.userInterface.palettes.itemById("TextCommands")
        if pal:
            pal.isVisible = True
            pal.writeText(f"[BendRelief] {msg}")
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Saved settings (last values used, kept between sessions)
# ---------------------------------------------------------------------------

def _load_settings():
    s = dict(_DEFAULTS)
    try:
        with open(_SETTINGS_FILE, "r") as f:
            saved = json.load(f)
        for k, v in saved.items():
            if k in s:
                try:
                    s[k] = type(s[k])(v)
                except Exception:
                    pass
    except Exception:
        pass
    if s["slot_style"] not in _STYLES:
        s["slot_style"] = _DEFAULTS["slot_style"]
    return s

def _save_settings(ci):
    try:
        s = {
            "thickness":   _read_mm(ci, "thickness",   _DEFAULTS["thickness"]),
            "bend_angle":  _read_deg(ci, "bend_angle", _DEFAULTS["bend_angle"]),
            "slot_length": _read_mm(ci, "slot_length", _DEFAULTS["slot_length"]),
            "tab_width":   _read_mm(ci, "tab_width",   _DEFAULTS["tab_width"]),
            "num_slots":   int(ci.itemById("num_slots").value),
            "slot_depth":  _read_mm(ci, "slot_depth",  0.0),
            "gap":         _read_mm(ci, "gap",         0.0),
            "slot_style":  _selected_style(ci).capitalize(),
        }
        with open(_SETTINGS_FILE, "w") as f:
            json.dump(s, f, indent=2)
    except Exception:
        _log(f"save settings failed: {traceback.format_exc()}")


# ---------------------------------------------------------------------------
# Unit / input helpers
# ---------------------------------------------------------------------------

def _mm(cm):  return cm * 10.0
def _cm(mm):  return mm / 10.0

def _read_mm(inputs, id_, fallback=0.0):
    try:
        inp = inputs.itemById(id_)
        return _mm(inp.value) if inp else fallback
    except Exception:
        return fallback

def _read_deg(inputs, id_, fallback=90.0):
    try:
        inp = inputs.itemById(id_)
        return math.degrees(inp.value) if inp else fallback
    except Exception:
        return fallback

def _selected_style(inputs):
    try:
        rg = inputs.itemById("slot_style")
        for i in range(rg.listItems.count):
            item = rg.listItems.item(i)
            if item.isSelected:
                return item.name.lower()
    except Exception:
        pass
    return "square"

def _add_mm(inputs, id_, label, default_mm, min_mm=0.0, tooltip=""):
    vi  = adsk.core.ValueInput.createByReal(_cm(default_mm))
    inp = inputs.addValueInput(id_, label, "mm", vi)
    inp.minimumValue            = _cm(min_mm)
    inp.isMinimumValueInclusive = True
    if tooltip:
        inp.tooltip = tooltip
    return inp

def _add_deg(inputs, id_, label, default_deg, tooltip=""):
    vi  = adsk.core.ValueInput.createByReal(math.radians(default_deg))
    inp = inputs.addValueInput(id_, label, "deg", vi)
    inp.minimumValue            = math.radians(5.0)
    inp.maximumValue            = math.radians(175.0)
    inp.isMinimumValueInclusive = True
    inp.isMaximumValueInclusive = True
    if tooltip:
        inp.tooltip = tooltip
    return inp


# ---------------------------------------------------------------------------
# Entity / transform helpers
# ---------------------------------------------------------------------------

def _is_sketch_line(e):
    try:
        return e.objectType == adsk.fusion.SketchLine.classType()
    except Exception:
        return False

def _is_valid(e):
    try:
        return e is not None and e.isValid
    except Exception:
        return False

def _native(e):
    """Native (component-space) object for an assembly proxy, else e."""
    try:
        if e.assemblyContext:
            n = e.nativeObject
            if n:
                return n
    except Exception:
        pass
    return e

def _occurrence_of(e):
    try:
        return e.assemblyContext
    except Exception:
        return None

def _world_matrix(occ):
    """Component-space -> root-space matrix for an occurrence (None = root)."""
    if occ is None:
        return None
    for attr in ("transform2", "transform"):
        try:
            m = getattr(occ, attr)
            if m:
                return m
        except Exception:
            continue
    return None

def _inverse(m):
    if m is None:
        return None
    mi = m.copy()
    mi.invert()
    return mi

def _xf_pt(p, m):
    q = p.copy()
    if m is not None:
        q.transformBy(m)
    return q

def _xf_vec(v, m):
    w = v.copy()
    if m is not None:
        w.transformBy(m)
    return w

def _unit(v):
    try:
        if v is not None and v.length > 1e-9:
            v = v.copy()
            v.normalize()
            return v
    except Exception:
        pass
    return None

def _line_length_mm(e):
    try:
        if _is_sketch_line(e):
            g = e.geometry
            s, p = g.startPoint, g.endPoint
            return math.sqrt((p.x-s.x)**2+(p.y-s.y)**2+(p.z-s.z)**2) * 10.0
        return e.length * 10.0
    except Exception:
        return 0.0

def _sketch_normal(sk):
    """
    Normal of a sketch in its component's model space.

    v0.0.60 read only sketch.referencePlane.geometry, which is empty when the
    sketch has lost the face it was drawn on (the cause of "could not
    determine sketch plane"). The sketch's own transform is always available.
    """
    try:
        o = sk.sketchToModelSpace(adsk.core.Point3D.create(0, 0, 0))
        z = sk.sketchToModelSpace(adsk.core.Point3D.create(0, 0, 1))
        n = _unit(o.vectorTo(z))
        if n:
            return n
    except Exception:
        pass
    try:
        n = _unit(sk.xDirection.crossProduct(sk.yDirection))
        if n:
            return n
    except Exception:
        pass
    try:
        return _unit(sk.referencePlane.geometry.normal)
    except Exception:
        return None

def _single_occurrence_for(comp):
    """If a component is used exactly once, return that occurrence."""
    try:
        root = comp.parentDesign.rootComponent
        if comp == root:
            return None
        occs = root.allOccurrencesByComponent(comp)
        if occs.count == 1:
            return occs.item(0)
    except Exception:
        pass
    return None


# ---------------------------------------------------------------------------
# Resolve a selected line into world-space geometry
# ---------------------------------------------------------------------------

def _resolve(entity):
    """
    Capture everything needed to cut one bend line, in root (world) space.
    Returns dict(start, end, normal, length) or raises RuntimeError with a
    user-facing reason.
    """
    if not _is_valid(entity):
        raise RuntimeError("the selection is no longer valid -- reselect the line")

    occ = _occurrence_of(entity)
    ent = _native(entity)

    if _is_sketch_line(ent):
        sk = ent.parentSketch
        g  = ent.geometry
        s  = sk.sketchToModelSpace(g.startPoint)
        e  = sk.sketchToModelSpace(g.endPoint)
        n  = _sketch_normal(sk)
        comp = sk.parentComponent
    else:
        g = ent.geometry
        s, e = g.startPoint, g.endPoint
        n, best_a = None, -1.0
        # Largest planar face on the edge = the sheet face, not the thin side
        for f in ent.faces:
            try:
                fg = f.geometry
                if fg.objectType == adsk.core.Plane.classType() and f.area > best_a:
                    best_a, n = f.area, _unit(fg.normal)
            except Exception:
                continue
        comp = ent.body.parentComponent

    if n is None:
        try:
            kind = ent.objectType.split("::")[-1]
        except Exception:
            kind = "unknown"
        raise RuntimeError(f"could not determine the sketch plane ({kind}) -- "
                           "edit the bend-line sketch and check it isn't broken")

    # Picked with a component active (no proxy): use its occurrence if unique
    if occ is None:
        occ = _single_occurrence_for(comp)
    m = _world_matrix(occ)

    return {
        "start":  _xf_pt(s, m),
        "end":    _xf_pt(e, m),
        "normal": _unit(_xf_vec(n, m)),
        "length": _line_length_mm(ent),
    }


# ---------------------------------------------------------------------------
# Find the sheet face under a line
# ---------------------------------------------------------------------------

def _all_bodies(root):
    """Every solid body in the design, as root-space proxies."""
    out = []
    try:
        out.extend(root.bRepBodies)
    except Exception:
        pass
    try:
        for occ in root.allOccurrences:
            try:
                out.extend(occ.bRepBodies)
            except Exception:
                continue
    except Exception:
        pass
    out = [b for b in out if _is_valid(b)]
    solid = []
    for b in out:
        try:
            if b.isSolid:
                solid.append(b)
        except Exception:
            solid.append(b)
    return solid or out

def _point_on_face(face, pt):
    try:
        ev = face.evaluator
        ok, param = ev.getParameterAtPoint(pt)
        if ok:
            return bool(ev.isParameterOnFace(param))
    except Exception:
        pass
    # Fallback: bounding box test with a little slack
    try:
        bb = face.boundingBox
        t  = 0.01
        return (bb.minPoint.x - t <= pt.x <= bb.maxPoint.x + t and
                bb.minPoint.y - t <= pt.y <= bb.maxPoint.y + t and
                bb.minPoint.z - t <= pt.z <= bb.maxPoint.z + t)
    except Exception:
        return False

def _find_face(r, root):
    """
    Find the planar face the bend line sits on, or sits directly above.

    Candidates are planar faces parallel to the line's sketch, on any visible
    solid body in any component. A face wins if the line (projected straight
    onto it) lands on the face; among those the nearest one is used. If the
    line doesn't land on any face, a coplanar face within 2 mm is accepted.

    Returns (face, body, info) where face/body are root-space proxies (or
    root objects) and info describes the search for error messages.
    """
    normal = r["normal"]
    s, e   = r["start"], r["end"]
    probes = [adsk.core.Point3D.create(s.x + (e.x-s.x)*t,
                                       s.y + (e.y-s.y)*t,
                                       s.z + (e.z-s.z)*t)
              for t in (0.5, 0.25, 0.75)]

    bodies  = _all_bodies(root)
    visible = []
    for b in bodies:
        try:
            if b.isVisible:
                visible.append(b)
        except Exception:
            visible.append(b)
    search = visible or bodies

    info = {"bodies": len(search), "parallel": 0, "nearest_mm": None}
    best = None
    for body in search:
        for face in body.faces:
            try:
                fg = face.geometry
                if fg.objectType != adsk.core.Plane.classType():
                    continue
                fn  = fg.normal
                if abs(fn.x*normal.x + fn.y*normal.y + fn.z*normal.z) < 0.999:
                    continue
                info["parallel"] += 1
                fo = fg.origin
                p0 = probes[0]
                sd = (p0.x-fo.x)*fn.x + (p0.y-fo.y)*fn.y + (p0.z-fo.z)*fn.z
                d  = abs(sd)
                if info["nearest_mm"] is None or d*10 < info["nearest_mm"]:
                    info["nearest_mm"] = d * 10.0
                on = False
                for p in probes:
                    spd  = (p.x-fo.x)*fn.x + (p.y-fo.y)*fn.y + (p.z-fo.z)*fn.z
                    proj = adsk.core.Point3D.create(p.x - spd*fn.x,
                                                    p.y - spd*fn.y,
                                                    p.z - spd*fn.z)
                    if _point_on_face(face, proj):
                        on = True
                        break
                if not on and d > FACE_TOL_CM:
                    continue
                key = (0 if on else 1, d)
                if best is None or key < best[0]:
                    best = (key, face, body)
            except Exception:
                continue

    _log(f"  _find_face: {info} -> {'FOUND ' + str(best[0]) if best else 'NOT FOUND'}")
    if best:
        return best[1], best[2], info
    return None, None, info

def _no_face_reason(info):
    if info["bodies"] == 0:
        return "no visible solid bodies found in the design"
    if info["parallel"] == 0:
        return ("no flat face is parallel to the bend-line sketch -- draw the "
                "line in a sketch on (or parallel to) the sheet's top face")
    return (f"the line isn't over any flat face (nearest parallel face is "
            f"{info['nearest_mm']:.1f} mm away) -- check the line lies within the sheet outline")

def _measure_body_thickness_mm(face, body):
    """Gap between the face and the nearest parallel face of the same body."""
    try:
        fn = face.geometry.normal
        fo = face.geometry.origin
        best = None
        for f in body.faces:
            try:
                fg = f.geometry
                if fg.objectType != adsk.core.Plane.classType():
                    continue
                fn2 = fg.normal
                if abs(abs(fn.x*fn2.x + fn.y*fn2.y + fn.z*fn2.z) - 1.0) > 0.001:
                    continue
                fo2 = fg.origin
                d   = abs((fo2.x-fo.x)*fn.x+(fo2.y-fo.y)*fn.y+(fo2.z-fo.z)*fn.z)
                if d > 0.0001 and (best is None or d < best):
                    best = d
            except Exception:
                continue
        if best is not None:
            t = best * 10.0
            if 0.1 <= t <= 50.0:
                return round(t, 3)
    except Exception:
        pass
    return None


# ---------------------------------------------------------------------------
# Slot drawing
# ---------------------------------------------------------------------------

def _draw_slots(slot_sketch, s2d, e2d, pattern):
    """Draw slot outlines along the line s2d->e2d (sketch-space points)."""
    sx, sy = s2d.x, s2d.y
    ex, ey = e2d.x, e2d.y
    dx, dy = ex-sx, ey-sy
    L = math.sqrt(dx*dx+dy*dy)
    if L < 1e-9:
        return 0, 0.0, False

    ux, uy =  dx/L,  dy/L
    nx, ny = -uy,    ux
    hl      = _cm(pattern["slot_length"]) / 2.0
    hd      = _cm(pattern["slot_depth"])
    profile = pattern.get("profile", "square")

    slines = slot_sketch.sketchCurves.sketchLines
    sarcs  = slot_sketch.sketchCurves.sketchArcs

    if profile == "wave":
        _draw_wave(slot_sketch, slines, sarcs, sx, sy, dx, dy, L, ux, uy, nx, ny, hl, hd, pattern)
        kerf_w    = _cm(pattern["gap"])
        actual_hd = max(hd, _cm(pattern["thickness"]))
        flat_hl_w = max(hl - actual_hd, _cm(2.0))
        wave_area = kerf_w * (2*flat_hl_w + 2*actual_hd*1.414 + 2*kerf_w)
        return pattern["num_slots"], wave_area, True

    slot_area_cm2 = (hl*2) * (hd*2)
    drawn = 0

    for centre_mm in pattern["slot_centres"]:
        t  = _cm(centre_mm) / L
        cx = sx + t*dx
        cy = sy + t*dy

        def pt(along, perp, _cx=cx, _cy=cy, _ux=ux, _uy=uy, _nx=nx, _ny=ny):
            return adsk.core.Point3D.create(
                _cx + along*_ux + perp*_nx,
                _cy + along*_uy + perp*_ny,
                0.0)

        if profile == "square":
            tl=pt(-hl,hd); tr=pt(hl,hd); br=pt(hl,-hd); bl=pt(-hl,-hd)
            slines.addByTwoPoints(tl,tr); slines.addByTwoPoints(tr,br)
            slines.addByTwoPoints(br,bl); slines.addByTwoPoints(bl,tl)

        elif profile == "rounded":
            if hd > hl:
                tl=pt(-hl,hd); tr=pt(hl,hd); br=pt(hl,-hd); bl=pt(-hl,-hd)
                slines.addByTwoPoints(tl,tr); slines.addByTwoPoints(tr,br)
                slines.addByTwoPoints(br,bl); slines.addByTwoPoints(bl,tl)
            else:
                s = hl - hd
                slines.addByTwoPoints(pt(-s, hd), pt(s, hd))
                slines.addByTwoPoints(pt(s, -hd), pt(-s, -hd))
                sarcs.addByCenterStartSweep(pt(s, 0), pt(s, hd), math.radians(-180))
                sarcs.addByCenterStartSweep(pt(-s, 0), pt(-s,-hd), math.radians(-180))

        elif profile == "diamond":
            top=pt(0,hd); right=pt(hl,0); bot=pt(0,-hd); left=pt(-hl,0)
            slines.addByTwoPoints(left,top); slines.addByTwoPoints(top,right)
            slines.addByTwoPoints(right,bot); slines.addByTwoPoints(bot,left)

        else:
            tl=pt(-hl,hd); tr=pt(hl,hd); br=pt(hl,-hd); bl=pt(-hl,-hd)
            slines.addByTwoPoints(tl,tr); slines.addByTwoPoints(tr,br)
            slines.addByTwoPoints(br,bl); slines.addByTwoPoints(bl,tl)

        drawn += 1

    return drawn, slot_area_cm2, False


def _line_intersect_2d(p0, d0, p1, d1):
    det = d0[0]*(-d1[1]) - (-d1[0])*d0[1]
    if abs(det) < 1e-12:
        return ((p0[0]+p1[0])/2.0, (p0[1]+p1[1])/2.0)
    rhs = (p1[0]-p0[0], p1[1]-p0[1])
    t   = (rhs[0]*(-d1[1]) - (-d1[0])*rhs[1]) / det
    return (p0[0]+t*d0[0], p0[1]+t*d0[1])

def _off(p, direction, amount):
    return (p[0]+amount*direction[0], p[1]+amount*direction[1])

def _draw_wave(slot_sketch, slines, sarcs, sx, sy, dx, dy, L,
               ux, uy, nx, ny, hl, hd, pattern):
    kerf = _cm(pattern["gap"])
    hk   = kerf / 2.0
    S2   = math.sqrt(2.0)
    t_cm = _cm(pattern["thickness"])
    if hd < t_cm:
        hd = t_cm
    flat_hl = max(hl - hd, _cm(2.0))

    def pt(a, p):
        return adsk.core.Point3D.create(
            sx + a*ux + p*nx,
            sy + a*uy + p*ny,
            0.0)

    for i, centre_mm in enumerate(pattern["slot_centres"]):
        c  = _cm(centre_mm)
        x0 = c - flat_hl
        x1 = c + flat_hl
        S  = 1 if i % 2 == 0 else -1
        CL0 = (x0-hd, S*hd); CL1 = (x0, 0.0)
        CL2 = (x1, 0.0);     CL3 = (x1+hd, S*hd)
        d_ll = (1/S2, -S/S2); d_rl = (1/S2, S/S2)
        pl_ll = (S/S2, 1/S2); pl_fl = (0.0, 1.0); pl_rl = (-S/S2, 1/S2)
        OTL = _off(CL0, pl_ll,  hk); ITL = _off(CL0, pl_ll, -hk)
        OTR = _off(CL3, pl_rl,  hk); ITR = _off(CL3, pl_rl, -hk)
        _flat = (1.0, 0.0)
        OBL = _line_intersect_2d(_off(CL0,pl_ll, hk),d_ll, _off(CL1,pl_fl, hk),_flat)
        IBL = _line_intersect_2d(_off(CL0,pl_ll,-hk),d_ll, _off(CL1,pl_fl,-hk),_flat)
        OBR = _line_intersect_2d(_off(CL1,pl_fl, hk),_flat,_off(CL2,pl_rl, hk),d_rl)
        IBR = _line_intersect_2d(_off(CL1,pl_fl,-hk),_flat,_off(CL2,pl_rl,-hk),d_rl)
        slines.addByTwoPoints(pt(*OTL), pt(*OBL))
        slines.addByTwoPoints(pt(*OBL), pt(*OBR))
        slines.addByTwoPoints(pt(*OBR), pt(*OTR))
        sarcs.addByCenterStartSweep(pt(*CL3), pt(*OTR), -math.pi)
        slines.addByTwoPoints(pt(*ITR), pt(*IBR))
        slines.addByTwoPoints(pt(*IBR), pt(*IBL))
        slines.addByTwoPoints(pt(*IBL), pt(*ITL))
        sarcs.addByCenterStartSweep(pt(*CL0), pt(*OTL), math.pi)


def _collect_profiles(sketch, expected_area_cm2, is_wave=False):
    lo = expected_area_cm2 * (0.01 if is_wave else 0.04)
    hi = expected_area_cm2 * (80.0 if is_wave else 6.0)
    candidates = []
    for prof in sketch.profiles:
        try:
            area = abs(prof.areaProperties().area)
            if lo <= area <= hi:
                candidates.append((area, prof))
        except Exception:
            continue
    candidates.sort(key=lambda x: x[0], reverse=True)
    return [p for _, p in candidates]


# ---------------------------------------------------------------------------
# Core build
# ---------------------------------------------------------------------------

def _make_slot_sketch(root, r, face, pattern, name):
    """
    Create a sketch on the face (in the face's own component) and draw the
    slot outlines for line r. Returns (sketch, comp, exp_area, is_wave).
    """
    occ   = _occurrence_of(face)
    comp  = occ.component if occ else root
    nface = _native(face)
    to_comp = _inverse(_world_matrix(occ))

    sk               = comp.sketches.add(nface)
    sk.name          = name
    sk.isVisible     = True
    sk.isLightBulbOn = True

    s2d = sk.modelToSketchSpace(_xf_pt(r["start"], to_comp))
    e2d = sk.modelToSketchSpace(_xf_pt(r["end"],   to_comp))
    drawn, exp_area, is_wave = _draw_slots(sk, s2d, e2d, pattern)
    if drawn == 0:
        sk.deleteMe()
        raise RuntimeError("no slots drawn -- the line may be too short")
    return sk, comp, exp_area, is_wave


def _build(root, r, pattern, face, body, sketch_name):
    sk, comp, exp_area, is_wave = _make_slot_sketch(root, r, face, pattern, sketch_name)

    profiles = _collect_profiles(sk, exp_area, is_wave=is_wave)
    if not profiles:
        raise RuntimeError("slots were drawn but no closed profiles were found "
                           f"(sketch '{sketch_name}' left for inspection) -- "
                           "try a larger Slot Depth")

    pc = adsk.core.ObjectCollection.create()
    for p in profiles:
        pc.add(p)

    # Cut depth = the body's real thickness at this face (so a wrong value in
    # the dialog can't leave a skin), never less than the dialog value.
    measured = _measure_body_thickness_mm(face, body) or 0.0
    cut_cm   = _cm(max(measured, pattern["thickness"])) + 0.001
    nbody    = _native(body)

    extrudes = comp.features.extrudeFeatures
    feat     = None
    last_err = None
    for direction in (adsk.fusion.ExtentDirections.NegativeExtentDirection,
                      adsk.fusion.ExtentDirections.PositiveExtentDirection):
        try:
            ei = extrudes.createInput(pc, adsk.fusion.FeatureOperations.CutFeatureOperation)
            ei.setOneSideExtent(
                adsk.fusion.DistanceExtentDefinition.create(
                    adsk.core.ValueInput.createByReal(cut_cm)),
                direction)
            ei.participantBodies = [nbody]
            feat = extrudes.add(ei)
            break
        except Exception as e:
            last_err = e

    if feat is None:
        try:
            sk.deleteMe()
        except Exception:
            pass
        raise RuntimeError(f"extrude-cut failed: {last_err}")

    feat.name        = sketch_name.replace("_Slots", "_Cut")
    sk.isVisible     = False   # the cut shows the result; keep the browser tidy
    return sk, feat


def _group_timeline(design, objs):
    """Wrap everything this run created in one timeline group."""
    try:
        idx = []
        for o in objs:
            try:
                idx.append(o.timelineObject.index)
            except Exception:
                pass
        if len(idx) < 2:
            return
        grp = design.timeline.timelineGroups.add(min(idx), max(idx))
        grp.name = "Hand Bend Relief"
    except Exception:
        _log(f"timeline group skipped: {traceback.format_exc()}")


# ---------------------------------------------------------------------------
# Read inputs
# ---------------------------------------------------------------------------

def _read_pattern(inputs, line_len):
    thickness  = _read_mm(inputs, "thickness",   1.6)
    bend_angle = _read_deg(inputs, "bend_angle", 90.0)
    slot_len   = _read_mm(inputs, "slot_length", 0.0)
    tab_rem    = _read_mm(inputs, "tab_width",   0.0)
    slot_depth = _read_mm(inputs, "slot_depth",  0.0)
    gap        = _read_mm(inputs, "gap",         0.0)
    if tab_rem <= 0:
        tab_rem = bm.auto_tab(thickness)
    if gap <= 0:
        gap = bm.auto_gap(thickness)

    ns_inp    = inputs.itemById("num_slots")
    num_slots = max(0, int(ns_inp.value)) if ns_inp else 0

    style_inp = inputs.itemById("slot_style")
    profile   = "square"
    if style_inp:
        for i in range(style_inp.listItems.count):
            item = style_inp.listItems.item(i)
            if item.isSelected:
                profile = item.name.lower()
                break

    sd = slot_depth if slot_depth > 0 else bm.auto_slot_depth(thickness, bend_angle)

    wave_overhang = False
    if profile == "wave":
        hd_mm  = max(sd, thickness)
        kerf   = gap
        S2     = math.sqrt(2.0)
        raw      = tab_rem
        perp_gap = max(raw, 0.1)
        tab_rem  = (perp_gap + kerf) * S2 - 2.0 * hd_mm
        MIN_TAB_R = 1.5
        if tab_rem < MIN_TAB_R:
            tab_rem  = MIN_TAB_R
            perp_gap = (tab_rem + 2.0 * hd_mm) / S2 - kerf
        slot_len   = (slot_len if slot_len > 0 else 20.0) + 2.0 * hd_mm
        slot_depth = hd_mm
        wave_overhang = True

    pat = bm.calc_pattern(
        line_length          = line_len,
        thickness            = thickness,
        bend_angle_deg       = bend_angle,
        slot_length          = slot_len   if slot_len > 0 else None,
        tab_remaining        = tab_rem    if tab_rem  > 0 else None,
        slot_depth           = slot_depth if slot_depth > 0 else None,
        num_slots            = num_slots,
        profile              = profile,
        half_period_overhang = wave_overhang,
    )
    if profile == "wave":
        hd_pat          = pat["slot_depth"]
        tab_r           = pat["tab_remaining"]
        kerf_pat        = gap
        S2_             = math.sqrt(2.0)
        pat["wave_tab_thickness"] = (tab_r + 2.0*hd_pat) / S2_ - kerf_pat
        pat["wave_min_tab"]       = (1.5  + 2.0*hd_pat) / S2_ - kerf_pat
    pat["gap"] = gap
    return pat




# ---------------------------------------------------------------------------
# Summary panel
# ---------------------------------------------------------------------------

def _refresh_info(ci):
    try:
        info = ci.itemById("info_box")
        if not info:
            return
        sel = ci.itemById("sel_line")
        if not sel or sel.selectionCount == 0:
            info.text = "Select one or more bend lines above."
            return

        entity   = sel.selection(0).entity
        line_len = _line_length_mm(_native(entity))

        others = []
        for i in range(1, sel.selectionCount):
            try:
                others.append(_line_length_mm(_native(sel.selection(i).entity)))
            except Exception:
                pass

        p   = _read_pattern(ci, line_len)
        pct = p["material_removed_pct"]
        ease = "Easy ++" if pct > 75 else ("Good +" if pct > 55 else ("Medium" if pct > 40 else "Firm"))

        rows = [
            "=== Hand Bend Relief v" + bm.VERSION + " ===",
            "",
            "Lines sel:    " + str(sel.selectionCount),
            "Line length:  " + f"{p['line_length']:.1f} mm" + ("  (line 1)" if others else ""),
            "Thickness:    " + f"{p['thickness']:.2f} mm",
            "Bend angle:   " + f"{p['bend_angle_deg']:.0f} deg",
            "",
            "Profile:      " + p['profile'],
            "Slots:        " + str(p['num_slots']),
            "Slot length:  " + f"{p['slot_length']:.2f} mm",
            ("Tab thickness:" + f" {p['wave_tab_thickness']:.2f} mm  (face-to-face)"
             if p['profile'] == 'wave' else
             "Tab width:    " + f"{p['tab_remaining']:.2f} mm"),
        ]
        if p['profile'] == 'wave':
            rows.append("Min allowed:  " + f" {p['wave_min_tab']:.2f} mm")
            rows.append("Gap:          " + f"{p['gap']:.2f} mm")
        rows += [
            "Slot depth:   " + f"{p['slot_depth']:.2f} mm ea side",
            "",
            "Mat. removed: " + f"{min(pct,99):.0f}%  ({ease})" + ("  (wave: approx)" if p['profile']=='wave' else ""),
            "Cut area:     " + f"{p['num_slots'] * p['slot_length'] * p['total_slot_height']:.1f} mm^2",
        ]
        if others:
            rows += ["", "Other lines:  " + ", ".join(f"{x:.1f}" for x in others) + " mm",
                     "              (each gets its own slot layout)"]
        info.text = "\n".join(rows)
    except Exception as ex:
        try:
            ci.itemById("info_box").text = "Error: " + str(ex)
        except Exception:
            pass



# ---------------------------------------------------------------------------
# Preview
# ---------------------------------------------------------------------------

def _delete_preview_sketches(root):
    """Safety net: remove any HandBendRelief_Preview_* sketches."""
    for comp in [root] + [o.component for o in root.allOccurrences]:
        try:
            for sk in [s for s in comp.sketches if s.name.startswith("HandBendRelief_Preview")]:
                try:
                    sk.deleteMe()
                except Exception:
                    pass
        except Exception:
            pass


def _draw_preview_sketches(root, ci, sel):
    """
    Draw slot outlines (no cut) for every selected line. Only called from
    executePreview: Fusion rolls these back before the next preview/execute.
    """
    if sel.selectionCount == 0:
        return
    for i in range(sel.selectionCount):
        try:
            r = _resolve(sel.selection(i).entity)
            if r["length"] < 2.0:
                continue
            pattern = _read_pattern(ci, r["length"])
            face, _, _ = _find_face(r, root)
            if face:
                _make_slot_sketch(root, r, face, pattern, f"HandBendRelief_Preview_{i}")
        except Exception:
            continue


# ---------------------------------------------------------------------------
# Handlers
# ---------------------------------------------------------------------------

class _Execute(adsk.core.CommandEventHandler):
    def __init__(self): super().__init__()
    def notify(self, args):
        app = adsk.core.Application.get()
        ui  = app.userInterface
        try:
            ci     = args.command.commandInputs
            design = adsk.fusion.Design.cast(app.activeProduct)
            if not design:
                ui.messageBox("No active design.")
                return
            root = design.rootComponent

            sel_inp = ci.itemById("sel_line")
            if not sel_inp or sel_inp.selectionCount == 0:
                ui.messageBox("No lines selected.")
                return
            n = sel_inp.selectionCount

            # Snapshot every line in world space BEFORE touching the model.
            lines = []
            for i in range(n):
                try:
                    lines.append((_resolve(sel_inp.selection(i).entity), None))
                except Exception as e:
                    lines.append((None, str(e)))
                    _log(f"  Line {i+1}: resolve failed: {e}")

            _delete_preview_sketches(root)
            _save_settings(ci)

            errors, created, done = [], [], 0

            for i, (r, why) in enumerate(lines):
                tag = f"Line {i+1}"
                if r is None:
                    errors.append(f"{tag}: {why}")
                    continue
                if r["length"] < 2.0:
                    errors.append(f"{tag}: too short ({r['length']:.1f} mm)")
                    continue
                pattern = _read_pattern(ci, r["length"])

                # Look the face up NOW -- earlier cuts change the topology
                face, body, info = _find_face(r, root)
                if not face:
                    errors.append(f"{tag}: {_no_face_reason(info)}")
                    continue

                suffix = f"_{i+1}" if n > 1 else ""
                try:
                    sk, feat = _build(root, r, pattern, face, body, f"HandBendRelief_Slots{suffix}")
                    created += [sk, feat]
                    done += 1
                except Exception as e:
                    errors.append(f"{tag}: {e}")
                    _log(f"  build failed: {traceback.format_exc()}")

            if done:
                _group_timeline(design, created)

            if errors:
                head = (f"Cut {done} of {n} line(s). Problems:" if done
                        else "No relief cuts were made:")
                ui.messageBox(f"{head}\n\n" + "\n\n".join(errors) +
                              f"\n\n(v{bm.VERSION})", "HandBendRelief")

        except Exception:
            _log(f"_Execute unhandled: {traceback.format_exc()}")
            ui.messageBox("Hand Bend Relief error:\n\n" + traceback.format_exc())


class _ExecutePreview(adsk.core.CommandEventHandler):
    def __init__(self): super().__init__()
    def notify(self, args):
        ci = args.command.commandInputs
        _refresh_info(ci)
        try:
            design = adsk.fusion.Design.cast(adsk.core.Application.get().activeProduct)
            sel    = ci.itemById("sel_line")
            if design and sel and sel.selectionCount > 0:
                _draw_preview_sketches(design.rootComponent, ci, sel)
        except Exception:
            pass


class _InputChanged(adsk.core.InputChangedEventHandler):
    """Dialog updates only -- model changes belong in executePreview."""
    def __init__(self): super().__init__()
    def notify(self, args):
        global _thickness_user_set
        ci = args.command.commandInputs
        try:
            changed = args.input.id
        except Exception:
            changed = ""
        if changed == "thickness":
            _thickness_user_set = True
        elif changed == "sel_line" and not _thickness_user_set:
            _autofill_thickness(ci)
        _refresh_info(ci)


def _autofill_thickness(ci):
    """Fill Sheet Thickness from the body under the first selected line."""
    try:
        sel = ci.itemById("sel_line")
        th  = ci.itemById("thickness")
        if not sel or not th or sel.selectionCount == 0:
            return
        design = adsk.fusion.Design.cast(adsk.core.Application.get().activeProduct)
        r = _resolve(sel.selection(0).entity)
        face, body, _ = _find_face(r, design.rootComponent)
        if face:
            t = _measure_body_thickness_mm(face, body)
            if t:
                th.value = _cm(t)
                _log(f"  auto thickness = {t} mm")
    except Exception:
        pass


class _Validate(adsk.core.ValidateInputsEventHandler):
    def __init__(self): super().__init__()
    def notify(self, args):
        try:
            sel = args.inputs.itemById("sel_line")
            if not sel or sel.selectionCount == 0:
                args.areInputsValid = False
                return
            args.areInputsValid = True
        except Exception:
            args.areInputsValid = True  # never block OK on a validator crash


class _Destroy(adsk.core.CommandEventHandler):
    def __init__(self): super().__init__()
    def notify(self, args):
        try:
            design = adsk.fusion.Design.cast(adsk.core.Application.get().activeProduct)
            if design:
                _delete_preview_sketches(design.rootComponent)
        except Exception:
            pass
        _handlers.clear()


class CommandCreatedHandler(adsk.core.CommandCreatedEventHandler):
    def __init__(self): super().__init__()

    def notify(self, args):
        global _thickness_user_set
        _thickness_user_set = False
        try:
            cfg    = _load_settings()
            cmd    = args.command
            inputs = cmd.commandInputs
            cmd.isExecutedWhenPreEmpted = False
            cmd.setDialogInitialSize(390, 760)
            cmd.setDialogMinimumSize(350, 640)

            sel = inputs.addSelectionInput(
                "sel_line", "Bend Lines",
                "Select one or more sketch lines or straight edges "
                "(they can be different lengths)")
            sel.addSelectionFilter("SketchLines")
            sel.addSelectionFilter("LinearEdges")
            sel.setSelectionLimits(1, 0)

            mat = inputs.addGroupCommandInput("grp_mat", "Material & Bend")
            _add_mm(mat.children, "thickness", "Sheet Thickness", cfg["thickness"], 0.3,
                    "Filled in from the body when you pick a line. Type a value to override.")
            _add_deg(mat.children, "bend_angle", "Bend Angle", cfg["bend_angle"],
                     "Used for the automatic slot depth.")

            pat = inputs.addGroupCommandInput("grp_pat", "Slot Pattern")
            pat.isExpanded = True
            _add_mm(pat.children, "slot_length", "Slot Length", cfg["slot_length"], 2.0,
                    "Target slot length. Adjusted slightly so the slots fill the line evenly.")
            _add_mm(pat.children, "tab_width", "Tab Width  (0=auto)", cfg["tab_width"], 0.0,
                    "Material left between slots. Wider = stronger but harder to bend. "
                    "0 = 3 mm or 1 x thickness, whichever is more. "
                    "For Wave: the face-to-face thickness of the strip between cuts.")
            ns = pat.children.addIntegerSpinnerCommandInput(
                "num_slots", "No. of Slots  (0=auto)", 0, 99, 1, int(cfg["num_slots"]))
            ns.tooltip = "0 = fit as many slots as the Slot Length allows."

            sty = inputs.addGroupCommandInput("grp_style", "Slot Profile")
            rg  = sty.children.addRadioButtonGroupCommandInput("slot_style", "Shape")
            for name in _STYLES:
                rg.listItems.add(name, name == cfg["slot_style"], "")

            adv = inputs.addGroupCommandInput("grp_adv", "Advanced  (0=auto)")
            adv.isExpanded = False
            _add_mm(adv.children, "slot_depth", "Slot Depth  (each side)", cfg["slot_depth"], 0.0,
                    "0 = automatic from thickness and bend angle.")
            _add_mm(adv.children, "gap", "Gap  (Wave only)", cfg["gap"], 0.0,
                    "Width of the Wave cut. 0 = 0.5 x thickness. "
                    "Widen it for a laser or waterjet with a wide kerf.")

            inf = inputs.addGroupCommandInput("grp_inf", "Summary")
            inf.isExpanded = True
            inf.children.addTextBoxCommandInput("info_box", "", "Select a bend line above.", 12, True)

            for handler, event in [
                (_Execute(),        cmd.execute),
                (_ExecutePreview(), cmd.executePreview),
                (_InputChanged(),   cmd.inputChanged),
                (_Validate(),       cmd.validateInputs),
                (_Destroy(),        cmd.destroy),
            ]:
                event.add(handler)
                _handlers.append(handler)

            _log("CommandCreated OK")

        except Exception:
            adsk.core.Application.get().userInterface.messageBox(
                "UI error:\n\n" + traceback.format_exc())
