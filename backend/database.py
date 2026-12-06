import os
import json
from datetime import datetime, timezone
from typing import List, Dict, Any

from sqlalchemy import create_engine, Column, Integer, Float, String, Boolean, DateTime, Text
from sqlalchemy.orm import declarative_base, sessionmaker

# 1. Read DATABASE_URL (Render provides postgres://..., SQLAlchemy 2.x requires postgresql://...)
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./graphvision.db")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# 2. ORM Tables
class TransactionRecord(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, index=True)
    transaction_id = Column(Integer, unique=True, index=True, nullable=False)
    transaction_dt = Column(Float, index=True, nullable=False)
    transaction_amt = Column(Float, nullable=False)
    product_cd = Column(String(10), default="W")
    card1 = Column(Integer, index=True, default=-1)
    device_info = Column(String(255), default="__UNKNOWN__")
    p_emaildomain = Column(String(255), default="")
    addr1 = Column(String(64), default="Unknown")


class BlockedActor(Base):
    __tablename__ = "blocked_actors"

    actor_id = Column(String(64), primary_key=True, index=True)
    is_blocked = Column(Boolean, default=True, nullable=False)
    updated_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


class FraudAlert(Base):
    __tablename__ = "fraud_alerts"

    id = Column(Integer, primary_key=True, index=True)
    transaction_id = Column(Integer, index=True, nullable=False)
    card1 = Column(Integer, index=True)
    amount = Column(Float)
    risk_score = Column(Float, nullable=False)
    action = Column(String(32), nullable=False)  # DECLINE / STEP_UP_AUTH
    reasons_json = Column(Text, default="[]")
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


# 3. Database Helpers
def init_db():
    """Creates tables if they do not exist yet."""
    Base.metadata.create_all(bind=engine)


def get_blocked_actor_ids() -> List[str]:
    with SessionLocal() as db:
        rows = db.query(BlockedActor).filter(BlockedActor.is_blocked == True).all()
        return [r.actor_id for r in rows]


def toggle_actor_block(actor_id: str) -> bool:
    """Toggles block status for an actor and returns the new is_blocked state."""
    with SessionLocal() as db:
        row = db.query(BlockedActor).filter(BlockedActor.actor_id == actor_id).first()
        if row:
            row.is_blocked = not row.is_blocked
            row.updated_at = datetime.now(timezone.utc)
        else:
            row = BlockedActor(actor_id=actor_id, is_blocked=True)
            db.add(row)
        db.commit()
        return bool(row.is_blocked)


def save_fraud_alert(tx_id: int, card1: int, amount: float, risk_score: float, action: str, reasons: List[str]):
    with SessionLocal() as db:
        alert = FraudAlert(
            transaction_id=tx_id,
            card1=card1,
            amount=amount,
            risk_score=risk_score,
            action=action,
            reasons_json=json.dumps(reasons),
        )
        db.add(alert)
        db.commit()


def get_recent_alerts(limit: int = 50) -> List[Dict[str, Any]]:
    with SessionLocal() as db:
        rows = db.query(FraudAlert).order_by(FraudAlert.id.desc()).limit(limit).all()
        return [
            {
                "id": r.id,
                "transaction_id": r.transaction_id,
                "card1": r.card1,
                "amount": r.amount,
                "risk_score": r.risk_score,
                "action": r.action,
                "reasons": json.loads(r.reasons_json or "[]"),
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ]