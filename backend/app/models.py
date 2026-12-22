"""Database tables.

One Level Master is shared by every legal entity. TB, JV and uploads are always
stored against one entity; nothing in the schema sums entities together
(Phase 1 is standalone reporting, not consolidation).
"""
from datetime import date, datetime
from datetime import date as Day

from sqlalchemy import (Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String,
                        UniqueConstraint, func)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class Entity(Base):
    __tablename__ = "entity"
    code: Mapped[str] = mapped_column(String(10), primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    currency: Mapped[str] = mapped_column(String(3), default="AED")
    year_end_month: Mapped[int] = mapped_column(Integer, default=12)
    is_sample: Mapped[bool] = mapped_column(Boolean, default=False)


class LevelMaster(Base):
    """One row per Level 5 account; levels 1-4 are repeated on each row, as in the workbook."""
    __tablename__ = "level_master"
    l5_code: Mapped[str] = mapped_column(String(20), primary_key=True)
    l5_name: Mapped[str] = mapped_column(String(200))
    l4_code: Mapped[str] = mapped_column(String(20), index=True)
    l4_name: Mapped[str] = mapped_column(String(200))
    l3_code: Mapped[str] = mapped_column(String(20), index=True)
    l3_name: Mapped[str] = mapped_column(String(200))
    l2_code: Mapped[str] = mapped_column(String(20))
    l2_name: Mapped[str] = mapped_column(String(200))
    l1_code: Mapped[str] = mapped_column(String(20))
    l1_name: Mapped[str] = mapped_column(String(200))
    added_by: Mapped[str | None] = mapped_column(String(100), nullable=True)
    added_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="upload")  # upload | manual


class CostTag(Base):
    """Fixed / Variable classification at Level 3, used by break-even analysis."""
    __tablename__ = "cost_tag"
    l3_code: Mapped[str] = mapped_column(String(20), primary_key=True)
    tag: Mapped[str] = mapped_column(String(10))  # Fixed | Variable


class Upload(Base):
    __tablename__ = "upload"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entity_code: Mapped[str | None] = mapped_column(ForeignKey("entity.code"), nullable=True)
    kind: Mapped[str] = mapped_column(String(10))  # TB | JV | LM
    filename: Mapped[str] = mapped_column(String(300))
    rows: Mapped[int] = mapped_column(Integer, default=0)
    years: Mapped[str] = mapped_column(String(200), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    note: Mapped[str] = mapped_column(String(1000), default="")


class TBBalance(Base):
    """Final trial balance: activity and closing balance per entity, year and Level 5 code (debit positive)."""
    __tablename__ = "tb_balance"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entity_code: Mapped[str] = mapped_column(ForeignKey("entity.code"))
    year: Mapped[int] = mapped_column(Integer)
    code: Mapped[str] = mapped_column(String(20))
    name: Mapped[str] = mapped_column(String(200), default="")  # account name as it appears in the uploaded TB
    activity: Mapped[float] = mapped_column(Float, default=0.0)
    balance: Mapped[float] = mapped_column(Float, default=0.0)
    upload_id: Mapped[int | None] = mapped_column(ForeignKey("upload.id"), nullable=True)
    __table_args__ = (UniqueConstraint("entity_code", "year", "code"), Index("ix_tb_ent_year", "entity_code", "year"))


class JVLine(Base):
    """One line of the JV dump (SAP Business One style export)."""
    __tablename__ = "jv_line"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entity_code: Mapped[str] = mapped_column(ForeignKey("entity.code"))
    year: Mapped[int] = mapped_column(Integer)
    month: Mapped[int] = mapped_column(Integer)
    date: Mapped[date] = mapped_column(Date)
    series: Mapped[str] = mapped_column(String(40), default="")
    number: Mapped[str] = mapped_column(String(40), default="")
    jtype: Mapped[str] = mapped_column(String(20), default="")
    trans_no: Mapped[str] = mapped_column(String(40), default="")
    creator: Mapped[str] = mapped_column(String(100), default="")
    gl_code: Mapped[str] = mapped_column(String(40), default="")
    gl_name: Mapped[str] = mapped_column(String(200), default="")
    map_code: Mapped[str] = mapped_column(String(20), default="")
    debit: Mapped[float] = mapped_column(Float, default=0.0)
    credit: Mapped[float] = mapped_column(Float, default=0.0)
    dup: Mapped[bool] = mapped_column(Boolean, default=False)
    # Optional columns of the JV dump, used by the journal entry review. Empty when the export does not have them.
    remarks: Mapped[str | None] = mapped_column(String(500), nullable=True)
    doc_date: Mapped[Day | None] = mapped_column(Date, nullable=True)
    created_date: Mapped[Day | None] = mapped_column(Date, nullable=True)
    currency: Mapped[str | None] = mapped_column(String(10), nullable=True)
    project: Mapped[str | None] = mapped_column(String(100), nullable=True)
    upload_id: Mapped[int | None] = mapped_column(ForeignKey("upload.id"), nullable=True)
    __table_args__ = (Index("ix_jv_ent_year_map", "entity_code", "year", "map_code"),)


class JVMonthly(Base):
    """Net JV movement (debit - credit) per entity, map code, year and month. Rebuilt on every JV upload."""
    __tablename__ = "jv_monthly"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    entity_code: Mapped[str] = mapped_column(ForeignKey("entity.code"))
    year: Mapped[int] = mapped_column(Integer)
    month: Mapped[int] = mapped_column(Integer)
    code: Mapped[str] = mapped_column(String(20))
    net: Mapped[float] = mapped_column(Float)
    __table_args__ = (Index("ix_jvm_ent_year", "entity_code", "year"),)


class JVYearStat(Base):
    __tablename__ = "jv_year_stat"
    entity_code: Mapped[str] = mapped_column(ForeignKey("entity.code"), primary_key=True)
    year: Mapped[int] = mapped_column(Integer, primary_key=True)
    lines: Mapped[int] = mapped_column(Integer, default=0)
    nonzero: Mapped[int] = mapped_column(Integer, default=0)
    debit: Mapped[float] = mapped_column(Float, default=0.0)
    credit: Mapped[float] = mapped_column(Float, default=0.0)
    dup_lines: Mapped[int] = mapped_column(Integer, default=0)
    dup_amount: Mapped[float] = mapped_column(Float, default=0.0)


class User(Base):
    __tablename__ = "app_user"
    username: Mapped[str] = mapped_column(String(60), primary_key=True)
    password_hash: Mapped[str] = mapped_column(String(300))
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class AppSetting(Base):
    __tablename__ = "app_setting"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[str] = mapped_column(String(500))
