"""Telugu, English, and Tenglish (transliterated/mixed) query normalization and response formatting.

Design goals:
- Zero external APIs or extra dependencies.
- Preserve existing English retrieval and answers unchanged.
- Never alter or mistranslate dates, fees, numbers, URLs, or official rules.
"""

from __future__ import annotations

import re
from typing import Dict, List, Literal

LanguageCode = Literal["en", "te", "tenglish"]

_TELUGU_CHAR_RE = re.compile(r"[\u0C00-\u0C7F]")

# Unambiguous Romanized Telugu (Tenglish) words used to detect transliterated/mixed queries.
_TENGLISH_MARKERS = {
    "eppudu",
    "entha",
    "enti",
    "emiti",
    "ekkada",
    "ela",
    "evaru",
    "enduku",
    "kattadaniki",
    "kattali",
    "cheppandi",
    "cheyandi",
    "cheyali",
    "kavali",
    "chivari",
    "tedi",
    "samayam",
    "samayalu",
    "gurinchi",
    "untundi",
    "unnaya",
    "undi",
    "ledu",
    "avasaram",
    "teesukovali",
    "pampali",
    "undali",
    "lekapothe",
    "kosam",
    "nundi",
    "nunchi",
    "meeku",
    "naaku",
    "maaku",
    "prashna",
    "samacharam",
    "pareeksha",
    "vidya",
    "vidyarthi",
    "chalana",
    "taruvatha",
    "mundu",
    "roju",
    "rojulu",
    "nelalu",
    "samvatsaram",
    "enthamandi",
    "evvaru",
    "dorukutundi",
    "untaya",
    "unnayi",
    "cheppu",
    "teliyacheyandi",
    "telusukovali",
    "kattukovachu",
    "kattadam",
}

# Telugu script word -> English search equivalent(s)
_TELUGU_TO_EN: Dict[str, str] = {
    "ట్యూషన్": "tuition",
    "ఫీజు": "fee",
    "ఫీజులు": "fees",
    "ఫీస్": "fees",
    "కట్టడానికి": "pay payment",
    "చెల్లించడానికి": "pay payment",
    "చెల్లింపు": "payment",
    "కట్టాలి": "pay",
    "చివరి": "last final",
    "తేదీ": "date",
    "తేది": "date",
    "ఎప్పుడు": "when",
    "ఎంత": "how much amount",
    "ఎక్కడ": "where",
    "ఏమిటి": "what",
    "ఏంటి": "what",
    "ఎలా": "how",
    "ఎవరు": "who",
    "ఎందుకు": "why",
    "హాస్టల్": "hostel",
    "మెస్": "mess",
    "మేస్": "mess",
    "భోజనం": "food mess",
    "టిఫిన్": "breakfast",
    "బ్రేక్‌ఫాస్ట్": "breakfast",
    "లంచ్": "lunch",
    "డిన్నర్": "dinner",
    "రాత్రి": "dinner night",
    "పరీక్ష": "exam examination",
    "పరీక్షల": "exam examination",
    "పరీక్షలు": "exams",
    "టైమ్‌టేబుల్": "timetable schedule",
    "టైం టేబుల్": "timetable schedule",
    "సమయం": "timing time",
    "సమయాలు": "timings hours",
    "కళాశాల": "college",
    "కాలేజీ": "college",
    "కాలేజ్": "college",
    "బోనఫైడ్": "bonafide",
    "సర్టిఫికేట్": "certificate",
    "సర్టిఫికెట్": "certificate",
    "లైబ్రరీ": "library",
    "గ్రంథాలయం": "library",
    "అడ్మిషన్": "admission",
    "అడ్మిషన్స్": "admissions",
    "ప్రవేశం": "admission",
    "బస్సు": "bus transport",
    "రవాణా": "transport",
    "ఫీజుల": "fees",
    "వివరాలు": "details",
    "నియమాలు": "rules",
    "హాజరు": "attendance",
    "అటెండెన్స్": "attendance",
    "స్కాలర్‌షిప్": "scholarship",
    "ర్యాంక్": "rank",
    "కౌన్సెలింగ్": "counseling",
    "కోర్సు": "course",
    "కోర్సులు": "courses",
    "బ్రాంచ్": "branch department",
    "బ్రాంచీలు": "branches departments",
    "విభాగం": "department",
    "సీట్లు": "seats",
    "సెలవులు": "holidays",
    "సెలవు": "holiday",
    "క్యాలెండర్": "calendar",
    "లేట్": "late",
    "ఫైన్": "fine penalty",
    "జరిమానా": "fine penalty",
    "హాల్": "hall",
    "టికెట్": "ticket",
    "హాల్‌టికెట్": "hall ticket",
    "ఫలితాలు": "results",
    "రిజల్ట్స్": "results",
    "ప్లేస్‌మెంట్": "placement",
    "ప్లేస్‌మెంట్స్": "placements",
    "సంప్రదించాలి": "contact",
    "ఫోన్": "phone contact",
    "నంబర్": "number",
    "చిరునామా": "address location",
    "వెబ్‌సైట్": "website",
    "ఉందా": "is available",
    "ఉన్నాయా": "are available",
    "చెప్పండి": "tell",
    "గురించి": "about",
    "లో": "in",
    "కు": "to",
    "కి": "to",
    "కోసం": "for",
    "మరియు": "and",
}

# Romanized Telugu (Tenglish) token -> English search equivalent(s)
_TENGLISH_TO_EN: Dict[str, str] = {
    "eppudu": "when",
    "entha": "how much",
    "enti": "what",
    "emiti": "what",
    "ekkada": "where",
    "ela": "how",
    "evaru": "who",
    "enduku": "why",
    "kattadaniki": "to pay",
    "kattali": "pay",
    "kattadam": "pay",
    "kattukovachu": "pay",
    "cheyadaniki": "to do",
    "cheyali": "do",
    "chivari": "last",
    "tedi": "date",
    "samayam": "timing",
    "samayalu": "timings",
    "gurinchi": "about",
    "cheppandi": "tell",
    "cheppu": "tell",
    "kavali": "need",
    "teesukovali": "get obtain",
    "pampali": "send",
    "untundi": "is",
    "unnaya": "are there",
    "unnayi": "are",
    "undi": "is",
    "ledu": "no not",
    "avasaram": "required",
    "pareeksha": "exam",
    "feezu": "fee",
    "kosam": "for",
    "nundi": "from",
    "nunchi": "from",
    "taruvatha": "after",
    "mundu": "before",
    "roju": "day",
    "rojulu": "days",
    "nelalu": "months",
    "samvatsaram": "year",
    "dorukutundi": "available",
    "telusukovali": "know",
    "jarimana": "fine penalty",
    "selavulu": "holidays",
    "selavu": "holiday",
    "bhavanam": "building",
    "bhojanam": "mess food",
}

TELUGU_FALLBACK_ANSWER = (
    "క్షమించండి, మీ ప్రశ్నకు సమాధానం ఇవ్వడానికి అప్‌లోడ్ చేసిన కళాశాల పత్రాలలో "
    "ధృవీకరించబడిన సమాచారం కనుగొనబడలేదు. మీ ప్రశ్న సమీక్ష కోసం నమోదు చేయబడింది."
)

TENGLISH_FALLBACK_ANSWER = (
    "Kshaminchandi, mee prashnaku samadhanam ivvadaniki upload chesina college "
    "documents lo verified information dorakaledu. Mee prashna review kosam log cheyabadindi."
)

# Exact/prefix-safe deterministic translations for verified KB phrases (preserves facts 100%).
_EXACT_TE_TRANSLATIONS: Dict[str, str] = {
    "Yes.": "అవును.",
    "No.": "లేదు.",
    "Raghu Engineering College.": "రఘు ఇంజనీరింగ్ కాలేజ్ (Raghu Engineering College).",
    "Raghu Institute of Technology.": "రఘు ఇన్‌స్టిట్యూట్ ఆఫ్ టెక్నాలజీ (Raghu Institute of Technology).",
    "Raghu Educational Society.": "రఘు ఎడ్యుకేషనల్ సొసైటీ (Raghu Educational Society).",
    "The exact current hostel fee is not verified in this knowledge base. Contact the hostel office or admissions office.": (
        "ఈ నాలెడ్జ్ బేస్‌లో ప్రస్తుత ఖచ్చితమైన హాస్టల్ ఫీజు ధృవీకరించబడలేదు. "
        "దయచేసి హాస్టల్ ఆఫీసు లేదా అడ్మిషన్స్ ఆఫీసును సంప్రదించండి."
    ),
}

_EXACT_TENGLISH_TRANSLATIONS: Dict[str, str] = {
    "The exact current hostel fee is not verified in this knowledge base. Contact the hostel office or admissions office.": (
        "Ee knowledge base lo prastutha exact hostel fee verify cheyabadaledu. "
        "Dayachesi hostel office leda admissions office ni sampradinchandi."
    ),
}


def detect_language(text: str) -> LanguageCode:
    """Detect whether a query is Telugu script ('te'), Tenglish/mixed ('tenglish'), or English ('en')."""
    raw = (text or "").strip()
    if not raw:
        return "en"

    if _TELUGU_CHAR_RE.search(raw):
        return "te"

    tokens = set(re.findall(r"[a-zA-Z]+", raw.lower()))
    if tokens & _TENGLISH_MARKERS:
        return "tenglish"

    return "en"


def normalize_query_for_search(text: str) -> str:
    """
    Convert Telugu script and Tenglish tokens into English equivalents for semantic search
    while keeping all English words, numbers, and codes intact.
    """
    raw = (text or "").strip()
    if not raw:
        return ""

    lang = detect_language(raw)
    if lang == "en":
        return raw

    parts: List[str] = []
    # Split preserving Telugu Unicode runs, ASCII alphanumeric tokens, and punctuation boundaries
    tokens = re.findall(r"[\u0C00-\u0C7F]+|[a-zA-Z0-9]+", raw)
    for tok in tokens:
        if _TELUGU_CHAR_RE.search(tok):
            mapped = _TELUGU_TO_EN.get(tok)
            if mapped:
                parts.append(mapped)
            else:
                # Partial stem matching for inflected Telugu words
                matched = False
                for k, v in _TELUGU_TO_EN.items():
                    if len(k) >= 3 and (k in tok or tok in k):
                        parts.append(v)
                        matched = True
                        break
                if not matched:
                    parts.append(tok)
        else:
            low = tok.lower()
            mapped = _TENGLISH_TO_EN.get(low)
            parts.append(mapped if mapped else tok)

    normalized = " ".join(parts).strip()
    return normalized or raw


def _translate_common_clauses_te(text: str) -> str:
    """Translate high-confidence recurring English clauses to Telugu while keeping all numbers/dates verbatim."""
    s = text.strip()
    if s in _EXACT_TE_TRANSLATIONS:
        return _EXACT_TE_TRANSLATIONS[s]

    # Preserve exact dates, fees, and rules by wrapping/translating only structural framing.
    replacements = [
        (r"\bNote:\s*", "గమనిక: "),
        (r"\bThe fee page notes possible revision from AY 2026-27\.", "ఫీజు పేజీలో AY 2026-27 నుండి మార్పు ఉండవచ్చని పేర్కొనబడింది."),
        (r"\bConfirm the applicable academic year and current AFRC-approved amount with admissions\.", "సంబంధిత విద్యా సంవత్సరం మరియు ప్రస్తుత AFRC ఆమోదిత మొత్తాన్ని అడ్మిషన్స్ విభాగంతో నిర్ధారించుకోండి."),
        (r"\bThe official fee page displays\s*", "అధికారిక ఫీజు పేజీ ప్రకారం: "),
        (r"\bper year\b", "సంవత్సరానికి"),
        (r"\bThe last date to pay even-semester tuition fees without any late fine is\b", "లేట్ ఫైన్ లేకుండా ఈవెన్-సెమిస్టర్ ట్యూషన్ ఫీజు చెల్లించడానికి చివరి తేదీ:"),
        (r"\bSemester examination fee must be paid by\b", "సెమిస్టర్ పరీక్ష ఫీజు చెల్లించాల్సిన చివరి తేదీ:"),
        (r"\bHostel gates close at\b", "హాస్టల్ గేట్లు మూసివేసే సమయం:"),
        (r"\bContact the hostel office or admissions office\.", "దయచేసి హాస్టల్ ఆఫీసు లేదా అడ్మిషన్స్ ఆఫీసును సంప్రదించండి."),
    ]
    out = s
    changed = False
    for pattern, repl in replacements:
        new_out = re.sub(pattern, repl, out)
        if new_out != out:
            out = new_out
            changed = True

    if changed:
        return out
    return f"అధికారిక సమాచారం ప్రకారం:\n{s}"


def _translate_common_clauses_tenglish(text: str) -> str:
    """Format grounded answer in Tenglish while keeping all dates, fees, and official rules verbatim."""
    s = text.strip()
    if s in _EXACT_TENGLISH_TRANSLATIONS:
        return _EXACT_TENGLISH_TRANSLATIONS[s]
    return f"Mee prashnaku samadhanam:\n{s}"


def format_grounded_answer(question: str, grounded_answer: str, lang: LanguageCode, casual_prefix_fn) -> str:
    """Format a grounded answer in the user's detected language without altering facts."""
    clean = grounded_answer.strip()
    if lang == "te":
        return _translate_common_clauses_te(clean)
    if lang == "tenglish":
        return _translate_common_clauses_tenglish(clean)
    return casual_prefix_fn(question, clean)


def get_fallback_answer(lang: LanguageCode, default_fallback: str) -> str:
    """Return the localized fallback message when no grounded evidence is found."""
    if lang == "te":
        return TELUGU_FALLBACK_ANSWER
    if lang == "tenglish":
        return TENGLISH_FALLBACK_ANSWER
    return default_fallback
