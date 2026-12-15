//! Slot pattern maths, ported from the Fusion 360 add-in's `lib/bend_math.py` (v0.0.63) and its
//! `_read_pattern`. Every length is in millimetres, every angle in degrees.

use std::f64::consts::SQRT_2;

/// Smallest tab left between slots; any thinner and it tears.
pub const MIN_TAB_MM: f64 = 1.5;
/// Smallest slot worth cutting.
pub const MIN_SLOT_MM: f64 = 2.0;
/// Slot depth (each side) never exceeds this many thicknesses.
pub const MAX_DEPTH_FACTOR: f64 = 2.0;
/// Default tab: the larger of this and one sheet thickness (SendCutSend's hand-bending guide).
pub const DEFAULT_TAB_MM: f64 = 3.0;
/// Default Wave gap (slot width) as a fraction of the thickness.
pub const DEFAULT_GAP_FACTOR: f64 = 0.5;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Profile {
    Square,
    Rounded,
    Diamond,
    Wave,
}

impl Profile {
    pub fn parse(s: &str) -> Option<Profile> {
        match s.to_ascii_lowercase().as_str() {
            "square" => Some(Profile::Square),
            "rounded" => Some(Profile::Rounded),
            "diamond" => Some(Profile::Diamond),
            "wave" => Some(Profile::Wave),
            _ => None,
        }
    }
}

/// What the dialog asks for. A zero means "automatic" for thickness, tab, depth, gap and count.
#[derive(Clone, Debug)]
pub struct Inputs {
    pub profile: Profile,
    pub thickness: f64,
    pub bend_angle: f64,
    pub slot_length: f64,
    pub tab_width: f64,
    pub num_slots: i64,
    pub slot_depth: f64,
    pub gap: f64,
}

/// The slots for one bend line.
#[allow(dead_code)]
#[derive(Clone, Debug)]
pub struct Pattern {
    pub profile: Profile,
    pub thickness: f64,
    /// Length of each slot along the line (for Wave, the whole S, ends included).
    pub slot_length: f64,
    /// Material left between slots, along the line.
    pub tab_remaining: f64,
    /// Depth of each slot either side of the line.
    pub slot_depth: f64,
    /// Wave only: the width of the cut (kerf).
    pub gap: f64,
    pub num_slots: usize,
    /// Slot centres, measured along the line from its start.
    pub centres: Vec<f64>,
    pub material_removed_pct: f64,
    /// Wave only: the face-to-face thickness of each tab between two slots.
    pub wave_tab_thickness: f64,
    /// Wave only: the smallest tab thickness allowed.
    pub wave_min_tab: f64,
}

pub fn auto_slot_depth(thickness: f64, angle_deg: f64) -> f64 {
    let ang = angle_deg.clamp(5.0, 175.0);
    (thickness * (ang / 2.0).to_radians().tan()).min(thickness * MAX_DEPTH_FACTOR)
}

pub fn auto_tab(thickness: f64) -> f64 {
    DEFAULT_TAB_MM.max(thickness)
}

pub fn auto_gap(thickness: f64) -> f64 {
    thickness * DEFAULT_GAP_FACTOR
}

/// `bend_math.calc_pattern`.
#[allow(clippy::too_many_arguments)]
fn calc_pattern(
    line_length: f64,
    thickness: f64,
    bend_angle: f64,
    slot_length: Option<f64>,
    tab_remaining: Option<f64>,
    slot_depth: Option<f64>,
    num_slots: i64,
    half_period_overhang: bool,
) -> (f64, f64, f64, usize, Vec<f64>) {
    let mut tr = tab_remaining.unwrap_or(DEFAULT_TAB_MM).max(MIN_TAB_MM);
    let sd = slot_depth.unwrap_or_else(|| auto_slot_depth(thickness, bend_angle));
    let sd = sd.min(thickness * MAX_DEPTH_FACTOR).max(0.5);

    let n: usize;
    let sl: f64;
    let centres: Vec<f64>;

    if half_period_overhang {
        let sl_target = slot_length.unwrap_or(20.0).max(MIN_SLOT_MM);
        let p_target = sl_target + tr;
        let mut count = if num_slots > 0 {
            (num_slots as usize).max(2)
        } else if line_length < sl_target {
            1
        } else {
            ((line_length / p_target).round() as usize + 1).max(2)
        };
        if count == 1 {
            sl = sl_target.min(line_length);
            centres = vec![line_length / 2.0];
        } else {
            let mut p = line_length / (count - 1) as f64;
            let mut s = p - tr;
            if s < MIN_SLOT_MM {
                count = (count - 1).max(2);
                p = line_length / (count - 1) as f64;
                s = (p - tr).max(MIN_SLOT_MM);
            }
            sl = s;
            centres = (0..count).map(|i| i as f64 * p).collect();
        }
        n = count;
    } else {
        let mut count: i64;
        let mut s: f64;
        if num_slots > 0 {
            count = num_slots;
            s = (line_length - (count + 1) as f64 * tr) / count as f64;
            if s < MIN_SLOT_MM {
                while count > 1 && s < MIN_SLOT_MM {
                    count -= 1;
                    s = (line_length - (count + 1) as f64 * tr) / count as f64;
                }
                s = s.max(MIN_SLOT_MM);
                tr = (line_length - count as f64 * s) / (count + 1) as f64;
            }
        } else {
            let sl_target = slot_length.unwrap_or(20.0).max(MIN_SLOT_MM);
            count = (((line_length - tr) / (sl_target + tr)).round() as i64).max(1);
            s = (line_length - (count + 1) as f64 * tr) / count as f64;
            if s < MIN_SLOT_MM {
                count = (count - 1).max(1);
                s = (line_length - (count + 1) as f64 * tr) / count as f64;
                if s < MIN_SLOT_MM {
                    s = MIN_SLOT_MM;
                    tr = (line_length - count as f64 * s) / (count + 1) as f64;
                }
            }
        }
        n = count as usize;
        sl = s;
        centres = (0..n).map(|i| tr + i as f64 * (tr + sl) + sl / 2.0).collect();
    }
    (sl, tr, sd, n, centres)
}

/// The dialog's values for one line (`command._read_pattern`), with the Gap and tab defaults the
/// SendCutSend review asked for.
pub fn pattern(inp: &Inputs, line_length: f64, thickness: f64) -> Pattern {
    let tab_in = if inp.tab_width > 0.0 { inp.tab_width } else { auto_tab(thickness) };
    let gap = if inp.gap > 0.0 { inp.gap } else { auto_gap(thickness) };
    let sd_in = if inp.slot_depth > 0.0 { inp.slot_depth } else { auto_slot_depth(thickness, inp.bend_angle) };
    let slot_in = if inp.slot_length > 0.0 { inp.slot_length } else { 20.0 };

    let (slot_length, tab, depth, overhang) = if inp.profile == Profile::Wave {
        // For Wave, the tab is the face-to-face thickness of the strip between two slots.
        let hd = sd_in.max(thickness);
        let mut perp_gap = tab_in.max(0.1);
        let mut tab_rem = (perp_gap + gap) * SQRT_2 - 2.0 * hd;
        if tab_rem < MIN_TAB_MM {
            tab_rem = MIN_TAB_MM;
            perp_gap = (tab_rem + 2.0 * hd) / SQRT_2 - gap;
        }
        let _ = perp_gap;
        (slot_in + 2.0 * hd, tab_rem, hd, true)
    } else {
        (slot_in, tab_in, sd_in, false)
    };

    let (sl, tr, sd, n, centres) =
        calc_pattern(line_length, thickness, inp.bend_angle, Some(slot_length), Some(tab), Some(depth), inp.num_slots, overhang);
    let removed = if line_length > 0.0 { n as f64 * sl / line_length * 100.0 } else { 0.0 };
    let (wave_tab_thickness, wave_min_tab) = if inp.profile == Profile::Wave {
        ((tr + 2.0 * sd) / SQRT_2 - gap, (MIN_TAB_MM + 2.0 * sd) / SQRT_2 - gap)
    } else {
        (0.0, 0.0)
    };
    Pattern {
        profile: inp.profile,
        thickness,
        slot_length: sl,
        tab_remaining: tr,
        slot_depth: sd,
        gap,
        num_slots: n,
        centres,
        material_removed_pct: removed,
        wave_tab_thickness,
        wave_min_tab,
    }
}

/// How easy the bend will be, from the share of the line cut away.
#[allow(dead_code)]
pub fn ease(pct: f64) -> &'static str {
    if pct > 75.0 {
        "easy"
    } else if pct > 55.0 {
        "good"
    } else if pct > 40.0 {
        "medium"
    } else {
        "firm"
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn inputs(profile: Profile) -> Inputs {
        Inputs { profile, thickness: 0.0, bend_angle: 90.0, slot_length: 20.0, tab_width: 0.0, num_slots: 0, slot_depth: 0.0, gap: 0.0 }
    }

    #[test]
    fn square_fits_tabs_exactly() {
        let p = pattern(&inputs(Profile::Square), 300.0, 1.6);
        assert_eq!(p.tab_remaining, 3.0);
        let used = p.num_slots as f64 * p.slot_length + (p.num_slots + 1) as f64 * p.tab_remaining;
        assert!((used - 300.0).abs() < 1e-9);
        assert!((p.slot_depth - 1.6).abs() < 1e-9);
        assert!((p.centres[0] - (3.0 + p.slot_length / 2.0)).abs() < 1e-9);
    }

    #[test]
    fn thick_sheet_gets_thicker_tabs() {
        let p = pattern(&inputs(Profile::Rounded), 300.0, 4.0);
        assert_eq!(p.tab_remaining, 4.0);
    }

    #[test]
    fn wave_runs_end_to_end() {
        let p = pattern(&inputs(Profile::Wave), 300.0, 1.6);
        assert_eq!(p.centres[0], 0.0);
        assert!((p.centres.last().unwrap() - 300.0).abs() < 1e-9);
        assert!((p.gap - 0.8).abs() < 1e-12);
        assert!(p.wave_tab_thickness >= p.wave_min_tab - 1e-9);
    }
}

#[cfg(test)]
mod parity {
    use super::*;
    #[test]
    fn print_cases() {
        let mut out = Vec::new();
        for (name, prof) in [("square", Profile::Square), ("rounded", Profile::Rounded), ("diamond", Profile::Diamond), ("wave", Profile::Wave)] {
            for (l, t) in [(300.0, 1.6), (147.5, 3.0), (60.0, 1.0)] {
                let inp = Inputs { profile: prof, thickness: t, bend_angle: 90.0, slot_length: 20.0, tab_width: 0.0, num_slots: 0, slot_depth: 0.0, gap: 0.0 };
                let p = pattern(&inp, l, t);
                let r = |x: f64| (x * 1e6).round() / 1e6;
                out.push(format!("[\"{name}\", {l}, {t}, {}, {}, {}, {}, {}]", p.num_slots, r(p.slot_length), r(p.tab_remaining), r(p.slot_depth), r(p.gap)));
            }
        }
        println!("PARITY[{}]", out.join(", "));
    }
}
