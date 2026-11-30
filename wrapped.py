"""Your year with Zelpophai (26.7.21): a personal year-in-review, like a "Wrapped".

GET /api/wrapped?year=2026&tz=-60   →  your numbers for that year, worked out from your own chats.
Only you can see yours; guests don't have one (their chats aren't kept). Nothing is stored.
"""
import re
from collections import Counter
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from auth import get_current_user_from_cookie
from database import AiUsage, Chat, Memory, Message, StudyDay, VideoJob, get_db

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
    for created, content, chat_id, title in rows:
        t = _utc(created) + off
        days[t.date()] += 1
        hours[t.hour] += 1
        weekdays[t.weekday()] += 1
        per_chat[chat_id] += 1
        titles[chat_id] = title or ""
        words += len((content or "").split())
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

    busiest = max(days.items(), key=lambda kv: kv[1]) if days else None
    peak_hour = max(hours, key=hours.get) if hours else None
    fav_day = _DAYS[max(weekdays, key=weekdays.get)] if weekdays else None
    pname, pline = _persona(hours, total)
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
    }
