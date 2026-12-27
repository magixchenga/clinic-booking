import base64
import hashlib
import hmac
import json
import os
import time

from app.config import DATABASE_URL

# Set SECRET_KEY in production. Fallback is derived from DATABASE_URL (itself a secret)
# so tokens survive restarts/cold starts on hosts where no key was configured.
SECRET = (os.getenv("SECRET_KEY") or hashlib.sha256(f"clinic-token:{DATABASE_URL}".encode()).hexdigest()).encode()
TOKEN_TTL = 24 * 3600


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    h = hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1, dklen=32)
    return f"scrypt${salt.hex()}${h.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        _, salt, expected = stored.split("$")
        calc = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(calc.hex(), expected)
    except Exception:
        return False


DUMMY_HASH = hash_password("timing-equaliser")  # verified against when the email is unknown


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def _sign(payload: str) -> str:
    return _b64(hmac.new(SECRET, payload.encode(), hashlib.sha256).digest())


def make_token(subject_id: int, role: str, ttl: int = TOKEN_TTL) -> str:
    payload = _b64(json.dumps({"sub": subject_id, "role": role, "exp": int(time.time()) + ttl}).encode())
    return f"{payload}.{_sign(payload)}"


def read_token(token: str) -> tuple[int, str] | None:
    try:
        payload, sig = token.split(".")
        if not hmac.compare_digest(sig, _sign(payload)):
            return None
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        if data["exp"] < time.time() or data["role"] not in ("patient", "doctor"):
            return None
        return int(data["sub"]), data["role"]
    except Exception:
        return None
