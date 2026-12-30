"""GB/T 14689-2008 A3 engineering drawing generator + PDF export.

Produces a 1:2 annotated drawing DXF (frame, title block, bend table,
bend directions, dimensions, tolerances, notes) and an A3 PDF rendered
from that exact DXF via ezdxf + matplotlib.
"""

import math
from pathlib import Path

import ezdxf
from ezdxf.addons.drawing import RenderContext, Frontend
from ezdxf.addons.drawing.matplotlib import MatplotlibBackend, qsave
import matplotlib
matplotlib.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Noto Sans SC", "DejaVu Sans"]
matplotlib.rcParams["axes.unicode_minus"] = False

from rules import derived

A3_W, A3_H = 420.0, 297.0
SCALE = 0.5
OX, OY = 55.0, 90.0  # drawing origin inside A3 frame


def _new_doc():
    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.MM
    try:
        doc.linetypes.add("DASHED", pattern=[0.6, 0.3, -0.3], description="Bend line")
    except ezdxf.lldxf.const.DXFTableEntryError:
        pass
    doc.layers.add("FRAME", color=7, lineweight=70)
    doc.layers.add("CUT", color=7, lineweight=35)
    doc.layers.add("BEND", color=1, linetype="DASHED", lineweight=25)
    doc.layers.add("DIM", color=5, lineweight=18)
    doc.layers.add("TEXT", color=7, lineweight=18)
    doc.layers.add("TABLE", color=7, lineweight=25)
    try:
        doc.styles.new("CN", dxfattribs={"font": "msyh.ttc"})
    except ezdxf.lldxf.const.DXFTableEntryError:
        pass
    return doc


def _line(msp, a, b, layer="CUT"):
    msp.add_line(a, b, dxfattribs={"layer": layer})


def _rect(msp, x0, y0, x1, y1, layer="FRAME"):
    msp.add_lwpolyline([(x0, y0), (x1, y0), (x1, y1), (x0, y1)],
                       close=True, dxfattribs={"layer": layer})


def _text(msp, s, x, y, h=2.8, layer="TEXT", align="LEFT"):
    t = msp.add_text(s, dxfattribs={"layer": layer, "height": h, "style": "CN"})
    if align == "CENTER":
        t.set_placement((x, y), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)
    else:
        t.set_placement((x, y))
    return t


def _dim_h(msp, x0, x1, y, label, ext_from=None):
    if ext_from is not None:
        _line(msp, (x0, ext_from), (x0, y + 2), "DIM")
        _line(msp, (x1, ext_from), (x1, y + 2), "DIM")
    _line(msp, (x0, y), (x1, y), "DIM")
    for x, sgn in ((x0, 1), (x1, -1)):
        msp.add_solid([(x, y), (x + sgn * 2.2, y + 0.6), (x + sgn * 2.2, y - 0.6)],
                      dxfattribs={"layer": "DIM"})
    _text(msp, label, (x0 + x1) / 2, y + 1.5, 2.5, "DIM", "CENTER")


def _dim_v(msp, y0, y1, x, label, ext_from=None):
    if ext_from is not None:
        _line(msp, (ext_from, y0), (x + 2, y0), "DIM")
        _line(msp, (ext_from, y1), (x + 2, y1), "DIM")
    _line(msp, (x, y0), (x, y1), "DIM")
    for y, sgn in ((y0, 1), (y1, -1)):
        msp.add_solid([(x, y), (x + 0.6, y + sgn * 2.2), (x - 0.6, y + sgn * 2.2)],
                      dxfattribs={"layer": "DIM"})
    t = msp.add_text(label, dxfattribs={"layer": "DIM", "height": 2.5, "style": "CN"})
    t.set_placement((x - 1.5, (y0 + y1) / 2),
                    align=ezdxf.enums.TextEntityAlignment.MIDDLE_RIGHT)


def build_drawing_dxf(p, dxf_path, pdf_path=None):
    g = derived(p)
    t, r, R, H, D = g["t"], g["r"], g["R"], g["H"], g["D"]
    BA, BD = g["BA"], g["BD"]
    side_flat, bottom_flat, total_w = g["side_flat"], g["bottom_flat"], g["unfolded"]

    doc = _new_doc()
    msp = doc.modelspace()
    _rect(msp, 0, 0, A3_W, A3_H, "FRAME")
    _rect(msp, 25, 5, 415, 292, "FRAME")
    _text(msp, "GB/T 14689-2008  A3  装配/展开工程图  比例 1:2  单位 mm", 30, 288, 3.0, "TEXT")

    # Folded flat pattern (rotated 90 deg: unfolded width along X, depth along Y)
    Wd = total_w * SCALE
    Dd = D * SCALE
    _rect(msp, OX, OY, OX + Wd, OY + Dd, "CUT")
    b1 = side_flat + BA / 2.0
    b2 = b1 + BA / 2.0 + bottom_flat + BA / 2.0
    bx1, bx2 = OX + b1 * SCALE, OX + b2 * SCALE
    for bx, bid in ((bx1, "B1"), (bx2, "B2")):
        _line(msp, (bx, OY), (bx, OY + Dd), "BEND")
        _text(msp, f"{bid} 向上折 90°  内R={r:g}  K={p['k_factor']:g}",
              bx, OY + Dd + 4, 2.4, "DIM", "CENTER")

    # Vent holes projected into unfolded coordinates
    margin = p["vent_margin"]
    pitch = p["vent_pitch"]
    rad = p["vent_hole_d"] / 2.0 * SCALE
    ys, y = [], t + r + margin
    while y <= H - margin - p["vent_hole_d"] / 2.0:
        ys.append(y)
        y += pitch
    zs, z = [], margin + p["vent_hole_d"] / 2.0
    while z <= D - margin - p["vent_hole_d"] / 2.0:
        zs.append(z)
        z += pitch
    for y in ys:
        dist_from_top = H - y
        for z in zs:
            for yf in (side_flat - dist_from_top, total_w - side_flat + dist_from_top):
                msp.add_circle((OX + yf * SCALE, OY + z * SCALE), rad,
                               dxfattribs={"layer": "CUT"})

    # Dimensions (true mm values)
    _dim_h(msp, OX, OX + Wd, OY - 14, f"展开总宽 {total_w:.2f}", OY)
    _dim_h(msp, OX, bx1, OY - 7, f"{side_flat + BA/2:.2f}", OY - 2)
    _dim_v(msp, OY, OY + Dd, OX - 12, f"深度 {D:.2f}", OX)
    _text(msp, f"直段: 侧 {side_flat:.2f} / 底 {bottom_flat:.2f} / 2×BA {2*BA:.3f}",
          OX + 2, OY + Dd + 11, 2.5, "TEXT")

    # Bend parameter table (top-left)
    tx, ty, tw, th = 30, 246, 175, 30
    _rect(msp, tx, ty, tx + tw, ty + th, "TABLE")
    for yy in (ty + 8, ty + 16, ty + 23):
        _line(msp, (tx, yy), (tx + tw, yy), "TABLE")
    for xx in (tx + 22, tx + 52, tx + 82, tx + 112, tx + 143):
        _line(msp, (xx, ty), (xx, ty + th), "TABLE")
    headers = ["折弯", "角度", "内R", "K", "BA", "BD"]
    for i, h in enumerate(headers):
        xs = [tx + 11, tx + 37, tx + 67, tx + 97, tx + 127, tx + 159]
        _text(msp, h, xs[i], ty + 26, 2.4, "TEXT", "CENTER")
    for i, bid in enumerate(("B1", "B2")):
        yy = ty + 12 - i * 8
        vals = [bid, "90°", f"{r:g}", f"{p['k_factor']:g}", f"{BA:.3f}", f"{BD:.3f}"]
        xs = [tx + 11, tx + 37, tx + 67, tx + 97, tx + 127, tx + 159]
        for j, v in enumerate(vals):
            _text(msp, v, xs[j], yy, 2.4, "TEXT", "CENTER")
    _text(msp, "折弯扣除 BD = 2(R+t) - BA；BA = π/2·(r+K·t)", tx + 2, ty + 32, 2.2, "TEXT")

    # Technical notes (bottom-left)
    notes = [
        "技术要求：",
        "1. 未注线性尺寸公差 GB/T 1804-m；未注形位公差 GB/T 1184-K。",
        "2. 折弯角度 ±0.5°；展开尺寸 ±0.3 mm；孔位以同一基准非累积标注 ±0.4 mm。",
        f"3. 安装孔按 {p['standard']} 复核后下料；"
        + (f"腰形槽 {p['slot_width']:g}×{p['slot_length']:g} 适配 M6 卡式螺母（{p.get('mount_mode','fixed')} 安装）。"
           if p.get("mount_hole_style") == "slot" else
           f"通孔 φ{p['mount_hole_d']:g} 适配 M6，孔距公差 ±{p.get('hole_center_tol',0.4):g} 非累积。"),
        "4. 全部冲裁边缘去毛刺、锐边倒钝；折弯处不得压伤、起皱。",
        f"5. 表面处理：{p.get('finish', '电解镀锌/静电喷粉，按订单要求')}。",
        "6. 本图为 1:2 工程图；数控下料请使用 1:1 的 u_channel_flat.dxf。",
    ]
    for i, s in enumerate(notes):
        _text(msp, s, 30, 56 - i * 6.5, 2.3, "TEXT")

    # GB/T 10609.1 title block (180 x 56, bottom-right)
    x0, y0, x1, y1 = 235, 5, 415, 61
    _rect(msp, x0, y0, x1, y1, "TABLE")
    for yy in (y0 + 14, y0 + 28, y0 + 42):
        _line(msp, (x0, yy), (x1, yy), "TABLE")
    for xx in (x0 + 60, x0 + 120):
        _line(msp, (xx, y0), (xx, y1), "TABLE")
    _text(msp, f"零件名称  {p['part_name']} U型机箱主体", x0 + 3, y0 + 47, 3.0, "TEXT")
    _text(msp, f"材料  {p['material']} ({p.get('material_grade', 'SECC')})", x0 + 3, y0 + 33, 2.6, "TEXT")
    _text(msp, f"板厚  t={t:g} mm", x0 + 63, y0 + 33, 2.6, "TEXT")
    _text(msp, f"比例  1:2", x0 + 123, y0 + 33, 2.6, "TEXT")
    _text(msp, f"图号  {p['part_name']}-01", x0 + 3, y0 + 19, 2.6, "TEXT")
    _text(msp, "数量  1", x0 + 63, y0 + 19, 2.6, "TEXT")
    _text(msp, "单位  mm", x0 + 123, y0 + 19, 2.6, "TEXT")
    _text(msp, "未注公差 GB/T 1804-m / GB/T 1184-K", x0 + 3, y0 + 5, 2.4, "TEXT")
    _text(msp, f"幅面 A3", x0 + 123, y0 + 5, 2.4, "TEXT")

    Path(dxf_path).parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(dxf_path)

    if pdf_path:
        qsave(doc.modelspace(), pdf_path, bg="#FFFFFF", fg="#000000",
              dpi=200, size_inches=(A3_W / 25.4, A3_H / 25.4))
    return {"bend_lines": 2, "vent_holes": len(ys) * len(zs) * 2,
            "scale": "1:2", "sheet": "A3", "bd": BD}
