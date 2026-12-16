import os
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime, Float, ForeignKey, create_engine, UniqueConstraint
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase, relationship
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    openrouter_api_key: str = ""
    openrouter_api_keys: str = ""
    secret_key: str = "change-me"
    database_url: str = ""

    model_config = {"env_file": ".env", "extra": "allow"}

    def get_openrouter_keys(self) -> list[str]:
        """Return list of OpenRouter API keys, supporting rotation.
        Priority: OPENROUTER_API_KEYS env (comma-separated) > openrouter_api_keys field > openrouter_api_key fallback.
        """
        raw = os.getenv("OPENROUTER_API_KEYS") or self.openrouter_api_keys or self.openrouter_api_key or ""
        return [k.strip() for k in raw.split(",") if k.strip()]


def _resolve_secret_key() -> str:
    """Return a strong SECRET_KEY, never a known-weak value from source.

    Priority: SECRET_KEY env (unless it is the old dev default) >
    SECRET_KEY_FILE > persisted secret_key.txt (on /data if writable) >
    freshly generated. Fresh secrets are persisted so sessions survive restarts.
    """
    provided = os.getenv("SECRET_KEY", "").strip()
    if provided and provided not in ("change-me", "zenith-dev", "secret"):
        return provided
    candidates = [p.strip() for p in (os.getenv("SECRET_KEY_FILE", ""), "/data/secret_key.txt", "secret_key.txt")]
    for path in candidates:
        if path and os.path.exists(path):
            try:
                content = open(path, "r", encoding="utf-8").read().strip()
                if content:
                    return content
            except Exception as e:
                print(f"[security] could not read {path}: {e}")
    import secrets
    new_key = secrets.token_urlsafe(48)
    for path in candidates:
        if not path:
            continue
        try:
            with open(path, "w", encoding="utf-8") as f:
                f.write(new_key)
            os.chmod(path, 0o600)
            print(f"[security] Wrote a generated SECRET_KEY to {path} — keep this file safe.")
            return new_key
        except Exception as e:
            print(f"[security] could not persist SECRET_KEY to {path}: {e}")
    print("[WARNING] SECRET_KEY is generated per-boot (sessions won't survive restarts). Set SECRET_KEY or SECRET_KEY_FILE in production.")
    return new_key


def _fernet():
    """Fernet cipher whose key is derived from SECRET_KEY (stable across restarts)."""
    from cryptography.fernet import Fernet
    import base64, hashlib
    key = base64.urlsafe_b64encode(hashlib.sha256((settings.secret_key or "change-me").encode()).digest())
    return Fernet(key)


def random_password(length: int = 13) -> str:
    """Generate a random password of letters+digits (used for first-run owner
    and the Owner's emergency password rotation)."""
    import secrets as _secrets
    import string as _string
    chars = _string.ascii_letters + _string.digits
    return "".join(_secrets.choice(chars) for _ in range(length))


def encrypt_pending_password(plaintext: str) -> str:
    if not plaintext:
        return ""
    return _fernet().encrypt(plaintext.encode()).decode()


def decrypt_pending_password(ciphertext: str) -> str:
    if not ciphertext:
        return ""
    try:
        return _fernet().decrypt(ciphertext.encode()).decode()
    except Exception:
        return ""


def _can_write(path: str) -> bool:
    import os
    try:
        test = os.path.join(path, ".zenith_write_test")
        with open(test, "w") as f: f.write("ok")
        os.remove(test)
        return True
    except Exception:
        return False


def _resolve_db_url(env_url: str = "") -> str:
    import os
    # Prefer /data volume ONLY if it exists AND is writable. Otherwise
    # the app runs as non-root and the volume is root-owned -> crash loop.
    # Docs fix: set RAILWAY_RUN_UID=0 env var. Code fix: fallback gracefully.
    if os.path.isdir("/data"):
        if not env_url.startswith("postgres") and _can_write("/data"):
            return "sqlite+aiosqlite:////data/zenith.db"
        if not _can_write("/data"):
            print("WARNING: /data exists but not writable (set RAILWAY_RUN_UID=0). Falling back to ephemeral DB.")
    if env_url:
        url = env_url
        if url.startswith("postgres"):
            return url.replace("postgres://", "postgresql+asyncpg://").replace("postgresql://", "postgresql+asyncpg://")
        return url
    if os.path.isdir("/data") and _can_write("/data"):
        return "sqlite+aiosqlite:////data/zenith.db"
    return "sqlite+aiosqlite:///zenith.db"

settings = Settings()
settings.database_url = _resolve_db_url(settings.database_url or os.getenv("DATABASE_URL", ""))
settings.secret_key = _resolve_secret_key()
engine = create_async_engine(settings.database_url, echo=False)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    email = Column(String(120), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    is_admin = Column(Boolean, default=False)
    role = Column(String(20), default="user")  # user | admin | owner
    banned_by = Column(String(50), default="")  # actor role: admin | owner
    is_banned = Column(Boolean, default=False)
    ban_reason = Column(String(500), default="")
    is_deleted = Column(Boolean, default=False)
    deleted_by = Column(String(50), default="")  # admin | owner
    token_version = Column(Integer, default=0)
    profile = Column(Text, default="")              # JSON: age band + what they use Zelpophai for
    pending_password = Column(Text, default="")
    pending_password_by = Column(String(50), default="")  # admin | owner
    # Billing - Pro/Ultimate
    is_pro = Column(Boolean, default=False)
    is_ultimate = Column(Boolean, default=False)
    pro_plan = Column(String(20), default="")  # pro_monthly, pro_annual, ultimate_monthly, ultimate_annual
    trial_end = Column(DateTime, nullable=True)
    stripe_customer_id = Column(String(100), default="")
    stripe_subscription_id = Column(String(100), default="")
    # Rate limit - guest pause after 60 msgs (30 min window, blocks chat + images)
    last_pause_at = Column(DateTime, nullable=True)
    # Cooldown timer for logged-in tiers: dynamic (free 1-18h, pro 10-30min / 60 on exploit)
    # and fixed 1h for the file editor/generator system. Blocks every limited action until then.
    cooldown_until = Column(DateTime, nullable=True)
    # Presence
    last_seen = Column(DateTime, nullable=True)
    # Admin permissions (JSON string): {"ban_users":true,"reset_password":true,"view_messages":true,"manage_chats":true}
    permissions = Column(Text, default="")
    # Pending notification (role change, etc)
    pending_notification = Column(Text, default="")
    # Chosen helper — staff selected by the Owner to assist during shutdowns
    is_chosen = Column(Boolean, default=False)
    # Owner-given tags, comma separated: "friend" (perks) and "trusted" (Trusted Admin).
    tags = Column(String(200), default="")
    # Personality Mirror: dynamically derived profile of how the user writes,
    # used to make Zelpophai AI mirror their tone/formality/energy in replies.
    personality_enabled = Column(Boolean, default=True)
    personality_profile = Column(Text, default="")  # JSON profile from the analyzer
    personality_updated_at = Column(DateTime, nullable=True)
    # Password reset token (forgot-password) with expiry
    reset_token = Column(String(64), default="")
    reset_token_expires = Column(DateTime, nullable=True)
    # Referral system — unique code for inviting others
    referral_code = Column(String(10), unique=True, nullable=True)
    # Changelog "seen" watermark: count of entries already acknowledged. New
    # entries are prepended to the top, so unseen = list[: len - seen].
    changelog_seen_user = Column(Integer, default=0)
    changelog_seen_staff = Column(Integer, default=0)
    # Email: "" not checked · "checked" passed the checks · "verified" confirmed with a code
    email_status = Column(String(12), default="")
    pending_email = Column(String(120), default="")
    email_code_hash = Column(String(64), default="")
    email_code_expires = Column(DateTime, nullable=True)
    email_code_tries = Column(Integer, default=0)
    email_prompt_at = Column(DateTime, nullable=True)      # when the 7-day grace period started
    invite_rewards = Column(String(120), default="")       # invite milestones already rewarded, e.g. "1,3,5"
    # Vault PIN gate — true once the staff member has enabled the PIN lock.
    # The PIN itself is stored server-side only (bcrypt). pin_attempts /
    # pin_locked_until implement the server-side lockout.
    pin_enabled = Column(Boolean, default=False)
    pin_hash = Column(String(255), nullable=True)
    pin_attempts = Column(Integer, default=0)
    pin_locked_until = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    chats = relationship("Chat", back_populates="user", cascade="all, delete-orphan")
    memories = relationship("Memory", back_populates="user", cascade="all, delete-orphan")
    settings = relationship("UserSettings", back_populates="user", uselist=False, cascade="all, delete-orphan")
    knowledge_bases = relationship("KnowledgeBase", back_populates="user", cascade="all, delete-orphan")
    files = relationship("UploadedFile", back_populates="user", cascade="all, delete-orphan")
    login_history = relationship("LoginHistory", back_populates="user", cascade="all, delete-orphan")
    usage_logs = relationship("UsageLog", back_populates="user", cascade="all, delete-orphan")
    requests = relationship("UserRequest", back_populates="user", cascade="all, delete-orphan")


class CodeProject(Base):
    """A Coding AGT. project: a small set of files saved for one user."""
    __tablename__ = "code_projects"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(80), default="Untitled project")
    kind = Column(String(20), default="web")      # web | python | sql | blank
    files = Column(Text, default="{}")            # JSON {"path": "content"}
    chat = Column(Text, default="")              # 26.5: the agent conversation (JSON list), shown in Recents
    share_id = Column(String(64), unique=True, index=True, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class UsageLog(Base):
    __tablename__ = "usage_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    action = Column(String(30), nullable=False)  # image_gen, file_upload, file_edit, message
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    user = relationship("User", back_populates="usage_logs")


class VideoJob(Base):
    """One AI video generation request (OpenRouter /api/v1/videos job)."""
    __tablename__ = "video_jobs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    chat_id = Column(Integer, nullable=True, index=True)
    provider_job_id = Column(String(120), default="")
    model = Column(String(80), default="")
    prompt = Column(Text, default="")
    duration = Column(Integer, default=6)
    aspect = Column(String(8), default="16:9")
    status = Column(String(20), default="pending")   # pending, in_progress, completed, failed
    url = Column(String(200), default="")
    error = Column(Text, default="")
    usage_log_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class Chat(Base):
    __tablename__ = "chats"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(100), default="New Chat")
    link_id = Column(String(64), unique=True, index=True, nullable=True)
    share_id = Column(String(64), unique=True, index=True, nullable=True)
    shared_at = Column(DateTime, nullable=True)
    # A share is a snapshot: only messages up to this id are public.
    share_upto = Column(Integer, nullable=True)
    # Hide the owner's name on the shared page.
    share_anon = Column(Boolean, default=False)
    # Shared chats (26.1): an invite code others use to join and talk in it together.
    invite_code = Column(String(32), unique=True, index=True, nullable=True)
    is_group = Column(Boolean, default=False)
    project_id = Column(Integer, nullable=True, index=True)      # 26.2
    assistant_id = Column(Integer, nullable=True, index=True)    # 26.2
    pinned = Column(Boolean, default=False)
    folder = Column(String(50), default="")
    model = Column(String(100), default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    user = relationship("User", back_populates="chats")
    messages = relationship("Message", back_populates="chat", cascade="all, delete-orphan", order_by="Message.id")
    files = relationship("UploadedFile", back_populates="chat")


class Project(Base):
    """A project: chats, files and standing instructions kept together (26.2)."""
    __tablename__ = "projects"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(80), nullable=False)
    emoji = Column(String(16), default="📁")
    color = Column(String(16), default="#6366f1")
    instructions = Column(Text, default="")
    kind = Column(String(20), default="")      # 26.7.28: "mini" = the project Zelpophai Mini saves into
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class Assistant(Base):
    """A custom assistant someone made: its own instructions, knowledge and starters (26.2)."""
    __tablename__ = "assistants"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    name = Column(String(60), nullable=False)
    emoji = Column(String(16), default="🤖")
    color = Column(String(16), default="#ec4899")
    description = Column(String(300), default="")
    instructions = Column(Text, default="")
    starters = Column(Text, default="[]")          # JSON list of up to 4 example prompts
    share_code = Column(String(32), unique=True, index=True, nullable=True)
    uses = Column(Integer, default=0)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class AssistantSave(Base):
    """Someone else's shared assistant that a person added to their list."""
    __tablename__ = "assistant_saves"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    assistant_id = Column(Integer, ForeignKey("assistants.id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class WorkItem(Base):
    """A file or note inside a project or an assistant's knowledge."""
    __tablename__ = "work_items"
    id = Column(Integer, primary_key=True, autoincrement=True)
    owner_kind = Column(String(16), nullable=False)          # project | assistant
    owner_id = Column(Integer, nullable=False, index=True)
    name = Column(String(200), default="")
    content = Column(Text, default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class Canvas(Base):
    """A piece of writing or code being worked on in the Canvas panel (26.2)."""
    __tablename__ = "canvases"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    chat_id = Column(Integer, ForeignKey("chats.id", ondelete="CASCADE"), nullable=True, index=True)
    message_id = Column(Integer, nullable=True)
    slot = Column(Integer, default=0)
    title = Column(String(150), default="Untitled")
    kind = Column(String(10), default="doc")                 # doc | code
    lang = Column(String(30), default="")
    content = Column(Text, default="")
    versions = Column(Text, default="[]")                    # [{t, note, content}] newest last, up to 30
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class StudyDeck(Base):
    __tablename__ = "study_decks"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(120), nullable=False)
    source = Column(String(200), default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class StudyCard(Base):
    __tablename__ = "study_cards"
    id = Column(Integer, primary_key=True, autoincrement=True)
    deck_id = Column(Integer, ForeignKey("study_decks.id", ondelete="CASCADE"), nullable=False, index=True)
    front = Column(Text, nullable=False)
    back = Column(Text, nullable=False)
    ease = Column(Float, default=2.5)
    interval = Column(Float, default=0)        # days
    reps = Column(Integer, default=0)
    lapses = Column(Integer, default=0)
    due_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)


class StudyDay(Base):
    """How many cards someone reviewed on a day (for the streak)."""
    __tablename__ = "study_days"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    day = Column(String(10), nullable=False)    # YYYY-MM-DD in the person's time zone
    reviewed = Column(Integer, default=0)
    correct = Column(Integer, default=0)


class UserData(Base):
    """Small per-person stores for the Tools (budget, spending, preferences…) — JSON by key (26.3)."""
    __tablename__ = "user_data"
    __table_args__ = (UniqueConstraint("user_id", "key", name="uq_user_data"),)
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    key = Column(String(40), nullable=False)
    value = Column(Text, default="{}")
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class Poll(Base):
    """A vote in a shared chat (26.3)."""
    __tablename__ = "polls"
    id = Column(Integer, primary_key=True, autoincrement=True)
    chat_id = Column(Integer, ForeignKey("chats.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, nullable=False)
    question = Column(String(300), nullable=False)
    options = Column(Text, default="[]")
    votes = Column(Text, default="{}")          # {user_id: option index}
    closed = Column(Boolean, default=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class ChatMember(Base):
    """Someone the chat's owner invited into a shared chat (26.1)."""
    __tablename__ = "chat_members"
    id = Column(Integer, primary_key=True, autoincrement=True)
    chat_id = Column(Integer, ForeignKey("chats.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    joined_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    last_seen_id = Column(Integer, default=0)


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    chat_id = Column(Integer, ForeignKey("chats.id", ondelete="CASCADE"), nullable=False, index=True)
    role = Column(String(20), nullable=False)  # user | assistant | system
    content = Column(Text, nullable=False)
    reactions = Column(Text, default="{}")
    viewer_reactions = Column(Text, default="{}")
    author_id = Column(Integer, nullable=True)     # who wrote a user message (shared chats)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    chat = relationship("Chat", back_populates="messages")


class Memory(Base):
    __tablename__ = "memories"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    content = Column(Text, nullable=False)
    category = Column(String(50), default="general")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))
    pinned = Column(Boolean, default=False)
    source = Column(String(10), default="you")          # you | auto | chat
    uses = Column(Integer, default=0)
    last_used_at = Column(DateTime, nullable=True)

    user = relationship("User", back_populates="memories")


class UserSettings(Base):
    __tablename__ = "user_settings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    system_prompt = Column(Text, default="You are Zelpophai AI, created by Wanzu Ibrahim. Answer accurately and helpfully.")
    personality = Column(String(50), default="default")
    model = Column(String(100), default="openai/gpt-6-luna")
    max_tokens = Column(Integer, default=2048)
    temperature = Column(Float, default=0.7)
    memory_enabled = Column(Boolean, default=True)
    display_name = Column(String(50), default="")
    persona = Column(Text, default="")                 # JSON: chosen personality, sliders, nickname, own personas

    user = relationship("User", back_populates="settings")


class KnowledgeBase(Base):
    __tablename__ = "knowledge_bases"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name = Column(String(100), nullable=False)
    description = Column(Text, default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    user = relationship("User", back_populates="knowledge_bases")
    items = relationship("KnowledgeItem", back_populates="knowledge_base", cascade="all, delete-orphan", order_by="KnowledgeItem.id")


class KnowledgeItem(Base):
    __tablename__ = "knowledge_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    kb_id = Column(Integer, ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False)
    content = Column(Text, nullable=False)
    source = Column(String(255), default="")
    source_type = Column(String(50), default="text")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    knowledge_base = relationship("KnowledgeBase", back_populates="items")


class UploadedFile(Base):
    __tablename__ = "uploaded_files"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    chat_id = Column(Integer, ForeignKey("chats.id", ondelete="SET NULL"), nullable=True)
    filename = Column(String(255), nullable=False)
    stored_name = Column(String(255), nullable=False)
    file_size = Column(Integer, default=0)
    mime_type = Column(String(100), default="application/octet-stream")
    version = Column(Integer, default=1)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    user = relationship("User", back_populates="files")
    chat = relationship("Chat", back_populates="files")


class LoginHistory(Base):
    __tablename__ = "login_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    ip_address = Column(String(45), default="")
    user_agent = Column(String(500), default="")
    login_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    success = Column(Boolean, default=True)

    user = relationship("User", back_populates="login_history")


class Feedback(Base):
    __tablename__ = "feedbacks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    username = Column(String(50), nullable=False)
    content = Column(Text, nullable=False)
    response = Column(Text, default="")
    response_by = Column(String(20), default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    responded_at = Column(DateTime, nullable=True)

    user = relationship("User")


class UserRequest(Base):
    __tablename__ = "user_requests"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    username = Column(String(50), nullable=False)
    content = Column(Text, nullable=False)
    reply = Column(Text, default="")
    reply_by = Column(String(20), default="")  # admin | owner
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    responded_at = Column(DateTime, nullable=True)

    user = relationship("User", back_populates="requests")


class Referral(Base):
    __tablename__ = "referrals"

    id = Column(Integer, primary_key=True, autoincrement=True)
    referrer_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    referred_username = Column(String(50), nullable=False)
    referred_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    referred_ip = Column(String(45), default="")
    referred_device = Column(String(64), default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    rewarded = Column(Boolean, default=False)
    counted = Column(Boolean, default=False)            # the friend became active, so this invite counts
    counted_at = Column(DateTime, nullable=True)

    referrer = relationship("User", foreign_keys=[referrer_id])
    referred = relationship("User", foreign_keys=[referred_user_id])


class InviteToken(Base):
    __tablename__ = "invite_tokens"

    id = Column(Integer, primary_key=True, autoincrement=True)
    token = Column(String(64), unique=True, nullable=False, index=True)
    referrer_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    used = Column(Boolean, default=False)
    used_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    used_by_username = Column(String(50), default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    used_at = Column(DateTime, nullable=True)
    clicks = Column(Integer, default=0)

    referrer = relationship("User", foreign_keys=[referrer_id], backref="invite_tokens")


class UsedDevice(Base):
    """Fingerprinted devices that have already joined Zelpophai AI (invite anti-farming)."""

    __tablename__ = "used_devices"

    id = Column(Integer, primary_key=True, autoincrement=True)
    device_id = Column(String(64), unique=True, nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    username = Column(String(50), default="")
    source = Column(String(16), default="")  # invite | landing | app
    ip = Column(String(45), default="", index=True)
    ip_fp = Column(String(64), default="", index=True)  # sha256(ip + user-agent)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class StaffMessage(Base):
    __tablename__ = "staff_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    username = Column(String(50), nullable=False)
    role = Column(String(20), default="admin")  # admin | owner
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    reply_to = Column(Integer, nullable=True)
    edited = Column(Boolean, default=False)
    reactions = Column(Text, default="{}")

    user = relationship("User")


class Announcement(Base):
    __tablename__ = "announcements"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    username = Column(String(50), nullable=False)
    role = Column(String(20), default="admin")  # admin | owner
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    # Broadcast audience: "*" (everyone) or JSON array of recipient user ids
    # (targeted broadcast). Empty = everyone (legacy rows).
    recipient = Column(Text, default="*")

    user = relationship("User")


class ActionLog(Base):
    __tablename__ = "action_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    actor_id = Column(Integer, nullable=True)
    actor_username = Column(String(50), default="")
    actor_role = Column(String(20), default="")  # owner | admin | user | system
    action = Column(String(50), nullable=False, index=True)  # ban, unban, reset_password, delete, role_change, ...
    target_id = Column(Integer, nullable=True)
    target_username = Column(String(50), default="")
    detail = Column(Text, default="")
    ip = Column(String(45), default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)


class Reminder(Base):
    __tablename__ = "reminders"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    text = Column(Text, nullable=False)
    next_run_at = Column(DateTime, nullable=False, index=True)
    repeat_days = Column(Integer, default=0)  # 0 = once, else repeat every N days
    last_run_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    user = relationship("User")


# ─────────────────────────────────────────── Vault (owner dashboard) data ──
class AiUsage(Base):
    """One AI call: which feature, which model, rough tokens and cost (USD)."""
    __tablename__ = "ai_usage"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=True, index=True)
    feature = Column(String(30), default="chat", index=True)   # chat, search, router, title, mini, code, image, video, news, voice
    model = Column(String(100), default="")
    in_tokens = Column(Integer, default=0)
    out_tokens = Column(Integer, default=0)
    cost = Column(Float, default=0.0)
    ok = Column(Boolean, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)


class Payment(Base):
    __tablename__ = "payments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=True, index=True)
    username = Column(String(50), default="")
    plan = Column(String(40), default="")
    amount = Column(Float, default=0.0)          # in `currency`
    currency = Column(String(8), default="usd")
    source = Column(String(20), default="stripe")  # stripe | gift | mock
    note = Column(String(300), default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)


class AdminNote(Base):
    __tablename__ = "admin_notes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    author = Column(String(50), default="")
    text = Column(Text, nullable=False)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class ErrorEvent(Base):
    __tablename__ = "error_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    kind = Column(String(20), default="server", index=True)   # server | ai | client
    message = Column(Text, default="")
    path = Column(String(300), default="")
    user_id = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)


class VaultAlert(Base):
    __tablename__ = "vault_alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    kind = Column(String(40), default="", index=True)
    level = Column(String(10), default="warn")   # info | warn | critical
    title = Column(String(200), default="")
    detail = Column(Text, default="")
    acknowledged = Column(Boolean, default=False, index=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)


class ContentFlag(Base):
    __tablename__ = "content_flags"

    id = Column(Integer, primary_key=True, autoincrement=True)
    kind = Column(String(20), default="message")   # message | share_report
    category = Column(String(30), default="")      # self_harm, violence, sexual_minors, hate, spam, report
    user_id = Column(Integer, nullable=True, index=True)
    chat_id = Column(Integer, nullable=True)
    message_id = Column(Integer, nullable=True)
    share_id = Column(String(64), default="")
    excerpt = Column(Text, default="")
    reason = Column(String(500), default="")
    status = Column(String(20), default="open", index=True)   # open | dismissed | actioned
    handled_by = Column(String(50), default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)


class ClientSeen(Base):
    """Which app (web / Windows / Android) and version each user last used."""
    __tablename__ = "client_seen"
    __table_args__ = (UniqueConstraint("user_id", "platform", name="uq_client_seen_user_platform"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=False, index=True)
    platform = Column(String(20), default="web")
    version = Column(String(30), default="")
    last_seen = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)


class ScheduledJob(Base):
    """A job Zelpophai does by itself on a schedule ("every morning at 8, send
    me the top news"). Each run is a normal answer written into the job's own
    chat, and the person is told when it's ready."""
    __tablename__ = "scheduled_jobs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    chat_id = Column(Integer, nullable=True)
    title = Column(String(80), default="")
    prompt = Column(Text, default="")
    every = Column(String(12), default="daily")      # daily | weekdays | weekly | once
    at = Column(String(5), default="08:00")          # HH:MM in the person's own time
    day = Column(Integer, default=0)                 # for weekly: 0 = Monday … 6 = Sunday
    tz = Column(String(64), default="UTC")
    enabled = Column(Boolean, default=True)
    next_run = Column(DateTime, nullable=True, index=True)
    last_run = Column(DateTime, nullable=True)
    last_status = Column(String(200), default="")
    runs = Column(Integer, default=0)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class AdCampaign(Base):
    """An ad Zelpophai shows to Guest and Free users (26.8): a card under a reply when it matches what the person
    asked about, and/or a short "watch an ad for more messages" spot. Sold directly by the Owner."""
    __tablename__ = "ad_campaigns"
    id = Column(Integer, primary_key=True, autoincrement=True)
    advertiser = Column(String(80), default="")
    title = Column(String(90), nullable=False)
    body = Column(String(240), default="")
    cta = Column(String(30), default="Learn more")
    link = Column(String(500), nullable=False)
    image_url = Column(String(500), default="")
    keywords = Column(Text, default="")          # comma-separated words or phrases ("pc setup, gaming chair")
    placement = Column(String(10), default="both")   # card | reward | both
    active = Column(Boolean, default=True)
    ends_at = Column(DateTime, nullable=True)
    impressions = Column(Integer, default=0)
    clicks = Column(Integer, default=0)
    rewards = Column(Integer, default=0)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class VaultSession(Base):
    """26.8.1: the Vault has no fixed address any more. After the PIN, a one-off session token is made and the
    Vault opens at /v/<token>. It only works for the person it was made for, and runs out after a while."""
    __tablename__ = "vault_sessions"
    token = Column(String(64), primary_key=True)
    user_id = Column(Integer, nullable=False, index=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    expires_at = Column(DateTime, nullable=False)
    last_used = Column(DateTime, nullable=True)
    ip = Column(String(64), default="")


class LivePage(Base):
    """A working page Zelpophai built in a chat (a calculator, quiz, game,
    chart…) that its owner chose to share with a link.

    Pages are only stored when someone presses Share; until then they live in
    the chat message itself. They are always served from /p/<slug> inside a
    browser sandbox, so a page can never read anyone's Zelpophai account.
    """
    __tablename__ = "live_pages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    slug = Column(String(24), unique=True, index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False)
    chat_id = Column(Integer, nullable=True)
    title = Column(String(120), default="")
    html = Column(Text, default="")
    views = Column(Integer, default=0)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class BlockedAddress(Base):
    """Places (IP addresses) that may not sign in.

    Added by the Owner from the Vault, or by Zelpophai itself after too many
    wrong passwords from the same place. `until` empty means it never expires.
    """
    __tablename__ = "blocked_addresses"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ip = Column(String(45), unique=True, index=True, nullable=False)
    reason = Column(String(300), default="")
    added_by = Column(String(50), default="")
    auto = Column(Boolean, default=False)
    tries = Column(Integer, default=0)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    until = Column(DateTime, nullable=True)


class PlanInterest(Base):
    """People who asked to be told when paid plans open."""
    __tablename__ = "plan_interest"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=False, unique=True)
    username = Column(String(50), default="")
    plan = Column(String(20), default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class FbTicket(Base):
    """One piece of feedback: a bug, idea, praise, problem, personal request or a quick rating."""
    __tablename__ = "fb_tickets"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=False, index=True)
    username = Column(String(50), nullable=False)
    kind = Column(String(20), default="other", index=True)      # bug | idea | praise | problem | request | pulse | other
    rating = Column(Integer, default=0)                         # 0 = none, 1-5 stars
    title = Column(String(140), default="")
    content = Column(Text, default="")
    screenshot = Column(String(300), default="")                # file path on the upload volume
    status = Column(String(20), default="new", index=True)      # new | seen | in_progress | planned | done | declined
    public = Column(Boolean, default=False, index=True)         # shown on the ideas board
    wants_public = Column(Boolean, default=False)               # author agreed to show it on the board
    anonymous = Column(Boolean, default=False)                  # hide the author's name on the board
    votes = Column(Integer, default=0)
    public_reply = Column(Text, default="")                     # official answer shown on the board
    context = Column(String(200), default="")                   # platform / app version
    source = Column(String(20), default="form")                 # form | pulse | legacy
    user_unread = Column(Integer, default=0)
    staff_unread = Column(Integer, default=1)
    first_reply_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)


class FbMessage(Base):
    """A reply inside a feedback thread."""
    __tablename__ = "fb_messages"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ticket_id = Column(Integer, nullable=False, index=True)
    author_id = Column(Integer, nullable=True)
    author = Column(String(50), default="")
    role = Column(String(10), default="user")                   # user | admin | owner | system
    content = Column(Text, default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class FbVote(Base):
    __tablename__ = "fb_votes"
    __table_args__ = (UniqueConstraint("ticket_id", "user_id", name="uq_fb_vote"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    ticket_id = Column(Integer, nullable=False, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class AnswerRating(Base):
    """Thumbs up / down on one AI answer."""
    __tablename__ = "answer_ratings"
    __table_args__ = (UniqueConstraint("message_id", "user_id", name="uq_answer_rating"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    message_id = Column(Integer, nullable=False, index=True)
    chat_id = Column(Integer, nullable=False, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    value = Column(Integer, default=1)                          # 1 = helpful, -1 = not helpful
    reason = Column(String(30), default="")
    comment = Column(Text, default="")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc), index=True)


class FbPulse(Base):
    """When each person was last asked "How is Zelpophai so far?" (at most once a month)."""
    __tablename__ = "fb_pulse"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, nullable=False, unique=True)
    asked_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    answered = Column(Boolean, default=False)


async def init_db():
    print(f"Using DB: {settings.database_url[:60]}...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        try:
            await conn.exec_driver_sql("CREATE TABLE IF NOT EXISTS system_settings (key VARCHAR(100) PRIMARY KEY, value TEXT)")
        except Exception as e:
            print(f"migration system_settings: {e}")
        for col, ddl in [
            ("is_banned", "BOOLEAN DEFAULT 0"),
            ("ban_reason", "VARCHAR(500) DEFAULT ''"),
            ("is_deleted", "BOOLEAN DEFAULT 0"),
            ("deleted_by", "VARCHAR(50) DEFAULT ''"),
            ("token_version", "INTEGER DEFAULT 0"),
            ("profile", "TEXT DEFAULT ''"),
            ("pending_password", "TEXT DEFAULT ''"),
            ("pending_password_by", "VARCHAR(50) DEFAULT ''"),
            ("role", "VARCHAR(20) DEFAULT 'user'"),
            ("banned_by", "VARCHAR(50) DEFAULT ''"),
            ("is_pro", "BOOLEAN DEFAULT 0"),
            ("is_ultimate", "BOOLEAN DEFAULT 0"),
            ("pro_plan", "VARCHAR(20) DEFAULT ''"),
            ("trial_end", "DATETIME"),
            ("stripe_customer_id", "VARCHAR(100) DEFAULT ''"),
            ("stripe_subscription_id", "VARCHAR(100) DEFAULT ''"),
            ("last_pause_at", "DATETIME"),
            ("cooldown_until", "DATETIME"),
            ("last_seen", "DATETIME"),
            ("permissions", "TEXT DEFAULT ''"),
            ("pending_notification", "TEXT DEFAULT ''"),
            ("is_chosen", "BOOLEAN DEFAULT 0"),
            ("tags", "VARCHAR(200) DEFAULT ''"),
            ("personality_enabled", "BOOLEAN DEFAULT 1"),
            ("personality_profile", "TEXT DEFAULT ''"),
            ("personality_updated_at", "DATETIME"),
            ("reset_token", "VARCHAR(64) DEFAULT ''"),
            ("reset_token_expires", "DATETIME"),
            ("referral_code", "VARCHAR(10) DEFAULT NULL"),
            ("changelog_seen_user", "INTEGER DEFAULT 0"),
            ("changelog_seen_staff", "INTEGER DEFAULT 0"),
            ("pin_enabled", "BOOLEAN DEFAULT 0"),
            ("pin_hash", "VARCHAR(255) DEFAULT NULL"),
            ("pin_attempts", "INTEGER DEFAULT 0"),
            ("pin_locked_until", "DATETIME"),
            ("email_status", "VARCHAR(12) DEFAULT ''"),
            ("pending_email", "VARCHAR(120) DEFAULT ''"),
            ("email_code_hash", "VARCHAR(64) DEFAULT ''"),
            ("email_code_expires", "DATETIME"),
            ("email_code_tries", "INTEGER DEFAULT 0"),
            ("email_prompt_at", "DATETIME"),
            ("invite_rewards", "VARCHAR(120) DEFAULT ''"),
        ]:
            try:
                await conn.exec_driver_sql(f"ALTER TABLE users ADD COLUMN {col} {ddl}")
            except Exception as e:
                print(f"migration {col}: {e}")
        try:
            await conn.exec_driver_sql("ALTER TABLE feedbacks ADD COLUMN response_by VARCHAR(20) DEFAULT ''")
        except Exception as e:
            print(f"migration response_by: {e}")
        try:
            await conn.exec_driver_sql("ALTER TABLE user_settings ADD COLUMN display_name VARCHAR(50) DEFAULT ''")
        except Exception as e:
            print(f"migration display_name: {e}")
        for _t, _col, _ddl in [
            ("user_settings", "persona", "TEXT DEFAULT ''"),
            ("memories", "pinned", "BOOLEAN DEFAULT 0"),
            ("memories", "source", "VARCHAR(10) DEFAULT 'you'"),
            ("memories", "uses", "INTEGER DEFAULT 0"),
            ("memories", "last_used_at", "DATETIME"),
            ("referrals", "counted", "BOOLEAN DEFAULT 0"),
            ("referrals", "counted_at", "DATETIME"),
            ("invite_tokens", "clicks", "INTEGER DEFAULT 0"),
            ("staff_messages", "reply_to", "INTEGER"),
            ("staff_messages", "edited", "BOOLEAN DEFAULT 0"),
            ("staff_messages", "reactions", "TEXT DEFAULT '{}'"),
            ("projects", "kind", "VARCHAR(20) DEFAULT ''"),
        ]:
            try:
                await conn.exec_driver_sql(f"ALTER TABLE {_t} ADD COLUMN {_col} {_ddl}")
            except Exception as e:
                print(f"migration {_t}.{_col}: {e}")
        try:
            await conn.exec_driver_sql("ALTER TABLE chats ADD COLUMN link_id VARCHAR(64)")
        except Exception as e:
            print(f"migration chats.link_id: {e}")
        for _col, _ddl in [
            ("share_id", "VARCHAR(64)"),
            ("shared_at", "DATETIME"),
            ("pinned", "BOOLEAN DEFAULT 0"),
            ("folder", "VARCHAR(50) DEFAULT ''"),
            ("model", "VARCHAR(100) DEFAULT ''"),
            ("share_upto", "INTEGER"),
            ("share_anon", "BOOLEAN DEFAULT 0"),
            ("invite_code", "VARCHAR(32)"),
            ("is_group", "BOOLEAN DEFAULT 0"),
            ("project_id", "INTEGER"),
            ("assistant_id", "INTEGER"),
        ]:
            try:
                await conn.exec_driver_sql(f"ALTER TABLE chats ADD COLUMN {_col} {_ddl}")
            except Exception as e:
                print(f"migration chats.{_col}: {e}")
        try:
            await conn.exec_driver_sql("CREATE UNIQUE INDEX IF NOT EXISTS ix_chats_invite_code ON chats (invite_code)")
        except Exception as e:
            print(f"migration chats.invite_code index: {e}")
        try:
            cols = [r[1] for r in (await conn.exec_driver_sql("PRAGMA table_info(messages)")).fetchall()]
            if "author_id" not in cols:
                await conn.exec_driver_sql("ALTER TABLE messages ADD COLUMN author_id INTEGER")
        except Exception as e:
            print(f"migration messages.author_id: {e}")
        try:
            await conn.exec_driver_sql("ALTER TABLE messages ADD COLUMN reactions TEXT DEFAULT '{}'")
        except Exception as e:
            print(f"migration messages.reactions: {e}")
        try:
            await conn.exec_driver_sql("ALTER TABLE messages ADD COLUMN viewer_reactions TEXT DEFAULT '{}'")
        except Exception as e:
            print(f"migration messages.viewer_reactions: {e}")
        for _col in ["ip", "ip_fp"]:
            try:
                await conn.exec_driver_sql(f"ALTER TABLE used_devices ADD COLUMN {_col} VARCHAR(64) DEFAULT ''")
            except Exception as e:
                print(f"migration used_devices.{_col}: {e}")
        try:
            await conn.exec_driver_sql("""CREATE TABLE IF NOT EXISTS reminders (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                text TEXT NOT NULL,
                next_run_at DATETIME NOT NULL,
                repeat_days INTEGER DEFAULT 0,
                last_run_at DATETIME,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )""")
        except Exception as e:
            print(f"migration reminders: {e}")
        # Backfill link_id for any existing chats missing it
        try:
            import secrets
            backfill_rows = await conn.exec_driver_sql("SELECT id FROM chats WHERE link_id IS NULL OR link_id = ''")
            for row in backfill_rows.fetchall():
                await conn.exec_driver_sql(
                    "UPDATE chats SET link_id = ? WHERE id = ?",
                    (secrets.token_hex(16), row[0]),
                )
        except Exception as e:
            print(f"migration chats.link_id backfill: {e}")
        try:
            await conn.exec_driver_sql("""CREATE TABLE IF NOT EXISTS referrals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                referrer_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                referred_username VARCHAR(50) NOT NULL,
                referred_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                referred_ip VARCHAR(45) DEFAULT '',
                referred_device VARCHAR(64) DEFAULT '',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                rewarded BOOLEAN DEFAULT 0
            )""")
        except Exception as e:
            print(f"migration referrals: {e}")
        try:
            await conn.exec_driver_sql("ALTER TABLE referrals ADD COLUMN referred_ip VARCHAR(45) DEFAULT ''")
        except Exception as e:
            pass  # column already exists
        try:
            await conn.exec_driver_sql("ALTER TABLE referrals ADD COLUMN referred_device VARCHAR(64) DEFAULT ''")
        except Exception as e:
            pass  # column already exists
        try:
            await conn.exec_driver_sql("""CREATE TABLE IF NOT EXISTS invite_tokens (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                token VARCHAR(64) NOT NULL UNIQUE,
                referrer_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                used BOOLEAN DEFAULT 0,
                used_by_user_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                used_by_username VARCHAR(50) DEFAULT '',
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                used_at DATETIME
            )""")
        except Exception as e:
            print(f"migration invite_tokens: {e}")
        # Action audit log table + announcements audience column
        try:
            await conn.run_sync(Base.metadata.create_all)
        except Exception as e:
            print(f"migration create_all: {e}")
        try:
            await conn.exec_driver_sql("ALTER TABLE announcements ADD COLUMN recipient TEXT DEFAULT '*'")
        except Exception as e:
            pass  # column already exists
        try:
            await conn.exec_driver_sql("ALTER TABLE code_projects ADD COLUMN chat TEXT DEFAULT ''")
        except Exception:
            pass  # column already exists
    async with async_session() as session:
        from sqlalchemy import select
        import bcrypt, os
        # Bootstrap: only the OWNER account is auto-created (supreme role).
        # Intentionally NO default admin account — admins are created/promoted by the owner.
        owner_username = os.getenv("OWNER_USERNAME", "WANZU-IBRAHIM").strip()
        owner_result = await session.execute(select(User).where(User.username == owner_username))
        owner = owner_result.scalar_one_or_none()
        if not owner:
            # Owner password comes from the OWNER_PASSWORD env var. There is deliberately
            # NO built-in default any more (a password written in the code is a password
            # anyone with the code knows). If the env var is missing, a strong random one
            # is generated and printed ONCE to the deploy logs so you can log in and
            # rotate it from vault > EMERGENCY.
            import secrets
            wanted = os.getenv("OWNER_PASSWORD", "").strip()
            generated = False
            if not wanted:
                wanted = secrets.token_urlsafe(18)
                generated = True
            owner = User(username=owner_username, email=f"{owner_username}@zenith.local",
                         password_hash=bcrypt.hashpw(wanted.encode(), bcrypt.gensalt()).decode(), is_admin=True, role="owner",
                         is_pro=True, is_ultimate=True, pro_plan="owner_ultimate")
            session.add(owner)
            await session.commit()
            if generated:
                print(f"[bootstrap] Owner '{owner_username}' created. OWNER_PASSWORD was not set, so a one-time "
                      f"password was generated: {wanted}  -- log in and change it now (vault > EMERGENCY), "
                      f"or set OWNER_PASSWORD on Railway.")
            else:
                print(f"[bootstrap] Owner '{owner_username}' created (password from OWNER_PASSWORD).")
        else:
            owner.is_admin = True
            owner.role = "owner"
            # The Owner always holds the top plan — no trial clock, nothing to renew.
            owner.is_pro = True
            owner.is_ultimate = True
            if (owner.pro_plan or "") in ("", "pro_trial", "referral_pro", "invite_pro", "invite_ultimate", "gift_ultimate_until"):
                owner.pro_plan = "owner_ultimate"
            owner.trial_end = None
            await session.commit()
        # Sync role for admins (they are is_admin but role might still be 'user' from migration)
        from sqlalchemy import update
        try:
            await session.execute(update(User).where(User.is_admin == True, User.role.in_(["user", ""])).values(role="admin"))
            await session.commit()
        except Exception as e:
            print(f"sync admin role: {e}")
        # Move people off models that were removed from the picker. This used to
        # reset EVERY ":free" model on every boot, so anyone who picked the free
        # Nemotron model lost that choice on each deploy. Now only models that are
        # no longer offered get moved, and models still in the list are left alone.
        try:
            from user_settings import PRESET_MODELS as _PRESETS
            _keep = [m["id"] for m in _PRESETS]
            _sa = __import__("sqlalchemy")
            _params = {f"k{i}": mid for i, mid in enumerate(_keep)}
            _params["freepat"] = "%:free"
            _in = ", ".join(f":k{i}" for i in range(len(_keep))) or "''"
            await session.execute(
                _sa.text(
                    "UPDATE user_settings SET model='openai/gpt-6-luna' "
                    "WHERE (model LIKE :freepat OR model IN ('qwen/qwen-2.5-7b-instruct','openai/gpt-4o-mini')) "
                    f"AND model NOT IN ({_in})"
                ),
                _params,
            )
            await session.commit()
        except Exception as e:
            print(f"retired-model cleanup: {e}")
        # NOTE: a one-time "clear all PRO tags from non-staff users" cleanup used to
        # live here. Because init runs on every boot, it silently removed every
        # customer's paid Pro/Ultimate plan on each deploy or restart. Removed.
        # Auto-assign Ultimate to owners and admins
        try:
            await session.execute(
                __import__("sqlalchemy").text("UPDATE users SET is_pro=1, is_ultimate=1 WHERE is_admin=1 OR role IN ('owner','admin')")
            )
            await session.commit()
            print("auto-ultimate for staff")
        except Exception as e:
            print(f"auto-ultimate staff: {e}")
        # Backfill empty banned_by/deleted_by for old records
        try:
            await session.execute(
                __import__("sqlalchemy").text("UPDATE users SET banned_by='Staff' WHERE is_banned=1 AND (banned_by='' OR banned_by IS NULL)")
            )
            await session.execute(
                __import__("sqlalchemy").text("UPDATE users SET deleted_by='Staff' WHERE is_deleted=1 AND (deleted_by='' OR deleted_by IS NULL)")
            )
            await session.commit()
            print("backfilled banned_by/deleted_by")
        except Exception as e:
            print(f"backfill banned/deleted: {e}")


async def get_db():
    async with async_session() as session:
        yield session
