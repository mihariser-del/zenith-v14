from contextlib import asynccontextmanager
from fastapi import FastAPI, Request, Depends, HTTPException
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, PlainTextResponse, Response
from pydantic import BaseModel

import os
import re
import time
import secrets
import asyncio
from datetime import datetime, timezone, timedelta
os.makedirs("uploads", exist_ok=True)

from database import init_db, get_db
from auth import router as auth_router, get_current_user_from_cookie, is_owner, _server_fingerprint
from chats import router as chats_router
from memories import router as memories_router
from user_settings import router as settings_router
from knowledge import router as knowledge_router
from search import router as search_router
from files import router as files_router
from generate import router as generate_router
from security import router as security_router
from codeexec import router as codeexec_router
from codeagent import router as codeagent_router
from miniagent import router as miniagent_router
from showcase import router as showcase_router
from vault_api import router as vault_router
from appdist import router as appdist_router
from image import router as image_router
from video import router as video_router, _resume_unfinished as _resume_videos
from feedback import router as feedback_router, vault_router as feedback_vault_router
from persona import router as persona_router
from emailcheck import router as email_router
from invites import router as invites_router
from staff import router as staff_router
from announcements import router as announcements_router
from billing import router as billing_router
from google_auth import router as google_router, page_router as google_page_router
from system_stats import router as system_router
from analytics import router as analytics_router
from global_controls import router as global_controls_router
from personality import router as personality_router
from audit import router as audit_router

REFERRAL_REQUIRED = 5  # referrals needed for Pro reward
REFERRAL_PRO_DAYS = 3  # days of Pro granted per reward

VERSION = "26.8.1"

# User-facing changelog: what actually matters to normal users (benefits, no internals).
USER_CHANGELOG = [
    "26.8.1 Staff: the Vault no longer has a fixed address. After your PIN, Zelpophai creates a private session token and opens the Vault at a one-off link that only works for you, runs out after 12 hours, and is thrown away when you go back to Zelpophai. zelpophai.com/vault no longer exists.",
    "26.8.0 Ads on the Guest and Free plans: now and then a labelled \"Sponsored\" card shows under a reply, picked to match what you asked about (ask about a PC setup, see a PC setup ad). Your chats are never sent to advertisers, and there are no ads on sensitive topics. Ran out of messages? Watch a short 15-second ad for +10 more (up to 3 times a day). Pro, Ultimate and Friends never see ads.",
    "26.7.31 Mini now opens apps only from the Start menu or from files (File Explorer, or a program it found on your PC). The Run box (Win+R), Command Prompt, PowerShell and Windows Terminal are blocked — if Mini tries them the step is refused and it's told to use the Start menu instead.",
    "26.7.30 Mini switches between apps properly now (Windows app 1.7.1): bringing a window to the front uses a much stronger method and Mini checks it really worked, so it no longer thinks Notepad is in front when it isn't, wanders around minimising windows, or types into the wrong app. It can also tell when an app is on another virtual desktop. Fixed: typing a name into the Run box (e.g. notepad) then Enter no longer breaks.",
    "26.7.29 Mini is much faster at writing: longer text and lists are now put in all at once (pasted in exactly, then whatever you had copied is put back) instead of typed line by line — so \"open Notepad and write a to-do list\" takes about 3 steps instead of 20+, with no missing letters. It also does more per step and stops re-checking things that already look right.",
    "26.7.28 Mini is better at long requests with several parts (\"open Roblox, join my last game, then message Sam on Discord\"): plans can have up to 15 steps (one per part), it keeps a running summary of the whole task so early parts aren't forgotten, it can note things it reads (a code, a link, a name) and use them later, it only ticks a step off once it can see it's done, and it asks any yes/no questions for risky parts at the start so the rest runs without stopping. Mini's saved chats now live in a \"Mini Agent\" project (open Projects) instead of the chat list, and the chat list is bigger: the tools above it can fold into one row of icons (it does this by itself on smaller screens).",
    "26.7.27 Mini (Do mode) on Windows: apps it opens are now brought to the front, even when Chrome or other windows are in the way, and it can bring any open app forward when it's hidden. It can also find programs that aren't in the Start menu — like a game that's just an .exe in a folder (e.g. \"open Forza Horizon\") — by searching your Desktop, Downloads, Documents, Program Files and game folders on every drive, then start it. Needs the Windows app 1.7 (it updates itself).",
    "26.7.26 Mini (Do mode) handles problems much better: it no longer stops to say \"I couldn't work out the next step\" — if it has trouble it looks again, tries a backup AI, and keeps going. It now closes pop-ups, waits for downloads and pages, brings the right window forward, tries a different way when something fails twice, and only asks you as a last resort (and then says exactly what it needs). A busy AI or a dropped connection is retried automatically instead of ending the task.",
    "26.7.25 Coding AGT. now runs on Anthropic's best models. Pick from the model menu: Claude Fable 5.2 (the most capable — Ultimate), Claude Opus 5.5 and Claude Sonnet 5.5 (Pro and Ultimate), GPT-6 Sol, or Fast. It starts on the best model your plan includes.",
    "26.7.24 Coding AGT. got a big upgrade: it thinks harder and can work through bigger jobs (up to 100 steps), checks every file it writes straight away for mistakes, looks over websites it builds like a person would (missing files, broken images, things running off the screen, an empty page), reviews its own changes before it says it's done, and won't finish without running and checking its work. If an edit doesn't match, it now sees exactly where it went wrong and fixes it, and long answers carry on by themselves instead of asking you to type \"continue\". Websites it builds also aim for a properly designed, phone-friendly finish.",
    "26.7.23 Fixed Wrapped on shorter screens: every card now fits fully in the window (no more titles running into the top bar or stats cut off at the bottom), the pictures card shows up to 6 pictures when there are other things to show, and the keyboard tips hide when there's no room.",
    "26.7.22 Wrapped, rebuilt: it starts with a game (guess how many messages you sent), shows your rank among everyone, a calendar of every day you showed up, a 24-hour clock of when you chat, your year in ONE word, your big themes and three funny awards picked by Zelpophai from your chats, the song of your year on a spinning record, and a wish for next year. Each card has its own moving colours and animations, there's soft background music (press M or the speaker to mute), and the picture you save or share looks much better.",
    "26.7.21 New: Your year with Zelpophai (Wrapped) — a set of colourful story cards with how many messages you sent, the days you showed up and your longest streak, your busiest month and hour, your chat personality (Night Owl, Early Bird…), your top topics and biggest chats, your very first message, the pictures you made and your favourite features. The last card can be saved as a picture or shared. Open it from your account menu, type /wrapped, or tap the card that appears at the end of the year.",
    "26.7.20 Fixed: the \"What's new\" list could fail to load after the last few updates. Full system check: every page and feature tested for the Owner, signed-in users, guests and visitors — no other errors found.",
    "26.7.19 Just start typing — you no longer need to click the message box first. On a computer it's ready as soon as the app opens. Vault lock screen: type your PIN straight away without clicking the box.",
    "26.7.18 Vault unlock: no more zooming — after a correct PIN the dots turn green and the Vault opens with a quick fade.",
    "26.7.17 The Vault entrance film has been removed — after your PIN, the Vault opens straight away.",
    "26.7.16 All guest chats saved before the last update have now been deleted.",
    "26.7.15 Guest chats are no longer saved: each new visit starts fresh, logging out deletes them, and leftovers are cleared after an hour. Vault film: the Zelpophai Station shot is now high quality — a sharper station that slowly turns, a real photographic planet and a crisp Milky Way.",
    "26.7.14 Vault film: press Space (or Esc) to skip it at any time. Vault film: the original Zelpophai Station is back for the approach and door opening. Vault film: a new ending — you dive into the ring of light, then a 'Vault Unlocked' card welcomes you back before the Vault opens.",
    "26.7.13 Vault film: only one Zelpophai Station now — after the jump you see the real station above its planet, drift towards it, then dive straight into its glowing hub. That opens into a new wormhole: a twisting tunnel whose walls are made of real galaxies and nebulae, with rings of light rushing past and a bright light at the far end, which delivers you onto the command deck. The glitch cut from the PIN into the film now lasts about twice as long. And it runs much more smoothly: the film was drawing up to six million pixels every frame on high-resolution screens; it now works to a fixed budget, keeps lowering the resolution automatically if your computer can't keep up, and uses a lighter light-ray effect and fewer page updates while it plays",
    "26.7.12 Vault film: entering the right PIN now glitch-cuts into the film — the screen tears apart into flashes of real pictures (a biometric scanner, the vault lock opening, circuits lighting up, the station) with ACCESS GRANTED / DECRYPTING flickering through and a burst of digital sound, then cuts to black. Dropping out of hyperspace now cuts to a real wide shot of Zelpophai Station above its planet with the sun flaring behind it, pushing in on the glowing hub before flowing into the approach to the entrance. The ascension pictures are clearer (mostly true colour, gentler zooms and spins, shorter glitches), and the captions are Zelpophai's own: ZELPOPHAI COMMAND, ZELPOPHAI CORE, DECRYPTING — BREAKING THE ZELPOPHAI SEAL, and ASCENDING TO ZELPOPHAI",
    "26.7.11 Removed the odd bleating sound at the very start of the Vault film's soundtrack — it now starts in silence and the music comes in cleanly",
    "26.7.10 Vault film: it now opens on a real orbital sunrise — the night side of a planet with its city lights, the sun breaking over the horizon and flaring into the jump to light speed. The command deck comes alive with holographic screens on the glass: a status bar, a target lock that scans the planet and locks on, the station's orbit, a VAULT STATUS panel counting up the Vault's real numbers (members, online now, messages and new members in the last 24 hours), a LIVE FEED typing out what's actually happening, and a radar with a blip for each person online. And the ASCENSION part is different every time: random extra cuts between the beats, three different real pictures (prism tunnel, shattering crystal, neon frames) in random order, each zooming in or out, spinning, mirrored and recoloured at random, with the odd inverted or white flash frame",
    "26.7.9 Vault film polish: the light-speed jump after your PIN now draws clean, even streaks (no more long stray lines shooting across the screen), the rainbow ASCENSION tunnel and the white tesseract room are no longer washed out, and moving from the PIN page into the Vault no longer flashes a black frame and a mismatched picture — the film now dips smoothly to black and the Vault fades in from black",
    "26.7.8 The Vault entrance film now uses your full, uncut soundtrack (about 37 seconds) and follows the original video shot for shot. After the command deck it goes on to a white tesseract void with golden light beams, the SEVERED glitch, a rainbow prism tunnel cut on every beat (ASCENSION), a spinning rainbow ring and a white-out — and ends, like the original, in a folded city hanging overhead above a ring of light, with ZELPOPHAI VAULT and your name in the same chapter-card style. All of it on real pictures. It also runs much more smoothly: the whole film is now prepared while you type your PIN, the glitch effects no longer stall the graphics card, the background stops animating under the film, and the dashboard is drawn behind a calm shot instead of during the jump",
    "26.7.7 Vault entrance: each PIN digit now makes a short sci-fi chirp that rises in pitch as the PIN fills (with a soft blip for delete, a bright confirm when it's right and a low buzz when it's wrong). When the PIN is accepted the stars rush outwards and the card flies away into them as the film dissolves in, and at the end the film's last frame drifts towards you and melts away while the Vault dashboard eases into focus. The digit sounds follow the film's mute and volume setting",
    "26.7.6 The Vault film now ends on an epic opening: in the command centre the title ZELPOPHAI VAULT assembles letter by letter out of light from the centre outwards while a lens flare draws across it; then, on the music's swell, the sun rises over the planet in the window with light shafts pouring through, a shockwave and a shine roll across the title, and your name and role settle in beneath it",
    "26.7.5 The Vault entrance film looks far more cinematic: a glittering golden galactic band and drifting golden dust that blurs out of focus as it passes the camera, light shafts streaming from the brightest light (the hyperspace core, the station's glowing entrance, the tunnel), a film-style colour grade with deep blue shadows and warm highlights, subtle lens fringing, vignette and fine film grain, a softer flash so detail isn't washed out, and a crisp ZELPOPHAI VAULT title in a classic cinematic typeface on the final shot",
    "26.7.4 Fixed: Zelpophai sometimes told people with unlimited videos (like the Owner and staff) that video wasn't available on their plan. It now knows they can make videos with no daily limit",
    "26.7.3 Fixed: while a file you attached is uploading, the send button now shows one neat spinner in its centre instead of a spinner squashed next to the arrow, and if an upload stalls for 3 minutes it stops and tells you instead of spinning forever",
    "26.7.2 The Vault entrance film now moves with the music like the original video: the stars cut in on the first hit, hyperspace kicks in on the next cut, the screen tears apart into a rainbow glitch as the music goes silent, and you drop out beside the station the instant it comes back, with ASCENSION on screen. Through the fast part every hit flashes the light and punches the camera, the entrance opens and you fly into the tunnel on the beat, and the command centre, your welcome and your name each arrive on their own musical moment",
    "26.7.1 The Vault entrance film now plays your own soundtrack. It's lined up with the pictures: the music's sudden silence lands just before you drop out of hyperspace, the quiet moment on the command-centre reveal, and the swell on your name, then it fades into the dashboard. If the track can't load, the built-in music plays instead",
    "26.7 Cosmic Ascension: entering the Vault is now a cinematic space journey. After your PIN is accepted the screen fades to black, a deep starfield with galaxies and a violet nebula appears, the camera accelerates and jumps to hyperspace, you drop out beside a giant orbital station carrying the Zelpophai emblem, its entrance opens, you fly through the docking tunnel and arrive in a command centre overlooking a planet, where it says WELCOME TO THE VAULT with your name and role — then it fades straight into the dashboard. About 16 seconds, with an original soundtrack timed to the pictures. There are buttons to mute, change the volume, go full screen and skip (Esc also skips). It adjusts its quality for slower computers, plays a short still version if your device asks for reduced motion or can't do 3D, and it can no longer play twice or reload the page by accident",
    "26.6.11 Vault cutscene upgrade: a new vault door picture that's fully in view (nothing cut off) and actually spins to unlock, with a glowing light racing round its rim; colourful pixel-block glitches that tear across the screen at the big moments; a much denser, brighter hyperspace rush with a blazing white core; and a new glitchy, digital soundtrack — chattering data, a rising build, stutters on ACCESS GRANTED, ratchets as the door spins, a sudden silence, then an impact and a shimmering rush",
    "26.6.10 The Vault unlock cutscene now uses real pictures and lasts about 7 seconds: a huge steel vault door with glowing lights floats in while a laser scans it and the security console runs its checks, ACCESS GRANTED slams in, the big locking wheel turns with heavy clunks, the door splits open onto a glowing high-tech vault corridor, and you fly down it into the Vault. Click or press Enter to skip",
    "26.6.9 The Vault's own lock screen now has the same living look as the sign-in screen (moving aurora, starfield, glass card, clock). And unlocking the Vault now plays a sci-fi cutscene: a security console runs its checks, ACCESS GRANTED slams in with a glitch, the bolts on a giant round vault door pull back, the door splits open in a blast of light and you shoot through hyperspace into the Vault — with sound. Click or press Enter to skip it",
    "26.6.8 Christmas snow: the snow along the bottom of the screen now melts away instead of building up for good, and you can swipe or tap it away too. Snow on the typing box and buttons now thins out smoothly before the rounded corners instead of ending in a cut-off edge. And the Vault sign-in screen has come alive: a moving aurora, a starfield that links up around your pointer, a glass card with a glowing border, a spinning ring around your initial, a live clock and greeting, and PIN dots that light up as you type, shake red on a wrong PIN and flash green as the Vault opens",
    "26.6.7 Christmas theme: the snow looks real now. Among the soft falling specks there are real six-armed ice-crystal snowflakes that turn and tumble and catch the light as they fall (the closest ones slightly out of focus, like a camera), and the snow lying on the typing box, buttons and sidebar has real powder-snow grain, soft blue shadows and tiny sparkles that glint as the light catches them",
    "26.6.6 The \"Welcome back\" card is gone from the new-chat screen — instead, just say hi and Zelpophai greets you for the time of day and offers to pick up what you were last doing (\"Good evening! What's on tonight — your Python script, Blox Fruits, or something new?\"). The Christmas welcome screen now always fits on your screen with no scrolling, the Christmas countdown sits in the middle of the chat area, and the sidebar's bottom buttons no longer overlap your name on shorter windows",
    "26.6.5 Christmas theme: the new-chat screen is now a Christmas card — a glowing red Z in a Santa hat, \"Merry Christmas, <your name>!\" in gold, a pine garland with a red bow and golden bells, and glowing red, green and gold Christmas idea buttons. Your welcome-back card sits just below. Also fixed: the snow on the sidebar's bottom buttons overlapped the chat list above it",
    "26.6.4 Fixed: after scrolling, the snow on the greeting card could stay behind and sit across the middle of the card. Snow now follows everything it lies on as you scroll, and hides when that part is scrolled out of view",
    "26.6.3 Christmas theme: the sidebar is now themed too — see-through frosted glass with a red glow, a holly sprig, and snow resting on its panels. The garland no longer hides the chat's top buttons (model, Invite, Share), and the countdown and baubles stay out of your messages. And the snow is real now: it lies in uneven, lumpy drifts with icicles of different lengths on the typing box, New Chat, the greeting card and the sidebar — swipe across it quickly or tap it to knock it off (it tumbles down and piles at the bottom), typing shakes a little loose, sending a message knocks a big puff off, and it slowly builds back up",
    "26.6.2 Zelpophai's replies now sit on frosted glass — see-through, with the background (like the Christmas scene) softly blurred behind them, so they look lovely and stay easy to read. And the app downloads now have the version in their name, e.g. Zelpophai-Setup-V1.6.1.exe and Zelpophai-V1.3.0.apk",
    "26.6.1 The Christmas theme now uses real pictures instead of drawn shapes and emojis: a snowy night with a glowing log cabin, a decorated Christmas tree with presents, mountains and the northern lights behind your chat; a real pine garland with fairy lights along the top and glass baubles hanging from it; a Santa hat on the Z; fresh snow with little icicles on the New Chat button, the typing box and the greeting card; a holly sprig; and real pictures on the Christmas ideas (a present, a card, a roast dinner, a storybook, a wooden advent calendar). Even Santa's sleigh is a real picture now. The scene dims while you're chatting so messages stay easy to read",
    "26.6 Coding AGT. got much smarter and can now work on your PC. It thinks before it acts, reads your files before changing them, follows your project's style, looks things up on the web instead of guessing (you'll see \"Searched the web\"), makes several edits at once, checks its work by running it and keeps going for longer tasks. And in the Windows app (version 1.6.0) press Open a folder: Coding AGT. can then read, create and change the real files in that folder and run things itself — .py, .bat, .ps1, .js and commands like pip install — showing the output as it goes. It only ever works inside the folder you chose, deleted files go to the Recycle Bin, and it asks before running anything (and warns you about anything that looks risky)",
    "26.5.5 Fixed: the browser page for signing in to the app with Google showed the code but no working Continue with Google button",
    "26.5.3 Fixed: Continue with Google did nothing in the Windows and Android apps (Google doesn't allow signing in inside apps, so the result never got back). Now the app opens a Zelpophai sign-in page in your web browser and shows a 4-letter code; check the page shows the same code, continue with Google there, and the app signs you in by itself. Android needs the next app update for this",
    "26.5.2 Coding AGT. now has one look: the code editor uses the same calm colours as the agent, and both follow your Zelpophai light or dark setting (you can still pick a different theme in the editor's settings). And files your code makes while it runs — like a .zip or a Minecraft .mcaddon — now appear with a Download button right under the step that ran it (and in Output), instead of being hidden inside the browser",
    "26.5.1 Downloads for everything the AI builds. In Coding AGT. every file the agent writes has its own download button, the Files panel has Download all (.zip), and a website can be saved as one .html file with its CSS and JavaScript built in, so it works anywhere. In the chat, when an answer has several files you get Download all (.zip) with folders kept, and a web page that uses CSS or JavaScript files from the same answer now previews with them working together, with a One file button too. If a page links to a file that isn't there, you're told which one. Also fixed: pages that wrote their links without quotes (href=style.css) showed without their styling",
    "26.5 A brand-new Coding AGT. You now start with a chat: \"What should we build?\". Describe what you want and the agent works on it step by step while you watch — it makes a plan, looks at your files, writes and edits them, runs the code, reads the result and fixes errors until it works. Choose where code runs (Browser, or This computer in the Windows app), whether it asks before each change (Ask for approval) or just gets on with it (Auto), and Smart or Fast. Every change shows exactly what was added and removed, and a whole task counts as one request. Your past tasks are listed under Recents, the Preview, Files and Output open beside the chat, and the full code editor is one click away",
    "26.4.6 Ask Zelpophai to make a mod, a game, an app, a bot or an .exe and it now builds it right in the chat — every file, complete, with steps to install or run it (for an .exe it writes the program plus a one-click build script). Under the answer you'll see \"Keep building this in Coding AGT.\": one tap opens all those files as a Coding AGT. project, folders and all, where you can run them, fix errors with the coding agent and download everything",
    "26.4.5 Fixed: long files (like a 170-line script) could stop half way and come out broken — Zelpophai now gives code and file requests far more room, and if a file still runs out of space it keeps writing until it's finished. It also now just makes the fix instead of saying \"I can replace that…\" and stopping. Also fixed: \"Open\" on a picture you attached showed a blank \"blocked\" page — it now opens the picture in a new tab",
    "26.4.4 Inside the Windows and Android apps, the \"Get the app\" buttons and links are gone — you already have it (if you open the download page in the app, it tells you the app updates itself). Under the typing box there's now a small reminder: Zelpophai can make mistakes — it's an AI, so check important info. And Zelpophai now carries its copyright notice (© Zelpophai AI, all rights reserved) on every page, in About and in Settings",
    "26.4.3 Full check-up and fixes: clicking a chat in the list sometimes pressed a hidden button (like Pin or Share) instead of opening it — the extra options now live under a small ⋯ menu so the whole row opens the chat. On phones, picking a chat (or Tools, Projects, Assistants or Study) now closes the menu so you can see it. \"Save as Text\" now really saves plain text instead of Markdown. In the Vault, \"Add an admin\" and \"Add helper\" work again",
    "26.4.2 Fixed: the sidebar had grown a dozen tools in one long column, which pushed your chats almost off the bottom of the screen (on many laptops you could only see the word \"Chats\"). The tools now sit two to a row, so your chats get their space back. Also fixed: \"Phone assistant\" was showing on computers — it now only appears in the Android app, where it works",
    "26.4.1 Real snow: the Christmas snow is now soft, round flakes at different distances — close ones bigger, faster and slightly blurred, far ones tiny and slow — drifting on a wind that changes and gusts now and then. Move your mouse (or finger) through it and the flakes swirl away. And it settles: snow slowly builds up along the bottom of the screen and on top of the typing box and the New Chat button, in soft drifts, then melts away bit by bit. Choose Off, Light or Lots in the Advent calendar",
    "26.4 Twelve more tools, all in Tools: Recipe from your fridge (snap a photo or list what you have), Exam revision planner (a day-by-day timetable plus flashcards for each subject), Language lessons (a 10-minute lesson a day with practice, corrections and a streak), Story mode (write a story together chapter by chapter with a picture for each, then download it as a book), Logo & poster maker, CV & job matcher (your match score, a tailored CV and a cover letter), Spreadsheet helper (ask about an Excel or CSV file and get answers and charts), Characters (chat with a pirate, a detective, a dragon or a figure from history), and Rewards (badges, levels and streaks)",
    "26.4 Make music: describe it — \"calm afrobeat for a cooking video\" — and get a 30-second clip or a full song, instrumental or with your own lyrics, to play and download. Free accounts can make 2 a day, Pro 10, Ultimate 30",
    "26.4 Invoices & quotes: fill in your items and get a tidy PDF or Word invoice, quote or receipt with the sums, tax and discount worked out exactly and numbered for you (INV-0001, INV-0002…). Your business details are remembered for next time",
    "26.4 Meeting notes: record a meeting right in Zelpophai or upload a recording (up to 100 MB) and get a summary, the decisions, a to-do list with who's doing what, and the full transcript — open it in Canvas to edit or download",
    "26.4 Save any answer as audio: Save as → Audio (.mp3) reads it aloud in a natural voice and downloads it, to listen to later",
    "26.4 Works offline: if you lose your connection and send a message, it's kept and sends by itself the moment you're back online",
    "26.3 Christmas, better: a countdown to Christmas at the top (tap it), an Advent calendar with a new door every day from 1 December — each with a little fact and something fun to do, like a Christmas card picture, a letter from Santa, a dinner plan or a story to read aloud — plus a warm-up door you can open now. Santa's sleigh flies across the sky now and then (tap it for three baubles), snow has settled on the typing box and the New Chat button, Christmas ideas sit on the new-chat screen, there's a Christmas card maker in Tools, and you can choose how much snow falls: off, light or lots",
    "26.3 Tools (in the menu): Your day — a short morning briefing with your weather, local news, reminders, study cards and budget, which can arrive every morning by itself; Reply writer — paste a message you got and pick from three ready-to-send replies; Budget & spending — plan your month, see what's left and how long until a savings goal, and add spending by snapping a photo of a receipt; Translate; and a Homework helper that gives hints first so you learn it yourself",
    "26.3 Under every answer: 🎚 Level — have it explained again like you're 8, more simply, for an everyday adult, or in expert depth — and 🌍 Translate, which shows the answer in your language right under it. Zelpophai also now always replies in the language you write in",
    "26.3 Shared chats get Poll and Game buttons: ask everyone a question and watch the votes come in, or let Zelpophai host a trivia quiz, Would You Rather, a word chain, 20 questions or a story you write together — it keeps score by name",
    "26.2 Projects: keep everything for one big job together — a business, a course, a trip, a book. Give a project instructions (\"the bakery is in Kampala, prices in UGX\") and add files and notes once; every chat in it knows them, uses the parts that matter for each question, and remembers what was worked out in the project's other chats. Open Projects in the menu, start a new chat inside one, or move any chat in with its 📁 button. Project chats are grouped in the sidebar",
    "26.2 Custom assistants: make your own Zelpophai helpers — a Maths Tutor, a Business Coach, a Language Partner — each with its own instructions, conversation starters and knowledge files. Describe one in a sentence and Zelpophai fills in the form, or start from one of six ready-made examples. Share one by link: friends can add it and chat with it, but can't see or change how it works, and their chats stay private. Open Assistants in the menu",
    "26.2 Canvas: long writing — essays, letters, CVs, stories, reports — and longer programs now open in a side panel instead of a wall of text in the chat. Edit it yourself, or select any part and tap Shorter, Clearer, Fix grammar or type how you want it changed, and only that part is rewritten. Quick buttons change the whole thing (Polish, Shorter, More formal…). Ask in the chat (\"make the ending stronger\") and Zelpophai edits the canvas you're looking at, including your own changes. Every change is kept — go back to any earlier version with 🕘 — and Download gives you Word, PDF or Markdown",
    "26.2 Study mode: turn any topic, your notes or a file into flashcards in seconds, then review them with buttons for Again, Hard, Good and Easy — the cards you find hard come back sooner, the easy ones later, so you remember more with less time. Take quick multiple-choice quizzes from any deck, keep a daily streak, and edit cards yourself. In any chat, ask \"make me flashcards on…\" and save them to Study with one tap. Open Study in the menu",
    "26.1 Talk to Zelpophai together: press 👥 Invite at the top of any chat to get a link. Anyone with a Zelpophai account who opens it joins the chat — it shows up in their sidebar with 👥, they see everything said so far and can write too. Zelpophai answers everyone and knows who said what. New messages from the others appear by themselves within a few seconds, with \"Zelpophai is answering Bob…\" while it replies to someone. Up to 8 people; each person's messages count against their own allowance, and nobody's private memories are used in a shared chat. The person who started the chat can remove people or turn the link off; anyone can leave",
    "26.1 Charts from the calculation engine: ask for a chart, graph or plot of something you want worked out — savings growth, a loan paying down, a budget split — and Zelpophai draws it from the exact numbers, right under the working. Line, bar, area, stacked, pie, doughnut and scatter charts; hover to see each value; Download picture or Download data (CSV) under each one. They look right in light and dark mode and stay there after a reload",
    "26.1 Android app 1.2: say \"Hey Zelpophai\" while your screen is on and the assistant pops up, listening — no button needed. Switch it on in the menu → Phone assistant → step 3. The listening happens only on your phone with a small offline speech model (downloaded once, about 40 MB): nothing is recorded or sent anywhere until it hears its name. It pauses when the screen is off and during calls, and a notification shows while it's on, with a Stop button",
    "26.0 Paste or drop files straight into the typing box: press Ctrl+V to add a screenshot or a picture you copied, or drag pictures, videos and documents anywhere onto the chat. Videos show a little preview, can now be up to 100 MB (screen recordings included), and Zelpophai looks at more moments from them — up to 8 frames from start to finish instead of 3",
    "26.0 A real calculation engine: whenever a question needs maths — loans, interest, investments, percentages, dates, statistics — Zelpophai now works it out on its own calculation engine first, in a fraction of a second, and writes the answer from those exact numbers. You'll see \"Calculating it exactly…\" and then a card with the working. If the first try has a mistake it fixes itself. It also has proper money rounding, so a paid-off balance shows 0.00, not -0.00. Charts and spreadsheets you attach still run in Python on your device",
    "26.0 Zelpophai Mini (Ctrl+Shift+Z on Windows) is much better at doing things for you: it now makes a plan first and ticks it off as it goes, checks after every step that it actually worked (and tries another way if a click missed), and zooms in on small buttons before clicking so it lands in the right place. A task now counts once against your daily Mini allowance, not once per step",
    "26.0 Mini's Ask mode now remembers the conversation for 30 minutes, so you can ask follow-ups about the same screen; the new pencil button starts fresh. Paste or drop a picture into Mini to ask about it, and maths questions about what's on screen go through the calculation engine too",
    "26.0 Windows app 1.5: a small round Zelpophai bubble floats at the edge of your screen — click it to open Mini, drag it anywhere, right-click to hide it (bring it back from the tray menu). Mini also remembers where you put it and how big you made it, and aims clicks using a sharp full-size close-up. The app updates itself",
    "26.0 Android app 1.1: Zelpophai is now a proper phone assistant, like Siri. Make it your phone's assistant and hold the home or power button anywhere: it listens, answers out loud, and does things — set alarms and timers, open apps, call or text someone from your contacts, get directions, switch on the torch. Switch on its Accessibility setting and it can also read what's on your screen and do tasks in your apps for you, step by step, with a \"Zelpophai is working · Tap to stop\" label on top. Also on the app icon (long-press → Talk) and as a Quick Settings tile. Open the menu → Phone assistant to set it up",
    "25.2.1 Fixed: a question that needed both today's facts from the web and real maths — like a loan worked out against the latest inflation figure — got \"I can't compute this right now\". Zelpophai now looks up the facts first, then works out the numbers with real code, with the sources linked",
    "25.2 Scheduled jobs: tell Zelpophai \"every morning at 8, send me the top news\" or \"every Friday, summarise the week's tech stories\" and it does the job by itself, on time, in its own chat — searching the web and all — then lets you know it's ready. See, pause, edit, run or delete them under Reminders → Scheduled jobs, where there are a few ready-made ideas too. Free accounts can keep one; Pro and above more",
    "25.2 Deeper research: the Research button now splits your question into parts, researches every part at the same time, then writes one proper report with each fact linked to its source and a numbered source list at the end. You watch each part tick off while it works",
    "25.1 Answers worked out properly: for sums, money, loans, dates, statistics and charts, Zelpophai now writes a little bit of code and runs it to get the exact number, instead of guessing — AI on its own is often wrong at arithmetic. You see the result (and any chart) in a card, with the code there if you're curious, then the answer in plain words. It runs on your own device, sealed off from your account. Attach a spreadsheet or CSV and it can analyse that too",
    "25.1 Paste a link and Zelpophai reads it: web pages, articles and PDFs, the whole thing, not just what a search turns up. You'll see \"Reading the page…\" while it does. If it can't open a link (a sign-in page, a private address), it tells you why",
    "25.0 Live pages: ask for a calculator, a quiz, flashcards, a timer, a little game or a tool, and Zelpophai builds one that works right there in the chat. Tap Open for a bigger view, Download to keep it, or Share link to send it to anyone — they can use it without an account",
    "25.0 Questions with buttons: when something you ask could go a few ways, Zelpophai now asks with options to tap instead of a paragraph of questions. Pick one and it carries on; or just type your own answer",
    "25.0 Checklists for big jobs: ask for a plan, a trip, an event or anything with several parts, and Zelpophai shows a checklist that ticks itself off as it writes each part. You can tick items yourself afterwards and they stay ticked",
    "24.2 Zelpophai has its own address: zelpophai.com. The old one still works and simply sends you to the new one. You'll be asked to sign in once more on the new address — after that you're remembered as usual. The Windows and Android apps carry on exactly as before",
    "24.1.1 The Christmas look is on now, and stays until 2 January: fairy lights along the top, snow falling past, a moonlit scene of snowy hills and fir trees, holly on the greeting card, and red and gold throughout. Baubles drift down now and then — catch one and it bursts into sparkles, and Zelpophai keeps count. It's being tried out first with a small group, so most people will see it next year. Switch it off any time in Settings → General → Seasonal look",
    "24.0.1 Fixed: making a video said \"internal server error\" even though the video was being made perfectly well — it turned up as soon as you reloaded. Accounts with no daily video limit (yours, Ultimate and staff) hit the error every single time. The same fault was in Coding AGT. Both are fixed, and the video window now says \"no daily limit\" instead of \"null of null videos left today\"",
    "24.0 Zelpophai now sets itself up for you. The first time you open it you're asked two quick questions — what you'll mostly use it for (Work, A bit of everything, Fun and creative, or Learning) and roughly how old you are — and it tailors itself to your answers: how it talks to you, whether festive looks like the Halloween theme appear at all, which tools sit first in the row, and the six starting points on a new chat. Work accounts get a plain, quiet look with no seasonal themes; Fun accounts get Image and Video first and all the playful bits. You can skip the questions, and change your answers any time in Settings → General",
    "24.0 Your age answer is only ever used to keep answers suitable for you, and is never shown to anyone. Under-13 and under-18 accounts get a gentler Zelpophai that won't go near adult subjects",
    "24.0 Fixed: the things you ask Zelpophai to remember were not actually reaching it when it answered. Memory has been quietly broken since version 22.1 — it works properly now",
    "23.3 The typing box is rebuilt. Your words now get the whole width on their own line instead of being squeezed into a narrow gap between the buttons, and the box grows taller as you write. All the tools — Attach, Search, Think, Research, Fact, Image, Video — sit on their own row underneath with their names next to them, and Mic, Talk and Send stay on the right where you expect them. On a phone every tool now fits on screen at once; before, half of them were hidden behind a “…” button",
    "23.2 Your own Security window (in the menu) is rebuilt. It opens with a line telling you whether your account looks fine, then your sign-in history in plain words — \"Signed in · Chrome on Windows · Nigeria · 2h ago\" instead of a wall of code — with wrong passwords marked in red. It also checks a couple of things for you: whether you could get back in if you forgot your password, and whether anyone has been guessing. There's a new \"Sign out everywhere\" button that signs out every other phone, tablet and computer while keeping you signed in where you are. The old version had rows that cut each other off; that's fixed",
    "23.1 Zelpophai now stops people who keep guessing passwords. If someone gets your password wrong too many times from the same place, that place is shut out for a while by itself. Nothing changes for normal use — you'd only notice if you typed your own password wrong over and over",
    "23.0 Zelpophai now tells you when it has been updated. If you're looking at an old copy — which can happen after a wobbly connection, or if you leave the app open for days — a small bar appears at the top saying a new version is ready. Tap Update and it clears the old copy out properly and brings in the new one. Before, a normal refresh (even Ctrl+F5) could quietly give you the old version back",
    "22.9 Zelpophai answers again. The key that lets it talk to the AI had stopped being accepted, which is what caused the \"err:401\" message when you sent anything. If it ever happens again you'll now get a clear note saying Zelpophai can't reach the AI right now and to try again shortly, instead of a code",
    "22.8 You can now see exactly where you stand. Hover your name at the bottom of the sidebar and the card shows what you've used today — messages, pictures, files, videos, Mini tasks and coding requests — with a bar for each and when everything starts again",
    "22.8 Clearer messages when you run out: Zelpophai now tells you what you used up, how long until you can carry on, and when it comes back, instead of a vague \"limit reached\"",
    "22.8 Free accounts now have a real daily message allowance. Before, the app said 60 a day but nothing was actually counted",
    "22.7 Pictures from the web now sit beside the thing they show. Ask something like “what are the common operating systems” and each one gets its own photo next to its heading, instead of a row of photos at the top",
    "22.7 Think mode now shows what Zelpophai is actually doing — working out what you need, the steps it plans to take, searching the web, finding pictures, writing the answer — ticking off as each one finishes. When it's done it folds into “Thought for 6s · 5 steps”, and you can open it again to see the list",
    "22.6 Coding AGT. is now its own app at zelpophai.up.railway.app/code — tapping it no longer flashes the old code box first. New start page where you type what you want to build, a quieter professional look in light or dark, panels you can hide and drag to resize, search in all your files, a command box (Ctrl K), a live preview at phone, tablet or full width, and a status bar. You can install it on your phone or computer as a separate app with its own icon",
    "22.6 Brand-new Knowledge, Files and Reminders windows: collections you can rename and search inside, file pictures and previews with multi-select delete, and reminders with quick times, repeat, snooze and editing",
    "22.6 Voice conversation: tap Talk next to the microphone and just speak. Zelpophai answers out loud sentence by sentence as it thinks, you can cut in any time by tapping the circle or pressing Space, and you can pick the exact voice and speed",
    "22.6 Hover your name at the bottom of the sidebar for a new account card: your plan, how many messages you have left today, a quick theme switch and shortcuts to everything",
    "22.6 More settings: chat width, time on each message, animations on or off, sounds for new replies, read answers aloud, send as soon as you stop talking, what you see when Zelpophai opens, and ask-before-deleting",
    "22.6 Fixed: the sidebar no longer looks broken on tablets and half-size windows",
    "22.5.1 The maintenance screen no longer traps you: it now has a Log out button, so you can leave your account while Zelpophai is paused",
    "22.5 Brand-new Settings: one tidy window with sections down the side — General, Chat, Personality & memory, Voice, Notifications, Account and About. Everything saves by itself as you change it, so there is no Save button any more",
    "New in Settings: pick your theme from pictures, six colours, text size (small, normal, large), answer length and style in plain words, a switch for whether Enter sends your message, 20 voice languages with a Play a sample button, and a notifications page that tells you how to switch them on",
    "New Account page in Settings: change your password, sign out your other devices, see your sign-in history, download all your data as one file, delete all your chats, or delete your account",
    "22.3.1 Fixed: when the team changed your password, tapping \"Show my new password\" said \"Admin only\" instead of showing it. It now shows your new password as it should",
    "22.3 New Log in and Create account page: a cleaner two-panel design with clear labels, a show/hide password button, a password strength hint, clearer error messages, and a tidier Forgot password box. After creating an account you now go straight in — no need to log in again",
    "All pop-ups have a new look: one clean style with clear icons and plain wording for messages from the Owner, maintenance, limits, role changes, password notices, offline, and the small \"Are you sure?\" boxes. They work in light and dark mode, close with Esc, and slide up neatly on phones",
    "22.2 Slash commands: type / in the message box to see quick commands — /image and /video to create, /think, /research and /fact to switch modes, /summarize, /shorter, /simpler, /translate and /fix for quick requests, /remember to save a memory, /personality to change how Zelpophai talks, plus /new, /search, /share and more. Keep typing to filter, Enter to choose",
    "Signing up without an email: if you can't add your email right away, tick \"skip this and add it later\" on the sign-up page. You'll have 7 days to add it inside Zelpophai",
    "22.1.1 Invite rewards are back to normal: every 5 friends who join gives you 3 days of Pro. The bigger reward steps added in 22.1 have been removed",
    "22.1 New Personality studio (Settings → Personality): choose from ten personalities like Friendly, Teacher, Coder, Coach or Comedian, fine-tune with sliders for warmth, humour, detail, formality and emoji, tell Zelpophai your name and a bit about you, write your own personalities, and tap Try it to hear it before you chat",
    "Smarter Memory: memories are sorted into categories, you can pin the important ones, search and edit them, tap Learn from my chats, Tidy up duplicates, download them or forget everything — and Zelpophai now uses the memories that matter for each message",
    "Invite Friends now shows a list of the friends you invited and a monthly leaderboard. The reward is the same as before: 5 friends who join = 3 days of Pro",
    "Every account now needs a real email address so you can always get back in. If yours is missing you'll be asked to add it (you have 7 days), with help if you don't have one. Passwords now need at least 8 characters",
    "Paid plans are marked Coming soon — nothing can be bought yet. Tap Tell me on the Upgrade screen and we'll let you know when they open",
    "22.0 Brand-new Feedback (sidebar → More → Feedback): choose Bug, Idea, Praise, Problem or Personal request, add a star rating and a screenshot, and chat back and forth with the team — you can see when it's Seen, In progress or Done, and you get a notification when they reply",
    "New Ideas board: see what other people have suggested, vote for the ideas you want most, and watch them move to Planned and Done",
    "Rate any answer with a thumbs up or down right under it — if an answer was bad, tell us why in one tap and we use it to make Zelpophai better",
    "21.9 You can now report a shared chat: tap \"Report this chat\" at the bottom of any shared page if something in it shouldn't be there, and the Zelpophai team will take a look",
    "21.8 Smarter answers: Zelpophai now decides by itself when to search the web — you'll see \"Searching the web…\" — and answers with real, clickable sources and a list of the pages it used. It also adds real photos when they help (places, animals, landmarks…)",
    "No more picking AI models: each message automatically gets a fast model for simple things and a stronger one for hard tasks like code, maths and long writing",
    "Zelpophai remembers what you were working on: say hello and it greets you and offers to pick up where you left off, and every new chat now opens with a personal greeting",
    "Zelpophai Mini now logs in and out together with the app — no more restarting after you sign in. Light and dark themes now switch the whole app",
    "Windows app 1.4.0: rebuilt Mini's mouse-and-keyboard control in a way antivirus programs no longer mistake for malware",
    "21.7 The Windows and Android apps now update themselves the moment Zelpophai changes — no waiting for a new app version. If you're in the middle of something you'll see a small Refresh button instead",
    "New Windows installer in Zelpophai's look: one click on Install sets everything up and opens the app, or choose Customize to pick the folder, a desktop shortcut and Start with Windows (Windows app 1.3.0)",
    "21.6 New Privacy Policy and Terms of Service pages, linked across the site. The welcome page now shows real things Zelpophai made — a real Word file you can download, a real image and video, and today's actual news — each with a Try this yourself button",
    "21.5.1 Zelpophai Mini can now open any app on your PC in Do mode — games like Roblox and Minecraft, VPNs, Steam, Discord and more. Just say \"Open Roblox\" (Windows app 1.2.0)",
    "21.5 Zelpophai Mini: in the Windows app press Ctrl+Shift+Z anywhere to ask about your screen — explain, summarise, translate, fix or reply in one tap, select just part of the screen, use what you copied, or speak your question. Switch to Do and Mini can even use your mouse and keyboard to finish tasks for you (it asks first, and Esc stops it). Update the Windows app to get it",
    "21.4.1 Tidier sidebar: the icon row under your chats now has just your main buttons, all the same size, with Feedback, Personal Request, Security, About and Clear history tucked into a neat More (⋯) menu",
    "21.4 Continue a shared chat: open someone's shared conversation and tap Continue this chat — it's copied into your own chats so you can keep asking from where it left off",
    "Better shared pages: answers look just like in the app (code with copy buttons, tables, maths, file cards), plus Copy link and Copy chat",
    "New What's new: short update cards with Try it buttons, a sparkle icon in the sidebar for the full history, and a quick welcome tour for new users. Popups now wait their turn instead of piling up",
    "21.3 New invite page: your friends see \"<you> invited you\", what they get, and can join in one tap with Google. Invite Friends now shows your progress to free Pro step by step, with WhatsApp, Telegram, X and QR-code sharing",
    "21.2 Brand-new Coding AGT.: a real coding workspace with projects, a proper code editor and its own AI agent that writes code, shows you exactly what it changes and fixes errors with one tap. Websites, Python (even charts with pandas and matplotlib) and SQL run right in your browser. Templates, sharing and .zip download included",
    "The Zelpophai app is here for Windows and Android — get it from the new phone icon in the sidebar or zelpophai.up.railway.app/download. Notifications, a Ctrl+Shift+Space quick-ask shortcut, automatic updates, and on Windows Coding AGT. can run your code on your own computer",
    "21.1 Safer sharing: files you attached only show their name on a shared page (never their contents), you can hide your name, and a shared link is a snapshot — new messages stay private until you tap Update link. Shared links now show the chat's real title and a preview in WhatsApp, X and Telegram",
    "21.0 The AI now knows everything it can do — and does it: ask in your own words for a picture, a video or a reminder (\"remind me Friday at 9 to pay rent\") and it just happens, right in the chat. It also knows your plan and what you have left today",
    "New Friend tag: people Wanzu adds as friends get a FRIEND badge, Ultimate-level limits, extra videos and early access",
    "Staff: new Trusted Admin tag with more powers, and the Vault button now always asks for your PIN first",
    "20.9 Sidebar refresh: your most-used tools (Files, Memory, Knowledge, Reminders, Run Code) now sit right under New Chat, and the buttons under your chats are a clean row of icons — hover one to see its name",
    "20.8 Cleaner reading: AI answers now sit on the page like a document instead of inside a box, in a comfortable centred column, with the buttons underneath appearing when you need them",
    "A calmer sidebar: just New Chat, your chats, Upgrade and your name. Tap your name for everything else — Settings, Files, Memory, Reminders, Feedback, Invite Friends, Log out and more. A red dot tells you when something inside needs you",
    "20.7 Real files, done properly: ask for a CV, cover letter, report, slides or a budget and you get a proper Word, PDF, PowerPoint or Excel file with a Preview button, a download, and the text one tap away. Files stay in the chat after you reload and the AI can edit them when you ask",
    "Much better looking slides (dark brand design, columns, tables, speaker notes), Word and PDF files with page numbers, real tables and clean headings, and Excel sheets with proper numbers, money formats and working formulas",
    "Answers look better and stream smoothly: code blocks with copy, download and wrap, tables you can copy or save as CSV, tip and warning boxes, tick lists, maths formulas and tidy source links",
    "New chats name themselves after the first answer, and \"Save as\" lets you download any reply as Word, PDF, Markdown, web page or text",
    "Light mode now uses the new blue design, the same picture prompt now gives a new image each time, and the AI is more honest about news and live facts it can't check",
    "Offline mode was removed — when you lose connection you'll see a simple notice and the chat picks up again when you're back",
    "20.6 AI videos are here: Pro members can turn a sentence into a short video with sound — tap the new Video button or just say \"make a video of...\". Attach a photo and say \"animate this\" to bring it to life",
    "A fresh new look: a brighter blue design across the app, with a glowing message box, cleaner answer cards and a redesigned welcome page",
    "Uploaded files and generated documents now stay put after updates — no more broken downloads",
    "20.0 Zelpophai AI: everything you loved is still here — same features, same chats — under a brand-new name. Say hello to Zelpophai AI!",
    "Files finally open up to the AI: upload a PDF, Word, Excel, PowerPoint, audio or video and Zelpophai AI actually reads it — it can summarize, answer questions about, edit, replicate and rewrite whatever you send",
    "Way more file types are welcome: Office docs, spreadsheets, slides, audio files, videos and code files all upload and get read",
    "Videos get processed too — Zelpophai AI grabs key frames from the video so it can describe what's on screen, plus audio transcription when a transcription key is configured",
    "Audio files report their metadata (duration, bitrate, format) and transcribe their speech when a Whisper-compatible key is set",
    "What's New finally stops repeating itself — you now only see features that were freshly added since the last time you checked",
    "Used invite links get their own flashy page: a spinning neon ticket portal that tells you the seat's already taken",
    "The invite page now scrolls smoothly on short screens instead of clipping its content",
    "The whole app got the vibrant neon makeover — deep purple, cyan and pink-gold gradients across the board, and your Theme & Accent settings now drive that look (owners keep the signature neon)",
    "Invite links are now locked to the device AND the network — incognito, clearing site data or swapping browsers won't let the same person farm multiple invites, so the 5-friend Pro reward stays honest",
    "Shared links now explain themselves — if a linked chat is private, deleted or you're logged out, you get a clear message with the right way back, instead of a blank redirect",
    "Shared-chat pages got a refresh: real chat bubbles with your name on it, a link you can copy straight from the top bar, and a cleaner conversation view",
    "Share popup polished: a live 'Public' status pill, one-tap copy, prettier social buttons and a clearer preview of who can see your chat",
    "Invites are now one per device — once a device joins Zelpophai it can't use another invite link, and it gets a friendly 'already joined' page if it tries",
    "Folders & pinning: organize chats into custom folders and pin favorites to the top of the sidebar",
    "Shared chats now collect reactions! People who view your shared link can tap emojis on any message, and you'll see viewer reactions in the chat",
    "Unlimited invites are now single-use — an invite link is consumed the moment someone registers, so it can't be replayed",
    "Billing back on Stripe — global card payments (Visa, Mastercard, AMEX) with automatic currency handling",
    "Invited friends land straight inside the app after creating their account (no extra login step)",
    "Brand-new redesigned invite page — crisp, animated and ready to show off",
    "Reminders: pick 'Today' for same-day alerts, plus the usual weekdays or next-day",
    "Voice speed control: tune how fast Zelpophai AI speaks the replies out loud",
    "Long replies get a friendly 'ready for you' nudge the moment they finish",
    "Per-chat model picker: choose a different AI for each conversation without changing your global default",
    "Share & export polished: one-tap social sharing, txt/md/pdf export and a cleaner shared-chat view",
    "Security hardening: password resets now use emailed one-time links, failed logins are rate-limited, and sessions use secure cookies",
    "Time-based limits: after heavy use your account takes a cooling break — from 1 hour up to 18 hours, tuned to your activity",
    "Media window: chats with lots of images/files get a 15-message allowance, then a long rest",
    "Voice: logged-in users get 30 minutes of voice chat per day, then it pauses until midnight (UTC)",
    "Files & documents: logged-in users can create/edit up to 10 files a day, then a 1-hour break — guests need to log in first",
    "Clear countdown popups: whenever a limit kicks in you'll see exactly how long to wait",
    "Just ask for an image: type something like 'generate a pic of...' and Zelpophai AI creates it automatically",
    "Changelog is now split — normal users see what affects them; staff see the deep technical notes",
    "Personal Requests: ask the admin for anything personally (a feature, a fix, a custom item) — they reply right here in the sidebar",
    "Personality Mirror: Zelpophai AI studies how you write and matches your tone, energy and vibe in its replies (tunable in Settings → System Prompt)",
    "19.6 busy-proof downloads: if Zelpophai AI is busy when you ask for a file/doc generation, you get a test file you can still download (choose md/docx/pdf/pptx/xlsx/csv) to verify downloads work",
    "19.7 vibrant upgrade & guest login: the upgrade plans popup got a neon makeover; guests are told instantly why invites/sharing are off-limits with a colorful login prompt that never hides behind other popups",
]

# Staff/admin changelog: current + technical notes (owners & admins see these too).
STAFF_CHANGELOG = [
    *USER_CHANGELOG,
    "26.8.1 Owner: /vault and /vault/classic removed (404). Vault button / account menu → /app/vault-auth (PIN) → POST /api/vault/session (needs the PIN token) → /v/<token>. New table vault_sessions (token, user_id, expires 12 h, max 5 per person, ip). /v/<token>: signed out → login, not staff or someone else → 404, expired → back to the PIN page. Leaving via Back to Zelpophai deletes the token; the page is no-store and no-referrer.",
    "26.8.0 Owner: new Vault → System → Ads page. Turn ads on/off, add your AdSense publisher + ad unit IDs, an optional affiliate shop link, and your own campaigns (headline, text, link, picture, keywords). Campaigns are matched to questions by keyword on our server; AdSense is the fallback (non-personalised). Watch-for-messages uses your own campaigns only (Google forbids rewarding people for its ads). /ads.txt is generated from your publisher ID.",
    "26.7.31 Owner: desktop 1.7.2 — 1.7.0/1.7.1 shipped with Electron's default icon (the resedit icon step was skipped because builds run without wine); 1.7.2 restores the Z icon + version info in Zelpophai AI.exe (Start menu, taskbar, desktop shortcut). README documents the --dir → resedit → --prepackaged build.",
    "26.7.31 Owner: miniagent BLOCKED_KEYS (win+r, win+x, ctrl+shift+enter), BLOCKED_APP (cmd, command prompt, powershell, pwsh, terminal, wt, run) for launch and run_file; refused steps returned as res.blocked and fed back into the step notes (also on the retry path); prompt: only launch / Start menu / File Explorer / find_file+run_file, Downloads via win+e.",
    "26.7.30 Owner: desktop 1.7.1 FOCUS_PS rewritten in C#: EnumWindows (all top-level windows, not just MainWindowHandle; skips tool/owned windows; DWM cloaked = other virtual desktop), Front() = AttachThreadInput to foreground + target threads, BringWindowToTop/SetForegroundWindow/SwitchToThisWindow, then minimise+restore fallback, returns GetForegroundWindow()==h; notes say confirmed / taskbar / other desktop; focus action throws if not confirmed. mini.js: single line ending in \\n → type then Enter (was pasted with the newline). From the 46-step test recording: ~25 steps were lost to unconfirmed focus.",
    "26.7.29 Owner: mini.js — type actions with a newline or >24 chars go through M.copy + ctrl+v (clipboard restored after), works on desktop 1.6+ without an update; DO prompt: one type action with \\n for multi-line text, efficiency rule (~3 turns for simple jobs, no re-checking things that look right); type text cap 8000. Verified live: Sonnet 5.5 wrote the whole 7-item list in one action.",
    "26.7.28 Owner: miniagent — progress + remember fields (client keeps run.progress / run.memory ≤20 and sends them back as PROGRESS SO FAR / NOTES YOU SAVED), plan cap 15, multi-part rules, up-front questions; Project.kind ('mini') + mini_project(); /api/mini/save writes into it; one-time move_mini_chats_once (setting mini_project_v1) moves old 'Mini agent' folder chats; ChatResponse.in_mini hides them from the sidebar. Sidebar: #sb-tools-fold compact 6-column icon grid (zp_tools_compact; auto under 900 px tall), chat list min-height 150 (Christmas was 70).",
    "26.7.27 Owner: desktop 1.7.0 — mini.js FOCUS_PS (user32 ShowWindow/SetForegroundWindow + alt trick; picks new-and-matching, then best name match, then newest window), launch waits up to 20 s and focuses; new actions focus / find_file (FIND_PS: user folders, Program Files, LocalAppData\\Programs, Games/XboxGames/Steam/Epic/Riot/GOG on every drive and non-system drive roots, depth 3-4, filters setup/uninstall/crash helpers) / run_file (only paths find_file returned this task; spawns .exe with its folder as cwd); act() returns a note the model sees. Server sends these actions only when the panel reports caps (old apps get taskbar/alt+tab and File Explorer advice).",
    "26.7.26 Owner: miniagent _decide() — max_tokens 4000 (was 1200; thinking could eat it), Claude reasoning effort MINI_AGENT_DO_EFFORT=low, corrective retry for invalid/empty/stalled replies, backup model MINI_AGENT_DO_BACKUP (gemini-3.8-flash) on errors; tolerant _parse_json (fences, prose, trailing commas, cut-off JSON closed); 3-strike rule (wait + retry: true twice, then a specific question); unusable actions → retry instead of 'Finished'; recovery playbook in DO prompts (Windows + Android). mini.js: 3 tries with backoff for network/5xx/429/408, handles retry replies.",
    "26.7.25 Owner: codeagent CODE_MODELS (env CODE_AGENT_MODEL_FABLE/OPUS/SONNET; fable = owner/trusted/admin/ultimate, opus/sonnet/smart = + pro/friend, fast = all); /agent/status returns models + best; req.model '' = best allowed; Claude requests get cache_control on the system prompt and newest message (retry without on 400), no temperature, reasoning effort high, usage.include so ai_meter logs real tokens and cost; reasoning_details passed back between tool calls. Verified live with anthropic/claude-fable-5.2 (tool call + cached tool result).",
    "26.7.24 Owner: Coding AGT. harness — reasoning effort high, max_tokens 32k, 100 steps, 360 s timeout; new review_changes tool (client LCS diff of every file changed in the task); lint() after write/edit (JSON parse, JS syntax via new Function for non-modules incl. inline <script>, CSS braces, HTML local refs that don't exist, Python bracket balance and mixed indentation); closest() shows the nearest matching lines when old_text isn't found; pageCheck() script inside the sandboxed preview posts a report (horizontal overflow + culprits, failed images/scripts/styles, empty page, headings, controls and tiny tap targets, canvases, visible text) that run returns as PAGE CHECK; verify nudge (up to 2) if it tries to finish with unrun or unreviewed changes; auto-continue on finish=length (3×); QUALITY BAR section in the system prompt.",
    "26.7.23 Owner: wrapped.js — slide content wrapped in .in and auto-fitted with CSS zoom (min 0.5) on show/resize; picture grid capped at 6 when there are 3+ stats; .help hidden under 960px tall; '0 questions asked' replaced by longest-message words.",
    "26.7.22 Owner: Wrapped v2 — /api/wrapped adds top_pct (rank by user messages among non-guests, shown if ≥5 people and top 50%), questions, night_messages, longest, daily[] (heatmap) and story{word, headline, themes, awards, song, next} from one LIGHT_MODEL JSON call over chat titles only (no message text), cached in user_data key wrapped<year> and refreshed after +15% messages; feature 'wrapped' in ai_meter; fallback story if the call fails. wrapped.js rewritten: 15 possible cards, guess game, SVG rank ring, 53×7 calendar, radial hour clock, letter-drop word, flip-in awards, vinyl, WebAudio pad/whoosh/chime (zw_sound), 3D tilt, better 1080×1350 share image.",
    "26.7.21 Owner: wrapped.py GET /api/wrapped?year&tz (own data only, guests 403; messages by you incl. shared chats, local-time days/hours via tz offset, streak, topics from chat-title word counts, generated images from ![Generated image]() messages, VideoJob/StudyDay/Memory/AiUsage counts, persona from hour mix; nothing stored). static/js/wrapped.js story overlay (auto-advance 6.5 s, tap/arrow/hold, confetti, 1080×1350 canvas summary save/share), account-menu item, /wrapped command, one-time invite card 28 Nov–15 Jan.",
    "26.7.20 Owner: system check — 1,540 API calls over 321 routes as owner/free user/guest/logged-out (only the expected 503 from the unconfigured local billing webhook), 9 pages × 4 roles × desktop/phone with no JS or server errors, chat send verified for user and guest, pyflakes clean. Fixed /api/changelog/all and /whats-new 500s: 26.7.14-26.7.19 entries had been added as dicts instead of strings (now strings).",
    "26.7.19 Owner: app.js type-to-focus (printable keys focus #user-input unless something editable is focused or a dialog is open; autofocus on pointer:fine devices); vault2.js routes digits/Backspace/Enter to #pin while the lock is up.",
    "26.7.18 Owner: removed VAFX.warp star rush, PIN card scale-out (va-unlocking / .leaving) and the dashboard zoom-in (zvEnter is now a .35 s fade); PIN page goes straight to /vault (no black arrival frame).",
    "26.7.17 Owner: vault-cutscene.js no longer loaded on /app/vault-auth or /vault (PIN sounds and star burst kept; files left in static/js/cosmic so it can be restored).",
    "26.7.16 Owner: one-time startup wipe of every guest chat (setting guest_chats_wiped_v1), then the normal idle purge carries on.",
    "26.7.15 Owner: guest chats are temporary — POST /api/chats/guest-reset (called once per tab via sessionStorage zp_guest_visit), logout wipes a guest's chats, guest_purge_loop deletes guest chats idle 60 min (every 10 min); sidebar note for guests. Film: space-hq.jpg backdrop, planet-hq.webp, station-hq.webp (2800px, tier>=1), max anisotropy + mipmaps, ring spins around the hub.",
    "26.7.14 Owner: Vault film 26.7.14 — Space skips; original 3D station restored (orbit photo plate and hub sprite retired); new outro (ring dive, white-out, VAULT UNLOCKED end card); film now 37.5 s.",
    "26.7.13 Owner: lag cause — EffectComposer ran at Q.dpr (up to 1.75) so render + bloom + 40-sample light-shaft grade at ~3360×1890; the old adaptive step only changed renderer.pixelRatio, which the composer ignores. Now: pixel budget 2.1M/1.2M/0.6M px by tier, setScale() changes renderer and composer together, re-checked every second (avg frame > 22 ms → ×0.82), shafts 18/10 samples, 4500 stars on tier 2, no per-frame letter-spacing/blur on DOM text, deck feed only re-rendered when a character is added. 3-D station + planet removed (world.visible=false); orbit.jpg push 1.04→1.32→9× into the hub; wormhole = camera-attached ShaderMaterial (band.jpg/nebula.jpg as repeating wall textures, twist, ribs, streaks) replacing the torus tunnel. T.fade 1.25→2.6 s (VSFX.glitch(dur))",
    "26.7.12 Owner: bootGlitch() (2D canvas over the PIN screen for T.fade = 1.25 s, slices of boot-*.jpg/intro/orbit, RGB-split words, fade to black; WebGL canvas hidden until it ends) + VSFX.glitch(); film started 180 ms after success. orbit.jpg plate from T.emerge to DOCK = 9.0 s, hub kept centred, dissolving into the 3-D station (now approached from z −1150, centred). Ascension: hue offsets mostly 0, invert 5%, zoom 1.15–1.45×, cut glitch 60 ms at 0.7. New CAPS wording",
    "26.7.11 Owner: cosmic-ascension-full.mp3 re-encoded with the first 0.58 s muted (a rising harmonic tone from the recording) and an 80 ms fade-in; timing unchanged; TRACK ?v=2",
    "26.7.10 Owner: cosmic-deck.js (makeDeck/fetchStats: /api/vault/overview?range=24h + /api/vault/live with the X-Vault-Token, DOM HUD driven by the film clock T.command→T.whiteFold). intro.jpg plate + sun/streak sprites for t < T.accel, T.reveal moved to the first cut (2.36). ascSegs: per-play random schedule over CUTS with 1–4 sub-cuts, random plate (prism/shards/neon), zoom/rotation/mirror/pan/hue, uInvert + white flash frames. film.warm() uploads every plate during prepare()",
    "26.7.9 Owner: vault-fx warp — wrap-around after the warp move created full-screen streaks; now radial streaks drawn from direction with capped length and respawn 80–300 px from centre. Exposure 0.66 (ascend) / 0.74 (white void). hold mode fades #ca .black to opaque before resolving; /vault?arrive=1 arrival frame is plain black (no late-loading image, no layout mismatch)",
    "26.7.8 Owner: static/audio/cosmic-ascension-full.mp3 (owner's new recording from 0.9 s, 37.1 s; film t = track t = original video t + 0.99). New T (whiteFold/sever/ascend/ring/folded…), CUTS for the prism tunnel, plates white.jpg/prism.jpg/folded.jpg + 4-D tesseract lines; glitch moved into the grade shader (uGlitch/uSeed/uHue/uPoster/uWhite) — the 2D layer no longer drawImage()s the WebGL canvas (GPU read-back stall). prepare() builds the film and warms every plate in idle callbacks during PIN entry; vault-fx pauses under #ca; onMid (T.command+1.2) replaces onBlack for drawing the dashboard; hand-over transitions are opacity/transform only (no full-screen blur)",
    "26.7.7 Owner: static/js/vault-sfx.js (VSFX.key/del/ok/bad, Web Audio, honours zv_cine_mute/zv_cine_vol) on vault-auth and the /vault lock screen; VAFX.warp() radial star rush; film starts 550 ms after success; #ca fade-in 1 s, exit = scale/blur dissolve + window event vault-cine-exit → #zv.zv-enter; arrival frame exits the same way",
    "26.7.6 Owner: cosmic-ascension.js applyTitle(el, t) drives the final shot from the film clock (per-letter centre-out reveal, .fl anamorphic flare, .sh shine, .rg shockwave, name/role); #ca.driven disables CSS transitions while the WebGL loop runs (class cues remain for the still fallback). Sun + streak sprites at the planet rim with grade light shafts aimed at it; grade clamps colour before the S-curve (fixed dark cores on very bright light)",
    "26.7.5 Owner: cosmic-ascension.js — band.jpg additive parallax layer (renderOrder behind planet), golden bokeh dust Points with depth-of-field disc shader (1600/800/300 by tier), grade ShaderPass after OutputPass (radial light shafts 40/22 samples toward a per-shot light position, colour grade, CA, vignette, grain); Cinzel title; command flash 0.9→0.45. Arrival frame on /vault matches",
    "26.7.4 Owner: tools_prompt video line treated limit None (unlimited) as falsy → \"NOT available on their plan\". Now None → \"available, with no daily limit\"; video_allowance() also reports enabled so a server-wide switch-off is described as temporary",
    "26.7.3 Owner: chat.js adds .busy/aria-busy to #send-btn during attachment upload (style.css hides the arrow svg, centres an 18px .snd-spin); uploadToServer raced against a 180 s timeout",
    "26.7.2 Owner: cosmic-ascension.js T re-timed from the original video's scene cuts (ffmpeg scene>0.25) and track onsets (film t = video t − 15.9 s); HITS list drives pulseAt() (bloom, exposure, FOV punch) and 90 ms slice/colour glitch bursts; new 2D glitch layer (makeGlitch) tears and rainbow-washes the WebGL frame across T.sever→T.emerge (the track's silence); ASCENSION caption from emerge to open",
    "26.7.1 Owner: static/audio/cosmic-ascension.mp3 = owner-supplied track (rights confirmed by the owner), cut 15.1–35.5 s of the original, 0.8 s fade-in, loudnorm -16 LUFS, 160 kbps. File time 0 = film time -0.8 s, so its 22.5 s silence ends exactly at T.emerge; started with an offset if it decodes late; preloaded with the pictures; built-in score is the fallback",
    "26.7 Owner: static/js/cosmic/cosmic-ascension.js (Three.js 0.160 vendored at /static/vendor/three-0.160 with EffectComposer/UnrealBloom/OutputPass, imports rewritten to local paths) + cosmic-audio.js (Web Audio score on the same timeline T; optional licensed track via window.ZV_CINE_TRACK). vault-cutscene.js is now a loader (dynamic import, single shared promise, simple fallback). Root cause of the old misfires: its Enter/Space skip handler let the key reach the PIN form, so a second Enter re-submitted the PIN and started a second cutscene and redirect, with no guard against overlap. Now: film starts only after pin-verify/pin-set returns a token; keys are swallowed while it plays; vault-auth.js has a _done guard; vault2.js lock() has a busy guard. PIN page hands over via sessionStorage zv_arrive + /vault?arrive=1, whose arrival frame is visual only and lifts after pin-unlock succeeds (or on lock / 15 s safety net). Assets in /static/img/cosmic/",
    "26.6.11 Owner: vault-cutscene.js — door.webp replaced (background-removed, centred square), wheel layer dropped (.spin rotates the whole door, .sweep arc during the turn), halves overlap 0.6% to hide the seam, glitch canvas (pixel blocks + RGB jitter) at 0.06/1.25/2.25/2.93/4.85/6.3 s, 1400-star additive warp, radial core; sound rebuilt (E minor, 156 BPM, high-passed, bit-crushed ticks, risers, stutters, ratchets, 100 ms cut at 4.9 s, impact + arpeggio)",
    "26.6.10 Owner: vault-cutscene.js rebuilt around /static/img/vault/door.webp, wheel.webp (rotating layer over the door hub) and inside.jpg; preloaded on script load; timeline 0.06 door in, 0.9 scan, 3.0 granted, 3.7 wheel turns, 5.0 door opens, 5.5 fly-in, 6.45 white-out, 7.0 done",
    "26.6.9 Owner: static/js/vault-cutscene.js (VaultCutscene.play({name, role}) → Promise, ~3.4 s, WebAudio sound, skip on click/Enter/Space/Esc, short fade for reduced motion). Used by vault-auth.js _unlocked() before redirecting and by vault2.js lock() (lock screen hidden 600 ms in). vault2.html lock screen gets the vault-auth-fx background, clock and chips; vault-fx.js pauses its canvas while inside a [hidden] parent",
    "26.6.8 Owner: christmas.js ground pile max 9 (GMAX), melts at 0.22/s, knockGround() on fast swipe/tap near the bottom (chunks marked gone fade out instead of re-landing); ledges inset by 75% of the element corner radius with a smoothstep taper over up to 9 columns. Vault PIN page: vault-auth-fx.css + vault-fx.js (aurora, grid, star network canvas, clock, bursts), vault-auth.js adds next/bad/ok dot states and _unlocked() fade before /vault",
    "26.6.7 Owner: christmas.js loadSnowArt() loads xmas/crystal1-3.webp (pre-rendered at 14/22/34 px, the largest blurred) and snowtex.jpg (tileable, used as a multiply pattern clipped to each drift) and builds a glint sprite; ~40% of flakes with depth > 0.35 are crystals with rotation and tumble; drifts get a top-light/blue-shade gradient and twinkling glints",
    "26.6.6 Owner: chat.js loadGreeting() hides the greeting card for signed-in users (guests keep theirs); tools_prompt GREETINGS rule now asks for a time-of-day, vibe-matching greeting offering the 1-2 latest RECENT CHATS topics. christmas.js fitWelcome() zooms .welcome-message to fit #chat-container; placeCount() centres #xm-count over .main (ResizeObserver); christmas chat-list min-height 70px, flex-basis 0",
    "26.6.5 Owner: christmas.js patchHero() adds .xm-hero (brand, rule, h2.xm-merry with the name from window.user, swag.webp) after .welcome-z-logo; h2/.welcome-sub hidden via :has(.xm-hero); ideas now inserted before .zp-greetcard; new images xmas/swag.webp and flake.webp; Dancing Script added to the font link; bottom-bar ledge 9 and margin-top 20px",
    "26.6.2 Owner: installers are still stored as Zelpophai-Setup.exe / Zelpophai.apk (the updaters and the Vault uploader rely on it); /downloads/win/Zelpophai-Setup-V<ver>.exe and /downloads/android/Zelpophai-V<ver>.apk serve the current build, the plain names download with the versioned file name, and /api/app/latest links the versioned names",
    "26.6.1 Owner: Christmas artwork is in /static/img/xmas/ (scene.jpg 1920 wide and scene-small.jpg for phones, the rest webp cut-outs, about 640 KB in all); christmas.css 26.6.1 section replaces the SVG hills, trees, bulbs, holly and bauble, and christmas.js uses ic() images instead of emojis",
    "26.6 Owner: agent prompt rewritten (understand → explore → plan → change → verify → look up → finish); new tools multi_edit, web_search (POST /api/code/agent/search, max 12 per task, same task allowance), run_command (folder mode only); smart model gets reasoning effort medium (CODE_AGENT_EFFORT); 60 steps per task. Desktop 1.6.0 adds localfs.js: folder ids from a Windows folder picker, every path resolved inside the folder (no .., absolute paths or links out), Recycle Bin deletes, cmd.exe commands with time limits, a native prompt before the first command per folder and before anything that looks destructive",
    "26.5.3 Owner: app Google sign-in is a device hand-off — POST /api/auth/google/app/start (one-time code + 4-letter match code, 10 minutes), the browser page /auth/google/app runs Google's button and calls /app/complete, and the app polls /app/poll, which sets its cookie once. Windows opens the page via http:// so the existing app sends it to the browser; Android needs ZPApp.openBrowser (in the source, for the next Android build)",
    "26.5.2 Owner: coding-agent.css palette changed to the neutral greys; the agent view takes its colours from the editor variables. New theme option \"Same as Zelpophai\" (default, migrated once via ca_prefs.themeV=2) reads zenith_settings.theme and follows it live through the storage event. The Pyodide worker snapshots its folder before a run and sends back new or changed files (max 12, 40 MB) as downloads",
    "26.5.1 Owner: ZRender.bundleHtml(path, files) inlines linked stylesheets and scripts (quoted or not, ./ and ../ paths, folder-less matches) and reports used / missing files; used by chat file cards (client-side preview + One file), the Coding AGT. preview, and downloads. Chat answers with 2+ saved files get a zip bar that fetches each file and keeps its path",
    "26.5 Owner: Coding AGT. agent is now a tool-calling loop — POST /api/code/agent/step (tools: list_files, read_file, search_files, write_file, edit_file, delete_file, run, update_plan) with the tools executed in the browser / desktop app. One task ticket = one daily coding request, up to CODE_AGENT_MAX_STEPS (40) steps. Conversations are saved per project (code_projects.chat). The editor's old side agent is replaced by the new view",
    "26.4.6 Owner: _build_ask() in ai.py spots software requests (verb + mod/app/game/exe/bot/plugin… within one sentence, ignoring posters/stories/recipes; websites keep the live-page flow) and adds a BUILD REQUEST rule plus the 8000-token budget. zfile tags now keep a path=\"folder/file\" attribute. The chat card hands files to /code?import=1 through localStorage (code files only, 40 max, 10-minute expiry)",
    "26.4.5 Owner: replies about code/files (or following a reply with a file) get at least 8000 tokens; if the model stops with finish_reason=length inside an unclosed zfile, up to two continuation requests finish it. New FOLLOW THROUGH rule in the system prompt",
    "26.4.4 Owner: new appmode.py adds a tiny script and style to every page's head that marks pages opened in the apps (by their user agent) and hides links to /download there; the Terms now include a section saying the Zelpophai name, logo, design, apps and code are yours, all rights reserved",
    "26.4.3 Owner: full system check — 1,072 API calls over 348 routes as owner, free user, guest and logged-out (no server errors), privacy tests confirming one person can't open or change another's projects, assistants, canvases, study decks, polls or chats, a safety test of the calculation engine (no file, module or hidden-attribute access; runaway loops and huge numbers stopped), and browser tests of every feature on desktop and phone. Restored the missing Vault user picker (gone since 22.4)",
    "26.4.1 Owner: the snow is one canvas drawn about 60 times a second with pre-made flake images, so it's light on phones too; it pauses when the tab is hidden and is off for anyone who has animations switched off",
    "26.4 Owner: music uses Google's Lyria 3 and read-aloud uses OpenAI's gpt-audio-mini, both through OpenRouter (Lyria costs about $0.04 a clip and $0.08 a song, which is why music has its own small daily allowance). Meeting notes split recordings into 10-minute pieces and transcribe each with the audio model, then the main model writes the notes. Invoices are built without AI, with exact decimal sums",
    "26.3 Owner: the Tools keep small personal stores in a new user_data table (budget, spending, preferences) and polls in a polls table. Each AI use in Tools — a briefing, replies, a receipt, a translation — counts as one message",
    "26.2 Owner: projects, assistants, canvases and study decks are new tables (projects, assistants, assistant_saves, work_items, canvases, study_decks, study_cards, study_days) plus chats.project_id and chats.assistant_id. Shared assistants never send their instructions or files to people who added them — only the name, description and starters. A custom assistant's instructions sit beside Zelpophai's own rules and can't override safety. Canvas \"change this part\" and making flashcards each count as one message",
    "26.1 Owner: shared chats are a new chat_members table plus chats.invite_code / is_group and messages.author_id. Every chat endpoint now checks access through groupchats.access() — owner or member — and the things only the owner should do (rename, public share, invite, remove people, delete) stay owner-only; a member \"deleting\" a shared chat just leaves it. Editing old messages is switched off in shared chats because it would cut off what others said. The AI sees each message as \"[Name]: …\" and runs with the sender's settings but no memories",
    "26.0 Owner: the calculation engine (calcengine.py) never hands the AI's code to Python's exec or eval — it reads the program as a syntax tree and walks it itself, allowing only plain maths, a fixed list of safe functions, and short allow-lists of methods. Every run is also in a separate, throw-away process with CPU, memory and time limits, and a step counter. Tested against the usual escapes (__class__, imports, open, getattr, format-string tricks, giant numbers, endless loops) — all refused. Server-side running of arbitrary code is still yours alone",
    "26.0 Owner: on Android the assistant only lets zelpophai.com use the phone bridge, never types into password boxes, asks before risky steps, and the Accessibility part does nothing unless a task the person started is running. Calls and texts open ready to send — the person presses the button",
    "25.2.1 Owner: web questions used to be answered entirely by the search model, which can't run code. When a question also needs arithmetic (ai._needs_calc), the search model now only gathers the facts, which are handed to the main model with a numbered source list; it writes <zrun>, and its [n] citations are linked at the end. Maths questions also always get the stronger model and more room, and finishing an answer after code has run can no longer be routed back to the search model",
    "25.2 Owner: how many scheduled jobs each plan can keep is a new row on the Limits page (System → Limits) — Free 1, Pro 5, Ultimate, Friends and Admins 20, Trusted admins 50, you unlimited. Each run goes through exactly the same answering path as a typed message, so it gets every tool and safety rule, and counts as one message; if someone has used up their day, that run is skipped and they're told why. The next run time is worked out before a job runs, so a crash can never make one repeat",
    "25.1 Owner: code the AI writes never runs on the server (server-side running is still yours alone, because it once let people read the database). It runs in Python on the person's own device, inside a background worker in a sealed frame with no origin of its own — tested: it can't read the sign-in cookie or call the Zelpophai API, and a runaway loop is stopped after 30 seconds. Results and charts are saved onto the message, so they're there after a reload and nothing runs twice",
    "25.1 Owner: link reading refuses anything that isn't an ordinary public web address — private and internal networks, this server itself, cloud metadata addresses, unusual ports, links with passwords, and sneaky encoded forms of those — and checks again after every redirect. On the live server the connection is pinned to the address that passed the check. 5 MB and 12 seconds at most",
    "25.0 Owner: live pages are AI-written HTML, so they are treated as untrusted everywhere. In the chat they run in an iframe sandbox without same-origin; shared at /p/<link> the server sends a CSP sandbox header that does the same for a page opened directly. Either way a page gets a throw-away origin and cannot read anyone's sign-in or call the API as them — tested: the page computes fine and its cookie check comes back blocked. Pages are only stored when someone presses Share (up to 200 each), and are kept out of search engines",
    "24.2 Owner: every canonical link, the sitemap, robots.txt, the structured data Google reads, share and invite previews, the privacy and terms pages, payment return addresses and the Vault's sign-in origin now use https://zelpophai.com, from one place (site_address.py). An APP_BASE_URL still set to the old Railway address is ignored, so a leftover setting can't undo the move",
    "24.2 Owner: web browsers that reach zelpophai.up.railway.app or www.zelpophai.com get a permanent (301) redirect to zelpophai.com, which tells Google to move the listing across. Never redirected: the installed Windows and Android apps (both are locked to the old address and would break), anything under /api/ (a redirect turns a POST into a GET), /static/, and /downloads/ where the Windows app checks for updates",
    "24.2 Owner: the Windows and Android app source now points at zelpophai.com and trusts both addresses, ready for their next build. Apps already installed keep using the old address, which keeps working",
    "24.1.1 Owner: the Christmas season now runs 25 November to 2 January rather than starting on 1 December, so it is on from today. The date lives in one place (seasons.py) and is repeated in the page head so the theme is up before the first paint",
    "24.1 Owner: the Christmas look is yours, your admins' and your Friends' for now. In the Vault, System → Controls & broadcast, a new \"Christmas look\" switch moves it between that early group, everyone, and nobody — no release needed. It's all decided on the server, so nobody can switch it on from their own browser",
    "24.1 Owner: Christmas is a dark winter look, so while it's on it holds light mode aside and gives it straight back when the season ends or you choose Never. It also takes precedence over Halloween, obeys the Animations setting and the device's reduced-motion preference, and never shows for a Work profile",
    "24.1 Owner: fixed a mistake in 24.0 — the setup questions wrote the look they chose to the wrong place in the browser, so a Work profile's \"no festive themes\" and \"no animations\" never actually took hold. They do now",
    "24.0.1 Owner: video.start_video_job() returned max(0, limit - used - 1) and codeagent did the same, but limits_config gives None for an uncapped plan — so both raised TypeError on the line *after* the job was committed and its watcher started. The work went ahead, the HTTP response became a 500. Introduced in 22.8 when uncapped plans started returning None. Both now return None for remaining/left, and the two places that printed it handle null",
    "24.0 Owner: everything a profile switches on lives in one file (profiles.py) — two questions, four styles, four age bands — so the app, the settings screen and the AI's own instructions can never drift apart. The age wording is added to the AI's instructions in every mode including research and fact-check; the style wording shapes the voice only. Stored as JSON on the account, read by GET/POST /api/settings/profile",
    "24.0 Owner: everyone already signed up is asked the two questions once as well, so existing accounts get the benefit. One tap on \"Skip for now\" and they're never asked again",
    "24.0 Owner: memories.for_prompt() was calling list.append(score, memory) instead of append((score, memory)), so every memory lookup threw and was swallowed by the try/except around it — no memory had reached a prompt since 22.1",
    "23.3 Owner: the composer is a column now (attachments / textarea / tool row) rather than one wrapping flex row. The tool strip scrolls sideways with a masked fade instead of wrapping, so the box never jumps in height, and the mobile “tools-expanded” toggle is gone — everything fits. The textarea grows to 190px and uses 16px type on phones so iPhones stop zooming in when you tap it",
    "23.2 Owner: the user-facing Security window now shares the Vault's plain-language helpers, so a device and a place read the same way in both places. New POST /api/security/signout-others raises the account's token version and immediately re-issues the current session's cookie, so other devices drop but the one you pressed it on stays signed in",
    "23.1 Owner: the Security page is rebuilt into five tabs. **Check-up** looks over the whole setup and tells you what's safe and what isn't — the AI key, whether you could reset your own password, admins with no end date, Trusted admins, emergency switches left on, unusual sign-ins, automatic blocking, how old the last backup is, people with no email — each with a button that takes you to the fix. **Sign-ins** now says \"Chrome on Windows · Nigeria\" instead of a line of gibberish, separates the wrong passwords from the successful ones, and offers a Block button beside each place. **Who's online** lists everyone using Zelpophai in the last 15 minutes with their device, and lets you sign one person out of every device. **Blocked places** is the list of addresses that can't sign in, with a box to add one by hand and settings for the automatic blocking. **Emergency** keeps the everyday fixes apart from a marked danger zone, where locking everyone out, signing everyone out and changing your password each make you type a word first",
    "23.1 Owner: blocks are kept in the database so they survive a restart, are checked before any password is, and the block list is held in memory so sign-ins stay fast. A blocked place is refused even with the right password. You can never block the place you're signed in from, and your own network is never offered as something to block",
    "23.0 Owner: every page now carries the version it was built from (a <meta name=\"zp-build\"> stamp the server injects, with the shell served no-store), so an out-of-date copy is spotted on its very first load rather than only when a release happens to land while the tab is open. \"Update\" empties the offline caches and asks the service worker to update before reloading on a fresh address, which a plain reload could not do",
    "22.9 Owner: a new AI key page in the Vault (Settings → AI key). It shows whether Zelpophai's answers are working, where the key is kept and how much money is left on it, and lets you paste a new key yourself. The key is checked before it's saved, kept locked away in Zelpophai's own database, and never shown again — so you never have to touch Railway or the code for this, and the key is never in the public code",
    "22.8 Owner: a new Limits page in the Vault (System → Limits). Every daily allowance for every plan — guest, free, Pro, Ultimate, Friend, Admin, Trusted admin — in one table you can edit: messages, pictures, files, videos, Mini tasks, Coding AGT. requests and how long the pause lasts. Leave a box empty for no limit, type 0 to switch something off, and changes apply to everyone the moment you save, with no new release. It also shows today's totals, how many people are on each plan, and a button to let anyone who is paused carry on",
    "22.8 Owner: Admins now get 5,000 Mini tasks a day, Trusted admins 10,000 and Friends 3,000. Admins and Trusted admins are separate plans now, so you can give them different allowances",
    "22.6.1 Owner: your account now holds Ultimate for good — it shows as your plan everywhere (Settings, the account card, your Vault profile) and never runs out or needs renewing",
    "22.6 Owner: delete feedback in bulk — Vault → Feedback → “Delete many…” removes finished items, star ratings only, one status, or everything, with a count before you confirm and an option to keep ideas that are on the public board",
    "22.5.1 Owner and helpers: maintenance and lock no longer shut you out. On the paused screen there is now an \"Owner or helper? Sign in\" button, and once you're in you keep using Zelpophai normally with a small yellow notice at the top instead of the full-screen block",
    "22.5 Vault: Settings is rebuilt into four tabs — My Vault (theme, lock after 2, 5 or 15 minutes, starting time range, desktop alerts, PIN), Site setup (email, paid plans and Google sign-in with a status strip on top), Data & exports, and About",
    "22.4 Owner: detailed admin permissions. Vault → Staff & permissions → Edit permissions opens a full page for each admin with 21 switches in 7 groups (people, conversations, feedback, safety, broadcasts and team chat, stats and logs, site controls), four quick setups (Full admin, Moderator, Support, Read-only), copy from another admin, daily limits for bans, password resets, deletions and broadcasts, an end date after which they stop being an admin by themselves, and a private note. Every change is written to the activity log",
    "22.4 Admins: the Vault now only shows the pages you're allowed to use, and Settings has a new \"What I'm allowed to do\" card with your switches and today's limits. Downloading data (exports) is now off for admins until the Owner switches it on",
    "22.3.1 Vault: opening a chat now shows the real conversation, full screen — formatted text, tables, code blocks, pictures, videos and file cards exactly as the person saw them, with exact times, day dividers and their thumbs up/down. It updates live while they chat, lists the person's other chats on the left, and has search inside the chat, copy and Download. Each time a chat is opened it is written to the activity log",
    "22.3 Staff: the Banned, Deleted, Locked and Maintenance screens are redesigned (reason shown in its own box, who did it, a contact email on the banned screen). Maintenance and Locked screens tell people the page reopens by itself. Broadcast pop-ups count as read however they are closed. Staff sign-in is now a small link at the bottom of the login page",
    "22.2 Owner: the Sign in with Google button is hidden for now because Google refuses it on this site (\"origin not allowed\"). Vault → Settings → Sign in with Google has the exact steps to fix it in your Google account and a switch to show the button again",
    "22.1 Staff: Live Chat is now Team chat — message bubbles, who is online, replies, reactions, edit/delete your own messages, typing dots, links and @mentions. Vault → Settings shows whether email sending works (with a test button and setup steps) and who asked to be told when paid plans open",
    "22.1 Security check: Google sign-in now only accepts sign-ins made for Zelpophai with a verified Google email; plans can no longer be switched on without a real payment (the old demo checkout is gone) and free trials/invite rewards now end when their time is up; banning, deleting, role changes, password resets and reading users' chats all need the Vault PIN; a Vault unlock only works for the person who typed the PIN; a password reset signs out old sessions; the public API listing (/docs) is off; and every page now sends anti-clickjacking and no-sniff headers",
    "22.0 Feedback moved into the Vault (People → Feedback): one inbox for feedback and personal requests with search, filters, statuses, quick replies and screenshots; manage the Ideas board (publish/hide, official answers, optional approve-first); Answer ratings (thumbs up/down over time, reasons, and the exact question and answer for each thumbs down); and an AI summary of what people are saying. Old feedback and personal requests were moved over. The in-app inbox popups and the Personal Request button are gone",
    "21.9.2 Everything from the classic Vault now lives in the new one (the old address opens the new Vault): Conversations (read any chat), Security & emergency (sign-in health, server health, lock every account, maintenance, emergency backup, new owner password, sign everyone out), Staff & permissions (add/remove admins, trusted, per-admin permissions, chosen helpers), Settings & exports (change your Vault PIN, download users/chats/messages), bulk-delete in Users and Export data on every profile",
    "User profiles now show their exact plan (e.g. Pro · monthly, Ultimate gift) with a live countdown — tap it to see days, hours, minutes and seconds until it renews or ends, the renewal date (live from Stripe when available), price and last payment",
    "21.9.1 Vault charts fixed: the chart library is now served by Zelpophai itself instead of an outside site, so charts no longer show up as empty boxes when a browser or network blocks that site. If a chart ever can't be drawn it now says so instead of staying blank",
    "21.9 Brand-new Vault (/vault; the old one stays at /vault/classic): Overview with live KPIs and charts for 24h/7d/30d/90d, Growth & revenue (DAU/WAU/MAU, retention cohorts, invites, MRR and payments), AI cost & usage (spend per day, feature, model and user, OpenRouter credit and days left), Live monitor (who's online and on which app, live activity, errors), and Ctrl+K search to jump anywhere",
    "Vault people tools: Users list with filters (online, new, Pro, paying, friends, staff, guests, banned), a full User 360 profile (activity, usage, chats, logins, apps, payments, invites, flags, private notes) with ban, reset password, gift/change plan, Friend tag and role actions, plus a Friends & customers page listing friends, paying customers, gifted plans, trials and staff",
    "Vault safety and system: Content safety queue (auto-flagged messages and reported shares — nothing is blocked automatically), Alerts with browser notifications (low credit, error or AI-failure spikes, sign-up spikes, new safety flags), Controls & broadcast, App releases (drag-and-drop upload + versions in use), Backups (automatic daily backup, newest 14 kept, download and restore) and the Activity log. Dark and light themes, works on phones. Revenue is tracked from this release on; AI costs are estimates from OpenRouter prices",
    "20.2 Stripe billing restored: reverted PesaPal -> Stripe Checkout (stripe==12.5.0 re-added to requirements.txt); env vars STRIPE_SECRET_KEY/STRIPE_WEBHOOK_SECRET/STRIPE_PRICE_PRO_MONTHLY etc/APP_BASE_URL; create-checkout returns {url,mock,plan}; mock mode when stripe unconfigured; webhook processes checkout.session.completed (checkout.session.completed) + customer.subscription.deleted; keep OfflineDirectory untouched; VERSION -> 20.2",
    "20.1 Zelpophai AI rebrand: user-affecting 'Quolvex/Quolvex AI' branding replaced with 'Zelpophai AI' (titles, headers, meta/og tags, About text, share/invite/status pages, AI prompts); functional identifiers unchanged (zenith_token cookie, zenith_device_id localStorage, DB filename, Railway domain) so sessions/logins keep working; window.QuolvexDirectory -> window.ZelpophaiDirectory; VERSION -> 20.1",
    "20.0 Zelpophai AI rebrand: user-visible 'Zenith' branding replaced with Zelpophai (titles, headers, meta/og tags, About text, share/invite/status pages); functional identifiers unchanged (zenith_token cookie, zenith_device_id localStorage, DB filename, Railway domain) so sessions/logins keep working; VERSION -> 20.0",
    "20.0 billing fix: clicking an upgrade option in dev mode (PesaPal unconfigured) no longer hard-reloads the page — billing.js now honors res.mock (success toast + close modal) and only navigates on a real PesaPal redirect_url; plan buttons show 'Processing…' and re-enable on failure; create-checkout wraps auth/IPN/order failures as 502 with a clear detail instead of a bare 500 'Internal Server Error'",
    "19.7 upgrade/login vibrancy: billing.showUpgrade() fully restyled (zp-* scoped classes, gradient title/glows/top bar, plan cards cyan vs gold with POPULAR/SAVE 17%/ONE-TIME badges, animated gradient buttons, grid auto-fit for mobile) and modal z-index bumped 500→10000 so guest popups never sit behind the share (700) / invite (9999) modals; chat-share-btn and invite-btn now gate guests up-front to Billing.showUpgrade('Guest ...'); guest branch shows a bobbing rocket + vibrant Login/Register; limit popup (api.js) guest login button switched to cyan→violet→magenta animated gradient with limitDrift keyframes",
    "19.8 PesaPal billing: replaced Stripe with PesaPal API 3.0 (auth token caching, IPN webhook registration per order, SubmitOrderRequest with subscription_details for monthly/yearly, GetTransactionStatus verification); env vars PESAPAL_CONSUMER_KEY/PESAPAL_CONSUMER_SECRET/PESAPAL_SANDBOX; mock mode when unconfigured; stripe.py removed from requirements.txt; supports Visa/Mastercard/AMEX + MTN/Airtel mobile money in Uganda",
    "19.6 busy fallback: chat.js detects a streamed busy/too-many-requests error AND a generation-like user message (_looksLikeGenerationRequest regex) then _renderBusyFallback() injects the busy note + a .file-pill.ftest card with 6 format download buttons (md/docx/pdf/pptx/xlsx/csv) calling downloadAs() → /api/generate/document; .fp-dls styles in style.css (wraps full-width under 480px); also applied on regenerate()",
    "19.5 file-read pipeline: files.py extractors (docx/xlsx/pptx via python-docx/openpyxl/python-pptx, audio metadata via mutagen, video frames via imageio_ffmpeg, whisper-compatible transcription via WHISPER_API_KEY/WHISPER_BASE_URL/WHISPER_MODEL env); ALLOWED_TYPES + EXT_ALLOWLIST widened; chat.js auto-fetches /api/files/{id}/read for binary attachments and embeds content + video frames into the model context; each optional lib is import-guarded so the server keeps running without them",
    "changelog is now per-user 'seen' (users.changelog_seen_user/changelog_seen_staff); GET /api/changelog returns only newly-added entries (unseen prefix) when authed, POST /api/changelog/seen marks them; guests fall back to a local counter in app.js",
    "TEMPORARY owner tool: POST /api/referral/admin/reset {username} wipes a user's referral progress (deletes Referral rows + revokes referral_pro); exposed as a dashed button inside the owner's Invite Friends modal — remove in a later version",
    "SECURITY 18.2: code sandbox gated to Owner-only + shell execution removed; hardcoded admin/owner passwords removed (env-bootstrapped) + known-compromised creds auto-rotated on boot; SECRET_KEY auto-generated (persisted, never 'zenith-dev'); forgot-password now issues expiring emailed tokens (SMTP via SMTP_* env, link logged when unconfigured); new POST /api/auth/reset-password; brute-force protection (per-IP + per-username, 429 + Retry-After) on login/admin-login/guest/register/forgot; secure=True session cookies (except localhost); /api/debug/keys now Owner-only; pending_password encrypted at rest (Fernet) and shown once then cleared",
    "limits.py engine: cooldown_until column; dynamic free timer 60-1080 min from usage intensity (msgs today/1h/10m bounce + media volume); pro 10-30 min, 60 min on exploit",
    "chat media window: [Image xN]/[File: markers per chat; 15-msg allowance from 5th image/15th file; images+files logged as 'message' usage",
    "file_tool system: guests 403 on edit/document_gen; free logged-in 10/day combined upload+edit+gen then fixed 60-min cooldown",
    "image.py persists generated images as assistant messages (survives reload, counted in media window)",
    "client showLimitPopup (api.js) with live countdown; billing interceptor routes cooldown/pause messages to the popup",
    "voice 30-min/day meter (localStorage, resets UTC midnight) — voice mode blocks + popup after the cap",
    "auto image-gen: detectImageRequest() regex in chat prompts ('generate a pic of...', 'i want a pic of...')",
    "changelog endpoint returns user_changes + staff_changes; app shows per role",
    "personal requests: /api/requests (create/my/admin/respond/delete); UserRequest table; staff reply in the Request Inbox with badge, device push + Discord toast; users get reply popups",
    "personality mirror: /api/personality (profile/settings/refresh/reset); analyzer openai/gpt-4o-mini on last 40 user msgs (>=5 to trigger), REFRESH_MINUTES=15; first analysis synchronous in chats.py hook, later refreshes backgrounded; injected into build_system_prompt; columns personality_enabled/profile/updated_at",
]


# One-time Owner Vault PIN reset (requested by the Owner, who forgot the PIN).
# Only the bcrypt hash is stored here; it runs once, then a marker file on the
# volume stops it from running again, so a PIN changed later in the Vault stays.
_OWNER_PIN_RESET_HASH = "$2b$12$yDgGjwq5oYUI5dInMTdMbeO9HahFvA//1NofkAbua.rRtjx6f0UOC"
_OWNER_PIN_RESET_ID = "owner-pin-reset-2026-11-10"


async def _owner_pin_reset_once():
    try:
        from appdist import _dir
        marker = _dir() / f".{_OWNER_PIN_RESET_ID}"
        if marker.exists():
            return
        from database import async_session as _as, User as _U
        from sqlalchemy import select as _sel
        async with _as() as db:
            owners = (await db.execute(_sel(_U).where(_U.role == "owner"))).scalars().all()
            for o in owners:
                o.pin_hash = _OWNER_PIN_RESET_HASH
            await db.commit()
        marker.write_text("done")
        print(f"[vault] Owner PIN reset for {len(owners)} owner account(s)")
    except Exception as e:
        print(f"[vault] owner PIN reset skipped: {e}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        from vault_jobs import apply_pending_restore
        apply_pending_restore()          # a restore chosen in the Vault happens here, before the DB opens
    except Exception as e:
        print(f"[vault] restore check skipped: {e}")
    try:
        await init_db()
    except Exception as e:
        print(f"init_db failed (non-fatal): {e} — continuing, app will be live but DB may be ephemeral")
    await _owner_pin_reset_once()
    try:
        import aikeys
        await aikeys.warm()          # load the AI key the Owner saved in the Vault
    except Exception as e:
        print(f"[aikeys] startup load skipped: {e}")
    try:
        import secops
        print(f"[secops] {await secops.load_blocks()} blocked place(s) loaded.")
    except Exception as e:
        print(f"[secops] block list skipped: {e}")
    reminder_task = asyncio.create_task(_reminder_loop())
    import scheduler as _scheduler
    asyncio.create_task(_scheduler.loop())      # scheduled jobs (see scheduler.py)
    from vault_jobs import alert_loop, backup_loop
    from feedback import migrate_legacy
    await migrate_legacy()            # old Feedback + Personal Requests → new inbox (once)
    from invites import migrate_once as _invite_migrate
    await _invite_migrate()
    vault_tasks = [asyncio.create_task(backup_loop()), asyncio.create_task(alert_loop())]
    asyncio.create_task(_indexnow_ping())
    try:
        from miniagent import move_mini_chats_once
        await move_mini_chats_once()
    except Exception as e:
        print(f"[mini] project move skipped: {e}")
    from chats import guest_purge_loop as _guest_purge
    asyncio.create_task(_guest_purge())   # guest chats are not kept (26.7.15)
    try:
        await _resume_videos()   # keep watching clips that were rendering during a restart
    except Exception as e:
        print(f"video resume skipped: {e}")
    try:
        yield
    finally:
        reminder_task.cancel()
        for _t in vault_tasks:
            _t.cancel()
        try:
            await reminder_task
        except asyncio.CancelledError:
            pass


# The interactive API listing (/docs, /openapi.json) stays off in production: it maps every endpoint for an attacker.
_API_DOCS = os.getenv("API_DOCS", "").strip() == "1"
app = FastAPI(title="Zelpophai AI", version=VERSION, lifespan=lifespan,
              docs_url="/docs" if _API_DOCS else None, redoc_url="/redoc" if _API_DOCS else None,
              openapi_url="/openapi.json" if _API_DOCS else None)

app.include_router(auth_router)
from ads import router as ads_router
app.include_router(ads_router)   # 26.8: ads for Guest and Free users
from vault_session import router as vault_session_router
app.include_router(vault_session_router)   # 26.8.1: Vault opens at /v/<session token>
from wrapped import router as wrapped_router
app.include_router(wrapped_router)   # 26.7.21: your year with Zelpophai
from groupchats import router as groupchats_router
from workspace import router as workspace_router
from study import router as study_router
from tools import router as tools_router
app.include_router(tools_router)
app.include_router(workspace_router)
app.include_router(study_router)
app.include_router(groupchats_router)        # before chats_router: /api/chats/join/… must win
app.include_router(chats_router)
app.include_router(memories_router)
app.include_router(settings_router)
app.include_router(knowledge_router)
app.include_router(search_router)
app.include_router(files_router)
app.include_router(generate_router)
app.include_router(security_router)
app.include_router(codeexec_router)
app.include_router(codeagent_router)
app.include_router(miniagent_router)
app.include_router(showcase_router)
app.include_router(vault_router)
app.include_router(appdist_router)
app.include_router(image_router)
app.include_router(video_router)
app.include_router(feedback_vault_router)   # before the vault router so /api/vault/feedback/* is matched here
app.include_router(feedback_router)
app.include_router(persona_router)
app.include_router(email_router)
app.include_router(invites_router)
app.include_router(staff_router)
app.include_router(announcements_router)
app.include_router(billing_router)
app.include_router(google_router)
app.include_router(google_page_router)
app.include_router(system_router)
app.include_router(analytics_router)
app.include_router(global_controls_router)
app.include_router(personality_router)
app.include_router(audit_router)
from livepages import router as livepages_router
app.include_router(livepages_router)
from scheduler import router as scheduler_router
app.include_router(scheduler_router)


# ─────────────────────────────────────────────────────────────────────────────
# REFERRAL SYSTEM
# ─────────────────────────────────────────────────────────────────────────────

from database import User, Referral, Chat, Message, Reminder, async_session
from sqlalchemy import select, func, update, delete
from database import InviteToken, UsedDevice


def _generate_token():
    return secrets.token_urlsafe(32)


@app.post("/api/referral/generate")
async def referral_generate(request: Request, db=Depends(get_db)):
    user = await get_current_user_from_cookie(request, db)
    if user.username.startswith("guest_"):
        raise HTTPException(status_code=403, detail="Guests cannot generate invite links")
    existing = await db.execute(
        select(InviteToken).where(InviteToken.referrer_id == user.id, InviteToken.used == False)
    )
    active = existing.scalar_one_or_none()
    if active:
        return {"token": active.token, "created_at": active.created_at.isoformat()}
    token = InviteToken(token=_generate_token(), referrer_id=user.id)
    db.add(token)
    await db.commit()
    await db.refresh(token)
    return {"token": token.token, "created_at": token.created_at.isoformat()}


@app.get("/api/referral/stats")
async def referral_stats(request: Request, db=Depends(get_db)):
    user = await get_current_user_from_cookie(request, db)
    if user.username.startswith("guest_"):
        raise HTTPException(status_code=403, detail="Guests cannot view referral stats")
    total_result = await db.execute(
        select(func.count()).where(Referral.referrer_id == user.id)
    )
    total = total_result.scalar() or 0
    rewarded_result = await db.execute(
        select(func.count()).where(Referral.referrer_id == user.id, Referral.rewarded == True)
    )
    rewarded = rewarded_result.scalar() or 0
    pending = total - rewarded
    has_pro = getattr(user, "is_pro", False) and getattr(user, "pro_plan", "") == "referral_pro"
    earned_from_referrals = has_pro or rewarded > 0
    return {
        "total": total,
        "rewarded": rewarded,
        "pending": pending,
        "required": REFERRAL_REQUIRED,
        "has_pro": has_pro,
        "earned_from_referrals": earned_from_referrals,
        "pro_days": REFERRAL_PRO_DAYS,
    }


@app.post("/api/referral/admin/reset")
async def referral_admin_reset(request: Request, db=Depends(get_db)):
    """TEMPORARY owner tool: wipe a user's referral progress so they can earn the
    invite-friends reward again. Owner-only; removed in a later version."""
    user = await get_current_user_from_cookie(request, db)
    if not (user.role == "owner" or user.username == "WANZU-IBRAHIM"):
        raise HTTPException(status_code=403, detail="Owner only")
    body = await request.json()
    target_name = (body.get("username") or "").strip()
    if not target_name:
        raise HTTPException(status_code=400, detail="username required")
    tgt = (
        await db.execute(select(User).where(User.username == target_name))
    ).scalar_one_or_none()
    if not tgt:
        raise HTTPException(status_code=404, detail="User not found")
    deleted = (
        await db.execute(
            select(func.count()).where(Referral.referrer_id == tgt.id)
        )
    ).scalar() or 0
    await db.execute(delete(Referral).where(Referral.referrer_id == tgt.id))
    if getattr(tgt, "pro_plan", "") == "referral_pro":
        tgt.is_pro = False
        tgt.pro_plan = ""
        tgt.trial_end = None
    await db.commit()
    return {"message": f"Reset invite progress for {target_name}", "deleted": deleted}


@app.get("/api/referral/link")
async def referral_link(request: Request, db=Depends(get_db)):
    user = await get_current_user_from_cookie(request, db)
    if user.username.startswith("guest_"):
        raise HTTPException(status_code=403, detail="Guests cannot get invite links")
    existing = await db.execute(
        select(InviteToken).where(InviteToken.referrer_id == user.id, InviteToken.used == False)
    )
    active = existing.scalar_one_or_none()
    if not active:
        active = InviteToken(token=_generate_token(), referrer_id=user.id)
        db.add(active)
        await db.commit()
        await db.refresh(active)
    base = os.getenv("FRONTEND_URL", "").strip().rstrip("/")
    if not base:
        # Build from the incoming request so scheme + host + port are correct
        base = str(request.base_url).rstrip("/")
    return {"link": f"{base}/i/{active.token}", "token": active.token}


@app.get("/i/{token}")
async def invite_page(token: str, request: Request):
    async with async_session() as db:
        result = await db.execute(
            select(InviteToken).where(InviteToken.token == token)
        )
        invite = result.scalar_one_or_none()
        if not invite or invite.used:
            return RedirectResponse(url="/")
        try:
            invite.clicks = (invite.clicks or 0) + 1      # "your link was opened N times"
            await db.commit()
        except Exception:
            pass
        ref_result = await db.execute(
            select(User).where(User.id == invite.referrer_id)
        )
        referrer = ref_result.scalar_one_or_none()
        if not referrer:
            return RedirectResponse(url="/")
    resp = RedirectResponse(url=f"/invite.html?token={token}")
    resp.set_cookie(
        key="zenith_invite_token",
        value=token,
        httponly=True,
        samesite="lax",
        secure=(request.url.scheme == "https"),
        max_age=7 * 24 * 3600,
    )
    return resp


@app.get("/invite.html", response_class=HTMLResponse)
async def serve_invite_page():
    return _static_page("invite.html")


@app.get("/api/referral/validate")
async def validate_invite_token(request: Request, db=Depends(get_db)):
    token = request.query_params.get("token", "")
    device_id = request.query_params.get("device_id", "").strip()
    if not token:
        raise HTTPException(status_code=400, detail="Token required")
    # Device already joined Zelpophai AI → it can never use another invite link.
    # Client device_ids are spoofable, so the server-side network fingerprint
    # (IP + User-Agent) counts too — same network that already joined via an
    # invite gets the same "already joined" treatment even after incognito.
    if device_id:
        dev_result = await db.execute(
            select(UsedDevice).where(UsedDevice.device_id == device_id)
        )
        used = dev_result.scalar_one_or_none()
        if used:
            user_result = await db.execute(select(User).where(User.id == used.user_id))
            owner = user_result.scalar_one_or_none()
            if owner and not owner.is_deleted:
                return {
                    "device_already_joined": True,
                    "detail": "This device already joined Zelpophai AI",
                    "username": owner.username,
                }
    net_fp = _server_fingerprint(request)
    if net_fp:
        net_result = await db.execute(
            select(UsedDevice).where(
                UsedDevice.ip_fp == net_fp,
                UsedDevice.source == "invite",
            )
        )
        used_net = net_result.scalar_one_or_none()
        if used_net:
            user_result = await db.execute(select(User).where(User.id == used_net.user_id))
            owner = user_result.scalar_one_or_none()
            if owner and not owner.is_deleted:
                return {
                    "device_already_joined": True,
                    "detail": "This device already joined Zelpophai AI",
                    "username": owner.username,
                }
    result = await db.execute(
        select(InviteToken).where(InviteToken.token == token)
    )
    invite = result.scalar_one_or_none()
    if invite and invite.used:
        raise HTTPException(status_code=410, detail="This invite link has already been used")
    if not invite:
        raise HTTPException(status_code=404, detail="Invite link not found or invalid")
    ref_result = await db.execute(
        select(User).where(User.id == invite.referrer_id)
    )
    referrer = ref_result.scalar_one_or_none()
    return {
        "referrer_name": referrer.username if referrer else "Someone",
        "created_at": invite.created_at.isoformat(),
    }


app.mount("/static", StaticFiles(directory="static"), name="static")
from files import UPLOAD_DIR as _UPLOAD_DIR
app.mount("/uploads", StaticFiles(directory=_UPLOAD_DIR), name="uploads")


# ─────────────────────────────────────────────────────────────────────────────
# PUBLIC CHAT SHARES
# ─────────────────────────────────────────────────────────────────────────────

_FILE_MARK_RE = re.compile(r"\n*\[File(?: content)?:\s*([^\]\n]+)\]\n?")


def _public_message_text(content: str, role: str) -> str:
    """What a shared page may show. Users' attached files are summarised as
    "📎 name" — their contents were sent to the AI, not meant for the public."""
    text = content or ""
    if role == "user" and "[File" in text:
        parts = _FILE_MARK_RE.split(text)
        names = []
        for n in parts[1::2]:
            n = n.strip()
            if n and n not in names:
                names.append(n)
        text = parts[0].rstrip()
        if names:
            text = (text + "\n\n" if text else "") + "  ·  ".join("📎 " + n for n in names)
    return text


async def _load_share(db, share_id: str):
    chat = (await db.execute(select(Chat).where(Chat.share_id == share_id))).scalar_one_or_none()
    if not chat:
        return None, []
    q = select(Message).where(Message.chat_id == chat.id)
    if chat.share_upto:
        q = q.where(Message.id <= chat.share_upto)
    msgs = (await db.execute(q.order_by(Message.id))).scalars().all()
    return chat, msgs


def _share_snippet(msgs) -> str:
    for m in msgs:
        if m.role == "assistant" and (m.content or "").strip():
            t = re.sub(r"<zfile\b[^>]*name=\"([^\"]+)\"[^>]*>.*?(</zfile>|$)", r"[\1]", m.content, flags=re.S)
            t = re.sub(r"!\[[^\]]*\]\([^)]*\)|```.*?```|<[^>]+>", " ", t, flags=re.S)
            t = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", t)
            t = re.sub(r"[#*_>`|-]+", " ", t)
            t = re.sub(r"\s+", " ", t).strip()
            if t:
                return (t[:157] + "…") if len(t) > 160 else t
    return "A conversation shared from Zelpophai AI — the AI that chats, makes files, images and videos."


@app.get("/s/{share_id}", response_class=HTMLResponse)
async def shared_chat_page(share_id: str, request: Request):
    """Serve the share page with real link-preview tags (WhatsApp, X, Telegram
    and Facebook read these from the HTML; they never run the page's JS)."""
    import html as _h
    page = open("static/share.html", encoding="utf-8-sig").read()
    async with async_session() as db:
        chat, msgs = await _load_share(db, share_id[:64])
    if chat:
        title = f"{chat.title or 'Shared chat'} — Zelpophai AI"
        desc = _share_snippet(msgs)
    else:
        title, desc = "Shared chat — Zelpophai AI", "This shared chat isn't available."
    base = (os.getenv("FRONTEND_URL", "").strip().rstrip("/") or str(request.base_url).rstrip("/"))
    url = f"{base}/s/{_h.escape(share_id[:64])}"
    t, d = _h.escape(title, quote=True), _h.escape(desc, quote=True)
    # (lambdas, so backslashes in a chat title can't be read as regex escapes)
    page = re.sub(r'<meta property="og:title"[^>]*>', lambda _m: f'<meta property="og:title" id="og-title" content="{t}">', page, count=1)
    page = re.sub(r'<meta property="og:description"[^>]*>', lambda _m: f'<meta property="og:description" content="{d}">', page, count=1)
    page = re.sub(r"<title>.*?</title>", lambda _m: f"<title>{t}</title>", page, count=1, flags=re.S)
    extra = (f'<meta name="description" content="{d}">\n    <meta property="og:url" content="{url}">\n'
             f'    <meta name="twitter:card" content="summary_large_image">\n    <meta name="twitter:title" content="{t}">\n'
             f'    <meta name="twitter:description" content="{d}">\n    <meta name="robots" content="noindex">\n')
    page = re.sub(r'\s*<meta name="description"[^>]*>', "", page)
    if 'name="robots"' in page:
        extra = extra.replace('    <meta name="robots" content="noindex">\n', "")
    page = page.replace("</head>", "    " + extra + "</head>", 1)
    import appmode
    return HTMLResponse(appmode.inject(page))


_report_hits: dict = {}


@app.post("/api/s/{share_id}/report")
async def report_shared_chat(share_id: str, request: Request, db=Depends(get_db)):
    """Anyone can report a shared chat; it goes to the Vault's Safety queue."""
    ip = (request.headers.get("x-forwarded-for", "").split(",")[0].strip() or (request.client.host if request.client else ""))
    now = time.time()
    hits = [t for t in _report_hits.get(ip, []) if now - t < 3600]
    if len(hits) >= 5:
        raise HTTPException(status_code=429, detail="Thanks — you've already sent several reports. Please try later.")
    _report_hits[ip] = hits + [now]
    try:
        body = await request.json()
    except Exception:
        body = {}
    reason = re.sub(r"\s+", " ", str(body.get("reason") or "")).strip()[:400]
    chat, msgs = await _load_share(db, share_id[:64])
    if not chat:
        raise HTTPException(status_code=404, detail="Shared chat not found")
    excerpt = " | ".join((m.content or "")[:150] for m in msgs[:3])
    from vault_events import report_share
    report_share(share_id[:64], chat.id, chat.user_id, reason or "Reported by a visitor", excerpt)
    return {"ok": True}


@app.post("/api/s/{share_id}/continue")
async def continue_shared_chat(share_id: str, request: Request, db=Depends(get_db)):
    """Copy a shared conversation (only the public snapshot, with attached
    files reduced to their names) into the visitor's own chats so they can keep
    talking to the AI from where it left off."""
    from chats import _new_link_id
    from database import UsageLog
    user = await get_current_user_from_cookie(request, db)
    chat, msgs = await _load_share(db, share_id[:64])
    if not chat:
        raise HTTPException(status_code=404, detail="Shared chat not found")
    if chat.user_id == user.id:
        return {"link_id": chat.link_id, "own": True}
    start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    used = (await db.execute(select(func.count()).select_from(UsageLog).where(
        UsageLog.user_id == user.id, UsageLog.action == "share_continue", UsageLog.created_at >= start))).scalar() or 0
    if used >= 30:
        raise HTTPException(status_code=429, detail="You've continued a lot of shared chats today. Try again tomorrow.")
    msgs = [m for m in msgs if m.role in ("user", "assistant") and (m.content or "").strip()][-200:]
    if not msgs:
        raise HTTPException(status_code=400, detail="This shared chat is empty")
    new = Chat(user_id=user.id, title=((chat.title or "Shared chat")[:90]), link_id=_new_link_id())
    db.add(new)
    await db.flush()
    for m in msgs:
        text = _public_message_text(m.content, m.role)
        if m.role == "assistant" and "<zfile" in text:
            # The original files belong to the sharer; keep their text, not their links.
            text = re.sub(r'<zfile\b[^>]*?name="([^"]*)"[^>]*>(.*?)(?:</zfile>|$)',
                          lambda x: "\n\n**📄 " + x.group(1) + "** (file from the shared chat)\n\n" + x.group(2).strip() + "\n\n",
                          text, flags=re.S)
        db.add(Message(chat_id=new.id, role=m.role, content=text))
    db.add(UsageLog(user_id=user.id, action="share_continue"))
    await db.commit()
    return {"link_id": new.link_id, "chat_id": new.id}


@app.get("/api/s/{share_id}")
async def get_shared_chat(share_id: str):
    """Public read-only view of a shared conversation (no auth)."""
    async with async_session() as db:
        chat, msgs = await _load_share(db, share_id[:64])
        if not chat:
            raise HTTPException(status_code=404, detail="Shared chat not found")
        messages = [
            {
                "id": m.id,
                "role": m.role,
                "content": _public_message_text(m.content, m.role),
                "created_at": m.created_at.isoformat() if m.created_at else "",
                "viewer_reactions": m.viewer_reactions or "{}",
            }
            for m in msgs
        ]
        owner_name = "Anonymous"
        if not chat.share_anon:
            owner = await db.get(User, chat.user_id)
            if owner:
                owner_name = (getattr(owner, "display_name", "") or owner.username)
        return {
            "title": chat.title,
            "shared_at": chat.shared_at.isoformat() if chat.shared_at else "",
            "message_count": len(messages),
            "owner": owner_name,
            "anonymous": bool(chat.share_anon),
            "messages": messages,
        }


@app.post("/api/s/{share_id}/messages/{message_id}/react")
async def react_shared_message(share_id: str, message_id: int, request: Request):
    """Anonymous viewer reactions on a shared chat. Counts per emoji, capped to stop spam."""
    import json
    body = await request.json()
    emoji = (body.get("emoji") or "").strip()[:8]
    remove = bool(body.get("remove"))
    if not emoji:
        raise HTTPException(status_code=400, detail="Emoji required")
    async with async_session() as db:
        chat_result = await db.execute(
            select(Chat).where(Chat.share_id == share_id)
        )
        chat = chat_result.scalar_one_or_none()
        if not chat:
            raise HTTPException(status_code=404, detail="Shared chat not found")
        q = select(Message).where(Message.id == message_id, Message.chat_id == chat.id)
        if chat.share_upto:
            q = q.where(Message.id <= chat.share_upto)  # only messages in the public snapshot
        msg = (await db.execute(q)).scalar_one_or_none()
        if not msg:
            raise HTTPException(status_code=404, detail="Message not found")
        try:
            counts = json.loads(msg.viewer_reactions or "{}")
        except Exception:
            counts = {}
        current = int(counts.get(emoji, 0))
        if remove:
            counts[emoji] = current - 1
            if counts[emoji] <= 0:
                counts.pop(emoji, None)
        else:
            counts[emoji] = min(current + 1, 99)
        msg.viewer_reactions = json.dumps(counts)
        await db.commit()
        return {"viewer_reactions": counts}


# ─────────────────────────────────────────────────────────────────────────────
# USAGE METER (free-tier nudge)
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/api/usage/meter")
async def usage_meter(request: Request, db=Depends(get_db)):
    """What this person has used today, and when it starts again."""
    import limits_config as LC
    user = await get_current_user_from_cookie(request, db)
    plan = LC.plan_of(user)
    nums = (await LC.load(db)).get(plan, LC.DEFAULTS["free"])
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    from database import UsageLog

    async def used(actions):
        q = select(func.count()).select_from(UsageLog).where(
            UsageLog.user_id == user.id, UsageLog.created_at >= today_start)
        q = q.where(UsageLog.action.in_(list(actions))) if isinstance(actions, (list, tuple)) else q.where(UsageLog.action == actions)
        return (await db.execute(q)).scalar() or 0

    counts = {
        "messages": await used("message"),
        "images": await used("image_gen"),
        "files": await used(("file_upload", "file_edit", "file_tool", "document_gen")),
        "videos": await used("video_gen"),
        "mini": await used("mini_agent"),
        "coding": await used("code_agent"),
    }
    # Scheduled jobs aren't a daily count — it's how many the person has set up.
    try:
        from database import ScheduledJob
        counts["jobs"] = (await db.execute(select(func.count()).select_from(ScheduledJob)
                                           .where(ScheduledJob.user_id == user.id))).scalar() or 0
    except Exception:
        counts["jobs"] = 0
    items = []
    for key, label, _about in LC.FIELDS:
        if key == "cooldown":
            continue
        lim = nums.get(key)
        items.append({"key": key, "label": label.replace(" a day", ""), "used": counts.get(key, 0),
                      "limit": lim, "left": None if lim is None else max(0, lim - counts.get(key, 0))})
    cooldown_until = getattr(user, "cooldown_until", None)
    if cooldown_until and cooldown_until.tzinfo is None:
        cooldown_until = cooldown_until.replace(tzinfo=timezone.utc)
    if cooldown_until and cooldown_until <= datetime.now(timezone.utc):
        cooldown_until = None
    return {
        "plan": plan, "plan_label": LC.PLAN_LABELS.get(plan, plan),
        "items": items, "resets_at": LC.resets_at(),
        # kept for anything still reading the old shape
        "messages_today": counts["messages"], "limit": nums.get("messages"),
        "is_pro": bool(getattr(user, "is_pro", False) or getattr(user, "is_ultimate", False)),
        "cooldown_until": cooldown_until.isoformat() if cooldown_until else None,
    }


# ─────────────────────────────────────────────────────────────────────────────
# REMINDERS (scheduled in-app push, in-process loop)
# ─────────────────────────────────────────────────────────────────────────────

class ReminderRequest(BaseModel):
    text: str
    run_at: str  # ISO datetime
    repeat_days: int = 0


@app.get("/api/reminders")
async def list_reminders(request: Request, db=Depends(get_db)):
    user = await get_current_user_from_cookie(request, db)
    result = await db.execute(
        select(Reminder).where(Reminder.user_id == user.id).order_by(Reminder.next_run_at)
    )
    return {"reminders": [
        {"id": r.id, "text": r.text, "next_run_at": (r.next_run_at if r.next_run_at.tzinfo else r.next_run_at.replace(tzinfo=timezone.utc)).isoformat(), "repeat_days": r.repeat_days}
        for r in result.scalars().all()
    ]}


@app.post("/api/reminders")
async def create_reminder(req: ReminderRequest, request: Request, db=Depends(get_db)):
    user = await get_current_user_from_cookie(request, db)
    text = (req.text or "").strip()
    if not text:
        raise HTTPException(status_code=400, detail="Reminder text required")
    try:
        next_run = datetime.fromisoformat(req.run_at.replace("Z", "+00:00"))
        if next_run.tzinfo is None:
            next_run = next_run.replace(tzinfo=timezone.utc)
        next_run = next_run.astimezone(timezone.utc)
    except Exception:
        raise HTTPException(status_code=400, detail="run_at must be ISO datetime")
    if next_run < datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="run_at must be in the future")
    reminder = Reminder(user_id=user.id, text=text[:500], next_run_at=next_run, repeat_days=max(0, int(req.repeat_days)))
    db.add(reminder)
    await db.commit()
    await db.refresh(reminder)
    return {"message": "Reminder scheduled", "id": reminder.id}


@app.patch("/api/reminders/{reminder_id}")
async def update_reminder(reminder_id: int, request: Request, db=Depends(get_db)):
    """Edit a reminder: its text, when it goes off, or how often it repeats. Also used for snooze."""
    user = await get_current_user_from_cookie(request, db)
    rem = (await db.execute(select(Reminder).where(Reminder.id == reminder_id, Reminder.user_id == user.id))).scalar_one_or_none()
    if not rem:
        raise HTTPException(status_code=404, detail="Reminder not found")
    body = await request.json()
    if "text" in body:
        text = str(body.get("text") or "").strip()
        if not text:
            raise HTTPException(status_code=400, detail="Write what to remind you about.")
        rem.text = text[:500]
    if "run_at" in body:
        try:
            nxt = datetime.fromisoformat(str(body["run_at"]).replace("Z", "+00:00"))
            nxt = (nxt if nxt.tzinfo else nxt.replace(tzinfo=timezone.utc)).astimezone(timezone.utc)
        except Exception:
            raise HTTPException(status_code=400, detail="That date and time isn't valid.")
        if nxt < datetime.now(timezone.utc):
            raise HTTPException(status_code=400, detail="Pick a time in the future.")
        rem.next_run_at = nxt
    if "repeat_days" in body:
        try:
            rem.repeat_days = max(0, min(365, int(body.get("repeat_days") or 0)))
        except Exception:
            rem.repeat_days = 0
    await db.commit()
    return {"id": rem.id, "text": rem.text, "next_run_at": (rem.next_run_at if rem.next_run_at.tzinfo else rem.next_run_at.replace(tzinfo=timezone.utc)).isoformat(), "repeat_days": rem.repeat_days}


@app.post("/api/reminders/{reminder_id}/delete")
async def delete_reminder(reminder_id: int, request: Request, db=Depends(get_db)):
    user = await get_current_user_from_cookie(request, db)
    result = await db.execute(
        select(Reminder).where(Reminder.id == reminder_id, Reminder.user_id == user.id)
    )
    rem = result.scalar_one_or_none()
    if not rem:
        raise HTTPException(status_code=404, detail="Reminder not found")
    await db.delete(rem)
    await db.commit()
    return {"message": "Reminder deleted"}


async def _reminder_loop():
    """Checks due reminders every 30s and pushes them as in-app notifications."""
    while True:
        try:
            async with async_session() as db:
                now = datetime.now(timezone.utc)
                due = await db.execute(select(Reminder).where(Reminder.next_run_at <= now))
                for rem in due.scalars().all():
                    user = await db.get(User, rem.user_id)
                    if user:
                        existing = getattr(user, "pending_notification", "")
                        entry = f"⏰ Reminder: {rem.text}"
                        user.pending_notification = (existing + "\n" + entry).strip()
                    if rem.repeat_days > 0:
                        nxt = now + timedelta(days=rem.repeat_days)
                        rem.next_run_at = nxt
                        rem.last_run_at = now
                    else:
                        await db.delete(rem)
                await db.commit()
        except Exception as e:
            print(f"reminder loop: {e}")
        await asyncio.sleep(30)


# ─────────────────────────────────────────────────────────────────────────────
# PUBLIC STATUS PAGE
# ─────────────────────────────────────────────────────────────────────────────

@app.get("/status", response_class=HTMLResponse)
async def status_page():
    return _static_page("status.html")


@app.get("/api/status")
async def api_status(request: Request, db=Depends(get_db)):
    status = {"app": "ok", "version": VERSION, "time": datetime.now(timezone.utc).isoformat(), "database": "ok"}
    try:
        from sqlalchemy import text as _text
        await db.execute(_text("SELECT 1"))
    except Exception:
        status["database"] = "error"
    try:
        from ai import _get_openrouter_keys
        status["ai_keys"] = len(_get_openrouter_keys())
        status["ai"] = "ok" if status["ai_keys"] else "unconfigured"
    except Exception:
        status["ai"] = "error"
    try:
        from sqlalchemy import text as _text
        res = await db.execute(_text("SELECT value FROM system_settings WHERE key='ai_enabled'"))
        row = res.fetchone()
        status["ai_enabled"] = (row[0] if row else "on")
    except Exception:
        pass
    return status


@app.get("/api/debug/keys")
async def debug_keys(request: Request, db=Depends(get_db)):
    # Owner-only; exposes key rotation state (prefixes only, never full keys).
    user = await get_current_user_from_cookie(request, db)
    if not is_owner(user):
        raise HTTPException(status_code=403, detail="Owner only")
    from ai import _get_openrouter_keys
    keys = _get_openrouter_keys()
    return {"count": len(keys), "prefixes": [k[:12] + "..." for k in keys]}

# Changes on every deploy (Railway restarts the app), so open pages can tell
# when a newer website is live and refresh themselves (static/js/freshness.js).
BUILD_ID = os.getenv("RAILWAY_DEPLOYMENT_ID") or os.getenv("RAILWAY_GIT_COMMIT_SHA") or str(int(time.time()))


@app.get("/api/version")
async def api_version():
    return JSONResponse({"version": VERSION, "build": BUILD_ID}, headers={"Cache-Control": "no-store"})


@app.get("/api/changelog")
async def get_changelog(request: Request, db=Depends(get_db)):
    """Returns only NEWLY-ADDED changelog entries for the logged-in user (prepended
    to the top since their last 'seen' watermark), so older releases' features stop
    repeating. Guests/anon get the full lists and the app falls back to local tracking."""
    try:
        user = await get_current_user_from_cookie(request, db)
    except HTTPException:
        user = None
    if user and not user.username.startswith("guest_"):
        seen_user = getattr(user, "changelog_seen_user", 0) or 0
        seen_staff = getattr(user, "changelog_seen_staff", 0) or 0
        u_new = max(0, len(USER_CHANGELOG) - seen_user)
        user_changes = USER_CHANGELOG[:u_new]
        # STAFF list = user entries + staff extras; staff extras prepend within their block.
        extras = STAFF_CHANGELOG[len(USER_CHANGELOG):]
        extras_seen = max(0, seen_staff - len(USER_CHANGELOG))
        extra_new = max(0, len(extras) - extras_seen)
        staff_changes = user_changes + extras[:extra_new]
        authed = True
    else:
        user_changes = USER_CHANGELOG
        staff_changes = STAFF_CHANGELOG
        authed = False
    return {
        "version": VERSION,
        "changes": user_changes,
        "user_changes": user_changes,
        "staff_changes": staff_changes,
        "authed": authed,
    }


_VER_RE = re.compile(r"^(\d+\.\d+(?:\.\d+)?)\s+")


def _changelog_groups(entries):
    """Group the flat changelog into releases: an entry that starts with a
    version number opens a new release; the entries after it belong to it."""
    groups = []
    for e in entries:
        m = _VER_RE.match(e)
        if m or not groups:
            groups.append({"version": m.group(1) if m else "", "items": []})
        groups[-1]["items"].append(_VER_RE.sub("", e, count=1))
    return groups


@app.get("/api/changelog/all")
async def changelog_all():
    """Full user-facing history for the What's new page (public)."""
    return {"version": VERSION, "releases": _changelog_groups(USER_CHANGELOG)}


@app.get("/whats-new")
async def whats_new_page():
    return _static_page("whats-new.html")


@app.post("/api/changelog/seen")
async def changelog_seen(request: Request, db=Depends(get_db)):
    user = await get_current_user_from_cookie(request, db)
    if user.username.startswith("guest_"):
        return {"ok": True}
    body = await request.json()
    which = body.get("list", "user")
    if which == "staff":
        # The staff list includes the user entries (user_changes + extras), so
        # acknowledging it must clear both watermarks or the user block would
        # keep reappearing on every reload for staff.
        user.changelog_seen_staff = len(STAFF_CHANGELOG)
        user.changelog_seen_user = len(USER_CHANGELOG)
    else:
        user.changelog_seen_user = len(USER_CHANGELOG)
    await db.commit()
    return {"ok": True}


# ── Page shells ───────────────────────────────────────────────────────────────
# Every page that people keep open for days carries a stamp of the version it
# was built from. freshness.js compares that stamp with /api/version, so an old
# copy out of the offline cache is spotted on the very first load instead of
# only when a new release lands while the tab happens to be open.
_SHELL_CACHE: dict[str, tuple[float, str]] = {}


def _static_page(name: str) -> HTMLResponse:
    """A plain page from static/, with the app-mode/copyright snippet added."""
    import appmode
    with open(os.path.join("static", name), encoding="utf-8-sig") as fh:
        return HTMLResponse(appmode.inject(fh.read()), headers={"Cache-Control": "no-cache"})


def _shell(name: str, extra_head: str = "") -> HTMLResponse:
    """Serve one of the app's HTML shells with the current build stamped in."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static", name)
    try:
        mt = os.path.getmtime(path)
    except OSError:
        return FileResponse(f"static/{name}")
    hit = _SHELL_CACHE.get(name)
    if hit and hit[0] == mt:
        html = hit[1]
    else:
        with open(path, "r", encoding="utf-8") as fh:
            html = fh.read()
        stamp = f'<meta name="zp-build" content="{VERSION}|{BUILD_ID}">'
        import appmode
        html = appmode.inject(html)
        html = html.replace("</head>", f"    {stamp}\n</head>", 1) if "</head>" in html else stamp + html
        _SHELL_CACHE[name] = (mt, html)
    if extra_head:
        html = html.replace("</head>", f"    {extra_head}\n</head>", 1)
    # The shell must never be served from a browser or proxy cache, or the stamp
    # inside it goes stale and the app can't tell it is out of date.
    return HTMLResponse(html, headers={"Cache-Control": "no-store, must-revalidate"})


@app.get("/", response_class=HTMLResponse)
async def landing():
    """Serve the landing page, injecting search-engine verification tags when
    the corresponding env vars are set (Railway-friendly, no code edits)."""
    tags = []
    gsv = (os.getenv("GOOGLE_SITE_VERIFICATION") or "").strip()
    if gsv:
        tags.append(f'<meta name="google-site-verification" content="{gsv}">')
    bing = (os.getenv("BING_SITE_VERIFICATION") or "").strip()
    if bing:
        tags.append(f'<meta name="msvalidate.01" content="{bing}">')
    return _shell("index.html", "\n    ".join(tags))


@app.get("/app", response_class=HTMLResponse)
async def chat_app():
    return _shell("app.html")


@app.get("/app/c/{link_id}", response_class=HTMLResponse)
async def chat_app_link(link_id: str, request: Request, db=Depends(get_db)):
    """ChatGPT-style deep link to a specific chat (/app/c/<link_id>).
    Logged-out visitors get a clear 'please log in' page instead of being silently
    bounced to the welcome screen. Ownership is enforced client-side via by-link."""
    try:
        await get_current_user_from_cookie(request, db)
    except HTTPException:
        return RedirectResponse(
            url=f"/denied.html?reason=login&link={link_id}",
            status_code=302,
        )
    return _shell("app.html")


@app.get("/app/join/{code}", response_class=HTMLResponse)
async def chat_join_link(code: str, request: Request, db=Depends(get_db)):
    """An invite into someone's shared chat. Logged-out visitors are sent to log
    in first; the code waits in their browser and the app picks it up after."""
    import re as _re
    if not _re.fullmatch(r"[A-Za-z0-9]{6,32}", code or ""):
        return RedirectResponse(url="/app", status_code=302)
    try:
        await get_current_user_from_cookie(request, db)
    except HTTPException:
        import json
        return HTMLResponse('<!doctype html><meta charset="utf-8"><title>Join a chat on Zelpophai</title>'
                            '<script>try{localStorage.setItem("zp_join",' + json.dumps(code) + ')}catch(e){}'
                            'location.replace("/")</script>')
    return _shell("app.html")


@app.get("/app/a/{code}", response_class=HTMLResponse)
async def assistant_link(code: str, request: Request, db=Depends(get_db)):
    """A shared custom assistant. Logged-out visitors log in first; the code waits."""
    import re as _re
    if not _re.fullmatch(r"[A-Za-z0-9]{6,32}", code or ""):
        return RedirectResponse(url="/app", status_code=302)
    try:
        await get_current_user_from_cookie(request, db)
    except HTTPException:
        import json
        return HTMLResponse('<!doctype html><meta charset="utf-8"><title>A Zelpophai assistant</title>'
                            '<script>try{localStorage.setItem("zp_asst",' + json.dumps(code) + ')}catch(e){}'
                            'location.replace("/")</script>')
    return _shell("app.html")


@app.get("/denied.html", response_class=HTMLResponse)
async def denied_page():
    return _static_page("denied.html")


@app.get("/admin", response_class=HTMLResponse)
async def admin_page():
    return FileResponse("static/admin.html")


# 26.8.1: no /vault address any more — the Vault opens at a one-off /v/<session token> (vault_session.py).


@app.get("/app/vault-auth", response_class=HTMLResponse)
async def vault_auth_page():
    return FileResponse("static/vault-auth.html")


@app.get("/code", response_class=HTMLResponse)
async def coding_agent_app():
    # Coding AGT. is its own app with its own address, start page and install icon.
    return _shell("coding-agent.html")


@app.get("/app/coding-agent")
async def coding_agent_page(request: Request):
    # Old address: carry on to the new one (keeps ?project=…).
    q = request.url.query
    return RedirectResponse(url="/code" + (f"?{q}" if q else ""), status_code=302)


def _legal_page(name: str) -> HTMLResponse:
    """Privacy / Terms with the contact line filled in from CONTACT_EMAIL."""
    import html as _h
    import appmode
    page = appmode.inject(open(os.path.join("static", "legal", name), encoding="utf-8").read())
    email = (os.getenv("CONTACT_EMAIL") or "mihariser@gmail.com").strip()
    if re.fullmatch(r"[^@\s<>\"']+@[^@\s<>\"']+\.[A-Za-z]{2,}", email):
        e = _h.escape(email)
        contact = (f'email <a href="mailto:{e}">{e}</a>, or use <b>Feedback</b> '
                   'in the app (sidebar → More).')
    else:
        contact = ('use <b>Feedback</b> in the app (sidebar → More) — '
                   '<a href="/app">open Zelpophai</a>. For account deletion, send the request while logged in to that account.')
    return HTMLResponse(page.replace("{{CONTACT}}", contact), headers={"Cache-Control": "public, max-age=600"})


@app.get("/privacy", response_class=HTMLResponse)
@app.get("/privacy-policy", response_class=HTMLResponse, include_in_schema=False)
async def privacy_page():
    return _legal_page("privacy.html")


@app.get("/terms", response_class=HTMLResponse)
@app.get("/terms-of-service", response_class=HTMLResponse, include_in_schema=False)
async def terms_page():
    return _legal_page("terms.html")


@app.get("/mini", response_class=HTMLResponse)
async def mini_page():
    # Zelpophai Mini panel (opened by Ctrl+Shift+Z in the Windows app).
    return _shell("mini.html")


@app.get("/code/{share_id}", response_class=HTMLResponse)
async def shared_code_page(share_id: str):
    # Read-only view of a shared Coding AGT. project (the page loads it by id).
    return _shell("coding-agent.html")


# ---------------------------------------------------------------- SEO ----
# Public base URL used for canonical links, Open Graph and the sitemap.
import site_address
SITE_BASE = site_address.base()


@app.get("/robots.txt", include_in_schema=False)
async def robots_txt():
    body = (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /app\n"
        "Disallow: /app/\n"
        "Disallow: /api/\n"
        "Disallow: /admin\n"
        "Disallow: /vault\n"
        "Disallow: /denied.html\n"
        "\n"
        f"Sitemap: {SITE_BASE}/sitemap.xml\n"
    )
    return PlainTextResponse(body, media_type="text/plain")


# Public pages search engines should list. lastmod = when this build started,
# which on Railway is the last deploy.
_SITEMAP_PAGES = [("/", "1.0", "weekly"), ("/download", "0.8", "weekly"), ("/whats-new", "0.6", "weekly"),
                  ("/privacy", "0.3", "monthly"), ("/terms", "0.3", "monthly")]
_DEPLOYED = datetime.now(timezone.utc).strftime("%Y-%m-%d")


@app.get("/sitemap.xml", include_in_schema=False)
async def sitemap_xml():
    entries = "".join(
        f"<url><loc>{SITE_BASE}{path}</loc><lastmod>{_DEPLOYED}</lastmod>"
        f"<changefreq>{freq}</changefreq><priority>{prio}</priority></url>"
        for path, prio, freq in _SITEMAP_PAGES
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f"{entries}</urlset>"
    )
    return Response(content=xml, media_type="application/xml")


# IndexNow (Bing, Yandex, Seznam, Naver…): tells them right away when the
# public pages change. The key is public by design; it only proves we own the site.
INDEXNOW_KEY = os.getenv("INDEXNOW_KEY", "da804247d282f872304442b631ee5271").strip()


@app.get("/{key}.txt", include_in_schema=False)
async def indexnow_key(key: str):
    if not INDEXNOW_KEY or key != INDEXNOW_KEY:
        raise HTTPException(status_code=404, detail="Not found")
    return PlainTextResponse(INDEXNOW_KEY)


async def _indexnow_ping():
    """Once per deploy, ask IndexNow engines to recrawl the public pages."""
    if not INDEXNOW_KEY or not SITE_BASE.startswith("https://") or os.getenv("INDEXNOW_DISABLE"):
        return
    await asyncio.sleep(60)  # let the new deploy take traffic first
    try:
        import httpx
        host = SITE_BASE.split("://", 1)[1].split("/", 1)[0]
        async with httpx.AsyncClient(timeout=15) as c:
            r = await c.post("https://api.indexnow.org/indexnow", json={
                "host": host, "key": INDEXNOW_KEY, "keyLocation": f"{SITE_BASE}/{INDEXNOW_KEY}.txt",
                "urlList": [SITE_BASE + p for p, _, _ in _SITEMAP_PAGES],
            })
            print(f"IndexNow ping: {r.status_code}")
    except Exception as e:
        print(f"IndexNow ping skipped: {e}")


@app.middleware("http")
async def seo_headers(request: Request, call_next):
    """Keep private/authenticated areas out of search indexes."""
    try:
        response = await call_next(request)
    except Exception as e:
        from vault_events import log_error
        log_error("server", f"{type(e).__name__}: {e}", f"{request.method} {request.url.path}")
        raise
    path = request.url.path
    if response.status_code >= 500:
        from vault_events import log_error
        log_error("server", f"HTTP {response.status_code}", f"{request.method} {path}")
    if (
        path.startswith("/app")
        or path.startswith("/api")
        or path.startswith("/admin")
        or         path.startswith("/vault")
        or path.startswith("/v/")
        or path.startswith("/denied")
        or path.startswith("/s/")
        or path.startswith("/i/")
        or path.startswith("/code/")
        or path == "/mini"
    ):
        response.headers["X-Robots-Tag"] = "noindex, nofollow"
    # Baseline browser protections on every response.
    h = response.headers
    h.setdefault("X-Content-Type-Options", "nosniff")                 # never guess a file's type
    h.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    if "content-security-policy" not in h:
        # Zelpophai may only be framed by itself (stops click-jacking); no plugins; no <base> hijacking.
        h["Content-Security-Policy"] = "frame-ancestors 'self'; object-src 'none'; base-uri 'self'"
    h.setdefault("X-Frame-Options", "SAMEORIGIN")
    if request.url.scheme == "https" or request.headers.get("x-forwarded-proto", "") == "https":
        h.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if path.startswith("/api/") and "cache-control" not in h and h.get("content-type", "").startswith("application/json"):
        h["Cache-Control"] = "no-store"                                # private answers are never cached by proxies
    # Every page registers /static/sw.js with scope "/". Browsers refuse a scope
    # above the script's own folder unless this header is present, so the service
    # worker (installable app, offline cache, push notifications) never started.
    if path == "/static/sw.js":
        response.headers["Service-Worker-Allowed"] = "/"
    # Always check for a newer copy of pages and app code (a quick 304 when
    # nothing changed), so the website, the Windows app and the Android app show
    # a new design the moment it's deployed instead of an old cached copy.
    if "cache-control" not in response.headers:
        ctype = response.headers.get("content-type", "")
        if (path.endswith((".js", ".css", ".html", ".json", ".webmanifest"))
                or ctype.startswith("text/html")):
            response.headers["Cache-Control"] = "no-cache"
    return response


@app.middleware("http")
async def move_to_canonical(request: Request, call_next):
    """Web browsers on the old Railway address (or on www.) go to zelpophai.com.

    A permanent 301 is what tells search engines the site has moved, so they
    carry its listing across. The installed apps, API calls, update checks and
    static files are never redirected — see site_address.redirect_for().
    """
    to = site_address.redirect_for(
        request.headers.get("host", ""), request.method, request.url.path,
        request.url.query, request.headers.get("user-agent", ""))
    if to:
        return RedirectResponse(to, status_code=301)
    return await call_next(request)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=5000, reload=True)
