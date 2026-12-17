import pytest

from src.core.errors import AppError, ErrorCode
from src.modules.instance.email import render_template


def test_render_escapes_body_values_and_rejects_subject_line_breaks():
    variables = {"workspace_name": "<Workspace & Co>\r\nBcc: attacker@example.com"}

    with pytest.raises(AppError) as error:
        render_template(
            "invite",
            "Hello {{workspace_name}}",
            "<p>{{workspace_name}}</p>",
            variables,
        )

    assert error.value.code == ErrorCode.BAD_REQUEST

    subject, body = render_template(
        "invite",
        "Hello {{workspace_name}}",
        "<p>{{workspace_name}}</p>",
        {"workspace_name": "<Workspace & Co>"},
    )
    assert subject == "Hello <Workspace & Co>"
    assert body == "<p>&lt;Workspace &amp; Co&gt;</p>"
