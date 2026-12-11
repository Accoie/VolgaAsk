from .form_replies import USER_REPLY_STYLE


TEMPLATE_SELECTION_INSTRUCTION = f"""{USER_REPLY_STYLE}
Выбери один наиболее подходящий документ из предложенных кандидатов по смыслу запроса
и верни его идентификатор в template_id. В reply назови выбранный документ и попроси
подтвердить выбор. Если подходящего документа нет, верни null и попроси в reply
уточнить, какой документ нужен."""
