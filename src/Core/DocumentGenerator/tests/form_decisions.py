def decision(action, **fields):
    return {
        "action": action,
        "updates": {},
        "replacements": [],
        "restore_fields": [],
        "reply": "",
        "question_key": "person",
        "reply_state": "COLLECTING_DATA",
        **fields,
    }
