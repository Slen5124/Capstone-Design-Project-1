import hashlib
import json
import os
import sys
import time
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1] / "src" / "portal"
sys.path.insert(0, str(BACKEND))
import portal_auth  # noqa: E402


def account_record(username="brea-field", password="field-secret", role="field", site="brea"):
    salt = bytes.fromhex("11" * 16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=portal_auth.SCRYPT_N,
                            r=portal_auth.SCRYPT_R, p=portal_auth.SCRYPT_P,
                            dklen=portal_auth.SCRYPT_DKLEN)
    return {
        "username": username, "password_salt": salt.hex(), "password_hash": digest.hex(),
        "role": role, "site_code": site, "schedule_id": "00000000-0000-0000-0000-000000000001",
        "token": "server-only-project-token-" + username,
    }


def write_store(tmp_path, *accounts, mode=0o600):
    path = tmp_path / "accounts.private.json"
    path.write_text(json.dumps({"accounts": list(accounts)}), encoding="utf-8")
    os.chmod(path, mode)
    return path


def test_session_storage_has_a_fixed_bound(tmp_path,monkeypatch):
    monkeypatch.setattr(portal_auth,'MAX_SESSIONS',2)
    store=portal_auth.AuthStore.load(write_store(tmp_path,account_record()))
    first=store.login('brea-field','field-secret','127.0.0.1')
    store.login('brea-field','field-secret','127.0.0.1')
    last=store.login('brea-field','field-secret','127.0.0.1')
    assert store.lookup(first['token']) is None
    assert store.lookup(last['token']) is not None


def test_load_login_lookup_and_logout_are_scoped_and_csrf_is_per_session(tmp_path):
    path = write_store(tmp_path, account_record())
    store = portal_auth.AuthStore.load(path)

    first = store.login("brea-field", "field-secret", "127.0.0.1")
    second = store.login("brea-field", "field-secret", "127.0.0.2")
    assert first["account"]["token"].startswith("server-only-project-token-")
    assert first["csrf"] != second["csrf"]
    assert store.lookup(first["token"])["account"]["site_code"] == "brea"
    assert store.logout(first["token"]) is True
    assert store.lookup(first["token"]) is None
    assert store.lookup(second["token"]) is not None


def test_bad_password_is_generic_and_rate_limited_by_username_and_ip(tmp_path):
    store = portal_auth.AuthStore.load(write_store(tmp_path, account_record()))
    for _ in range(5):
        with pytest.raises(portal_auth.AuthError, match="계정 또는 비밀번호"):
            store.login("brea-field", "wrong", "127.0.0.1")
    with pytest.raises(portal_auth.AuthError, match="잠시"):
        store.login("brea-field", "field-secret", "127.0.0.1")
    assert store.login("brea-field", "field-secret", "127.0.0.2")["account"]["role"] == "field"


def test_expired_session_is_removed_and_cookie_attributes_are_loopback_safe(tmp_path):
    store = portal_auth.AuthStore.load(write_store(tmp_path, account_record()))
    session = store.login("brea-field", "field-secret", "127.0.0.1")
    store._sessions[session["token"]]["expires_at"] = time.time() - 1
    assert store.lookup(session["token"]) is None
    cookie = portal_auth.session_cookie(session["token"], secure=False)
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie and "Secure" not in cookie
    assert "Secure" in portal_auth.session_cookie(session["token"], secure=True)


def test_store_rejects_unsafe_file_and_html_helper_does_not_echo_secret(tmp_path):
    unsafe = write_store(tmp_path, account_record(), mode=0o644)
    if os.name != "nt":
        with pytest.raises(portal_auth.AuthError, match="private"):
            portal_auth.AuthStore.load(unsafe)
    html = portal_auth.login_form(message="로그인 실패")
    assert "로그인" in html and 'type="password"' in html
    assert "field-secret" not in html and "server-only-project-token" not in html


@pytest.mark.skipif(os.name == "nt", reason="POSIX symlink permission check")
def test_store_rejects_symlink_before_resolving_path(tmp_path):
    target = write_store(tmp_path, account_record(), mode=0o600)
    link = tmp_path / "accounts-link.json"
    link.symlink_to(target)
    with pytest.raises(portal_auth.AuthError, match="private"):
        portal_auth.AuthStore.load(link)
