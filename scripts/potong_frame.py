#!/usr/bin/env python3
"""Potong video sesi jadi frame .jpg dengan interval tetap (untuk anotasi/evaluasi)."""
import argparse
import sys
from pathlib import Path

import _interp
_interp.siapkan()

import cv2


def main(argv=None):
    ap = argparse.ArgumentParser(description="Ekstrak frame dari video sesi")
    ap.add_argument("--video", required=True)
    ap.add_argument("--out", required=True, help="folder keluaran frame")
    ap.add_argument("--interval", type=float, default=2.0,
                    help="jarak antar frame (detik); jangan diubah setelah anotasi")
    ap.add_argument("--maks", type=int, default=120)
    args = ap.parse_args(argv)

    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        sys.exit(f"tidak bisa membuka {args.video}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    langkah = max(1, int(round(fps * args.interval)))
    folder = Path(args.out)
    folder.mkdir(parents=True, exist_ok=True)

    nomor = keluar = 0
    while keluar < args.maks:
        ok, frame = cap.read()
        if not ok:
            break
        if nomor % langkah == 0:
            keluar += 1
            cv2.imwrite(str(folder / f"frame_{keluar:04d}.jpg"), frame)
        nomor += 1
    cap.release()
    print(f"{keluar} frame -> {folder} (fps video {fps:.1f}, tiap {args.interval} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
