"""Generate 5 sample circular PDFs for Raghu Engineering College."""
import pymupdf
from pathlib import Path

OUT = Path(r"C:\Users\heman\.gemini\antigravity\scratch\college-faq-bot\campus_query\circulars")
OUT.mkdir(exist_ok=True)

HEADER = "RAGHU ENGINEERING COLLEGE (AUTONOMOUS)\nKakinada - 533438, Andhra Pradesh\n"
FOOTER = "\n\nPrincipal\nRaghu Engineering College (Autonomous)"


def make_pdf(name, lines):
    doc = pymupdf.open()
    page = doc.new_page()
    y = 60
    for i, line in enumerate(lines):
        if y > 780:
            page = doc.new_page()
            y = 60
        page.insert_text((55, y), line, fontsize=10.5)
        y += 16
    doc.save(str(OUT / name))
    doc.close()
    print("saved", name)


# ---------- 1. Semester exam timetable ----------
make_pdf("Circular1_Semester1_Exam_Timetable.pdf", [
    HEADER,
    "CIRCULAR NO: REC/EXAM/2026/021",
    "DATE: December 10, 2026",
    "",
    "SUBJECT: EVEN SEMESTER EXAMINATION TIMETABLE - B.Tech I & II Year (R22/R23)",
    "",
    "Theory examinations are scheduled as follows. Each paper is 3 hours,",
    "maximum marks 70 (internal assessment 30 marks carried separately).",
    "",
    "DATE        DAY      SUBJECT CODE  SUBJECT NAME                    TIME",
    "----------- -------- ------------- ------------------------------- ----------------",
    "Dec 18,26   Thu      EC201         Engineering Mathematics-II        09:30 AM - 12:30 PM",
    "Dec 20,26   Sat      EC202         Engineering Physics               09:30 AM - 12:30 PM",
    "Dec 22,26   Mon      EC203         Programming in C                 09:30 AM - 12:30 PM",
    "Dec 24,26   Wed      EC204         Engineering Graphics             02:00 PM - 05:00 PM",
    "Dec 26,26   Fri      EC205         Applied Physics Lab (Practical)   09:30 AM - 01:30 PM",
    "Dec 29,26   Mon      EC206         Workshop Practice (Practical)     02:00 PM - 05:00 PM",
    "Dec 31,26   Wed      EC207         Communication Skills              09:30 AM - 12:30 PM",
    "Jan 02,27   Fri      EC208         Environmental Science             09:30 AM - 12:30 PM",
    "Jan 04,27   Sun      EC209         Engineering Chemistry             02:00 PM - 05:00 PM",
    "",
    "NOTE: Practical examinations carry 50 marks (internal 20). Students must",
    "carry hall ticket, college ID card and drawing instruments where applicable.",
    "Revaluation window: January 10-20, 2027 at Rs.500 per subject.",
    FOOTER,
])

# ---------- 2. Exam timing & reporting schedule ----------
make_pdf("Circular2_Exam_Timing_Schedule.pdf", [
    HEADER,
    "CIRCULAR NO: REC/EXAM/2026/022",
    "DATE: December 12, 2026",
    "",
    "SUBJECT: EXAMINATION DAY TIMINGS, REPORTING SCHEDULE AND INSTRUCTIONS",
    "",
    "1. EXAMINATION SESSIONS",
    "   Forenoon session : 09:30 AM to 12:30 PM (report by 08:45 AM)",
    "   Afternoon session: 02:00 PM to 05:00 PM (report by 01:15 PM)",
    "   Practical session : 09:30 AM to 01:30 PM (report by 08:45 AM)",
    "",
    "2. GATE AND SEATING",
    "   - Examination gates open 45 minutes before each session.",
    "   - Students must be seated 15 minutes before the exam begins.",
    "   - Late entry is permitted only up to 15 minutes after the start.",
    "   - Students arriving later than 15 minutes will not be allowed to write.",
    "",
    "3. ITEMS ALLOWED / NOT ALLOWED",
    "   Allowed  : Hall ticket, college ID card, blue/black ballpoint pens.",
    "   Not allowed: Mobile phones, smart watches, calculators (unless",
    "               permitted for the subject), bags inside the hall.",
    "",
    "4. WRITING THE EXAM",
    "   - Write your roll number clearly on every answer booklet.",
    "   - Read the question paper fully before attempting.",
    "   - 15 minutes are provided for reading the question paper.",
    "",
    "For queries contact: Exam Branch, Room No. 204, Academic Block,",
    "Phone: 0884-2345678, Email: exam@raghuenggcollege.com",
    FOOTER,
])

# ---------- 3. Sitting plan by roll numbers ----------
make_pdf("Circular3_Exam_Sitting_Plan_RollNumbers.pdf", [
    HEADER,
    "CIRCULAR NO: REC/EXAM/2026/023",
    "DATE: December 14, 2026",
    "",
    "SUBJECT: EXAMINATION SITTING PLAN - ROOM AND SEAT ALLOCATION BY ROLL NUMBER",
    "",
    "Candidates must report to the room allotted as per their roll number",
    "range below. Each room has 60 seats arranged in 6 rows x 10 columns.",
    "",
    "BLOCK A (Main Exam Block - Ground Floor)",
    "Room    Roll Number Range            Department        Capacity",
    "------  ---------------------------  ----------------  --------",
    "A-101   21A1C001 - 21A1C060          CSE - I Sem       60",
    "A-102   21A1C061 - 21A1C120          CSE - I Sem       60",
    "A-103   21A2C001 - 21A2C060          CSE - II Sem      60",
    "A-104   21A2C061 - 21A2C120          CSE - II Sem      60",
    "A-105   21E1C001 - 21E1C060          ECE - I Sem       60",
    "A-106   21E1C061 - 21E1C120          ECE - I Sem       60",
    "A-107   21E2C001 - 21E2C060          ECE - II Sem      60",
    "",
    "BLOCK B (Academic Block - First Floor)",
    "Room    Roll Number Range            Department        Capacity",
    "------  ---------------------------  ----------------  --------",
    "B-201   21M1C001 - 21M1C060          Mechanical - I    60",
    "B-202   21M1C061 - 21M1C120          Mechanical - I    60",
    "B-203   21M2C001 - 21M2C060          Mechanical - II   60",
    "B-204   21C1C001 - 21C1C060          Civil - I Sem     60",
    "B-205   21C1C061 - 21C1C120          Civil - I Sem     60",
    "B-206   21IT1C001 - 21IT1C060        IT - I Sem        60",
    "",
    "BLOCK C (Annexure Block)",
    "Room    Roll Number Range            Department        Capacity",
    "------  ---------------------------  ----------------  --------",
    "C-301   22A1C001 - 22A1C060          CSE - III Sem     60",
    "C-302   22A1C061 - 22A1C120          CSE - III Sem     60",
    "C-303   22E1C001 - 22E1C060          ECE - III Sem     60",
    "C-304   22M1C001 - 22M1C060          Mechanical - III  60",
    "C-305   22C1C001 - 22C1C060          Civil - III Sem   60",
    "",
    "Seat numbers are displayed on each desk. Candidates must verify their",
    "roll number range and occupy only the allotted seat. Any discrepancy",
    "must be reported to the invigilator before the exam begins.",
    FOOTER,
])

# ---------- 4. Internal assessment schedule ----------
make_pdf("Circular4_Internal_Assessment_Schedule.pdf", [
    HEADER,
    "CIRCULAR NO: REC/ACA/2026/031",
    "DATE: December 15, 2026",
    "",
    "SUBJECT: INTERNAL ASSESSMENT (CIA) SCHEDULE - EVEN SEMESTER 2025-26",
    "",
    "Each course carries 30 marks of internal assessment distributed as:",
    "  Test 1 (10 marks), Test 2 (10 marks), Assignment/Viva (10 marks).",
    "Minimum 40% aggregate in internal assessment is compulsory to appear",
    "for the end-semester theory examination.",
    "",
    "COURSE CODE  COURSE NAME                  TEST 1 DATE   TEST 2 DATE   VIVA WINDOW",
    "----------- ----------------------------- ------------ ------------ ----------------",
    "EC201       Engineering Mathematics-II    Dec 03, 26   Dec 10, 26   Dec 15-19, 26",
    "EC202       Engineering Physics           Dec 04, 26   Dec 11, 26   Dec 16-20, 26",
    "EC203       Programming in C             Dec 05, 26   Dec 12, 26   Dec 17-21, 26",
    "EC204       Engineering Graphics         Dec 06, 26   Dec 13, 26   Dec 18-22, 26",
    "EC205       Applied Physics Lab          Dec 07, 26   Dec 14, 26   Dec 19-23, 26",
    "EC206       Workshop Practice            Dec 08, 26   Dec 15, 26   Dec 20-24, 26",
    "EC207       Communication Skills          Dec 09, 26   Dec 16, 26   Dec 21-25, 26",
    "EC208       Environmental Science         Dec 10, 26   Dec 17, 26   Dec 22-26, 26",
    "EC209       Engineering Chemistry         Dec 11, 26   Dec 18, 26   Dec 23-27, 26",
    "",
    "Test papers will be of 30 minutes duration, 10 questions, 1 mark each.",
    "Internal marks will be published on the student portal by December 28, 2026.",
    FOOTER,
])

# ---------- 5. Exam centers & invigilation roster ----------
make_pdf("Circular5_Exam_Centers_Invigilation.pdf", [
    HEADER,
    "CIRCULAR NO: REC/EXAM/2026/024",
    "DATE: December 16, 2026",
    "",
    "SUBJECT: EXAMINATION CENTRES AND INVIGILATION DUTY ROSTER",
    "",
    "All theory papers will be conducted at the following centres. External",
    "centres are reserved for backlog and private candidates.",
    "",
    "CENTRE CODE  CENTRE NAME                     ADDRESS",
    "----------- ------------------------------- --------------------------------",
    "R1          Raghu Main Campus                Bheemunipatnam, Kakinada-533438",
    "R2          Raghu City Campus                Kakinada-533001",
    "E1          AVN College (External)           Narsipatnam, Visakhapatnam",
    "E2          SRR College (External)           Anaparthy, Visakhapatnam",
    "E3          Gayatri Vidya Parishad (Ext.)    Rushikonda, Visakhapatnam",
    "",
    "INVIGILATION DUTY ALLOCATION (Day 1 - Dec 18, 2026)",
    "Session    Block/Room Range              Invigilator             Dept.",
    "---------  ---------------------------  ----------------------- ---------",
    "Forenoon   A-101 to A-104                Dr. S. Lakshmi           CSE",
    "Forenoon   A-105 to A-107                Mr. K. Rama Rao          ECE",
    "Forenoon   B-201 to B-203                Mrs. P. Sailaja          Mechanical",
    "Forenoon   B-204 to B-206                Mr. D. Venkat Rao        Civil",
    "Afternoon  C-301 to C-305                Dr. M. Anitha            CSE",
    "",
    "Invigilators must report 30 minutes before the session, verify candidate",
    "hall tickets against the roll register, and submit the signed attendance",
    "sheet to the Chief Superintendent immediately after the session.",
    "",
    "For centre-related queries contact: Controller of Examinations,",
    "Office of the Principal, Phone: 0884-2345679",
    FOOTER,
])

print("Done. Files in", OUT)
