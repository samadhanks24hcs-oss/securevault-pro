import hashlib
import secrets


def generate_token() -> str:
    """256 bits from the OS CSPRNG, URL-safe."""
    return secrets.token_urlsafe(32)


def hash_token(raw: str) -> str:
    """Only this hash is stored. Tokens are high-entropy, so SHA-256 is sufficient (no salt/KDF needed)."""
    return hashlib.sha256(raw.encode()).hexdigest()
