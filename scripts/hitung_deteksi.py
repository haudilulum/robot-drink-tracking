#!/usr/bin/env python3
"""Hitung precision/recall/F1 deteksi dari CSV prediksi + label YOLO.

Prediksi (CSV): frame,label,x1,y1,x2,y2,skor   (piksel)
Label GT (YOLO): cls cx cy w h  ternormalisasi; nama kelas dari config.YOLO_KELAS
"""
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


def baca_gt(folder, daftar_frame, ukuran):
    """{frame: [(nama, x1, y1, x2, y2)]}"""
    hasil = {}
    for nama in daftar_frame:
        lebar, tinggi = ukuran[nama]
        kotak = []
        berkas = Path(folder) / (nama + ".txt")
        if berkas.exists():
            for baris in berkas.read_text(encoding="utf-8").splitlines():
                bagian = baris.split()
                if len(bagian) < 5:
                    continue
                i = int(float(bagian[0]))
                if i >= len(C.YOLO_KELAS):
                    continue
                cx, cy, w, h = (float(v) for v in bagian[1:5])
                kotak.append((C.YOLO_KELAS[i],
                              (cx - w / 2) * lebar, (cy - h / 2) * tinggi,
                              (cx + w / 2) * lebar, (cy + h / 2) * tinggi))
        hasil[nama] = kotak
    return hasil


def baca_pred(path, daftar_frame):
    hasil = {nama: [] for nama in daftar_frame}
    with open(path, newline="", encoding="utf-8") as f:
        for baris in csv.DictReader(f):
            if baris["frame"] in hasil:
                hasil[baris["frame"]].append(
                    (baris["label"], float(baris["x1"]), float(baris["y1"]),
                     float(baris["x2"]), float(baris["y2"]), float(baris["skor"])))
    for daftar in hasil.values():
        daftar.sort(key=lambda d: d[5], reverse=True)
    return hasil


def iou(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    if x2 <= x1 or y2 <= y1:
        return 0.0
    inter = (x2 - x1) * (y2 - y1)
    luas_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    luas_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    return inter / (luas_a + luas_b - inter + 1e-9)


def cocokkan(gt, pred, ambang):
    """Greedy: prediksi skor tertinggi dipasangkan ke GT ber-IoU terbaik."""
    dipakai = set()
    tp = 0
    for p in pred:
        terbaik, indeks = 0.0, None
        for i, g in enumerate(gt):
            if i in dipakai or g[0] != p[0]:
                continue
            nilai = iou(p[1:5], g[1:5])
            if nilai > terbaik:
                terbaik, indeks = nilai, i
        if indeks is not None and terbaik >= ambang:
            dipakai.add(indeks)
            tp += 1
    return tp, len(pred) - tp, len(gt) - tp   # tp, fp, fn


def skor(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f


def main(argv=None):
    ap = argparse.ArgumentParser(description="Metrik deteksi per sesi & per blok")
    ap.add_argument("--frames", required=True, help="folder frame .jpg")
    ap.add_argument("--label", required=True, help="folder label YOLO (.txt)")
    ap.add_argument("--pred", action="append", required=True, metavar="NAMA=CSV",
                    help="boleh diulang: baseline=..., ai=...")
    ap.add_argument("--iou", type=float, default=0.5)
    ap.add_argument("--blok", type=int, default=10,
                    help="bagi frame jadi N blok berurutan (0 = tanpa blok)")
    ap.add_argument("--out", default=None, help="CSV ringkasan per sesi (append)")
    ap.add_argument("--out-trial", default=None, help="CSV per blok (baris trial)")
    ap.add_argument("--sesi", default=None, help="nama sesi; default: nama folder")
    args = ap.parse_args(argv)

    sesi = args.sesi or Path(args.frames).resolve().name
    daftar = sorted(p.stem for p in Path(args.frames).glob("*.jpg"))
    if not daftar:
        sys.exit(f"tidak ada .jpg di {args.frames}")

    ukuran = {}
    for nama in daftar:
        img = cv2.imread(str(Path(args.frames) / (nama + ".jpg")))
        if img is not None:
            ukuran[nama] = (img.shape[1], img.shape[0])
    daftar = [n for n in daftar if n in ukuran]
    gt = baca_gt(args.label, daftar, ukuran)

    hasil = []
    for item in args.pred:
        nama_metode, path = item.split("=", 1)
        pred = baca_pred(path, daftar)
        tp = fp = fn = 0
        per_kelas = {k: [0, 0, 0] for k in C.YOLO_KELAS}
        for nama in daftar:
            t, f, n = cocokkan(gt[nama], pred[nama], args.iou)
            tp += t
            fp += f
            fn += n
            for k in C.YOLO_KELAS:
                g = [b for b in gt[nama] if b[0] == k]
                p = [b for b in pred[nama] if b[0] == k]
                t2, f2, n2 = cocokkan(g, p, args.iou)
                per_kelas[k][0] += t2
                per_kelas[k][1] += f2
                per_kelas[k][2] += n2
        p, r, f1 = skor(tp, fp, fn)
        baris = [sesi, nama_metode, len(daftar), tp, fp, fn,
                 f"{p:.4f}", f"{r:.4f}", f"{f1:.4f}"]
        hasil.append(baris)
        print(f"{sesi:>4} {nama_metode:>9}: P={p:.3f} R={r:.3f} F1={f1:.3f} "
              f"(TP={tp} FP={fp} FN={fn})")
        for k, (tk, fk, nk) in per_kelas.items():
            pk, rk, fk1 = skor(tk, fk, nk)
            print(f"        {k:>5}: P={pk:.3f} R={rk:.3f} F1={fk1:.3f}")

        if args.out_trial and args.blok > 1:
            ukuran_blok = max(1, len(daftar) // args.blok)
            with open(args.out_trial, "a", newline="", encoding="utf-8") as f:
                penulis = csv.writer(f)
                if f.tell() == 0:
                    penulis.writerow(["trial", "sesi", "metode", "blok", "frame",
                                      "tp", "fp", "fn", "precision", "recall", "f1"])
                for b in range(args.blok):
                    potong = daftar[b * ukuran_blok:(b + 1) * ukuran_blok]
                    if not potong:
                        break
                    t = f2 = n = 0
                    for nama in potong:
                        a, b_, c_ = cocokkan(gt[nama], pred[nama], args.iou)
                        t += a
                        f2 += b_
                        n += c_
                    p_b, r_b, f_b = skor(t, f2, n)
                    penulis.writerow([f"{sesi}-{b + 1:02d}", sesi, nama_metode,
                                      b + 1, len(potong), t, f2, n,
                                      f"{p_b:.4f}", f"{r_b:.4f}", f"{f_b:.4f}"])

    if args.out:
        berkas = Path(args.out)
        berkas.parent.mkdir(parents=True, exist_ok=True)
        baru = not berkas.exists()
        with open(berkas, "a", newline="", encoding="utf-8") as f:
            penulis = csv.writer(f)
            if baru:
                penulis.writerow(["sesi", "metode", "frame", "tp", "fp", "fn",
                                  "precision", "recall", "f1"])
            penulis.writerows(hasil)
        print(f"ringkasan ditambahkan ke {berkas}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
