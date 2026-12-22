"""
Self-test for the AI engine — generates a sample circular PDF in memory,
indexes it, then runs English / Telugu / Tenglish / fallback queries.

Run from repo root:   python ai_engine/selftest.py
"""

import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pymupdf  # noqa: E402
from ai_engine import pdf_processor, search  # noqa: E402


def make_pdf_bytes() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), "Official Fee Circular 2026-27 No. AC/104", fontsize=14)
    y = 110
    paras = [
        "The last date to pay even-semester tuition fees without any late fine "
        "is January 15, 2027. Payments can be made online through the student "
        "fee portal or at the Accounts Counter, Block A Ground Floor, between "
        "9:30 AM and 4:00 PM.",
        "A late fine of Rs.100 per day applies for the first 7 days after the "
        "deadline. From day 8 to day 15, a flat fine of Rs.1,500 is charged.",
        "Semester examination fee must be paid by January 25, 2027. Hall "
        "tickets are released on the student portal 10 days before the first exam.",
        "Hostel gates close at 8:00 PM on weekdays. Mess breakfast is served "
        "7:30 to 9:00 AM, lunch 12:30 to 2:30 PM and dinner 7:30 to 9:00 PM.",
    ]
    for para in paras:
        words, line = para.split(), ""
        for w in words:
            if len(line) + len(w) + 1 > 95:
                page.insert_text((72, y), line, fontsize=11)
                y += 18
                line = w
            else:
                line = f"{line} {w}".strip()
        page.insert_text((72, y), line, fontsize=11)
        y += 30
    data = doc.tobytes()
    doc.close()
    return data


CASES = [
    ("When is the last date to pay semester tuition fees?", True),
    ("What is the late fee penalty after the deadline?", True),
    ("examination fee payment last date?", True),
    ("hostel mess dinner timing?", True),
    ("ఫీజు చివరి తేదీ ఎప్పుడు?", True),
    ("పరీక్ష ఫీజు చెల్లింపు తేదీ?", True),
    ("హాస్టల్ మేస్ డిన్నర్ సమయం?", True),
    ("fee last date eppudu?", True),
    ("hostel curfew time entha?", True),
    ("Who won yesterday cricket match?", False),
    ("What is the weather today?", False),
]


def main() -> None:
    pdf_bytes = make_pdf_bytes()
    print("PDF bytes:", len(pdf_bytes))

    pages = pdf_processor.extract_pages(pdf_bytes)
    chunks = pdf_processor.chunk_pages(pages)
    print(f"pages={len(pages)} chunks={len(chunks)}")
    assert chunks, "chunking produced nothing"

    info = search.index_pdf(pdf_bytes, "Fee_Circular_2026.pdf")
    print("indexed:", info)

    passed = failed = 0
    for query, expect_match in CASES:
        res = search.query(query, top_k=3)
        ok = res["matched"] == expect_match
        if res["matched"]:
            src = res["sources"][0]
            verdict = f'{src["document"]} p{src["page"]} score={res["hits"][0]["score"]}'
        else:
            verdict = "fallback"
        passed += ok
        failed += not ok
        print(f"[{'PASS' if ok else 'FAIL'}] {query[:55]!r:60} -> {verdict}")

    print(f"\n{passed} passed, {failed} failed")
    print("health:", search.health())
    sys.exit(0 if failed == 0 else 1)


if __name__ == "__main__":
    main()
