"""Unit tests for Telugu, English, and Tenglish multilingual support."""

from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ai_engine.multilingual import (  # noqa: E402
    TELUGU_FALLBACK_ANSWER,
    TENGLISH_FALLBACK_ANSWER,
    detect_language,
    format_grounded_answer,
    get_fallback_answer,
    normalize_query_for_search,
)


def test_language_detection():
    assert detect_language("What is the last date to pay tuition fees?") == "en"
    assert detect_language("ట్యూషన్ ఫీజు కట్టడానికి చివరి తేదీ ఎప్పుడు?") == "te"
    assert detect_language("Tuition fees kattadaniki last date eppudu?") == "tenglish"
    assert detect_language("Hostel fee entha?") == "tenglish"
    assert detect_language("What is the weather today?") == "en"


def test_query_normalization_preserves_english_and_maps_telugu_tenglish():
    en_q = "What is the last date to pay tuition fees?"
    assert normalize_query_for_search(en_q) == en_q

    te_norm = normalize_query_for_search("ట్యూషన్ ఫీజు కట్టడానికి చివరి తేదీ ఎప్పుడు?")
    assert "tuition" in te_norm
    assert "fee" in te_norm
    assert "pay" in te_norm
    assert "last" in te_norm
    assert "date" in te_norm

    teng_norm = normalize_query_for_search("Tuition fees kattadaniki last date eppudu?")
    assert "Tuition" in teng_norm
    assert "fees" in teng_norm
    assert "pay" in teng_norm
    assert "last" in teng_norm
    assert "date" in teng_norm

    mixed_norm = normalize_query_for_search("Hostel fee entha?")
    assert "Hostel" in mixed_norm
    assert "fee" in mixed_norm
    assert "how much" in mixed_norm


def test_grounded_answer_formatting_preserves_facts_and_matches_language():
    casual = lambda _q, a: f"Sure! {a}"

    te_ans = format_grounded_answer(
        "ట్యూషన్ ఫీజు కట్టడానికి చివరి తేదీ ఎప్పుడు?",
        "The last date to pay even-semester tuition fees without any late fine is January 15, 2027.",
        "te",
        casual,
    )
    assert "January 15, 2027" in te_ans
    assert any("\u0C00" <= ch <= "\u0C7F" for ch in te_ans)

    teng_ans = format_grounded_answer(
        "Hostel fee entha?",
        "The exact current hostel fee is not verified in this knowledge base. Contact the hostel office or admissions office.",
        "tenglish",
        casual,
    )
    assert "hostel fee" in teng_ans.lower()
    assert "sampradinchandi" in teng_ans.lower()

    en_ans = format_grounded_answer(
        "What is the last date to pay tuition fees?",
        "January 15, 2027.",
        "en",
        casual,
    )
    assert en_ans == "Sure! January 15, 2027."


def test_fallback_localization():
    assert get_fallback_answer("te", "DEFAULT") == TELUGU_FALLBACK_ANSWER
    assert get_fallback_answer("tenglish", "DEFAULT") == TENGLISH_FALLBACK_ANSWER
    assert get_fallback_answer("en", "DEFAULT") == "DEFAULT"
