import re


# Order matters: IBAN before phone, so the digits of an IBAN are not half-masked as a phone number.
_PATTERNS = [
    (re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,7}(?:\s?[A-Z0-9]{1,3})?\b"), "[IBAN]"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[EMAIL]"),
    (re.compile(r"(?<!\w)\+?\d[\d /-]{7,}\d"), "[PHONE]"),
]


def redact(text: str) -> str:
    """Masks personal data before it reaches logs or telemetry (DSGVO: data minimisation)."""
    for pattern, label in _PATTERNS:
        text = pattern.sub(label, text)
    return text
