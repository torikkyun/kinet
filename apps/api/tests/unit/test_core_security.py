import hashlib

from src.core.security import (
    decrypt_secret,
    encrypt_secret,
    generate_token,
    hash_password,
    hash_token,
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


def test_verify_password_treats_a_missing_hash_as_a_normal_failure():
    # An invited user or an unknown email has no stored hash. Login must fail
    # cleanly instead of raising (K7).
    assert verify_password("anything", None) is False


def test_verify_password_still_hashes_when_the_hash_is_missing(monkeypatch):
    stored = hash_password("anything")
    calls = []
    real_scrypt = hashlib.scrypt

    def counting_scrypt(*args, **kwargs):
        calls.append(args)
        return real_scrypt(*args, **kwargs)

    monkeypatch.setattr(hashlib, "scrypt", counting_scrypt)

    assert verify_password("anything", None) is False
    assert len(calls) == 1

    assert verify_password("anything", stored) is True
    assert len(calls) == 2


def test_encrypted_secret_round_trip():
    secret = "smtp-provider-password"
    encrypted = encrypt_secret(secret)

    assert encrypted != secret
    assert decrypt_secret(encrypted) == secret


def test_generated_tokens_are_unique_url_safe_and_long_enough():
    tokens = {generate_token() for _ in range(50)}

    assert len(tokens) == 50
    # 32 random bytes, base64url encoded without padding.
    assert all(len(token) >= 43 for token in tokens)
    assert all(
        set(token)
        <= set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")
        for token in tokens
    )


def test_token_hash_is_deterministic_and_unique_indexable():
    token = generate_token()
    first = hash_token(token)

    assert first == hash_token(token)
    assert len(first) == 64
    assert int(first, 16) >= 0
    assert hash_token(generate_token()) != first
    assert first != token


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
    assert not is_sensitive_field("has_password")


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
