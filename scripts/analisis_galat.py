#!/usr/bin/env python3
"""Rinci kesalahan deteksi: FP KR terbagi jadi kelas_beda / dobel / latar, FN terbagi jadi kelas_beda / kotak_tidak_cocok / terlewat.

Berguna untuk menjawab "kenapa precision AI 0,5" atau "kenapa baseline nol":
kalau FP-nya kebanyakan `kelas_beda`, model menebak kotak benar dengan kelas
salah; kalau `latar`, kotak di latar; kalau `dobel`, satu botol dapat dua kotak.

Pemakaian (otomatis untuk semua sesi, cari hasil di baseline/ dan ai/):
    .venv/bin/python scripts/analisis_galat.py
    .venv/bin/python scripts/analisis_galat.py --sesi S1 --metode ai
"""
import argparse
import sys
from pathlib import Path

AKAR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AKAR))
sys.path.insert(0, str(AKAR / "scripts"))
import config as C  # noqa: E402
import hitung_deteksi as H  # noqa: E402
import label_otomatis as L  # noqa: E402


def baca_gt(folder, daftar_frame, ukuran):
    return H.baca_gt(folder, daftar_frame, ukuran)


def rinci(gt, pred, ambang=0.5):
    """gt/pred: daftar [(nama,x1,y1,x2,y2)] dan [(nama,x1,y1,x2,y2,skor)]."""
    gt_dipakai = set()
    fp = {"kelas_beda": [], "dobel": [], "latar": []}
    tp = 0
    for p in sorted(pred, key=lambda d: d[5], reverse=True):
        terbaik, indeks = 0.0, None
        for i, g in enumerate(gt):
            if i in gt_dipakai or g[0] != p[0]:
                continue
            nilai = H.iou(p[1:5], g[1:5])
            if nilai > terbaik:
                terbaik, indeks = nilai, i
        if indeks is not None and terbaik >= ambang:
            gt_dipakai.add(indeks)
            tp += 1
            continue
        # FP: kenali jenisnya
        beda = any(g[0] != p[0] and H.iou(p[1:5], g[1:5]) >= ambang for g in gt)
        dobel = any(g[0] == p[0] and H.iou(p[1:5], g[1:5]) >= ambang
                    for i, g in enumerate(gt) if i in gt_dipakai)
        jenis = "kelas_beda" if beda else ("dobel" if dobel else "latar")
        fp[jenis].append(p)

    fn = {"kelas_beda": [], "kotak_tidak_cocok": [], "terlewat": []}
    for i, g in enumerate(gt):
        if i in gt_dipakai:
            continue
        beda = any(p[0] != g[0] and H.iou(p[1:5], g[1:5]) >= ambang for p in pred)
        mirip = any(p[0] == g[0] and H.iou(p[1:5], g[1:5]) >= 0.1 for p in pred)
        fn["kelas_beda" if beda else
           ("kotak_tidak_cocok" if mirip else "terlewat")].append(g)
    return tp, fp, fn


def konfusi(gt, pred, ambang=0.5):
    """Matriks GT (baris) x prediksi (kolom) untuk kotak ber-IoU >= ambang."""
    kelas = C.YOLO_KELAS
    M = {g: {p: 0 for p in kelas} for g in kelas}
    for g in gt:
        terbaik, nama = 0.0, None
        for p in pred:
            v = H.iou(p[1:5], g[1:5])
            if v > terbaik:
                terbaik, nama = v, p[0]
        if terbaik >= ambang:
            M[g[0]][nama] += 1
    return M


def analisis(folder_frame, folder_label, csv_mode, ambang=0.5):
    daftar = sorted(p.stem for p in Path(folder_frame).glob("*.jpg"))
    if not daftar:
        return None
    import cv2
    ukuran = {}
    for n in daftar:
        img = cv2.imread(str(Path(folder_frame) / (n + ".jpg")))
        if img is not None:
            ukuran[n] = (img.shape[1], img.shape[0])
    daftar = [n for n in daftar if n in ukuran]
    gt = baca_gt(folder_label, daftar, ukuran)

    keluar = {}
    for nama, path in csv_mode.items():
        pred = H.baca_pred(str(path), daftar)
        tp = 0
        fp = {"kelas_beda": [], "dobel": [], "latar": []}
        fn = {"kelas_beda": [], "kotak_tidak_cocok": [], "terlewat": []}
        M = {g: {p: 0 for p in C.YOLO_KELAS} for g in C.YOLO_KELAS}
        for n in daftar:
            t, f, m = rinci(gt[n], pred[n], ambang)
            tp += t
            for k in fp:
                fp[k].extend([(n, p) for p in f[k]])
            for k in fn:
                fn[k].extend([(n, g) for g in m[k]])
            Mk = konfusi(gt[n], pred[n], ambang)
            for g in M:
                for p in M[g]:
                    M[g][p] += Mk[g][p]
        keluar[nama] = {"tp": tp, "fp": fp, "fn": fn, "konfusi": M}
    return keluar


def tulis(sesi, hasil):
    for metode, r in hasil.items():
        fp, fn = r["fp"], r["fn"]
        print(f"{sesi} {metode}: TP={r['tp']}  FP={sum(len(v) for v in fp.values())} "
              f"(kelas_beda {len(fp['kelas_beda'])}, dobel {len(fp['dobel'])}, "
              f"latar {len(fp['latar'])})  "
              f"FN={sum(len(v) for v in fn.values())} "
              f"(kelas_beda {len(fn['kelas_beda'])}, "
              f"kotak_tidak_cocok {len(fn['kotak_tidak_cocok'])}, "
              f"terlewat {len(fn['terlewat'])})")
        for jenis in ("kelas_beda", "dobel", "latar"):
            if fp[jenis]:
                contoh = ", ".join(f"{n}({p[0]} {p[5]:.2f})"
                                   for n, p in fp[jenis][:3])
                print(f"    FP {jenis}: {contoh}")
        for jenis in ("kelas_beda", "kotak_tidak_cocok", "terlewat"):
            if fn[jenis]:
                contoh = ", ".join(f"{n}({g[0]})" for n, g in fn[jenis][:3])
                print(f"    FN {jenis}: {contoh}")
        if any(any(v for k, v in row.items() if k != gt) for gt, row in
               r["konfusi"].items()):
            print("    konfusi GT->pred: " + "; ".join(
                f"{g}->{','.join(f'{p}:{v}' for p, v in row.items() if v)}"
                for g, row in r["konfusi"].items() if any(row.values())))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Rinci FP/FN deteksi per sesi")
    ap.add_argument("--frames", default=None, help="folder frame / induk sesi")
    ap.add_argument("--label", default=None, help="folder label / induk label")
    ap.add_argument("--data", default=None,
                    help="folder berisi baseline/ dan ai/ (default: induk frame)")
    ap.add_argument("--sesi", default=None, help="hanya satu sesi, mis. S1")
    ap.add_argument("--metode", default=None, choices=["baseline", "ai"])
    ap.add_argument("--iou", type=float, default=0.5)
    args = ap.parse_args(argv)

    frames = args.frames or L.cari_folder_frame(AKAR)
    if not frames or not Path(frames).is_dir():
        sys.exit("folder frame tidak ditemukan; pakai --frames")
    sesi = L.cari_sesi(frames)
    if not sesi:
        sys.exit(f"tidak ada gambar di {frames}")
    if args.label:
        induk = len(sesi) > 1
        sesi = [(f, Path(args.label) / f.name if induk else Path(args.label))
                for f, _ in sesi]
    if args.sesi:
        sesi = [(f, o) for f, o in sesi if f.name == args.sesi]
    for folder_frame, folder_label in sesi:
        if not Path(folder_label).is_dir():
            folder_label = Path(str(folder_frame).replace("frame", "label"))
        data = Path(args.data) if args.data else Path(folder_frame).parent.parent
        csv_mode = {}
        for metode in (["baseline", "ai"] if not args.metode else [args.metode]):
            p = data / metode / f"pred_{folder_frame.name}.csv"
            if p.exists():
                csv_mode[metode] = p
        if not csv_mode:
            print(f"[{folder_frame.name}] belum ada pred_*.csv")
            continue
        hasil = analisis(folder_frame, folder_label, csv_mode, args.iou)
        if hasil:
            tulis(folder_frame.name, hasil)
    return 0


if __name__ == "__main__":
    sys.exit(main())
