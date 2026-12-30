"""19-inch sheet-metal subrack parametric generator (MVP skeleton).

Input:  params.json (design parameters)
Output: STEP assembly, flat-pattern DXF with bend lines, BOM CSV, validation JSON

Run:    python generator.py --params params.json --out out
Deps:   cadquery==2.8.0, ezdxf==1.4.5

NOTE: The hole pattern constants below are illustrative of the 19-inch family.
      Always verify against the official GB/T 19520.16-2015 / IEC 60297-3-100
      drawings before releasing manufacturing files.
"""

import argparse
import csv
import json
import math
import os
import sys
from pathlib import Path

# PyInstaller 冻结环境中 ezdxf 的 Cython 扩展会与 numpy 发生重复加载冲突，
# 强制走纯 Python 后端（性能影响可忽略，输出几何完全一致）。
if getattr(sys, "frozen", False):
    os.environ["EZDXF_DISABLE_C_EXT"] = "1"

import cadquery as cq
import ezdxf
from cadquery import exporters

from rules import derived, evaluate, series_sweep
from drawing import build_drawing_dxf, build_front_panel_drawing_dxf
from front_panel import (features as front_features, cut_panel,
                         export_front_flat_dxf, feature_area, mount_hole_centers)

SQRT2_2 = math.sqrt(2.0) / 2.0


def load_params(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def build_u_channel(p):
    """Constant-thickness bent U-channel via exact 2D profile extruded in Z."""
    W = p["panel_width"] - 2 * p["flange_width"]
    H = p["rack_u"] * p["u_pitch"] - p["panel_clearance"]
    D = p["depth"]
    t = p["thickness"]
    r = p["bend_radius_inner"]
    R = r + t

    x0, x1 = -W / 2.0, W / 2.0
    lo, hi = x0 + R, x1 - R
    ilo, ihi = x0 + t + r, x1 - t - r

    wp = (
        cq.Workplane("XY")
        .moveTo(x0, H)
        .lineTo(x0, R)
        .threePointArc((x0 + R - R * SQRT2_2, R - R * SQRT2_2), (lo, 0.0))
        .lineTo(hi, 0.0)
        .threePointArc((x1 - R + R * SQRT2_2, R - R * SQRT2_2), (x1, R))
        .lineTo(x1, H)
        .lineTo(x1 - t, H)
        .lineTo(x1 - t, t + r)
        .threePointArc((ihi + r * SQRT2_2, t + r - r * SQRT2_2), (ihi, t))
        .lineTo(ilo, t)
        .threePointArc((ilo - r * SQRT2_2, t + r - r * SQRT2_2), (x0 + t, t + r))
        .lineTo(x0 + t, H)
        .close()
        .extrude(D)
    )

    # Ventilation holes on both side walls (driven by pitch, not fixed count).
    margin = p["vent_margin"]
    pitch = p["vent_pitch"]
    d = p["vent_hole_d"]
    y_start = t + r + margin
    y_end = H - margin - d / 2.0
    ys = []
    y = y_start
    while y <= y_end:
        ys.append(y)
        y += pitch
    z_start = margin + d / 2.0
    z_end = D - margin - d / 2.0
    zs = []
    z = z_start
    while z <= z_end:
        zs.append(z)
        z += pitch

    cutters = None
    for y in ys:
        for z in zs:
            cyl = cq.Solid.makeCylinder(
                d / 2.0, W + 4.0,
                cq.Vector(x0 - 2.0, y, z), cq.Vector(1, 0, 0)
            )
            cutters = cyl if cutters is None else cutters.fuse(cyl)
    if cutters is not None:
        wp = wp.cut(cutters)
    return wp, len(ys) * len(zs) * 2


def build_front_panel(p, feats=None):
    """Front panel with 3-hole-per-U mounts + parameter-driven cutouts."""
    pw = p["panel_width"]
    ph = p["rack_u"] * p["u_pitch"] - p["panel_clearance"]
    t = p["thickness"]
    panel = cq.Workplane("XY").box(pw, ph, t).translate((0, ph / 2.0, t / 2.0))

    holes = mount_hole_centers(p)
    wp = panel.faces(">Z").workplane().pushPoints([(x, ph / 2.0 + y) for x, y in holes])
    if p.get("mount_hole_style", "round") == "slot":
        panel = wp.slot2D(p["slot_length"], p["slot_width"], angle=90).cutThruAll()
    else:
        panel = wp.hole(p["mount_hole_d"])
    if feats is None:
        feats = front_features(p)
    panel = cut_panel(panel, p, feats)
    return panel, holes, feats


def build_rear_cover(p):
    W = p["panel_width"] - 2 * p["flange_width"]
    H = p["rack_u"] * p["u_pitch"] - p["panel_clearance"]
    t = p["thickness"]
    return (
        cq.Workplane("XY").box(W - 2 * t, H - t, t)
        .translate((0, H / 2.0 + t / 2.0, p["depth"] - t / 2.0))
    )


def bend_allowance(p):
    return (math.pi / 2.0) * (p["bend_radius_inner"] + p["k_factor"] * p["thickness"])


def export_flat_dxf(p, path, vent_holes):
    """Analytic flat pattern for two 90-degree bends, with bend lines and vents."""
    t = p["thickness"]
    r = p["bend_radius_inner"]
    R = r + t
    W = p["panel_width"] - 2 * p["flange_width"]
    H = p["rack_u"] * p["u_pitch"] - p["panel_clearance"]
    D = p["depth"]
    BA = bend_allowance(p)
    BD = 2 * R - BA
    side_flat = H - R
    bottom_flat = W - 2 * R
    total_w = 2 * side_flat + bottom_flat + 2 * BA

    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.MM
    try:
        doc.linetypes.add("DASHED", pattern=[0.6, 0.3, -0.3], description="Bend line")
    except ezdxf.lldxf.const.DXFTableEntryError:
        pass
    doc.layers.add("CUT", color=7)
    doc.layers.add("BEND", color=1, linetype="DASHED")
    doc.layers.add("NOTE", color=3)
    msp = doc.modelspace()

    msp.add_lwpolyline([(0, 0), (D, 0), (D, total_w), (0, total_w)],
                       close=True, dxfattribs={"layer": "CUT"})
    b1 = side_flat + BA / 2.0
    b2 = b1 + BA / 2.0 + bottom_flat + BA / 2.0
    for b in (b1, b2):
        msp.add_line((0, b), (D, b), dxfattribs={"layer": "BEND"})

    # Project vent holes from the two side walls into the unfolded layout.
    margin = p["vent_margin"]
    y_start = t + r + margin
    y_end = H - margin - p["vent_hole_d"] / 2.0
    ys, z = [], margin + p["vent_hole_d"] / 2.0
    y = y_start
    while y <= y_end:
        ys.append(y)
        y += p["vent_pitch"]
    zs, z = [], margin + p["vent_hole_d"] / 2.0
    while z <= D - margin - p["vent_hole_d"] / 2.0:
        zs.append(z)
        z += p["vent_pitch"]

    rad = p["vent_hole_d"] / 2.0
    for z in zs:
        for y in ys:
            dist_from_top = H - y
            msp.add_circle((z, side_flat - dist_from_top), rad, dxfattribs={"layer": "CUT"})
            msp.add_circle((z, total_w - side_flat + dist_from_top), rad, dxfattribs={"layer": "CUT"})

    calib = "CALIBRATED" if p.get("k_factor_calibrated", False) else "UNVERIFIED (PUBLIC DATA)"
    notes = [
        f"PART: {p['part_name']}  U-CHANNEL FLAT PATTERN",
        f"MATERIAL: {p['material']}  t={t}mm  innerR={r}mm  K={p['k_factor']}  [{calib}]",
        f"METHOD: {p.get('bend_method','air_bending')}  V-die={p.get('v_die_width',10):g}mm",
        f"BA(90deg)={BA:.3f}mm  BD(90deg)={BD:.3f}mm  SIDE={side_flat:.3f}  BOTTOM={bottom_flat:.3f}  TOTAL={total_w:.3f}mm",
        f"STANDARD: {p['standard']}  (verify hole pattern against official drawing)",
        "RED DASHED = BEND LINE",
    ]
    for i, line in enumerate(notes):
        msp.add_text(line, dxfattribs={"layer": "NOTE", "height": 3.0}).set_placement(
            (5.0, -8.0 - i * 5.0)
        )
    doc.saveas(path)
    return {"ba_90deg": round(BA, 4), "bd_90deg": round(BD, 4),
            "k_factor": p["k_factor"],
            "k_factor_calibrated": bool(p.get("k_factor_calibrated", False)),
            "bend_method": p.get("bend_method", "air_bending"),
            "v_die_width": p.get("v_die_width", 10.0),
            "side_flat": side_flat, "bottom_flat": bottom_flat,
            "unfolded_width": total_w, "vent_holes_projected": vent_holes}


def export_bom(p, path, mount_holes, vent_holes, feats=None):
    rho = p["density_kg_per_mm3"]
    W = p["panel_width"] - 2 * p["flange_width"]
    H = p["rack_u"] * p["u_pitch"] - p["panel_clearance"]
    t = p["thickness"]
    r = p["bend_radius_inner"]
    R = r + t
    BA = bend_allowance(p)
    flat_area = p["depth"] * (2 * (H - R) + (W - 2 * R) + 2 * BA)
    flat_area -= vent_holes * math.pi * (p["vent_hole_d"] / 2.0) ** 2
    mount_area = (len(mount_holes) * (p["slot_width"] * (p["slot_length"] - p["slot_width"])
                   + math.pi * (p["slot_width"] / 2.0) ** 2)
                  if p.get("mount_hole_style") == "slot"
                  else len(mount_holes) * math.pi * (p["mount_hole_d"] / 2.0) ** 2)
    panel_area = p["panel_width"] * H - mount_area - feature_area(feats or [])
    cover_area = (W - 2 * t) * (H - t)
    rows = [
        ["01", "U型机箱主体", p["material"], f"t={t} 展开{flat_area/ max(p['depth'],1):.1f}x{p['depth']:.1f}", 1,
         round(flat_area * t * rho, 4)],
        ["02", "前面板", p["material"], f"{p['panel_width']}x{H:.2f}xt{t}，含{len(feats or [])}处开孔", 1,
         round(panel_area * t * rho, 4)],
        ["03", "后盖板", p["material"], f"{W-2*t:.1f}x{H-t:.2f}xt{t}", 1,
         round(cover_area * t * rho, 4)],
        ["04", "M6 卡式螺母", "碳钢镀锌",
         (f"适配 {p['slot_width']:g}×{p['slot_length']:g} 腰形槽" if p.get("mount_hole_style") == "slot"
          else f"适配 φ{p['mount_hole_d']:g} 安装孔"), len(mount_holes), 0.002],
    ]
    cfg = p.get("front_panel_features", {})
    if cfg.get("handle", {}).get("enabled", False):
        rows.append(["05", "前面板拉手", "铝合金/不锈钢",
                     f"孔距 {cfg['handle']['spacing']:g}，安装孔 φ{cfg['handle']['hole_d']:g}",
                     1, 0.045])
    if cfg.get("ground_stud", {}).get("enabled", False):
        rows.append(["06", "接地螺柱组件", "黄铜镀锡 + 星形垫圈",
                     f"M6，安装孔 φ{cfg['ground_stud']['hole_d']:g}", 1, 0.008])
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["序号", "名称", "材料", "规格(mm)", "数量", "单重(kg)"])
        w.writerows(rows)
    return round(sum(r0[4] * r0[5] for r0 in rows), 4)


def main():
    base_dir = (Path(sys.executable).parent if getattr(sys, "frozen", False)
                else Path(__file__).resolve().parent)
    ap = argparse.ArgumentParser(description="19-inch subrack parametric generator")
    ap.add_argument("--params", default=str(base_dir / "params.json"))
    ap.add_argument("--out", default=str(base_dir / "out"))
    args = ap.parse_args()

    p = load_params(args.params)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    body, vent_holes = build_u_channel(p)
    feats = front_features(p)
    panel, mount_holes, feats = build_front_panel(p, feats)
    cover = build_rear_cover(p)
    assembly = cq.Workplane(obj=body.val()).union(panel).union(cover)

    exporters.export(body, str(out / "u_channel.step"))
    exporters.export(panel, str(out / "front_panel.step"))
    exporters.export(assembly, str(out / "assembly.step"))
    flat = export_flat_dxf(p, out / "u_channel_flat.dxf", vent_holes)
    front_flat = export_front_flat_dxf(p, feats, out / "front_panel_flat.dxf")
    mass = export_bom(p, out / "bom.csv", mount_holes, vent_holes, feats)
    drawing = build_drawing_dxf(p, out / "u_channel_drawing.dxf",
                                out / "u_channel_drawing.pdf")
    front_drawing = build_front_panel_drawing_dxf(
        p, feats, out / "front_panel_drawing.dxf", out / "front_panel_drawing.pdf"
    )

    rules_result = evaluate(p, vent_holes=vent_holes,
                            mount_holes=len(mount_holes), mass_kg=mass,
                            front_features=feats)
    report = {
        "part_name": p["part_name"],
        "standard": p["standard"],
        "mount_holes": len(mount_holes),
        "vent_holes": vent_holes,
        "front_cutouts": len(feats),
        "geometry": derived(p),
        "flat_pattern": flat,
        "front_panel_flat": front_flat,
        "engineering_drawing": drawing,
        "front_panel_drawing": front_drawing,
        "estimated_mass_kg": mass,
        "rules": rules_result,
        "summary": {
            "ERROR": sum(1 for x in rules_result if x["severity"] == "ERROR"),
            "WARN": sum(1 for x in rules_result if x["severity"] == "WARN"),
            "PASS": sum(1 for x in rules_result if x["severity"] == "PASS"),
            "INFO": sum(1 for x in rules_result if x["severity"] == "INFO"),
        },
        "series_1U_6U": series_sweep(p),
        "all_passed": not any(x["severity"] == "ERROR" for x in rules_result),
        "disclaimer": "孔位参数仅作框架示范，量产前须以正式标准图样与客户图纸复核。",
    }
    (out / "validation.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps({k: v for k, v in report.items()
                      if k not in ("rules", "series_1U_6U")},
                     ensure_ascii=False, indent=2))
    for c in rules_result:
        if c["severity"] != "PASS":
            print(f"  {c['severity']:<5} {c['id']} {c['name']} - {c['detail']}"
                  + (f" | 建议: {c['fix']}" if c["fix"] else ""))


if __name__ == "__main__":
    main()
