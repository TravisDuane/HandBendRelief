//! Slot outlines, ported from the Fusion add-in's `_draw_slots` and `_draw_wave`. Coordinates are
//! in the slot sketch: the bend line runs along +X from (0, 0) to (line length, 0), in mm.

use std::f64::consts::SQRT_2;

use crate::pattern::{Pattern, Profile};

pub type P2 = [f64; 2];

/// One SolidCraft sketch command's worth of geometry.
#[derive(Clone, Debug, PartialEq)]
pub enum Draw {
    /// `sketch.line` through the points, closed back to the first when `closed`.
    Polyline { points: Vec<P2>, closed: bool },
    /// `sketch.slot.overall`: a straight slot from end to end, `width` wide.
    Slot { p0: P2, p1: P2, width: f64 },
    /// `sketch.arc.center_point`, from `start` to `end`, clockwise when `clockwise`.
    Arc { center: P2, start: P2, end: P2, clockwise: bool },
}

fn line_intersect(p0: P2, d0: P2, p1: P2, d1: P2) -> P2 {
    let det = d0[0] * (-d1[1]) - (-d1[0]) * d0[1];
    if det.abs() < 1e-12 {
        return [(p0[0] + p1[0]) / 2.0, (p0[1] + p1[1]) / 2.0];
    }
    let rhs = [p1[0] - p0[0], p1[1] - p0[1]];
    let t = (rhs[0] * (-d1[1]) - (-d1[0]) * rhs[1]) / det;
    [p0[0] + t * d0[0], p0[1] + t * d0[1]]
}

fn off(p: P2, dir: P2, amount: f64) -> P2 {
    [p[0] + amount * dir[0], p[1] + amount * dir[1]]
}

/// Everything to draw for one line's slots.
pub fn slots(p: &Pattern) -> Vec<Draw> {
    let hl = p.slot_length / 2.0;
    let hd = p.slot_depth;
    if p.profile == Profile::Wave {
        return wave(p);
    }
    let mut out = Vec::with_capacity(p.centres.len());
    for &c in &p.centres {
        let pt = |along: f64, perp: f64| [c + along, perp];
        let rect = || Draw::Polyline { points: vec![pt(-hl, hd), pt(hl, hd), pt(hl, -hd), pt(-hl, -hd)], closed: true };
        out.push(match p.profile {
            Profile::Square => rect(),
            // A slot no longer than it is deep is a square, as in the Fusion add-in.
            Profile::Rounded if hd >= hl - 1e-6 => rect(),
            Profile::Rounded => Draw::Slot { p0: pt(-hl, 0.0), p1: pt(hl, 0.0), width: 2.0 * hd },
            Profile::Diamond => Draw::Polyline { points: vec![pt(-hl, 0.0), pt(0.0, hd), pt(hl, 0.0), pt(0.0, -hd)], closed: true },
            Profile::Wave => unreachable!(),
        });
    }
    out
}

/// The Wave profile: an S-shaped cut, `gap` wide, its two ends turned up (or down, alternately)
/// at 45 degrees, with round ends.
fn wave(p: &Pattern) -> Vec<Draw> {
    let hk = p.gap / 2.0;
    let hd = p.slot_depth.max(p.thickness);
    let hl = p.slot_length / 2.0;
    let flat_hl = (hl - hd).max(2.0);
    let mut out = Vec::with_capacity(p.centres.len() * 4);
    for (i, &c) in p.centres.iter().enumerate() {
        let x0 = c - flat_hl;
        let x1 = c + flat_hl;
        let s = if i % 2 == 0 { 1.0 } else { -1.0 };
        let cl0 = [x0 - hd, s * hd];
        let cl1 = [x0, 0.0];
        let cl2 = [x1, 0.0];
        let cl3 = [x1 + hd, s * hd];
        let d_ll = [1.0 / SQRT_2, -s / SQRT_2];
        let d_rl = [1.0 / SQRT_2, s / SQRT_2];
        let pl_ll = [s / SQRT_2, 1.0 / SQRT_2];
        let pl_fl = [0.0, 1.0];
        let pl_rl = [-s / SQRT_2, 1.0 / SQRT_2];
        let flat = [1.0, 0.0];
        let otl = off(cl0, pl_ll, hk);
        let itl = off(cl0, pl_ll, -hk);
        let otr = off(cl3, pl_rl, hk);
        let itr = off(cl3, pl_rl, -hk);
        let obl = line_intersect(off(cl0, pl_ll, hk), d_ll, off(cl1, pl_fl, hk), flat);
        let ibl = line_intersect(off(cl0, pl_ll, -hk), d_ll, off(cl1, pl_fl, -hk), flat);
        let obr = line_intersect(off(cl1, pl_fl, hk), flat, off(cl2, pl_rl, hk), d_rl);
        let ibr = line_intersect(off(cl1, pl_fl, -hk), flat, off(cl2, pl_rl, -hk), d_rl);
        out.push(Draw::Polyline { points: vec![otl, obl, obr, otr], closed: false });
        // Fusion: arc about CL3 from OTR sweeping -180 degrees, to ITR.
        out.push(Draw::Arc { center: cl3, start: otr, end: itr, clockwise: true });
        out.push(Draw::Polyline { points: vec![itr, ibr, ibl, itl], closed: false });
        // Fusion: arc about CL0 from OTL sweeping +180 degrees, to ITL.
        out.push(Draw::Arc { center: cl0, start: otl, end: itl, clockwise: false });
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::pattern::{Inputs, pattern};

    #[test]
    fn wave_outline_closes() {
        let inp = Inputs { profile: Profile::Wave, thickness: 0.0, bend_angle: 90.0, slot_length: 20.0, tab_width: 0.0, num_slots: 0, slot_depth: 0.0, gap: 0.0 };
        let p = pattern(&inp, 200.0, 1.6);
        let d = slots(&p);
        assert_eq!(d.len(), p.num_slots * 4);
        // Each piece starts where the one before it ends.
        for slot in d.chunks(4) {
            let ends: Vec<(P2, P2)> = slot
                .iter()
                .map(|x| match x {
                    Draw::Polyline { points, .. } => (points[0], *points.last().unwrap()),
                    Draw::Arc { start, end, .. } => (*start, *end),
                    _ => unreachable!(),
                })
                .collect();
            assert_eq!(ends[0].1, ends[1].0);
            assert_eq!(ends[1].1, ends[2].0);
            assert_eq!(ends[2].1, ends[3].1);
            assert_eq!(ends[3].0, ends[0].0);
        }
    }
}
