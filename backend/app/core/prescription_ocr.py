"""Local OCR: prescription images never leave the server."""
import os
import shutil
import subprocess
from pathlib import Path

import cv2
import numpy as np
from fastapi import HTTPException

from app.config import ROOT_DIR


def normalize_image(data: bytes) -> bytes:
    if len(data) > 10 * 1024 * 1024:
        raise HTTPException(413, "Ảnh vượt quá 10 MB")
    try:
        image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
        if image is None or image.size > 60_000_000:
            raise ValueError("Invalid image")
        ok, encoded = cv2.imencode(".png", image)
        if not ok:
            raise ValueError("Cannot encode image")
        return encoded.tobytes()
    except (ValueError, cv2.error):
        raise HTTPException(400, "Tệp không phải ảnh hợp lệ hoặc ảnh quá lớn")


def extract_prescription_text(image_data: bytes) -> str:
    executable = os.getenv("TESSERACT_CMD") or shutil.which("tesseract")
    if not executable:
        candidates = [ROOT_DIR / ".tools" / "Tesseract-OCR" / "tesseract.exe",
                      Path(os.getenv("ProgramFiles", "C:/Program Files")) / "Tesseract-OCR" / "tesseract.exe"]
        executable = next((str(path) for path in candidates if path.is_file()), None)
    if not executable:
        raise HTTPException(503, "Chưa có bộ đọc ảnh trên máy chủ. Vui lòng nhập nội dung đơn thuốc hoặc cài Tesseract OCR.")
    command = [executable, "stdin", "stdout", "-l", os.getenv("OCR_LANGUAGES", "vie+eng"), "--psm", "6"]
    tessdata_dir = os.getenv("OCR_TESSDATA_DIR")
    local_data = ROOT_DIR / ".tools" / "tessdata"
    if not tessdata_dir and (local_data / "vie.traineddata").is_file() and (local_data / "eng.traineddata").is_file():
        tessdata_dir = str(local_data)
    if tessdata_dir:
        command.extend(["--tessdata-dir", tessdata_dir])
    try:
        result = subprocess.run(command, input=image_data, capture_output=True, timeout=30,
                                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    except subprocess.TimeoutExpired:
        raise HTTPException(504, "Đọc ảnh quá thời gian. Vui lòng chụp ảnh nhỏ hơn, rõ nét hơn.")
    except OSError:
        raise HTTPException(503, "Không khởi chạy được bộ đọc ảnh. Vui lòng nhập nội dung đơn thuốc.")
    if result.returncode:
        raise HTTPException(503, "Bộ đọc ảnh chưa sẵn sàng. Kiểm tra Tesseract và gói ngôn ngữ vie, eng.")
    return result.stdout.decode("utf-8", errors="replace").strip()
