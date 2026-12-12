from src.modules.identity.rules import normalize_email
from src.modules.identity.service import _request_ip


def test_normalize_email_strips_and_lowercases_in_python():
    assert normalize_email("  User@Example.COM ") == "user@example.com"
    assert normalize_email("already@example.com") == "already@example.com"


def test_request_ip_falls_back_to_unknown_outside_a_request():
    assert _request_ip() == "unknown"
