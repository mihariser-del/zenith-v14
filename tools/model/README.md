# Zelpophai 1 — our own fine-tuned model

Base model: **GLM 5.3 Flash** on Fireworks (`accounts/fireworks/models/glm-5p3-flash`), trained with LoRA.
It's the one base Fireworks can serve a custom LoRA for **pay-per-use** (Specialized Model Inference, preview —
request access on Fireworks), at base-model prices (~$0.15 in / $0.50 out per 1M tokens), so there's no
monthly GPU bill.

1. `gen_data.py` — a teacher model (Claude Opus 5.5 via OpenRouter) writes example chats in Zelpophai's voice
   across 20 topics (homework, coding, Roblox/Minecraft, writing, Uganda context, Luganda/Swahili, app features,
   honesty about live info, safe refusals, multi-turn…). Each is checked, then saved as OpenAI-format JSONL.
   No user chats are used. Pilot: 48 examples for $1.43 (~$0.03 each).
2. Upload the JSONL to Fireworks and run LoRA SFT on GLM 5.3 Flash (rank ≤ 64 for serverless serving).
3. Load the adapter serverless, then add "Zelpophai 1" as a model in the app.

Keys (OpenRouter, Fireworks) are only ever passed as environment variables — never committed.
