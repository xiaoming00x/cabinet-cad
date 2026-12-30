"""Parameter-driven front-panel cutout layout (display window, ports, vents, handles, ground stud).

Coordinates are centered on the panel: x = 0 is panel centerline,
y = 0 is the mid-height of the panel (so 1U-6U share the same layout).
All units are mm.
"""

import math

import cadquery as cq
import ezdxf


def mount_hole_centers(p):
    """IEC 60297 3-hole-per-U mounting pattern, returned in centered (x, y) coords."""
    half = p["hole_center_spacing"] / 2.0
    ph = p["rack_u"] * p["u_pitch"] - p["panel_clearance"]
    holes = []
    for u in range(p["rack_u"]):
        for off in p["u_hole_offsets"]:
            yy = u * p["u_pitch"] + off + p["panel_clearance"] / 2.0 - ph / 2.0
            for x in (-half, half):
                holes.append((x, yy))
    return holes


def _rounded_rect_solid(cx, cy, w, h, r, z0, depth):
    """Exact rounded rectangle prism built from two rects + four corner cylinders."""
    r = min(r, w / 2.0, h / 2.0)
    if r <= 1e-6:
        return (cq.Workplane("XY").workplane(offset=z0)
                .center(cx, cy).rect(w, h).extrude(depth).val())
    parts = [
        cq.Workplane("XY").workplane(offset=z0).center(cx, cy)
        .rect(w - 2 * r, h).extrude(depth).val(),
        cq.Workplane("XY").workplane(offset=z0).center(cx, cy)
        .rect(w, h - 2 * r).extrude(depth).val(),
    ]
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(cq.Solid.makeCylinder(
                r, depth,
                cq.Vector(cx + sx * (w / 2.0 - r), cy + sy * (h / 2.0 - r), z0),
                cq.Vector(0, 0, 1)
            ))
    return parts[0].fuse(*parts[1:])


def features(p):
    """Return all front-panel cutouts as centered specs (rect / circle)."""
    cfg = p.get("front_panel_features", {})
    out = []

    disp = cfg.get("display_window", {})
    if disp.get("enabled", False):
        out.append({
            "kind": "rect", "name": "display_window",
            "x": disp["x"], "y": disp["y"],
            "w": disp["w"], "h": disp["h"], "r": disp.get("r", 0.0),
        })

    for i, port in enumerate(cfg.get("ports", [])):
        out.append({
            "kind": "rect", "name": port.get("name", f"PORT{i+1}"),
            "x": port["x"], "y": port["y"],
            "w": port["w"], "h": port["h"], "r": port.get("r", 0.0),
        })

    vent = cfg.get("vent_array", {})
    if vent.get("enabled", False):
        cols, rows = vent["cols"], vent["rows"]
        pitch, d = vent["pitch"], vent["hole_d"]
        x0 = vent["x"] - (cols - 1) * pitch / 2.0
        y0 = vent["y"] - (rows - 1) * pitch / 2.0
        for c in range(cols):
            for r in range(rows):
                out.append({
                    "kind": "circle", "name": "front_vent",
                    "x": x0 + c * pitch, "y": y0 + r * pitch, "d": d,
                })

    handle = cfg.get("handle", {})
    if handle.get("enabled", False):
        for sx in (-1, 1):
            out.append({
                "kind": "circle", "name": "handle_mount",
                "x": handle["x"] + sx * handle["spacing"] / 2.0,
                "y": handle["y"], "d": handle["hole_d"],
            })

    gnd = cfg.get("ground_stud", {})
    if gnd.get("enabled", False):
        out.append({
            "kind": "circle", "name": "ground_stud",
            "x": gnd["x"], "y": gnd["y"], "d": gnd["hole_d"],
        })
    return out


def feature_area(feats):
    """Total nominal cutout area (mm^2) for BOM mass estimation."""
    area = 0.0
    for f in feats:
        if f["kind"] == "circle":
            area += math.pi * (f["d"] / 2.0) ** 2
        else:
            r = min(f.get("r", 0.0), f["w"] / 2.0, f["h"] / 2.0)
            area += f["w"] * f["h"] - (4.0 - math.pi) * r * r
    return area


def cut_panel(panel, p, feats):
    """Subtract all front-panel cutouts from the 3D panel Workplane."""
    if not feats:
        return panel
    ph = p["rack_u"] * p["u_pitch"] - p["panel_clearance"]
    t = p["thickness"]
    cy = ph / 2.0
    z0, depth = -2.0, t + 4.0
    solids = []
    for f in feats:
        if f["kind"] == "circle":
            solids.append(cq.Solid.makeCylinder(
                f["d"] / 2.0, depth,
                cq.Vector(f["x"], cy + f["y"], z0), cq.Vector(0, 0, 1)
            ))
        else:
            solids.append(_rounded_rect_solid(
                f["x"], cy + f["y"], f["w"], f["h"], f.get("r", 0.0), z0, depth
            ))
    return panel.cut(cq.Compound.makeCompound(solids))


def _dxf_circle(msp, x, y, d, layer="CUT"):
    msp.add_circle((x, y), d / 2.0, dxfattribs={"layer": layer})


def _dxf_rounded_rect(msp, x, y, w, h, r, layer="CUT"):
    r = min(r, w / 2.0, h / 2.0)
    x0, x1 = x - w / 2.0, x + w / 2.0
    y0, y1 = y - h / 2.0, y + h / 2.0
    if r <= 1e-6:
        msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)],
                           close=True, dxfattribs={"layer": layer})
        return
    # bulges for 90-degree arcs (tan(90/4) = sqrt(2)-1)
    b = math.sqrt(2.0) - 1.0
    pts = [
        (x0 + r, y0, 0), (x1 - r, y0, b),
        (x1, y0 + r, 0), (x1, y1 - r, b),
        (x1 - r, y1, 0), (x0 + r, y1, b),
        (x0, y1 - r, 0), (x0, y0 + r, b),
    ]
    msp.add_lwpolyline(pts, format="xyb", close=True, dxfattribs={"layer": layer})


def export_front_flat_dxf(p, feats, path):
    """1:1 flat cutting DXF for the front panel (no bends; centered coords shifted to origin)."""
    pw = p["panel_width"]
    ph = p["rack_u"] * p["u_pitch"] - p["panel_clearance"]
    ox, oy = pw / 2.0 + 10.0, ph / 2.0 + 10.0

    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.MM
    doc.layers.add("CUT", color=7)
    doc.layers.add("NOTE", color=3)
    msp = doc.modelspace()

    msp.add_lwpolyline(
        [(10, 10), (10 + pw, 10), (10 + pw, 10 + ph), (10, 10 + ph)],
        close=True, dxfattribs={"layer": "CUT"}
    )
    for x, y in mount_hole_centers(p):
        xx, yy = ox + x, oy + y
        if p.get("mount_hole_style", "round") == "slot":
            _dxf_rounded_rect(msp, xx, yy, p["slot_width"], p["slot_length"],
                              p["slot_width"] / 2.0)
        else:
            _dxf_circle(msp, xx, yy, p["mount_hole_d"])

    for f in feats:
        xx, yy = ox + f["x"], oy + f["y"]
        if f["kind"] == "circle":
            _dxf_circle(msp, xx, yy, f["d"])
        else:
            _dxf_rounded_rect(msp, xx, yy, f["w"], f["h"], f.get("r", 0.0))

    cfg = p.get("front_panel_features", {})
    notes = [
        f"PART: {p['part_name']} FRONT PANEL 1:1 FLAT CUT (NO BENDS)",
        f"MATERIAL: {p['material']}  t={p['thickness']}mm  SIZE={pw:.2f}x{ph:.2f}mm",
        f"MOUNT: {len(mount_hole_centers(p))}x "
        + (f"SLOT {p['slot_width']:g}x{p['slot_length']:g}" if p.get("mount_hole_style") == "slot"
           else f"HOLE phi{p['mount_hole_d']:g}")
        + f"  center spacing={p['hole_center_spacing']:g}mm non-cumulative",
        "CUTOUTS: display / ports / front vents / handle / ground stud per params.json",
        "ALL EDGES DEBURR; UNMARKED TOL GB/T 1804-m",
    ]
    for i, line in enumerate(notes):
        msp.add_text(line, dxfattribs={"layer": "NOTE", "height": 2.5}).set_placement(
            (10.0, -6.0 - i * 4.5)
        )
    doc.saveas(path)
    return {"panel_w": pw, "panel_h": ph, "mount_holes": len(mount_hole_centers(p)),
            "cutout_count": len(feats),
            "cutout_area_mm2": round(feature_area(feats), 2)}
