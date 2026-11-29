"""密码工具单元测试：哈希、验证、强度校验、bcrypt 72 字节边界。"""

import bcrypt

from app.utils.password import (
    hash_password,
    needs_rehash,
    validate_password_strength,
    verify_password,
)


def test_hash_and_verify_roundtrip():
    hashed = hash_password("Str0ngPass")
    assert hashed != "Str0ngPass"
    assert verify_password("Str0ngPass", hashed) is True
    assert verify_password("wrong", hashed) is False


def test_password_longer_than_72_bytes_is_truncated_consistently():
    prefix = "a" * 72
    hashed = hash_password(prefix + "TAIL-ONE")
    assert verify_password(prefix + "TAIL-TWO", hashed) is True


def test_invalid_hash_returns_false():
    assert verify_password("x", "not-a-bcrypt-hash") is False


def test_needs_rehash_for_low_rounds():
    low = bcrypt.hashpw(b"pw", bcrypt.gensalt(rounds=4)).decode()
    assert needs_rehash(low) is True
    assert needs_rehash(hash_password("pw")) is False
    assert needs_rehash("garbage") is False


def test_validate_password_strength_returns_bool():
    assert validate_password_strength("Str0ngPass") is True
    assert validate_password_strength("short1A") is False
    assert validate_password_strength("lowercase1") is False
    assert validate_password_strength("UPPERCASE1") is False
    assert validate_password_strength("NoDigitsHere") is False
    # 必须是 bool，而不是 re.Match
    assert isinstance(validate_password_strength("Str0ngPass"), bool)
