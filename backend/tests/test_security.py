from app.core.security import hash_password, needs_rehash, verify_password


def test_hash_and_verify():
    h = hash_password("Secret@123")
    assert h != "Secret@123"
    assert h.startswith("$argon2id$")
    assert verify_password("Secret@123", h)
    assert not verify_password("wrong", h)
    assert not needs_rehash(h)


def test_same_password_gets_different_salt():
    assert hash_password("abc") != hash_password("abc")


def test_verify_garbage_hash_returns_false():
    assert not verify_password("abc", "not-a-hash")
