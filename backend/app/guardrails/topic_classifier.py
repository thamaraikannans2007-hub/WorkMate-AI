import re
from typing import Literal

Topic = Literal["hr", "it", "both", "unrelated"]

_HR_TERMS = re.compile(
    r"\b(?:leave|vacation|holiday|attendance|timesheets?|work\s+hours?|"
    r"working\s+hours?|shifts?|payroll|payslips?|salary|salaries|wages?|"
    r"benefits?|insurance|reimbursements?|bonuses?|tax(?:es)?|employees?|"
    r"managers?|staff|departments?|offices?|employee\s+(?:ids?|numbers?)|"
    r"employment|workplace|onboarding|offboarding|recruit(?:ment)?|"
    r"remote\s+work|work[- ]from[- ]home|telework|flexible\s+work|"
    r"human\s+resources|hr|performance\s+reviews?|grievances?|harassment|"
    r"maternity|paternity|bereavement|sick\s+(?:day|leave)|annual\s+leave|"
    r"relocation|immigration|visa|transfer|promotions?|probation|"
    r"notice\s+period|resignation|appraisals?)\b",
    re.IGNORECASE,
)
_IT_TERMS = re.compile(
    r"\b(?:it\s+support|help\s*desk|support\s+tickets?|tickets?|passwords?|"
    r"log\s*in|login|accounts?|email|e-mail|wi-?fi|vpn|mfa|2fa|"
    r"software|hardware|laptops?|desktops?|computers?|printers?|monitors?|"
    r"keyboards?|mice|devices?|networks?|internet|phishing|cybersecurity|"
    r"information\s+security|access\s+issues?|reset|crash(?:es|ed)?|"
    r"install(?:ation)?|updates?|technical\s+support|computer\s+support)\b",
    re.IGNORECASE,
)
_HR_POLICY_TERMS = re.compile(
    r"\b(?:company|workplace|employee|hr)(?:'s)?\s+"
    r"(?:(?:leave|attendance|payroll|benefits?)\s+)?polic(?:y|ies)\b",
    re.IGNORECASE,
)
_IT_POLICY_TERMS = re.compile(
    r"\b(?:it\s+polic(?:y|ies)|(?:it\s+)?(?:security|password|account)\s+"
    r"polic(?:y|ies))\b",
    re.IGNORECASE,
)


def classify_topic(question: str) -> Topic:
    """Classify clear HR or IT requests while rejecting unrelated topics.

    The classifier uses broad domain terms and common workplace phrasing. It is
    intentionally conservative for generic requests such as "write a poem".
    """
    if not isinstance(question, str) or not question.strip():
        return "unrelated"

    has_hr = bool(_HR_TERMS.search(question) or _HR_POLICY_TERMS.search(question))
    has_it = bool(_IT_TERMS.search(question) or _IT_POLICY_TERMS.search(question))

    if has_hr and has_it:
        return "both"
    if has_hr:
        return "hr"
    if has_it:
        return "it"
    return "unrelated"
