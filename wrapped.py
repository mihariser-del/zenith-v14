"""Your year with Zelpophai (26.7.21): a personal year-in-review, like a "Wrapped".

GET /api/wrapped?year=2026&tz=-60   →  your numbers for that year, worked out from your own chats.
Only you can see yours; guests don't have one (their chats aren't kept). Only the AI-written summary
(your year in one word, themes, awards…) is kept, so it isn't written again every time you open it.
"""
import json
import os
import re
from collections import Counter
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from auth import get_current_user_from_cookie
from database import AiUsage, Chat, Memory, Message, StudyDay, User, UserData, VideoJob, get_db

router = APIRouter(prefix="/api/wrapped", tags=["wrapped"])

_STOP = set("""a an the and or but if of to in on for with at by from up about into over after before under again further then once
here there when where why how all any both each few more most other some such no nor not only own same so than too very can will just
don't should now is are was were be been being have has had do does did i me my we our you your he she it its they them their what which
who whom this that these those am new chat help make write tell give get show explain create how's what's let let's please quick test
vs using use like want need question questions hi hello hey thanks thank ok okay one two three ideas idea simple best way ways""".split())
_DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
_FEATURES = {"search": "Web search", "research": "Deep research", "image": "Pictures", "video": "Videos", "code": "Coding",
             "voice": "Voice", "mini": "Mini tasks", "news": "News"}


def _utc(d):
    if d is None:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _persona(hours: Counter, total: int) -> tuple[str, str]:
    if not total:
        return "The Newcomer", "Your story with Zelpophai is just getting started."
    night = sum(hours[h] for h in (22, 23, 0, 1, 2, 3, 4))
    morning = sum(hours[h] for h in (5, 6, 7, 8, 9))
    if night / total >= 0.3:
        return "The Night Owl", "Your best ideas show up after dark."
    if morning / total >= 0.3:
        return "The Early Bird", "You get your thinking done before most people wake up."
    peak = max(hours, key=hours.get)
    if 12 <= peak < 17:
        return "The Afternoon Explorer", "Lunch break? Time to learn something new."
    if 17 <= peak < 22:
        return "The Evening Thinker", "You unwind by asking big questions."
    return "The Daytime Doer", "You get things done while the sun's up."


@router.get("")
async def my_year(request: Request, year: int | None = None, tz: int = 0, db: AsyncSession = Depends(get_db)):
    user = await get_current_user_from_cookie(request, db)
    if (user.username or "").startswith("guest_"):
        raise HTTPException(status_code=403, detail="Create a free account to get your year in review.")
    now = datetime.now(timezone.utc)
    year = year or now.year
    if year < 2020 or year > now.year:
        raise HTTPException(status_code=400, detail="Pick a year you've used Zelpophai in.")
    off = timedelta(minutes=-max(-840, min(840, int(tz))))   # tz = JS getTimezoneOffset() (minutes behind UTC)
    start = datetime(year, 1, 1, tzinfo=timezone.utc) - off
    end = datetime(year + 1, 1, 1, tzinfo=timezone.utc) - off

    # every message you wrote this year (in your own chats, or by you in shared ones)
    rows = (await db.execute(
        select(Message.created_at, Message.content, Message.chat_id, Chat.title)
        .join(Chat, Chat.id == Message.chat_id)
        .where(Message.role == "user", Message.created_at >= start, Message.created_at < end,
               ((Chat.user_id == user.id) & ((Message.author_id == None) | (Message.author_id == user.id))) | (Message.author_id == user.id))  # noqa: E711
    )).all()

    days, hours, weekdays, per_chat, titles = Counter(), Counter(), Counter(), Counter(), {}
    words = 0
    first = None
    questions = night = 0
    longest = 0
    for created, content, chat_id, title in rows:
        t = _utc(created) + off
        days[t.date()] += 1
        hours[t.hour] += 1
        weekdays[t.weekday()] += 1
        per_chat[chat_id] += 1
        titles[chat_id] = title or ""
        nw = len((content or "").split())
        words += nw
        longest = max(longest, nw)
        if "?" in (content or ""):
            questions += 1
        if t.hour < 5:
            night += 1
        if first is None or t < first[0]:
            first = (t, title or "", (content or "").strip())
    total = len(rows)

    # longest run of days in a row
    best = run = 0
    prev = None
    for d in sorted(days):
        run = run + 1 if prev and d - prev == timedelta(days=1) else 1
        best = max(best, run)
        prev = d

    # what you talked about: the words that come up most in your chat titles
    topic = Counter()
    for cid, n in per_chat.items():
        for w in re.findall(r"[A-Za-z][A-Za-z'+#.-]{2,}", titles.get(cid, "")):
            w = re.sub(r"'s$", "", w.strip(".'-")).lower()
            if w and w not in _STOP and not w.isdigit():
                topic[w] += 1
    top_topics = [w.capitalize() if not w.isupper() else w for w, _ in topic.most_common(6)]
    top_chats = [{"title": titles[c] or "Untitled chat", "messages": n} for c, n in per_chat.most_common(3)]

    chats_started = (await db.execute(select(func.count()).select_from(Chat).where(
        Chat.user_id == user.id, Chat.created_at >= start, Chat.created_at < end))).scalar() or 0

    # pictures Zelpophai made for you
    pics = (await db.execute(
        select(Message.content).join(Chat, Chat.id == Message.chat_id)
        .where(Chat.user_id == user.id, Message.role == "assistant", Message.created_at >= start, Message.created_at < end,
               Message.content.like("%![Generated image](%"))
        .order_by(Message.id.desc())
    )).scalars().all()
    pic_urls = []
    for c in pics:
        for u in re.findall(r"!\[Generated image\]\(([^)\s]+)\)", c or ""):
            if u.startswith(("https://", "/")) and u not in pic_urls:
                pic_urls.append(u)
    videos = (await db.execute(select(func.count()).select_from(VideoJob).where(
        VideoJob.user_id == user.id, VideoJob.status == "completed", VideoJob.created_at >= start, VideoJob.created_at < end))).scalar() or 0
    cards = (await db.execute(select(func.coalesce(func.sum(StudyDay.reviewed), 0)).where(
        StudyDay.user_id == user.id, StudyDay.day.like(f"{year}-%")))).scalar() or 0
    memories = (await db.execute(select(func.count()).select_from(Memory).where(
        Memory.user_id == user.id, Memory.created_at >= start, Memory.created_at < end))).scalar() or 0
    feats = dict((await db.execute(select(AiUsage.feature, func.count()).where(
        AiUsage.user_id == user.id, AiUsage.created_at >= start, AiUsage.created_at < end,
        AiUsage.feature.in_(list(_FEATURES))).group_by(AiUsage.feature))).all())
    features = sorted(({"name": _FEATURES[k], "uses": int(v)} for k, v in feats.items() if v), key=lambda x: -x["uses"])[:4]

    # where you rank among everyone who chatted this year (by messages sent)
    top_pct = None
    if total:
        counts = (await db.execute(
            select(func.count()).select_from(Message).join(Chat, Chat.id == Message.chat_id).join(User, User.id == Chat.user_id)
            .where(Message.role == "user", Message.created_at >= start, Message.created_at < end, ~User.username.like("guest\\_%", escape="\\"))
            .group_by(Chat.user_id))).scalars().all()
        if len(counts) >= 5:
            above = sum(1 for c in counts if c > total)
            top_pct = max(1, min(100, int(round((above + 1) / len(counts) * 100))))

    busiest = max(days.items(), key=lambda kv: kv[1]) if days else None
    peak_hour = max(hours, key=hours.get) if hours else None
    fav_day = _DAYS[max(weekdays, key=weekdays.get)] if weekdays else None
    pname, pline = _persona(hours, total)
    ranked_titles = [titles[c] for c, _ in per_chat.most_common(120) if titles.get(c)]
    story = await _story(db, user, year, total, ranked_titles, {
        "messages": total, "active_days": len(days), "streak": best, "persona": pname, "pictures": len(pic_urls),
        "peak_hour": peak_hour, "favourite_day": fav_day, "questions": questions, "night_messages": night}) if total else None
    joined = _utc(getattr(user, "created_at", None))
    return {
        "year": year,
        "name": (getattr(user, "display_name", "") or user.username or "").strip(),
        "joined": joined.date().isoformat() if joined else None,
        "messages": total,
        "words": words,
        "pages": round(words / 300, 1),          # ~300 words on a printed page
        "chats": chats_started,
        "active_days": len(days),
        "streak": best,
        "busiest_day": {"date": busiest[0].isoformat(), "messages": busiest[1]} if busiest else None,
        "peak_hour": peak_hour,
        "favourite_day": fav_day,
        "hours": [hours.get(h, 0) for h in range(24)],
        "months": [sum(n for d, n in days.items() if d.month == m) for m in range(1, 13)],
        "daily": [days.get(datetime(year, 1, 1).date() + timedelta(days=i), 0)
                  for i in range((datetime(year + 1, 1, 1) - datetime(year, 1, 1)).days)],
        "topics": top_topics,
        "top_chats": top_chats,
        "first": {"date": first[0].date().isoformat(), "title": first[1], "text": first[2][:140]} if first else None,
        "pictures": len(pic_urls),
        "picture_urls": pic_urls[:9],
        "videos": int(videos),
        "cards": int(cards),
        "memories": int(memories),
        "features": features,
        "persona": {"name": pname, "line": pline},
        "questions": questions,
        "night_messages": night,
        "longest": longest,
        "top_pct": top_pct,
        "story": story or _fallback_story(top_topics, pname),
    }


# ── the AI-written part: your year in one word, themes, awards, a song title and a wish for next year ──
_STORY_PROMPT = """You write a playful, warm "year in review" for one person who uses an AI assistant called Zelpophai.
You get the titles of their chats this year (most-used first) and a few numbers. Find the real patterns in what they did.
Reply with ONLY this JSON (no markdown):
{"word": "one word that sums up their year",
 "headline": "one short fun sentence about their year (max 14 words)",
 "themes": [{"emoji": "one emoji", "name": "2-3 word theme", "line": "short playful line, max 10 words"}],
 "awards": [{"emoji": "one emoji", "title": "a funny award name, max 6 words", "why": "why they won it, max 14 words"}],
 "song": "a made-up song title for their year, max 6 words",
 "next": "a kind, specific wish or prediction for their next year, max 18 words"}
Rules: 3-4 themes and exactly 3 awards, based on the chat titles. Be specific (mention real subjects from the titles), positive and never rude.
Never mention anything sensitive (health, money troubles, relationships, religion, politics) even if a title hints at it — pick other themes.
Use simple English a child could read."""


def _fallback_story(topics, persona):
    t = topics[:3] or ["Curiosity"]
    return {"word": "Curious", "headline": "A year of questions, ideas and things learned.",
            "themes": [{"emoji": e, "name": n, "line": ""} for e, n in zip(["✨", "💡", "🚀"], t)],
            "awards": [], "song": "", "next": "More big questions and even better answers.", "ai": False}


async def _story(db, user, year, total, titles, stats):
    """Ask a small model once, then keep the answer (it's refreshed when you've chatted a lot more)."""
    key = f"wrapped{year}"
    row = (await db.execute(select(UserData).where(UserData.user_id == user.id, UserData.key == key))).scalar_one_or_none()
    cached = {}
    if row:
        try:
            cached = json.loads(row.value or "{}")
        except Exception:
            cached = {}
    if cached.get("ai") and cached.get("n") and total <= cached["n"] * 1.15 + 5:
        return cached["ai"]
    if not titles:
        return None
    from router_ai import _post, _json, LIGHT_MODEL
    import ai_meter
    model = os.getenv("WRAPPED_MODEL", LIGHT_MODEL)
    prompt = "Chat titles:\n" + "\n".join("- " + t[:80] for t in titles) + "\n\nNumbers: " + json.dumps(stats)
    out = await _post({"model": model, "messages": [{"role": "system", "content": _STORY_PROMPT}, {"role": "user", "content": prompt[:9000]}],
                       "max_tokens": 700, "temperature": 0.8, "response_format": {"type": "json_object"}}, timeout=30)
    text = ""
    try:
        text = out["choices"][0]["message"]["content"] if out else ""
    except Exception:
        text = ""
    ai_meter.record("wrapped", model, user.id, prompt, text, ok=bool(text))
    d = _json(text)
    clean = lambda v, n: re.sub(r"\s+", " ", str(v or "")).strip()[:n]
    story = {
        "word": clean(d.get("word"), 24).split(" ")[0].strip(".,!") if d.get("word") else "",
        "headline": clean(d.get("headline"), 140),
        "themes": [{"emoji": clean(x.get("emoji"), 8), "name": clean(x.get("name"), 32), "line": clean(x.get("line"), 90)}
                   for x in (d.get("themes") or []) if isinstance(x, dict) and x.get("name")][:4],
        "awards": [{"emoji": clean(x.get("emoji"), 8), "title": clean(x.get("title"), 60), "why": clean(x.get("why"), 120)}
                   for x in (d.get("awards") or []) if isinstance(x, dict) and x.get("title")][:3],
        "song": clean(d.get("song"), 60),
        "next": clean(d.get("next"), 160),
        "ai": True,
    }
    if not story["word"] or not story["themes"]:
        return None
    val = json.dumps({"n": total, "at": datetime.now(timezone.utc).isoformat(), "ai": story})
    if row:
        row.value, row.updated_at = val, datetime.now(timezone.utc)
    else:
        db.add(UserData(user_id=user.id, key=key, value=val))
    await db.commit()
    return story
