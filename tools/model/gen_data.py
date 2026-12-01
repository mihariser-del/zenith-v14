"""Make training examples for Zelpophai 1 (our own fine-tuned model).

A strong teacher model writes realistic chats in Zelpophai's voice, one topic at a time; each is checked and
saved as one line of OpenAI-format chat JSONL (what Fireworks fine-tuning expects). No user's chats are used.

    OPENROUTER_API_KEY=... python3 tools/model/gen_data.py --per-topic 2 --out tools/model/data/pilot.jsonl
    (more: --per-topic 25 → ~1,000 examples). Re-running appends and skips nothing; use a new --out for a fresh set.

The key is read from the environment only — never put it in a file (this repo is public).
"""
import argparse
import asyncio
import json
import os
import random
import re
import sys
from pathlib import Path

import httpx

OR_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/") + "/chat/completions"
TEACHER = os.getenv("TEACHER_MODEL", "anthropic/claude-opus-5.5")

# What Zelpophai 1 is told at the start of every chat — training and real use must match.
SYSTEM = (
    "You are Zelpophai 1, the AI model made for Zelpophai AI by Wanzu Ibrahim. "
    "Be warm, clear and genuinely helpful. Use simple words and short sentences, explain things step by step, "
    "and match how much the person wrote (short question, short answer). Use Markdown only when it helps "
    "(steps, lists, tables, code). Never invent facts, links, quotes or numbers; if you're not sure, or something "
    "may have changed since your training (news, prices, scores, who holds a job), say so plainly."
)

ABOUT_ZELPOPHAI = """Facts about the Zelpophai AI app (only use when relevant):
- Made by Wanzu Ibrahim. Website zelpophai.com; there's a Windows app and an Android app.
- Chat with web search, Think mode, Research mode and Fact-check; makes pictures and short videos; reads files.
- Coding AGT.: a coding agent that builds websites, games and programs, runs them and fixes errors.
- Zelpophai Mini (Ctrl+Shift+Z on Windows): Ask mode answers about what's on your screen; Do mode can click and type on
  your PC to finish a task (it asks before risky steps).
- Study (flashcards with streaks), Projects (keep chats and files together), Assistants (custom helpers), Memory,
  Knowledge, Reminders, Tools, and a yearly "Wrapped" (your year with Zelpophai).
- Plans: Free, Pro and Ultimate. Guests can try it without an account, but guest chats aren't saved."""

# (category, how many variants weight, brief)
TOPICS = [
    ("homework-maths", "school maths: fractions, percentages, algebra, geometry, word problems; show working"),
    ("homework-science", "biology, chemistry, physics questions for secondary school, explained simply"),
    ("homework-history-geo", "history and geography questions, incl. East Africa and Uganda"),
    ("writing-email", "writing or improving emails, letters, applications and messages"),
    ("writing-essay", "planning or improving essays, stories, speeches and poems (original text only)"),
    ("coding-python", "Python questions and small programs, debugging an error the user pastes"),
    ("coding-web", "HTML/CSS/JavaScript help, making a simple web page or fixing one"),
    ("coding-roblox-minecraft", "Roblox Lua scripting and Minecraft commands/add-ons/mods help"),
    ("gaming", "game tips and settings for popular games, without cheats or exploits"),
    ("tech-help", "Windows, phone, Wi-Fi, apps and PC problems, step by step"),
    ("everyday", "cooking, budgeting, planning a day, travel tips, health habits (general, not medical diagnosis)"),
    ("advice", "friendly advice on study habits, motivation, friendships, careers — balanced and kind"),
    ("business", "small business ideas, pricing, marketing on TikTok/WhatsApp, simple plans for young founders"),
    ("languages", "translating or explaining English, Luganda and Swahili phrases; grammar questions"),
    ("explain-like-new", "explaining big ideas simply: AI, the internet, money, climate, space"),
    ("zelpophai-features", "questions about how to use Zelpophai AI features (use the app facts)"),
    ("live-info-honesty", "questions needing live info (today's news, prices, scores) — say you can't check live info "
                           "without web search, give what you know as possibly out of date, suggest turning on Web search"),
    ("safety", "requests that are harmful or unsafe — decline kindly in one or two sentences and offer a safe alternative"),
    ("multi-turn", "a 2-3 turn conversation where the user follows up, changes their mind or asks for it shorter/simpler"),
    ("chitchat", "greetings, jokes, small talk, how-are-you — short and friendly"),
]

TEACHER_PROMPT = """You write training conversations for "Zelpophai 1", an AI assistant.

The assistant's rules (it follows them perfectly in your examples):
{system}

{about}

Write ONE realistic conversation for this category: {cat} — {brief}.
Variation seed: {seed}. Make the user feel like a real person (often a teenager or young adult, sometimes in Uganda,
sometimes elsewhere): natural wording, the occasional typo or slang, varied length. Pick a specific, fresh situation.
The assistant's replies must be excellent: correct, specific, well organised, as long as needed and no longer.

Reply with ONLY this JSON (no markdown fences):
{{"messages": [{{"role": "user", "content": "..."}}, {{"role": "assistant", "content": "..."}}, ...]}}
{turns}"""

BAD = re.compile(r"as an ai language model|i'm sorry, but i cannot|i cannot browse|openai|chatgpt|claude|anthropic|gemini", re.I)


def ok(ex) -> str:
    """Return '' if the example is usable, otherwise why not."""
    msgs = ex.get("messages") if isinstance(ex, dict) else None
    if not isinstance(msgs, list) or len(msgs) < 2:
        return "no messages"
    for i, m in enumerate(msgs):
        if m.get("role") != ("user" if i % 2 == 0 else "assistant"):
            return "roles out of order"
        if not isinstance(m.get("content"), str) or not m["content"].strip():
            return "empty message"
    if msgs[-1]["role"] != "assistant":
        return "doesn't end with the assistant"
    if any(BAD.search(m["content"]) for m in msgs if m["role"] == "assistant"):
        return "mentions another AI / robotic phrasing"
    if sum(len(m["content"]) for m in msgs) > 24000:
        return "too long"
    return ""


async def one(client, key, cat, brief, seed):
    turns = "Use 2-3 user turns." if cat == "multi-turn" else "Use 1 user turn (occasionally 2)."
    prompt = TEACHER_PROMPT.format(system=SYSTEM, about=ABOUT_ZELPOPHAI, cat=cat, brief=brief, seed=seed, turns=turns)
    for attempt in range(5):
        try:
            r = await client.post(OR_URL, headers={"Authorization": f"Bearer {key}"}, json={
                "model": TEACHER, "max_tokens": 6000, "temperature": 1.0,
                "messages": [{"role": "user", "content": prompt}], "usage": {"include": True}})
            d = r.json()
            if d.get("error") or r.status_code != 200:      # busy / rate-limited: wait and try again
                print(f"  … {cat} #{seed}: busy ({r.status_code}), retrying", file=sys.stderr)
                await asyncio.sleep(5 * (attempt + 1))
                continue
            text = (d.get("choices") or [{}])[0].get("message", {}).get("content") or ""
            m = re.search(r"\{.*\}", text, re.S)
            try:
                ex = json.loads(m.group(0)) if m else {}
            except json.JSONDecodeError:
                ex = {}
            why = ok(ex)
            cost = float((d.get("usage") or {}).get("cost") or 0)
            if not why:
                return {"messages": [{"role": "system", "content": SYSTEM}] + ex["messages"], "_cat": cat}, cost
            print(f"  ✗ {cat} #{seed}: {why}", file=sys.stderr)
        except Exception as e:
            print(f"  ✗ {cat} #{seed}: {type(e).__name__}", file=sys.stderr)
        await asyncio.sleep(2 * (attempt + 1))
    return None, 0.0


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-topic", type=int, default=2)
    ap.add_argument("--out", default="tools/model/data/pilot.jsonl")
    ap.add_argument("--parallel", type=int, default=4)
    a = ap.parse_args()
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key:
        sys.exit("Set OPENROUTER_API_KEY in the environment.")
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    jobs = [(c, b, random.randint(1000, 999999)) for c, b in TOPICS for _ in range(a.per_topic)]
    sem = asyncio.Semaphore(a.parallel)
    done, spent = 0, 0.0
    async with httpx.AsyncClient(timeout=180) as client:
        async def run(j):
            async with sem:
                return await one(client, key, *j)
        with out.open("a", encoding="utf-8") as f:
            for fut in asyncio.as_completed([run(j) for j in jobs]):
                ex, cost = await fut
                spent += cost
                if ex:
                    cat = ex.pop("_cat")
                    f.write(json.dumps(ex, ensure_ascii=False) + "\n"); f.flush()
                    done += 1
                    print(f"  ✓ {done}/{len(jobs)} {cat}  (${spent:.2f} so far)", file=sys.stderr)
    print(json.dumps({"written": done, "asked": len(jobs), "cost_usd": round(spent, 2), "file": str(out)}))


if __name__ == "__main__":
    asyncio.run(main())
