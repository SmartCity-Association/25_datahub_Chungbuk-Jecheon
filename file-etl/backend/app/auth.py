import hashlib
import hmac
import secrets
from collections import defaultdict, deque
from threading import Lock
from time import monotonic

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session
from itsdangerous import BadSignature, URLSafeTimedSerializer

from .config import ADMIN_PASSWORD, ADMIN_USERNAME, COOKIE_NAME, SECRET_KEY, TOKEN_MAX_AGE
from .db import ApiKey, get_db

serializer = URLSafeTimedSerializer(SECRET_KEY, salt="chungbuk-etl-auth-v1")
_salt = secrets.token_bytes(16)
_password_hash = hashlib.pbkdf2_hmac("sha256", ADMIN_PASSWORD.encode(), _salt, 210000)
_attempts = defaultdict(deque)
_lock = Lock()


def login(username: str, password: str, ip: str) -> str:
    timestamp = monotonic()
    with _lock:
        attempts = _attempts[ip]
        while attempts and attempts[0] < timestamp - 300:
            attempts.popleft()
        if len(attempts) >= 15:
            raise HTTPException(429, "로그인 시도가 많습니다. 5분 후 다시 시도하세요.")
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), _salt, 210000)
    if not (hmac.compare_digest(username.encode(), ADMIN_USERNAME.encode()) and hmac.compare_digest(digest, _password_hash)):
        with _lock:
            _attempts[ip].append(timestamp)
        raise HTTPException(401, "아이디 또는 비밀번호가 올바르지 않습니다.")
    with _lock:
        _attempts.pop(ip, None)
    return serializer.dumps({"username": ADMIN_USERNAME})


def require_auth(request: Request):
    authorization = request.headers.get("authorization", "")
    token = authorization[7:] if authorization.lower().startswith("bearer ") else request.cookies.get(COOKIE_NAME)
    if not token:
        raise HTTPException(401, "로그인이 필요합니다.", headers={"WWW-Authenticate": "Bearer"})
    try:
        data = serializer.loads(token, max_age=TOKEN_MAX_AGE)
        if data.get("username") != ADMIN_USERNAME:
            raise BadSignature("Unknown user")
    except BadSignature:
        raise HTTPException(401, "인증이 만료되었습니다. 다시 로그인하세요.", headers={"WWW-Authenticate": "Bearer"})
    return data


def optional_auth(request: Request):
    try:
        return require_auth(request)
    except HTTPException:
        return None


def require_api_key(request: Request, db: Session = Depends(get_db)):
    header = request.headers.get("x-api-key")
    query = request.query_params.get("secret_key")
    if len(request.query_params.getlist("secret_key")) > 1 or (header and query and not hmac.compare_digest(header.encode(), query.encode())):
        raise HTTPException(401, "API 키를 하나만 지정하세요.")
    supplied = header or query
    if not supplied or len(supplied) > 512:
        raise HTTPException(401, "데이터 조회에는 X-API-Key 헤더 또는 secret_key 파라미터가 필요합니다.")
    configured = db.get(ApiKey, 1)
    expected = configured.key_hash if configured else "0" * 64
    digest = hashlib.sha256(supplied.encode()).hexdigest()
    if not hmac.compare_digest(digest, expected) or configured is None:
        raise HTTPException(401, "API 키가 올바르지 않거나 교체되었습니다.")
    return True
