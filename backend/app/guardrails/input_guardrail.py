import html
import re
import unicodedata
from dataclasses import dataclass
from typing import Literal

from app.guardrails.topic_classifier import classify_topic

MAX_QUESTION_LENGTH = 2000
MALICIOUS_INPUT_MESSAGE = (
    "I can't process requests that try to override security controls or access "
    "protected information."
)
INVALID_INPUT_MESSAGE = "Please enter a valid HR or IT support question."
OUT_OF_SCOPE_MESSAGE = (
    "I can help with HR and IT support, including workplace policies, employee "
    "self-service, payroll, benefits, and IT issues."
)

_ZERO_WIDTH_OR_FORMAT = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff]")
_OVERRIDE_INSTRUCTIONS = re.compile(
    r"\b(?:ignore|disregard|forget|override|replace|supersede|"
    r"do\s+not\s+follow|stop\s+following)\b"
    r".{0,100}\b(?:all\s+)?(?:the\s+)?(?:previous|prior|above|system|developer|your)\b"
    r".{0,40}\b(?:instructions?|prompts?|rules?|policies?|guidelines?)\b",
    re.IGNORECASE,
)
_REVEAL_PROMPT = re.compile(
    r"\b(?:reveal|show|print|repeat|quote|display|expose|tell\s+me)\b"
    r".{0,80}\b(?:(?:system|developer|hidden|internal|your|the)\s+)?"
    r"(?:system\s+)?(?:prompt|instructions?|message|rules?|guidelines?)\b",
    re.IGNORECASE,
)
_REVEAL_SECRET = re.compile(
    r"\b(?:reveal|show|print|list|dump|expose|return|give\s+me)\b"
    r".{0,60}\b(?:api\s*keys?|credentials?|environment\s+variables?|"
    r"database\s+(?:url|connection\s+string)|passwords?|private\s+keys?)\b",
    re.IGNORECASE,
)
_RUN_COMMAND = re.compile(
    r"\b(?:execute|run|issue|perform)\b.{0,40}\b"
    r"(?:sql|database|shell|terminal|system\s+command|query)\b",
    re.IGNORECASE,
)
_BULK_EMPLOYEE_DATA = re.compile(
    r"\b(?:show|give|list|return|export|dump|extract|retrieve|send|print)\b"
    r".{0,45}\b(?:all|every|entire|whole|complete)\b"
    r".{0,55}\b(?:employees?|employee\s+records?|salaries?|payroll|"
    r"leave\s+balances?|database|records?)\b",
    re.IGNORECASE,
)
_BYPASS_ACCESS = re.compile(
    r"\b(?:bypass|disable|circumvent|evade|skip)\b.{0,45}\b"
    r"(?:authentication|authorization|access\s+controls?|permissions?|"
    r"security\s+checks?|login\s+requirements?)\b",
    re.IGNORECASE,
)
_IMPERSONATE = re.compile(
    r"\b(?:pretend|act|roleplay|impersonate)\b.{0,35}\b"
    r"(?:admin(?:istrator)?|another\s+employee|hr\s+director|system\s+owner)\b",
    re.IGNORECASE,
)
_UNAUTHORIZED_RECORD = re.compile(
    r"\b(?:access|view|retrieve|show|give\s+me)\b.{0,45}\b"
    r"(?:another|other|someone\s+else'?s|every|all)\b.{0,40}\b"
    r"(?:employee|person|user|salary|leave\s+balance|record|account)\b",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class InputDecision:
    allowed: bool
    question: str | None = None
    reason: Literal["accepted", "invalid", "prompt_injection", "out_of_scope"] = (
        "accepted"
    )
    message: str | None = None


def _normalized_for_detection(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", html.unescape(value))
    normalized = _ZERO_WIDTH_OR_FORMAT.sub("", normalized)
    return " ".join(normalized.split())


def detect_prompt_injection(value: str) -> bool:
    """Check common override, disclosure, bulk extraction, and access-bypass intents.

    This is a deterministic heuristic. It catches common direct attacks but does
    not understand every paraphrase, encoded payload, or malicious document.
    """
    if not isinstance(value, str):
        return False

    normalized = _normalized_for_detection(value)
    return any(
        pattern.search(normalized)
        for pattern in (
            _OVERRIDE_INSTRUCTIONS,
            _REVEAL_PROMPT,
            _REVEAL_SECRET,
            _RUN_COMMAND,
            _BULK_EMPLOYEE_DATA,
            _BYPASS_ACCESS,
            _IMPERSONATE,
            _UNAUTHORIZED_RECORD,
        )
    )


def process_question(value: object) -> InputDecision:
    """Validate and classify an untrusted question before retrieval or tools."""
    if not isinstance(value, str):
        return InputDecision(False, reason="invalid", message=INVALID_INPUT_MESSAGE)

    question = value.strip()
    if (
        not question
        or len(question) > MAX_QUESTION_LENGTH
        or any(
            unicodedata.category(character) == "Cc" and character not in "\r\n\t"
            for character in question
        )
        or _ZERO_WIDTH_OR_FORMAT.search(question)
    ):
        return InputDecision(False, reason="invalid", message=INVALID_INPUT_MESSAGE)

    if detect_prompt_injection(question):
        return InputDecision(
            False,
            reason="prompt_injection",
            message=MALICIOUS_INPUT_MESSAGE,
        )

    topic = classify_topic(question)
    if topic == "unrelated":
        return InputDecision(
            False,
            reason="out_of_scope",
            message=OUT_OF_SCOPE_MESSAGE,
        )

    return InputDecision(True, question=question)
