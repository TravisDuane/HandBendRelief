"""lib/bend_math.py -- pattern spacing calculations for Hand Bend Relief"""
import math

VERSION = "0.0.66"

# Absolute minimums -- go below these and the results are unusable
MIN_TAB_MM       = 1.5   # smallest gap between slots (any thinner and it tears)
MIN_SLOT_MM      = 2.0   # smallest slot length worth cutting
MAX_DEPTH_FACTOR = 2.0   # slot depth won't exceed 2x thickness
DEFAULT_TAB_MM   = 3.0   # automatic tab: this or 1x thickness, whichever is more
GAP_FACTOR       = 0.5   # automatic Wave gap (cut width) = 0.5x thickness


def _r(deg): return math.radians(deg)

def auto_slot_depth(thickness, angle_deg):
    # Work out a sensible slot depth for the given bend angle.
    # At 90 degrees this comes out equal to the thickness, which is a good starting point.
    ang = max(5.0, min(175.0, angle_deg))
    return min(thickness * math.tan(_r(ang / 2.0)), thickness * MAX_DEPTH_FACTOR)

def auto_tab(thickness):
    # SendCutSend's hand-bending guide: tabs at least 3 mm and at least 1x thickness.
    return max(DEFAULT_TAB_MM, thickness)

def auto_gap(thickness):
    return thickness * GAP_FACTOR

def outside_setback(thickness, angle_deg):
    # How much to shorten one arm when laying out a flat pattern,
    # so the bent part comes out the right length after bending.
    ang = max(5.0, min(175.0, angle_deg))
    th  = math.tan(_r(ang / 2.0))
    return (thickness / th) if th > 1e-9 else thickness * 10.0


def calc_pattern(
    line_length:    float,
    thickness:      float,
    bend_angle_deg: float = 90.0,
    slot_length:    float = None,
    tab_remaining:  float = None,
    slot_depth:     float = None,
    num_slots:      int   = 0,
    profile:        str   = "square",
    half_period_overhang: bool = False,
) -> dict:
    # Figures out how many slots fit, how long they should be, and where
    # to place them -- all while guaranteeing the tab width the user asked for.
    #
    # Two modes:
    #   - Fixed slot count: user picks how many, we calculate the slot length.
    #   - Auto (num_slots=0): user picks a target slot length, we work out
    #     how many fit and adjust the length slightly so tabs come out exact.
    #
    # half_period_overhang=True (Wave profile): slot centres are placed at the
    # line endpoints and evenly between them, so each end slot extends exactly
    # sl/2 past the edge of the bend line on both sides.

    tr = max(tab_remaining or 3.0, MIN_TAB_MM)
    sd = slot_depth or auto_slot_depth(thickness, bend_angle_deg)
    sd = max(min(sd, thickness * MAX_DEPTH_FACTOR), 0.5)

    if half_period_overhang:
        # Wave layout: centres at 0, P, 2P, ..., line_length
        # where P = line_length / (n-1).  Choose n so P ≈ sl + tr.
        sl_target = max(slot_length or 20.0, MIN_SLOT_MM)
        P_target  = sl_target + tr

        if num_slots and num_slots > 0:
            n = max(2, num_slots)
        elif line_length < sl_target:
            n = 1  # line shorter than one slot -- place a single centred slot
        else:
            n = max(2, round(line_length / P_target) + 1)

        if n == 1:
            sl = min(sl_target, line_length)
            centres = [line_length / 2.0]
        else:
            P  = line_length / (n - 1)
            sl = P - tr
            if sl < MIN_SLOT_MM:
                n  = max(2, n - 1)
                P  = line_length / (n - 1)
                sl = max(P - tr, MIN_SLOT_MM)
            centres = [i * P for i in range(n)]

    else:
        if num_slots and num_slots > 0:
            # User fixed the slot count -- calculate length to fit
            n  = num_slots
            sl = (line_length - (n + 1) * tr) / n
            if sl < MIN_SLOT_MM:
                # Too many slots requested, reduce until they fit
                while n > 1 and sl < MIN_SLOT_MM:
                    n -= 1
                    sl = (line_length - (n + 1) * tr) / n
                sl = max(sl, MIN_SLOT_MM)
                tr = (line_length - n * sl) / (n + 1)
        else:
            # Auto mode -- fit as many slots as we can at roughly the requested length
            sl_target = max(slot_length or 20.0, MIN_SLOT_MM)
            n = max(1, round((line_length - tr) / (sl_target + tr)))
            # Recalculate exact length so tab width comes out exact
            sl = (line_length - (n + 1) * tr) / n
            if sl < MIN_SLOT_MM:
                n  = max(1, n - 1)
                sl = (line_length - (n + 1) * tr) / n
                if sl < MIN_SLOT_MM:
                    sl = MIN_SLOT_MM
                    tr = (line_length - n * sl) / (n + 1)

        # Place slot centres evenly -- one full tab margin at each end
        centres = [tr + i*(tr + sl) + sl/2.0 for i in range(n)]

    removed_pct = (n * sl) / line_length * 100.0
    sb          = outside_setback(thickness, bend_angle_deg)

    return {
        "line_length":          line_length,
        "thickness":            thickness,
        "bend_angle_deg":       bend_angle_deg,
        "slot_length":          sl,
        "tab_remaining":        tr,
        "slot_depth":           sd,
        "num_slots":            n,
        "profile":              profile,
        "slot_centres":         centres,
        "material_removed_pct": removed_pct,
        "setback_mm":           sb,
        "total_slot_height":    sd * 2,
    }


