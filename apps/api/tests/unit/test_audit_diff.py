from src.modules.audit.service import diff_changes


def test_diff_changes_keeps_only_changed_fields():
    changes = diff_changes(
        {"title": "old", "state": "todo", "estimate": None},
        {"title": "new", "state": "todo", "estimate": 3},
    )

    assert changes == {
        "estimate": {"before": None, "after": 3},
        "title": {"before": "old", "after": "new"},
    }


def test_diff_changes_create_and_delete_shapes():
    created = diff_changes(None, {"title": "new"})
    deleted = diff_changes({"title": "old"}, None)

    assert created == {"title": {"before": None, "after": "new"}}
    assert deleted == {"title": {"before": "old", "after": None}}


def test_diff_changes_drops_sensitive_fields_recursively():
    changes = diff_changes(
        {
            "email": "a@example.com",
            "password_hash": "old-hash",
            "reset_token": "old-token",
            "profile": {"locale": "vi", "smtp_password": "old"},
        },
        {
            "email": "a@example.com",
            "password_hash": "new-hash",
            "reset_token": "new-token",
            "profile": {"locale": "en", "smtp_password": "new"},
        },
    )

    assert "password_hash" not in changes
    assert "reset_token" not in changes
    assert changes == {
        "profile": {"before": {"locale": "vi"}, "after": {"locale": "en"}}
    }


def test_diff_changes_omits_field_when_only_sensitive_nested_value_changed():
    changes = diff_changes(
        {"settings": {"smtp_password": "old", "host": "smtp.example.com"}},
        {"settings": {"smtp_password": "new", "host": "smtp.example.com"}},
    )

    assert changes == {}
