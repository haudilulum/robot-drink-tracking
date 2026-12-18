#!/usr/bin/env python3
"""Pastikan skrip skrip/ memakai interpreter yang punya OpenCV.

Di Pi, OpenCV 5.x hanya ada di `.venv` repo (apt 4.10 salah hasil). Kalau
skrip dipanggil dengan `python3` sistem (tanpa cv2), modul ini menjalankan
ulang dirinya dengan `.venv/bin/python` — perintah di README jadi tetap
berlaku apa pun interpreter yang dipakai.

Pakai di baris paling atas skrip, sebelum `import cv2`:

    import _interp; _interp.siapkan()
"""
import importlib.util
import os
import sys
from pathlib import Path

_DITANDAI = "ROBOT_PAKAI_VENV"


def siapkan():
    """Loncat ke .venv/bin/python kalau cv2 tidak ada di interpreter ini."""
    if importlib.util.find_spec("cv2") is not None:
        return

    akar = Path(__file__).resolve().parent.parent
    venv = akar / ".venv" / "bin" / "python"
    if venv.exists() and os.environ.get(_DITANDAI) != "1":
        os.environ[_DITANDAI] = "1"
        os.execv(str(venv), [str(venv), str(Path(sys.argv[0]).resolve()), *sys.argv[1:]])

    sys.exit(
        "!! OpenCV (cv2) tidak ditemukan di interpreter ini.\n"
        f"   Jalankan dengan: {akar}/.venv/bin/python {sys.argv[0]}\n"
        "   atau pasang:     bash scripts/install_pi.sh (di Pi) / "
        "pip install -r requirements.txt (di laptop)")
