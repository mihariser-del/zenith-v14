"""Ads on Zelpophai (26.8). Only Guests and Free users see them; Pro, Ultimate, Friends and staff never do.

1. Sponsored card under a reply — matched to what the person just asked (their question is matched against each
   campaign's keywords on OUR server; nothing from the chat is ever sent to an advertiser). If no campaign fits:
   a shopping link (when the Owner set a shop/affiliate link and the question is about buying something), or a
   Google AdSense unit (when an AdSense publisher ID is set). Never on sensitive topics, at most one ad every few replies.
2. "Watch a short ad for more messages" when someone hits their limit — shows one of the Owner's own campaigns for
   15 seconds, then gives +10 messages (3 times a day). Google AdSense doesn't allow paying people to view its ads,
   so this only uses directly sold campaigns.
Campaigns and settings are managed in the Vault (System → Ads).
"""
import re
import secrets
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse, RedirectResponse
from pydantic import BaseModel
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from auth import get_current_user_from_cookie, require_vault
from database import AdCampaign, Chat, Message, UsageLog, User, get_db

router = APIRouter(tags=["ads"])

REWARD_SECONDS = 15
REWARD_MESSAGES = 10
REWARDS_PER_DAY = 3
EVERY_N_REPLIES = 3          # at most one ad per this many replies
FALLBACK_EVERY = 5           # AdSense / shop fallbacks are rarer than matched ads

SETTINGS = {  # key → default
    "ads_enabled": "off",
    "ads_adsense_client": "",     # ca-pub-1234567890123456
    "ads_adsense_slot": "",       # a display ad unit id
    "ads_shop_url": "",           # e.g. https://www.jumia.ug/catalog/?q={q}&aff=… ({q} = what they're looking for)
    "ads_shop_name": "Jumia",
}

SENSITIVE = re.compile(r"\b(suicid\w*|kill (my|him|her|them)sel\w*|self[- ]?harm|cutting myself|depress\w*|anxiety|panic attack|abuse\w*|"
                       r"rape\w*|assault\w*|grie\w*|funeral|died|death|dying|cancer|hiv|aids|pregnan\w*|abortion|overdose|"
                       r"medication|hospital|emergency|bleeding|war|terror\w*|bomb|gun|weapon|porn\w*|sex\w*|nude\w*|drugs?|"
                       r"gambl\w*|betting|loan shark|debt collector|divorce|bully\w*)\b", re.I)
SHOPPING = re.compile(r"\b(buy|buying|price|prices|cost|cheap|cheapest|budget|best .{0,30}(under|for)|recommend|which .{0,20}(should i get|to buy)|"
                      r"setup|set up my|laptop|pc|computer|monitor|keyboard|mouse|headphones?|earbuds|speaker|phone|iphone|samsung|tecno|infinix|"
                      r"tablet|ipad|tv|console|playstation|ps5|xbox|controller|chair|desk|shoes?|sneakers|dress|clothes|bag|watch|camera|"
                      r"printer|router|wifi|power ?bank|solar|fridge|blender|perfume|makeup|skincare)\b", re.I)
STOP = set("a an the and or of to in on for with my me i you your is are was be how what why when where which who can could "
           "should would do does please help want need get make give tell about this that it its from at by as best good".split())


def _plan(user) -> str:
    import limits_config as LC
    return LC.plan_of(user)


def _sees_ads(user) -> bool:
    return user is not None and _plan(user) in ("guest", "free")


async def _settings(db) -> dict:
    from global_controls import _get_setting
    return {k: (await _get_setting(db, k, d)) or d for k, d in SETTINGS.items()}


def _words(text: str) -> list:
    out = []
    for w in re.findall(r"[a-z0-9]+", (text or "").lower()):
        if w in STOP or len(w) < 2:
            continue
        for suf in ("ing", "es", "s"):
            if len(w) > 4 and w.endswith(suf):
                w = w[: -len(suf)]
                break
        out.append(w)
    return out


def _score(text_words: list, text_norm: str, keywords: str) -> int:
    """How well a campaign's keywords fit what was asked (0 = not at all)."""
    tw, sc = set(text_words), 0
    for kw in [k.strip().lower() for k in (keywords or "").split(",") if k.strip()]:
        kws = _words(kw)
        if not kws:
            continue
        if len(kws) > 1 and " ".join(kws) in text_norm:
            sc += 3 * len(kws)
        elif all(k in tw for k in kws):
            sc += 2 * len(kws)
        elif len(kws) > 1 and any(k in tw for k in kws if len(k) > 3):
            sc += 1
    return sc


_seen: dict = {}      # user id → {"n": replies since the last ad, "fb": replies since the last fallback}


def _ad_json(c: AdCampaign) -> dict:
    return {"kind": "campaign", "id": c.id, "advertiser": c.advertiser or "", "title": c.title, "body": c.body or "",
            "cta": c.cta or "Learn more", "image": c.image_url or "", "go": f"/api/ads/go/{c.id}"}


async def _live(db, placement=None):
    now = datetime.now(timezone.utc)
    rows = (await db.execute(select(AdCampaign).where(AdCampaign.active == True))).scalars().all()  # noqa: E712
    out = []
    for c in rows:
        end = c.ends_at.replace(tzinfo=timezone.utc) if c.ends_at and not c.ends_at.tzinfo else c.ends_at
        if end and end < now:
            continue
        if placement and (c.placement or "both") not in (placement, "both"):
            continue
        out.append(c)
    return out


# ─────────────────────────────────────────── for the chat page ──
@router.get("/api/ads/config")
async def ads_config(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_current_user_from_cookie(request, db)
    st = await _settings(db)
    show = st["ads_enabled"] == "on" and _sees_ads(user)
    return {"show": show, "adsense_client": st["ads_adsense_client"] if show else "",
            "reward": show and bool(await _live(db, "reward")), "reward_messages": REWARD_MESSAGES, "reward_seconds": REWARD_SECONDS}


class SlotIn(BaseModel):
    chat_id: int
    message_id: int = 0


@router.post("/api/ads/slot")
async def ads_slot(body: SlotIn, request: Request, db: AsyncSession = Depends(get_db)):
    """After a reply finishes: maybe one ad that fits what they asked. Returns {} when there's no ad this time."""
    user = await get_current_user_from_cookie(request, db)
    st = await _settings(db)
    if st["ads_enabled"] != "on" or not _sees_ads(user):
        return {}
    chat = (await db.execute(select(Chat).where(Chat.id == body.chat_id, Chat.user_id == user.id))).scalar_one_or_none()
    if not chat:
        return {}
    q = (await db.execute(select(Message.content).where(Message.chat_id == chat.id, Message.role == "user")
                          .order_by(Message.id.desc()).limit(1))).scalar() or ""
    q = q[:1500]
    seen = _seen.setdefault(user.id, {"n": EVERY_N_REPLIES, "fb": FALLBACK_EVERY})
    seen["n"] += 1; seen["fb"] += 1
    if seen["n"] < EVERY_N_REPLIES or SENSITIVE.search(q + " " + (chat.title or "")):
        return {}
    words = _words(q + " " + (chat.title or ""))
    norm = " ".join(words)
    best, best_sc = None, 0
    for c in await _live(db, "card"):
        sc = _score(words, norm, c.keywords)
        if sc > best_sc or (sc == best_sc and sc and best and (c.impressions or 0) < (best.impressions or 0)):
            best, best_sc = c, sc
    if best and best_sc >= 2:
        best.impressions = (best.impressions or 0) + 1
        await db.commit()
        seen["n"] = 0
        return {"ad": _ad_json(best)}
    if seen["fb"] < FALLBACK_EVERY:
        return {}
    if st["ads_shop_url"] and "{q}" in st["ads_shop_url"] and SHOPPING.search(q):
        topic = " ".join(w for w in re.findall(r"[A-Za-z0-9]+", q) if w.lower() not in STOP)[:60].strip()
        if topic:
            seen["n"] = seen["fb"] = 0
            return {"ad": {"kind": "shop", "title": f"Shop for {topic} on {st['ads_shop_name'] or 'our partner store'}",
                           "body": "Compare prices and deals.", "cta": "Shop now", "go": "/api/ads/shop?q=" + quote_plus(topic)}}
    if st["ads_adsense_client"] and st["ads_adsense_slot"]:
        seen["n"] = seen["fb"] = 0
        return {"ad": {"kind": "adsense", "client": st["ads_adsense_client"], "slot": st["ads_adsense_slot"]}}
    return {}


@router.get("/api/ads/go/{cid}")
async def ads_go(cid: int, db: AsyncSession = Depends(get_db)):
    c = (await db.execute(select(AdCampaign).where(AdCampaign.id == cid))).scalar_one_or_none()
    if not c or not re.match(r"^https?://", c.link or ""):
        raise HTTPException(status_code=404, detail="Ad not found")
    c.clicks = (c.clicks or 0) + 1
    await db.commit()
    return RedirectResponse(c.link, status_code=302)


@router.get("/api/ads/shop")
async def ads_shop(q: str = "", db: AsyncSession = Depends(get_db)):
    st = await _settings(db)
    tpl = st["ads_shop_url"]
    if not tpl or "{q}" not in tpl or not re.match(r"^https?://", tpl):
        raise HTTPException(status_code=404, detail="No shop set up")
    from global_controls import _get_setting, _set_setting
    n = int(await _get_setting(db, "ads_shop_clicks", "0") or 0) + 1
    await _set_setting(db, "ads_shop_clicks", str(n)); await db.commit()
    return RedirectResponse(tpl.replace("{q}", quote_plus(q[:80])), status_code=302)


# ── watch an ad, get more messages ──
_tickets: dict = {}   # token → (user id, campaign id, started)


@router.post("/api/ads/reward/start")
async def reward_start(request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_current_user_from_cookie(request, db)
    st = await _settings(db)
    if st["ads_enabled"] != "on" or not _sees_ads(user):
        raise HTTPException(status_code=403, detail="Ads aren't on for your account.")
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    done = (await db.execute(select(func.count()).select_from(UsageLog).where(
        UsageLog.user_id == user.id, UsageLog.action == "ad_reward", UsageLog.created_at >= today))).scalar() or 0
    if done >= REWARDS_PER_DAY:
        raise HTTPException(status_code=429, detail=f"You've used all {REWARDS_PER_DAY} ad rewards for today.")
    pool = await _live(db, "reward")
    if not pool:
        raise HTTPException(status_code=404, detail="No ads to watch right now — try again later.")
    c = min(pool, key=lambda x: (x.rewards or 0) + secrets.randbelow(3))
    c.impressions = (c.impressions or 0) + 1
    await db.commit()
    tok = secrets.token_urlsafe(18)
    for k in [k for k, v in _tickets.items() if time.time() - v[2] > 900]:
        _tickets.pop(k, None)
    _tickets[tok] = (user.id, c.id, time.time())
    return {"token": tok, "seconds": REWARD_SECONDS, "ad": _ad_json(c), "left_today": REWARDS_PER_DAY - done}


class ClaimIn(BaseModel):
    token: str


@router.post("/api/ads/reward/claim")
async def reward_claim(body: ClaimIn, request: Request, db: AsyncSession = Depends(get_db)):
    user = await get_current_user_from_cookie(request, db)
    t = _tickets.get(body.token or "")
    if not t or t[0] != user.id:
        raise HTTPException(status_code=400, detail="That ad session has expired — start a new one.")
    if time.time() - t[2] < REWARD_SECONDS - 1:
        raise HTTPException(status_code=400, detail="Watch the whole ad to get your messages.")
    if _tickets.pop(body.token, None) is None:          # two clicks at once only count once
        raise HTTPException(status_code=400, detail="That ad session has expired — start a new one.")
    c = (await db.execute(select(AdCampaign).where(AdCampaign.id == t[1]))).scalar_one_or_none()
    if c:
        c.rewards = (c.rewards or 0) + 1
    db.add(UsageLog(user_id=user.id, action="ad_reward"))
    user.cooldown_until = None            # the pause from running out ends
    await db.commit()
    return {"ok": True, "messages": REWARD_MESSAGES}


async def bonus_messages(db, user_id) -> int:
    """Extra messages today from watched ads (added to the daily limit in limits.check_limit)."""
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    n = (await db.execute(select(func.count()).select_from(UsageLog).where(
        UsageLog.user_id == user_id, UsageLog.action == "ad_reward", UsageLog.created_at >= today))).scalar() or 0
    return n * REWARD_MESSAGES


@router.get("/ads.txt", response_class=PlainTextResponse)
async def ads_txt(db: AsyncSession = Depends(get_db)):
    st = await _settings(db)
    cid = (st["ads_adsense_client"] or "").replace("ca-pub-", "")
    if not re.fullmatch(r"\d{10,20}", cid):
        return "# Zelpophai AI — no ad networks set up yet\n"
    return f"google.com, pub-{cid}, DIRECT, f08c47fec0942fa0\n"


# ─────────────────────────────────────────── the Vault ──
def _owner(user):
    from auth import get_role
    if get_role(user) != "owner":
        raise HTTPException(status_code=403, detail="Only the Owner can manage ads.")


def _cjson(c: AdCampaign) -> dict:
    return {"id": c.id, "advertiser": c.advertiser, "title": c.title, "body": c.body, "cta": c.cta, "link": c.link,
            "image_url": c.image_url, "keywords": c.keywords, "placement": c.placement, "active": c.active,
            "ends_at": c.ends_at.date().isoformat() if c.ends_at else "", "impressions": c.impressions or 0,
            "clicks": c.clicks or 0, "rewards": c.rewards or 0,
            "ctr": round(100 * (c.clicks or 0) / c.impressions, 1) if c.impressions else 0}


@router.get("/api/vault/ads")
async def vault_ads(user=Depends(require_vault), db: AsyncSession = Depends(get_db)):
    _owner(user)
    rows = (await db.execute(select(AdCampaign).order_by(AdCampaign.id.desc()))).scalars().all()
    st = await _settings(db)
    from global_controls import _get_setting
    viewers = 0
    for u in (await db.execute(select(User).where(User.is_deleted == False))).scalars().all():  # noqa: E712
        viewers += _sees_ads(u)
    return {"campaigns": [_cjson(c) for c in rows], "settings": st, "shop_clicks": int(await _get_setting(db, "ads_shop_clicks", "0") or 0),
            "viewers": viewers, "rules": {"every": EVERY_N_REPLIES, "reward_seconds": REWARD_SECONDS, "reward_messages": REWARD_MESSAGES,
                                          "rewards_per_day": REWARDS_PER_DAY}}


class CampaignIn(BaseModel):
    id: int = 0
    advertiser: str = ""
    title: str
    body: str = ""
    cta: str = "Learn more"
    link: str
    image_url: str = ""
    keywords: str = ""
    placement: str = "both"
    active: bool = True
    ends_at: str = ""


@router.post("/api/vault/ads")
async def vault_ads_save(body: CampaignIn, user=Depends(require_vault), db: AsyncSession = Depends(get_db)):
    _owner(user)
    if not re.match(r"^https?://\S{3,490}$", body.link.strip()):
        raise HTTPException(status_code=400, detail="The link must start with http:// or https://")
    if body.image_url.strip() and not re.match(r"^(https?://|/)\S{3,490}$", body.image_url.strip()):
        raise HTTPException(status_code=400, detail="The picture must be a web link (https://…)")
    if not body.title.strip():
        raise HTTPException(status_code=400, detail="Give the ad a title")
    c = (await db.execute(select(AdCampaign).where(AdCampaign.id == body.id))).scalar_one_or_none() if body.id else None
    if body.id and not c:
        raise HTTPException(status_code=404, detail="Ad not found")
    if not c:
        c = AdCampaign(); db.add(c)
    c.advertiser, c.title, c.body = body.advertiser.strip()[:80], body.title.strip()[:90], body.body.strip()[:240]
    c.cta, c.link, c.image_url = (body.cta.strip() or "Learn more")[:30], body.link.strip()[:500], body.image_url.strip()[:500]
    c.keywords = ", ".join(k.strip() for k in body.keywords.split(",") if k.strip())[:2000]
    c.placement = body.placement if body.placement in ("card", "reward", "both") else "both"
    c.active = bool(body.active)
    try:
        c.ends_at = datetime.fromisoformat(body.ends_at).replace(tzinfo=timezone.utc) + timedelta(hours=23, minutes=59) if body.ends_at else None
    except ValueError:
        raise HTTPException(status_code=400, detail="End date should look like 2027-01-31")
    await db.commit(); await db.refresh(c)
    return {"campaign": _cjson(c)}


@router.delete("/api/vault/ads/{cid}")
async def vault_ads_delete(cid: int, user=Depends(require_vault), db: AsyncSession = Depends(get_db)):
    _owner(user)
    c = (await db.execute(select(AdCampaign).where(AdCampaign.id == cid))).scalar_one_or_none()
    if c:
        await db.delete(c); await db.commit()
    return {"ok": True}


class AdSettingsIn(BaseModel):
    ads_enabled: str = "off"
    ads_adsense_client: str = ""
    ads_adsense_slot: str = ""
    ads_shop_url: str = ""
    ads_shop_name: str = ""


@router.post("/api/vault/ads/settings")
async def vault_ads_settings(body: AdSettingsIn, user=Depends(require_vault), db: AsyncSession = Depends(get_db)):
    _owner(user)
    from global_controls import _set_setting
    client = body.ads_adsense_client.strip()
    if client and not re.fullmatch(r"ca-pub-\d{10,20}", client):
        raise HTTPException(status_code=400, detail="An AdSense publisher ID looks like ca-pub-1234567890123456")
    slot = body.ads_adsense_slot.strip()
    if slot and not re.fullmatch(r"\d{6,20}", slot):
        raise HTTPException(status_code=400, detail="An AdSense ad unit ID is just numbers")
    shop = body.ads_shop_url.strip()
    if shop and (not re.match(r"^https://\S+$", shop) or "{q}" not in shop):
        raise HTTPException(status_code=400, detail="The shop link must start with https:// and contain {q} where the search goes")
    vals = {"ads_enabled": "on" if body.ads_enabled == "on" else "off", "ads_adsense_client": client, "ads_adsense_slot": slot,
            "ads_shop_url": shop, "ads_shop_name": body.ads_shop_name.strip()[:30] or "our partner store"}
    for k, v in vals.items():
        await _set_setting(db, k, v)
    await db.commit()
    return {"settings": vals}
