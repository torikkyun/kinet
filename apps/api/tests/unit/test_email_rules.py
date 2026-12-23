import uuid
from datetime import UTC, datetime

import pytest
from pydantic import TypeAdapter, ValidationError

from src.core.schemas import Email
from src.modules.instance.schemas import FailedEmailRead

_EMAIL = TypeAdapter(Email)


@pytest.mark.parametrize(
    "value",
    ["a,b@x.vn", "a@x.vn,b@y.vn", '"a b"@x.vn', "=?utf-8?q?a?=@x.vn", "a;b@x.vn"],
)
def test_addresses_that_could_name_two_mailboxes_are_rejected(value):
    with pytest.raises(ValidationError):
        _EMAIL.validate_python(value)


def test_an_address_with_quote_and_plus_is_accepted():
    assert _EMAIL.validate_python("a.b+c_d'e@mail.x.vn") == "a.b+c_d'e@mail.x.vn"


def test_failed_email_list_shows_a_legacy_recipient_it_cannot_validate():
    row = FailedEmailRead(
        id=uuid.uuid4(),
        kind="invite",
        to_email="a,b@x.vn",
        attempts=1,
        status="failed",
        created_at=datetime.now(UTC),
    )

    assert row.to_email == "a,b@x.vn"
