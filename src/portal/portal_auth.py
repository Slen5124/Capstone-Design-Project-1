"""Small, server-side authentication boundary for the loopback review portal.

The account file is intentionally separate from the Project API configuration.
It contains only the portal account metadata and a server-only API token.  The
password fields are scrypt material and are never copied into a session.

Account file schema::

    {"accounts": [{
      "username": "brea-field",
      "password_salt": "<hex>", "password_hash": "<hex>",
      "role": "field" | "hq", "site_code": "brea",
      "schedule_id": "<UUID>", "token": "<server-only Project API token>"
    }]}

The file must be a regular, non-symlink 0600 or 0640 file owned by root or
the current process user.  This module does not log credentials or tokens.
"""
from __future__ import annotations

import hashlib
import hmac
import html
import json
import os
import secrets
import stat
import time
from collections import deque
from pathlib import Path
from threading import RLock
from typing import Any


SCRYPT_N = 2**14
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_DKLEN = 32
SESSION_COOKIE_NAME = "alo_portal_session"
SESSION_TTL_SECONDS = 8 * 60 * 60
LOGIN_FAILURE_LIMIT = 5
LOGIN_FAILURE_WINDOW_SECONDS = 5 * 60
LOGIN_REQUEST_LIMIT = 30
LOGIN_REQUEST_WINDOW_SECONDS = 60
MAX_RATE_KEYS = 4096
MAX_SESSIONS = 1024
MAX_ACCOUNT_SESSIONS = 4
_HEX_BYTES = 16


class AuthError(Exception):
    """Expected authentication or account-store failure."""


def _private_file(path: Path) -> None:
    try:
        info = path.stat(follow_symlinks=False)
    except OSError as exc:
        raise AuthError("계정 저장소를 읽을 수 없습니다.") from exc
    mode = stat.S_IMODE(info.st_mode)
    owner_ok = os.name == "nt" or info.st_uid in {0, os.getuid()}
    if (path.is_symlink() or not stat.S_ISREG(info.st_mode) or not owner_ok or
            (os.name != "nt" and mode not in {0o600, 0o640})):
        raise AuthError("계정 저장소는 소유자 전용 private 파일이어야 합니다.")


def _text(value: Any, field: str, *, max_length: int = 256) -> str:
    if not isinstance(value, str) or not value or len(value) > max_length:
        raise AuthError(f"계정 저장소의 {field} 값이 올바르지 않습니다.")
    return value


def _hex(value: Any, field: str, length: int) -> bytes:
    text = _text(value, field, max_length=length * 2)
    if len(text) != length * 2:
        raise AuthError(f"계정 저장소의 {field} 값이 올바르지 않습니다.")
    try:
        return bytes.fromhex(text)
    except ValueError as exc:
        raise AuthError(f"계정 저장소의 {field} 값이 올바르지 않습니다.") from exc


def _account(raw: Any) -> dict[str, str]:
    if not isinstance(raw, dict):
        raise AuthError("계정 저장소의 계정 레코드가 올바르지 않습니다.")
    required = {"username", "password_salt", "password_hash", "role", "site_code", "schedule_id", "token"}
    if set(raw) != required:
        raise AuthError("계정 저장소의 계정 필드가 올바르지 않습니다.")
    username = _text(raw.get("username"), "username", max_length=128)
    role = raw.get("role")
    if role not in {"field", "hq"}:
        raise AuthError("계정 저장소의 role 값이 올바르지 않습니다.")
    site_code = _text(raw.get("site_code"), "site_code", max_length=128)
    schedule_id = _text(raw.get("schedule_id"), "schedule_id", max_length=128)
    token = _text(raw.get("token"), "token", max_length=4096)
    salt = _hex(raw.get("password_salt"), "password_salt", _HEX_BYTES)
    digest = _hex(raw.get("password_hash"), "password_hash", SCRYPT_DKLEN)
    # Keep only fields the portal needs.  In particular, arbitrary JSON fields
    # cannot become session data accidentally.
    return {
        "username": username,
        "password_salt": salt.hex(),
        "password_hash": digest.hex(),
        "role": role,
        "site_code": site_code,
        "schedule_id": schedule_id,
        "token": token,
    }


class AuthStore:
    """Validated account records and bounded in-memory login sessions."""

    def __init__(self, accounts: dict[str, dict[str, str]], *, clock=time.time):
        self._accounts = accounts
        self._clock = clock
        self._sessions: dict[str, dict[str, Any]] = {}
        self._failures: dict[tuple[str, str], deque[float]] = {}
        self._login_requests: dict[str, deque[float]] = {}
        self._lock = RLock()

    @classmethod
    def load(cls, path: str | os.PathLike[str], *, clock=time.time) -> "AuthStore":
        file_path = Path(path)
        _private_file(file_path)
        file_path = file_path.resolve(strict=False)
        try:
            payload = json.loads(file_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise AuthError("계정 저장소를 읽을 수 없습니다.") from exc
        if not isinstance(payload, dict) or set(payload) != {"accounts"} or not isinstance(payload["accounts"], list):
            raise AuthError("계정 저장소 형식이 올바르지 않습니다.")
        accounts: dict[str, dict[str, str]] = {}
        for raw in payload["accounts"]:
            record = _account(raw)
            if record["username"] in accounts:
                raise AuthError("계정 저장소에 중복 username이 있습니다.")
            accounts[record["username"]] = record
        if not accounts:
            raise AuthError("계정 저장소에 계정이 없습니다.")
        return cls(accounts, clock=clock)

    def _prune_failures(self, now: float) -> None:
        for key, attempts in list(self._failures.items()):
            while attempts and attempts[0] <= now - LOGIN_FAILURE_WINDOW_SECONDS:
                attempts.popleft()
            if not attempts:
                del self._failures[key]
        if len(self._failures) > MAX_RATE_KEYS:
            oldest = sorted(self._failures, key=lambda key: self._failures[key][0])
            for key in oldest[:len(self._failures) - MAX_RATE_KEYS]:
                self._failures.pop(key, None)

    def _record_failure(self, key: tuple[str, str], now: float) -> None:
        attempts = self._failures.setdefault(key, deque())
        attempts.append(now)
        self._prune_failures(now)

    def _record_login_request(self, ip: str, now: float) -> None:
        for address, attempts in list(self._login_requests.items()):
            while attempts and attempts[0] <= now - LOGIN_REQUEST_WINDOW_SECONDS:
                attempts.popleft()
            if not attempts:
                del self._login_requests[address]
        if ip not in self._login_requests and len(self._login_requests) >= MAX_RATE_KEYS:
            raise AuthError("로그인 시도가 많습니다. 잠시 후 다시 시도하세요.")
        attempts = self._login_requests.setdefault(ip, deque())
        if len(attempts) >= LOGIN_REQUEST_LIMIT:
            raise AuthError("로그인 시도가 많습니다. 잠시 후 다시 시도하세요.")
        attempts.append(now)

    @staticmethod
    def _bad_login() -> AuthError:
        return AuthError("계정 또는 비밀번호를 확인하세요.")

    def login(self, username: str, password: str, ip: str) -> dict[str, Any]:
        if not isinstance(username, str) or not isinstance(password, str) or not isinstance(ip, str):
            raise self._bad_login()
        now = self._clock()
        key = (username.casefold(), ip[:128])
        with self._lock:
            self._record_login_request(ip[:128], now)
            self._prune_failures(now)
            attempts = self._failures.get(key, ())
            if len(attempts) >= LOGIN_FAILURE_LIMIT:
                raise AuthError("로그인 시도가 많습니다. 잠시 후 다시 시도하세요.")
            record = self._find_account(username)
            valid = False
            if record is not None:
                try:
                    derived = hashlib.scrypt(password.encode("utf-8"),
                        salt=bytes.fromhex(record["password_salt"]), n=SCRYPT_N,
                        r=SCRYPT_R, p=SCRYPT_P, dklen=SCRYPT_DKLEN)
                    valid = hmac.compare_digest(derived, bytes.fromhex(record["password_hash"]))
                except (UnicodeEncodeError, ValueError):
                    valid = False
            if not valid:
                self._record_failure(key, now)
                raise self._bad_login()
            self._failures.pop(key, None)
            for old_token,old_session in list(self._sessions.items()):
                if old_session['expires_at']<=now:self._sessions.pop(old_token,None)
            own_sessions = [token for token, session in self._sessions.items()
                            if session['account']['username'] == record['username']]
            if len(own_sessions) >= MAX_ACCOUNT_SESSIONS or len(self._sessions) >= MAX_SESSIONS:
                if not own_sessions:
                    raise AuthError("현재 로그인 사용자가 많습니다. 잠시 후 다시 시도하세요.")
                self.logout(own_sessions[0])
            token = secrets.token_urlsafe(32)
            session = {
                "token": token,
                "csrf": secrets.token_urlsafe(32),
                "created_at": now,
                "expires_at": now + SESSION_TTL_SECONDS,
                "account": self._session_account(record),
            }
            self._sessions[token] = session
            return self._copy_session(session)

    def _find_account(self, username):
        return self._accounts.get(username)

    def _session_account(self, record):
        return {key: record[key] for key in ("username", "role", "site_code", "schedule_id", "token")}

    def lookup(self, cookie_token: str) -> dict[str, Any] | None:
        if not isinstance(cookie_token, str) or not cookie_token:
            return None
        now = self._clock()
        with self._lock:
            session = self._sessions.get(cookie_token)
            if session is None:
                return None
            if session["expires_at"] <= now:
                self._sessions.pop(cookie_token, None)
                return None
            return self._copy_session(session)

    def logout(self, token: str) -> bool:
        if not isinstance(token, str):
            return False
        with self._lock:
            return self._sessions.pop(token, None) is not None

    @staticmethod
    def _copy_session(session: dict[str, Any]) -> dict[str, Any]:
        return {**session, "account": dict(session["account"])}


def session_cookie(token: str, *, secure: bool = False, max_age: int = SESSION_TTL_SECONDS) -> str:
    """Return a loopback-safe Set-Cookie value; add Secure only for HTTPS."""
    if not isinstance(token, str) or not token:
        raise AuthError("세션 토큰이 없습니다.")
    value = f"{SESSION_COOKIE_NAME}={token}; Path=/; Max-Age={int(max_age)}; HttpOnly; SameSite=Strict"
    return value + ("; Secure" if secure else "")


def clear_session_cookie(*, secure: bool = False) -> str:
    value = f"{SESSION_COOKIE_NAME}=; Path=/; Max-Age=0; HttpOnly; SameSite=Strict"
    return value + ("; Secure" if secure else "")


def login_form(*, action: str = "/login", message: str = "") -> str:
    """Render the public sign-in page without account or credential data."""
    safe_action, safe_message = html.escape(action, quote=True), html.escape(message)
    english_message = 'Check your username and password, then try again.' if message else ''
    form = f'''<form id="sign-in" method="post" action="{safe_action}">
      <p class="notice" id="login-error" role="alert" data-ko="{safe_message}" data-en="{english_message}">{safe_message}</p>
      <label class="field" for="username"><span class="label-line"><span data-ko="사용자 이름" data-en="Username">사용자 이름</span><small>ACCOUNT</small></span><span class="input-wrap" style="display:block">
        <svg class="field-icon" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.3" aria-hidden="true"><circle cx="10" cy="6" r="3"/><path d="M4 17v-2a6 6 0 0 1 12 0v2"/></svg>
        <input id="username" name="username" type="text" autocomplete="username" autocapitalize="none" spellcheck="false" maxlength="128" data-placeholder-ko="사용자 이름을 입력하세요" data-placeholder-en="Enter your username" placeholder="사용자 이름을 입력하세요" required></span></label>
      <label class="field" for="password"><span class="label-line"><span data-ko="비밀번호" data-en="Password">비밀번호</span><small>PASSWORD</small></span><span class="input-wrap" style="display:block">
        <svg class="field-icon" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.3" aria-hidden="true"><rect x="4" y="9" width="12" height="8" rx="2"/><path d="M6.5 9V6a3.5 3.5 0 0 1 7 0v3"/></svg>
        <input id="password" name="password" type="password" autocomplete="current-password" maxlength="256" data-placeholder-ko="비밀번호를 입력하세요" data-placeholder-en="Enter your password" placeholder="비밀번호를 입력하세요" required>
        <button class="reveal" id="reveal" type="button" aria-label="비밀번호 표시" aria-pressed="false"><svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.3" aria-hidden="true"><path d="M1.5 10s3-5.5 8.5-5.5 8.5 5.5 8.5 5.5-3 5.5-8.5 5.5S1.5 10 1.5 10Z"/><circle cx="10" cy="10" r="2.5"/></svg></button></span></label>
      <p class="caps" id="caps" hidden data-ko="Caps Lock이 켜져 있습니다." data-en="Caps Lock is on.">Caps Lock이 켜져 있습니다.</p>
      <button class="submit" type="submit"><span data-ko="로그인" data-en="Sign in">로그인</span><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" aria-hidden="true"><path d="M4 12h16m-6-6 6 6-6 6"/></svg></button>
    </form><p class="join-link"><span data-ko="처음 방문하셨나요?" data-en="New to the workspace?">처음 방문하셨나요?</span> <a href="/signup" data-ko="회원가입 신청" data-en="Request an account">회원가입 신청</a></p>'''
    return _login_layout(form, '프로젝트를 이어가세요.', 'Welcome back.',
                         '현장의 일정과 기록, 다음 단계를 한곳에서 확인하세요.',
                         'Your schedules, site updates and next steps. All in one place.')


def account_page(*, username: str, role: str, csrf: str, continue_url: str, can_approve: bool = False) -> str:
    """Render the account/logout state with the same visual shell."""
    label = '중앙관리자' if role == 'hq' else '현장관리자'
    english = 'HQ manager' if role == 'hq' else 'Site manager'
    form = f'''<div class="account"><strong>{html.escape(username)}</strong><span data-ko="{label}" data-en="{english}">{label}</span></div>
      <a class="submit" href="{html.escape(continue_url, quote=True)}"><span data-ko="워크스페이스로 이동" data-en="Open workspace">워크스페이스로 이동</span><span aria-hidden="true">→</span></a>
      <form method="post" action="/logout"><input type="hidden" name="csrf" value="{html.escape(csrf, quote=True)}"><button class="submit logout" type="submit" data-ko="로그아웃" data-en="Sign out">로그아웃</button></form>'''
    if can_approve:
        form += '<p class="join-link"><a href="/account-requests" data-ko="가입 승인 관리" data-en="Account approvals">가입 승인 관리</a></p>'
    return _login_layout(form, '다시 이어갈 준비가 됐어요.', 'Ready when you are.',
                         '로그인한 계정으로 워크스페이스를 열 수 있습니다.',
                         'You are signed in. Continue to your workspace.')


def _login_layout(form: str, title_ko: str, title_en: str, intro_ko: str, intro_en: str, *, page_title: str = 'Sign in') -> str:
    template = Path(__file__).with_name('login.html').read_text(encoding='utf-8')
    template = template.replace('<title>ALOHA · Sign in</title>', '<title>ALOHA · '+html.escape(page_title)+'</title>')
    for marker, value in [('TITLE_KO', title_ko), ('TITLE_EN', title_en), ('INTRO_KO', intro_ko), ('INTRO_EN', intro_en)]:
        template = template.replace('{{' + marker + '}}', html.escape(value, quote=True))
    return template.replace('{{FORM}}', form)
