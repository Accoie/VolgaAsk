import re
from secrets import randbelow, token_hex


FIELD = re.compile(
    r"\s*(?:ИНН\s*[:№]?\s*(?P<inn>\d{12})"
    r"|(?:номер паспорта|паспорт)\s*[:№]?\s*(?P<passport>(?:\d{2}\s?\d{2}\s?)?\d{6})"
    r"|(?:контактный телефон|телефон|тел\.?)\s*:?\s*(?P<phone>(?:\+7|8)[ -]*"
    r"(?:\(\d{3}\)|\d{3})[ -]*\d{3}[ -]*\d{2}[ -]*\d{2})"
    r"|(?:e-mail|email|электронная почта)\s*:?\s*(?P<email>[\w.+-]+@[\w.-]+\.\w+))\s*",
    re.IGNORECASE,
)

def field_replacement(match: re.Match, known: dict) -> dict[str, str]:
    kind = match.lastgroup
    assert kind is not None

    value = match[kind]

    match kind:
        case "email":
            replacement = replace_email(value, known)
        case "phone":
            replacement = replace_number(value, kind, known, prefix=1)
        case _:
            replacement = replace_number(value, kind, known)

    return {value: replacement}

def replace_email(value: str, known: dict) -> str:
    key = ("email", value.casefold())

    if key not in known:
        known[key] = f"contact-{token_hex(5)}@example.invalid"

    return known[key]

def replace_number(
    value: str,
    kind: str,
    known: dict,
    prefix: int = 0
) -> str:
    digits = "".join(c for c in value if c.isdigit())
    key = (kind, digits[prefix:])

    if key not in known:
        known[key] = "".join(
            random_digit(c) for c in digits[prefix:]
        )

    numbers = iter(digits[:prefix] + known[key])

    return "".join(
        next(numbers) if c.isdigit() else c
        for c in value
    )

def random_digit(digit: str) -> str:
    return str((int(digit) + 1 + randbelow(9)) % 10)