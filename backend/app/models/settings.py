from datetime import datetime
import uuid

from sqlalchemy import Boolean, CheckConstraint, DateTime, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.database.session import Base


class AppSetting(Base):
    __tablename__ = "app_settings"

    setting_key: Mapped[str] = mapped_column(String(120), primary_key=True)
    setting_value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class OpenAISettings(Base):
    __tablename__ = "openai_settings"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    provider: Mapped[str] = mapped_column(String(40), nullable=False, unique=True, default="openai")
    credential_reference: Mapped[str | None] = mapped_column(String(240))
    configured: Mapped[bool] = mapped_column(default=False, nullable=False)
    key_last_four: Mapped[str | None] = mapped_column(String(8))
    configured_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_replaced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    test_status: Mapped[str] = mapped_column(String(40), nullable=False, default="not_configured")
    last_test_error_code: Mapped[str | None] = mapped_column(String(80))
    last_test_error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class MetadataState(Base):
    __tablename__ = "metadata_state"

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    metadata_revision: Mapped[int] = mapped_column(nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class AIPromptSettings(Base):
    __tablename__ = "ai_prompt_settings"
    __table_args__ = (
        CheckConstraint(
            "custom_instructions_enabled = false OR "
            "(custom_instructions IS NOT NULL AND length(btrim(custom_instructions)) > 0)",
            name="ck_ai_prompt_custom_instructions_enabled_nonblank",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    custom_instructions: Mapped[str | None] = mapped_column(Text)
    custom_instructions_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    custom_instructions_revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    custom_instructions_sha256: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
