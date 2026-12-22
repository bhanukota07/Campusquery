import json
import urllib.request

qs = [
    "when was the physics lab exam",
    "When is the Engineering Mathematics exam?",
    "What time does the forenoon session start?",
    "Which room is allotted for roll numbers 21A1C001 to 21A1C060?",
    "What is the internal assessment weightage?",
    "Where is the E2 exam centre located?",
    "Who is the invigilator for Block A?",
    "What is the college PIN code?",
]
for q in qs:
    req = urllib.request.Request(
        "http://localhost:8000/api/v1/chat",
        data=json.dumps({"question": q, "top_k": 3}).encode(),
        headers={"Content-Type": "application/json"},
    )
    r = json.load(urllib.request.urlopen(req, timeout=180))
    src = r["sources"][0] if r["sources"] else {}
    print("---", q)
    print("   grounded:", r["grounded"], "| src:", src.get("filename"), "p" + str(src.get("page_number")), "| score:", src.get("score"))
    print("   ", r["answer"][:200].replace("\n", " "))
