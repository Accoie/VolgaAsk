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
    """Создаёт одинаковую подстановку для повторов реквизита."""
    kind = match.lastgroup
    assert kind is not None
    value = match[kind]
    if kind == "email":
        key = (kind, value.casefold())
        if key not in known:
            known[key] = f"contact-{token_hex(5)}@example.invalid"
        return {value: known[key]}
    digits = "".join(c for c in value if c.isdigit())
    prefix = 1 if kind == "phone" else 0
    key = (kind, digits[prefix:])
    if key not in known:
        known[key] = "".join(str((int(c) + 1 + randbelow(9)) % 10) for c in digits[prefix:])
    numbers = iter(digits[:prefix] + known[key])
    return {value: "".join(next(numbers) if c.isdigit() else c for c in value)}
