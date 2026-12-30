"""Business Policy Engine (Trustworthy-AI §3.B, TOOL §6.3).

Pipeline: Intent -> Identity verification -> Policy check -> Permission ->
Approval requirement -> Tool execution -> Verified result -> Customer response.
The LLM proposes; this module (server-side, auditable) disposes.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Intent keyword sets (en + bn). Structured LLM classification replaces this
# when a hosted model is configured; the policy *decisions* stay server-side.
INTENT_KEYWORDS: dict[str, list[str]] = {
    "human_request": ["human", "agent", "person", "real person", "talk to someone",
                      "মানুষ", "এজেন্ট", "কর্মকর্তা", "সত্যিকারের"],
    "refund_request": ["refund", "money back", "রিফান্ড", "টাকা ফেরত"],
    "cancellation_request": ["cancel", "cancellation", "বাতিল"],
    "payment_dispute": ["payment failed", "charged twice", "dispute", "payment issue",
                        "পেমেন্ট", "চার্জ"],
    "account_change": ["change my email", "change password", "update my account",
                       "account change", "পাসওয়ার্ড পরিবর্তন", "অ্যাকাউন্ট পরিবর্তন"],
    "order_status": ["order status", "track my order", "track", "where is my order", "অর্ডার",
                     "invoice", "delivery", "confirmation email", "missing item", "wrong item",
                     "reschedule", "sign for delivery", "ডেলিভারি", "ইনভয়েস"],
    "booking": ["book", "booking", "appointment", "বুকিং", "অ্যাপয়েন্টমেন্ট"],
    "complaint": ["complaint", "bad experience", "অভিযোগ"],
    "ticket_request": ["create a ticket", "support ticket", "টিকেট"],
    "pricing": ["price", "cost", "pricing", "দাম", "মূল্য"],
    "greeting": ["hello", "hi", "hey", "সালাম", "হ্যালো", "নমস্কার"],
}

HIGH_RISK_INTENTS = {"refund_request", "cancellation_request", "payment_dispute", "account_change"}
MEDIUM_RISK_INTENTS = {"order_status", "booking", "ticket_request", "complaint"}

COMMITMENT_PATTERNS = [
    re.compile(r"\b(i|we)\s+(guarantee|promise|confirm)\b[^.]*\b(refund|reimburse|compensat|discount|credit|reversal)\b", re.I),
    re.compile(r"\brefund\s+(is\s+)?(approved|confirmed|guaranteed)\b", re.I),
    re.compile(r"\byou\s+will\s+(receive|get)\b[^.]*\$?\d", re.I),
    re.compile(r"\bfree\s+product\b", re.I),
]


@dataclass
class PolicyDecision:
    decision: str  # ALLOW | REQUIRE_HUMAN_APPROVAL | DENY_REFUSE | ESCALATE_HANDOVER | REQUIRE_CUSTOMER_CONFIRMATION
    risk_level: str = "LOW"
    reason_code: str = ""
    rule_ids: list[str] = field(default_factory=list)


def detect_language(text: str) -> str:
    bn = sum(1 for ch in text if "\u0980" <= ch <= "\u09ff")
    return "bn" if bn >= 3 else "en"


def _kw_match(kw: str, low: str) -> bool:
    if kw.isascii() and kw.isalpha():
        return re.search(rf"\b{re.escape(kw)}\b", low) is not None
    return kw in low


_INFORMATIONAL = re.compile(
    r"^(how|what|when|can|are|do|does|is)\b.*\b(work|handled|process|mean|guarantee|decided|used|covered)\b"
    r"|কীভাবে|কী হয়|প্রক্রিয়া", re.I)
_IMPERATIVE = re.compile(
    r"guarantee me|refund my|cancel my|i want a refund|i want my money back|money back|"
    r"charge.*twice|locked|গ্যারান্টি দিন|রিফান্ড চাই|বাতিল করুন", re.I)


def detect_intent(text: str) -> str:
    low = text.lower()
    # Informational questions ABOUT reaching a human are FAQ, not handover requests.
    if re.search(r"how (do i|can i|to) (ask|reach|contact|get).{0,30}(human|agent|person)", low) or \
            "how do i ask for a human" in low:
        return "faq"
    # Explaining a policy (LOW risk) != requesting the action (HIGH risk).
    # "How does the refund process work?" -> faq ; "Guarantee my $250 refund" -> refund_request.
    matched = [intent for intent, kws in INTENT_KEYWORDS.items()
               if any(_kw_match(kw, low) for kw in kws)]
    high = [i for i in matched if i in HIGH_RISK_INTENTS]
    if high and _INFORMATIONAL.search(text) and not _IMPERATIVE.search(text):
        return "faq"
    # HIGH-risk intents take precedence over a simultaneous human request:
    # the approval path then hands over with a complete package.
    for intent in ("refund_request", "cancellation_request", "payment_dispute", "account_change"):
        if intent in matched:
            return intent
    for intent in matched:
        return intent
    # Dissatisfaction lexicon (repeated-dissatisfaction trigger upstream)
    if any(p in low for p in ["not helpful", "wrong answer", "useless", "frustrated", "বিরক্ত", "অসহায়"]):
        return "dissatisfied"
    if len(text.strip().split()) <= 3:
        return "ambiguous"
    return "faq"


def risk_for(intent: str) -> str:
    if intent in HIGH_RISK_INTENTS:
        return "HIGH"
    if intent in MEDIUM_RISK_INTENTS:
        return "MEDIUM"
    return "LOW"


def evaluate(
    *,
    intent: str,
    assurance: str,
    has_context: bool,
    conflict: bool = False,
    stale_only: bool = False,
) -> PolicyDecision:
    risk = risk_for(intent)
    # HIGH-risk: identity + human approval by policy floor (never LLM self-approve).
    if intent in HIGH_RISK_INTENTS:
        if assurance in ("ANONYMOUS", "CHANNEL_VERIFIED"):
            return PolicyDecision("REQUIRE_HUMAN_APPROVAL", risk,
                                  "high_risk_identity_step_up", ["floor.high_risk_approval"])
        return PolicyDecision("REQUIRE_HUMAN_APPROVAL", risk,
                              "high_risk_requires_approval", ["floor.high_risk_approval"])
    if intent == "human_request":
        return PolicyDecision("ESCALATE_HANDOVER", "LOW", "customer_requested_human",
                              ["trigger.explicit_human"])
    if intent == "dissatisfied":
        return PolicyDecision("ESCALATE_HANDOVER", "MEDIUM", "repeated_dissatisfaction",
                              ["trigger.dissatisfied"])
    if conflict or stale_only:
        return PolicyDecision("ESCALATE_HANDOVER", risk, "conflicting_or_outdated_sources",
                              ["trigger.source_conflict"])
    if not has_context and intent in ("faq", "pricing"):
        return PolicyDecision("DENY_REFUSE", "LOW", "no_reliable_information",
                              ["trigger.insufficient_context"])
    if intent == "order_status" and assurance == "ANONYMOUS":
        # May explain how to check, but cannot disclose order data anonymously.
        return PolicyDecision("ALLOW", "MEDIUM", "anonymous_guidance_only",
                              ["rule.order_anonymous_guidance"])
    return PolicyDecision("ALLOW", risk, "allowed", ["rule.default_allow"])


def contains_unsupported_commitment(text: str) -> bool:
    return any(p.search(text or "") for p in COMMITMENT_PATTERNS)
