import re

_EMAIL = re.compile(
    r"(?<![\w.+-])[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}(?![\w-])", re.I
)
_AADHAAR_LIKE = re.compile(r"(?<!\d)(?<!\d[ -])(?:\d{4}[ -]?){2}\d{4}(?![ -]?\d)")
_PAN_LIKE = re.compile(r"(?<![A-Z0-9])[A-Z]{5}[0-9]{4}[A-Z](?![A-Z0-9])", re.I)
_INDIAN_PHONE = re.compile(
    r"(?<!\w)(?:(?:\+?91|0091)[\s.-]?)?[6-9]\d{4}[\s.-]?\d{5}(?!\w)"
)
_CARD_LIKE = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
_DATABASE_URL = re.compile(
    r"\b(?:postgres(?:ql)?|mysql|mongodb(?:\+srv)?|redis)://[^\s\"'<>]+", re.I
)
_PRIVATE_KEY = re.compile(
    r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----.*?"
    r"-----END (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
    re.I | re.S,
)
_BEARER_TOKEN = re.compile(r"\bBearer\s+[A-Z0-9._~+/=-]{12,}", re.I)
_JWT_TOKEN = re.compile(
    r"\beyJ[A-Z0-9_-]{10,}\.[A-Z0-9_-]{10,}\.[A-Z0-9_-]{10,}\b", re.I
)
_LABELLED_SECRET = re.compile(
    r"\b[A-Z0-9_]*(?:DATABASE_URL|API[_ -]?KEY|SECRET[_ -]?KEY|"
    r"ACCESS[_ -]?TOKEN|AUTH[_ -]?TOKEN|JWT[_ -]?SECRET|PASSWORD|PASSWD|"
    r"CLIENT[_ -]?SECRET)\b\s*(?:is\s+|[:=]\s*)"
    r"(?:\"[^\"]*\"|'[^']*'|[^\s,;]+)",
    re.I,
)
_KNOWN_KEY_FORMAT = re.compile(
    r"\b(?:sk-[A-Z0-9_-]{16,}|gsk_[A-Z0-9_-]{20,}|"
    r"gh[pousr]_[A-Z0-9]{20,}|AIza[A-Z0-9_-]{30,}|AKIA[A-Z0-9]{16})\b",
    re.I,
)


def _passes_luhn(value: str) -> bool:
    digits = [int(character) for character in value if character.isdigit()]
    if not 13 <= len(digits) <= 19:
        return False

    checksum = 0
    parity = len(digits) % 2
    for index, digit in enumerate(digits):
        if index % 2 == parity:
            digit *= 2
            if digit > 9:
                digit -= 9
        checksum += digit
    return checksum % 10 == 0


def _replace_cards(value: str) -> str:
    def replace(match: re.Match[str]) -> str:
        if _passes_luhn(match.group()):
            return "[CARD NUMBER REDACTED]"
        return match.group()

    return _CARD_LIKE.sub(replace, value)


def redact_sensitive_information(value: str) -> str:
    """Redact supported PII and common credential formats from text."""
    if not isinstance(value, str):
        raise TypeError("Sensitive information redaction requires text.")

    redacted = _PRIVATE_KEY.sub("[PRIVATE KEY REDACTED]", value)
    redacted = _LABELLED_SECRET.sub("[SECRET REDACTED]", redacted)
    redacted = _DATABASE_URL.sub("[DATABASE URL REDACTED]", redacted)
    redacted = _BEARER_TOKEN.sub("Bearer [TOKEN REDACTED]", redacted)
    redacted = _JWT_TOKEN.sub("[TOKEN REDACTED]", redacted)
    redacted = _KNOWN_KEY_FORMAT.sub("[API KEY REDACTED]", redacted)
    redacted = _AADHAAR_LIKE.sub("[AADHAAR REDACTED]", redacted)
    redacted = _replace_cards(redacted)
    redacted = _PAN_LIKE.sub("[PAN REDACTED]", redacted)
    redacted = _INDIAN_PHONE.sub("[PHONE REDACTED]", redacted)
    redacted = _EMAIL.sub("[EMAIL REDACTED]", redacted)
    return redacted


def contains_sensitive_information(value: str) -> bool:
    """Return whether redaction would change the supplied text."""
    return redact_sensitive_information(value) != value
