from src.core.security import (
    decrypt_secret,
    encrypt_secret,
    hash_password,
    is_sensitive_field,
    redact_sensitive,
    strip_sensitive,
    verify_password,
)


def test_password_hash_round_trip():
    stored = hash_password("correct horse battery staple")

    assert stored.startswith("scrypt$")
    assert verify_password("correct horse battery staple", stored)
    assert not verify_password("wrong", stored)


def test_encrypted_secret_round_trip():
    secret = "smtp-provider-password"
    encrypted = encrypt_secret(secret)

    assert encrypted != secret
    assert decrypt_secret(encrypted) == secret


def test_sensitive_field_detection():
    assert is_sensitive_field("password")
    assert is_sensitive_field("password_hash")
    assert is_sensitive_field("passwd")
    assert is_sensitive_field("pwd")
    assert is_sensitive_field("smtp_password")
    assert is_sensitive_field("reset_token")
    assert is_sensitive_field("client_secret")
    assert is_sensitive_field("credential")
    assert is_sensitive_field("private_key")
    assert not is_sensitive_field("title")


def test_strip_and_redact_sensitive_are_recursive():
    value = {
        "email": "a@example.com",
        "password": "hunter2",
        "profile": {"locale": "vi", "api_key": "secret-key"},
        "items": [{"token": "abc", "name": "x"}],
    }

    assert strip_sensitive(value) == {
        "email": "a@example.com",
        "profile": {"locale": "vi"},
        "items": [{"name": "x"}],
    }
    assert redact_sensitive(value) == {
        "email": "a@example.com",
        "password": "***",
        "profile": {"locale": "vi", "api_key": "***"},
        "items": [{"token": "***", "name": "x"}],
    }
