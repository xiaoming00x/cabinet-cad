"""K-factor calibration from a real press-brake test coupon.

Two modes:

1) Generate a 100 x 40 mm test coupon DXF (1:1, CUT + BEND + NOTE layers):
   python samples/k_calibrate.py --coupon --out out_calib

2) Back-calculate K from measured flat blank + formed outside legs:
   python samples/k_calibrate.py --flat 100.00 --leg-a 51.20 --leg-b 51.40 \
       --r 1.5 --t 1.5 --angle 90 --apply --params params.json

Formulas (90-degree or arbitrary bend angle):
    BD = L_A + L_B - L_flat
    OSSB = (R + t) * tan(theta / 2)
    BA = 2 * OSSB - BD
    K = (BA / theta_rad - R) / t
"""

import argparse
import json
import math
from pathlib import Path

import ezdxf


def back_calculate(flat, leg_a, leg_b, r, t, angle_deg):
    if angle_deg <= 0 or angle_deg >= 180:
        raise ValueError("折弯角 theta 须在 (0, 180) 度之间（90° 直角填 90）")
    theta = math.radians(angle_deg)
    bd = leg_a + leg_b - flat
    ossb = (r + t) * math.tan(theta / 2.0)
    ba = 2.0 * ossb - bd
    k = (ba / theta - r) / t
    valid = 0.20 <= k <= 0.50
    return {
        "flat_mm": flat,
        "leg_a_mm": leg_a,
        "leg_b_mm": leg_b,
        "measured_r_mm": r,
        "thickness_mm": t,
        "bend_angle_deg": angle_deg,
        "bd_measured_mm": round(bd, 4),
        "ossb_mm": round(ossb, 4),
        "ba_measured_mm": round(ba, 4),
        "k_factor": round(k, 4),
        "physically_valid": valid,
        "note": ("K 落在 0.20~0.50 合理区间" if valid
                 else "K 超出 0.20~0.50，请复核实测内 R、板厚与外腿标注基准"),
    }


def write_coupon(out_dir, t=1.5, r=1.5, v_die=10.0, k=0.42,
                 blank_length=100.0, blank_width=40.0, material="SECC"):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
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

    msp.add_lwpolyline(
        [(0, 0), (blank_length, 0), (blank_length, blank_width), (0, blank_width)],
        close=True, dxfattribs={"layer": "CUT"}
    )
    mid = blank_length / 2.0
    msp.add_line((mid, 0), (mid, blank_width), dxfattribs={"layer": "BEND"})
    ba = (math.pi / 2.0) * (r + k * t)
    bd = 2.0 * (r + t) - ba

    notes = [
        "K-FACTOR CALIBRATION COUPON / K因子标定试弯条 (1:1)",
        f"MATERIAL: {material}   t={t}mm   innerR(target)={r}mm   V-die={v_die}mm",
        f"BLANK: {blank_length:.2f} x {blank_width:.2f} mm   BEND: 90deg air bending",
        f"PREDICTION at K={k}: BA={ba:.3f}mm  BD={bd:.3f}mm  legs={((blank_length+bd)/2):.3f}mm each",
        "STEP1: 用生产板材/生产V槽折90度，勿换模",
        "STEP2: 实测折前毛坯长度 L_flat (为本图标称值或实际下料值)",
        "STEP3: 实测折后两条外尺寸腿 L_A, L_B 与实际内R",
        "STEP4: 运行 samples/k_calibrate.py 反算 K 并写回 params.json",
    ]
    for i, line in enumerate(notes):
        msp.add_text(line, dxfattribs={"layer": "NOTE", "height": 2.5}).set_placement(
            (2.0, -6.0 - i * 4.5)
        )
    path = out / "k_coupon_100x40.dxf"
    doc.saveas(path)
    return path


def main():
    ap = argparse.ArgumentParser(description="K-factor calibration from a real test bend")
    ap.add_argument("--coupon", action="store_true", help="生成 100x40 试弯条 1:1 DXF")
    ap.add_argument("--out", default="out_calib", help="试弯条输出目录")
    ap.add_argument("--t", type=float, default=1.5)
    ap.add_argument("--r", type=float, default=1.5)
    ap.add_argument("--v-die", type=float, default=10.0)
    ap.add_argument("--k", type=float, default=0.42)
    ap.add_argument("--flat", type=float, help="折前毛坯长度实测值 mm")
    ap.add_argument("--leg-a", type=float, help="折后外腿 A 实测值 mm")
    ap.add_argument("--leg-b", type=float, help="折后外腿 B 实测值 mm")
    ap.add_argument("--angle", type=float, default=90.0, help="折弯角(度)，直角填 90")
    ap.add_argument("--apply", action="store_true", help="将标定 K 写回 --params 指定文件")
    ap.add_argument("--params", default="params.json")
    args = ap.parse_args()

    if args.coupon:
        p = write_coupon(args.out, args.t, args.r, args.v_die, args.k)
        print(f"试弯条 DXF 已生成: {p}")

    if args.flat is not None or args.leg_a is not None or args.leg_b is not None:
        if None in (args.flat, args.leg_a, args.leg_b):
            ap.error("--flat, --leg-a, --leg-b 必须同时提供")
        res = back_calculate(args.flat, args.leg_a, args.leg_b,
                             args.r, args.t, args.angle)
        if args.apply:
            if not res["physically_valid"]:
                raise SystemExit("K 不在合理区间，拒绝写回参数文件")
            params_path = Path(args.params)
            data = json.loads(params_path.read_text(encoding="utf-8"))
            data["k_factor"] = res["k_factor"]
            data["bend_radius_inner"] = args.r
            data["v_die_width"] = args.v_die
            data["bend_method"] = "air_bending"
            data["k_factor_calibrated"] = True
            data["k_factor_source"] = (
                f"工厂试弯实测: 毛坯{args.flat:.2f}mm -> 外腿"
                f"{args.leg_a:.2f}+{args.leg_b:.2f}mm, R={args.r}mm, V={args.v_die}mm"
            )
            params_path.write_text(
                json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            res["applied_to"] = str(params_path)
        print(json.dumps(res, ensure_ascii=False, indent=2))

    if not args.coupon and args.flat is None:
        ap.print_help()


if __name__ == "__main__":
    main()
