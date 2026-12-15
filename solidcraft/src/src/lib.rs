//! HandBendRelief for SolidCraft: cuts hand-bend relief slots along sketched bend lines.
//! Same tool as the Fusion add-in in ../../fusion: same slot maths, defaults and shapes.

wit_bindgen::generate!({ path: "wit", world: "command-plugin" });

mod pattern;
mod shapes;

use craft::plugin::types::{FieldFailure, PluginError};
use craft::plugin::commands;
use pattern::{Inputs, Pattern, Profile};
use serde_json::{Value, json};
use shapes::Draw;

pub const VERSION: &str = "0.0.66";

/// SolidCraft's default per-run budget of host calls; we stay under it.
const HOST_CALL_BUDGET: usize = 250;
/// Where along a bend line to look for the sheet under it.
const SAMPLE_AT: [f64; 5] = [0.5, 0.3, 0.7, 0.1, 0.9];

type V3 = [f64; 3];

fn sub(a: V3, b: V3) -> V3 {
    [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
}
fn add(a: V3, b: V3) -> V3 {
    [a[0] + b[0], a[1] + b[1], a[2] + b[2]]
}
fn mul(a: V3, k: f64) -> V3 {
    [a[0] * k, a[1] * k, a[2] * k]
}
fn dot(a: V3, b: V3) -> f64 {
    a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
}
fn cross(a: V3, b: V3) -> V3 {
    [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
}
fn len(a: V3) -> f64 {
    dot(a, a).sqrt()
}
fn unit(a: V3) -> Option<V3> {
    let l = len(a);
    (l > 1e-12).then(|| mul(a, 1.0 / l))
}
fn v3(v: &Value) -> Option<V3> {
    let a = v.as_array()?;
    Some([a.first()?.as_f64()?, a.get(1)?.as_f64()?, a.get(2)?.as_f64()?])
}

fn invalid(field: &str, reason: impl ToString) -> PluginError {
    PluginError::InvalidInput(FieldFailure { field: field.into(), reason: reason.to_string() })
}

/// Runs a SolidCraft command and counts the call.
struct Host {
    calls: usize,
}

impl Host {
    fn run(&mut self, command: &str, args: Value) -> Result<Value, PluginError> {
        self.calls += 1;
        let reply = commands::run(command, &args.to_string())?;
        serde_json::from_str(&reply).map_err(|e| PluginError::Trap(format!("{command} replied with bad JSON: {e}")))
    }
}

// ---------------------------------------------------------------------------------------------
// Inputs
// ---------------------------------------------------------------------------------------------

fn num(params: &Value, key: &str, default: f64) -> f64 {
    params.get(key).and_then(Value::as_f64).filter(|x| x.is_finite()).unwrap_or(default)
}

fn read_inputs(params: &Value) -> Result<Inputs, PluginError> {
    let profile_name = params.get("profile").and_then(Value::as_str).unwrap_or("rounded");
    let profile = Profile::parse(profile_name).ok_or_else(|| invalid("profile", format!("unknown slot shape `{profile_name}`")))?;
    Ok(Inputs {
        profile,
        thickness: num(params, "thickness", 0.0).max(0.0),
        bend_angle: num(params, "bend_angle", 90.0).clamp(5.0, 175.0),
        slot_length: num(params, "slot_length", 20.0).max(0.0),
        tab_width: num(params, "tab_width", 0.0).max(0.0),
        num_slots: params.get("num_slots").and_then(Value::as_i64).unwrap_or(0).max(0),
        slot_depth: num(params, "slot_depth", 0.0).max(0.0),
        gap: num(params, "gap", 0.0).max(0.0),
    })
}

// ---------------------------------------------------------------------------------------------
// Bend lines and the sheet under them
// ---------------------------------------------------------------------------------------------

/// A picked bend line, in world coordinates.
struct BendLine {
    start: V3,
    end: V3,
    /// The normal of the sketch the line is in.
    normal: V3,
}

impl BendLine {
    fn length(&self) -> f64 {
        len(sub(self.end, self.start))
    }
    fn mid(&self) -> V3 {
        mul(add(self.start, self.end), 0.5)
    }
}

/// Reads the picked sketch lines. Each pick is `{"type": "external_sketch_curve", "sketch": id,
/// "id": "c1"}`.
fn read_lines(host: &mut Host, params: &Value) -> Result<Vec<BendLine>, PluginError> {
    let picks = params.get("lines").and_then(Value::as_array).cloned().unwrap_or_default();
    if picks.is_empty() {
        return Err(invalid("lines", "pick one or more straight sketch lines to bend along"));
    }
    let mut sketches: Vec<(Value, Value)> = Vec::new();
    let mut out = Vec::new();
    for (i, pick) in picks.iter().enumerate() {
        let tag = format!("Line {}", i + 1);
        let sketch = pick.get("sketch").cloned().filter(|s| !s.is_null());
        let curve = pick.get("id").and_then(Value::as_str);
        let (Some(sketch), Some(curve)) = (sketch, curve) else {
            return Err(invalid("lines", format!("{tag}: that isn't a sketch line; pick a straight line in a sketch")));
        };
        let inspected = match sketches.iter().find(|(id, _)| *id == sketch) {
            Some((_, s)) => s.clone(),
            None => {
                let s = host.run("sketch.inspect", json!({ "sketch": sketch }))?;
                sketches.push((sketch.clone(), s.clone()));
                s
            }
        };
        let curves = inspected["curves"].as_array().cloned().unwrap_or_default();
        let Some(c) = curves.iter().find(|c| c["id"].as_str() == Some(curve)) else {
            return Err(invalid("lines", format!("{tag}: curve {curve} is no longer in its sketch; pick it again")));
        };
        if c["type"].as_str() != Some("line") {
            return Err(invalid("lines", format!("{tag} is not a straight line (it's a {}); pick straight lines only", c["type"].as_str().unwrap_or("curve"))));
        }
        let points = inspected["points"].as_array().cloned().unwrap_or_default();
        let world = |id: &Value| points.iter().find(|p| p["id"] == *id).and_then(|p| v3(&p["world"]));
        let (Some(start), Some(end)) = (world(&c["start"]), world(&c["end"])) else {
            return Err(invalid("lines", format!("{tag}: could not read where the line's ends are")));
        };
        let wp = &inspected["world_plane"];
        let normal = match (v3(&wp["x_dir"]), v3(&wp["y_dir"])) {
            (Some(x), Some(y)) => unit(cross(x, y)),
            _ => None,
        }
        .ok_or_else(|| invalid("lines", format!("{tag}: could not read the sketch's plane")))?;
        let line = BendLine { start, end, normal };
        if line.length() < 2.0 {
            return Err(invalid("lines", format!("{tag} is too short ({:.1} mm)", line.length())));
        }
        out.push(line);
    }
    Ok(out)
}

/// The flat sheet face a bend line lies over.
struct Sheet {
    body: String,
    /// The line's start and end dropped onto the face.
    start: V3,
    end: V3,
    /// The face's outward normal.
    normal: V3,
    /// The body's thickness under the line, when it could be measured.
    thickness: Option<f64>,
}

/// A flat face of a body parallel to the bend lines: its plane's offset along the line's sketch
/// normal, and its outward normal.
#[derive(Clone, Copy)]
struct Plane {
    offset: f64,
    out: V3,
}

/// A body near the lines: its name, its bounding box and its flat faces parallel to the lines.
struct BodyInfo {
    name: String,
    min: V3,
    max: V3,
    /// Filled the first time a line needs it, for that line's sketch normal.
    planes: Option<(V3, Vec<Plane>)>,
}

/// Every body whose box comes within reach of a line.
fn bodies_near(host: &mut Host, lines: &[BendLine]) -> Result<Vec<BodyInfo>, PluginError> {
    let margin = 500.0;
    let mut lo = [f64::MAX; 3];
    let mut hi = [f64::MIN; 3];
    for l in lines {
        for p in [l.start, l.end] {
            for k in 0..3 {
                lo[k] = lo[k].min(p[k] - margin);
                hi[k] = hi[k].max(p[k] + margin);
            }
        }
    }
    let r = host.run("inspect.measure", json!({}))?;
    let mut out = Vec::new();
    for b in r["bodies"].as_array().into_iter().flatten() {
        let (Some(name), Some(min), Some(max)) = (b["name"].as_str(), v3(&b["bbox"]["min"]), v3(&b["bbox"]["max"])) else { continue };
        if (0..3).all(|k| max[k] >= lo[k] && min[k] <= hi[k]) {
            out.push(BodyInfo { name: name.to_string(), min, max, planes: None });
        }
    }
    Ok(out)
}

/// The body's flat faces parallel to `normal` (`model.faces` gives a flat face's outward normal).
fn body_planes(host: &mut Host, body: &str, normal: V3) -> Result<Vec<Plane>, PluginError> {
    let r = host.run("model.faces", json!({ "body": body }))?;
    let mut out: Vec<Plane> = Vec::new();
    for f in r["faces"].as_array().into_iter().flatten() {
        let (Some(n), Some(c)) = (v3(&f["plane_normal"]).and_then(unit), v3(&f["centroid"])) else { continue };
        if dot(n, normal).abs() < 0.999 {
            continue;
        }
        let offset = dot(c, normal);
        if !out.iter().any(|p| (p.offset - offset).abs() < 1e-4 && dot(p.out, n) > 0.0) {
            out.push(Plane { offset, out: n });
        }
    }
    Ok(out)
}

fn in_box(p: V3, min: V3, max: V3) -> bool {
    let tol = 0.05;
    (0..3).all(|k| p[k] >= min[k] - tol && p[k] <= max[k] + tol)
}

/// Finds the flat face under (or at) the line: the line is dropped straight onto each face
/// parallel to its sketch whose body it lands inside, and the nearest face wins, preferring a
/// face the line is on or above (facing it). Then the body's thickness there is the distance to
/// the nearest parallel face behind it that faces the other way.
fn find_sheet(host: &mut Host, line: &BendLine, bodies: &mut [BodyInfo]) -> Result<Option<Sheet>, PluginError> {
    let n0 = line.normal;
    let hm = dot(line.mid(), n0);
    let samples: Vec<V3> = SAMPLE_AT.iter().map(|f| add(line.start, mul(sub(line.end, line.start), *f))).collect();
    // (score, body index, plane)
    let mut best: Option<(f64, usize, Plane)> = None;
    for (bi, body) in bodies.iter_mut().enumerate() {
        let lands = |d: f64| samples.iter().any(|s| in_box(add(*s, mul(n0, d - dot(*s, n0))), body.min, body.max));
        let fresh = !matches!(&body.planes, Some((n, _)) if dot(*n, n0) > 0.999);
        if fresh {
            let planes = body_planes(host, &body.name, n0)?;
            body.planes = Some((n0, planes));
        }
        let planes = body.planes.as_ref().unwrap().1.clone();
        for p in planes {
            if !lands(p.offset) {
                continue;
            }
            let dist = hm - p.offset; // along n0, from the face to the line
            let above = dist * dot(p.out, n0) >= -0.01;
            let score = dist.abs() + if above { 0.0 } else { 1e6 };
            if best.is_none_or(|b| score < b.0) {
                best = Some((score, bi, p));
            }
        }
    }
    let Some((_, bi, face)) = best else { return Ok(None) };
    let drop = |p: V3| add(p, mul(n0, face.offset - dot(p, n0)));
    let sign = dot(face.out, n0).signum();
    let planes = &bodies[bi].planes.as_ref().unwrap().1;
    let thickness = planes
        .iter()
        .filter(|q| dot(q.out, face.out) < -0.999)
        .map(|q| (face.offset - q.offset) * sign)
        .filter(|t| *t > 0.01 && *t < 100.0)
        .fold(None, |acc: Option<f64>, t| Some(acc.map_or(t, |a| a.min(t))));
    Ok(Some(Sheet { body: bodies[bi].name.clone(), start: drop(line.start), end: drop(line.end), normal: face.out, thickness }))
}

/// Every line with its sheet, or an error naming the first line that has none.
fn resolve(host: &mut Host, lines: &[BendLine]) -> Result<Vec<Sheet>, PluginError> {
    let mut bodies = bodies_near(host, lines)?;
    if bodies.is_empty() {
        return Err(invalid("lines", "there is no solid body near the bend lines"));
    }
    let mut out = Vec::new();
    for (i, line) in lines.iter().enumerate() {
        match find_sheet(host, line, &mut bodies)? {
            Some(s) => out.push(s),
            None => {
                return Err(invalid(
                    "lines",
                    format!(
                        "Line {}: no flat face of a body lies under it. Draw the line in a sketch on, or parallel to, the sheet's face, over the sheet",
                        i + 1
                    ),
                ));
            }
        }
    }
    Ok(out)
}

fn thickness_for(inp: &Inputs, sheet: &Sheet) -> Result<f64, PluginError> {
    if inp.thickness > 0.0 {
        return Ok(inp.thickness);
    }
    sheet.thickness.ok_or_else(|| invalid("thickness", "the sheet's thickness could not be measured here; type it in"))
}

// ---------------------------------------------------------------------------------------------
// Cutting
// ---------------------------------------------------------------------------------------------

fn p2(p: [f64; 2]) -> Value {
    json!([p[0], p[1]])
}

fn draw(host: &mut Host, sketch: u64, d: &Draw) -> Result<(), PluginError> {
    match d {
        Draw::Polyline { points, closed } => {
            let pts: Vec<Value> = points.iter().map(|p| p2(*p)).collect();
            host.run("sketch.line", json!({"sketch": sketch, "points": pts, "closed": closed, "infer": false}))?;
        }
        Draw::Slot { p0, p1, width } => {
            host.run("sketch.slot.overall", json!({"sketch": sketch, "p0": p2(*p0), "p1": p2(*p1), "width": width}))?;
        }
        Draw::Arc { center, start, end, clockwise } => {
            host.run(
                "sketch.arc.center_point",
                json!({"sketch": sketch, "center": p2(*center), "start": p2(*start), "end": p2(*end), "clockwise": clockwise}),
            )?;
        }
    }
    Ok(())
}

/// Host calls one line takes: create, finish and extrude, plus one per drawn piece.
fn calls_for(p: &Pattern) -> usize {
    3 + shapes::slots(p).len()
}

fn execute_relief(params: &Value) -> Result<String, PluginError> {
    let mut host = Host { calls: 0 };
    let inp = read_inputs(params)?;
    let lines = read_lines(&mut host, params)?;
    let sheets = resolve(&mut host, &lines)?;

    let mut plans = Vec::new();
    for (line, sheet) in lines.iter().zip(&sheets) {
        let t = thickness_for(&inp, sheet)?;
        let length = len(sub(sheet.end, sheet.start));
        plans.push((pattern::pattern(&inp, length, t), sheet, line));
    }
    let needed = host.calls + plans.iter().map(|(p, _, _)| calls_for(p)).sum::<usize>() + 2;
    if needed > HOST_CALL_BUDGET {
        let slots: usize = plans.iter().map(|(p, _, _)| p.num_slots).sum();
        return Err(invalid("lines", format!(
            "{slots} slots is more than one run can draw ({needed} steps; SolidCraft allows {HOST_CALL_BUDGET}). Run it on fewer lines at a time, or use longer slots"
        )));
    }

    let many = plans.len() > 1;
    let mut features: Vec<u64> = Vec::new();
    let mut slots_cut = 0;
    for (i, (pat, sheet, _line)) in plans.iter().enumerate() {
        let suffix = if many { format!("_{}", i + 1) } else { String::new() };
        let x = unit(sub(sheet.end, sheet.start)).ok_or_else(|| invalid("lines", "a bend line has no length"))?;
        let y = cross(sheet.normal, x);
        let made = host.run(
            "sketch.create",
            json!({"plane": {"origin": sheet.start, "x_dir": x, "y_dir": y}, "name": format!("HandBendRelief_Slots{suffix}")}),
        )?;
        let sketch = made["sketch"].as_u64().ok_or_else(|| PluginError::Trap("sketch.create gave no sketch id".into()))?;
        for d in shapes::slots(pat) {
            draw(&mut host, sketch, &d)?;
        }
        host.run("sketch.finish", json!({}))?;
        // The cut goes the sheet's measured thickness into the face (never less than the value
        // used for the pattern), and as far out, so it works whichever way the face points.
        let depth = sheet.thickness.unwrap_or(0.0).max(pat.thickness) + 0.01;
        let cut = host.run(
            "solid.extrude",
            json!({
                "sketch": sketch,
                "operation": "cut",
                "direction": "symmetric",
                "distance": 2.0 * depth,
                "targets": [sheet.body],
                "name": format!("HandBendRelief_Cut{suffix}"),
            }),
        )?;
        features.push(sketch);
        if let Some(f) = cut["feature"].as_u64() {
            features.push(f);
        }
        slots_cut += pat.num_slots;
    }
    if features.len() >= 2 {
        // Grouping is tidiness only: carry on without it.
        let _ = host.run("timeline.group", json!({"name": "Hand Bend Relief", "features": features}));
    }
    let first = &plans[0].0;
    Ok(json!({
        "lines": plans.len(),
        "slots": slots_cut,
        "slot_length_mm": first.slot_length,
        "tab_mm": first.tab_remaining,
        "thickness_mm": first.thickness,
        "version": VERSION,
    })
    .to_string())
}

struct Plugin;

impl exports::craft::plugin::entry::Guest for Plugin {
    fn execute(entry: String, params: String) -> Result<String, PluginError> {
        let params: Value = serde_json::from_str(&params).map_err(|e| invalid("params", e))?;
        match entry.as_str() {
            "relief" => execute_relief(&params),
            _ => Err(invalid("entry", format!("no entry `{entry}`"))),
        }
    }
}

export!(Plugin);
