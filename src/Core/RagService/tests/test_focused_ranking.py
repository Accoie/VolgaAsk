from processing.focused_ranking import WINDOW_CHARS, find_relevant_excerpts


def test_no_match_returns_start_of_text():
    text = "Введение. " * WINDOW_CHARS

    excerpt, = find_relevant_excerpts("Сроки", [text])

    assert excerpt.text == text[:WINDOW_CHARS]
    assert excerpt.lexical_score == 0


def test_number_at_end_of_question_matches_a_separate_word():
    exact, longer = find_relevant_excerpts("На 5", ["«5»", "15"])

    assert exact.lexical_score > 0
    assert longer.lexical_score == 0


def test_rare_number_outweighs_repeated_common_term():
    text = "Приказ " * 10 + "текст " * WINDOW_CHARS + "за 2026 год"

    excerpt, common = find_relevant_excerpts("приказ 2026", [text, "Приказ"])

    assert excerpt.text.endswith("за 2026 год")
    assert excerpt.lexical_score > common.lexical_score


def test_equal_matches_keep_first_window_and_original_case():
    text = "СТИПЕНДИЯ " + "текст " * WINDOW_CHARS + "стипендии"

    excerpt, = find_relevant_excerpts("стипендий", [text])

    assert excerpt.text.startswith("СТИПЕНДИЯ")
    assert excerpt.lexical_score > 0
