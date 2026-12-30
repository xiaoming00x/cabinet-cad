"""19-inch subrack + sheet-metal DFM rule library.

Every rule is data-driven: id, name, severity, standard, detail, fix.
This module is the reusable core that turns a personal CAD tool into a
defensible engineering asset (standards encoded as executable checks).
"""

import math


def derived(p):
    """Single source of truth for derived geometry."""
    t = p["thickness"]
    r = p["bend_radius_inner"]
    R = r + t
    W = p["panel_width"] - 2 * p["flange_width"]
    H = p["rack_u"] * p["u_pitch"] - p["panel_clearance"]
    D = p["depth"]
    BA = (math.pi / 2.0) * (r + p["k_factor"] * t)
    BD = 2 * R - BA
    side_flat = H - R
    bottom_flat = W - 2 * R
    unfolded = 2 * side_flat + bottom_flat + 2 * BA
    return {
        "t": t, "r": r, "R": R, "W": W, "H": H, "D": D,
        "BA": BA, "BD": BD, "side_flat": side_flat,
        "bottom_flat": bottom_flat, "unfolded": unfolded,
    }


def _rule(rid, name, severity, standard, ok, detail, fix=""):
    return {
        "id": rid, "name": name,
        "severity": "PASS" if ok else severity,
        "standard": standard, "detail": detail,
        "fix": "" if ok else fix,
    }


def evaluate(p, vent_holes=0, mount_holes=0, mass_kg=0.0):
    g = derived(p)
    t, r, R, W, H, D = g["t"], g["r"], g["R"], g["W"], g["H"], g["D"]
    rules = []

    std = "GB/T 19520.16-2015 (IEC 60297-3-100:2008)"
    rules.append(_rule("R01", "19英寸面板基准宽", "ERROR", std,
                       abs(p["panel_width"] - 482.6) < 1e-6,
                       f"panel_width={p['panel_width']:.3f} mm (基准 482.6)",
                       "改回 482.6 mm，否则无法上架标准机柜"))
    rules.append(_rule("R02", "U 节距", "ERROR", std,
                       abs(p["u_pitch"] - 44.45) < 1e-6,
                       f"u_pitch={p['u_pitch']:.3f} mm (基准 44.45)",
                       "改回 44.45 mm"))
    rules.append(_rule("R03", "机架 U 数覆盖", "WARN", "本工具支持范围",
                       1 <= p["rack_u"] <= 6,
                       f"rack_u={p['rack_u']} (已校验区间 1U–6U)",
                       "超过 6U 需复核立柱承重与增益刚度"))
    hole_spacing = p["hole_center_spacing"]
    tol = p.get("hole_center_tol", 0.4)
    rules.append(_rule("R04", "安装孔中心距与非累积公差", "ERROR", std + " / EIA-310",
                       abs(hole_spacing - 465.1) <= tol,
                       f"孔距={hole_spacing:.3f} mm，偏差={abs(hole_spacing-465.1):.3f} mm (项目约定≤{tol})",
                       "取 465.1 mm 并以同一基准边非累积标注"))
    rules.append(_rule("R16", "主体宽度与机柜导轨方式匹配", "ERROR", "IEC 60297 / EIA-310 机箱包络",
                       W <= (444.5 if p.get("mount_mode", "fixed") == "slide_rail" else 447.68),
                       f"主体宽={W:.2f} mm，{p.get('mount_mode','fixed')} 模式上限="
                       f"{'444.50 (滑轨)' if p.get('mount_mode','fixed')=='slide_rail' else '447.68 (固定安装)'} mm",
                       "减小 flange_width 或改用独立挂耳，避免与滑轨/立柱干涉"))
    rules.append(_rule("R17", "M6 安装孔形式与机柜立柱兼容", "WARN", "EIA-310 / 机柜安装实践",
                       p.get("mount_hole_style", "round") == "slot" or p["mount_hole_d"] >= 7.0,
                       f"孔形式={p.get('mount_hole_style','round')}，"
                       f"孔径={p['mount_hole_d']:.2f} mm（推荐 7.0×11.0 腰形槽或 φ7.14 通孔）",
                       "方孔立柱配卡式螺母时改用腰形槽，吸收机柜导轨公差"))
    offs = p["u_hole_offsets"]
    gaps = [b - a for a, b in zip(offs, offs[1:])] + [p["u_pitch"] + offs[0] - offs[-1]]
    rules.append(_rule("R05", "每U三孔制节距", "WARN", "IEC 60297-3-100 / EIA-310",
                       all(abs(g - target) < 0.05 for g, target in zip(gaps, [15.875, 15.875, 12.7])),
                       f"U内孔距={[round(x, 3) for x in gaps]} (典型 15.875/15.875/12.7)",
                       "按正式标准图样核对孔位，勿凭经验取值"))
    edge = (p["panel_width"] - hole_spacing) / 2.0
    rules.append(_rule("R06", "安装孔边距 ≥ 2t", "ERROR", "钣金冲裁通用 DFM",
                       edge >= 2 * t, f"边距={edge:.3f} mm, 2t={2*t:.3f} mm",
                       "增大孔边距或减小板厚，防止冲裁撕裂"))

    grade = p.get("material_grade", "SECC")
    min_r_factor = 1.5 if "AL" in grade.upper() else 1.0
    rules.append(_rule("R07", "内弯半径与材质匹配", "ERROR", "折弯工艺 DFM",
                       r >= min_r_factor * t,
                       f"内R={r:.3f} mm, t={t:.3f} mm, {grade} 建议 R≥{min_r_factor*t:.3f} mm",
                       f"将 bend_radius_inner 提高至 ≥{min_r_factor*t:.3f} mm，防止外弯开裂"))
    rules.append(_rule("R08", "最小翻边高度 ≥ 4t", "ERROR", "折弯工艺 DFM",
                       H >= 4 * t, f"翻边高 H={H:.3f} mm, 4t={4*t:.3f} mm",
                       "增加翻边高度，否则折弯不稳定且回弹大"))
    vent_margin = p["vent_margin"]
    vent_r = p["vent_hole_d"] / 2.0
    hole_to_bend = vent_margin + vent_r - R
    rules.append(_rule("R09", "通风孔边至折弯切线 ≥ 2t", "ERROR", "钣金 DFM",
                       hole_to_bend >= 2 * t,
                       f"孔边距折弯切线={hole_to_bend:.3f} mm, 2t={2*t:.3f} mm",
                       "增大 vent_margin 或减小孔径，避免折弯拉变形孔"))
    rules.append(_rule("R10", "最小冲孔直径 ≥ t 且 ≥1.5mm", "ERROR", "冲裁 DFM",
                       p["vent_hole_d"] >= max(t, 1.5),
                       f"通风孔径={p['vent_hole_d']:.3f} mm, t={t:.3f} mm",
                       "增大孔径，板厚下冲小孔会加速模具磨损"))
    web = p["vent_pitch"] - p["vent_hole_d"]
    rules.append(_rule("R11", "孔桥宽度 ≥ max(2t, 3mm)", "ERROR", "冲裁 DFM",
                       web >= max(2 * t, 3.0),
                       f"孔桥={web:.3f} mm, 要求≥{max(2*t, 3.0):.3f} mm",
                       "增大 vent_pitch 或减小孔径，防止零件刚度不足"))
    sheet_w, sheet_h = p.get("sheet_width", 1250), p.get("sheet_height", 2500)
    rules.append(_rule("R12", "展开宽适配标准板幅", "WARN", "下料排版",
                       g["unfolded"] <= sheet_w and D <= sheet_h,
                       f"展开 {g['unfolded']:.2f}×{D:.2f} mm, 板材 {sheet_w}×{sheet_h} mm",
                       "缩小深度或分件折弯，否则需拼板并增加焊缝"))
    expect = 2 * H + W - 2 * g["BD"]
    rules.append(_rule("R13", "BA/BD 与展开尺寸一致性", "ERROR", "展开计算自洽",
                       abs(g["unfolded"] - expect) < 0.01,
                       f"解析展开={g['unfolded']:.4f}, 外尺寸-BD法={expect:.4f}, BD={g['BD']:.4f}",
                       "检查 K 因子与折弯扣除公式"))
    rules.append(_rule("R14", "建模输出完整性", "INFO", "参数化链路",
                       mount_holes > 0 and vent_holes > 0 and mass_kg > 0,
                       f"安装孔={mount_holes}, 通风孔={vent_holes}, 估算总重={mass_kg:.4f} kg"))
    rules.append(_rule("R15", "未注公差与图样标注", "INFO", "GB/T 1804-m / GB/T 1184-K",
                       True, "线性未注公差 m 级；形位未注 K 级；折弯角 ±0.5°；孔位基准非累积 ±0.4 mm"))
    return rules


def series_sweep(base):
    """Run the same rule set across the 1U–6U series for feasibility overview."""
    rows = []
    for u in range(1, 7):
        p = dict(base)
        p["rack_u"] = u
        g = derived(p)
        rls = evaluate(p, vent_holes=1, mount_holes=1, mass_kg=1.0)
        sheet_w = p.get("sheet_width", 1250)
        rows.append({
            "U": u,
            "panel_h_mm": round(g["H"], 2),
            "unfolded_w_mm": round(g["unfolded"], 2),
            "fits_sheet": "YES" if g["unfolded"] <= sheet_w else "NO",
            "errors": sum(1 for x in rls if x["severity"] == "ERROR"),
            "warnings": sum(1 for x in rls if x["severity"] == "WARN"),
        })
    return rows
