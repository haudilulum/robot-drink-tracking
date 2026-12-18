#!/usr/bin/env python3
"""Periksa label YOLO hasil koreksi manual sebelum dipakai sebagai ground truth.

Yang dicek per sesi (folder label berpasangan dengan folder frame):
  - tiap frame punya .txt pasangannya (frame tanpa botol = .txt kosong);
  - tiap baris tepat 5 angka: kelas cx cy w h;
  - kelas 0..(jumlah kelas-1); angka tidak NaN; cx,cy di 0..1; w,h > 0 dan <= 1;
  - kotak tidak keluar frame (toleransi 0,01);
  - peringatan: kotak sangat kecil (< 0,01), dua kotak hampir sama (IoU > 0,95),
    file .txt tanpa frame pasangannya, frame tanpa .txt.

Kesalahan (ERROR) membuat skrip keluar dengan kode 1 — perbaiki dulu sebelum
melanjutkan ke kalibrasi/evaluasi.

Contoh:
    .venv/bin/python scripts/cek_label.py
    .venv/bin/python scripts/cek_label.py --label hasil_pi/data/uji/label/S3
"""
import argparse
import sys
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AKAR))
sys.path.insert(0, str(AKAR / "scripts"))
import config as C  # noqa: E402
import label_otomatis as L  # noqa: E402


def iou(a, b):
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    x1, y1 = max(ax1, bx1), max(ay1, by1)
    x2, y2 = min(ax2, bx2), min(ay2, by2)
    if x2 <= x1 or y2 <= y1:
        return 0.0
    inter = (x2 - x1) * (y2 - y1)
    la = (ax2 - ax1) * (ay2 - ay1)
    lb = (bx2 - bx1) * (by2 - by1)
    return inter / (la + lb - inter + 1e-12)


def periksa(folder_frame, folder_label):
    """Kembalikan (errors, warnings, statistik)."""
    galat, peringatan = [], []
    stat = {"frame": 0, "kosong": 0, "kotak": 0, "per_kelas": {},
            "tanpa_txt": 0, "txt_nyasar": 0}
    frames = {p.stem: p for p in L.daftar_frame(folder_frame)}
    stat["frame"] = len(frames)

    label = Path(folder_label)
    if not label.is_dir():
        return [f"folder label tidak ada: {label}"], [], stat

    # classes.txt ditulis label_otomatis untuk labelImg, bukan label frame.
    txt = {p.stem: p for p in label.glob("*.txt") if p.name != "classes.txt"}
    for stem in frames:
        if stem not in txt:
            stat["tanpa_txt"] += 1
            peringatan.append(f"{stem}: frame tanpa .txt (dianggap tanpa botol)")
    for stem, p in txt.items():
        if stem not in frames:
            stat["txt_nyasar"] += 1
            peringatan.append(f"{p.name}: .txt tanpa frame pasangannya")

    for stem in sorted(frames):
        p = txt.get(stem)
        if p is None:
            continue
        kotak = []
        baris_isi = [b for b in p.read_text(encoding="utf-8").splitlines()
                     if b.strip()]
        if not baris_isi:
            stat["kosong"] += 1
            continue
        for no, baris in enumerate(baris_isi, 1):
            bagian = baris.split()
            if len(bagian) != 5:
                galat.append(f"{p.name}:{no}: harus 5 angka, dapat "
                             f"{len(bagian)} ('{baris}')")
                continue
            try:
                kls = int(float(bagian[0]))
                cx, cy, w, h = (float(v) for v in bagian[1:])
            except ValueError:
                galat.append(f"{p.name}:{no}: bukan angka ('{baris}')")
                continue
            if not (0 <= kls < len(C.YOLO_KELAS)):
                galat.append(f"{p.name}:{no}: kelas {kls} di luar 0.."
                             f"{len(C.YOLO_KELAS) - 1}")
                continue
            if not all(0.0 <= v <= 1.0 for v in (cx, cy)) or \
                    not (0.0 < w <= 1.0 and 0.0 < h <= 1.0):
                galat.append(f"{p.name}:{no}: cx/cy/w/h di luar 0..1 "
                             f"({cx:.3f} {cy:.3f} {w:.3f} {h:.3f})")
                continue
            if cx - w / 2 < -0.01 or cx + w / 2 > 1.01 or \
                    cy - h / 2 < -0.01 or cy + h / 2 > 1.01:
                peringatan.append(f"{p.name}:{no}: kotak keluar frame")
            if w < 0.01 or h < 0.01:
                peringatan.append(f"{p.name}:{no}: kotak sangat kecil "
                                  f"(w={w:.3f}, h={h:.3f})")
            for k in kotak:
                if k[0] == kls and iou(k[1], (cx - w / 2, cy - h / 2,
                                              cx + w / 2, cy + h / 2)) > 0.95:
                    peringatan.append(f"{p.name}:{no}: kotak hampir sama "
                                      f"dengan baris lain (dobel?)")
                    break
            kotak.append((kls, (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)))
            stat["kotak"] += 1
            nama = C.YOLO_KELAS[kls]
            stat["per_kelas"][nama] = stat["per_kelas"].get(nama, 0) + 1
    return galat, peringatan, stat


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Periksa label YOLO hasil koreksi sebelum evaluasi")
    ap.add_argument("--frames", default=None,
                    help="folder frame / induk sesi (default: data/uji/frame "
                         "atau hasil_pi/data/uji/frame)")
    ap.add_argument("--label", default=None,
                    help="folder label / induk label (default: 'frame' -> 'label')")
    ap.add_argument("--maks", type=int, default=20,
                    help="tampilkan maksimum sekian pesan per jenis (default %(default)s)")
    args = ap.parse_args(argv)

    frames = args.frames or L.cari_folder_frame(AKAR)
    if not frames or not Path(frames).is_dir():
        sys.exit("folder frame tidak ditemukan; pakai --frames")
    sesi = L.cari_sesi(frames)
    if not sesi:
        sys.exit(f"tidak ada gambar di {frames}")
    if args.label:
        induk = len(sesi) > 1
        pasangan = [(f, Path(args.label) / f.name if induk else Path(args.label))
                    for f, _ in sesi]
    else:
        pasangan = sesi

    total = {"frame": 0, "kotak": 0, "kosong": 0, "galat": 0, "peringatan": 0}
    semua_galat = []
    for folder_frame, folder_label in pasangan:
        galat, peringatan, stat = periksa(folder_frame, folder_label)
        total["frame"] += stat["frame"]
        total["kotak"] += stat["kotak"]
        total["kosong"] += stat["kosong"]
        total["galat"] += len(galat)
        total["peringatan"] += len(peringatan)
        per_kelas = ", ".join(f"{k}={v}" for k, v in sorted(stat["per_kelas"].items()))
        print(f"[{Path(folder_frame).name}] {stat['frame']} frame, "
              f"{stat['kotak']} kotak ({per_kelas or '-'}), "
              f"{stat['kosong']} kosong, {len(galat)} galat, "
              f"{len(peringatan)} peringatan")
        for pesan in galat[:args.maks]:
            print(f"  GALAT: {pesan}")
        for pesan in peringatan[:args.maks]:
            print(f"  bisa dicek: {pesan}")
        semua_galat.extend(galat)

    print(f"TOTAL: {total['frame']} frame, {total['kotak']} kotak, "
          f"{total['galat']} galat, {total['peringatan']} peringatan")
    if total["galat"]:
        print("!! Perbaiki galat di atas sebelum kalibrasi/evaluasi.")
        return 1
    print("Label siap dipakai. Lanjut: kalibrasi baseline (S1/S2) lalu deteksi AI.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
