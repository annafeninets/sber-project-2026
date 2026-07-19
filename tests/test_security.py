from app.security import create_access_token, decode_access_token, hash_password, verify_password


def test_password_is_hashed_and_verified() -> None:
    encoded = hash_password("correct horse battery staple")

    assert encoded != "correct horse battery staple"
    assert verify_password("correct horse battery staple", encoded)
    assert not verify_password("wrong password", encoded)


def test_access_token_contains_user_identity() -> None:
    token, expires_in = create_access_token(42)

    assert decode_access_token(token) == 42
    assert expires_in > 0
