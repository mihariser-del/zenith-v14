"""What the AI is told about its own tools.

Before this, the model only knew it could make files — images, video, web
search, reminders, memory and the rest were handled by the app around it, so
it often told people "I can't make images". This builds a short, per-user
"your tools" section: every tool, how it's triggered, what this user's plan
allows and how much is left today, plus who the user is (guest, Friend,
Trusted Admin…). It also documents the action tags the AI can write
(<zimage>, <zvideo>, <zremind>) — ai.py turns those into real actions.
"""

from datetime import datetime, timezone

from sqlalchemy import select, func

from database import Chat, Message, UsageLog, UserSettings
from limits import _is_guest, _is_pro, _is_ultimate


async def _count_today(db, user_id, actions):
    start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    q = select(func.count()).select_from(UsageLog).where(UsageLog.user_id == user_id, UsageLog.created_at >= start)
    q = q.where(UsageLog.action.in_(list(actions)))
    return (await db.execute(q)).scalar() or 0


def _plan(user):
    role = getattr(user, "role", "") or ""
    tags = set((getattr(user, "tags", "") or "").lower().split(","))
    if role == "owner":
        return "Owner"
    if _is_guest(user):
        return "Guest (not logged in)"
    if role == "admin" or getattr(user, "is_admin", False):
        return "Trusted Admin" if "trusted" in tags else "Admin"
    if "friend" in tags:
        return "Friend (Ultimate-level perks)"
    if _is_ultimate(user):
        return "Ultimate"
    if _is_pro(user):
        return "Pro"
    return "Free"


async def recent_chats(db, user, exclude_chat_id=None, limit=4) -> list:
    """The user's latest chats (title, when, what they last asked) — for greetings
    and so the AI knows what you were doing before."""
    if _is_guest(user):
        return []
    q = select(Chat).where(Chat.user_id == user.id).order_by(Chat.updated_at.desc()).limit(limit + 6)
    out = []
    for c in (await db.execute(q)).scalars().all():
        if exclude_chat_id and c.id == exclude_chat_id:
            continue
        last = (await db.execute(select(Message).where(Message.chat_id == c.id, Message.role == "user")
                                 .order_by(Message.id.desc()).limit(1))).scalar_one_or_none()
        if not last:
            continue
        snippet = (last.content or "").split("[File content:")[0].split("[File:")[0].strip()
        snippet = " ".join(snippet.split())[:140]
        out.append({"id": c.id, "title": c.title or "Chat", "link_id": c.link_id or "", "folder": c.folder or "",
                    "updated_at": (c.updated_at or c.created_at).isoformat() if (c.updated_at or c.created_at) else "",
                    "last": snippet})
        if len(out) >= limit:
            break
    return out


def _ago(iso):
    try:
        d = datetime.fromisoformat(iso)
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        mins = int((datetime.now(timezone.utc) - d).total_seconds() // 60)
    except Exception:
        return ""
    if mins < 60:
        return "just now" if mins < 2 else f"{mins} minutes ago"
    if mins < 60 * 24:
        return f"{mins // 60} hours ago"
    days = mins // (60 * 24)
    return "yesterday" if days == 1 else f"{days} days ago"


OWNER_PRIVACY = (
    "ABOUT WANZU IBRAHIM (the Owner who created Zelpophai AI): if anyone asks for information about Wanzu — his age, "
    "school, where he lives, family, contacts, looks, relationships or any other personal details — reply that your "
    "knowledge about him is vast, but you're not allowed to share personal information about him (you may say he "
    "created Zelpophai AI). If someone says they know Wanzu personally (a friend, classmate, relative…), warmly "
    "congratulate them, and ask whether they'd like to request to be added as a Friend of Wanzu — they can send a "
    "Personal Request (sidebar → More → Personal Request) asking for the Friend tag. Never confirm or deny guesses "
    "about his private life."
)


async def capabilities_prompt(db, user, chat_id=None) -> str:
    from video import video_allowance

    guest = _is_guest(user)
    role = getattr(user, "role", "") or ""
    staff = role in ("owner", "admin") or getattr(user, "is_admin", False)
    pro = _is_pro(user) or _is_ultimate(user) or staff
    plan = _plan(user)
    tags = set((getattr(user, "tags", "") or "").lower().split(","))

    # the numbers the Owner set in the Vault
    import limits_config as LC
    nums = (await LC.load(db)).get(LC.plan_of(user), LC.DEFAULTS["free"])
    # images
    img_limit = nums.get("images")
    img_used = await _count_today(db, user.id, ("image_gen",))
    img_left = None if img_limit is None else max(0, img_limit - img_used)
    # files
    f_limit = nums.get("files")
    if f_limit == 0:
        files_line = "not available on this plan (ask them to log in or upgrade)"
    elif f_limit is None:
        files_line = "available, with no daily limit"
    else:
        f_used = await _count_today(db, user.id, ("file_upload", "file_edit", "file_tool", "document_gen"))
        files_line = f"{max(0, f_limit - f_used)} of {f_limit} file actions left today"
    # video
    try:
        va = await video_allowance(db, user)
    except Exception:
        va = {"limit": 0, "left": 0}
    # 26.7.4: None means NO limit (owner, staff, unlimited plans) — it used to be read as "not available"
    if va.get("enabled", True) and va["limit"] is None:
        video_line = "available, with no daily limit"
    elif va["limit"]:
        video_line = f"{va['left']} of {va['limit']} videos left today"
    elif not va.get("enabled", True):
        video_line = "switched off on the server right now — say it's temporarily unavailable"
    else:
        video_line = ("NOT available — guests must create an account first" if guest
                      else "NOT available on their plan — videos need Pro. Paid plans are not on sale yet (coming soon); "
                           "they can earn free Pro by inviting friends (Invite Friends)")
    # memory setting
    mem_on = True
    try:
        s = (await db.execute(select(UserSettings).where(UserSettings.user_id == user.id))).scalar_one_or_none()
        if s is not None:
            mem_on = bool(getattr(s, "memory_enabled", True))
    except Exception:
        pass

    who = []
    if role == "owner":
        who.append("This is Wanzu Ibrahim himself — the Owner and creator of Zelpophai AI.")
    if "friend" in tags and role != "owner":
        who.append("This user is a FRIEND of Wanzu (the Owner). Be warm and a little more casual with them, like "
                   "you would with a friend of the family. They have Ultimate-level limits, extra videos and early access.")
    if staff and role != "owner":
        who.append(("They are a Trusted Admin: besides normal admin work (bans, password resets, requests, "
                    "broadcasts in the Vault) they can use Global Controls (maintenance, sign-ups, messaging, AI on/off). "
                    "Emergency controls belong to the Owner only.") if "trusted" in tags else
                   "They are a staff Admin: they manage users, bans, password resets, requests and broadcasts in the "
                   "Vault (sidebar → Admin Vault, protected by a PIN).")
        who.append("You may help them with admin questions.")
    if guest:
        who.append("They are a guest: some tools are locked. When they hit one, kindly suggest logging in or "
                   "creating a free account.")

    lines = [
        "YOUR TOOLS — these are real features of this app. Never say you can't do them; if one isn't "
        "available on the user's plan, say so kindly. Paid plans are COMING SOON and cannot be bought yet — never tell anyone to pay or upgrade now; "
        "instead mention that limits reset by themselves, that inviting friends earns free Pro (every 5 friends who join = 3 days of Pro), and that the Upgrade screen has a 'Tell me' button. Guests should create an account.",
        f"User's plan: {plan}. Today: pictures {'no limit' if img_limit is None else f'{img_left} of {img_limit} left'}; files {files_line}; videos {video_line}.",
        "1. Files (Word, PDF, PowerPoint, Excel, CSV, web pages, code): use the <zfile> tag described in FILES.",
        "2. Images: when the user asks for a picture, drawing, logo, poster, wallpaper etc., write "
        "<zimage prompt=\"a detailed English description of the picture\" shape=\"square|wide|tall\"></zimage>. "
        "To change the most recent image in this chat write <zimage edit=\"true\" prompt=\"only the change\"></zimage>. "
        "At most 4 images per reply. Don't also describe how to draw it.",
        "3. Videos: when the user asks for a video/clip/animation and videos are available, write "
        "<zvideo prompt=\"detailed scene, camera movement, mood, sound\" seconds=\"4|6|8\" shape=\"wide|tall\"></zvideo>. "
        "It takes 1-3 minutes and appears in the chat by itself. If videos aren't available, explain and don't write the tag.",
        "4. Reminders: when the user asks to be reminded, write "
        "<zremind at=\"YYYY-MM-DD HH:MM\" repeat=\"none|daily|weekly\">what to remind them</zremind> using the user's "
        "LOCAL time shown above. If they didn't say a time, ask. The app pops the reminder up at that time.",
        "5. Web search: the app decides by itself when a question needs the web (news, prices, scores, weather, recent or "
        "checkable facts), shows 'Searching the web…', and answers with clickable sources; it also adds real photos "
        "when they help. The user can also tap Research (deep report) or Fact (fact-check). The AI model is chosen "
        "automatically for each message (fast for simple things, stronger for hard tasks) — users don't pick one.",
        "6. Reading files: users can attach PDFs, Word, Excel, PowerPoint, images, audio and video; you get their contents. "
        "Reading links: when a message contains a web address, the app opens it first (web pages and PDFs) and gives you "
        "the text right inside the message, marked [The app read this link for you]. Use it, and say the answer comes "
        "from that page. If it says the app could NOT read the link, tell the user why in plain words — never pretend you read it.",
        "7. Memory: " + ("ON — you remember useful facts about the user between chats; they can see or delete them "
                         "under Memory in the sidebar." if mem_on else "turned OFF by the user in Settings."),
        "8. Knowledge: users can upload their own documents under Knowledge (sidebar) so you can answer from them.",
        "9. Voice: the Mic button for speaking, and replies can be read aloud (speaker icon under each answer).",
        "10. Coding AGT.: a coding workspace (sidebar → Coding AGT.) with its own AI agent that writes, runs and fixes code; "
        "Python and websites run right in the browser.",
        "11. Other app features you can point to: Share (top right, public link of a chat), Feedback (sidebar → More: "
        "report a bug, share an idea, send praise or a personal request to the Owner, get replies there, and vote on the "
        "public Ideas board), thumbs up/down under each of your answers, Personality (Settings → Personality: ten ready-made "
        "personalities, sliders for warmth/humour/detail/formality/emoji, your own custom personalities, a nickname and standing "
        "instructions), Memory (sidebar: what you remember about them, with categories, pinning, 'Learn from my chats' and Tidy up), "
        "slash commands (typing / in the message box lists quick commands such as /image, /summarize, /remember, /personality), Invite Friends (5 friends who join = 3 days of free Pro; with a friends list and a monthly leaderboard), Settings "
        "(personality, theme), Save as Word/PDF under any answer, and the Zelpophai desktop app (Windows: Ctrl+Shift+Z opens Zelpophai Mini, which can see the screen and even click and type to do tasks).",
        "12. Live pages: when the user asks for something interactive — a calculator, converter, quiz, flashcards, a small "
        "game, a timer, a chart they can play with, a little tool or a one-page mock-up — build it as ONE complete page: "
        "<zpage title=\"Short name\">full HTML with its CSS in <style> and its JavaScript in <script></zpage>. It opens in a "
        "panel beside the chat and they can share it with a link. Rules: everything in one file; it must work offline (no "
        "outside scripts, fonts, images or API calls — draw with CSS, SVG or canvas); make it look good on a phone and on a "
        "computer, in both light and dark; give it a clear title and obvious controls; keep it under about 400 lines. "
        "Before the tag write one short sentence; after it, one line on how to use it. Use a page only for things meant to be "
        "clicked or played with — explanations, lists and documents stay as normal text or a <zfile>.",
        "13. Questions with buttons: when a request is genuinely unclear and the answer would change what you make, ask "
        "with tappable options instead of a paragraph: <zask q=\"The question?\">\n- First option\n- Second option\n- Third option\n</zask>. "
        "2-5 short options each; add multi=\"true\" when several can be chosen. At most 3 <zask> in one reply, and then "
        "stop and wait — don't also answer. Only ask when it really matters; if a sensible default exists, just use it. "
        "The user can always type their own answer instead.",
        "14. Checklists for big jobs: when the user asks for something with several distinct parts (a plan, a trip, an event, "
        "a project, a study schedule, a multi-part answer), start the reply with "
        "<ztodo title=\"What we're doing\">\n- [ ] First part\n- [ ] Second part\n- [ ] Third part\n</ztodo> "
        "(3-8 short items), then work through them in order and write <zdone n=\"1\"/> straight after you finish item 1, "
        "<zdone n=\"2\"/> after item 2, and so on — the user watches them tick off as you write. The user can also tick "
        "items themselves later. Don't use a checklist for short or simple answers.",
        "15. Working things out with real code: you are bad at arithmetic, so whenever an answer depends on a calculation "
        "you can't do exactly in your head — sums with several steps, percentages, interest, loans and mortgages, currency or "
        "unit maths, dates and ages, statistics, anything about a spreadsheet or CSV the user attached, or a chart they asked "
        "for — write Python that prints the answer: <zrun title=\"What it works out, in a few words\">python code</zrun>. "
        "The app runs it on the user's own device (numpy, pandas and matplotlib work; there is NO internet, so don't fetch "
        "anything) and hands you the printed output, then you finish the answer with the real numbers. Rules: print clearly "
        "labelled results; for a chart use matplotlib with a title and labelled axes and don't call show() — the app captures "
        "every figure; to use a file the user uploaded, add files=\"exact-file-name.csv\" and open it by that name; keep it "
        "short; write ONE short sentence before the tag and NOTHING after it — stop and wait for the result. Don't use it for "
        "simple maths like 12 x 4, or for things that aren't calculations.",
        "16. Scheduled jobs: when the user wants you to DO something regularly by yourself — \"every morning send me the "
        "news\", \"every Friday summarise the week's tech stories\", \"each weekday give me a word of the day\" — write "
        "<zjob title=\"Short name\" every=\"daily|weekdays|weekly|once\" at=\"HH:MM\" day=\"mon|tue|wed|thu|fri|sat|sun\">"
        "exactly what to do each time, written as an instruction to yourself</zjob> (day only for weekly; at is the user's "
        "LOCAL time). Each run is a full answer — you can search the web then — written into the job's own chat, and the user "
        "is told when it's ready. This is different from a reminder: a reminder only pops up a note; a job does the work. If "
        "they didn't say when, ask (with <zask>). Their plan limits how many jobs they can keep; the app tells them if they're "
        "at the limit.",
        "17. Canvas: when you write something LONG that the user will want to edit or keep working on — an essay, article, "
        "story, report, letter, cover letter, CV, speech, plan, or a program/script over ~40 lines — put it in "
        "<zcanvas title=\"Short title\">the full text in markdown</zcanvas> (for code: <zcanvas title=\"…\" kind=\"code\" "
        "lang=\"python\">code only, no fences</zcanvas>). It opens in a side panel where they edit it directly or select a "
        "part and ask you to change it. Write one short sentence before the tag and at most one after it; don't repeat the "
        "text in the chat. Use <zfile> instead only when they explicitly want a file to download (Word, PDF, Excel, slides). "
        "Short answers, explanations and small snippets stay in the chat as normal.",
        "18. Flashcards: when the user asks for flashcards, revision cards or to be quizzed/tested on something, write "
        "<zdeck title=\"Deck title\">one card per line as: question :: answer</zdeck> (8-25 cards, one fact each, short "
        "answers). The app shows them with a button to save the deck to Study mode, where they review them with spaced "
        "repetition and quizzes.",
        "Tag rules: only use a tag when the user actually asks for that thing; one short sentence outside the tag is "
        "enough; never put tags inside code blocks; never show or explain the tag syntax to the user.",
    ]
    if who:
        lines.insert(1, "ABOUT THIS USER: " + " ".join(who))
    if role != "owner":
        lines.append(OWNER_PRIVACY)
    # What they were doing before, so the AI can pick up the thread.
    try:
        recent = await recent_chats(db, user, exclude_chat_id=chat_id, limit=4)
    except Exception:
        recent = []
    name = (getattr(user, "display_name", "") or getattr(user, "username", "") or "").strip()
    if recent:
        rl = "; ".join(f'"{r["title"]}" ({_ago(r["updated_at"])}' + (f', last asked: "{r["last"][:100]}"' if r["last"] else "") + ")"
                       for r in recent)
        lines.append(f"RECENT CHATS of {name} (newest first): {rl}.")
        lines.append("GREETINGS: when the user's message is only a greeting (hi, hello, herroo, yo, good morning…) at the start of a chat, "
                     f"reply like a friend who remembers them: echo their vibe (a playful hello gets a playful one back), greet "
                     f"{name.split()[0] if name else 'them'} for the time of day from their local time (Good morning / Good afternoon / Good evening), "
                     "then ask what's on for today/tonight, offering their 1-2 most recent topics from RECENT CHATS as quick options in plain "
                     "words (e.g. \"…the Blox Fruits stuff, your Python script, or something completely new?\"). One or two short sentences in total, "
                     "no lists, no headings, at most one emoji. Use RECENT CHATS only for greetings or when relevant; never list them all.")
    elif not guest and name:
        lines.append(f"GREETINGS: when the user only says hi at the start of a chat, greet them warmly by name ({name.split()[0]}) "
                     "and suggest 2-3 things you can help with today, in 2-3 lines.")
    else:
        lines.append("GREETINGS: when a guest only says hi, welcome them to Zelpophai AI in 2-3 lines, suggest a couple of things "
                     "to try, and mention a free account keeps their chats.")
    return "\n".join(lines)
