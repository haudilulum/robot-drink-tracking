
#!/usr/bin/env python3
"""Baseline deteksi konvensional (ambang warna + bentuk) untuk pembanding YOLO."""

import argparse
import csv
import json
import sys
from pathlib import Path

import _interp
_interp.siapkan()

import cv2
import numpy as np

AKAR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AKAR))
import config as C  # noqa: E402

# Ambang HSV awal (H 0-179, S/V 0-255). Fanta = merah-oranye (dua rentang karena
# merah "melingkar" di ujung hue), teh = cokelat/amber. Kalibrasi ulang dengan
# `kalibrasi` memakai kotak anotasi supaya angkanya cocok dengan botol asli.
WARNA_BAWAAN = {
    "fanta": [[[0, 120, 70], [12, 255, 255]], [[168, 120, 70], [179, 255, 255]]],
    "teh": [[[8, 80, 40], [30, 255, 255]]],
}

MIN_LUAS = 0.004          # porsi luas frame minimum untuk kandidat botol
ASPEK_MIN, ASPEK_MAKS = 1.15, 4.5   # botol berdiri: tinggi/lebar


def muat_warna(path):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return {k: [[tuple(lo), tuple(hi)] for lo, hi in v] for k, v in data.items()}


def baca_label_yolo(path, lebar, tinggi):
    """Label YOLO (cls cx cy w h, ternormalisasi) -> [(nama,x1,y1,x2,y2)] piksel."""
    kotak = []
    if not path.exists():
        return kotak
    for baris in path.read_text(encoding="utf-8").splitlines():
        bagian = baris.split()
        if len(bagian) < 5:
            continue
        indeks = int(float(bagian[0]))
        if indeks >= len(C.YOLO_KELAS):
            continue
        cx, cy, w, h = (float(v) for v in bagian[1:5])
        kotak.append((C.YOLO_KELAS[indeks],
                      int((cx - w / 2) * lebar), int((cy - h / 2) * tinggi),
                      int((cx + w / 2) * lebar), int((cy + h / 2) * tinggi)))
    return kotak


def rentang_hue(h, lebar_maks=40, massa=0.85):
    """Rentang hue dari histogram (melingkar): puncak + pelebaran sampai `massa`.

    Persentil 5-95 biasa gagal kalau hue botol dekat 0/179 (merah-oranye): kedua
    ujungnya ikut terambil sehingga rentangnya jadi 0..176 = semua warna.
    Di sini dicari puncak histograms, lalu dilebarkan dua arah (melingkar)
    sampai menampung `massa` piksel, dibatasi `lebar_maks` derajat.
    Kembalikan [(lo, hi)] atau dua rentang kalau melintasi 179 -> 0.
    """
    hist = np.bincount(h, minlength=180).astype(float)
    if hist.sum() == 0:
        return None
    inti = np.array([1.0, 2.0, 3.0, 4.0, 3.0, 2.0, 1.0])
    inti /= inti.sum()
    halus = np.convolve(np.concatenate([hist[-3:], hist, hist[:3]]),
                        inti, mode="same")[3:-3]
    puncak = int(np.argmax(halus))
    total = float(hist.sum())
    urut = sorted(range(180),
                  key=lambda i: min((i - puncak) % 180, (puncak - i) % 180))
    kum, ambil = 0.0, []
    for i in urut:
        ambil.append(i)
        kum += hist[i]
        if kum >= massa * total:
            break
    span = max(min((i - puncak) % 180, (puncak - i) % 180) for i in ambil)
    span = int(min(max(span, 6), lebar_maks // 2))
    lo, hi = (puncak - span) % 180, (puncak + span) % 180
    if lo <= hi:
        return [(lo, hi)]
    return [(0, hi), (lo, 179)]


def kalibrasi(frames, label_dir, out, batas):
    """Ambil rentang HSV dari piksel di dalam kotak anotasi (sesi latih saja).

    `frames`/`label_dir` boleh satu folder atau daftar folder (mis. S1 dan S2
    sekaligus, keduanya sesi latih); tiap folder memasang labelnya sendiri.
    """
    if isinstance(frames, (str, Path)):
        pasangan = [(Path(frames), Path(label_dir))]
    else:
        pasangan = list(zip([Path(f) for f in frames],
                            [Path(lbl) for lbl in label_dir]))
    contoh = {nama: {"h": [], "s": [], "v": []} for nama in C.YOLO_KELAS}
    daftar = []
    for folder_frame, folder_label in pasangan:
        for berkas in sorted(folder_frame.glob("*.jpg"))[:batas]:
            daftar.append((berkas, folder_label))
    for berkas, label_dir in daftar:
        img = cv2.imread(str(berkas))
        if img is None:
            continue
        tinggi, lebar = img.shape[:2]
        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        for nama, x1, y1, x2, y2 in baca_label_yolo(
                label_dir / (berkas.stem + ".txt"), lebar, tinggi):
            potong = hsv[max(0, y1):y2, max(0, x1):x2]
            if potong.size == 0:
                continue
            contoh[nama]["h"].append(potong[:, :, 0].ravel())
            contoh[nama]["s"].append(potong[:, :, 1].ravel())
            contoh[nama]["v"].append(potong[:, :, 2].ravel())

    hasil = {}
    for nama, kanal in contoh.items():
        if not kanal["h"]:
            hasil[nama] = WARNA_BAWAAN[nama]
            continue
        h = np.concatenate(kanal["h"])
        s = np.concatenate(kanal["s"])
        v = np.concatenate(kanal["v"])
        # Buang piksel putih/abu (label, kilau): hanya piksel bulat berwarna yang
        # mewakili warna botol. Kalau terlalu sedikit, pakai semua.
        bulat = (s >= 60) & (v >= 50)
        if int(bulat.sum()) >= 200:
            h, s, v = h[bulat], s[bulat], v[bulat]
        rentang = rentang_hue(h) or [(0, 179)]
        s_lo = max(40, int(np.percentile(s, 5)))
        v_lo = max(30, int(np.percentile(v, 5)))
        hasil[nama] = [[[lo, s_lo, v_lo], [hi, 255, 255]] for lo, hi in rentang]
        print(f"  {nama}: hue " + ", ".join(f"{lo}-{hi}" for lo, hi in rentang)
              + f" | S>={s_lo} V>={v_lo} ({len(h)} piksel)")

    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(hasil, indent=1), encoding="utf-8")
    print(f"ambang HSV ditulis ke {out} (dari {len(daftar)} frame; "
          + ", ".join(f.name for f, _ in pasangan) + ")")


def deteksi(img, warna, min_luas=MIN_LUAS):
    """Deteksi konvensional: ambang warna -> kontur terbesar yang berbentuk botol."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    luas_frame = img.shape[0] * img.shape[1]
    inti = np.ones((5, 5), np.uint8)
    hasil = []
    for nama, rentang in warna.items():
        mask = np.zeros(hsv.shape[:2], np.uint8)
        for lo, hi in rentang:
            mask |= cv2.inRange(hsv, np.array(lo, np.uint8), np.array(hi, np.uint8))
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, inti, iterations=1)
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, inti, iterations=2)
        kontur, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        kandidat = []
        for k in kontur:
            luas = cv2.contourArea(k)
            if luas < min_luas * luas_frame:
                continue
            x, y, w, h = cv2.boundingRect(k)
            if w == 0 or not (ASPEK_MIN <= h / w <= ASPEK_MAKS):
                continue
            # skor: kepenuhan kotak terhadap kontur (makin padat makin yakin)
            skor = float(min(1.0, luas / (w * h)))
            kandidat.append((skor, x, y, x + w, y + h))
        for skor, x1, y1, x2, y2 in sorted(kandidat, reverse=True)[:3]:
            hasil.append({"label": nama, "x1": x1, "y1": y1,
                          "x2": x2, "y2": y2, "skor": round(skor, 3)})
    return hasil


def jalankan_deteksi(frames, out, warna_path):
    warna = muat_warna(warna_path) if warna_path else WARNA_BAWAAN
    daftar = sorted(Path(frames).glob("*.jpg"))
    if not daftar:
        sys.exit(f"tidak ada .jpg di {frames}")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    jumlah = 0
    with open(out, "w", newline="", encoding="utf-8") as f:
        penulis = csv.writer(f)
        penulis.writerow(["frame", "label", "x1", "y1", "x2", "y2", "skor"])
        for berkas in daftar:
            img = cv2.imread(str(berkas))
            if img is None:
                continue
            for d in deteksi(img, warna):
                penulis.writerow([berkas.stem, d["label"], d["x1"], d["y1"],
                                  d["x2"], d["y2"], d["skor"]])
                jumlah += 1
    print(f"{len(daftar)} frame -> {out} ({jumlah} kotak)")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Baseline deteksi warna (non-YOLO)")
    sub = ap.add_subparsers(dest="mode", required=True)

    k = sub.add_parser("kalibrasi", help="ambil ambang HSV dari kotak anotasi")
    k.add_argument("--frames", required=True, nargs="+",
                   help="folder frame sesi latih (boleh lebih dari satu)")
    k.add_argument("--label", required=True, nargs="+",
                   help="folder label YOLO, pasangan --frames")
    k.add_argument("--out", default="data/uji/baseline/warna.json")
    k.add_argument("--batas", type=int, default=60, help="maksimum frame dibaca")

    d = sub.add_parser("deteksi", help="jalankan baseline pada folder frame")
    d.add_argument("--frames", required=True)
    d.add_argument("--out", required=True, help="CSV prediksi")
    d.add_argument("--warna", default="data/uji/baseline/warna.json",
                   help="JSON ambang HSV hasil kalibrasi (kosongkan: pakai bawaan)")

    args = ap.parse_args(argv)
    if args.mode == "kalibrasi":
        kalibrasi(args.frames, args.label, args.out, args.batas)
    else:
        warna = args.warna if Path(args.warna).exists() else None
        if warna is None:
            print(f"!! {args.warna} tidak ada — memakai ambang HSV bawaan")
        jalankan_deteksi(args.frames, args.out, warna)
    return 0


if __name__ == "__main__":
    sys.exit(main())
