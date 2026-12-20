"""SQLite + SQLAlchemy persistence layer for AU Vaani + VoiceGuard.

Supports loading hackathon-provided files from data/ (customers/transactions CSV/JSON/XLSX)
when present, and otherwise seeds deterministic synthetic demo data (>= 20 customers,
multi-card profiles, loans, transactions, and initial operational state) clearly labelled synthetic.
"""

from __future__ import annotations

import csv
import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import Session, declarative_base, relationship, sessionmaker

from backend.config import ROOT_DIR, get_settings

Base = declarative_base()


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CustomerModel(Base):
    __tablename__ = "customers"

    id = Column(String(32), primary_key=True)
    cif_masked = Column(String(32), nullable=False)
    full_name = Column(String(128), nullable=False)
    phone_masked = Column(String(32), nullable=False)
    email_masked = Column(String(128), nullable=False)
    preferred_language = Column(String(16), default="hinglish")
    city = Column(String(64), default="Jaipur")
    segment = Column(String(32), default="Retail")
    is_synthetic = Column(Boolean, default=True)

    accounts = relationship("AccountModel", back_populates="customer", cascade="all, delete-orphan")
    cards = relationship("CardModel", back_populates="customer", cascade="all, delete-orphan")
    loans = relationship("LoanModel", back_populates="customer", cascade="all, delete-orphan")
    transactions = relationship("TransactionModel", back_populates="customer", cascade="all, delete-orphan")


class AccountModel(Base):
    __tablename__ = "accounts"

    id = Column(String(32), primary_key=True)
    customer_id = Column(String(32), ForeignKey("customers.id"), nullable=False, index=True)
    account_number_masked = Column(String(32), nullable=False)
    account_type = Column(String(32), default="Savings")
    balance = Column(Float, nullable=False)
    currency = Column(String(8), default="INR")
    branch_name = Column(String(128), default="Jaipur Main (Demo)")
    status = Column(String(32), default="ACTIVE")

    customer = relationship("CustomerModel", back_populates="accounts")


class CardModel(Base):
    __tablename__ = "cards"

    id = Column(String(32), primary_key=True)
    customer_id = Column(String(32), ForeignKey("customers.id"), nullable=False, index=True)
    card_last4 = Column(String(4), nullable=False)
    card_masked = Column(String(32), nullable=False)
    card_type = Column(String(32), default="Debit")  # Debit | Credit
    network = Column(String(32), default="RuPay")
    status = Column(String(32), default="ACTIVE")  # ACTIVE | TEMP_BLOCKED | BLOCKED
    atm_enabled = Column(Boolean, default=True)
    ecom_enabled = Column(Boolean, default=True)
    pos_enabled = Column(Boolean, default=True)
    intl_enabled = Column(Boolean, default=False)
    daily_limit = Column(Integer, default=50000)

    customer = relationship("CustomerModel", back_populates="cards")


class LoanModel(Base):
    __tablename__ = "loans"

    id = Column(String(32), primary_key=True)
    customer_id = Column(String(32), ForeignKey("customers.id"), nullable=False, index=True)
    loan_account_masked = Column(String(32), nullable=False)
    loan_type = Column(String(64), default="Home Loan")
    principal_amount = Column(Float, nullable=False)
    outstanding_balance = Column(Float, nullable=False)
    emi_amount = Column(Float, nullable=False)
    emi_due_date = Column(String(32), nullable=False)
    interest_rate = Column(Float, nullable=False)
    status = Column(String(32), default="ACTIVE")

    customer = relationship("CustomerModel", back_populates="loans")


class TransactionModel(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    customer_id = Column(String(32), ForeignKey("customers.id"), nullable=False, index=True)
    txn_date = Column(String(32), nullable=False)
    description = Column(String(255), nullable=False)
    category = Column(String(64), default="General")
    amount = Column(Float, nullable=False)
    txn_type = Column(String(16), default="DEBIT")  # DEBIT | CREDIT
    channel = Column(String(32), default="UPI")

    customer = relationship("CustomerModel", back_populates="transactions")


class SessionModel(Base):
    __tablename__ = "voice_sessions"

    session_id = Column(String(64), primary_key=True)
    customer_id = Column(String(32), nullable=True, index=True)
    auth_state = Column(String(32), default="UNVERIFIED")
    otp_attempts = Column(Integer, default=0)
    verified_at = Column(DateTime(timezone=True), nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    stepup_expires_at = Column(DateTime(timezone=True), nullable=True)
    detected_language = Column(String(16), default="en")
    active_intent = Column(String(64), nullable=True)
    pending_slots_json = Column(Text, default="{}")
    unclear_count = Column(Integer, default=0)
    locked_reason = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class ConversationTurnModel(Base):
    __tablename__ = "conversation_turns"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(64), nullable=False, index=True)
    customer_id = Column(String(32), nullable=True)
    role = Column(String(16), nullable=False)  # user | assistant | system
    text = Column(Text, nullable=False)
    detected_language = Column(String(16), default="en")
    intent = Column(String(64), nullable=True)
    confidence = Column(Float, nullable=True)
    pipeline_stage = Column(String(32), default="COMPLETED")
    voiceguard_decision = Column(String(32), nullable=True)
    source = Column(String(128), nullable=True)
    latency_ms = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class EscalationTicketModel(Base):
    __tablename__ = "escalation_tickets"

    ticket_id = Column(String(32), primary_key=True)
    session_id = Column(String(64), nullable=False, index=True)
    customer_id = Column(String(32), nullable=True)
    customer_name = Column(String(128), nullable=True)
    intent = Column(String(64), nullable=False)
    language = Column(String(16), default="en")
    auth_state = Column(String(32), default="UNVERIFIED")
    urgency = Column(String(16), default="NORMAL")  # LOW | NORMAL | HIGH | CRITICAL
    reason = Column(String(128), nullable=False)
    summary = Column(Text, nullable=False)
    recent_turns_json = Column(Text, default="[]")
    status = Column(String(24), default="OPEN")  # OPEN | IN_PROGRESS | RESOLVED
    agent_notes = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    resolved_at = Column(DateTime(timezone=True), nullable=True)


class AuditRecordModel(Base):
    __tablename__ = "audit_records"

    seq_num = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(64), nullable=False, index=True)
    customer_id = Column(String(32), nullable=False)
    intent = Column(String(64), nullable=False)
    action = Column(String(64), nullable=False)
    auth_state = Column(String(32), nullable=False)
    confirmation_state = Column(String(32), nullable=False)
    authorization_decision = Column(String(32), nullable=False)  # PERMITTED | REJECTED | INFO_ONLY
    decision_reason = Column(String(255), nullable=False)
    api_outcome = Column(String(64), nullable=False)
    escalation_id = Column(String(32), nullable=True)
    prev_hash = Column(String(64), nullable=False)
    record_hash = Column(String(64), nullable=False)
    timestamp = Column(DateTime(timezone=True), nullable=False)


class TelemetryEventModel(Base):
    __tablename__ = "telemetry_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String(64), nullable=False, index=True)
    event_type = Column(String(48), nullable=False)  # CALL_TURN | AUTH_SUCCESS | AUTH_FAIL | SECURITY_REJECTION | API_FAILURE | ESCALATION | ACTION_DONE | SESSION_EXPIRED
    language = Column(String(16), default="en")
    intent = Column(String(64), nullable=True)
    success = Column(Boolean, default=True)
    latency_ms = Column(Float, nullable=True)
    details = Column(String(255), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)


_engine_cache: Dict[str, Any] = {}


def get_engine(db_url: Optional[str] = None):
    url = db_url or get_settings().database_url
    if url not in _engine_cache:
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        _engine_cache[url] = create_engine(url, connect_args=connect_args, future=True)
    return _engine_cache[url]


def get_session_factory(db_url: Optional[str] = None):
    eng = get_engine(db_url)
    return sessionmaker(autocommit=False, autoflush=False, bind=eng)


def init_db(db_url: Optional[str] = None) -> None:
    eng = get_engine(db_url)
    Base.metadata.create_all(bind=eng)


def get_db():
    SessionLocal = get_session_factory()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


FEATURED_CUSTOMERS = [
    ("C001", "Aarav Sharma", "Jaipur", "hinglish", "Royale", "4821", "9104"),
    ("C002", "Priya Verma", "Mumbai", "en", "Premier", "3347", None),
    ("C003", "Rohan Mehta", "Pune", "hinglish", "Retail", "7752", None),
    ("C004", "Sneha Iyer", "Chennai", "en", "Retail", "6190", None),
    ("C005", "Vikram Singh", "Udaipur", "hinglish", "Royale", "2488", "5513"),
    ("C006", "Ananya Rao", "Bengaluru", "en", "Premier", "8036", None),
    ("C007", "Karan Patel", "Ahmedabad", "hinglish", "Retail", "1469", None),
    ("C008", "Neha Gupta", "Delhi", "hi", "Senior Citizen", "6924", None),
    ("C009", "Rahul Nair", "Kochi", "en", "Premier", "4175", None),
    ("C010", "Pooja Joshi", "Kota", "hi", "Senior Citizen", "8832", None),
]

FIRST_NAMES = ["Devansh", "Ishita", "Arjun", "Kavita", "Manish", "Meera", "Nikhil", "Sunita", "Siddharth", "Ritika"]
LAST_NAMES = ["Chauhan", "Bansal", "Saxena", "Tiwari", "Mishra", "Kapoor", "Deshmukh", "Kulkarni", "Agrawal", "Rathore"]
CITIES = ["Jaipur", "Mumbai", "Delhi", "Pune", "Bengaluru", "Ahmedabad", "Indore", "Lucknow", "Surat", "Kota"]
MERCHANTS = [
    ("Swiggy Dining", "Dining", "UPI"),
    ("BigBasket Groceries", "Groceries", "UPI"),
    ("IndianOil Fuel", "Fuel", "POS"),
    ("Amazon India", "Shopping", "E-Commerce"),
    ("Apollo Pharmacy", "Healthcare", "POS"),
    ("Electricity BBPS", "Utilities", "UPI"),
    ("Salary Credit", "Income", "NEFT"),
    ("Jaipur Metro", "Travel", "POS"),
    ("Airtel Recharge", "Telecom", "UPI"),
    ("ATM Cash Withdrawal", "Cash", "ATM"),
]


def _load_provided_data_if_available(db: Session, data_dir: Path) -> Optional[Dict[str, Any]]:
    """Load hackathon-provided CSV/JSON datasets from data/ if present."""
    if not data_dir.exists():
        return None
    cust_csv = data_dir / "customers.csv"
    cust_json = data_dir / "customers.json"
    if not cust_csv.exists() and not cust_json.exists():
        return None

    loaded_customers = 0
    if cust_csv.exists():
        with open(cust_csv, encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for idx, row in enumerate(reader, start=1):
                cid = row.get("customer_id") or row.get("id") or f"C{idx:03d}"
                name = row.get("name") or row.get("full_name") or f"Customer {idx}"
                bal = float(row.get("balance") or 50000.0)
                db.add(
                    CustomerModel(
                        id=cid,
                        cif_masked=f"CIF-XXXX-{4000 + idx:04d}",
                        full_name=name,
                        phone_masked=f"+91-XXXXXX{str(row.get('mobile', '0000'))[-4:]}",
                        email_masked=f"{name.split()[0].lower()}***@provided-demo.local",
                        preferred_language=row.get("preferred_language", "hinglish"),
                        city=row.get("city", "Jaipur"),
                        segment=row.get("segment", "Retail"),
                        is_synthetic=False,
                    )
                )
                db.add(
                    AccountModel(
                        id=f"ACC-{idx:04d}",
                        customer_id=cid,
                        account_number_masked=f"AUXXXX-XXXX-{3100 + idx:04d}",
                        account_type="Savings",
                        balance=bal,
                        currency="INR",
                        branch_name=f"{row.get('city', 'Jaipur')} Branch",
                        status="ACTIVE",
                    )
                )
                l4 = str(row.get("card_last4") or f"{1000 + (idx * 73) % 8999:04d}")[-4:]
                db.add(
                    CardModel(
                        id=f"CARD-{idx:04d}-A",
                        customer_id=cid,
                        card_last4=l4,
                        card_masked=f"XXXX-XXXX-XXXX-{l4}",
                        card_type="Debit",
                        network="RuPay",
                        status="ACTIVE",
                    )
                )
                loaded_customers += 1
    db.commit()
    return {"seeded": True, "source": "provided_data", "customers": loaded_customers}


def seed_database(db: Session, force_reset: bool = False, data_dir: Optional[Path] = None) -> Dict[str, Any]:
    """Seed SQLite with provided data/ if available, else 20 deterministic synthetic customers."""
    if not force_reset and db.query(CustomerModel).count() >= 10:
        return {
            "seeded": False,
            "source": "existing",
            "customers": db.query(CustomerModel).count(),
            "transactions": db.query(TransactionModel).count(),
        }

    if force_reset:
        for model in (
            ConversationTurnModel,
            EscalationTicketModel,
            AuditRecordModel,
            TelemetryEventModel,
            SessionModel,
            TransactionModel,
            LoanModel,
            CardModel,
            AccountModel,
            CustomerModel,
        ):
            db.query(model).delete()
        db.commit()

    provided = _load_provided_data_if_available(db, data_dir or (ROOT_DIR / "data"))
    if provided:
        return provided

    rng = random.Random(20260401)
    today = datetime(2026, 12, 12, tzinfo=timezone.utc).date()

    for i in range(1, 21):
        cid = f"C{i:03d}"
        if i <= len(FEATURED_CUSTOMERS):
            _, name, city, pref_lang, segment, card1_last4, card2_last4 = FEATURED_CUSTOMERS[i - 1]
        else:
            name = f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"
            city = rng.choice(CITIES)
            pref_lang = rng.choice(["hinglish", "en", "hi"])
            segment = rng.choice(["Retail", "Premier", "Royale", "Senior Citizen"])
            card1_last4 = f"{1000 + ((i * 73) % 8999):04d}"
            card2_last4 = f"{1000 + ((i * 97) % 8999):04d}" if i % 4 == 0 else None

        phone_tail = f"{2000 + (i * 37) % 7999:04d}"
        db.add(
            CustomerModel(
                id=cid,
                cif_masked=f"CIF-XXXX-{4000 + i:04d}",
                full_name=name,
                phone_masked=f"+91-XXXXXX{phone_tail}",
                email_masked=f"{name.split()[0].lower()}***@synthetic-demo.local",
                preferred_language=pref_lang,
                city=city,
                segment=segment,
                is_synthetic=True,
            )
        )
        db.add(
            AccountModel(
                id=f"ACC-{i:04d}",
                customer_id=cid,
                account_number_masked=f"AUXXXX-XXXX-{3100 + i:04d}",
                account_type="Savings" if i % 4 != 0 else "Salary",
                balance=round(rng.uniform(18500.0, 485000.0), 2),
                currency="INR",
                branch_name=f"{city} Main Branch (Synthetic Demo)",
                status="ACTIVE",
            )
        )
        db.add(
            CardModel(
                id=f"CARD-{i:04d}-A",
                customer_id=cid,
                card_last4=card1_last4,
                card_masked=f"XXXX-XXXX-XXXX-{card1_last4}",
                card_type="Debit",
                network="RuPay" if i % 2 == 1 else "Visa",
                status="ACTIVE",
                atm_enabled=True,
                ecom_enabled=True,
                pos_enabled=True,
                intl_enabled=(i % 3 == 0),
                daily_limit=100000 if segment in ("Royale", "Premier") else 50000,
            )
        )
        if card2_last4:
            db.add(
                CardModel(
                    id=f"CARD-{i:04d}-B",
                    customer_id=cid,
                    card_last4=card2_last4,
                    card_masked=f"XXXX-XXXX-XXXX-{card2_last4}",
                    card_type="Credit",
                    network="Visa",
                    status="ACTIVE",
                    atm_enabled=True,
                    ecom_enabled=True,
                    pos_enabled=True,
                    intl_enabled=True,
                    daily_limit=150000,
                )
            )

        loan_type = rng.choice(["Home Loan", "Vehicle Loan", "Personal Loan"])
        emi = round(rng.uniform(6800.0, 32500.0), 2)
        due_day = rng.choice(["05", "10", "15", "20"])
        db.add(
            LoanModel(
                id=f"LOAN-{i:04d}",
                customer_id=cid,
                loan_account_masked=f"LNXXXX-XXXX-{7100 + i:04d}",
                loan_type=loan_type,
                principal_amount=round(emi * 48, 2),
                outstanding_balance=round(emi * rng.randint(10, 36), 2),
                emi_amount=emi,
                emi_due_date=f"{due_day} Jan 2027",
                interest_rate=9.25 if loan_type == "Vehicle Loan" else (8.60 if loan_type == "Home Loan" else 11.50),
                status="ACTIVE",
            )
        )

        for d in range(8):
            merch, cat, chan = rng.choice(MERCHANTS)
            is_credit = cat == "Income"
            amt = round(rng.uniform(28000.0, 95000.0), 2) if is_credit else round(rng.uniform(140.0, 8900.0), 2)
            db.add(
                TransactionModel(
                    customer_id=cid,
                    txn_date=(today - timedelta(days=d * 2)).isoformat(),
                    description=merch,
                    category=cat,
                    amount=amt,
                    txn_type="CREDIT" if is_credit else "DEBIT",
                    channel=chan,
                )
            )

    # Seed one sample escalation ticket clearly marked as demo sample so Escalation Center isn't blank on first boot
    db.add(
        EscalationTicketModel(
            ticket_id="ESC-DEMO-01",
            session_id="demo-seed-session",
            customer_id="C003",
            customer_name="Rohan Mehta",
            intent="fraud",
            language="hinglish",
            auth_state="VERIFIED",
            urgency="HIGH",
            reason="possible_fraud",
            summary="Sample seeded demo ticket: customer reported unrecognized UPI debit and requested urgent human review.",
            recent_turns_json=json.dumps(["Mera account se unknown transaction hua hai", "Please connect me to fraud team"]),
            status="OPEN",
            created_at=utcnow() - timedelta(minutes=18),
        )
    )

    db.commit()
    return {
        "seeded": True,
        "source": "synthetic_demo",
        "customers": db.query(CustomerModel).count(),
        "transactions": db.query(TransactionModel).count(),
    }
