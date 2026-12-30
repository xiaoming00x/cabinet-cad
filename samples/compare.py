"""Compare a public reference STEP against our generator's assembly STEP.

Usage:
    python samples/compare.py --ref path/to/HYR44-43-23BB.stp --u 1 --depth 231
    python samples/compare.py --ref ... --u 2 --depth 330 --out samples/compare_result.json

Measures bounding box (X, Y, Z), solid count and validity on both sides,
then reports dimensional deltas. NOTE: a dimensional match does NOT imply
topological identity (extruded-aluminum cases vs folded sheet-metal U-channel).
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile

import cadquery as cq

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def measure(step_path):
    shape = cq.importers.importStep(step_path)
    solids = shape.solids().vals()
    bb = shape.val().BoundingBox()
    return {
        "solids": len(solids),
        "valid_solids": sum(1 for s in solids if s.isValid()),
        "bbox": [round(bb.xlen, 3), round(bb.ylen, 3), round(bb.zlen, 3)],
        "volume_mm3": round(sum(s.Volume() for s in solids), 1),
    }


def generate_ours(u, depth, out_dir):
    with open(os.path.join(ROOT, "params.json"), encoding="utf-8") as f:
        p = json.load(f)
    p["rack_u"] = u
    p["depth"] = depth
    p["part_name"] = f"CMP-{u}U-{int(depth)}"
    params_path = os.path.join(out_dir, "cmp_params.json")
    with open(params_path, "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False)
    subprocess.run(
        [sys.executable, os.path.join(ROOT, "generator.py"),
         "--params", params_path, "--out", out_dir],
        check=True, capture_output=True, text=True, encoding="utf-8"
    )
    return measure(os.path.join(out_dir, "assembly.step"))


def compare(ref, ours, tol=1.0):
    dims = ["width", "height", "depth"]
    deltas = [round(ours["bbox"][i] - ref["bbox"][i], 3) for i in range(3)]
    checks = [
        {"dim": dims[i], "ref": ref["bbox"][i], "ours": ours["bbox"][i],
         "delta": deltas[i], "ok": abs(deltas[i]) <= tol}
        for i in range(3)
    ]
    return {
        "tolerance_mm": tol,
        "checks": checks,
        "all_within_tol": all(c["ok"] for c in checks),
        "note": "包络尺寸比对通过不代表结构拓扑一致（型材拼装 vs 一体折弯钣金）",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default=None)
    ap.add_argument("--ref-bbox", nargs=3, type=float, default=None,
                    help="预 measurement 的包围盒 W H D（跳过大 STEP 的 B-Rep 导入）")
    ap.add_argument("--feet-offset", type=float, default=0.0,
                    help="参考件底部脚垫/凸出高度，比对时从参考高度中扣除")
    ap.add_argument("--u", type=int, required=True)
    ap.add_argument("--depth", type=float, required=True)
    ap.add_argument("--tol", type=float, default=1.0)
    ap.add_argument("--out", default=None)
    args = ap.parse_args()

    if args.ref:
        ref = measure(args.ref)
    elif args.ref_bbox:
        ref = {"bbox": list(args.ref_bbox), "solids": None,
               "valid_solids": None, "volume_mm3": None}
        ref["bbox"][1] = round(ref["bbox"][1] - args.feet_offset, 3)
    else:
        raise SystemExit("需要 --ref 或 --ref-bbox")
    with tempfile.TemporaryDirectory() as td:
        ours = generate_ours(args.u, args.depth, td)
    result = {
        "reference_file": os.path.basename(args.ref) if args.ref else "premeasured",
        "rack_u": args.u,
        "depth_mm": args.depth,
        "feet_offset_mm": args.feet_offset,
        "reference": ref,
        "ours": ours,
        "comparison": compare(ref, ours, args.tol),
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
