"""Offline OCR of Russian documents (passport, driving licence, STS, PTS).

RapidOCR + ONNX Runtime, no PyTorch/PaddlePaddle and no Tesseract/Poppler: the weights live in the project
directory (`models/ocr`), so recognition works without a network. Detection and orientation models are the
bundled PP-OCRv6 ones; recognition uses the Cyrillic PP-OCRv5 model, because the default recognition
dictionary does not know Russian letters.

The engine is created once (thread-safe lazy singleton) and reused; each recognition is serialised behind a
lock, because one ONNX session is not meant for parallel calls. The API layer runs `recognize_image` in a
worker thread so the event loop stays free.
"""
from __future__ import annotations

import logging
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from ..config import get_settings

logger = logging.getLogger(__name__)

MAX_SIDE = 1600  # long side of smartphone photos, px: faster on CPU, still readable
RETRY_MAX_SIDE = 1000  # the rotated retry only looks for large printed numbers
MAX_BYTES = 20 * 1024 * 1024
ALLOWED = {".jpg", ".jpeg", ".png", ".webp"}
DET_MODEL = "PP-OCRv6_det_small.onnx"
CLS_MODEL = "ch_ppocr_mobile_v2.0_cls_mobile.onnx"
REC_MODEL = "inference.onnx"
REC_DICT = "cyrillic_dict.txt"

_engine: Any = None
_engine_lock = threading.Lock()
_inference_lock = threading.Lock()


class OcrError(ValueError):
    """The image cannot be read or OCR is not available."""


class OcrUnavailable(OcrError):
    """rapidocr/onnxruntime or the model files are missing."""


@dataclass(frozen=True)
class OcrBlock:
    text: str
    box: tuple[float, float, float, float]  # x1, y1, x2, y2
    score: float

    @property
    def center_y(self) -> float:
        return (self.box[1] + self.box[3]) / 2

    @property
    def center_x(self) -> float:
        return (self.box[0] + self.box[2]) / 2

    @property
    def height(self) -> float:
        return self.box[3] - self.box[1]


@dataclass(frozen=True)
class OcrResult:
    blocks: list[OcrBlock]
    width: int
    height: int

    @property
    def text(self) -> str:
        return "\n".join(block.text for block in self.blocks)


def model_dir() -> Path:
    return Path(get_settings().ocr_model_dir)


def models_present(directory: Path | None = None) -> bool:
    root = directory or model_dir()
    return all((root / name).is_file() for name in (DET_MODEL, CLS_MODEL, REC_MODEL, REC_DICT))


def build_engine(directory: Path | None = None) -> Any:
    """Create the RapidOCR instance; raises OcrUnavailable with a Russian message when anything is missing."""
    root = directory or model_dir()
    try:
        from rapidocr import RapidOCR
    except ImportError as error:
        raise OcrUnavailable(
            "Распознавание документов не установлено: выполните pip install -e \".[ocr]\"."
        ) from error
    missing = [name for name in (DET_MODEL, CLS_MODEL, REC_MODEL, REC_DICT) if not (root / name).is_file()]
    if missing:
        raise OcrUnavailable(
            "Нет файлов модели распознавания в " + str(root) + ": " + ", ".join(missing) + "."
        )
    return RapidOCR(
        params={
            "Global.log_level": "warning",
            "Global.use_cls": True,  # automatic line orientation
            "Global.max_side_len": MAX_SIDE,
            "Det.model_path": str(root / DET_MODEL),
            "Det.limit_side_len": 736,
            "Cls.model_path": str(root / CLS_MODEL),
            "Rec.model_path": str(root / REC_MODEL),
            "Rec.rec_keys_path": str(root / REC_DICT),
        }
    )


def get_engine() -> Any:
    """The one shared engine; created on first use under a lock."""
    global _engine
    if _engine is None:
        with _engine_lock:
            if _engine is None:
                _engine = build_engine()
                logger.info("OCR engine ready (%s)", model_dir())
    return _engine


def reset_engine() -> None:
    """Drop the shared engine (tests and a changed model directory)."""
    global _engine
    with _engine_lock:
        _engine = None


def warm_up() -> tuple[bool, str | None]:
    """Load the models and run one tiny image; returns (ok, reason) and never raises.

    A blank page makes the detector log «The text detection result is empty» — harmless, but it only
    alarms the owner in the console, so the library logger is muted for the warm-up.
    """
    library_logger = logging.getLogger("RapidOCR")
    previous_level = library_logger.level
    library_logger.setLevel(logging.ERROR)
    try:
        engine = get_engine()
        with _inference_lock:
            engine(np.full((32, 160, 3), 255, dtype=np.uint8))
        return True, None
    except OcrUnavailable as error:
        logger.info("OCR is not available: %s", error)
        return False, str(error)
    except Exception:
        logger.exception("OCR warm-up failed")
        return False, "Не удалось подготовить распознавание документов."
    finally:
        library_logger.setLevel(previous_level)


def decode_image(data: bytes) -> np.ndarray:
    """Bytes (JPG/PNG/WebP) -> BGR image limited to MAX_SIDE on the long side."""
    if not data:
        raise OcrError("Файл пустой.")
    if len(data) > MAX_BYTES:
        raise OcrError("Файл больше 20 МБ.")
    image = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    if image is None:
        raise OcrError("Не удалось прочитать изображение. Поддерживаются JPG, PNG и WebP.")
    height, width = image.shape[:2]
    longest = max(height, width)
    if longest > MAX_SIDE:
        scale = MAX_SIDE / longest
        image = cv2.resize(
            image, (max(1, round(width * scale)), max(1, round(height * scale))), interpolation=cv2.INTER_AREA
        )
    return image


def recognize_image(image: np.ndarray) -> OcrResult:
    """Run OCR on a BGR image; boxes are in the image coordinates."""
    engine = get_engine()
    with _inference_lock:
        result = engine(image)
    blocks: list[OcrBlock] = []
    texts = result.txts or ()
    scores = result.scores or ()
    boxes = result.boxes if result.boxes is not None else ()
    for index, text in enumerate(texts):
        if not text or not str(text).strip():
            continue
        box = boxes[index] if index < len(boxes) else None
        points = np.array(box, dtype=float) if box is not None else None
        if points is not None and points.size == 8:
            x1, y1 = points[:, 0].min(), points[:, 1].min()
            x2, y2 = points[:, 0].max(), points[:, 1].max()
        else:
            x1 = y1 = x2 = y2 = 0.0
        score = float(scores[index]) if index < len(scores) else 0.0
        blocks.append(OcrBlock(text=str(text).strip(), box=(float(x1), float(y1), float(x2), float(y2)), score=score))
    height, width = image.shape[:2]
    return OcrResult(blocks=blocks, width=int(width), height=int(height))


def recognize_bytes(data: bytes) -> OcrResult:
    return recognize_image(decode_image(data))


NUMBER_HINTS = (
    re.compile(r"\d{10}"),          # document number
    re.compile(r"\d{2}\s?\d{2}\s?№?\s?\d{6}"),  # passport / СТС series and number
    re.compile(r"[A-HJ-NPR-Z0-9]{17}"),  # VIN
)


def has_document_numbers(blocks: list[OcrBlock]) -> bool:
    """Whether the first pass already found something that looks like a series, number or VIN.

    MRZ blocks are ignored on purpose: their digit runs are not the printed document number, and a
    doubtful MRZ is exactly the case where the rotated pass helps.
    """
    for block in blocks:
        if "<" in block.text:
            continue
        compact = block.text.upper().replace(" ", "")
        if any(pattern.search(block.text.upper()) or pattern.search(compact) for pattern in NUMBER_HINTS):
            return True
    return False


def recognize_document(data: bytes) -> tuple[OcrResult, OcrResult | None]:
    """First pass, and a second one on the page rotated 90° left when no document number was found.

    Series and number of a passport are printed vertically along the top edge, so the detector skips
    them until the page is turned. The retry costs one more inference and runs only when it may help.
    """
    image = decode_image(data)
    primary = recognize_image(image)
    if has_document_numbers(primary.blocks):
        return primary, None
    rotated = cv2.rotate(image, cv2.ROTATE_90_COUNTERCLOCKWISE)
    # The series and number are large; a smaller page is read just as well and twice as fast.
    height, width = rotated.shape[:2]
    scale = min(1.0, RETRY_MAX_SIDE / max(height, width))
    if scale < 1.0:
        rotated = cv2.resize(
            rotated,
            (max(1, round(width * scale)), max(1, round(height * scale))),
            interpolation=cv2.INTER_AREA,
        )
    return primary, recognize_image(rotated)


def availability() -> dict[str, Any]:
    """What the UI shows before the first upload."""
    directory = model_dir()
    installed = True
    try:
        import rapidocr  # noqa: F401
    except ImportError:
        installed = False
    return {
        "installed": installed,
        "models": models_present(directory),
        "model_dir": str(directory),
    }
