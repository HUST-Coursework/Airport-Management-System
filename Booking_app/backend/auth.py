"""Xác thực Quản trị viên — chỉ dùng thư viện chuẩn (không thêm dependency).

- Mật khẩu băm bằng PBKDF2-HMAC-SHA256 (có salt).
- Token đăng nhập là chuỗi ký HMAC-SHA256 không trạng thái (stateless):
  payload "username:expiry" + chữ ký → không cần lưu session ở server.
"""
import base64
import hashlib
import hmac
import os
import secrets
import time

SECRET_KEY = os.getenv("ADMIN_SECRET_KEY", "vnair-admin-dev-secret-change-me")
TOKEN_TTL = 8 * 3600  # token sống 8 giờ
PBKDF2_ITERATIONS = 100_000


# ---------------------------------------------------------------------------
# Băm & kiểm tra mật khẩu
# ---------------------------------------------------------------------------
def hash_password(password: str, salt: str | None = None) -> str:
    if salt is None:
        salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _algo, iterations, salt, hexhash = stored.split("$")
        dk = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iterations))
        return hmac.compare_digest(dk.hex(), hexhash)
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Token ký HMAC (stateless)
# ---------------------------------------------------------------------------
def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def create_token(subject: str, kind: str = "admin") -> str:
    """Token ký HMAC cho một chủ thể (admin/customer).

    payload = "kind|subject|expiry" — dùng '|' làm dấu phân tách nên token của
    quản trị (kind=admin) và khách hàng (kind=customer) không thể dùng lẫn nhau.
    """
    expiry = int(time.time()) + TOKEN_TTL
    payload = f"{kind}|{subject}|{expiry}".encode()
    signature = hmac.new(SECRET_KEY.encode(), payload, hashlib.sha256).digest()
    return f"{_b64(payload)}.{_b64(signature)}"


def verify_token(token: str, kind: str = "admin") -> str | None:
    """Trả về subject nếu token hợp lệ, đúng loại (kind) & chưa hết hạn, ngược lại None."""
    try:
        payload_b64, sig_b64 = token.split(".")
        payload = _unb64(payload_b64)
        signature = _unb64(sig_b64)
        expected = hmac.new(SECRET_KEY.encode(), payload, hashlib.sha256).digest()
        if not hmac.compare_digest(signature, expected):
            return None
        tok_kind, subject, expiry = payload.decode().split("|")
        if tok_kind != kind:
            return None
        if int(expiry) < time.time():
            return None
        return subject
    except Exception:
        return None
