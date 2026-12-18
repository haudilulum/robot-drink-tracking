#!/usr/bin/env python3
"""Hitung metrik kendali dari CSV `main.py --log` per trial.

Keluaran per trial: jumlah frame DEKATI, RMSE cx, waktu DEKATI, durasi total,
hasil (dari hasil_trial.csv bila ada). Ringkasan per skenario: mean ± SD.
"""
import argparse
import csv
import math
import statistics
import sys
from pathlib import Path


def baca_hasil(path):
    """{trial: sukses(0/1)} dari hasil_trial.csv (opsional)."""
    if not path or not Path(path).exists():
        return {}
    hasil = {}
    with open(path, newline="", encoding="utf-8") as f:
        for b in csv.DictReader(f):
            kode = (b.get("trial") or b.get("kode") or "").strip()
            if kode:
                try:
                    hasil[kode] = int(float(b.get("sukses", "")))
                except ValueError:
                    pass
    return hasil


def satu_trial(path):
    t_dekati = []
    err = []
    t_akhir = 0.0
    with open(path, newline="", encoding="utf-8") as f:
        for b in csv.DictReader(f):
            try:
                t = float(b["t_s"])
            except (KeyError, ValueError):
                continue
            t_akhir = max(t_akhir, t)
            if b.get("state") == "DEKATI":
                t_dekati.append(t)
                if b.get("cx"):
                    err.append(float(b["cx"]) - 0.5)
    rmse = math.sqrt(sum(e * e for e in err) / len(err)) if err else None
    lama = (t_dekati[-1] - t_dekati[0]) if len(t_dekati) > 1 else 0.0
    return {
        "frame_dekati": len(t_dekati),
        "rmse_cx": rmse,
        "detik_dekati": lama,
        "durasi_s": t_akhir,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Metrik kendali dari log trial")
    ap.add_argument("--dir", default="data/uji", help="folder CSV trial")
    ap.add_argument("--pola", default="S*-*.csv", help="pola nama berkas")
    ap.add_argument("--hasil", default="data/uji/hasil_trial.csv",
                    help="ringkasan manual (trial,sukses,...); boleh kosong")
    ap.add_argument("--out", default="data/uji/tabel_kendali.csv")
    args = ap.parse_args(argv)

    daftar = sorted(Path(args.dir).glob(args.pola))
    if not daftar:
        sys.exit(f"tidak ada {args.pola} di {args.dir}")
    hasil = baca_hasil(args.hasil)

    baris = []
    for berkas in daftar:
        kode = berkas.stem
        m = satu_trial(berkas)
        baris.append([kode, kode.split("-")[0], m["frame_dekati"],
                      "" if m["rmse_cx"] is None else f"{m['rmse_cx']:.4f}",
                      f"{m['detik_dekati']:.1f}", f"{m['durasi_s']:.1f}",
                      hasil.get(kode, "")])

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as f:
        penulis = csv.writer(f)
        penulis.writerow(["trial", "sesi", "frame_dekati", "rmse_cx",
                          "detik_dekati", "durasi_s", "sukses"])
        penulis.writerows(baris)

    print(f"{len(baris)} trial -> {out}")
    per_skenario = {}
    for b in baris:
        per_skenario.setdefault(b[1], []).append(b)
    print(f"{'sesi':>5} {'n':>3} {'RMSE':>7} {'SD':>7} {'dekati':>7} "
          f"{'total':>6} {'sukses':>7}")
    for sesi, isi in sorted(per_skenario.items()):
        rm = [float(b[3]) for b in isi if b[3] != ""]
        lama = [float(b[4]) for b in isi]           # detik di state DEKATI
        total = [float(b[5]) for b in isi]          # durasi seluruh log
        sukses = [b[6] for b in isi if b[6] != ""]
        rata = f"{statistics.mean(rm):.4f}" if rm else "-"
        sd = f"{statistics.stdev(rm):.4f}" if len(rm) > 1 else "-"
        persen = (f"{100 * sum(sukses) / len(sukses):.0f}%"
                  if sukses else "-")
        print(f"{sesi:>5} {len(isi):>3} {rata:>7} {sd:>7} "
              f"{statistics.mean(lama):>7.1f} "
              f"{statistics.mean(total):>6.1f} {persen:>7}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
