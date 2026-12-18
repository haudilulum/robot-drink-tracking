#!/usr/bin/env python3
"""Label otomatis (pre-label) frame pengujian memakai model YOLO.

Model menebak kotak tiap frame lalu menulis berkas label format YOLO
(`kelas cx cy w h`, ternormalisasi) yang langsung bisa dibuka di labelImg.
Hasilnya **DRAF** — wajib diperiksa dan dikoreksi manual sebelum dipakai
sebagai ground truth. Alasannya: kalau label dibuat oleh model yang sama
dengan yang dinilai, kesalahan model ikut menjadi "kunci jawaban" dan
precision/recall jadi terlalu bagus (bias evaluasi).

Supaya pemeriksaan cepat, skrip ini juga menulis:
  _periksa.csv   satu baris per frame: jumlah kotak, skor terendah, status
                 (PERIKSA = skor rendah/kosong/kotak terpotong -> buka dulu)
  _pratinjau/    gambar berkotak (opsional, --pratinjau)
  classes.txt    urutan kelas untuk labelImg (0=fanta, 1=teh)

Berkas label yang sudah ada TIDAK ditimpa (bisa jadi sudah dikoreksi manual);
pakai --timpa kalau memang ingin mengulang.

Contoh:
    python3 scripts/label_otomatis.py --frames data/uji/frame/S1 \\
        --out data/uji/label/S1 --pratinjau
    for s in S1 S2 S3 S4 S5; do
      python3 scripts/label_otomatis.py --frames data/uji/frame/$s \\
        --out data/uji/label/$s
    done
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
import vision  # noqa: E402

EKSTENSI = (".jpg", ".jpeg", ".png")
WARNA = {"fanta": (0, 140, 255), "teh": (0, 200, 0)}     # BGR, sama dengan debug robot


def daftar_frame(folder):
    return sorted(p for p in Path(folder).iterdir()
                  if p.suffix.lower() in EKSTENSI)


def ke_yolo(d):
    """Deteksi (cx,cy,w,h ternormalisasi) -> baris label YOLO."""
    i = C.YOLO_KELAS.index(d.label)
    return f"{i} {d.cx:.6f} {d.cy:.6f} {d.w:.6f} {d.h:.6f}"


def terpotong(d, tepi=C.TEPI_FRAME):
    return (d.cx - d.w / 2 <= tepi or d.cx + d.w / 2 >= 1 - tepi or
            d.cy - d.h / 2 <= tepi or d.cy + d.h / 2 >= 1 - tepi)


def gambar_kotak(img, daftar):
    tinggi, lebar = img.shape[:2]
    for d in daftar:
        x1, y1 = int((d.cx - d.w / 2) * lebar), int((d.cy - d.h / 2) * tinggi)
        x2, y2 = int((d.cx + d.w / 2) * lebar), int((d.cy + d.h / 2) * tinggi)
        warna = WARNA.get(d.label, (255, 255, 255))
        cv2.rectangle(img, (x1, y1), (x2, y2), warna, 2)
        cv2.putText(img, f"{d.label} {d.conf:.2f}", (x1, max(12, y1 - 4)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, warna, 1, cv2.LINE_AA)
    return img


def label_folder(frames, out, det, conf=0.25, periksa=0.50,
                 timpa=False, pratinjau=False):
    """Tulis label YOLO untuk semua frame. Kembalikan ringkasan (dict)."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "classes.txt").write_text("\n".join(C.YOLO_KELAS) + "\n",
                                     encoding="utf-8")
    folder_pra = out / "_pratinjau"
    if pratinjau:
        folder_pra.mkdir(exist_ok=True)

    hitung = {"frame": 0, "ditulis": 0, "dilewati": 0, "kosong": 0,
              "periksa": 0, "kotak": 0, "gagal_baca": 0}
    baris_periksa = []
    for berkas in daftar_frame(frames):
        hitung["frame"] += 1
        tujuan = out / (berkas.stem + ".txt")
        if tujuan.exists() and not timpa:
            hitung["dilewati"] += 1
            baris_periksa.append([berkas.name, "", "", "", "SUDAH_ADA"])
            continue
        img = cv2.imread(str(berkas))
        if img is None:
            hitung["gagal_baca"] += 1
            baris_periksa.append([berkas.name, "", "", "", "GAGAL_BACA"])
            continue

        daftar = [d for d in det.detect(img)
                  if d.conf >= conf and d.label in C.YOLO_KELAS]
        tujuan.write_text("".join(ke_yolo(d) + "\n" for d in daftar),
                          encoding="utf-8")       # kosong = frame tanpa botol
        hitung["ditulis"] += 1
        hitung["kotak"] += len(daftar)

        skor_min = min((d.conf for d in daftar), default=None)
        alasan = []
        if not daftar:
            hitung["kosong"] += 1
            alasan.append("kosong")
        if skor_min is not None and skor_min < periksa:
            alasan.append("skor_rendah")
        if any(terpotong(d) for d in daftar):
            alasan.append("terpotong")
        status = "PERIKSA:" + "+".join(alasan) if alasan else "OK"
        if alasan:
            hitung["periksa"] += 1
        baris_periksa.append([
            berkas.name, len(daftar),
            "" if skor_min is None else f"{skor_min:.3f}",
            " ".join(sorted({d.label for d in daftar})), status])

        if pratinjau:
            cv2.imwrite(str(folder_pra / (berkas.stem + ".jpg")),
                        gambar_kotak(img, daftar))

    with open(out / "_periksa.csv", "w", newline="", encoding="utf-8") as f:
        tulis = csv.writer(f)
        tulis.writerow(["frame", "jumlah_kotak", "skor_min", "kelas", "status"])
        tulis.writerows(baris_periksa)
    return hitung


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Pre-label frame dengan model YOLO -> label format YOLO "
                    "(DRAF, wajib dikoreksi manual di labelImg)")
    ap.add_argument("--frames", required=True, help="folder frame (.jpg/.png)")
    ap.add_argument("--out", required=True, help="folder label keluaran")
    ap.add_argument("--model", default=str(AKAR / C.YOLO_MODEL_PATH))
    ap.add_argument("--conf", type=float, default=0.25,
                    help="skor minimum kotak ditulis (default %(default)s; "
                         "lebih rendah dari CONF_MIN robot supaya botol samar "
                         "tetap muncul untuk diperiksa)")
    ap.add_argument("--periksa", type=float, default=0.50,
                    help="skor di bawah ini ditandai PERIKSA (default %(default)s)")
    ap.add_argument("--imgsz", type=int, default=None,
                    help="ukuran input model (default dari config: YOLO_IMGSZ)")
    ap.add_argument("--timpa", action="store_true",
                    help="timpa label yang sudah ada (hati-hati: hasil koreksi hilang)")
    ap.add_argument("--pratinjau", action="store_true",
                    help="simpan gambar berkotak ke <out>/_pratinjau/")
    args = ap.parse_args(argv)

    if not Path(args.frames).is_dir():
        sys.exit(f"folder frame tidak ada: {args.frames}")
    # YoloDetector menyaring pada C.CONF_MIN; turunkan supaya --conf berlaku.
    C.CONF_MIN = min(C.CONF_MIN, args.conf)
    if args.imgsz:
        C.YOLO_IMGSZ = args.imgsz
    det = vision.YoloDetector(path=args.model)

    h = label_folder(args.frames, args.out, det, conf=args.conf,
                     periksa=args.periksa, timpa=args.timpa,
                     pratinjau=args.pratinjau)
    if h["frame"] == 0:
        sys.exit(f"tidak ada gambar di {args.frames}")
    print(f"{h['frame']} frame -> {args.out}")
    print(f"  ditulis {h['ditulis']} ({h['kotak']} kotak), "
          f"dilewati (sudah ada) {h['dilewati']}, gagal baca {h['gagal_baca']}")
    print(f"  kosong {h['kosong']}, perlu diperiksa {h['periksa']} "
          f"-> lihat {Path(args.out) / '_periksa.csv'}")
    print("  INGAT: ini draf. Buka di labelImg (format YOLO, classes.txt di "
          "folder yang sama) dan koreksi SEMUA frame sebelum dipakai sebagai GT.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
