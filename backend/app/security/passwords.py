import re

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

# argon2-cffi's PasswordHasher uses Argon2id by default.
_hasher = PasswordHasher()
# Verified against when the user does not exist, so timing doesn't reveal valid emails.
_DUMMY_HASH = _hasher.hash("securevault-dummy-password")

MIN_LEN, MAX_LEN = 12, 128
_COMMON = {"password1234", "123456789012", "qwerty123456", "administrator", "welcome12345", "letmein12345"}


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def verify_dummy(password: str) -> None:
    verify_password(_DUMMY_HASH, password)


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def validate_password_policy(password: str, *, email: str | None = None, full_name: str | None = None) -> list[str]:
    problems = []
    if len(password) < MIN_LEN:
        problems.append(f"Must be at least {MIN_LEN} characters.")
    if len(password) > MAX_LEN:
        problems.append(f"Must be at most {MAX_LEN} characters.")
    if not re.search(r"[a-z]", password):
        problems.append("Must include a lowercase letter.")
    if not re.search(r"[A-Z]", password):
        problems.append("Must include an uppercase letter.")
    if not re.search(r"\d", password):
        problems.append("Must include a digit.")
    if not re.search(r"[^A-Za-z0-9]", password):
        problems.append("Must include a symbol.")
    low = password.lower()
    if low in _COMMON:
        problems.append("Too common.")
    if email and len(email.split("@")[0]) >= 4 and email.split("@")[0].lower() in low:
        problems.append("Must not contain your email name.")
    if full_name:
        for part in full_name.lower().split():
            if len(part) >= 4 and part in low:
                problems.append("Must not contain your name.")
                break
    return problems
