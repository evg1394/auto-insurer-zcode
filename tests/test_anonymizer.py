"""Anonymiser: known values and stray patterns disappear, restore brings them back, nothing leaks."""
from auto_insurer.services.anonymizer import Anonymizer

SAMPLE = (
    "Клиент Иванов Иван Петрович, тел. +7 (912) 345-67-89, почта ivan@example.com, паспорт 45 12 345678, "
    "VIN XTA210930Y2765432, номер А123ВС77. Иванов просит расчёт. Резерв 8 900 111-22-33."
)


def _prepared() -> Anonymizer:
    anon = Anonymizer()
    anon.register("ФИО", "Иванов Иван Петрович")
    return anon


def test_no_personal_value_survives():
    out = _prepared().anonymize(SAMPLE)
    for secret in ("Иванов", "Иван", "Петрович", "912", "345-67-89", "ivan@example.com", "45 12 345678",
                   "XTA210930Y2765432", "А123ВС77", "111-22-33"):
        assert secret not in out, secret
    assert "[ФИО_1]" in out and "[ТЕЛЕФОН_1]" in out and "[EMAIL_1]" in out


def test_restore_round_trips_exactly():
    anon = _prepared()
    assert anon.restore(anon.anonymize(SAMPLE)) == SAMPLE


def test_same_value_gets_same_label_and_case_is_ignored():
    anon = Anonymizer()
    anon.register("ФИО", "Иванов Иван")
    out = anon.anonymize("ИВАНОВ звонил, иванов иван ждёт, Иванов")
    assert out.count("[ФИО_") == 3 and len(set(out.replace(",", "").split()) & {"[ФИО_2]"}) == 1


def test_registered_address_and_empty_values():
    anon = Anonymizer()
    anon.register("АДРЕС", "г Москва, ул Ленина, д 5")
    anon.register("АДРЕС", None)
    anon.register("АДРЕС", "   ")
    out = anon.anonymize("Живёт: г Москва, ул Ленина, д 5.")
    assert out == "Живёт: [АДРЕС_1]."


def test_unknown_labels_and_plain_text_are_untouched():
    anon = Anonymizer()
    assert anon.restore("Ответ [ФИО_9] и [что-то]") == "Ответ [ФИО_9] и [что-то]"
    assert anon.anonymize("ОСАГО на год, цена 9 000 ₽") == "ОСАГО на год, цена 9 000 ₽"


def test_prices_and_dates_are_not_mistaken_for_passports():
    anon = Anonymizer()
    text = "Сумма 12 345 678 ₽ до 13.11.2026"
    assert anon.anonymize(text) == text
