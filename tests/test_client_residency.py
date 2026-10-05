from auto_insurer.models import Client
from auto_insurer.schemas import ClientCreate


def test_client_supports_nonresident_flag():
    client = ClientCreate(
        last_name="Иванов",
        first_name="Иван",
        is_nonresident=True,
    )
    assert client.is_nonresident is True
    assert "is_nonresident" in Client.__table__.columns
