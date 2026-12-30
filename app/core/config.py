"""Application configuration loaded from environment variables."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # General
    env: Literal["development", "production", "test"] = "development"
    frontend_url: str = "http://localhost:5173"
    # Comma-separated extra CORS origins (e.g. the Vercel preview domain)
    extra_cors_origin: str = ""
    # Public URL of this API (used in links inside emails, e.g. unsubscribe)
    public_api_url: str = "http://localhost:8000"

    # Supabase
    supabase_url: str = Field(default="", validation_alias="SUPABASE_URL")
    supabase_anon_key: str = Field(default="", validation_alias="SUPABASE_ANON_KEY")
    supabase_service_role_key: str = Field(default="", validation_alias="SUPABASE_SERVICE_ROLE_KEY")
    # Only set if the project has NOT migrated to asymmetric JWKS signing keys.
    supabase_jwt_secret: str = Field(default="", validation_alias="SUPABASE_JWT_SECRET")
    supabase_http_timeout: float = Field(default=30.0, validation_alias="SUPABASE_HTTP_TIMEOUT")

    # Email. mock = log the email instead of sending (default until Resend is wired).
    email_mode: Literal["mock", "resend"] = "mock"
    resend_api_key: str = Field(default="", validation_alias="RESEND_API_KEY")
    resend_from_email: str = Field(default="noreply@example.com", validation_alias="RESEND_FROM_EMAIL")
    resend_from_name: str = Field(default="My LifeChoices", validation_alias="RESEND_FROM_NAME")
    # Replies land in the Zoho-hosted mailbox
    email_reply_to: str = Field(default="", validation_alias="EMAIL_REPLY_TO")

    # Who gets the "new retreat enquiry" email (comma-separated)
    retreat_notify_emails: str = Field(default="support@my-lifechoices.com", validation_alias="RETREAT_NOTIFY_EMAILS")

    # OTP
    otp_secret: str = Field(default="change-me-in-prod", validation_alias="OTP_SECRET")
    otp_ttl_seconds: int = 600
    otp_max_attempts: int = 5
    otp_resend_cooldown_seconds: int = 60

    # Admin (shared secret sent as X-Admin-Secret) and scheduled-job secret
    admin_secret: str = Field(default="", validation_alias="ADMIN_SECRET")
    # Personal admin logins (see app/core/admin_auth.py). The token secret is optional: when empty a
    # key derived from SUPABASE_SERVICE_ROLE_KEY is used. Changing it signs every admin out.
    admin_token_secret: str = Field(default="", validation_alias="ADMIN_TOKEN_SECRET")
    admin_session_hours: int = Field(default=12, validation_alias="ADMIN_SESSION_HOURS")
    # Emergency switch: true keeps the shared ADMIN_SECRET working even after an owner has signed in personally.
    admin_shared_secret_fallback: bool = Field(default=False, validation_alias="ADMIN_SHARED_SECRET_FALLBACK")
    jobs_secret: str = Field(default="", validation_alias="JOBS_SECRET")
    # Grekz Bots (see app/modules/jobs/grekz.py). The book email stays off until Sharan approves the sample.
    grekz_book_emails: bool = Field(default=False, validation_alias="GREKZ_BOOK_EMAILS")
    # Who gets the Monday report (comma-separated). Empty = no report.
    grekz_report_emails: str = Field(default="", validation_alias="GREKZ_REPORT_EMAILS")
    # Daily jobs stop starting new sends after this many seconds (cron callers time out around 30s)
    jobs_budget_seconds: float = 25.0
    # GREKZ daily pulse: one totals-only email a day (sales, leads, visitors, WhatsApp counts) for the owner's
    # private GREKZ Eye, which reads it through Gmail. Empty = the owner(s) in the admin team, "off" = nobody. Comma-separate several.
    grekz_pulse_emails: str = Field(default="", validation_alias="GREKZ_PULSE_EMAILS")
    # Pause between real sends to stay under the Resend rate limit (not applied in mock mode)
    email_send_interval_seconds: float = 0.6

    # Signs the expiring book/course download links. Optional: when empty, a key derived from
    # SUPABASE_SERVICE_ROLE_KEY is used. Changing it (or that key) invalidates links already sent.
    download_link_secret: str = Field(default="", validation_alias="DOWNLOAD_LINK_SECRET")

    # Razorpay (server-side orders + signature verification)
    razorpay_key_id: str = Field(default="", validation_alias="RAZORPAY_KEY_ID")
    razorpay_key_secret: str = Field(default="", validation_alias="RAZORPAY_KEY_SECRET")
    razorpay_webhook_secret: str = Field(default="", validation_alias="RAZORPAY_WEBHOOK_SECRET")

    # Insights tab (all optional; without them the tab shows "not connected yet")
    # Google Analytics 4: numeric property id + the whole service-account key file (JSON) of a Viewer on that property
    ga4_property_id: str = Field(default="", validation_alias="GA4_PROPERTY_ID")
    ga4_service_account_json: str = Field(default="", validation_alias="GA4_SERVICE_ACCOUNT_JSON")
    # ElevenLabs (Mira's conversations): a read-only API key; the agent id is public (it is in the website code)
    elevenlabs_api_key: str = Field(default="", validation_alias="ELEVENLABS_API_KEY")
    elevenlabs_agent_id: str = Field(default="agent_9601m8x7e4j3fvfvvqenm81gg1p0", validation_alias="ELEVENLABS_AGENT_ID")
    # WhatsApp chats via Telnyx (coexistence with the WhatsApp Business app). The public key verifies
    # Telnyx's webhook signatures (Mission Control Portal > Keys & Credentials > Public Key).
    telnyx_public_key: str = Field(default="", validation_alias="TELNYX_PUBLIC_KEY")
    whatsapp_hash_key: str = Field(default="", validation_alias="WHATSAPP_HASH_KEY")  # optional; OTP_SECRET is used if empty

    # Cloudinary signed uploads for admin pictures (Gallery, Retreat photos). When both are set the admin
    # panel asks this API for a short-lived signature, so the public "unsigned" upload preset can be switched
    # off in Cloudinary and strangers can no longer upload into the account. Empty = old unsigned uploads.
    cloudinary_cloud_name: str = Field(default="dbb5nj0ht", validation_alias="CLOUDINARY_CLOUD_NAME")
    cloudinary_api_key: str = Field(default="", validation_alias="CLOUDINARY_API_KEY")
    cloudinary_api_secret: str = Field(default="", validation_alias="CLOUDINARY_API_SECRET")
    cloudinary_upload_folder: str = Field(default="lifechoices-admin", validation_alias="CLOUDINARY_UPLOAD_FOLDER")

    # Mira on WhatsApp (app/modules/mira): personal reading bookings only (Sharan, 2026-12-30). She answers people who
    # start from an "Ask Mira" link or have a coming session, through the Telnyx API, and thinks with Claude.
    # Off until MIRA_WHATSAPP=on and both keys are set. She stays quiet in a chat for MIRA_QUIET_HOURS after Sharan
    # writes to that person from the WhatsApp Business app, or after she passes the chat on.
    mira_whatsapp: str = Field(default="off", validation_alias="MIRA_WHATSAPP")  # on / off
    telnyx_api_key: str = Field(default="", validation_alias="TELNYX_API_KEY")
    # Telnyx needs the messaging profile named for a number that is not its own (Sharan's is a coexistence number)
    telnyx_messaging_profile_id: str = Field(default="", validation_alias="TELNYX_MESSAGING_PROFILE_ID")
    mira_reminder_template: str = Field(default="", validation_alias="MIRA_REMINDER_TEMPLATE")  # approved template name; empty = no reminders
    whatsapp_business_number: str = Field(default="+6589220656", validation_alias="WHATSAPP_BUSINESS_NUMBER")
    anthropic_api_key: str = Field(default="", validation_alias="ANTHROPIC_API_KEY")
    mira_model: str = Field(default="claude-haiku-5-5", validation_alias="MIRA_MODEL")
    mira_quiet_hours: int = Field(default=12, validation_alias="MIRA_QUIET_HOURS")
    mira_notify_emails: str = Field(default="support@my-lifechoices.com", validation_alias="MIRA_NOTIFY_EMAILS")  # chats she passes on

    # Logging
    log_level: str = "INFO"
    log_file: str = "logs/api.log"  # empty string disables the rotating file handler
    log_body_max_chars: int = 2000

    @field_validator("supabase_url", "frontend_url", "public_api_url")
    @classmethod
    def _strip_trailing_slash(cls, v: str) -> str:
        return v.strip().rstrip("/")  # a trailing slash breaks the JWKS URL and the JWT issuer check

    @property
    def cors_origins(self) -> list[str]:
        extras = [o.strip() for o in self.extra_cors_origin.split(",") if o.strip()]
        return [self.frontend_url, *extras]

    @property
    def mira_notify_list(self) -> list[str]:
        return [e.strip() for e in self.mira_notify_emails.split(",") if e.strip()]

    @property
    def retreat_notify_list(self) -> list[str]:
        return [e.strip() for e in self.retreat_notify_emails.split(",") if e.strip()]

    @property
    def grekz_report_list(self) -> list[str]:
        return [e.strip() for e in self.grekz_report_emails.split(",") if e.strip()]

    @property
    def resend_from(self) -> str:
        return f"{self.resend_from_name} <{self.resend_from_email}>"

    @property
    def jwks_url(self) -> str:
        return f"{self.supabase_url}/auth/v1/.well-known/jwks.json"

    @property
    def jwt_issuer(self) -> str:
        return f"{self.supabase_url}/auth/v1"

    @property
    def razorpay_enabled(self) -> bool:
        return bool(self.razorpay_key_id and self.razorpay_key_secret)

    @property
    def mira_enabled(self) -> bool:
        return self.mira_whatsapp.strip().lower() in ("on", "true", "1", "yes") and bool(
            self.telnyx_api_key and self.anthropic_api_key and self.whatsapp_business_number)

    @property
    def mira_reminders_enabled(self) -> bool:
        return self.mira_enabled and bool(self.mira_reminder_template.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
