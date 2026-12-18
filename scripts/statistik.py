#!/usr/bin/env python3
"""Statistik Fase D: success rate + CI Wilson, RMSE mean/SD + CI bootstrap,
rincian penyebab kegagalan, dan tabel deteksi AI vs baseline.

Masukan (di folder --dir, default data/uji atau hasil_pi/data/uji):
  tabel_kendali.csv  (hitung_trial.py)
  hasil_trial.csv    (isi_hasil_trial.py; kolom catatan dipakai untuk rincian)
  tabel_deteksi.csv  (hitung_deteksi.py; boleh tidak ada -> dilewati)

Keluaran: ringkasan_statistik.md (markdown siap tempel) + ringkasan konsol.

Pemakaian:
    .venv/bin/python scripts/statistik.py --dir $D
    .venv/bin/python scripts/statistik.py --dir $D --bootstrap 10000 --seed 42
"""
import argparse
import csv
import math
import random
import statistics
import sys
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent


def wilson(k, n, z=1.96):
    """CI 95% proporsi (Wilson) — valid untuk n kecil."""
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    tengah = (p + z * z / (2 * n)) / d
    lebar = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0.0, tengah - lebar), min(1.0, tengah + lebar)


def bootstrap_mean(xs, rng, n=10000):
    """CI 95% bootstrap persentil untuk mean."""
    xs = [x for x in xs if x is not None]
    if not xs:
        return None, None
    N = len(xs)
    means = sorted(sum(xs[rng.randrange(N)] for _ in range(N)) / N
                   for _ in range(n))
    return means[int(0.025 * n)], means[int(0.975 * n)]


def baca_csv(path):
    if not Path(path).exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def angka(b, kunci):
    try:
        return float(b.get(kunci) or "")
    except ValueError:
        return None


def penyebab(catatan):
    c = (catatan or "").lower()
    if "tanpa syarat dekat" in c:
        return "berhenti palsu (botol jauh)"
    if "dihentikan tombol" in c:
        return "diputus tombol"
    if "rintangan" in c:
        return "rintangan"
    if "timeout dekati" in c:
        return "timeout 30 s di DEKATI"
    if "tidak pernah dekati" in c:
        return "tidak pernah DEKATI"
    if "belum berhenti" in c:
        return "waktu habis 60 s"
    if c.startswith("auto:") and ("ultrasonik" in c or "lebar" in c
                                  or "verifikasi" in c):
        return None
    return "lain"


def main(argv=None):
    ap = argparse.ArgumentParser(description="Statistik Fase D")
    ap.add_argument("--dir", default=None)
    ap.add_argument("--bootstrap", type=int, default=10000)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default=None)
    args = ap.parse_args(argv)

    folder = Path(args.dir) if args.dir else next(
        (AKAR / d for d in ("data/uji", "hasil_pi/data/uji")
         if (AKAR / d / "tabel_kendali.csv").exists()),
        AKAR / "data/uji")
    kendali = baca_csv(folder / "tabel_kendali.csv")
    if not kendali:
        sys.exit(f"{folder}/tabel_kendali.csv belum ada — jalankan hitung_trial.py")
    hasil = {b["trial"]: b for b in baca_csv(folder / "hasil_trial.csv")}
    rng = random.Random(args.seed)

    baris = []
    sesi = sorted({b["sesi"] for b in kendali})

    def ringkas(sub):
        n = len(sub)
        k = sum(1 for b in sub if str(b.get("sukses", "")).strip() not in
                ("", "0", "0.0"))
        lo, hi = wilson(k, n)
        rmse = [angka(b, "rmse_cx") for b in sub]
        rmse = [x for x in rmse if x is not None]
        blo, bhi = bootstrap_mean(rmse, rng, args.bootstrap)
        dek = [angka(b, "detik_dekati") for b in sub]
        dek = [x for x in dek if x is not None]
        tot = [angka(b, "durasi_s") for b in sub]
        tot = [x for x in tot if x is not None]
        m = statistics.mean(rmse) if rmse else float("nan")
        sd = statistics.stdev(rmse) if len(rmse) > 1 else 0.0
        return {"n": n, "k": k, "rate": (k / n if n else 0), "lo": lo,
                "hi": hi, "rmse": m, "sd": sd, "blo": blo, "bhi": bhi,
                "dek": statistics.mean(dek) if dek else float("nan"),
                "tot": statistics.mean(tot) if tot else float("nan")}

    def fmt_pct(x):
        return f"{100 * x:.0f}%"

    baris.append("| Sesi | n | Sukses | Rate | CI 95% (Wilson) | "
                 "RMSE cx | SD | CI 95% (bootstrap) | dekati (s) | total (s) |")
    baris.append("|---|---|---|---|---|---|---|---|---|---|")
    semua = []
    for s in sesi:
        sub = [b for b in kendali if b["sesi"] == s]
        semua += sub
        r = ringkas(sub)
        baris.append(
            f"| {s} | {r['n']} | {r['k']} | {fmt_pct(r['rate'])} | "
            f"{fmt_pct(r['lo'])}–{fmt_pct(r['hi'])} | "
            f"{r['rmse']:.4f} | {r['sd']:.4f} | "
            f"{r['blo']:.4f}–{r['bhi']:.4f} | {r['dek']:.1f} | "
            f"{r['tot']:.1f} |")
    r = ringkas(semua)
    baris.append(
        f"| **Semua** | {r['n']} | {r['k']} | {fmt_pct(r['rate'])} | "
        f"{fmt_pct(r['lo'])}–{fmt_pct(r['hi'])} | {r['rmse']:.4f} | "
        f"{r['sd']:.4f} | {r['blo']:.4f}–{r['bhi']:.4f} | {r['dek']:.1f} | "
        f"{r['tot']:.1f} |")

    # Rincian penyebab kegagalan dari kolom catatan
    hitung = {}
    for b in kendali:
        if str(b.get("sukses", "")).strip() not in ("", "0", "0.0"):
            continue
        cat = (hasil.get(b["trial"], {}) or {}).get("catatan", "")
        p = penyebab(cat) or "lain"
        hitung[p] = hitung.get(p, 0) + 1

    baris.append("")
    baris.append("**Penyebab kegagalan** (dari kolom `catatan`):")
    baris.append("")
    for k in sorted(hitung, key=lambda k: -hitung[k]):
        baris.append(f"- {k}: {hitung[k]}")

    # Tabel deteksi
    det = baca_csv(folder / "tabel_deteksi.csv")
    if det:
        baris.append("")
        baris.append("**Deteksi per sesi** (TP/FP/FN, P/R/F1):")
        baris.append("")
        baris.append("| Sesi | Metode | TP | FP | FN | P | R | F1 |")
        baris.append("|---|---|---|---|---|---|---|---|")
        for d in det:
            baris.append(
                f"| {d['sesi']} | {d['metode']} | {d['tp']} | {d['fp']} | "
                f"{d['fn']} | {float(d['precision']):.3f} | "
                f"{float(d['recall']):.3f} | {float(d['f1']):.3f} |")
        for metode in sorted({d["metode"] for d in det}):
            sub = [d for d in det if d["metode"] == metode]
            tp = sum(int(d["tp"]) for d in sub)
            fp = sum(int(d["fp"]) for d in sub)
            fn = sum(int(d["fn"]) for d in sub)
            p = tp / (tp + fp) if tp + fp else 0.0
            r2 = tp / (tp + fn) if tp + fn else 0.0
            f1 = 2 * p * r2 / (p + r2) if p + r2 else 0.0
            baris.append(f"| **Semua** | {metode} | {tp} | {fp} | {fn} | "
                         f"{p:.3f} | {r2:.3f} | {f1:.3f} |")

    teks = "\n".join(baris)
    out = Path(args.out) if args.out else folder / "ringkasan_statistik.md"
    out.write_text(teks + "\n", encoding="utf-8")
    print(teks)
    print(f"\n-> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
