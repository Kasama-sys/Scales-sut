"""
วิเคราะห์ข้อมูล calibrate จาก CSV ที่ได้จาก calib_gui.py (หรือ collect_backup.py)

วิธีใช้:
    python tools/analyze.py data/calib_20261113_1530.csv
    python tools/analyze.py data/*.csv          # รวมหลายไฟล์

ผลลัพธ์ (โฟลเดอร์ results/):
    <ชื่อไฟล์>_report.txt  สรุปสมการ ค่าความแม่นยำ และโค้ดสำหรับ firmware
    <ชื่อไฟล์>_plot.png    กราฟ raw vs น้ำหนัก และ error แต่ละรอบ

โมเดล:  raw = SCALE * grams + OFFSET   ->   grams = (raw - OFFSET) / SCALE
"""

import argparse
import datetime
import glob
import json
import sys
from pathlib import Path

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    import pandas as pd
except ImportError:
    sys.exit("ยังไม่ได้ติดตั้งไลบรารี -> รัน: pip install -r requirements.txt")


def load(paths):
    files = []
    for p in paths:
        files.extend(glob.glob(p) or [p])
    frames = [pd.read_csv(f) for f in files]
    df = pd.concat(frames, ignore_index=True)
    return df, files


def analyze(df: pd.DataFrame):
    x = df["actual_g"].to_numpy(float)
    y = df["raw_mean"].to_numpy(float)

    scale, offset = np.polyfit(x, y, 1)
    y_fit = scale * x + offset
    ss_res = np.sum((y - y_fit) ** 2)
    ss_tot = np.sum((y - y.mean()) ** 2)
    r2 = 1 - ss_res / ss_tot

    df = df.copy()
    df["pred_g"] = (df["raw_mean"] - offset) / scale
    df["err_g"] = df["pred_g"] - df["actual_g"]

    per_step = df.groupby("target_g").agg(
        actual_g=("actual_g", "mean"),
        n=("err_g", "size"),
        pred_g=("pred_g", "mean"),
        mean_err_g=("err_g", "mean"),
        repeat_sd_g=("pred_g", "std"),
        max_abs_err_g=("err_g", lambda e: e.abs().max()),
    ).reset_index()

    fs = df["actual_g"].max()
    rmse = float(np.sqrt(np.mean(df["err_g"] ** 2)))
    max_err = float(df["err_g"].abs().max())
    nonlin = float(per_step["mean_err_g"].abs().max() / fs * 100) if fs > 0 else float("nan")
    repeat = float(per_step["repeat_sd_g"].max())

    # เทียบกับโมเดลกำลังสอง (เผื่อ load cell ไม่เป็นเส้นตรง)
    c2, c1, c0 = np.polyfit(y, x, 2)
    rmse_quad = float(np.sqrt(np.mean((c2 * y ** 2 + c1 * y + c0 - x) ** 2)))

    return dict(
        df=df, per_step=per_step, scale=scale, offset=offset, r2=r2,
        fs=fs, rmse=rmse, max_err=max_err, nonlin=nonlin, repeat=repeat,
        quad=(c2, c1, c0), rmse_quad=rmse_quad,
        unstable=int((df["stable"] == 0).sum()) if "stable" in df else 0,
    )


def report(res, files) -> str:
    ps = res["per_step"]
    lines = []
    lines.append("LOAD CELL CALIBRATION REPORT")
    lines.append("=" * 64)
    lines.append("ไฟล์ข้อมูล: " + ", ".join(Path(f).name for f in files))
    lines.append(f"จำนวนจุดข้อมูล: {len(res['df'])}   ช่วงน้ำหนัก: 0 - {res['fs']:.1f} g")
    if res["unstable"]:
        lines.append(f"คำเตือน: มี {res['unstable']} รอบที่ค่าไม่นิ่งตอนอ่าน")
    lines.append("")
    lines.append("สมการ (linear):  raw = SCALE * g + OFFSET")
    lines.append(f"  SCALE  = {res['scale']:.4f} counts/g")
    lines.append(f"  OFFSET = {res['offset']:.2f} counts")
    lines.append(f"  R^2    = {res['r2']:.6f}")
    lines.append("")
    lines.append("ความแม่นยำ (หลังแปลงเป็นกรัม)")
    lines.append(f"  RMSE                     = {res['rmse']:.2f} g")
    lines.append(f"  Error สูงสุด              = {res['max_err']:.2f} g")
    lines.append(f"  Non-linearity            = {res['nonlin']:.3f} % FS")
    lines.append(f"  Repeatability (SD สูงสุด) = {res['repeat']:.2f} g")
    lines.append(f"  RMSE ถ้าใช้สมการกำลังสอง  = {res['rmse_quad']:.2f} g")
    lines.append("")
    lines.append("ผลแต่ละ step (g)")
    lines.append(f"{'target':>7} {'actual':>9} {'n':>3} {'pred':>9} {'mean_err':>9} {'SD':>7} {'max|err|':>9}")
    for _, r in ps.iterrows():
        sd = r["repeat_sd_g"] if pd.notna(r["repeat_sd_g"]) else 0.0
        lines.append(
            f"{r['target_g']:>7.0f} {r['actual_g']:>9.1f} {int(r['n']):>3} {r['pred_g']:>9.1f} "
            f"{r['mean_err_g']:>9.2f} {sd:>7.2f} {r['max_abs_err_g']:>9.2f}"
        )
    lines.append("")
    lines.append("ค่าสำหรับใส่ใน firmware:")
    lines.append(f"  const float CAL_SCALE  = {res['scale']:.4f};   // counts per gram")
    lines.append(f"  const float CAL_OFFSET = {res['offset']:.2f};  // raw at 0 g (ใช้ tare ตอนเปิดเครื่องแทนได้)")
    lines.append("  float grams = (raw - CAL_OFFSET) / CAL_SCALE;")
    return "\n".join(lines)


def plot(res, path: Path):
    df, ps = res["df"], res["per_step"]
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(9, 9))

    xs = np.linspace(0, res["fs"], 100)
    ax1.scatter(df["actual_g"], df["raw_mean"], s=14, label="measured")
    ax1.plot(xs, res["scale"] * xs + res["offset"], "r-",
             label=f"fit: raw = {res['scale']:.2f}·g + {res['offset']:.0f}  (R²={res['r2']:.5f})")
    ax1.set_xlabel("Reference weight (g)")
    ax1.set_ylabel("HX711 raw (counts)")
    ax1.set_title("Load cell calibration")
    ax1.grid(alpha=0.3)
    ax1.legend()

    ax2.scatter(df["actual_g"], df["err_g"], s=14, alpha=0.6, label="each round")
    ax2.errorbar(ps["actual_g"], ps["mean_err_g"], yerr=ps["repeat_sd_g"].fillna(0),
                 fmt="o-", color="C3", capsize=4, label="step mean ± SD")
    ax2.axhline(0, color="k", lw=0.8)
    ax2.set_xlabel("Reference weight (g)")
    ax2.set_ylabel("Error (g)")
    ax2.set_title(f"Error after calibration   RMSE = {res['rmse']:.2f} g,  max = {res['max_err']:.2f} g")
    ax2.grid(alpha=0.3)
    ax2.legend()

    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description="วิเคราะห์ข้อมูล calibrate load cell")
    ap.add_argument("csv", nargs="+", help="ไฟล์ CSV จาก calib_gui.py หรือ collect_backup.py")
    ap.add_argument("--out-dir", default=str(Path(__file__).resolve().parent.parent / "results"))
    args = ap.parse_args()

    df, files = load(args.csv)
    if df["actual_g"].nunique() < 2:
        sys.exit("ต้องมีข้อมูลอย่างน้อย 2 น้ำหนักที่ต่างกันจึงจะคำนวณได้")

    res = analyze(df)
    text = report(res, files)
    print(text)

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = Path(files[0]).stem if len(files) == 1 else "combined"
    (out_dir / f"{stem}_report.txt").write_text(text, encoding="utf-8")
    plot(res, out_dir / f"{stem}_plot.png")

    # ค่าล่าสุดสำหรับ calib_gui.py ใช้แปลง raw เป็นกรัม
    cal = {
        "scale": float(res["scale"]),
        "offset": float(res["offset"]),
        "r2": float(res["r2"]),
        "rmse_g": res["rmse"],
        "source": [Path(f).name for f in files],
        "created": datetime.datetime.now().isoformat(timespec="seconds"),
    }
    (out_dir / "calibration.json").write_text(json.dumps(cal, indent=2), encoding="utf-8")

    print(f"\nบันทึกผลที่: {out_dir / (stem + '_report.txt')}")
    print(f"กราฟ:       {out_dir / (stem + '_plot.png')}")
    print(f"ค่า calibrate: {out_dir / 'calibration.json'}")


if __name__ == "__main__":
    main()
