import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.database.session import Base


class FieldGroup(Base):
    __tablename__ = "field_groups"
    __table_args__ = (CheckConstraint("length(btrim(description)) > 0", name="ck_field_groups_description_nonempty"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    group_key: Mapped[str] = mapped_column(String(120), nullable=False, unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    fields: Mapped[list["FieldDefinition"]] = relationship(back_populates="field_group")


class FieldType(Base):
    __tablename__ = "field_types"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    type_key: Mapped[str] = mapped_column(String(80), nullable=False, unique=True, index=True)
    display_name: Mapped[str] = mapped_column(String(160), nullable=False)
    storage_kind: Mapped[str] = mapped_column(String(40), nullable=False)
    supports_options: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    supports_min_max: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    supports_decimal_places: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    supports_multiple_values: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    fields: Mapped[list["FieldDefinition"]] = relationship(back_populates="field_type")


class FieldDefinition(Base):
    __tablename__ = "field_definitions"
    __table_args__ = (
        UniqueConstraint("field_key", name="uq_field_definitions_field_key"),
        CheckConstraint("length(btrim(description)) > 0", name="ck_field_definitions_description_nonempty"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    field_key: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    source_column_name: Mapped[str | None] = mapped_column(String(240))
    field_type_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("field_types.id", ondelete="RESTRICT"), nullable=False
    )
    field_group_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("field_groups.id", ondelete="SET NULL")
    )
    is_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    allow_null: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    default_value: Mapped[str | None] = mapped_column(Text)
    minimum_value: Mapped[float | None] = mapped_column(Numeric)
    maximum_value: Mapped[float | None] = mapped_column(Numeric)
    decimal_places: Mapped[int | None] = mapped_column(Integer)
    unit: Mapped[str | None] = mapped_column(String(80))
    placeholder: Mapped[str | None] = mapped_column(String(240))
    help_text: Mapped[str | None] = mapped_column(Text)
    is_unique: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    show_in_table: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_searchable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_filterable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    field_type: Mapped[FieldType] = relationship(back_populates="fields")
    field_group: Mapped[FieldGroup | None] = relationship(back_populates="fields")
    options: Mapped[list["FieldOption"]] = relationship(back_populates="field_definition")


class FieldOption(Base):
    __tablename__ = "field_options"
    __table_args__ = (
        UniqueConstraint("field_definition_id", "option_value", name="uq_field_option_value_per_field"),
        CheckConstraint("length(btrim(description)) > 0", name="ck_field_options_description_nonempty"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    field_definition_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("field_definitions.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    option_value: Mapped[str] = mapped_column(String(240), nullable=False)
    display_label: Mapped[str] = mapped_column(String(240), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    field_definition: Mapped[FieldDefinition] = relationship(back_populates="options")
