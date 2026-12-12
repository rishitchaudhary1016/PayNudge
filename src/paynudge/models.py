"""Data shapes used across the app."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

# The fields the AI must extract. Used for the JSON schema and for evaluation.
FIELDS = [
    "client_name", "client_phone", "client_email", "invoice_number",
    "invoice_date", "due_date", "line_items", "subtotal", "tax", "total",
]
REQUIRED_FIELDS = ["client_name", "invoice_number", "invoice_date", "due_date", "total"]


@dataclass
class LineItem:
    description: str = ""
    quantity: float | None = None
    rate: float | None = None
    amount: float | None = None


@dataclass
class InvoiceData:
    """What we read from an invoice. Amounts are in rupees here (as printed);
    they are converted to paise by money.rupees_to_paise before any payment call."""
    client_name: str | None = None
    client_phone: str | None = None
    client_email: str | None = None
    invoice_number: str | None = None
    invoice_date: str | None = None      # ISO yyyy-mm-dd
    due_date: str | None = None          # ISO yyyy-mm-dd
    payment_terms_days: int | None = None  # e.g. "Net 15" -> 15 (used only if due_date is missing)
    line_items: list[LineItem] = field(default_factory=list)
    subtotal: float | None = None
    tax: float | None = None
    total: float | None = None
    # About the document as a whole (added after testing on real invoices, see docs/real_data_report.md)
    amount_due: float | None = None          # balance still to pay if printed apart from the total (TDS, advance)
    currency: str | None = None              # "INR", "EUR", ...
    already_paid: bool | None = None         # "Paid", "Total paid", "Balance 0.00", a payment receipt
    not_payment_request: bool | None = None  # "Please do not pay", "charged automatically", "not a demand for payment"
    invoice_count: int | None = None         # separate invoices (different numbers) in one file
    amount_in_words: str | None = None       # the total in words, as printed
    instructions_to_ai: bool | None = None   # text on the document that tries to instruct an AI

    def amount_to_request(self) -> float | None:
        """What the payment link asks for: the printed amount due if there is one, else the total."""
        if self.amount_due is not None and self.amount_due > 0:
            return self.amount_due
        return self.total

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "InvoiceData":
        d = dict(d or {})
        items = [LineItem(**{k: it.get(k) for k in ("description", "quantity", "rate", "amount")})
                 for it in (d.pop("line_items", None) or []) if isinstance(it, dict)]
        known = {k: d.get(k) for k in cls.__dataclass_fields__ if k != "line_items"}
        return cls(line_items=items, **known)


@dataclass
class ExtractionResult:
    data: InvoiceData
    confidence: float = 0.0              # model's self-reported overall confidence 0..1
    uncertain_fields: list[str] = field(default_factory=list)
    source_kind: str = "text"            # "pdf_text", "image", "text"
    method: str = ""                     # "gemini:<model>", "demo-cache", "rule-based"
    raw_text: str = ""                   # text we sent to the model (for grounding checks)
    latency_s: float = 0.0
    notes: list[str] = field(default_factory=list)
    error: str | None = None
    source_px: int | None = None         # longer side of an uploaded photo, in pixels (None for PDFs/text)


@dataclass
class Check:
    """One result from the stop-and-ask rules."""
    code: str          # MISSING_FIELD, TOTALS_MISMATCH, HIGH_AMOUNT, DUPLICATE, PAST_DUE, LOW_CONFIDENCE
    severity: str      # "block" (must fix) or "confirm" (must tick to acknowledge)
    message: str
    field: str | None = None
