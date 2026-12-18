#!/usr/bin/env python3
"""Grafik Fase D dalam SVG (tanpa matplotlib — jalan di Pi maupun laptop).

Keluaran di folder --dir/grafik (default):
  grafik_sukses.svg    success rate per sesi + CI Wilson 95% + garis agregat
  grafik_rmse.svg      boxplot RMSE cx per sesi + titik tiap trial
  grafik_deteksi.svg   F1 AI vs baseline per sesi
  grafik_cx.svg        jejak cx vs t satu trial (default S4-03)

Pemakaian:
    .venv/bin/python scripts/grafik.py --dir $D
    .venv/bin/python scripts/grafik.py --dir $D --contoh S5-07
"""
import argparse
import csv
import math
import statistics
import sys
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AKAR))
import config as C  # noqa: E402

W, H = 760, 440
KIRI, KANAN, ATAS, BAWAH = 70, 30, 40, 70
WARNA = ["#2b6cb0", "#c05621", "#2f855a", "#6b46c1", "#b83280"]


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def baca(path):
    if not Path(path).exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def angka(b, k):
    try:
        return float(b.get(k) or "")
    except ValueError:
        return None


def wilson(k, n, z=1.96):
    if not n:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


def kepala(judul, sub=""):
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
         f'viewBox="0 0 {W} {H}" font-family="DejaVu Sans, Arial, sans-serif">',
         f'<rect width="{W}" height="{H}" fill="#ffffff"/>',
         f'<text x="{KIRI}" y="24" font-size="16" font-weight="bold">{esc(judul)}</text>']
    if sub:
        s.append(f'<text x="{KIRI}" y="40" font-size="11" fill="#555">{esc(sub)}</text>')
    return s


def sumbu(s, ymin, ymax, ticks, label_y):
    x0, x1 = KIRI, W - KANAN
    y0, y1 = ATAS + 10, H - BAWAH

    def y(v):
        return y1 - (v - ymin) / (ymax - ymin) * (y1 - y0)

    for t in ticks:
        yy = y(t)
        s.append(f'<line x1="{x0}" y1="{yy:.1f}" x2="{x1}" y2="{yy:.1f}" '
                 f'stroke="#ddd" stroke-width="1"/>')
        s.append(f'<text x="{x0 - 8}" y="{yy + 4:.1f}" font-size="11" '
                 f'text-anchor="end" fill="#333">{t:g}</text>')
    s.append(f'<line x1="{x0}" y1="{y1}" x2="{x1}" y2="{y1}" stroke="#333"/>')
    s.append(f'<line x1="{x0}" y1="{y0}" x2="{x0}" y2="{y1}" stroke="#333"/>')
    s.append(f'<text transform="translate({18},{(y0 + y1) / 2}) rotate(-90)" '
             f'font-size="11" text-anchor="middle" fill="#333">{esc(label_y)}</text>')
    return y, x0, x1, y0, y1


def batang_y(s, label, nilai, ci, fmt="{:.0%}", agregat=None, judul="",
             sub="", ylabel="", ymax=1.0, ticks=None):
    s += kepala(judul, sub)
    y, x0, x1, y0, y1 = sumbu(s, 0.0, ymax, ticks or [0, 0.25, 0.5, 0.75, 1.0],
                              ylabel)
    n = len(label)
    lebar_sel = (x1 - x0) / max(1, n)
    lebar = lebar_sel * 0.55
    for i, (lb, v) in enumerate(zip(label, nilai)):
        cx = x0 + lebar_sel * (i + 0.5)
        h = y(0) - y(v)
        s.append(f'<rect x="{cx - lebar / 2:.1f}" y="{y(v):.1f}" '
                 f'width="{lebar:.1f}" height="{h:.1f}" fill="{WARNA[i % len(WARNA)]}" '
                 f'opacity="0.85"/>')
        if ci:
            lo, hi = ci[i]
            s.append(f'<line x1="{cx:.1f}" y1="{y(lo):.1f}" x2="{cx:.1f}" '
                     f'y2="{y(hi):.1f}" stroke="#222" stroke-width="1.5"/>')
            for yy in (y(lo), y(hi)):
                s.append(f'<line x1="{cx - 6:.1f}" y1="{yy:.1f}" x2="{cx + 6:.1f}" '
                         f'y2="{yy:.1f}" stroke="#222" stroke-width="1.5"/>')
        teks = fmt.format(v) if ci else fmt.format(v)
        s.append(f'<text x="{cx:.1f}" y="{y(hi if ci else v) - 8:.1f}" '
                 f'font-size="11" text-anchor="middle" fill="#222">{teks}</text>')
        s.append(f'<text x="{cx:.1f}" y="{y1 + 20:.1f}" font-size="12" '
                 f'text-anchor="middle">{esc(lb)}</text>')
    if agregat is not None:
        s.append(f'<line x1="{x0}" y1="{y(agregat):.1f}" x2="{x1}" '
                 f'y2="{y(agregat):.1f}" stroke="#444" stroke-dasharray="5 4"/>')
        s.append(f'<text x="{x1 - 4}" y="{y(agregat) - 6:.1f}" font-size="10" '
                 f'text-anchor="end" fill="#444">semua: {fmt.format(agregat)}</text>')
    s.append("</svg>")
    return "\n".join(s)


def boxplot(s, label, data, judul, sub, ylabel, ticks):
    semua = [x for d in data for x in d]
    ymax = max(semua) * 1.15 if semua else 1.0
    s += kepala(judul, sub)
    y, x0, x1, y0, y1 = sumbu(s, 0.0, ymax, ticks, ylabel)
    lebar_sel = (x1 - x0) / max(1, len(label))
    for i, (lb, d) in enumerate(zip(label, data)):
        if not d:
            continue
        d = sorted(d)
        q1 = statistics.quantiles(d, n=4)[0] if len(d) > 1 else d[0]
        q3 = statistics.quantiles(d, n=4)[2] if len(d) > 1 else d[0]
        med = statistics.median(d)
        cx = x0 + lebar_sel * (i + 0.5)
        wb = lebar_sel * 0.45
        s.append(f'<line x1="{cx:.1f}" y1="{y(min(d)):.1f}" x2="{cx:.1f}" '
                 f'y2="{y(max(d)):.1f}" stroke="#333"/>')
        s.append(f'<rect x="{cx - wb / 2:.1f}" y="{y(q3):.1f}" width="{wb:.1f}" '
                 f'height="{max(2, y(q1) - y(q3)):.1f}" fill="{WARNA[i % 5]}" '
                 f'opacity="0.35" stroke="{WARNA[i % 5]}"/>')
        s.append(f'<line x1="{cx - wb / 2:.1f}" y1="{y(med):.1f}" '
                 f'x2="{cx + wb / 2:.1f}" y2="{y(med):.1f}" stroke="{WARNA[i % 5]}" '
                 f'stroke-width="2"/>')
        for j, v in enumerate(d):
            dx = cx + ((j % 5) - 2) * 4
            s.append(f'<circle cx="{dx:.1f}" cy="{y(v):.1f}" r="2.5" '
                     f'fill="#222" opacity="0.6"/>')
        s.append(f'<text x="{cx:.1f}" y="{y1 + 20:.1f}" font-size="12" '
                 f'text-anchor="middle">{esc(lb)}</text>')
    s.append("</svg>")
    return "\n".join(s)


def grafik_cx(path, kode, keluar):
    baris = baca(path)
    titik = [(float(b["t_s"]), float(b["cx"])) for b in baris
             if b.get("state") == "DEKATI" and b.get("cx")]
    if not titik:
        return None
    kode = baris and kode
    s = kepala(f"Jejak cx saat DEKATI — {kode}",
               "pita = toleransi |cx-0,5| <= 0,10 (CX_TOLERANSI); "
               "0,5 = tengah frame")
    ylabel = "cx (0 kiri — 1 kanan)"
    y, x0, x1, y0, y1 = sumbu(s, 0.0, 1.0, [0, 0.25, 0.5, 0.75, 1.0], ylabel)

    def x(t):
        a, b = titik[0][0], titik[-1][0]
        return x0 + (t - a) / max(1e-9, b - a) * (x1 - x0)

    # pita tengah
    s.append(f'<rect x="{x0}" y="{y(0.5 + C.CX_TOLERANSI):.1f}" '
             f'width="{x1 - x0}" height="{y(0.5 - C.CX_TOLERANSI) - y(0.5 + C.CX_TOLERANSI):.1f}" '
             f'fill="#bee3f8" opacity="0.7"/>')
    s.append(f'<line x1="{x0}" y1="{y(0.5):.1f}" x2="{x1}" y2="{y(0.5):.1f}" '
             f'stroke="#3182ce" stroke-dasharray="4 4"/>')
    d = " ".join(f"{'M' if i == 0 else 'L'}{x(t):.1f},{y(c):.1f}"
                 for i, (t, c) in enumerate(titik))
    s.append(f'<path d="{d}" fill="none" stroke="#c53030" stroke-width="1.5"/>')
    s.append(f'<text x="{x(titik[-1][0]):.1f}" y="{y1 + 40:.1f}" font-size="11" '
             f'text-anchor="end" fill="#333">t = {titik[-1][0]:.0f} s</text>')
    s.append(f'<text x="{(x0 + x1) / 2:.1f}" y="{y1 + 40:.1f}" font-size="11" '
             f'text-anchor="middle" fill="#333">waktu sejak mulai (s)</text>')
    s.append("</svg>")
    Path(keluar).write_text("\n".join(s), encoding="utf-8")
    return keluar


def main(argv=None):
    ap = argparse.ArgumentParser(description="Grafik Fase D (SVG)")
    ap.add_argument("--dir", default=None)
    ap.add_argument("--contoh", default="S4-03", help="trial untuk grafik cx")
    args = ap.parse_args(argv)
    folder = Path(args.dir) if args.dir else next(
        (AKAR / d for d in ("data/uji", "hasil_pi/data/uji")
         if (AKAR / d / "tabel_kendali.csv").exists()), AKAR / "data/uji")
    kendali = baca(folder / "tabel_kendali.csv")
    if not kendali:
        sys.exit(f"{folder}/tabel_kendali.csv belum ada")
    keluar = folder / "grafik"
    keluar.mkdir(parents=True, exist_ok=True)

    sesi = sorted({b["sesi"] for b in kendali})
    data = {s: [b for b in kendali if b["sesi"] == s] for s in sesi}

    rate, ci = [], []
    for s in sesi:
        n = len(data[s])
        k = sum(1 for b in data[s] if str(b.get("sukses", "")).strip()
                not in ("", "0", "0.0"))
        rate.append(k / n if n else 0)
        ci.append(wilson(k, n))
    tot_n, tot_k = len(kendali), sum(1 for b in kendali
                                     if str(b.get("sukses", "")).strip()
                                     not in ("", "0", "0.0"))
    (keluar / "grafik_sukses.svg").write_text(batang_y(
        [], sesi, rate, ci, judul="Success rate per sesi",
        sub="batang = proporsi sukses; garis = CI Wilson 95%; n = 10 per sesi",
        ylabel="success rate", agregat=tot_k / tot_n if tot_n else 0),
        encoding="utf-8")

    rmse = {s: [angka(b, "rmse_cx") for b in data[s] if angka(b, "rmse_cx") is not None]
            for s in sesi}
    ys = [x for v in rmse.values() for x in v]
    ymax = max(ys) * 1.15 if ys else 0.3
    ticks = [0, round(ymax / 3, 2), round(2 * ymax / 3, 2), round(ymax, 2)]
    (keluar / "grafik_rmse.svg").write_text(boxplot(
        [], sesi, [rmse[s] for s in sesi],
        "RMSE cx saat DEKATI per sesi", "kotak = Q1–Q3, garis = median, titik = trial",
        "RMSE cx", ticks), encoding="utf-8")

    det = baca(folder / "tabel_deteksi.csv")
    if det:
        metode = ["ai", "baseline"]

        def f1(m, s):
            r = [d for d in det if d["metode"] == m and d["sesi"] == s]
            return float(r[0]["f1"]) if r else 0.0

        s = kepala("F1 deteksi per sesi: AI vs baseline",
                   "YOLO/ONNX vs ambang HSV; GT 630 kotak (451 frame)")
        y, x0, x1, y0, y1 = sumbu(s, 0.0, 1.0, [0, 0.25, 0.5, 0.75, 1.0], "F1")
        lebar_sel = (x1 - x0) / len(sesi)
        wb = lebar_sel * 0.32
        for i, ses in enumerate(sesi):
            for j, m in enumerate(metode):
                v = f1(m, ses)
                cx = x0 + lebar_sel * (i + 0.5) + (j - 0.5) * wb
                s.append(f'<rect x="{cx - wb / 2 + 2:.1f}" y="{y(v):.1f}" '
                         f'width="{wb - 4:.1f}" height="{y(0) - y(v):.1f}" '
                         f'fill="{["#2b6cb0", "#c05621"][j]}" opacity="0.85"/>')
                s.append(f'<text x="{cx:.1f}" y="{y(v) - 4:.1f}" font-size="9" '
                         f'text-anchor="middle">{v:.2f}</text>')
            s.append(f'<text x="{x0 + lebar_sel * (i + 0.5):.1f}" y="{y1 + 20:.1f}" '
                     f'font-size="12" text-anchor="middle">{ses}</text>')
        s.append(f'<rect x="{x1 - 150}" y="{ATAS + 16}" width="10" height="10" fill="#2b6cb0"/>'
                 f'<text x="{x1 - 135}" y="{ATAS + 25}" font-size="11">AI (YOLO)</text>')
        s.append(f'<rect x="{x1 - 150}" y="{ATAS + 32}" width="10" height="10" fill="#c05621"/>'
                 f'<text x="{x1 - 135}" y="{ATAS + 41}" font-size="11">baseline (HSV)</text>')
        s.append("</svg>")
        (keluar / "grafik_deteksi.svg").write_text("\n".join(s), encoding="utf-8")

    cxfile = grafik_cx(folder / f"{args.contoh}.csv", args.contoh,
                       keluar / "grafik_cx.svg")
    for p in sorted(keluar.glob("*.svg")):
        print("->", p)
    if cxfile is None:
        print(f"(grafik cx dilewati: {args.contoh}.csv tidak ada/tanpa DEKATI)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
