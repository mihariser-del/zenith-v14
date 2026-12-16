"""Vault session tokens (26.8.1).

There is no /vault address any more. Entering the Vault goes:
  Vault button → PIN page (/app/vault-auth) → right PIN → POST /api/vault/session ("Creating your session token…")
  → /v/<token>, which serves the Vault only to the signed-in staff member the token was made for.
The PIN is still checked by every Vault API call (X-Vault-Token), so a leaked link alone opens nothing."""
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, RedirectResponse, JSONResponse
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db, VaultSession
from auth import require_vault, get_current_user_from_cookie, is_staff

router = APIRouter()
SESSION_HOURS = 12
MAX_PER_USER = 5


def _utc(d):
    return d.replace(tzinfo=timezone.utc) if d and d.tzinfo is None else d


@router.post("/api/vault/session")
async def create_session(request: Request, user=Depends(require_vault), db: AsyncSession = Depends(get_db)):
    """Only after the PIN (require_vault checks the PIN token). Returns the one-off address to open."""
    now = datetime.now(timezone.utc)
    await db.execute(delete(VaultSession).where(VaultSession.expires_at < now))
    mine = (await db.execute(select(VaultSession).where(VaultSession.user_id == user.id)
                             .order_by(VaultSession.created_at.desc()))).scalars().all()
    for old in mine[MAX_PER_USER - 1:]:
        await db.delete(old)
    tok = secrets.token_urlsafe(24)
    ip = (request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else ""))[:64]
    db.add(VaultSession(token=tok, user_id=user.id, created_at=now, expires_at=now + timedelta(hours=SESSION_HOURS), ip=ip))
    await db.commit()
    return {"path": "/v/" + tok, "expires_in": SESSION_HOURS * 3600}


@router.get("/v/{token}", include_in_schema=False)
async def open_vault(token: str, request: Request, db: AsyncSession = Depends(get_db)):
    try:
        user = await get_current_user_from_cookie(request, db)
    except Exception:
        return RedirectResponse("/?login=1", status_code=302)
    if not is_staff(user):
        return JSONResponse({"detail": "Not Found"}, status_code=404)
    s = (await db.execute(select(VaultSession).where(VaultSession.token == token[:64]))).scalar_one_or_none()
    if not s or s.user_id != user.id or _utc(s.expires_at) < datetime.now(timezone.utc):
        return RedirectResponse("/app/vault-auth?expired=1", status_code=302)
    s.last_used = datetime.now(timezone.utc)
    await db.commit()
    r = FileResponse("static/vault2.html")
    r.headers["Cache-Control"] = "no-store"
    r.headers["Referrer-Policy"] = "no-referrer"   # the token never leaks to links opened from the Vault
    return r


@router.post("/api/vault/session/end")
async def end_session(request: Request, db: AsyncSession = Depends(get_db)):
    """Locking the Vault throws its address away."""
    try:
        user = await get_current_user_from_cookie(request, db)
    except Exception:
        return {"ok": True}
    body = {}
    try:
        body = await request.json()
    except Exception:
        pass
    tok = str(body.get("token") or "")[:64]
    if tok:
        await db.execute(delete(VaultSession).where(VaultSession.token == tok, VaultSession.user_id == user.id))
        await db.commit()
    return {"ok": True}
