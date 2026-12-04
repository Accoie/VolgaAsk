import json
import logging
import re

import regex
from snowballstemmer import stemmer

from ..errors import ProviderError
from llm.base import BaseLLMProvider
from ..templates.schemas import DocumentTemplate, TemplateField

logger = logging.getLogger(__name__)


def structured_correction(fields, values, message):
    """Заменяет именованную часть значения по формату компонента."""
    command = re.search(r"(?:\s+на\s+|\s*[:=]\s*)([^\n,]+)$", message, re.I)
    if not command:
        return {}
    morph = stemmer("russian")
    target = set(morph.stemWords(re.findall(r"\w+", message[:command.start()].casefold())))
    replacement = command[1].strip().strip("«»\"")
    matches = []
    for field in fields:
        value = values.get(field.key)
        if not isinstance(value, str) or not field.constraints.pattern:
            continue
        try:
            parsed = regex.fullmatch(field.constraints.pattern, value, timeout=0.05)
        except (regex.error, TimeoutError):
            continue
        if not parsed:
            continue
        for part in parsed.groupdict():
            if parsed[part] is not None and morph.stemWord(part.casefold()) in target:
                start, end = parsed.span(part)
                updated = value[:start] + replacement + value[end:]
                expected = {**parsed.groupdict(), part: replacement}
                try:
                    check = regex.fullmatch(field.constraints.pattern, updated, timeout=0.05)
                except (regex.error, TimeoutError):
                    continue
                if check and check.groupdict() == expected:
                    matches.append((field.key, updated))
    return dict(matches) if len(matches) == 1 else {}


class FieldExtractor:
    def __init__(self, provider: BaseLLMProvider):
        """Сохраняет провайдер модели."""
        self.provider = provider

    def extract(
        self, template: DocumentTemplate, message: str, current: TemplateField | None, *,
        initial: bool = False, ordered: list[TemplateField] | None = None,
    ) -> dict[str, str]:
        """Извлекает явно указанные значения из сообщения."""
        labels = {field.key: field.caption for field in template.fields}
        if initial:
            return self._extract_initial(template, message, labels)
        return self._extract_fields(labels, message, current, ordered)

    def _extract_initial(
        self, template: DocumentTemplate, message: str, labels: dict[str, str],
    ) -> dict[str, str]:
        """Отделяет выбор документа от явно указанных данных."""
        fields = {
            "type": "object",
            "properties": {key: {"type": ["string", "null"]} for key in labels},
            "additionalProperties": False,
        }
        schema = {
            "type": "object",
            "properties": {
                "document_request": {"type": "string"},
                "fields": fields,
            },
            "required": ["document_request", "fields"],
            "additionalProperties": False,
        }
        instruction = (
            "Разбери сообщение, с которого пользователь начал оформление. В document_request дословно процитируй "
            "фрагмент, в котором он просит оформить документ или называет нужный вид документа. "
            "Если фраза выражает только выбор документа, процитируй её целиком и верни пустой fields. "
            "Если указаны и выбор, и данные, процитируй в document_request только выбор, без самих данных. "
            "В fields копируй значения дословно только из остального текста. "
            "Причина или основание должны описывать обстоятельство, которое сообщил пользователь. "
            "Название документа и желание его оформить не подтверждают ни одного поля. "
            "Пропускай отсутствующие и неоднозначные поля. "
            f"Выбранный документ: {template.title}. Поля и их смысл: " + json.dumps(labels, ensure_ascii=False)
        )
        result = self.provider.request_json(instruction, message, schema)
        request = result.get("document_request")
        values = result.get("fields")
        if not isinstance(request, str) or not self.is_quoted(request, message) or not isinstance(values, dict):
            return {}
        pattern = r"(?<!\w)" + re.escape(request.strip()) + r"(?!\w)"
        segments = re.split(pattern, message, flags=re.IGNORECASE)
        return {key: value for key, value in values.items()
                if key in labels and any(self.is_quoted(value, segment) for segment in segments)}

    def _extract_fields(
        self, labels: dict[str, str], message: str, current: TemplateField | None,
        ordered: list[TemplateField] | None,
    ) -> dict[str, str]:
        """Запрашивает значения заданных полей."""
        schema = {
            "type": "object",
            "properties": {key: {"type": ["string", "null"]} for key in labels},
            "additionalProperties": False,
        }
        instruction = self._instruction(labels, current)
        if ordered:
            order = ", ".join(f"{field.key} ({field.caption})" for field in ordered)
            instruction = (
                "Разбери список ответов на вопросы анкеты. Используй порядок для списка без названий, "
                "только если число значений совпадает с числом ожидаемых полей: " + order + ". "
                "Если значений меньше, сопоставляй по смыслу, оставляй пропуски и не сдвигай ответы. "
                "Если реплика является вопросом или командой без данных, верни пустой объект. "
                "Если пользователь назвал поля явно, сопоставь по названиям. "
                "Копируй значения дословно, включая знаки, цифры и регистр. "
                "Не придумывай пропущенные значения. Поля: " + json.dumps(labels, ensure_ascii=False)
            )
        result = self.provider.request_json(instruction, message, schema)
        if result.keys() - labels.keys():
            logger.warning("В ответе модели присутствуют неизвестные поля")
            raise ProviderError("Модель вернула некорректный ответ. Повтори сообщение.")
        return {key: value for key, value in result.items() if self.is_quoted(value, message)}

    def corrections(self, message, context, values, fields):
        """Собирает правки с явным указанием заменяемого фрагмента."""
        item = {"type": "object", "properties": {
            "key": {"enum": [field.key for field in fields]},
            "action": {"enum": ["set", "replace", "restore", "keep"]},
            "old": {"type": ["string", "null"]}, "value": {"type": ["string", "null"]}},
            "required": ["key", "action", "old", "value"], "additionalProperties": False}
        result = self.provider.request_json(
            "Выдели только явно запрошенные правки. set меняет значение целиком. "
            "replace меняет только часть: old дословно из текущего значения, value дословно из новой реплики. "
            "Например для «поменяй только имя на Пётр» найди имя в текущем значении, не меняй фамилию и отчество. "
            "restore восстанавливает предыдущее значение, keep оставляет текущее. "
            "Не переноси данные из контекста в value. Если правок нет, верни пустой массив. Контекст: " + context,
            message, {"type": "object", "properties": {"edits": {"type": "array", "items": item}},
                      "required": ["edits"]})
        return [edit for edit in result.get("edits", []) if edit["key"] in {field.key for field in fields}
                and (edit["action"] != "replace" or edit["key"] in values)]

    @staticmethod
    def _instruction(labels: dict[str, str], current: TemplateField | None) -> str:
        """Собирает инструкцию для извлечения полей."""
        focus = f"{current.key} — {current.question or current.caption}" if current else "текущего поля нет, ищи явно указанные данные"
        return (
            "Извлеки только данные заявителя из последнего сообщения. "
            "Каждое значение копируй дословно из сообщения, без пояснений и догадок. "
            "Короткий ответ без названия поля относится к текущему вопросу. "
            "Учитывай явные исправления и несколько полей за раз. "
            "Если сообщение начинается с просьбы оформить заявление, пропусти эту просьбу и извлеки данные после неё. "
            "Верни объект со всеми прямо указанными полями. Отсутствующие пропусти. "
            "Пример: «Я Петров Пётр Петрович, группа АБ-123» — "
            '{"full_name":"Петров Пётр Петрович","group":"АБ-123"}. '
            "Если данных нет, верни {}. "
            f"Текущий вопрос: {focus}. Поля: " + json.dumps(labels, ensure_ascii=False)
        )

    @staticmethod
    def is_quoted(value: object, message: str) -> bool:
        """Проверяет, что значение взято из ответа пользователя."""
        if not isinstance(value, str) or not value.strip():
            return False
        pattern = r"(?<!\w)" + re.escape(value.strip()) + r"(?!\w)"
        return re.search(pattern, message, re.IGNORECASE) is not None

