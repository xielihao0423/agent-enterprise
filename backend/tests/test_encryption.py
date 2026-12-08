import jwt
import pytest

from app.config import get_settings
from app.security import decrypt_secret, encode_jwt, encrypt_secret, hash_password, mask_secret, verify_password

KEY = get_settings().encryption_key


def test_password_pbkdf2_hash_and_verify():
    encoded = hash_password("password-123")
    assert encoded.startswith("pbkdf2_sha256$")
    assert verify_password("password-123", encoded)
    assert not verify_password("wrong", encoded)


def test_encrypted_secret_is_not_plaintext():
    encrypted = encrypt_secret("sk-secret-value", KEY)
    assert "sk-secret-value" not in encrypted
    assert decrypt_secret(encrypted, KEY) == "sk-secret-value"


def test_encryption_is_nondeterministic():
    assert encrypt_secret("same", KEY) != encrypt_secret("same", KEY)


def test_wrong_key_fails_closed():
    encrypted = encrypt_secret("value", KEY)
    with pytest.raises(ValueError):
        decrypt_secret(encrypted, "wrong-key-0123456789")


def test_mask_secret_hides_middle():
    assert mask_secret("sk-1234567890abcd") == "sk-****abcd"


def test_jwt_contains_user_and_role(client):
    from app.database import get_session_factory
    from app.models import User
    with get_session_factory()() as db:
        user = db.scalar(__import__("sqlalchemy").select(User).where(User.username == "admin"))
        token = encode_jwt(user, get_settings())
    payload = jwt.decode(token, get_settings().jwt_secret, algorithms=[get_settings().jwt_algorithm])
    assert payload["role"] == "admin"
