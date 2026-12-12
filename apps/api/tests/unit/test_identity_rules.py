from src.modules.identity.rules import normalize_email


def test_normalize_email_strips_and_lowercases_in_python():
    assert normalize_email("  User@Example.COM ") == "user@example.com"
    assert normalize_email("already@example.com") == "already@example.com"
