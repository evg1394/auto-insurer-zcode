"""OCR parsers: MRZ check digits, document detection, field extraction and normalisation.

Everything here works on hand-built blocks, so no OCR engine is needed and the logic stays fast to test.
The engine itself is covered in test_ocr_engine.py.
"""
from datetime import date

from auto_insurer.services.ocr_documents import (
    detect,
    driver_license,
    parse_blocks,
    passport,
    pts,
    sts,
)
from auto_insurer.services.ocr_documents.common import (
    group_lines,
    normalize_plate,
    normalize_series,
    normalize_vin,
    parse_date,
)
from auto_insurer.services.ocr_documents.mrz import check_digit, mrz_lines, parse_mrz
from auto_insurer.services.ocr_engine import OcrBlock

_counter = {"y": 0.0}


def block(text: str, y: float | None = None, x: float = 0, score: float = 0.95) -> OcrBlock:
    """A block on its own line unless a coordinate is given; blocks with equal y are one line."""
    if y is None:
        _counter["y"] += 40
        y = _counter["y"]
    return OcrBlock(text=text, box=(x, y, x + 400, y + 30), score=score)


def boxed(text: str, x: float, y: float, width: float = 60, height: float = 18, score: float = 0.95):
    """A block with exact coordinates, for the back-page table."""
    return OcrBlock(text=text, box=(x, y, x + width, y + height), score=score)


def mrz_pair(number: str = "4512345678", birth: str = "900517", expiry: str = "250517") -> list[str]:
    line1 = ("PNRUS" + "IVANOV<<IVAN<IVANOVICH" + "<" * 40)[:44]
    line2 = (
        number + check_digit(number) + "RUS" + birth + check_digit(birth)
        + "M" + expiry + check_digit(expiry) + "<" * 30
    )[:44]
    return [line1, line2]


def test_check_digit_matches_icao_examples():
    assert check_digit("L898902C3") == "6"
    assert check_digit("740812") == "2"
    assert check_digit("120415") == "9"
    assert check_digit("ЖЖ") == ""  # characters outside A-Z, 0-9 and «<» are not valid in an MRZ


def test_mrz_parses_names_number_and_dates():
    result = parse_mrz(mrz_pair())
    assert result is not None
    assert result.surname == "Ivanov"
    assert result.given_names == "Ivan Ivanovich"
    assert result.document_number == "4512345678"
    assert result.birth_date == date(1990, 5, 17)
    assert result.expiry_date == date(2025, 5, 17)
    assert result.sex == "М"
    assert result.checks_ok == result.checks_total == 3
    assert result.reliable is True


def test_mrz_with_broken_checks_is_not_reliable():
    lines = mrz_pair()
    lines[1] = lines[1][:10] + "9" + lines[1][11:]  # corrupt the document-number check digit
    result = parse_mrz(lines)
    assert result is not None
    assert result.checks_ok < result.checks_total
    assert result.reliable is False


def test_mrz_lines_filters_noise():
    texts = ["ПАСПОРТ", "45 06", "PNRUSIVANOV<<IVAN<<<<<<<<<<<<<<<<<<<<<<<<", "обычный текст"]
    found = mrz_lines(texts)
    assert len(found) == 1 and found[0].startswith("PNRUS")


def test_normalisers_fix_ocr_confusion():
    assert normalize_vin("ХТА210990У1234567") == "XTA210990Y1234567"  # Cyrillic lookalikes
    assert normalize_vin("XTA21099OY1234567") == "XTA210990Y1234567"  # O means 0 in a VIN
    assert normalize_vin("Z8TVABHVAJM002756") == "Z8TVABHVAJM002756"  # Z is a legal VIN letter
    assert normalize_plate("A123BC77") == "А123ВС77"
    assert normalize_plate("А 123 ВС 77") == "А123ВС77"
    assert normalize_series("YA") == "УА"
    assert parse_date("17.05.1990") == date(1990, 5, 17)
    assert parse_date("17051990") == date(1990, 5, 17)
    assert parse_date("31.02.1990") is None


def test_lines_are_grouped_left_to_right():
    blocks = [block("Москвы", 100, 300), block("ОВД", 100, 0), block("Дата", 200, 0)]
    lines = group_lines(blocks)
    assert lines[0].text == "ОВД Москвы"
    assert lines[1].text == "Дата"


def test_detects_each_document_type():
    assert detect.detect([block("ПАСПОРТ РОССИЙСКОЙ ФЕДЕРАЦИИ"), block("КЕМ ВЫДАН")])[0] == "passport"
    assert detect.detect([block("СВИДЕТЕЛЬСТВО О РЕГИСТРАЦИИ ТРАНСПОРТНОГО СРЕДСТВА")])[0] == "sts"
    assert detect.detect([block("ПАСПОРТ ТРАНСПОРТНОГО СРЕДСТВА"), block("ОСОБЫЕ ОТМЕТКИ")])[0] == "pts"
    assert detect.detect([block("ВОДИТЕЛЬСКОЕ УДОСТОВЕРЕНИЕ")])[0] == "driver_license"
    assert detect.detect([block("Какой-то текст")])[0] == "unknown"


def test_detection_prefers_the_stronger_document():
    blocks = [block("ПАСПОРТ РОССИЙСКОЙ ФЕДЕРАЦИИ"), block("КЕМ ВЫДАН"), block("СТС")]
    assert detect.detect(blocks)[0] == "passport"


def test_sts_with_shared_vehicle_captions_is_not_pts():
    """On a real СТС the vehicle captions («мощность», «экологический класс») are the same as on a ПТС."""
    blocks = [
        block("СВИДЕТЕЛЬСТВО О РЕГИСТРАЦИИ ТС"),
        block("Мощность двигателя, кВт/л. с."),
        block("Экологический класс"),
        block("Шасси (рама) № отсутствует"),
        block("Кузов (кабина, прицеп) №"),
    ]
    assert detect.detect(blocks)[0] == "sts"


def test_sts_back_page_is_still_sts():
    blocks = [block("СОБСТВЕННИК (владелец)"), block("КОД ПОДРАЗДЕЛЕНИЯ ГИБДД"), block("Особые отметки")]
    assert detect.detect(blocks)[0] == "sts"


def test_pts_with_a_slightly_garbled_header_is_pts():
    """The recogniser often reads «ТРАНСПОРТНОГО» with a stray letter; the header is still decisive."""
    blocks = [block("ПАСПОРТ ТРАНСНОРТНОГО СРЕДСТВА"), block("2. Марка, модель PEUGEOT TRAVELLER")]
    assert detect.detect(blocks)[0] == "pts"


def test_passport_uses_mrz_and_page_together():
    blocks = [block("ПАСПОРТ РОССИЙСКОЙ ФЕДЕРАЦИИ", 0), block("Кем выдан ОВД ТВЕРСКОГО РАЙОНА", 100),
              block("Дата выдачи 17.06.2010", 140), block("Код подразделения 770-001", 180)]
    blocks += [block(line, 300 + index * 40) for index, line in enumerate(mrz_pair())]
    result = parse_blocks(blocks)
    assert result["document_type"] == "passport"
    fields = result["fields"]
    assert fields["last_name"]["value"] == "IVANOV" and fields["last_name"]["source"] == "mrz"
    assert fields["first_name"]["value"] == "IVAN"
    assert fields["middle_name"]["value"] == "IVANOVICH"
    assert fields["birth_date"]["value"] == "17.05.1990"
    assert fields["series"]["value"] == "4512" and fields["number"]["value"] == "345678"
    assert fields["issued_by"]["value"] == "ОВД ТВЕРСКОГО РАЙОНА"
    assert fields["issue_date"]["value"] == "17.06.2010"
    assert fields["department_code"]["value"] == "770-001"
    assert any("MRZ" in note for note in result["notes"])


def test_passport_without_mrz_reads_the_page():
    blocks = [block("ПАСПОРТ РОССИЙСКОЙ ФЕДЕРАЦИИ"), block("ИВАНОВ"), block("ИВАН"), block("ИВАНОВИЧ"),
              block("МУЖ."), block("Дата рождения 17.05.1990")]
    result = passport.parse(blocks)
    fields = result["fields"]
    assert fields["last_name"]["value"] == "ИВАНОВ"
    assert fields["first_name"]["value"] == "ИВАН"
    assert fields["middle_name"]["value"] == "ИВАНОВИЧ"
    assert fields["birth_date"]["value"] == "17.05.1990"
    assert fields["sex"]["value"] == "М"


def test_driver_licence_fields():
    blocks = [block("ВОДИТЕЛЬСКОЕ УДОСТОВЕРЕНИЕ"), block("ИВАНОВ"), block("ИВАН"), block("ИВАНОВИЧ"),
              block("Дата рождения 17.05.1990"), block("4a 17.06.2015"), block("4b 17.06.2025"),
              block("4c ГИБДД 7700001"), block("Категории В, С"), block("99 12 123456")]
    fields = driver_license.parse(blocks)["fields"]
    assert fields["last_name"]["value"] == "ИВАНОВ"
    assert fields["first_name"]["value"] == "ИВАН"
    assert fields["middle_name"]["value"] == "ИВАНОВИЧ"
    assert fields["issue_date"]["value"] == "17.06.2015"
    assert fields["expiry_date"]["value"] == "17.06.2025"
    assert fields["issued_by"]["value"] == "ГИБДД 7700001"
    assert fields["categories"]["value"] == "B,C"
    assert fields["number"]["value"] == "9912123456"


def test_driver_licence_dates_do_not_confuse_issue_and_expiry():
    """On the real card «4a)» and «4b)» are separate captions; the earlier code reused the issue date."""
    blocks = [block("ВОДИТЕЛЬСКОЕ УДОСТОВЕРЕНИЕ"), block("4a)"), block("03.10.2019"),
              block("4b03.10.2029"), block("4c)"), block("ГИБДД0275")]
    fields = driver_license.parse(blocks)["fields"]
    assert fields["issue_date"]["value"] == "03.10.2019"
    assert fields["expiry_date"]["value"] == "03.10.2029"
    assert fields["issued_by"]["value"] == "ГИБДД0275"


def test_driver_licence_birth_date_from_field_three():
    blocks = [block("ВОДИТЕЛЬСКОЕ УДОСТОВЕРЕНИЕ"), block("3."), block("21.07.1981")]
    fields = driver_license.parse(blocks)["fields"]
    assert fields["birth_date"]["value"] == "21.07.1981"


def test_driver_licence_categories_can_be_separate_tokens():
    blocks = [block("ВОДИТЕЛЬСКОЕ УДОСТОВЕРЕНИЕ"), block("B"), block("B1"), block("c"), block("C1")]
    fields = driver_license.parse(blocks)["fields"]
    assert fields["categories"]["value"] == "B, B1, C, C1"


def vu_back_blocks():
    """The real back page: columns 10/11/12, category rows, field 14 with the year."""
    return [
        boxed("10.", 376, 86), boxed("11.", 510, 85), boxed("12", 685, 83),
        boxed("A", 174, 110), boxed("A1", 172, 128),
        boxed("B", 174, 151), boxed("22.10.1999", 348, 152, 98), boxed("03.10.2029", 473, 150, 105),
        boxed("B1", 171, 170), boxed("22.10.1999", 346, 172, 99), boxed("03.10.2029", 473, 173, 103),
        boxed("C", 171, 193), boxed("03.10.2029", 472, 194, 104),
        boxed("C1", 170, 215), boxed("03.10.2029", 471, 217, 105),
        boxed("D", 169, 237), boxed("D1", 167, 258), boxed("BE", 166, 280),
        boxed("14.1999", 133, 459, 92),
    ]


def test_vu_back_is_recognised_as_a_driving_licence():
    assert detect.detect(vu_back_blocks())[0] == "driver_license"


def test_vu_back_category_experience_uses_the_field_14_rule():
    """Column 10 empty + column 11 filled -> 31 December of the year in field 14 (here 1999)."""
    parsed = driver_license.parse(vu_back_blocks())
    dates = {item["category"]: item for item in parsed["category_dates"]}
    assert dates["B"]["experience_start_date"] == "1999-10-22"
    assert dates["B1"]["experience_start_date"] == "1999-10-22"
    assert dates["C"]["experience_start_date"] == "1999-12-31"
    assert dates["C1"]["experience_start_date"] == "1999-12-31"
    assert dates["C"]["expiry_date"] == "2029-10-03"
    assert any("31.12.1999" in note for note in parsed["notes"])


def test_category_dates_reach_the_parsed_result():
    result = parse_blocks(vu_back_blocks(), force_type="driver_license")
    assert result["document_type"] == "driver_license"
    assert {item["category"] for item in result["category_dates"]} >= {"B", "C"}
    assert result["fields"]["categories"]["value"] == "B, B1, C, C1"


def test_sts_fields():
    blocks = [block("СВИДЕТЕЛЬСТВО О РЕГИСТРАЦИИ ТРАНСПОРТНОГО СРЕДСТВА"),
              block("Регистрационный знак А123ВС77"),
              block("Идентификационный номер XTA210990Y1234567"),
              block("Марка, модель LADA VESTA"), block("Год выпуска 2019"),
              block("Собственник ИВАНОВ ИВАН ИВАНОВИЧ"), block("Дата выдачи 12.03.2019"),
              block("99 12 123456")]
    fields = sts.parse(blocks)["fields"]
    assert fields["vin"]["value"] == "XTA210990Y1234567"
    assert fields["plate"]["value"] == "А123ВС77"
    assert fields["make_model"]["value"] == "LADA VESTA"
    assert fields["year"]["value"] == "2019"
    assert fields["owner"]["value"] == "ИВАНОВ ИВАН ИВАНОВИЧ"
    assert fields["series"]["value"] == "9912" and fields["number"]["value"] == "123456"


def test_sts_does_not_take_the_header_as_vin():
    """«СВИДЕТЕЛЬСТВО О РЕГИСТРАЦИИ ТРАНСПОРТНОГО СРЕДСТВА» is 17 Latin letters after normalisation."""
    blocks = [block("СВИДЕТЕЛЬСТВО О РЕГИСТРАЦИИ ТРАНСПОРТНОГО СРЕДСТВА"),
              block("Регистрационный знак А123ВС77")]
    fields = sts.parse(blocks)["fields"]
    assert fields["vin"]["value"] is None


def test_sts_number_accepts_the_number_sign_and_skips_the_pts_reference():
    blocks = [
        block("СВИДЕТЕЛЬСТВО О РЕГИСТРАЦИИ ТРАНСПОРТНОГО СРЕДСТВА"),
        block("Паспорт ТС серия 40 ох № 243511"),
        block("99 09 № 176362"),
    ]
    fields = sts.parse(blocks)["fields"]
    assert fields["series"]["value"] == "9909"
    assert fields["number"]["value"] == "176362"


def test_sts_back_page_gives_the_owner_around_the_transliteration():
    blocks = [
        block("СВИДЕТЕЛЬСТВО О РЕГИСТРАЦИИ ТРАНСПОРТНОГО СРЕДСТВА"),
        block("СОБСТВЕННИК (владелец)"),
        block("ВАЛИАХМЕТОВ"), block("VALIAKHMETOV"),
        block("РАДИК"), block("RADIK"),
        block("РАМИЛЕВИЧ"),
        block("Республика, край, область"),
    ]
    fields = sts.parse(blocks)["fields"]
    assert fields["owner"]["value"] == "ВАЛИАХМЕТОВ РАДИК РАМИЛЕВИЧ"


def test_vin_is_not_taken_from_a_longer_engine_number():
    blocks = [block("ПАСПОРТ ТРАНСПОРТНОГО СРЕДСТВА"), block("W 110UEHLPSA9H05 0038537")]
    parsed = pts.parse(blocks)
    assert parsed["fields"]["vin"]["value"] is None
    assert any("VIN" in note for note in parsed["notes"])


def test_vin_is_not_taken_from_a_garbled_body_caption():
    """The recogniser glued «Кузов (кабина, прицеп)» and the VIN tail into one 17-character block."""
    blocks = [block("ПАСПОРТ ТРАНСПОРТНОГО СРЕДСТВА"), block("в. Ку (а mр  28TVAB02755")]
    assert pts.parse(blocks)["fields"]["vin"]["value"] is None


def test_pts_fields():
    blocks = [block("ПАСПОРТ ТРАНСПОРТНОГО СРЕДСТВА"), block("Марка, модель LADA VESTA"),
              block("Идентификационный номер XTA210990Y1234567"), block("Год выпуска 2019"),
              block("Модель, номер двигателя 21129 1234567"), block("Шасси отсутствует"),
              block("Кузов XTA210990Y1234567"), block("Цвет СЕРЕБРИСТЫЙ"),
              block("Мощность двигателя 106 л.с."), block("Собственник ИВАНОВ ИВАН ИВАНОВИЧ"),
              block("77 УА 123456"), block("Дата выдачи 12.03.2019")]
    fields = pts.parse(blocks)["fields"]
    assert fields["vin"]["value"] == "XTA210990Y1234567"
    assert fields["series"]["value"] == "77УА" and fields["number"]["value"] == "123456"
    assert fields["year"]["value"] == "2019"
    assert fields["power"]["value"] == "106"
    assert fields["color"]["value"] == "СЕРЕБРИСТЫЙ"
    assert fields["make"]["value"] == "LADA VESTA"


def test_pts_series_with_ocr_zero_instead_of_letter_o():
    blocks = [block("ПАСПОРТ ТРАНСПОРТНОГО СРЕДСТВА"), block("40 0X 243511")]
    fields = pts.parse(blocks)["fields"]
    assert fields["series"]["value"] == "40ОХ"
    assert fields["number"]["value"] == "243511"


def test_unknown_document_keeps_the_text():
    result = parse_blocks([block("Случайный текст на фото")])
    assert result["document_type"] == "unknown"
    assert result["fields"] == {}
    assert result["notes"]


def test_mrz_survives_cyrillic_lookalikes_from_the_model():
    """On a real photo the Cyrillic model returns «PNРУСGРОМOВ» inside an MRZ line."""
    raw = "PNРУСGРОМOВ<<EVGЕНIҚ<EVGЕН9ЕVI3<<<<<<<<<<<<<<<"
    found = mrz_lines([raw])
    assert len(found) == 1
    assert found[0].startswith("PN") and len(found[0]) == 44
    assert all(character in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789<" for character in found[0])


def test_nine_digit_number_is_reported_but_not_trusted():
    """A shifted MRZ gives 9 digits instead of 10: show the series and number, mark them doubtful."""
    number = "461628997"
    lines = [
        ("PNRUSGROMOV<<EVGENIQ<EVGENEVICH" + "<" * 40)[:44],
        (number + check_digit(number) + "RUS" + "750310" + check_digit("750310")
         + "M" + "<" * 30)[:44],
    ]
    parsed = parse_mrz(lines)
    assert parsed is not None
    assert parsed.document_number == number
    assert parsed.number_verified is False
    assert parsed.birth_verified is True

    blocks = [block("ПАСПОРТ РОССИЙСКОЙ ФЕДЕРАЦИИ")]
    blocks += [block(line) for line in lines]
    result = parse_blocks(blocks)
    assert result["fields"]["series"]["value"] == "4616"
    assert result["fields"]["number"]["value"] == "28997"
    assert result["fields"]["series"]["confidence"] < 0.6  # the UI marks it with «?»
    assert any("сверьте" in note for note in result["notes"])
    assert result["fields"]["birth_date"]["value"] == "10.03.1975"


def test_label_and_value_on_one_line_give_the_name():
    """«Отчество ЕВГЕНЬЕВИЧ» in one block must still produce the patronymic."""
    blocks = [block("ПАСПОРТ РОССИЙСКОЙ ФЕДЕРАЦИИ"), block("ГУ МВД РОССИИ ПО МОСКОВСКОЙ"),
              block("ОБЛАСТИ"), block("ГРОМОВ"), block("ЕВГЕНИЙ"),
              block("Отчество ЕВГЕНЬЕВИЧ")]
    fields = passport.parse(blocks)["fields"]
    assert fields["last_name"]["value"] == "ГРОМОВ"
    assert fields["first_name"]["value"] == "ЕВГЕНИЙ"
    assert fields["middle_name"]["value"] == "ЕВГЕНЬЕВИЧ"


def test_issuing_department_is_joined_with_its_continuation():
    blocks = [block("ПАСПОРТ РОССИЙСКОЙ ФЕДЕРАЦИИ"), block("ГУ МВД РОССИИ ПО МОСКОВСКОЙ"),
              block("ОБЛАСТИ"), block("02.04.2020"), block("Код подразделения 500-084")]
    fields = passport.parse(blocks)["fields"]
    assert fields["issued_by"]["value"] == "ГУ МВД РОССИИ ПО МОСКОВСКОЙ ОБЛАСТИ"
    assert fields["department_code"]["value"] == "500-084"


def test_second_pass_fills_what_the_first_one_missed():
    """The rotated pass sees the vertical series and number; the merge keeps the better values."""
    from auto_insurer.services.ocr_documents import merge_parsed, parse_result
    from auto_insurer.services.ocr_engine import OcrResult

    first = OcrResult(blocks=[block("ПАСПОРТ РОССИЙСКОЙ ФЕДЕРАЦИИ"), block("ГРОМОВ")], width=100, height=100)
    second = OcrResult(
        blocks=[block("46 19 628997"), block("500-084")], width=100, height=100
    )
    parsed = parse_result(first, second)
    assert parsed["passes"] == 2
    assert parsed["fields"]["series"]["value"] == "4619"
    assert parsed["fields"]["number"]["value"] == "628997"
    assert all(item["pass"] in (1, 2) for item in parsed["blocks"])

    shorter = {"fields": {"issued_by": {"value": "ГУ МВД ПО МОСКОВСКОЙ", "confidence": 0.81}}}
    longer = {"fields": {"issued_by": {"value": "ГУ МВД ПО МОСКОВСКОЙ ОБЛАСТИ", "confidence": 0.8}}}
    assert merge_parsed(shorter, longer)["fields"]["issued_by"]["value"].endswith("ОБЛАСТИ")
    better = {"fields": {"issued_by": {"value": "Другой текст", "confidence": 0.95}}}
    assert merge_parsed(shorter, better)["fields"]["issued_by"]["value"] == "Другой текст"
