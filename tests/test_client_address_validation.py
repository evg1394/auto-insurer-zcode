from auto_insurer.schemas import ClientAddressCreate


def test_client_address_requires_nonblank_full_address():
    try:
        ClientAddressCreate(full_address="   ")
    except ValueError as error:
        assert "Укажите адрес" in str(error)
    else:
        raise AssertionError("blank address must be rejected")


def test_client_address_normalizes_text_and_preserves_dadata_source():
    address = ClientAddressCreate(
        full_address="  Москва, ул. Тестовая, д. 1  ",
        fias_id=" fias-123 ",
        city=" Москва ",
        source="dadata",
    )
    assert address.full_address == "Москва, ул. Тестовая, д. 1"
    assert address.fias_id == "fias-123"
    assert address.city == "Москва"
    assert address.source == "dadata"


def test_client_address_manual_entry_does_not_require_provider_metadata():
    address = ClientAddressCreate(full_address="Москва, ул. Тестовая, д. 1")
    assert address.source == "manual"
    assert address.fias_id is None
