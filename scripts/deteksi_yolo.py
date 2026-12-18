#!/usr/bin/env python3
"""Jalankan model YOLO pada folder frame -> CSV prediksi (untuk evaluasi frame-level)."""
import argparse
import csv
import sys
from pathlib import Path

import _interp
_interp.siapkan()

import cv2

AKAR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AKAR))
import config as C  # noqa: E402
import vision  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description="Prediksi YOLO per frame ke CSV")
    ap.add_argument("--frames", required=True, help="folder frame .jpg")
    ap.add_argument("--out", required=True, help="CSV keluaran")
    ap.add_argument("--model", default=C.YOLO_MODEL_PATH)
    ap.add_argument("--conf", type=float, default=C.CONF_MIN)
    ap.add_argument("--aspek-min", type=float, default=C.YOLO_ASPEK_MIN,
                    help="tolak kotak h/w di bawah ini (0 = tanpa saringan)")
    args = ap.parse_args(argv)

    det = vision.YoloDetector(path=args.model, aspek_min=args.aspek_min)
    daftar = sorted(Path(args.frames).glob("*.jpg"))
    if not daftar:
        sys.exit(f"tidak ada .jpg di {args.frames}")

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    jumlah = 0
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        penulis = csv.writer(f)
        penulis.writerow(["frame", "label", "x1", "y1", "x2", "y2", "skor"])
        for berkas in daftar:
            img = cv2.imread(str(berkas))
            if img is None:
                continue
            tinggi, lebar = img.shape[:2]
            for d in det.detect(img):
                if d.conf < args.conf:
                    continue
                x1 = int((d.cx - d.w / 2) * lebar)
                y1 = int((d.cy - d.h / 2) * tinggi)
                x2 = int((d.cx + d.w / 2) * lebar)
                y2 = int((d.cy + d.h / 2) * tinggi)
                penulis.writerow([berkas.stem, d.label, x1, y1, x2, y2,
                                  f"{d.conf:.3f}"])
                jumlah += 1
    print(f"{len(daftar)} frame -> {args.out} ({jumlah} kotak)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
