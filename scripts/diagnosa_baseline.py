#!/usr/bin/env python3
"""Diagnosa kenapa baseline gagal di satu sesi: warna atau bentuk/ukuran?

Untuk tiap kotak GT dihitung:
- `cov`  : persen piksel di dalam kotak GT yang lolos ambang HSV kelas itu
           (rendah = warna botol tidak kena ambang kalibrasi);
- `luas` : persen luas kontur terbesar yang lolos ambang terhadap luas frame
           (kecil = di bawah MIN_LUAS 0,4 %, biasanya botol jauh/redup);
- `aspek`: tinggi/lebar kotak kontur (di luar 1,15..4,5 akan dibuang).
Ini memisahkan penyebab warna dari penyebab geometri.
"""
import argparse
import statistics
import sys
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AKAR))
sys.path.insert(0, str(AKAR / "scripts"))

import _interp  # noqa: E402
_interp.siapkan()

import cv2  # noqa: E402
import numpy as np  # noqa: E402
import baseline_warna as B  # noqa: E402


def topeng(hsv, rentang):
    mask = np.zeros(hsv.shape[:2], np.uint8)
    for lo, hi in rentang:
        mask |= cv2.inRange(hsv, np.array(lo, np.uint8), np.array(hi, np.uint8))
    inti = np.ones((5, 5), np.uint8)
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, inti, iterations=1)
    return cv2.morphologyEx(mask, cv2.MORPH_CLOSE, inti, iterations=2)


def periksa(frame_path, label_path, warna):
    img = cv2.imread(str(frame_path))
    if img is None:
        return []
    tinggi, lebar = img.shape[:2]
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    luas_frame = tinggi * lebar
    keluar = []
    for nama, x1, y1, x2, y2 in B.baca_label_yolo(label_path, lebar, tinggi):
        if nama not in warna:
            continue
        mask = topeng(hsv, warna[nama])
        potong = mask[max(0, y1):y2, max(0, x1):x2]
        cov = float(potong.mean() / 255) if potong.size else 0.0
        kontur, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL,
                                     cv2.CHAIN_APPROX_SIMPLE)
        luas, aspek = 0.0, 0.0
        for k in kontur:
            a = cv2.contourArea(k)
            if a > luas:
                _, _, w, h = cv2.boundingRect(k)
                luas, aspek = a / luas_frame, (h / w if w else 0.0)
        keluar.append({"kelas": nama, "cov": cov, "luas": luas, "aspek": aspek})
    return keluar


def main(argv=None):
    ap = argparse.ArgumentParser(description="Diagnosa baseline per sesi")
    ap.add_argument("--frames", required=True)
    ap.add_argument("--label", required=True)
    ap.add_argument("--warna", default=str(AKAR / "data/uji/baseline/warna.json"))
    ap.add_argument("--batas", type=int, default=60)
    args = ap.parse_args(argv)

    warna = B.muat_warna(args.warna) if Path(args.warna).exists() else \
        B.WARNA_BAWAAN
    daftar = sorted(Path(args.frames).glob("*.jpg"))[:args.batas]
    if not daftar:
        sys.exit(f"tidak ada .jpg di {args.frames}")
    kumpul = {}
    for berkas in daftar:
        for r in periksa(berkas, Path(args.label) / (berkas.stem + ".txt"),
                         warna):
            kumpul.setdefault(r["kelas"], []).append(r)

    print(f"{Path(args.frames).name}: {len(daftar)} frame, "
          f"ambang {Path(args.warna).name if Path(args.warna).exists() else 'bawaan'}")
    for kelas, rows in sorted(kumpul.items()):
        cov = [r["cov"] for r in rows]
        luas = [r["luas"] for r in rows]
        aspek = [r["aspek"] for r in rows]
        lolos_luas = sum(1 for r in rows if r["luas"] >= B.MIN_LUAS)
        lolos_aspek = sum(1 for r in rows
                          if B.ASPEK_MIN <= r["aspek"] <= B.ASPEK_MAKS)
        print(f"  {kelas}: {len(rows)} kotak GT | cov tengah {statistics.median(cov):.2f} "
              f"| luas kontur tengah {statistics.median(luas) * 100:.2f}% "
              f"(lolos >= {B.MIN_LUAS * 100:.1f}%: {lolos_luas}/{len(rows)}) "
              f"| aspek tengah {statistics.median(aspek):.2f} "
              f"(lolos {B.ASPEK_MIN}..{B.ASPEK_MAKS}: {lolos_aspek}/{len(rows)})")
        if min(cov) < 0.15:
            print(f"     cov terendah {min(cov):.2f} — sebagian kotak GT hampir "
                  "tidak kena ambang warna")
    return 0


if __name__ == "__main__":
    sys.exit(main())
