READABILITY_USABLE = "usable"
READABILITY_GARBLED = "garbled"
READABILITY_VERDICTS = (READABILITY_USABLE, READABILITY_GARBLED)

PDF_READABILITY_RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "summary": {"type": "string"},
        "verdict": {"enum": list(READABILITY_VERDICTS)},
    },
    "required": ["summary", "verdict"],
}
