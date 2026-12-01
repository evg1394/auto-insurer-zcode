"""OCR engine: image decoding, size limiting, the shared instance and one real Cyrillic recognition."""
import io

import numpy as np
import pytest

from auto_insurer.services import ocr_engine


def _png(width: int, height: int) -> bytes:
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, "PNG")
    return buffer.getvalue()


def test_long_side_is_limited_to_1600_with_area_interpolation():
    image = ocr_engine.decode_image(_png(3200, 1600))
    assert max(image.shape[:2]) == ocr_engine.MAX_SIDE
    assert image.shape[0] == 800  # proportions kept


def test_small_images_are_not_resized():
    image = ocr_engine.decode_image(_png(800, 600))
    assert image.shape[:2] == (600, 800)


def test_bad_input_gives_a_russian_error():
    with pytest.raises(ocr_engine.OcrError) as empty:
        ocr_engine.decode_image(b"")
    assert "пустой" in str(empty.value)
    with pytest.raises(ocr_engine.OcrError) as garbage:
        ocr_engine.decode_image(b"not an image at all")
    assert "изображение" in str(garbage.value)
    with pytest.raises(ocr_engine.OcrError) as large:
        ocr_engine.decode_image(b"x" * (ocr_engine.MAX_BYTES + 1))
    assert "20 МБ" in str(large.value)


def test_models_and_availability_report_the_project_directory():
    assert ocr_engine.models_present()
    status = ocr_engine.availability()
    assert status["installed"] is True and status["models"] is True
    assert status["model_dir"].endswith("models\\ocr") or status["model_dir"].endswith("models/ocr")


def test_engine_is_created_once():
    ocr_engine.reset_engine()
    first = ocr_engine.get_engine()
    assert ocr_engine.get_engine() is first
    ocr_engine.reset_engine()


def _rendered_passport(font_path: str, mono_path: str) -> bytes:
    from PIL import Image, ImageDraw, ImageFont

    from auto_insurer.services.ocr_documents.mrz import check_digit

    number = "4512345678"
    line1 = ("PNRUS" + "IVANOV<<IVAN<IVANOVICH" + "<" * 40)[:44]
    line2 = (
        number + check_digit(number) + "RUS" + "900517" + check_digit("900517")
        + "M" + "250517" + check_digit("250517") + "<" * 30
    )[:44]
    image = Image.new("RGB", (1150, 330), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(font_path, 30)
    draw.text((20, 10), "ПАСПОРТ РОССИЙСКОЙ ФЕДЕРАЦИИ", font=font, fill="black")
    draw.text((20, 60), "Кем выдан ОВД ТВЕРСКОГО РАЙОНА", font=font, fill="black")
    draw.text((20, 110), "Дата выдачи 17.06.2010", font=font, fill="black")
    mono = ImageFont.truetype(mono_path, 26)
    draw.text((20, 190), line1, font=mono, fill="black")
    draw.text((20, 230), line2, font=mono, fill="black")
    buffer = io.BytesIO()
    image.save(buffer, "PNG")
    return buffer.getvalue()


@pytest.mark.skipif(not ocr_engine.models_present(), reason="OCR models are not in models/ocr")
def test_real_recognition_reads_a_passport_with_cyrillic(cyrillic_font_path, mono_font_path):
    from auto_insurer.services import ocr_documents

    payload = _rendered_passport(cyrillic_font_path, mono_font_path)
    result = ocr_documents.parse_result(ocr_engine.recognize_bytes(payload))
    assert result["document_type"] == "passport"
    fields = result["fields"]
    assert fields["last_name"]["value"] == "IVANOV"
    assert fields["birth_date"]["value"] == "17.05.1990"
    assert fields["series"]["value"] == "4512" and fields["number"]["value"] == "345678"
    assert "department_code" not in fields  # not printed on this small sample
    assert "ПАСПОРТ" in result["text"].upper()
    assert result["blocks"] and all(block["box"] for block in result["blocks"])
    assert result["image"]["width"] > 0


@pytest.mark.skipif(not ocr_engine.models_present(), reason="OCR models are not in models/ocr")
def test_engine_is_reused_between_calls(cyrillic_font_path, mono_font_path):
    from auto_insurer.services import ocr_documents

    payload = _rendered_passport(cyrillic_font_path, mono_font_path)
    first = ocr_documents.parse_result(ocr_engine.recognize_bytes(payload))
    second = ocr_documents.parse_result(ocr_engine.recognize_bytes(payload))
    assert first["fields"]["last_name"] == second["fields"]["last_name"]
    assert np.asarray(first["blocks"]).shape == np.asarray(second["blocks"]).shape
