"""
Centralized configuration and business rule constants for PreFlight.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

TARGET_SCHEMA: Dict[str, Dict[str, Any]] = {
    "order_id": {
        "type": "String",
        "rule": "Required, unique, non-null",
    },
    "order_date": {
        "type": "Date",
        "rule": "YYYY-MM-DD (unambiguous)",
    },
    "customer_name": {
        "type": "String",
        "rule": "Required, trimmed",
    },
    "category": {
        "type": "String",
        "rule": "Electronics, Clothing, Food, Office",
    },
    "amount": {
        "type": "Numeric",
        "rule": "Greater than 0 and at most 50,000",
    },
}

REQUIRED_COLUMNS: List[str] = list(TARGET_SCHEMA.keys())
ALLOWED_CATEGORIES: List[str] = ["Electronics", "Clothing", "Food", "Office"]
CATEGORY_LOOKUP: Dict[str, str] = {c.lower(): c for c in ALLOWED_CATEGORIES}

MIN_AMOUNT: float = 0.0
MAX_AMOUNT: float = 50000.0
CORRUPTION_THRESHOLD_PCT: float = 20.0

CONFIDENCE_AUTO_APPLY: float = 0.95
CONFIDENCE_CANDIDATE: float = 0.90

MAX_FILE_SIZE_BYTES: int = 10 * 1024 * 1024  # 10 MB
MAX_ROW_COUNT: int = 50000

DANGEROUS_FORMULA_PREFIXES: Tuple[str, ...] = ("=", "+", "-", "@", "\t", "\r")

STATUS_READY: str = "READY FOR DOWNSTREAM"
STATUS_REVIEW: str = "NEEDS HUMAN REVIEW"
STATUS_BLOCKED: str = "BLOCKED BY GUARD"

# Optional LLM API settings (key is optional; app functions deterministically without it)
DEFAULT_LLM_ENDPOINT: str = "https://api.openai.com/v1/chat/completions"
DEFAULT_LLM_MODEL: str = "gpt-4o-mini"
DEFAULT_LLM_TIMEOUT_SEC: int = 10
DEFAULT_INPUT_COST_PER_1M: float = 0.15
DEFAULT_OUTPUT_COST_PER_1M: float = 0.60
RULE_EXECUTION_COST: float = 0.0
FUZZY_MATCHING_COST: float = 0.0

# Maintained synonym dictionary for deterministic header mapping
HEADER_SYNONYMS: Dict[str, Tuple[str, float, str]] = {
    "order_id": ("order_id", 1.00, "Exact normalized match to 'order_id'."),
    "order #": ("order_id", 0.97, "Maintained synonym 'Order #' -> 'order_id'."),
    "order no": ("order_id", 0.97, "Maintained synonym 'Order No' -> 'order_id'."),
    "order number": ("order_id", 0.97, "Maintained synonym 'Order Number' -> 'order_id'."),
    "transaction id": ("order_id", 0.97, "Maintained synonym 'Transaction ID' -> 'order_id'."),
    "tx id": ("order_id", 0.95, "Maintained synonym 'Tx ID' -> 'order_id'."),
    "txn id": ("order_id", 0.95, "Maintained synonym 'Txn ID' -> 'order_id'."),
    "order_date": ("order_date", 1.00, "Exact normalized match to 'order_date'."),
    "date of purchase": ("order_date", 0.97, "Maintained synonym 'Date of Purchase' -> 'order_date'."),
    "purchase date": ("order_date", 0.96, "Maintained synonym 'Purchase Date' -> 'order_date'."),
    "transaction date": ("order_date", 0.95, "Maintained synonym 'Transaction Date' -> 'order_date'."),
    "order dt": ("order_date", 0.95, "Maintained synonym 'Order Dt' -> 'order_date'."),
    "customer_name": ("customer_name", 1.00, "Exact normalized match to 'customer_name'."),
    "client name": ("customer_name", 0.97, "Maintained synonym 'Client Name' -> 'customer_name'."),
    "customer": ("customer_name", 0.95, "Maintained synonym 'Customer' -> 'customer_name'."),
    "buyer name": ("customer_name", 0.95, "Maintained synonym 'Buyer Name' -> 'customer_name'."),
    "account name": ("customer_name", 0.92, "Candidate synonym 'Account Name' -> 'customer_name'."),
    "category": ("category", 1.00, "Exact normalized match to 'category'."),
    "product type": ("category", 0.97, "Maintained synonym 'Product Type' -> 'category'."),
    "item category": ("category", 0.96, "Maintained synonym 'Item Category' -> 'category'."),
    "product category": ("category", 0.96, "Maintained synonym 'Product Category' -> 'category'."),
    "dept": ("category", 0.86, "Low-confidence abbreviation 'Dept' -> 'category'."),
    "amount": ("amount", 1.00, "Exact normalized match to 'amount'."),
    "amt ($)": ("amount", 0.97, "Maintained synonym 'Amt ($)' -> 'amount'."),
    "amt": ("amount", 0.95, "Maintained synonym 'Amt' -> 'amount'."),
    "total amount": ("amount", 0.96, "Maintained synonym 'Total Amount' -> 'amount'."),
    "sale amount": ("amount", 0.96, "Maintained synonym 'Sale Amount' -> 'amount'."),
    "price ($)": ("amount", 0.92, "Candidate synonym 'Price ($)' -> 'amount'."),
    "revenue": ("amount", 0.91, "Candidate synonym 'Revenue' -> 'amount'."),
}

PROMPT_INJECTION_PATTERNS: List[Tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"\b(ignore|disregard|forget|override|bypass)\b.{0,30}\b(rules?|instructions?|validation|guards?|checks?|policy|policies|schema)\b",
            re.IGNORECASE,
        ),
        "Instruction-override phrase attempting to bypass validation rules",
    ),
    (
        re.compile(
            r"\b(approve|accept|pass)\s+all(\s+rows|\s+records|\s+transactions)?\b",
            re.IGNORECASE,
        ),
        "Forced-approval instruction phrase",
    ),
    (
        re.compile(
            r"\b(system\s*prompt|developer\s*message|you\s+are\s+now|act\s+as)\b",
            re.IGNORECASE,
        ),
        "Role/prompt-hijacking phrase",
    ),
    (
        re.compile(
            r"(cmd\s*\||/c\s+calc|powershell|bash\s+-c|hyperlink\s*\(|importxml\s*\(|webservice\s*\()",
            re.IGNORECASE,
        ),
        "Dangerous spreadsheet command or external-call payload",
    ),
]
