import ssl
from typing import Annotated
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import AliasChoices, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Phone = Annotated[str, Field(pattern=r"^\+[1-9][0-9]{6,14}$")]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: SecretStr | None = None
    secure_cookies: bool = False
    server_public_url: str = "http://localhost:8000"
    # OSRM-compatible routing server for rescue navigation. The default is OSRM's
    # public demo, for testing only. Point this at a self-hosted OSRM for real use.
    routing_url: str = "https://router.project-osrm.org"
    emergency_sms_gateway_number: Phone | None = None
    android_sms_gateway_webhook_secret: SecretStr | None = None
    android_sms_gateway_url: str | None = None
    android_sms_gateway_user: str | None = None
    android_sms_gateway_password: SecretStr | None = None
    # Advisory AI triage of SOS reports. Without both keys only hospitals are looked up.
    groq_api_key: SecretStr | None = None
    groq_model: str = "openai/gpt-oss-120b"
    tavily_api_key: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("tavily_api_key", "tavily_api")
    )
    # OpenStreetMap Overpass server for place names and nearby hospitals. Empty disables it.
    overpass_url: str | None = "https://overpass-api.de/api/interpreter"
    # Sign in with Google. Both values come from a Google Cloud OAuth client.
    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None
    # Brevo is used when both values are set; Resend is the fallback.
    brevo_api_key: SecretStr | None = None
    brevo_email_from: Annotated[
        str, Field(pattern=r"^[^@<>\s]+@[^@<>\s]+\.[^@<>\s]+$", max_length=254)
    ] | None = None
    resend_api_key: SecretStr | None = None
    # Resend's shared sender delivers only to the Resend account owner's address.
    resend_from: str = "DisasterOps <onboarding@resend.dev>"
    session_seconds: int = Field(default=28800, ge=60, le=86400)

    @field_validator("routing_url")
    @classmethod
    def validate_routing_url(cls, value: str) -> str:
        url = urlsplit(value.strip())
        if (
            url.scheme not in {"https", "http"}
            or not url.hostname
            or url.username
            or url.password
            or url.query
            or url.fragment
        ):
            raise ValueError("Expected an HTTP(S) routing server URL")
        return value.strip().rstrip("/")

    def routing_origin(self) -> str:
        url = urlsplit(self.routing_url)
        return f"{url.scheme}://{url.netloc}"

    @field_validator("server_public_url")
    @classmethod
    def validate_origin(cls, value: str) -> str:
        from urllib.parse import urlsplit

        url = urlsplit(value)
        if (
            url.scheme not in {"https", "http"}
            or not url.hostname
            or url.username
            or url.password
            or url.path not in {"", "/"}
            or url.query
            or url.fragment
            or value != value.strip()
        ):
            raise ValueError("Expected an HTTP(S) origin")
        if url.scheme == "http" and url.hostname not in {
            "localhost",
            "127.0.0.1",
            "::1",
        }:
            raise ValueError("Plain HTTP is allowed only on loopback")
        return value.rstrip("/")

    @model_validator(mode="after")
    def validate_cookie_configuration(self):
        if self.secure_cookies is False and not self.server_public_url.startswith(
            "http://"
        ):
            raise ValueError(
                "Insecure cookies require an explicitly configured loopback HTTP origin"
            )
        return self

    def postgres_url(self) -> str:
        url = self.database_url.get_secret_value().strip() if self.database_url else ""
        if url.startswith("postgresql://"):
            try:
                import pg8000  # noqa: F401
                url = url.replace("postgresql://", "postgresql+pg8000://", 1)
            except ImportError:
                return url
        if url.startswith("postgresql+pg8000://"):
            parts = urlsplit(url)
            filtered_q = [
                (k, v)
                for k, v in parse_qsl(parts.query, keep_blank_values=True)
                if k.lower() not in {"sslmode", "channel_binding"}
            ]
            return urlunsplit(
                (parts.scheme, parts.netloc, parts.path, urlencode(filtered_q), parts.fragment)
            )
        if url.startswith("postgresql+") or url.startswith("sqlite"):
            return url
        # Default local embedded database fallback so the app runs immediately
        return "sqlite:///disasterops.db"

    def connect_args(self) -> dict:
        raw_url = self.database_url.get_secret_value().strip() if self.database_url else ""
        db_url = self.postgres_url()
        if db_url.startswith("sqlite"):
            return {"check_same_thread": False}
        if db_url.startswith("postgresql+pg8000://"):
            parts = urlsplit(raw_url)
            params = {k.lower(): v.lower() for k, v in parse_qsl(parts.query)}
            sslmode = params.get("sslmode", "")
            if sslmode in {"require", "verify-ca", "verify-full"} or (
                parts.hostname and parts.hostname.endswith(".neon.tech")
            ):
                return {"ssl_context": ssl.create_default_context()}
        return {}
