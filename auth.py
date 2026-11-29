from datetime import datetime, timedelta, timezone
import os
import re
import secrets
import time
from typing import Optional
import bcrypt
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import jwt
from jwt import PyJWTError as JWTError
from pydantic import BaseModel

from database import (
    User,
    LoginHistory,
    get_db,
    settings,
    encrypt_pending_password,
    decrypt_pending_password,
    random_password,
)
from audit import log_action

router = APIRouter(prefix="/api/auth", tags=["auth"])

ALGORITHM = "HS256"
TOKEN_EXPIRY_HOURS = 720  # 30 days

# ---------------------------------------------------------------- passwords

def generate_token(num_bytes: int = 32) -> str:
    return secrets.token_urlsafe(num_bytes)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode(), hashed.encode())


# ---------------------------------------------------------------- session cookie

def set_auth_cookie(response: Response, token: str, request: Request = None):
    """Set the zenith_token cookie with secure=True except on localhost dev."""
    secure = True
    if request is not None:
        host = (request.url.hostname or "").lower()
        if host in ("localhost", "127.0.0.1", "0.0.0.0", "::1"):
            secure = False
    response.set_cookie(
        key="zenith_token",
        value=token,
        httponly=True,
        samesite="lax",
        secure=secure,
        max_age=TOKEN_EXPIRY_HOURS * 3600,
    )


# ---------------------------------------------------------------- brute-force protection
# In-memory sliding-window failure tracker (fine for a single-instance deploy on Railway).
_rate: dict = {}
_RATE_WINDOW = 600  # seconds


def _prune(key: str, window: int):
    now = time.time()
    lst = _rate.setdefault(key, [])
    while lst and now - lst[0] > window:
        lst.pop(0)
    return lst


def _record_failure(key: str, window: int = _RATE_WINDOW):
    _prune(key, window).append(time.time())


def _clear_failures(key: str):
    _rate.pop(key, None)


def _raise_if_locked(key: str, limit: int, window: int = _RATE_WINDOW):
    lst = _prune(key, window)
    if len(lst) >= limit:
        wait = max(1, int(window - (time.time() - lst[0])) + 1)
        raise HTTPException(
            status_code=429,
            detail=f"Too many attempts. Try again in about {wait // 60} minute(s) {wait % 60}s.",
            headers={"Retry-After": str(wait)},
        )


def _client_ip(request: Request) -> str:
    """The caller's real IP, in a way the caller can't fake.

    Railway's edge proxy APPENDS the address it saw to X-Forwarded-For, so the
    left-most entries are whatever the client chose to send (spoofable) and
    only the right-most one is trustworthy. X-Real-IP, when present, is set by
    the proxy itself and wins. TRUSTED_PROXY_HOPS lets a deploy behind an extra
    proxy (e.g. Cloudflare in front of Railway) skip that many right-hand hops.
    """
    real = (request.headers.get("x-real-ip") or "").strip()
    if real:
        return real[:64]
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        parts = [p.strip() for p in fwd.split(",") if p.strip()]
        try:
            hops = max(0, int(os.getenv("TRUSTED_PROXY_HOPS", "0") or 0))
        except ValueError:
            hops = 0
        if parts:
            return parts[max(0, len(parts) - 1 - hops)][:64]
    return request.client.host if request.client else "unknown"


def _block_guard(ip: str):
    """A place the Owner (or Zelpophai) has blocked never gets as far as a password."""
    try:
        import secops
        if secops.is_blocked(ip):
            raise HTTPException(
                status_code=403,
                detail="Sign-ins from this place have been blocked. If this is a mistake, contact the site owner.",
            )
    except HTTPException:
        raise
    except Exception:
        pass


async def _autoblock(db, ip: str):
    """Block a place that has got far too many passwords wrong. Never fatal."""
    try:
        import secops
        await secops.note_failure(db, ip)
    except Exception:
        pass


def _login_guard(prefix: str, username: str, ip: str):
    """Checked BEFORE the password is verified, so a locked-out guesser can't
    keep trying (the old code only complained after a wrong guess, so a right
    guess always went through). Locks are per username+IP, so someone hammering
    the owner's username from their own network can't lock the real owner out;
    a very high per-username ceiling still slows attacks spread across many IPs."""
    u = (username or "").lower()
    _raise_if_locked(f"{prefix}:userip:{u}:{ip}", limit=5)
    _raise_if_locked(f"{prefix}:ip:{ip}", limit=20)
    _raise_if_locked(f"{prefix}:user:{u}", limit=60)


def _login_failed(prefix: str, username: str, ip: str):
    u = (username or "").lower()
    for k in (f"{prefix}:userip:{u}:{ip}", f"{prefix}:ip:{ip}", f"{prefix}:user:{u}"):
        _record_failure(k)


def _login_ok(prefix: str, username: str, ip: str):
    _clear_failures(f"{prefix}:userip:{(username or '').lower()}:{ip}")


def _server_fingerprint(request: Request) -> str:
    """Server-side device fingerprint that farming can't dodge by clearing
    localStorage/incognito. Client-supplied device_ids are optional and fully
    spoofable, so an invite registration is ALWAYS pinned to the network it came
    from (IP + User-Agent). Same network reusing a second invite link is blocked."""
    import hashlib
    ip = _client_ip(request)
    ua = request.headers.get("user-agent", "") or ""
    raw = f"{ip}|{ua.strip().lower()}"
    return "net_" + hashlib.sha256(raw.encode("utf-8", "ignore")).hexdigest()[:40]


# ---------------------------------------------------------------- password reset email

_RESET_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I

def generate_reset_code(length: int = 7) -> str:
    """Short human-friendly reset code (no link). E.g. 'K4TQ2XM'."""
    return "".join(secrets.choice(_RESET_CODE_ALPHABET) for _ in range(length))


def _send_email_brevo(to_email: str, code: str) -> bool:
    """Send via Brevo (Sendinblue) REST API over HTTPS (port 443).
    Works on Railway, unlike direct SMTP which is blocked."""
    api_key = os.getenv("BREVO_API_KEY", "").strip()
    if not api_key:
        print("[forgot-password] BREVO_API_KEY not set")
        return False
    import urllib.request
    import json
    sender = os.getenv("SMTP_FROM", "").strip() or "wanzu934@gmail.com"
    payload = {
        "sender": {"name": "Zelpophai AI", "email": sender},
        "to": [{"email": to_email}],
        "subject": "Zelpophai AI — your password reset code",
        "textContent": (
            f"Someone requested a password reset for your Zelpophai AI account.\n\n"
            f"Your reset code is:\n\n"
            f"{code}\n\n"
            f"Enter this code on the login page to choose a new password. "
            f"It expires in 30 minutes.\n\n"
            f"If you didn't request this, you can ignore this email."
        ),
    }
    req = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "api-key": api_key,
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            status = resp.getcode()
            print(f"[forgot-password] Brevo email sent to {to_email} (status {status})")
            return status == 201
    except Exception as e:
        print(f"[forgot-password] Brevo email FAILED: {type(e).__name__}: {e}")
        return False


def _send_reset_email(to_email: str, code: str) -> bool:
    # Prefer Brevo (HTTPS) — Railway blocks outbound SMTP (port 587/465).
    if _send_email_brevo(to_email, code):
        return True

    host = os.getenv("SMTP_HOST", "").strip()
    if not host:
        print("[forgot-password] SMTP_HOST not set — skipping email")
        return False
    port = int(os.getenv("SMTP_PORT", "587") or 587)
    user = os.getenv("SMTP_USER", "").strip()
    pw = os.getenv("SMTP_PASSWORD", "").strip()
    sender = os.getenv("SMTP_FROM", "").strip() or user or "no-reply@zenith.local"
    subject = "Zelpophai AI — your password reset code"
    body = (
        f"Someone requested a password reset for your Zelpophai AI account.\n\n"
        f"Your reset code is:\n\n"
        f"{code}\n\n"
        f"Enter this code on the login page to choose a new password. "
        f"It expires in 30 minutes.\n\n"
        f"If you didn't request this, you can ignore this email."
    )
    msg = f"From: Zelpophai AI <{sender}>\r\nTo: {to_email}\r\nSubject: {subject}\r\nMIME-Version: 1.0\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n{body}"
    import smtplib
    import socket
    # Force IPv4: Railway containers have no IPv6 route, so Python's default
    # getaddrinfo (which prefers IPv6) fails with "Network is unreachable".
    orig_getaddrinfo = socket.getaddrinfo
    def _ipv4_getaddrinfo(*args, **kwargs):
        args = list(args)
        args[2] = socket.AF_INET
        return orig_getaddrinfo(*args, **kwargs)
    socket.getaddrinfo = _ipv4_getaddrinfo
    try:
        print(f"[forgot-password] Connecting to {host}:{port} as {user}...")
        if port == 465:
            with smtplib.SMTP_SSL(host, port, timeout=15) as s:
                if user:
                    s.login(user, pw)
                s.sendmail(sender, [to_email], msg)
        else:
            with smtplib.SMTP(host, port, timeout=15) as s:
                s.ehlo()
                s.starttls()
                s.ehlo()
                if user:
                    s.login(user, pw)
                s.sendmail(sender, [to_email], msg)
        print(f"[forgot-password] Email sent successfully to {to_email}")
        return True
    except Exception as e:
        print(f"[forgot-password] email delivery FAILED: {type(e).__name__}: {e}")
        return False
    finally:
        socket.getaddrinfo = orig_getaddrinfo


class RegisterRequest(BaseModel):
    username: str
    email: str = ""
    password: str
    skip_email: bool = False      # "I'll add my email later" — the account gets the grace period
    invite_token: str = ""
    device_id: str = ""


class LoginRequest(BaseModel):
    username: str
    password: str


class ForgotRequest(BaseModel):
    username: str
    email: str


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str


class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    is_admin: bool
    is_banned: bool = False
    ban_reason: str = ""
    is_deleted: bool = False
    role: str = "user"
    banned_by: str = ""
    deleted_by: str = ""
    pending_password_by: str = ""
    permissions: str = ""
    pending_notification: str = ""
    is_chosen: bool = False
    display_name: str = ""
    is_pro: bool = False
    is_ultimate: bool = False
    tags: str = ""
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class AdminResetRequest(BaseModel):
    new_password: str


class AdminBanRequest(BaseModel):
    reason: str = ""


def create_token(user_id: int, username: str, is_admin: bool, token_version: int = 0, role: str = "") -> str:
    expire = datetime.now(timezone.utc) + timedelta(hours=TOKEN_EXPIRY_HOURS)
    return jwt.encode(
        {"sub": str(user_id), "username": username, "is_admin": is_admin, "role": role, "ver": token_version, "exp": expire},
        settings.secret_key,
        algorithm=ALGORITHM,
    )


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")


def get_role(user) -> str:
    """Return the effective role of a user. Owner is supreme."""
    owned = getattr(user, "role", "") or ""
    if owned == "owner":
        return "owner"
    # if is_admin and role set to user (legacy), treat as admin
    if owned == "admin" or (user.is_admin and owned in ("user", "")):
        return "admin"
    return "user"


def is_owner(user) -> bool:
    return get_role(user) == "owner"


VALID_TAGS = ("friend", "trusted")


def user_tags(user) -> set:
    raw = (getattr(user, "tags", "") or "").lower()
    return {t.strip() for t in raw.split(",") if t.strip() in VALID_TAGS}


def is_friend(user) -> bool:
    """Friend of the Owner: Ultimate-level perks, early access, extra videos."""
    return "friend" in user_tags(user)


def is_trusted(user) -> bool:
    """Trusted Admin: an admin with extra powers (never owner-only ones)."""
    return get_role(user) == "admin" and "trusted" in user_tags(user)


def is_staff(user) -> bool:
    """admin or owner"""
    return user.is_admin or is_owner(user)


def _role_label(role: str) -> str:
    if role == "owner": return "The Owner"
    return "an administrator"


async def get_current_user_from_cookie(request: Request, db: AsyncSession) -> User:
    token = request.cookies.get("zenith_token")
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    payload = decode_token(token)
    sub = payload.get("sub")
    if sub is None:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    try:
        user_id = int(sub)
    except (TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    if getattr(user, "is_banned", False):
        banned_by = getattr(user, "banned_by", "") or ""
        raise HTTPException(status_code=403, detail=f"Account banned. Reason: {getattr(user, 'ban_reason', '') or 'No reason provided'} Banned by: {banned_by or 'admin'}")
    if getattr(user, "is_deleted", False):
        deleted_by = getattr(user, "deleted_by", "") or ""
        raise HTTPException(status_code=404, detail=f"Account deleted. Deleted by: {deleted_by or 'admin'}")
    # token version check (logout-all)
    token_ver = payload.get("ver", 0)
    user_ver = getattr(user, "token_version", 0) or 0
    if token_ver != user_ver:
        raise HTTPException(status_code=401, detail="Session expired. Please login again.")
    return user


# ---------------------------------------------------------------- vault PIN
# The vault PIN is verified server-side (bcrypt, lockout after 5 failures).
# A successful unlock issues a short-lived vault token (15 min) that admin
# APIs require via the X-Vault-Token header — so a stolen session cookie
# alone is NOT enough to reach vault data.

VAULT_TOKEN_MINUTES = 15


def create_vault_token(user) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=VAULT_TOKEN_MINUTES)
    return jwt.encode(
        {
            "sub": str(user.id),
            "username": user.username,
            "role": get_role(user),
            "vault": True,
            "exp": expire,
        },
        settings.secret_key,
        algorithm=ALGORITHM,
    )


def decode_vault_token(token: str) -> dict:
    """Decode + verify a vault token. Raises 403 on anything invalid/expired."""
    if not token:
        raise HTTPException(status_code=403, detail="Vault is locked")
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
    except JWTError:
        raise HTTPException(status_code=403, detail="Vault unlock expired — re-enter your PIN")
    if not payload.get("vault"):
        raise HTTPException(status_code=403, detail="Vault is locked")
    return payload


async def require_vault(request: Request, db: AsyncSession = Depends(get_db)) -> User:
    """Dependency for vault-only admin endpoints: valid staff session AND a
    live vault unlock token in the X-Vault-Token header."""
    user = await get_current_user_from_cookie(request, db)
    if not is_staff(user):
        raise HTTPException(status_code=403, detail="Admin only")
    payload = decode_vault_token(request.headers.get("x-vault-token", ""))
    # The unlock belongs to the person who typed the PIN — it can't be reused with someone else's session.
    if str(payload.get("sub") or "") != str(user.id):
        raise HTTPException(status_code=403, detail="Vault is locked")
    return user


def _pin_locked_remaining(user) -> int:
    """Seconds left on the PIN lockout, 0 when not locked."""
    until = getattr(user, "pin_locked_until", None)
    if not until:
        return 0
    if until.tzinfo is None:
        until = until.replace(tzinfo=timezone.utc)
    return max(0, int((until - datetime.now(timezone.utc)).total_seconds()))


async def _invite_guard(db, request, device_id: str):
    """Block a device or network that already joined through an invite."""
    from database import UsedDevice
    if device_id:
        dev_result = await db.execute(
            select(UsedDevice).where(UsedDevice.device_id == device_id)
        )
        prior = dev_result.scalar_one_or_none()
        if prior:
            raise HTTPException(status_code=403, detail="This device already joined Zelpophai AI")
    net_fp = _server_fingerprint(request)
    if net_fp:
        net_result = await db.execute(
            select(UsedDevice).where(
                UsedDevice.ip_fp == net_fp,
                UsedDevice.source == "invite",
            )
        )
        prior_net = net_result.scalar_one_or_none()
        if prior_net:
            raise HTTPException(status_code=403, detail="This network already joined Zelpophai AI")



async def _invite_apply(db, request, user, invite_token: str, device_id: str, has_invite: bool):
    """Record the device/network and credit the inviter (shared by password and Google sign-up)."""
    from database import UsedDevice
    # Record the fingerprint so this device/network can't farm future invite links.
    # Keep the FIRST association — a device that later registers again normally
    # (no invite) doesn't overwrite who the device is bound to.
    if device_id or has_invite:
        from sqlalchemy.dialects.sqlite import insert as sqlite_insert
        await db.execute(
            sqlite_insert(UsedDevice)
            .values(
                device_id=(device_id or _server_fingerprint(request)),
                user_id=user.id,
                username=user.username,
                source="invite" if has_invite else "landing",
                ip=_client_ip(request),
                ip_fp=_server_fingerprint(request),
            )
            .on_conflict_do_nothing(index_elements=["device_id"])
        )

    # ── Referral tracking via invite token ────────────────────────────────
    # The token is consumed on EVERY registration that carries it — including
    # self-referrals and registrations from a different device that already
    # visited the link — so a single invite link can never be replayed to
    # farm accounts.
    from database import InviteToken, Referral
    import secrets as _secrets
    invite_token = (invite_token or "").strip()
    if not invite_token:
        invite_token = request.cookies.get("zenith_invite_token", "").strip()
    invite = None
    if invite_token:
        token_result = await db.execute(
            select(InviteToken).where(InviteToken.token == invite_token, InviteToken.used == False)
        )
        invite = token_result.scalar_one_or_none()
        if invite:
            invite.used = True
            invite.used_by_user_id = user.id
            invite.used_by_username = user.username
            invite.used_at = datetime.now(timezone.utc)
    if invite and invite.referrer_id != user.id:
        # Create referral record
        referral = Referral(
            referrer_id=invite.referrer_id,
            referred_username=user.username,
            referred_user_id=user.id,
        )
        db.add(referral)
        await db.flush()
        # Auto-generate new invite token for the referrer
        new_token = InviteToken(
            token=_secrets.token_urlsafe(32),
            referrer_id=invite.referrer_id,
        )
        db.add(new_token)
        # Rewards are handed out by invites.settle() once the friend is active (valid email + a few messages).




@router.post("/register")
async def register(req: RegisterRequest, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    # Brute-force / abuse protection: per-IP, 10 registrations per hour.
    _raise_if_locked(f"register:{_client_ip(request)}", limit=10, window=3600)
    # Respect global registration toggle
    try:
        from sqlalchemy import text
        res = await db.execute(text("SELECT value FROM system_settings WHERE key='registrations'"))
        row = res.fetchone()
        if row and row[0] == "off":
            raise HTTPException(status_code=403, detail="Registration is currently disabled by the Owner")
    except HTTPException:
        raise
    except Exception:
        pass
    if len(req.username) < 3:
        raise HTTPException(status_code=400, detail="Username must be at least 3 characters")
    if len(req.password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")
    if len(req.username) > 30 or not re.fullmatch(r"[A-Za-z0-9_.\-]+", req.username) or req.username.lower().startswith("guest_"):
        raise HTTPException(status_code=400, detail="Usernames can use letters, numbers, dots, dashes and underscores (3–30 characters)")
    # A real email address is required: well formed, not a throw-away inbox, and its provider must exist.
    import emailcheck
    req.email = emailcheck.normalize(req.email)
    skipped = bool(req.skip_email) and not req.email
    if skipped:
        # No email yet: a placeholder keeps the column unique; they are asked for a real one in the app
        # and have EMAIL_GRACE_DAYS to add it.
        req.email = f"{secrets.token_hex(6)}@noemail.local"
    else:
        _ok, _why = await emailcheck.check_email(req.email)
        if not _ok:
            raise HTTPException(status_code=400, detail=_why)

    from database import UsedDevice
    device_id = (req.device_id or "").strip()
    has_invite = bool((req.invite_token or "").strip() or request.cookies.get("zenith_invite_token", "").strip())
    # A device that already joined Zelpophai AI can never consume another invite link.
    # The client-supplied device_id is easy to spoof/rotate (incognito, cleared
    # storage), so we ALSO pin the network fingerprint server-side — a second
    # invite registration from the same network/IP+UA is blocked regardless.
    if has_invite:
        await _invite_guard(db, request, device_id)

    existing = await db.execute(
        select(User).where((User.username == req.username) | (User.email == req.email))
    )
    existing_user = existing.scalar_one_or_none()
    # Allow reusing a username/email that belongs to a soft-deleted account by reactivating it.
    # This matches the expectation that deleting an account frees up its name/email.
    if existing_user:
        if existing_user.is_deleted:
            # Only reactivate if it's the SAME account holding BOTH the username and email
            # (i.e. no other active account owns these). Otherwise fail cleanly.
            conflict = await db.execute(
                select(User).where(
                    (User.username == req.username) | (User.email == req.email),
                    User.is_deleted == False
                )
            )
            if conflict.scalar_one_or_none():
                raise HTTPException(status_code=409, detail="Username or email already exists")
            existing_user.username = req.username
            existing_user.email = req.email
            existing_user.password_hash = hash_password(req.password)
            existing_user.is_deleted = False
            existing_user.deleted_by = ""
            existing_user.is_banned = False
            existing_user.ban_reason = ""
            existing_user.banned_by = ""
            existing_user.token_version = 0
            existing_user.pending_password = ""
            existing_user.pending_password_by = ""
            existing_user.email_status = "" if (skipped or emailcheck.mail_configured()) else "checked"
            existing_user.email_prompt_at = datetime.now(timezone.utc)
            await db.commit()
            return {"message": "Account reactivated"}
        raise HTTPException(status_code=409, detail="Username or email already exists")

    user = User(
        username=req.username,
        email=req.email,
        password_hash=hash_password(req.password),
        # With email sending set up the address is confirmed by a code right after sign-up;
        # without it, passing the checks above is what "valid" means.
        email_status="" if (skipped or emailcheck.mail_configured()) else "checked",
        email_prompt_at=datetime.now(timezone.utc),      # the grace period for adding / confirming it starts now
    )
    db.add(user)
    await db.flush()  # Get user.id for referral tracking

    await _invite_apply(db, request, user, (req.invite_token or "").strip(), device_id, has_invite)

    await db.commit()

    # Auto-login: sign the session in immediately so the invite flow lands
    # straight inside the app instead of bouncing back to the landing page.
    token = create_token(user.id, user.username, user.is_admin, getattr(user, "token_version", 0) or 0, get_role(user))
    set_auth_cookie(response, token, request)
    response.delete_cookie("zenith_invite_token")
    return {"message": "Account created", "user": UserResponse.model_validate(user)}


@router.post("/login")
async def login(req: LoginRequest, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    ip = _client_ip(request)
    _block_guard(ip)
    _login_guard("login", req.username, ip)
    result = await db.execute(select(User).where(User.username == req.username))
    user = result.scalar_one_or_none()
    ua = request.headers.get("user-agent", "")[:500]

    if not user or not verify_password(req.password, user.password_hash):
        if user:
            db.add(LoginHistory(user_id=user.id, ip_address=ip, user_agent=ua, success=False))
            await db.commit()
        _login_failed("login", req.username, ip)
        await _autoblock(db, ip)
        raise HTTPException(status_code=401, detail="Invalid username or password")

    if getattr(user, 'is_deleted', False):
        raise HTTPException(status_code=404, detail="Account deleted.")
    if getattr(user, 'is_banned', False):
        raise HTTPException(status_code=403, detail=f"Account banned. Reason: {user.ban_reason or 'No reason provided'}")
    # Maintenance mode: only the Owner and chosen helpers can log in
    is_chosen = getattr(user, "is_chosen", False) or False
    if get_role(user) != "owner" and not is_chosen and not is_trusted(user):
        try:
            from sqlalchemy import text
            res = await db.execute(text("SELECT value FROM system_settings WHERE key='maintenance_mode'"))
            row = res.fetchone()
            if row and row[0] == "on":
                raise HTTPException(status_code=503, detail="Platform under maintenance. Only the Owner can access right now.")
        except HTTPException:
            raise
        except Exception:
            pass

    # Successful login clears any accumulated failure counters.
    _login_ok("login", req.username, ip)
    db.add(LoginHistory(user_id=user.id, ip_address=ip, user_agent=ua, success=True))
    user.last_seen = datetime.now(timezone.utc)
    await db.commit()

    token = create_token(user.id, user.username, user.is_admin, getattr(user, "token_version", 0) or 0, get_role(user))
    set_auth_cookie(response, token, request)
    return {"user": UserResponse.model_validate(user)}


@router.post("/forgot-password")
async def forgot_password(req: ForgotRequest, request: Request, db: AsyncSession = Depends(get_db)):
    # SECURITY: no longer resets the password directly on username+email knowledge.
    # A one-time token (with expiry) is issued and delivered via email (or server log
    # when SMTP is not configured) — an attacker who knows only the username/email
    # can no longer take the account over.
    ip = _client_ip(request)
    _raise_if_locked(f"forgot:ip:{ip}", limit=5, window=900)
    _record_failure(f"forgot:ip:{ip}")
    result = await db.execute(
        select(User).where(User.username == req.username, User.email == req.email)
    )
    user = result.scalar_one_or_none()
    # Generic reply regardless of whether the account exists (no account enumeration).
    generic = "If an account matches, a password reset link has been sent to that email."
    if not user:
        return {"message": generic}
    if getattr(user, "is_deleted", False):
        return {"message": generic}
    _raise_if_locked(f"forgot:user:{req.username.lower()}", limit=3, window=900)
    _record_failure(f"forgot:user:{req.username.lower()}")
    code = generate_reset_code(7)
    user.reset_token = code
    user.reset_token_expires = datetime.now(timezone.utc) + timedelta(minutes=30)
    await db.commit()
    sent = _send_reset_email(user.email, code)
    if not sent:
        print(f"[forgot-password] Reset code for '{user.username}' (email delivery failed - relay it manually): {code}")
    return {"message": generic}


@router.post("/reset-password")
async def reset_password(req: ResetPasswordRequest, request: Request, db: AsyncSession = Depends(get_db)):
    # Rate-limit reset-code guessing: 10 tries / 15 min per IP.
    _raise_if_locked(f"resetpw:ip:{_client_ip(request)}", limit=10, window=900)
    if len(req.new_password) < 8:
        raise HTTPException(status_code=400, detail="New password must be at least 8 characters")
    if not req.token.strip():
        raise HTTPException(status_code=400, detail="Reset token missing")
    result = await db.execute(select(User).where(User.reset_token == req.token.strip().upper()))
    user = result.scalar_one_or_none()
    if not user:
        _record_failure(f"resetpw:ip:{_client_ip(request)}", window=900)
        raise HTTPException(status_code=400, detail="Invalid or already-used reset token")
    expires = getattr(user, "reset_token_expires", None)
    if not expires:
        raise HTTPException(status_code=400, detail="Invalid or already-used reset token")
    try:
        exp = expires if expires.tzinfo else expires.replace(tzinfo=timezone.utc)
    except Exception:
        exp = expires
    if datetime.now(timezone.utc) > exp:
        raise HTTPException(status_code=400, detail="Reset token has expired. Request a new one.")
    user.password_hash = hash_password(req.new_password)
    user.reset_token = ""
    user.reset_token_expires = None
    # Whoever was signed in with the old password is signed out everywhere.
    user.token_version = (getattr(user, "token_version", 0) or 0) + 1
    await db.commit()
    return {"message": "Password reset successful. Please login with your new password."}


@router.post("/change-password")
async def change_password(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    """Change your own password. Signs you out everywhere else."""
    user = await get_current_user_from_cookie(request, db)
    if user.username.startswith("guest_"):
        raise HTTPException(status_code=403, detail="Create an account first.")
    body = await request.json()
    current, new = str(body.get("current_password") or ""), str(body.get("new_password") or "")
    _raise_if_locked(f"chpw:{user.id}", limit=6, window=900)
    if not current or not verify_password(current, user.password_hash):
        _record_failure(f"chpw:{user.id}", 900)
        raise HTTPException(status_code=400, detail="Your current password isn't right.")
    if len(new) < 8:
        raise HTTPException(status_code=400, detail="Your new password needs at least 8 characters.")
    if len(new) > 128:
        raise HTTPException(status_code=400, detail="That password is too long.")
    if new == current:
        raise HTTPException(status_code=400, detail="Choose a password that's different from your current one.")
    user.password_hash = hash_password(new)
    user.pending_password = ""
    user.pending_password_by = ""
    user.token_version = (getattr(user, "token_version", 0) or 0) + 1
    await db.commit()
    set_auth_cookie(response, create_token(user.id, user.username, user.is_admin, user.token_version, get_role(user)), request)
    await log_action(db=db, request=request, actor=user, action="change_password", target_id=user.id, target_username=user.username, detail="Changed their own password")
    return {"message": "Password changed. Other devices have been signed out."}


@router.get("/my-data")
async def my_data(request: Request, db: AsyncSession = Depends(get_db)):
    """Everything Zelpophai keeps about you, as one file."""
    import json as _json
    from database import Chat, Message, Memory, UserSettings
    user = await get_current_user_from_cookie(request, db)
    if user.username.startswith("guest_"):
        raise HTTPException(status_code=403, detail="Create an account first.")
    _raise_if_locked(f"mydata:{user.id}", limit=6, window=3600)
    _record_failure(f"mydata:{user.id}", 3600)

    def iso(dt):
        return dt.isoformat() if dt else None
    st = (await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))).scalar_one_or_none()
    mems = (await db.execute(select(Memory).where(Memory.user_id == user.id).order_by(Memory.id))).scalars().all()
    chats = (await db.execute(select(Chat).where(Chat.user_id == user.id).order_by(Chat.id))).scalars().all()
    out_chats = []
    for c in chats:
        msgs = (await db.execute(select(Message).where(Message.chat_id == c.id).order_by(Message.id))).scalars().all()
        out_chats.append({"title": c.title, "created_at": iso(c.created_at), "updated_at": iso(c.updated_at), "shared": bool(c.share_id),
                          "messages": [{"from": "you" if m.role == "user" else "zelpophai", "text": m.content, "at": iso(m.created_at)}
                                       for m in msgs if m.role != "system"]})
    data = {
        "exported_at": datetime.now(timezone.utc).isoformat(),
        "account": {"username": user.username, "email": "" if (user.email or "").endswith("@noemail.local") else (user.email or ""),
                    "joined": iso(user.created_at), "plan": "Ultimate" if user.is_ultimate else ("Pro" if user.is_pro else "Free")},
        "settings": {"display_name": getattr(st, "display_name", "") or "", "memory_on": bool(getattr(st, "memory_enabled", True)),
                     "your_instructions": getattr(st, "system_prompt", "") or ""} if st else {},
        "memories": [{"text": m.content, "category": m.category, "saved": iso(m.created_at)} for m in mems],
        "chats": out_chats,
    }
    from fastapi.responses import Response as _Resp
    return _Resp(content=_json.dumps(data, ensure_ascii=False, indent=2), media_type="application/json",
                 headers={"Content-Disposition": f'attachment; filename="zelpophai-my-data-{datetime.now(timezone.utc).strftime("%Y-%m-%d")}.json"'})


@router.post("/delete-my-chats")
async def delete_my_chats(request: Request, db: AsyncSession = Depends(get_db)):
    """Delete every chat you have. Needs your password."""
    from database import Chat
    user = await get_current_user_from_cookie(request, db)
    if user.username.startswith("guest_"):
        raise HTTPException(status_code=403, detail="Create an account first.")
    body = await request.json()
    _raise_if_locked(f"delchats:{user.id}", limit=6, window=900)
    if not verify_password(str(body.get("password") or ""), user.password_hash):
        _record_failure(f"delchats:{user.id}", 900)
        raise HTTPException(status_code=400, detail="That password isn't right.")
    chats = (await db.execute(select(Chat).where(Chat.user_id == user.id))).scalars().all()
    n = len(chats)
    for c in chats:
        await db.delete(c)
    await db.commit()
    return {"message": f"Deleted {n} chat{'' if n == 1 else 's'}.", "deleted": n}


@router.post("/delete-account")
async def delete_my_account(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    """Delete your own account: chats and memories are removed and the account is closed."""
    from database import Chat, Memory
    user = await get_current_user_from_cookie(request, db)
    if user.username.startswith("guest_"):
        raise HTTPException(status_code=403, detail="Guest sessions end when you log out.")
    if get_role(user) == "owner":
        raise HTTPException(status_code=400, detail="The Owner account can't be deleted.")
    body = await request.json()
    _raise_if_locked(f"delacct:{user.id}", limit=5, window=900)
    if not verify_password(str(body.get("password") or ""), user.password_hash):
        _record_failure(f"delacct:{user.id}", 900)
        raise HTTPException(status_code=400, detail="That password isn't right.")
    if str(body.get("confirm") or "").strip().lower() != user.username.lower():
        raise HTTPException(status_code=400, detail="Type your username exactly to confirm.")
    for c in (await db.execute(select(Chat).where(Chat.user_id == user.id))).scalars().all():
        await db.delete(c)
    for m in (await db.execute(select(Memory).where(Memory.user_id == user.id))).scalars().all():
        await db.delete(m)
    user.is_deleted = True
    user.deleted_by = "self"
    user.is_admin = False
    if get_role(user) == "admin":
        user.role = "user"
    user.token_version = (getattr(user, "token_version", 0) or 0) + 1
    await db.commit()
    await log_action(db=db, request=request, actor=user, action="delete_own_account", target_id=user.id, target_username=user.username, detail="Deleted their own account")
    response.delete_cookie("zenith_token")
    return {"message": "Your account has been deleted."}


@router.post("/logout")
async def logout(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    # 26.7.15: a guest's chats aren't kept — logging out wipes them.
    try:
        user = await get_current_user_from_cookie(request, db)
        if user and user.username.startswith("guest_"):
            from chats import wipe_guest_chats
            await wipe_guest_chats(db, user.id)
    except Exception:
        pass
    response.delete_cookie("zenith_token")
    return {"message": "Logged out"}


@router.post("/logout-all")
async def logout_all(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    user = await get_current_user_from_cookie(request, db)
    if user.username.startswith("guest_"):
        raise HTTPException(status_code=403, detail="Guests cannot use this")
    ver = getattr(user, "token_version", 0) or 0
    user.token_version = ver + 1
    await db.commit()
    # issue new token for current session so it stays valid
    new_token = create_token(user.id, user.username, user.is_admin, user.token_version, get_role(user))
    set_auth_cookie(response, new_token, request)
    return {"message": "Logged out of all other devices"}


@router.post("/emergency-password")
async def owner_emergency_password(request: Request, response: Response, db: AsyncSession = Depends(get_db), _vault: User = Depends(require_vault)):
    """Owner panic button. If the owner password is leaked/compromised:
    rotate it to a fresh random 13-char value, wipe any queued password reset,
    and instantly invalidate every OTHER signed-in session (only this one
    survives, by re-issuing a token with the new version)."""
    user = await get_current_user_from_cookie(request, db)
    if not is_owner(user):
        raise HTTPException(status_code=403, detail="Owner only")
    new_pw = random_password(13)
    user.password_hash = hash_password(new_pw)
    user.pending_password = ""
    user.pending_password_by = ""
    user.reset_token = ""
    user.reset_token_expires = None
    user.token_version = (getattr(user, "token_version", 0) or 0) + 1
    await db.commit()
    # Re-issue a cookie with the NEW token version so THIS browser stays logged in
    # while every other session (old version) is rejected on the next request.
    new_token = create_token(user.id, user.username, user.is_admin, user.token_version, get_role(user))
    set_auth_cookie(response, new_token, request)
    return {"message": "Owner password rotated and all other sessions were signed out.", "new_password": new_pw}


@router.get("/password-changed")
async def password_changed_status(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_current_user_from_cookie(request, db)
    pending = getattr(user, "pending_password", "") or ""
    pending_by = getattr(user, "pending_password_by", "") or ""
    return {"changed": bool(pending), "changed_by": pending_by}


@router.get("/password-changed/view")
async def password_changed_view(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_current_user_from_cookie(request, db)
    pending = getattr(user, "pending_password", "") or ""
    if not pending:
        raise HTTPException(status_code=404, detail="No pending password")
    pw = decrypt_pending_password(pending)
    if not pw:
        # Legacy plaintext stored before encryption was added — return it once.
        pw = pending
    # One-time view: clear immediately after retrieval.
    user.pending_password = ""
    user.pending_password_by = ""
    await db.commit()
    return {"password": pw}


@router.post("/password-changed/dismiss")
async def password_changed_dismiss(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_current_user_from_cookie(request, db)
    user.pending_password = ""
    user.pending_password_by = ""
    await db.commit()
    return {"message": "dismissed"}


class AdminRequest(BaseModel):
    username: str
    password: str
    secret: str = ""


@router.post("/guest")
async def guest_login(request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    # Abuse protection: cap guest account creation per IP (60/day).
    _raise_if_locked(f"guest:{_client_ip(request)}", limit=60, window=86400)
    import uuid
    guest_name = f"guest_{uuid.uuid4().hex[:8]}"
    user = User(username=guest_name, email=f"{guest_name}@guest.local", password_hash=hash_password(uuid.uuid4().hex), is_admin=False)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    token = create_token(user.id, user.username, False, getattr(user, "token_version", 0) or 0, "user")
    set_auth_cookie(response, token, request)
    return {"user": UserResponse.model_validate(user), "guest": True}


@router.post("/admin/login")
async def admin_login(req: AdminRequest, request: Request, response: Response, db: AsyncSession = Depends(get_db)):
    ip = _client_ip(request)
    _block_guard(ip)
    _login_guard("adminlogin", req.username, ip)
    result = await db.execute(select(User).where(User.username == req.username, User.is_admin == True))
    user = result.scalar_one_or_none()
    ua = (request.headers.get("user-agent") or "")[:500]
    if not user or not verify_password(req.password, user.password_hash):
        _login_failed("adminlogin", req.username, ip)
        if user:
            # Record the failed admin login so it shows in Security history.
            db.add(LoginHistory(user_id=user.id, ip_address=ip, user_agent=ua, success=False))
            await db.commit()
        await _autoblock(db, ip)
        raise HTTPException(status_code=401, detail="Invalid admin credentials")
    _login_ok("adminlogin", req.username, ip)
    db.add(LoginHistory(user_id=user.id, ip_address=ip, user_agent=ua, success=True))
    await db.commit()
    token = create_token(user.id, user.username, True, getattr(user, "token_version", 0) or 0, get_role(user))
    set_auth_cookie(response, token, request)
    return {"user": UserResponse.model_validate(user), "admin": True}


@router.post("/admin/users")
async def create_admin(req: AdminRequest, request: Request, db: AsyncSession = Depends(get_db), _vault: User = Depends(require_vault)):
    # Owner only — creating a brand-new admin account no longer relies on a hardcoded secret.
    actor = await get_current_user_from_cookie(request, db)
    if not is_owner(actor):
        raise HTTPException(status_code=403, detail="Owner only")
    username = (req.username or "").strip()
    if len(username) < 3:
        raise HTTPException(status_code=400, detail="Username min 3")
    if len(req.password) < 6:
        raise HTTPException(status_code=400, detail="Password min 6")
    existing = await db.execute(select(User).where((User.username == username) | (User.email == username)))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="Username already exists")
    user = User(username=username, email=f"{username}@admin.local", password_hash=hash_password(req.password), is_admin=True, role="admin")
    db.add(user)
    await db.commit()
    await db.refresh(user)
    await log_action(db=db, request=request, actor=actor, action="create_admin", target_id=user.id, target_username=user.username, detail=f"Created admin account {username}")
    return {"id": user.id, "username": user.username, "message": "Admin created"}


@router.get("/admin/dashboard")
async def admin_dashboard(request: Request, db: AsyncSession = Depends(get_db), _vault: User = Depends(require_vault)):
    from sqlalchemy import func
    from database import Chat, Message, Memory, KnowledgeBase
    from datetime import timedelta
    admin = await get_current_user_from_cookie(request, db)
    if not is_staff(admin):
        raise HTTPException(status_code=403, detail="Admin only")
    total_users = (await db.execute(select(func.count()).select_from(User).where(User.is_deleted == False))).scalar() or 0
    total_chats = (await db.execute(select(func.count()).select_from(Chat))).scalar() or 0
    total_messages = (await db.execute(select(func.count()).select_from(Message))).scalar() or 0
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    active_users = (await db.execute(select(func.count(func.distinct(Chat.user_id))).select_from(Chat).join(User, Chat.user_id == User.id).where(Chat.updated_at >= since, User.is_deleted == False))).scalar() or 0
    guest_count = (await db.execute(select(func.count()).select_from(User).where(User.username.like("guest_%"), User.is_deleted == False))).scalar() or 0
    banned_count = (await db.execute(select(func.count()).select_from(User).where(User.is_banned == True, User.is_deleted == False))).scalar() or 0
    deleted_count = (await db.execute(select(func.count()).select_from(User).where(User.is_deleted == True))).scalar() or 0
    admin_count = (await db.execute(select(func.count()).select_from(User).where(User.role == "admin", User.is_deleted == False))).scalar() or 0
    owner_count = (await db.execute(select(func.count()).select_from(User).where(User.role == "owner", User.is_deleted == False))).scalar() or 0
    return {"total_users": total_users, "active_users": active_users, "total_chats": total_chats, "total_messages": total_messages, "guest_count": guest_count, "banned_count": banned_count, "deleted_count": deleted_count, "admin_count": admin_count, "owner_count": owner_count}


@router.get("/admin/users")
async def list_all_users(
    request: Request,
    limit: int = 100,
    offset: int = 0,
    search: str = "",
    role: str = "",
    status: str = "",
    db: AsyncSession = Depends(get_db), _vault: User = Depends(require_vault)):
    from sqlalchemy import func, or_
    from database import Chat, Message
    user = await get_current_user_from_cookie(request, db)
    import perms as _perms; _perms.need(user, "view_users")
    if not is_staff(user):
        raise HTTPException(status_code=403, detail="Admin only")
    limit = min(max(limit, 1), 500)
    offset = max(offset, 0)
    conds = []
    if search:
        q = search.strip()
        conds.append(
            or_(
                User.username.ilike(f"%{q}%"),
                User.email.ilike(f"%{q}%"),
                User.id == (int(q) if q.isdigit() else -1),
            )
        )
    if role:
        if role == "guest":
            conds.append(User.username.like("guest_%"))
        else:
            conds.append(User.role == role)
    if status == "active":
        conds.append(User.is_banned == False, User.is_deleted == False)
    elif status == "banned":
        conds.append(User.is_banned == True)
    elif status == "deleted":
        conds.append(User.is_deleted == True)
    total = (await db.execute(select(func.count()).select_from(User).where(*conds))).scalar() or 0
    result = await db.execute(
        select(User).where(*conds).order_by(User.created_at.desc()).limit(limit).offset(offset)
    )
    users = result.scalars().all()
    now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
    enriched = []
    for u in users:
        chat_count = (await db.execute(select(func.count()).select_from(Chat).where(Chat.user_id == u.id))).scalar() or 0
        msg_count = (await db.execute(select(func.count()).select_from(Message).join(Chat, Message.chat_id == Chat.id).where(Chat.user_id == u.id))).scalar() or 0
        last_chat = (await db.execute(select(Chat.updated_at).where(Chat.user_id == u.id).order_by(Chat.updated_at.desc()).limit(1))).scalar_one_or_none()
        last_seen = getattr(u, "last_seen", None)
        online = False
        if last_seen:
            try:
                ls = last_seen if last_seen.tzinfo is None else last_seen.replace(tzinfo=None)
                online = (now_naive - ls).total_seconds() < 10
            except Exception:
                online = False
        enriched.append({**UserResponse.model_validate(u).model_dump(), "role": get_role(u), "chat_count": chat_count, "message_count": msg_count, "last_active": last_chat.strftime("%Y-%m-%d %H:%M") if last_chat else "Never", "created_at": u.created_at.strftime("%Y-%m-%d") if u.created_at else "", "online": online, "last_seen": last_seen.strftime("%Y-%m-%d %H:%M") if last_seen else ""})
    return {"users": enriched, "total": total}


@router.post("/admin/users/{user_id}/ban")
async def admin_ban_user(user_id: int, req: AdminBanRequest, request: Request, db: AsyncSession = Depends(get_db), _vault: User = Depends(require_vault)):
    admin = await get_current_user_from_cookie(request, db)
    if not is_staff(admin): raise HTTPException(status_code=403, detail="Admin only")
    if not req.reason or not req.reason.strip():
        raise HTTPException(status_code=400, detail="Ban reason is required")
    result = await db.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target: raise HTTPException(status_code=404, detail="User not found")
    target_role = get_role(target)
    if target_role == "owner":
        raise HTTPException(status_code=400, detail="The Owner cannot be banned")
    if target_role == "admin" and get_role(admin) != "owner":
        raise HTTPException(status_code=403, detail="Admins cannot take action on fellow admins")
    import perms as _perms; _perms.need(admin, "ban_users")
    await _perms.need_quota(db, admin, "bans")
    target.is_banned = True
    target.ban_reason = req.reason.strip()[:500]
    target.banned_by = get_role(admin)
    await db.commit()
    await log_action(db=db, request=request, actor=admin, action="ban", target_id=target.id, target_username=target.username, detail=f"Banned: {req.reason.strip()[:200]}")
    return {"message": f"{target.username} banned by {_role_label(get_role(admin))}"}


@router.post("/admin/users/{user_id}/unban")
async def admin_unban_user(user_id: int, request: Request, db: AsyncSession = Depends(get_db), _vault: User = Depends(require_vault)):
    admin = await get_current_user_from_cookie(request, db)
    import perms as _perms; _perms.need(admin, "unban_users")
    if not is_staff(admin): raise HTTPException(status_code=403, detail="Admin only")
    result = await db.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target: raise HTTPException(status_code=404, detail="User not found")
    target_role = get_role(target)
    if target_role == "owner":
        raise HTTPException(status_code=400, detail="The Owner cannot be unbanned")
    if target_role == "admin" and get_role(admin) != "owner":
        raise HTTPException(status_code=403, detail="Admins cannot take action on fellow admins")
    target.is_banned = False
    target.ban_reason = ""
    target.banned_by = ""
    await db.commit()
    await log_action(db=db, request=request, actor=admin, action="unban", target_id=target.id, target_username=target.username, detail="Unbanned")
    return {"message": f"{target.username} unbanned"}


@router.post("/admin/users/{user_id}/reset-password")
async def admin_reset_password(user_id: int, req: AdminResetRequest, request: Request, db: AsyncSession = Depends(get_db), _vault: User = Depends(require_vault)):
    admin = await get_current_user_from_cookie(request, db)
    if not is_staff(admin): raise HTTPException(status_code=403, detail="Admin only")
    if len(req.new_password) < 6: raise HTTPException(status_code=400, detail="Password min 6 chars")
    import perms as _perms; _perms.need(admin, "reset_password")
    await _perms.need_quota(db, admin, "resets")
    result = await db.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target: raise HTTPException(status_code=404, detail="User not found")
    target_role = get_role(target)
    if target_role == "owner":
        raise HTTPException(status_code=400, detail="The Owner's password cannot be reset")
    if target_role == "admin" and get_role(admin) != "owner":
        raise HTTPException(status_code=403, detail="Reset option is disabled for fellow admins")
    target.password_hash = hash_password(req.new_password)
    # Store encrypted at rest; decrypted once on first view, then cleared.
    target.pending_password = encrypt_pending_password(req.new_password)
    target.pending_password_by = get_role(admin)
    await db.commit()
    await log_action(db=db, request=request, actor=admin, action="reset_password", target_id=target.id, target_username=target.username, detail="Password reset by staff")
    return {"message": f"Password reset for {target.username}"}


@router.get("/admin/users/{user_id}/chats")
async def admin_user_chats(user_id: int, request: Request, db: AsyncSession = Depends(get_db), _vault: User = Depends(require_vault)):
    from database import Chat
    from sqlalchemy.orm import selectinload
    admin = await get_current_user_from_cookie(request, db)
    if not is_staff(admin): raise HTTPException(status_code=403, detail="Admin only")
    import perms as _perms; _perms.need(admin, "view_messages")
    result = await db.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    target_role = get_role(target) if target else "user"
    if target_role in ("admin", "owner") and get_role(admin) != "owner":
        raise HTTPException(status_code=403, detail="Admins cannot view fellow staff chats")
    result = await db.execute(select(Chat).where(Chat.user_id == user_id).options(selectinload(Chat.messages)).order_by(Chat.updated_at.desc()).limit(50))
    chats = result.scalars().all()
    out = []
    for c in chats:
        msgs = [{"role": m.role, "content": m.content, "created_at": str(m.created_at)} for m in c.messages[-100:]]
        out.append({"id": c.id, "title": c.title, "message_count": len(c.messages), "updated_at": str(c.updated_at), "messages": msgs})
    await log_action(db=db, request=request, actor=admin, action="view_chats", target_id=user_id, target_username=target.username if target else "", detail=f"Viewed {len(chats)} chat(s)")
    return {"chats": out}


@router.delete("/admin/users/{user_id}")
async def admin_delete_user(user_id: int, request: Request, db: AsyncSession = Depends(get_db), _vault: User = Depends(require_vault)):
    admin = await get_current_user_from_cookie(request, db)
    if not is_staff(admin):
        raise HTTPException(status_code=403, detail="Admin only")
    import perms as _perms; _perms.need(admin, "delete_users")
    await _perms.need_quota(db, admin, "deletes")
    if admin.id == user_id:
        raise HTTPException(status_code=400, detail="Cannot delete yourself")
    result = await db.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    target_role = get_role(target)
    if target_role == "owner":
        raise HTTPException(status_code=400, detail="The Owner cannot be deleted")
    if target_role == "admin" and get_role(admin) != "owner":
        raise HTTPException(status_code=403, detail="Admins cannot delete fellow admins")
    target.is_deleted = True
    target.deleted_by = get_role(admin)
    await db.commit()
    await log_action(db=db, request=request, actor=admin, action="delete_user", target_id=target.id, target_username=target.username, detail="User soft-deleted")
    return {"message": "User deleted (soft)"}


class BulkDeleteRequest(BaseModel):
    user_ids: list[int] = []


@router.post("/admin/users/bulk-delete")
async def admin_bulk_delete_users(req: BulkDeleteRequest, request: Request, db: AsyncSession = Depends(get_db), _vault: User = Depends(require_vault)):
    """Soft-delete multiple users at once (Vault multi-select)."""
    admin = await get_current_user_from_cookie(request, db)
    if not is_staff(admin):
        raise HTTPException(status_code=403, detail="Admin only")
    import perms as _perms; _perms.need(admin, "delete_users")
    admin_role = get_role(admin)
    ids = [i for i in sorted(set(req.user_ids)) if i != admin.id]
    await _perms.need_quota(db, admin, "deletes", max(1, len(ids)))
    if not ids:
        raise HTTPException(status_code=400, detail="No valid users to delete")
    result = await db.execute(select(User).where(User.id.in_(ids)))
    targets = result.scalars().all()
    deleted = 0
    skipped = []
    for target in targets:
        t_role = get_role(target)
        if t_role == "owner":
            skipped.append(f"{target.username} (Owner)")
            continue
        if t_role == "admin" and admin_role != "owner":
            skipped.append(f"{target.username} (admin)")
            continue
        target.is_deleted = True
        target.deleted_by = admin_role
        deleted += 1
    await db.commit()
    await log_action(db=db, request=request, actor=admin, action="bulk_delete", detail=f"Deleted {deleted} user(s): {', '.join(t.username for t in targets if t.is_deleted)[:500]}")
    return {"message": f"Deleted {deleted} user(s)", "deleted": deleted, "skipped": skipped}


@router.post("/admin/users/{user_id}/role")
async def admin_change_role(user_id: int, request: Request, db: AsyncSession = Depends(get_db), _vault: User = Depends(require_vault)):
    admin = await get_current_user_from_cookie(request, db)
    if get_role(admin) != "owner":
        raise HTTPException(status_code=403, detail="Only the Owner can change roles")
    if admin.id == user_id:
        raise HTTPException(status_code=400, detail="Cannot change your own role")
    body = await request.json()
    new_role = body.get("role", "").strip().lower()
    if new_role not in ("user", "admin"):
        raise HTTPException(status_code=400, detail="Role must be 'user' or 'admin'")
    result = await db.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    target_role = get_role(target)
    if target_role == "owner":
        raise HTTPException(status_code=400, detail="Cannot change the Owner's role")
    if target_role == new_role:
        return {"message": f"User is already {new_role}", "role": target_role}
    target.role = new_role
    if new_role == "user":
        target.is_admin = False
        target.tags = ",".join(sorted(user_tags(target) - {"trusted"}))
        target.pending_notification = 'demoted'
    elif new_role == "admin":
        target.is_admin = True
        target.pending_notification = 'promoted'
    await db.commit()
    await log_action(db=db, request=request, actor=admin, action="role_change", target_id=target.id, target_username=target.username, detail=f"Role changed to {new_role}")
    return {"message": f"User role changed to {new_role}", "role": new_role}


@router.post("/admin/users/{user_id}/tags")
async def admin_set_tag(user_id: int, request: Request, db: AsyncSession = Depends(get_db), _vault: User = Depends(require_vault)):
    """Owner-only: give or remove the Friend / Trusted Admin tag."""
    actor = await get_current_user_from_cookie(request, db)
    if not is_owner(actor):
        raise HTTPException(status_code=403, detail="Only the Owner can give tags")
    body = await request.json()
    tag = str(body.get("tag", "")).strip().lower()
    on = bool(body.get("on", True))
    if tag not in VALID_TAGS:
        raise HTTPException(status_code=400, detail="Unknown tag")
    target = await db.get(User, user_id)
    if not target or getattr(target, "is_deleted", False):
        raise HTTPException(status_code=404, detail="User not found")
    if get_role(target) == "owner":
        raise HTTPException(status_code=400, detail="The Owner doesn't need tags")
    if tag == "friend" and (target.username or "").startswith("guest_"):
        raise HTTPException(status_code=400, detail="Guests can't be friends — ask them to make an account")
    if tag == "trusted" and on and get_role(target) != "admin":
        raise HTTPException(status_code=400, detail="Only admins can be made Trusted Admins — promote them first")
    tags = user_tags(target)
    (tags.add if on else tags.discard)(tag)
    target.tags = ",".join(sorted(tags))
    if on:
        target.pending_notification = "tag_" + tag
    await db.commit()
    label = "Friend" if tag == "friend" else "Trusted Admin"
    await log_action(db=db, request=request, actor=actor, action="tag", target_id=target.id,
                     target_username=target.username, detail=f"{label} {'given' if on else 'removed'}")
    return {"message": f"{target.username} is {'now' if on else 'no longer'} a {label}", "tags": target.tags}


@router.get("/admin/permissions/catalog")
async def admin_permissions_catalog(request: Request, db: AsyncSession = Depends(get_db), _vault: User = Depends(require_vault)):
    admin = await get_current_user_from_cookie(request, db)
    if get_role(admin) != "owner":
        raise HTTPException(status_code=403, detail="Only the Owner can manage permissions")
    import perms as _perms
    return _perms.catalog()


@router.get("/admin/my-permissions")
async def admin_my_permissions(request: Request, db: AsyncSession = Depends(get_db), _vault: User = Depends(require_vault)):
    """What the signed-in staff member can do, their daily limits and how much is used today."""
    me_ = await get_current_user_from_cookie(request, db)
    if not is_staff(me_):
        raise HTTPException(status_code=403, detail="Admin only")
    import perms as _perms
    role = get_role(me_)
    free = role == "owner" or is_trusted(me_)
    x = _perms.extras(me_)
    return {"role": role, "trusted": bool(is_trusted(me_)), "can": _perms.effective(me_),
            "limits": {} if free else x["limits"], "used": {} if free else await _perms.used_today(db, me_),
            "until": None if free else x["until"], "labels": _perms.LABELS}


@router.get("/admin/users/{user_id}/permissions")
async def admin_get_permissions(user_id: int, request: Request, db: AsyncSession = Depends(get_db), _vault: User = Depends(require_vault)):
    admin = await get_current_user_from_cookie(request, db)
    if get_role(admin) != "owner":
        raise HTTPException(status_code=403, detail="Only the Owner can manage permissions")
    result = await db.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    import perms as _perms
    out = _perms.describe(target)
    out["used"] = await _perms.used_today(db, target)
    return out


@router.post("/admin/users/{user_id}/permissions")
async def admin_set_permissions(user_id: int, request: Request, db: AsyncSession = Depends(get_db), _vault: User = Depends(require_vault)):
    """Owner: switches, daily limits, an end date for the admin role and a private note."""
    admin = await get_current_user_from_cookie(request, db)
    if get_role(admin) != "owner":
        raise HTTPException(status_code=403, detail="Only the Owner can manage permissions")
    result = await db.execute(select(User).where(User.id == user_id))
    target = result.scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if get_role(target) == "owner":
        raise HTTPException(status_code=400, detail="Cannot change Owner's permissions")
    if get_role(target) != "admin":
        raise HTTPException(status_code=400, detail="Permissions are for admins. Make this person an admin first.")
    body = await request.json()
    import json
    import perms as _perms
    before = _perms.switches(target)
    stored = _perms.clean(body if isinstance(body, dict) else {}, _perms._raw(target))
    target.permissions = json.dumps(stored)
    await db.commit()
    after = _perms.switches(target)
    on = [_perms.LABELS[k] for k in sorted(after) if after[k] and not before[k]]
    off = [_perms.LABELS[k] for k in sorted(after) if before[k] and not after[k]]
    x = stored["_"]
    bits = ([f"Switched on: {', '.join(on)}"] if on else []) + ([f"Switched off: {', '.join(off)}"] if off else [])
    lim = ", ".join(f"{k} {v}/day" for k, v in x["limits"].items() if v)
    bits.append("Daily limits: " + (lim or "none"))
    if x["until"]:
        bits.append("Admin until " + x["until"][:10])
    await log_action(db=db, request=request, actor=admin, action="permissions", target_id=target.id, target_username=target.username, detail=". ".join(bits))
    return {"message": "Permissions updated", **_perms.describe(target)}


@router.get("/me")
async def me(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_current_user_from_cookie(request, db)
    try:
        from vault_events import client_seen
        client_seen(user.id, request.headers.get("user-agent", ""))
    except Exception:
        pass
    return {"user": UserResponse.model_validate(user)}


@router.post("/me/clear-notification")
async def clear_notification(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_current_user_from_cookie(request, db)
    user.pending_notification = ""
    await db.commit()
    return {"ok": True}


@router.post("/heartbeat")
async def heartbeat(request: Request, db: AsyncSession = Depends(get_db)):
    """Lightweight presence ping. Updates last_seen so staff can see live online users."""
    user = await get_current_user_from_cookie(request, db)
    user.last_seen = datetime.now(timezone.utc)
    await db.commit()
    return {"ok": True}


@router.get("/admin/pin-state")
async def pin_state(request: Request, db: AsyncSession = Depends(get_db)):
    """Vault PIN gate state for the current staff member. `enabled` only when a
    server-side PIN hash actually exists; also reports lockout remaining."""
    user = await get_current_user_from_cookie(request, db)
    if not is_staff(user):
        raise HTTPException(status_code=403, detail="Admin only")
    enabled = bool(getattr(user, "pin_enabled", False) and getattr(user, "pin_hash", None))
    locked_for = _pin_locked_remaining(user) if enabled else 0
    return {"enabled": enabled, "locked_for": locked_for}


_PIN_RE = re.compile(r"^\d{4,6}$")


@router.post("/admin/pin-set")
async def pin_set(request: Request, db: AsyncSession = Depends(get_db)):
    """Set/change the vault PIN. Requires the account password. The PIN is
    stored as a bcrypt hash — it never leaves the server afterwards."""
    body = await request.json()
    user = await get_current_user_from_cookie(request, db)
    if not is_staff(user):
        raise HTTPException(status_code=403, detail="Admin only")
    _raise_if_locked(f"pin-set:{user.id}", limit=5, window=900)
    password = str(body.get("password") or "")
    pin = str(body.get("pin") or "")
    if not password or not _PIN_RE.match(pin):
        _record_failure(f"pin-set:{user.id}", window=900)
        raise HTTPException(status_code=400, detail="Account password and a 4-6 digit PIN are required")
    if not verify_password(password, user.password_hash):
        _record_failure(f"pin-set:{user.id}", window=900)
        raise HTTPException(status_code=401, detail="Account password is wrong")
    _clear_failures(f"pin-set:{user.id}")
    user.pin_hash = hash_password(pin)
    user.pin_enabled = True
    user.pin_attempts = 0
    user.pin_locked_until = None
    await db.commit()
    return {"ok": True, "token": create_vault_token(user), "expires_in": VAULT_TOKEN_MINUTES * 60}


@router.post("/admin/pin-verify")
async def pin_verify(request: Request, db: AsyncSession = Depends(get_db)):
    """Verify the vault PIN. 5 consecutive failures lock the PIN for 15 minutes
    (server-side, persists across restarts). Success returns a 15-minute vault token."""
    body = await request.json()
    user = await get_current_user_from_cookie(request, db)
    if not is_staff(user):
        raise HTTPException(status_code=403, detail="Admin only")
    if not getattr(user, "pin_hash", None):
        raise HTTPException(status_code=400, detail="PIN not set")
    locked_for = _pin_locked_remaining(user)
    if locked_for:
        raise HTTPException(
            status_code=429,
            detail=f"Too many wrong PINs. Locked for {locked_for // 60}m {locked_for % 60}s.",
            headers={"Retry-After": str(locked_for)},
        )
    pin = str(body.get("pin") or "")
    if not verify_password(pin, user.pin_hash):
        user.pin_attempts = (getattr(user, "pin_attempts", 0) or 0) + 1
        if user.pin_attempts >= 5:
            user.pin_attempts = 0
            user.pin_locked_until = datetime.now(timezone.utc) + timedelta(minutes=15)
            await db.commit()
            raise HTTPException(status_code=429, detail="Too many wrong PINs. Locked for 15 minutes.")
        await db.commit()
        remaining = 5 - (user.pin_attempts or 0)
        raise HTTPException(status_code=401, detail=f"Wrong PIN — {remaining} attempt(s) left before lockout.")
    user.pin_attempts = 0
    user.pin_locked_until = None
    await db.commit()
    return {"ok": True, "token": create_vault_token(user), "expires_in": VAULT_TOKEN_MINUTES * 60}


@router.post("/admin/pin-change")
async def pin_change(request: Request, db: AsyncSession = Depends(get_db)):
    """Change the vault PIN: needs the current PIN AND the account password."""
    body = await request.json()
    user = await get_current_user_from_cookie(request, db)
    if not is_staff(user):
        raise HTTPException(status_code=403, detail="Admin only")
    _raise_if_locked(f"pin-change:{user.id}", limit=5, window=900)
    old_pin = str(body.get("old_pin") or "")
    new_pin = str(body.get("new_pin") or "")
    password = str(body.get("password") or "")
    if not _PIN_RE.match(new_pin) or not password:
        _record_failure(f"pin-change:{user.id}", window=900)
        raise HTTPException(status_code=400, detail="New 4-6 digit PIN and account password are required")
    if not getattr(user, "pin_hash", None) or not verify_password(old_pin, user.pin_hash):
        _record_failure(f"pin-change:{user.id}", window=900)
        raise HTTPException(status_code=401, detail="Current PIN is wrong")
    if not verify_password(password, user.password_hash):
        _record_failure(f"pin-change:{user.id}", window=900)
        raise HTTPException(status_code=401, detail="Account password is wrong")
    _clear_failures(f"pin-change:{user.id}")
    user.pin_hash = hash_password(new_pin)
    user.pin_attempts = 0
    user.pin_locked_until = None
    await db.commit()
    return {"ok": True}


@router.post("/admin/pin-unlock")
async def pin_unlock(request: Request, db: AsyncSession = Depends(get_db)):
    """Validate the X-Vault-Token header (used by the client to re-check a stored
    unlock after refresh). Returns remaining validity seconds."""
    user = await get_current_user_from_cookie(request, db)
    if not is_staff(user):
        raise HTTPException(status_code=403, detail="Admin only")
    payload = decode_vault_token(request.headers.get("x-vault-token", ""))
    exp = payload.get("exp") or 0
    remaining = max(0, int(exp - datetime.now(timezone.utc).timestamp()))
    return {"ok": True, "remaining": remaining}
