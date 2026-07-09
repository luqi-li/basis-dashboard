from __future__ import annotations

import os
from datetime import date
from typing import Iterable

from sqlalchemy import (
    Date,
    DateTime,
    Float,
    Index,
    Integer,
    String,
    UniqueConstraint,
    case,
    create_engine,
    func,
    select,
)
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column


def _database_url() -> str:
    url = os.getenv("DATABASE_URL", "sqlite:///./data/basis.db")
    if url.startswith("postgres://"):
        url = "postgresql+psycopg://" + url[len("postgres://"):]
    elif url.startswith("postgresql://") and "+psycopg" not in url:
        url = "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


DATABASE_URL = _database_url()
engine = create_engine(DATABASE_URL, pool_pre_ping=True)


class Base(DeclarativeBase):
    pass


class BasisData(Base):
    __tablename__ = "basis_data"
    __table_args__ = (
        UniqueConstraint("sheet_name", "trade_date", "region", name="uq_basis_row"),
        Index("idx_basis_sheet_date", "sheet_name", "trade_date"),
        Index("idx_basis_region", "sheet_name", "region"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sheet_name: Mapped[str] = mapped_column(String(128), nullable=False)
    trade_date: Mapped[date] = mapped_column(Date, nullable=False)
    region: Mapped[str] = mapped_column(String(128), nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    updated_at: Mapped[object] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


def init_db() -> None:
    Base.metadata.create_all(engine)


def _normalize_date(value: str | date) -> date:
    if isinstance(value, date):
        return value
    return date.fromisoformat(value)


def upsert_records(records: Iterable[dict]) -> int:
    rows = [
        {
            "sheet_name": str(r["sheet_name"]),
            "trade_date": _normalize_date(r["trade_date"]),
            "region": str(r["region"]),
            "value": float(r["value"]),
        }
        for r in records
    ]
    if not rows:
        return 0

    table = BasisData.__table__
    dialect = engine.dialect.name
    chunk_size = 1000

    with engine.begin() as conn:
        for i in range(0, len(rows), chunk_size):
            chunk = rows[i:i + chunk_size]
            if dialect == "postgresql":
                stmt = pg_insert(table).values(chunk)
                stmt = stmt.on_conflict_do_update(
                    constraint="uq_basis_row",
                    set_={"value": stmt.excluded.value, "updated_at": func.now()},
                )
            elif dialect == "sqlite":
                stmt = sqlite_insert(table).values(chunk)
                stmt = stmt.on_conflict_do_update(
                    index_elements=["sheet_name", "trade_date", "region"],
                    set_={"value": stmt.excluded.value, "updated_at": func.current_timestamp()},
                )
            else:
                raise RuntimeError(f"Unsupported database dialect: {dialect}")
            conn.execute(stmt)
    return len(rows)


def sheet_summary() -> list[dict]:
    order_expr = case(
        (BasisData.sheet_name == "豆油基差", 1),
        (BasisData.sheet_name == "棕榈油基差", 2),
        (BasisData.sheet_name == "三菜基差", 3),
        else_=99,
    )
    with Session(engine) as session:
        rows = session.execute(
            select(
                BasisData.sheet_name,
                func.min(BasisData.trade_date).label("min_date"),
                func.max(BasisData.trade_date).label("max_date"),
                func.count(func.distinct(BasisData.trade_date)).label("date_count"),
            )
            .group_by(BasisData.sheet_name)
            .order_by(order_expr, BasisData.sheet_name)
        ).all()

        result: list[dict] = []
        for row in rows:
            regions = session.execute(
                select(BasisData.region)
                .where(BasisData.sheet_name == row.sheet_name)
                .distinct()
                .order_by(BasisData.region)
            ).scalars().all()
            result.append(
                {
                    "sheet_name": row.sheet_name,
                    "min_date": row.min_date.isoformat(),
                    "max_date": row.max_date.isoformat(),
                    "date_count": row.date_count,
                    "regions": list(regions),
                }
            )
        return result


def query_series(sheet_name: str, start: str | None, end: str | None) -> dict:
    stmt = select(BasisData.trade_date, BasisData.region, BasisData.value).where(
        BasisData.sheet_name == sheet_name
    )
    if start:
        stmt = stmt.where(BasisData.trade_date >= date.fromisoformat(start))
    if end:
        stmt = stmt.where(BasisData.trade_date <= date.fromisoformat(end))
    stmt = stmt.order_by(BasisData.trade_date, BasisData.region)

    with Session(engine) as session:
        rows = session.execute(stmt).all()

    dates = sorted({r.trade_date.isoformat() for r in rows})
    regions = sorted({r.region for r in rows})
    lookup = {(r.trade_date.isoformat(), r.region): r.value for r in rows}
    series = {region: [lookup.get((d, region)) for d in dates] for region in regions}
    return {"sheet_name": sheet_name, "dates": dates, "regions": regions, "series": series}


def latest_snapshot(sheet_name: str) -> dict:
    with Session(engine) as session:
        latest_date = session.scalar(
            select(func.max(BasisData.trade_date)).where(BasisData.sheet_name == sheet_name)
        )
        if latest_date is None:
            return {"date": None, "values": []}
        values = session.execute(
            select(BasisData.region, BasisData.value)
            .where(
                BasisData.sheet_name == sheet_name,
                BasisData.trade_date == latest_date,
            )
            .order_by(BasisData.region)
        ).all()
    return {
        "date": latest_date.isoformat(),
        "values": [{"region": r.region, "value": r.value} for r in values],
    }
