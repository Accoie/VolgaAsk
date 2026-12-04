import json
import re
from pathlib import Path

from llm.volgatech import VolgatechError

from ..errors import DocumentError, FieldError, ProviderError
from ..rendering.renderer import DocumentRenderer
from ..rendering.validator import FieldValidator, display_value
from ..templates.database import DbRegistry
from ..templates.resolver import TemplateResolver
from ..templates.schemas import DocumentTemplate, TemplateChoice, TemplateField
from .extractor import FieldExtractor, structured_correction
from .session import DialogSession, DialogState
from .interpreter import DialogInterpreter

class DialogManager:
    def __init__(self, registry: DbRegistry, resolver: TemplateResolver,
                 extractor: FieldExtractor, renderer: DocumentRenderer):
        """Подключает компоненты диалога."""
        self.registry = registry
        self.resolver = resolver
        self.extractor = extractor
        self.renderer = renderer
        self.interpreter = DialogInterpreter(extractor.provider)

    def handle(self, session: DialogSession, message: str, suggested: TemplateChoice | None = None) -> None:
        """Обрабатывает сообщение в текущем состоянии."""
        if session.state in {DialogState.CANCELLED, DialogState.GENERATED}:
            return
        if self.is_cancel(message):
            self.cancel(session)
            return
        self._handle(session, message, suggested)
        if session.state != DialogState.CANCELLED:
            self._remember(session, message)

    @staticmethod
    def is_cancel(message: str) -> bool:
        """Распознаёт явный выход из заполнения."""
        text = message.strip().casefold().strip(".! ").replace("ё", "е")
        return bool(re.fullmatch(
            r"отмена|отмени(?:те)?(?:\s+(?:все|документ|заявление|заполнение|оформление))?"
            r"|стоп|прекрати(?:те)? (?:заполнение|оформление)|вернись в чат"
            r"|не (?:хочу|буду)(?: больше)? (?:заполнять|оформлять)(?: документ| заявление)?", text))

    @staticmethod
    def _remember(session, message):
        """Запоминает реплики завершённого шага."""
        session.recent_messages = [*session.recent_messages[-6:], message[:1200], session.message[:1200]]

    def _handle(self, session: DialogSession, message: str, suggested: TemplateChoice | None) -> None:
        """Продолжает текущий шаг заполнения."""
        if session.state == DialogState.IDLE:
            self._resolve(session, message.strip(), suggested)
            return
        can_edit_fields = session.state in {DialogState.COLLECTING_DATA, DialogState.REVIEW}
        if can_edit_fields and self._history_command(session, message):
            return
        if can_edit_fields and self._is_correction(message):
            self._apply_corrections(session, self.registry.get(session.template_id), message)
            return
        if session.state == DialogState.COLLECTING_DATA and self._collect_explicit_answer(session, message):
            return

        response = self.interpreter.interpret(message, self._context(session))
        self._apply_interpreted_answer(session, message, response)

    def _collect_explicit_answer(self, session: DialogSession, message: str) -> bool:
        """Принимает значения, которые подходят текущему шагу."""
        if self._collect_direct(session, message) or self._collect_list(session, message):
            return True
        is_single_word = bool(re.fullmatch(r"[\w]+(?:[-–'’][\w]+)*[.!]?", message.strip()))
        return is_single_word and self._plain_answer(session, message)

    def _apply_interpreted_answer(self, session: DialogSession, message: str, response: dict) -> None:
        """Применяет действие, выбранное моделью."""
        action = response["action"]
        if action == "cancel":
            self.cancel(session)
        elif action == "unclear":
            if self._plain_answer(session, message):
                return
            self._clarify(session, "")
        elif action == "question":
            current = self._missing(session, self.registry.get(session.template_id))
            show_field_hint = session.state == DialogState.COLLECTING_DATA and current is not None
            reply = current.validation_hint if show_field_hint else response["reply"]
            self._clarify(session, reply)
        elif session.state == DialogState.TEMPLATE_SUGGESTED:
            self._answer_suggestion(session, action)
        elif session.state == DialogState.REVIEW and action == "confirm":
            self.generate(session)
        elif session.state == DialogState.REVIEW and action == "reject":
            session.message = "Укажи, какое поле нужно исправить, и его новое значение."
        elif action == "data":
            self._collect(session, message, response.get("value"))
        else:
            self._clarify(session, "")

    def revise(self, session: DialogSession, message: str) -> None:
        """Применяет правки к полям ранее созданного документа."""
        session.state = DialogState.REVIEW
        if self.is_cancel(message):
            self.cancel(session)
            return
        if not self._history_command(session, message):
            self._apply_corrections(session, self.registry.get(session.template_id), message)
        self._remember(session, message)

    def _history_command(self, session, message) -> bool:
        """Восстанавливает последнее изменение или оставляет данные."""
        text = message.strip().casefold().rstrip(".!")
        before = text in {"оставь как было", "оставь все как было", "оставь всё как было"}
        restore = text in {"верни предыдущее значение", "верни как было", "отмени последнее изменение"}
        if not restore and not before and text != "оставь как есть":
            return False
        template = self.registry.get(session.template_id)
        notice = ""
        if before and session.changes:
            restore = any(value is not None for value in session.changes[-1].values())
        if restore:
            if session.changes:
                self._restore(session, session.changes.pop())
                notice = "Предыдущее значение восстановлено.\n"
            else:
                notice = "Предыдущего значения пока нет.\n"
        self._next_question(session, template)
        session.message = notice + session.message
        return True

    @staticmethod
    def _restore(session, changes):
        """Восстанавливает состояние полей до правки."""
        for key, value in changes.items():
            if value is None:
                session.values.pop(key, None)
            else:
                session.values[key] = value

    def _clarify(self, session: DialogSession, reply: str) -> None:
        """Отвечает и возвращает пользователя к текущему шагу."""
        template = self.registry.get(session.template_id)
        current = self._missing(session, template)
        prompt = self._question(template, current) if session.state == DialogState.COLLECTING_DATA and current else ""
        if prompt and not reply:
            reply = f"Уточни, пожалуйста, поле «{current.caption}»."
        if prompt and prompt.casefold() in reply.casefold():
            prompt = ""
        session.message = "\n".join(filter(None, (reply.strip(), prompt))) or "Уточни, пожалуйста, свой ответ."

    def _context(self, session: DialogSession) -> str:
        """Описывает модели текущий шаг диалога."""
        template = self.registry.get(session.template_id)
        current = self._missing(session, template)
        fields = ", ".join(field.caption for field in template.fields)
        context = f"Документ: {template.title}. Поля заявления: {fields}. Этап: {session.state}. "
        context += "Текущие значения и недавние реплики: " + json.dumps(
            {"values": session.values, "messages": session.recent_messages[-6:]}, ensure_ascii=False) + ". "
        if session.state == DialogState.TEMPLATE_SUGGESTED:
            return context + "Ожидается согласие заполнить предложенный документ."
        if current:
            return context + f"Текущее поле: {current.caption}. Вопрос: {current.question or current.caption}"
        return context + "Данные показаны для проверки. Ожидается подтверждение создания или исправления."

    def _resolve(self, session: DialogSession, message: str, suggested: TemplateChoice | None = None) -> None:
        """Предлагает бланк или просит уточнить выбор."""
        if suggested:
            matches = [suggested]
            session.initial_messages.append(message)
        elif session.candidates and message.isdecimal():
            choices = {str(i): key for i, key in enumerate(session.candidates, 1)}
            if message not in choices:
                session.message = "Выбери номер из списка.\n" + self._choices(session)
                return
            matches = [self.registry.get(choices[message])]
        else:
            matches = self.resolver.resolve(message)
            if matches:
                session.initial_messages.append(message)
            else:
                session.initial_messages.clear()
        session.candidates = [template.id for template in matches]
        if len(matches) == 1:
            session.template_id = matches[0].id
            session.state = DialogState.TEMPLATE_SUGGESTED
            session.message = f"Я нашёл документ «{matches[0].title}». Заполнить его?"
        elif matches:
            session.message = "Какой документ нужен? Укажи номер или уточни запрос.\n" + self._choices(session)
        else:
            session.message = "Подходящий шаблон не найден. Опиши, какое заявление нужно."

    def _choices(self, session: DialogSession) -> str:
        """Перечисляет предложенные документы."""
        return "\n".join(
            f"{number}. {self.registry.get(key).title}"
            for number, key in enumerate(session.candidates, 1)
        )

    def _answer_suggestion(self, session: DialogSession, answer: str) -> None:
        """Обрабатывает ответ на предложение заполнить бланк."""
        if answer in {"confirm", "reject"}:
            self.confirm_template(session, answer == "confirm")
        else:
            session.message = "Хочешь заполнить этот документ?"

    def confirm_template(self, session: DialogSession, accepted: bool) -> None:
        """Начинает заполнение или завершает его при отказе."""
        if session.state != DialogState.TEMPLATE_SUGGESTED:
            raise DocumentError("Сначала выбери шаблон.")
        if not accepted:
            self.cancel(session)
            return
        template = self.registry.get(session.template_id)
        values = FieldValidator.defaults(template)
        message = "\n".join(session.initial_messages)
        extracted = self.extractor.extract(template, message, None, initial=True) if message else {}
        updates, errors = self._validate_updates(template, extracted)
        values.update(updates)
        session.values = values
        session.initial_messages.clear()
        session.candidates.clear()
        self._next_question(session, template)
        self._show_missing(session, template, errors)

    def _show_missing(self, session: DialogSession, template: DocumentTemplate, errors: list[str]) -> None:
        """Показывает, что осталось заполнить."""
        missing = [field.caption for field in template.fields if field.required and field.key not in session.values]
        notices = errors[:]
        if missing:
            notices.append(
                "Осталось указать: " + ", ".join(missing) + ". Можно прислать всё через запятую в этом порядке."
            )
        session.message = "\n".join([*notices, session.message])

    @staticmethod
    def _missing(session: DialogSession, template: DocumentTemplate) -> TemplateField | None:
        """Находит первое незаполненное обязательное поле."""
        return next((f for f in template.fields if f.required and f.key not in session.values), None)

    def _collect_list(self, session: DialogSession, message: str) -> bool:
        """Принимает список ответов на недостающие поля."""
        if "," not in message:
            return False
        template = self.registry.get(session.template_id)
        missing = [field for field in template.fields if field.required and field.key not in session.values]
        if len(missing) < 2:
            return False
        extracted = self.extractor.extract(template, message, missing[0], ordered=missing)
        if not extracted:
            return False
        self._save_updates(session, template, extracted, "")
        return True

    def _collect_direct(self, session: DialogSession, message: str) -> bool:
        """Сохраняет однозначный ответ без обращения к модели."""
        template = self.registry.get(session.template_id)
        current = self._missing(session, template)
        if not current:
            return False
        text = message.strip().rstrip(".!").rstrip()
        if current.type == "integer":
            if not re.fullmatch(r"[+-]?[0-9]+", FieldValidator.integer_text(current, text)):
                return False
        elif current.key == "study_form":
            form = FieldValidator.study_form(text)
            if form is None:
                return False
            text = form
        elif current.type in {"choice", "enum", "date", "boolean"}:
            try:
                FieldValidator.validate(current, text)
            except FieldError:
                return False
        elif current.constraints.pattern or current.options:
            try:
                FieldValidator.validate(current, text)
            except FieldError:
                return False
        else:
            return False
        self._save_updates(session, template, {current.key: text}, "")
        return True

    def _collect(self, session: DialogSession, message: str, value: object) -> None:
        """Сохраняет проверенные значения из одного сообщения."""
        template = self.registry.get(session.template_id)
        if session.state == DialogState.REVIEW:
            self._apply_corrections(session, template, message)
            return
        current = self._missing(session, template)
        extracted = self.extractor.extract(template, message, current)
        if current and current.key not in extracted and self.extractor.is_quoted(value, message):
            extracted[current.key] = value
        if not extracted and self._plain_answer(session, message):
            return
        self._save_updates(session, template, extracted, "")

    @staticmethod
    def _is_correction(message):
        """Находит явно запрошенную правку."""
        return bool(re.match(r"^(?:пожалуйста[ ,]+)?(?:измени|замени|поменяй|исправь|верни|оставь)\b", message.strip(), re.I))

    def _plain_answer(self, session, message):
        """Принимает короткий ответ на заданное поле после уточнения."""
        if session.state != DialogState.COLLECTING_DATA:
            return False
        text = message.strip()
        if (not text or "\n" in text or "?" in text or "," in text
                or not re.search(r"[\w]", text)
                or re.match(r"^(?:а\s+)?(?:не знаю|не помню|что|как|когда|где|кто|почему|зачем|уточни"
                            r"|оставь|верни|измени|да|нет|пока|пропусти|подтверждаю)\b", text, re.I)):
            return False
        template = self.registry.get(session.template_id)
        current = self._missing(session, template)
        if not current:
            return False
        self._save_updates(session, template, {current.key: text}, "")
        return True

    def _apply_corrections(self, session, template, message):
        """Применяет только подтверждённые текстом правки."""
        structured = structured_correction(template.fields, session.values, message)
        if structured:
            self._save_updates(session, template, structured, "")
            return
        edits = self.extractor.corrections(message, self._context(session), session.values, template.fields)
        updates, restores = {}, set()
        partial = bool(re.search(r"\b(?:только|лишь|часть|фрагмент)\b", message, re.I))
        for edit in edits:
            key, action, value, old = (edit[name] for name in ("key", "action", "value", "old"))
            if action == "restore":
                restores.add(key)
            if action == "keep" or not self.extractor.is_quoted(value, message):
                continue
            previous = session.values.get(key)
            if action == "set" and not (partial and previous is not None):
                updates[key] = value
            elif action == "replace" and isinstance(previous, str) and old and value:
                matches = list(re.finditer(r"(?<!\w)" + re.escape(old) + r"(?!\w)", previous, re.I))
                if len(matches) == 1:
                    start, end = matches[0].span()
                    updates[key] = previous[:start] + value + previous[end:]
        for key in restores:
            self._restore_latest(session, key)
        if not updates and (restores or any(edit["action"] == "keep" for edit in edits)):
            self._next_question(session, template)
            return
        self._save_updates(session, template, updates, "Укажи поле и его новое значение.")

    def _restore_latest(self, session, key):
        """Возвращает предыдущее значение выбранного поля."""
        for changes in reversed(session.changes):
            if key in changes:
                self._restore(session, {key: changes.pop(key)})
                session.changes = [item for item in session.changes if item]
                return

    def _save_updates(self, session: DialogSession, template: DocumentTemplate, extracted: dict, reply: str) -> None:
        """Сохраняет значения и продолжает диалог."""
        updates, errors = self._validate_updates(template, extracted)
        if not updates and not errors:
            self._clarify(session, reply)
            if session.state == DialogState.REVIEW:
                session.message += "\n" + self._review(session, template)
            return
        changes = {key: session.values.get(key) for key, value in updates.items() if session.values.get(key) != value}
        if changes:
            session.changes = [*session.changes[-19:], changes]
        session.values.update(updates)
        self._next_question(session, template)
        if errors:
            self._show_missing(session, template, errors)

    @staticmethod
    def _validate_updates(template: DocumentTemplate, extracted: dict) -> tuple[dict, list[str]]:
        """Проверяет каждое значение отдельно."""
        updates, errors = {}, []
        for field in template.fields:
            if field.key in extracted:
                try:
                    updates[field.key] = FieldValidator.validate(field, extracted[field.key])
                except FieldError as error:
                    errors.append(f"«{field.caption}». {error}")
        return updates, errors

    def _next_question(self, session: DialogSession, template: DocumentTemplate) -> None:
        """Выбирает следующий вопрос или показывает сводку."""
        current = self._missing(session, template)
        if current:
            session.state = DialogState.COLLECTING_DATA
            session.message = self._question(template, current)
        else:
            session.state = DialogState.REVIEW
            session.message = self._review(session, template)

    def _question(self, template: DocumentTemplate, field: TemplateField) -> str:
        """Формулирует вопрос по названию поля."""
        if field.question:
            return field.question
        schema = {"type": "object", "properties": {"question": {"type": "string"}}, "required": ["question"]}
        try:
            result = self.extractor.provider.request_json(
                "Задай заявителю один короткий вопрос на русском языке, чтобы заполнить указанное поле.",
                f"Документ: {template.title}. Поле: {field.caption}.", schema)
            if isinstance(result.get("question"), str) and result["question"].strip():
                return result["question"].strip()
        except (ProviderError, VolgatechError):
            pass
        return f"Укажи значение поля «{field.caption}»."

    @staticmethod
    def _review(session: DialogSession, template: DocumentTemplate) -> str:
        """Показывает поля перед созданием документа."""
        lines = [f"Проверь данные для документа «{template.title}»."]
        for field in template.fields:
            value = session.values.get(field.key)
            shown = display_value(value) if value is not None else "не указано"
            label = field.caption.replace("\\", "\\\\").replace("*", "\\*")
            text = shown.replace("\\", "\\\\").replace("*", "\\*")
            lines.append(f"**{label}**: {text}")
        lines.append("Подтверди создание DOCX или укажи, что нужно исправить.")
        return "\n".join(lines)

    def generate(self, session: DialogSession) -> Path:
        """Создаёт документ после подтверждения сводки."""
        if session.state == DialogState.GENERATED and session.output_path is not None:
            return session.output_path
        if session.state != DialogState.REVIEW:
            raise DocumentError("Сначала заполни обязательные поля и проверь данные.")
        template = self.registry.get(session.template_id)
        path = self.renderer.render(template, session.values)
        session.output_path = path
        session.state = DialogState.GENERATED
        session.message = f"Документ создан: {path}"
        return path

    @staticmethod
    def cancel(session: DialogSession) -> None:
        """Завершает сессию и очищает введённые данные."""
        if session.state == DialogState.GENERATED:
            raise DocumentError("Документ уже создан.")
        session.state = DialogState.CANCELLED
        session.template_id = None
        session.candidates.clear()
        session.values.clear()
        session.initial_messages.clear()
        session.recent_messages.clear()
        session.changes.clear()
        session.message = "Создание документа отменено. Можешь задать обычный вопрос."
