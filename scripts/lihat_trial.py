#!/usr/bin/env python3
"""Ringkas satu CSV log `main.py --log` per segmen state.

Untuk tiap segmen (state yang sama berturut-turut) dicetak: rentang waktu,
jumlah baris, dan baris terakhirnya (cx, w, jarak_cm, duty). Ini yang
diperlukan untuk tahu kenapa robot berhenti: `sampai()` (berhenti di 20-25 cm),
`TIMEOUT_DEKATI_S` 30 s, rintangan, atau tombol ditekan lagi.

Pemakaian:
    .venv/bin/python scripts/lihat_trial.py --dir hasil_pi/data/uji S4-05 S4-06
"""
import argparse
import csv
import sys
from pathlib import Path


def segmen(baris):
    hasil = []
    for b in baris:
        if not hasil or hasil[-1]["state"] != b["state"]:
            hasil.append({"state": b["state"], "awal": b, "akhir": b,
                          "n": 1})
        else:
            hasil[-1]["akhir"] = b
            hasil[-1]["n"] += 1
    return hasil


def baca(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def cetak(kode, baris):
    print(f"== {kode}: {len(baris)} baris, akhir t={baris[-1]['t_s']} "
          f"state={baris[-1]['state']}")
    for s in segmen(baris):
        a, z = s["awal"], s["akhir"]
        print(f"  {s['state']:6} t={a['t_s']:>7}..{z['t_s']:<7} n={s['n']:<4} "
              f"target={a.get('target') or '-':5} "
              f"akhir: cx={z.get('cx') or '-':6} w={z.get('w') or '-':6} "
              f"jarak={z.get('jarak_cm') or '-':5} "
              f"pwm={z.get('pwm_kiri') or '-'}/{z.get('pwm_kanan') or '-'}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Ringkas segmen state CSV log")
    ap.add_argument("--dir", default="hasil_pi/data/uji")
    ap.add_argument("kode", nargs="+", help="kode trial, mis. S4-05")
    args = ap.parse_args(argv)
    for kode in args.kode:
        p = Path(args.dir) / f"{kode}.csv"
        if not p.exists():
            print(f"!! {p} tidak ada")
            continue
        cetak(kode, baca(p))
    return 0


if __name__ == "__main__":
    sys.exit(main())
