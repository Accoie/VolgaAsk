import re
from secrets import choice, randbelow, token_hex


FIELD = re.compile(
    r"\s*(?:ИНН\s*[:№]?\s*(?P<inn>\d{12})"
    r"|(?:номер паспорта|паспорт)\s*[:№]?\s*(?P<passport>(?:\d{2}\s?\d{2}\s?)?\d{6})"
    r"|(?:контактный телефон|телефон|тел\.?)\s*:?\s*(?P<phone>(?:\+7|8)[ -]*"
    r"(?:\(\d{3}\)|\d{3})[ -]*\d{3}[ -]*\d{2}[ -]*\d{2})"
    r"|(?:e-mail|email|электронная почта)\s*:?\s*(?P<email>[\w.+-]+@[\w.-]+\.\w+))\s*",
    re.IGNORECASE,
)


NAME_LABEL = re.compile(r"(?:ф\.?\s*и\.?\s*о\.?(?:\s+полностью|\s+студента|\s+заявителя)?|фамилия,? имя,? отчество)", re.I)
PERSON_NAME = re.compile(r"[А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?(?: [А-ЯЁ][а-яё]+(?:-[А-ЯЁ][а-яё]+)?){1,2}")
SYNTHETIC_NAMES = (
    ("Сомов", "Луговой", "Озеров", "Миронов"),
    ("Артём", "Игорь", "Олег", "Михаил"),
    ("Ильич", "Олегович", "Игоревич", "Андреевич"),
)


def component_replacement(label: str, value: str, known: dict[tuple[str, str], str]) -> str | None:
    """Подменяет значение, если подпись компонента и его формат согласуются."""
    match = FIELD.fullmatch(f"{label}: {value}")
    if match and match.lastgroup and match[match.lastgroup] == value:
        return field_replacement(match, known)[value]
    if not NAME_LABEL.fullmatch(label) or not PERSON_NAME.fullmatch(value):
        return None

    key = ("name", value.casefold())
    if key not in known:
        words = value.split()
        excluded = set(re.split(r"[- ]", value.casefold()))
        parts = []
        for candidates in SYNTHETIC_NAMES[:len(words)]:
            available = [word for word in candidates if word.casefold() not in excluded]
            if not available:
                return None
            parts.append(choice(available))
        known[key] = " ".join(parts)
    return known[key]


def field_replacement(match: re.Match[str], known: dict[tuple[str, str], str]) -> dict[str, str]:
    """Заменяет реквизит, сохраняя подстановку для повторов."""
    field_type = match.lastgroup
    assert field_type is not None
    original_value = match[field_type]

    match field_type:
        case "email":
            replacement = replace_email(original_value, known)
        case "phone":
            replacement = replace_number(original_value, field_type, known, prefix=1)
        case _:
            replacement = replace_number(original_value, field_type, known)

    return {original_value: replacement}


def replace_email(value: str, known: dict[tuple[str, str], str]) -> str:
    """Подставляет вымышленный email."""
    key = ("email", value.casefold())
    if key not in known:
        known[key] = f"contact-{token_hex(5)}@example.invalid"
    return known[key]


def replace_number(
    value: str, kind: str, known: dict[tuple[str, str], str], prefix: int = 0,
) -> str:
    """Заменяет цифры, сохраняя формат и заданный префикс."""
    digits = "".join(char for char in value if char.isdigit())
    digits_to_replace = digits[prefix:]
    key = (kind, digits_to_replace)
    if key not in known:
        known[key] = "".join(random_digit(digit) for digit in digits_to_replace)

    replacement_digits = iter(digits[:prefix] + known[key])
    return "".join(next(replacement_digits) if char.isdigit() else char for char in value)


def random_digit(digit: str) -> str:
    """Выбирает цифру, отличную от исходной."""
    return str((int(digit) + 1 + randbelow(9)) % 10)
