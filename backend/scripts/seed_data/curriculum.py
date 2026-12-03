"""
The academic catalogue of Crimson College of Technology.

Ten bachelor programmes, every semester, every course. Eight are taken from the
syllabus pages the college publishes at https://cct.edu.np and from the Pokhara
University curricula those pages reproduce. CCT is a Pokhara University
affiliate in Devinagar, Butwal-11, Rupandehi, Lumbini Province.

    https://cct.edu.np/bcsit          https://cct.edu.np/b-sc-mlt/
    https://cct.edu.np/bca/           https://cct.edu.np/b-sc-nursing/
    https://cct.edu.np/bba/           https://cct.edu.np/bph/
    https://cct.edu.np/b-pharmacy/    https://cct.edu.np/bns/

On fidelity
-----------
Course **names and codes** are as published. Three things are reconstructed,
and it is worth being explicit about which:

* **BCS and BIT in their entirety.** The college publishes no syllabus for
  either, so both catalogues below are written to the standard PU semester
  shape rather than transcribed. Everything else about them — the department,
  its head, its staff, its students, its timetable — behaves exactly as the
  eight real programmes do.

* **Credit hours.** B.Sc.MLT, BPH, B.Sc.Nursing and BNS publish per-course
  credits, so those are verbatim. BCSIT, BCA and BBA publish only a semester
  total, and B.Pharm only the PU rule that "all theory courses will be of three
  credit hours and all practical and seminars will be of one credit hour" — so
  for those four, credits follow that rule and a semester total may differ by a
  credit or two from the figure printed on the page.

* **Semester placement for the nursing programmes.** B.Sc.Nursing and BNS are
  published year-wise, not semester-wise, because they are taught in yearly
  blocks. Each year is split across its two semesters here, keeping theory and
  its matching practical together, because the rest of this system — timetable,
  attendance register, marks entry — is semester-shaped.

Course codes are stored prefixed with the programme (``BCSIT/CMP 171``). The
published codes collide across programmes — ``MGT 322`` is Organizational
Behavior in BCSIT and Organization Management in BCA — while ``subjects.code``
is globally unique, so the prefix is what lets both exist. The real code stays
legible after it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Final, Sequence, Tuple


# ═════════════════════════════════════════════════════════════════════════════
#  TYPES
# ═════════════════════════════════════════════════════════════════════════════
@dataclass(frozen=True, slots=True)
class Course:
    """One course in one semester of one programme."""

    code: str
    name: str
    credits: int
    # Drives what the seeder generates for it. Only `theory` courses get a
    # weekly timetable slot, a daily attendance register and assignments —
    # which is how the college actually runs: labs are assessed by practical
    # marks and internships are not registered at all.
    kind: str = "theory"      # theory | lab | project | seminar | internship

    @property
    def is_taught(self) -> bool:
        """True when the course meets as a scheduled lecture."""
        return self.kind == "theory"

    @property
    def has_practical(self) -> bool:
        return self.kind == "lab"


@dataclass(frozen=True, slots=True)
class Programme:
    """A degree programme: its identity, its intake and its whole catalogue."""

    code: str          # stored in `department` columns — keep it short
    name: str
    roll_code: str     # used in roll numbers and subject code prefixes
    # Local part of the department's published role addresses:
    # `hod.<mail_slug>@` and `teacher.<mail_slug>@`. It lives here, on the
    # programme, rather than in a lookup table beside the seeder — a table is
    # something you can forget to extend, and forgetting it means a whole
    # department ships with no way to sign in.
    mail_slug: str
    semesters: int
    seats: int         # annual intake published by the college
    faculty: str       # the school it sits under, for grouping in reports
    courses: Dict[int, Tuple[Course, ...]]

    def taught(self, semester: int) -> Tuple[Course, ...]:
        return tuple(c for c in self.courses.get(semester, ()) if c.is_taught)

    def all_courses(self) -> Tuple[Course, ...]:
        return tuple(c for sem in sorted(self.courses) for c in self.courses[sem])


def _t(code: str, name: str, credits: int = 3) -> Course:
    return Course(code, name, credits, "theory")


def _lab(code: str, name: str, credits: int = 1) -> Course:
    return Course(code, name, credits, "lab")


def _prj(code: str, name: str, credits: int = 2) -> Course:
    return Course(code, name, credits, "project")


def _sem(code: str, name: str, credits: int = 1) -> Course:
    return Course(code, name, credits, "seminar")


def _int(code: str, name: str, credits: int = 6) -> Course:
    return Course(code, name, credits, "internship")


# ═════════════════════════════════════════════════════════════════════════════
#  BCSIT — Bachelor of Computer Systems & Information Technology
#  4 years / 8 semesters / 126 credit hours
# ═════════════════════════════════════════════════════════════════════════════
BCSIT = Programme(
    code="BCSIT",
    name="Bachelor of Computer Systems & Information Technology",
    roll_code="BCSIT",
    mail_slug="bcsit",
    semesters=8,
    seats=48,
    faculty="Science & Technology",
    courses={
        1: (
            _t("ENG 111", "English"),
            _t("MTH 113", "Mathematics I"),
            _t("CMP 173", "Internet Technology I"),
            _t("CMP 171", "Fundamentals of Computer Systems"),
            _t("CMP 172", "Programming Language"),
        ),
        2: (
            _t("ENG 112", "Business Communication"),
            _t("MTH 114", "Mathematics II"),
            _t("CMP 174", "Digital Systems"),
            _t("CMP 175", "Object-Oriented Language (Java)"),
            _t("CMP 176", "Data Structure and Algorithm"),
            _prj("PRJ 181", "Project I"),
        ),
        3: (
            _t("STT 220", "Linear Algebra and Probability"),
            _t("CMP 271", "Database Management System"),
            _t("CMP 272", "Object-Oriented Analysis and Design"),
            _t("CMP 273", "Internet Technology II (Programming)"),
            _t("MGT 222", "Principles of Management"),
        ),
        4: (
            _t("CMP 275", "Computer Architecture and Microprocessor"),
            _t("CMP 274", "Numerical Method"),
            _t("CMP 276", "Software Engineering and Project Management"),
            _t("CMP 277", "Data Communication and Networks"),
            _t("FIN 222", "Fundamental of Financial Management"),
            _prj("PRJ 281", "Project II"),
        ),
        5: (
            _t("MKT 351", "Digital Marketing"),
            _t("CMP 381", "Operating Systems"),
            _t("MGT 322", "Organizational Behavior"),
            _t("CMP 471", "Artificial Intelligence"),
        ),
        6: (
            _t("CMP 384", "Computer Graphics"),
            _t("RCH 322", "Research Methods"),
            _t("CMP 382", "Cloud Computing"),
            _t("ECO 322", "Applied Economics"),
        ),
        7: (
            _t("MGT 422", "Strategic Management"),
            _t("MGT 423", "Management of Human Resources"),
            _t("CMP 383", "Digital Economy"),
            _t("CMP 472", "Information System Security"),
            _prj("PRJ 481", "Major Project", 4),
        ),
        8: (
            _t("LAW 422", "Legal Aspect of Business and Technology"),
            _t("MGT 424", "Innovation and Entrepreneurship"),
            _int("INT 494", "Internship"),
        ),
    },
)


# ═════════════════════════════════════════════════════════════════════════════
#  BCA — Bachelor of Computer Applications
#  4 years / 8 semesters of 24 weeks
# ═════════════════════════════════════════════════════════════════════════════
BCA = Programme(
    code="BCA",
    name="Bachelor of Computer Applications",
    roll_code="BCA",
    mail_slug="bca",
    semesters=8,
    seats=48,
    faculty="Science & Technology",
    courses={
        1: (
            _t("ENG 121", "English for IT Professionals"),
            _t("MTH 131", "Mathematics I"),
            _t("ELX 111", "Digital Logic Systems"),
            _t("CMP 117", "Programming Logic & Techniques"),
            _t("CMP 116", "Computer Fundamental and Applications"),
        ),
        2: (
            _t("ENG 122", "Business & Technical Communication"),
            _t("MTH 132", "Mathematics II"),
            _t("ACC 131", "Financial Accounting"),
            _t("CMP 118", "Programming Language in C"),
            _t("ELX 112", "Microprocessor and Computer Architecture"),
            _prj("PRJ 151", "Project I"),
        ),
        3: (
            _t("CMP 215", "Object Oriented Programming using Java"),
            _t("CMP 227", "Data Structure & Algorithms"),
            _t("CMP 221", "System Analysis & Project Management"),
            _t("CMP 380", "Web Technologies I"),
            _t("CMP 230", "Operating Systems"),
        ),
        4: (
            _t("CMP 323", "Software Engineering"),
            _t("MTH 320", "Probability and Statistics"),
            _t("CMP 402", "Web Technologies II"),
            _t("CMP 226", "Database Management System"),
            _t("CMP 242", "Computer Graphics & Multimedia Technology"),
            _prj("PRJ 251", "Project II"),
        ),
        5: (
            _t("MTH 230", "Numerical Methods"),
            _t("CMP 337", "DotNet Technology"),
            _t("CMP 336", "Data Communication and Computer Network"),
            _t("MTH 330", "Mathematical Foundation in Computer Science"),
            _t("RCH 310", "Research Methodology"),
        ),
        6: (
            _t("MGT 322", "Organization Management"),
            _t("CMP 350", "Simulation and Modeling"),
            _t("MIS 330", "Management Information Systems"),
            _t("CMP 355", "Data Science with Python"),
            _t("CMP 361", "Elective I: Internet of Things"),
            _prj("PRJ 351", "Project III"),
        ),
        7: (
            _t("CMP 401", "Cyber Law & Professional Ethics"),
            _t("CMP 404", "Mobile Application Development Technology"),
            _t("ECO 311", "Applied Economics"),
            _t("CMP 405", "Elective II: Machine Learning"),
            _int("INT 461", "Internship"),
        ),
        8: (
            _t("CMP 410", "Cloud Computing"),
            _t("CMP 411", "Digital Economy"),
            _t("CMP 412", "Elective III: Blockchain Technology"),
            _prj("PRJ 451", "Project IV", 4),
        ),
    },
)


# ═════════════════════════════════════════════════════════════════════════════
#  BBA — Bachelor of Business Administration
#  4 years / 8 semesters / 126 credit hours
# ═════════════════════════════════════════════════════════════════════════════
BBA = Programme(
    code="BBA",
    name="Bachelor of Business Administration",
    roll_code="BBA",
    mail_slug="bba",
    semesters=8,
    seats=96,
    faculty="Management",
    courses={
        1: (
            _t("ENG 110", "English"),
            _t("MTH 110", "Basic Mathematics"),
            _t("ICT 110", "IT for Business"),
            _t("BHS 110", "Behavioral Science"),
            _t("MGT 111", "Principles of Management"),
            _lab("PRC 110", "Software Skills Practicum"),
        ),
        2: (
            _t("BUC 201", "Business Communication"),
            _t("MTH 111", "Business Mathematics"),
            _t("ACC 110", "Financial Accounting"),
            _t("MGT 112", "Fundamental of Organizational Behavior"),
            _t("ECO 110", "Introduction to Microeconomics"),
            _lab("PRC 111", "Soft Skills Practicum"),
        ),
        3: (
            _t("ACC 111", "Cost and Management Accounting"),
            _t("STT 110", "Business Statistics"),
            _t("FIN 110", "Essentials of Finance"),
            _t("MKT 110", "Principles of Marketing"),
            _t("ECO 111", "Introduction to Macroeconomics"),
            _lab("PRC 112", "Digital Marketing Practicum"),
        ),
        4: (
            _t("MGT 113", "Business and Society"),
            _t("STT 111", "Data Analysis and Modeling"),
            _t("MGT 114", "Human Resource Management"),
            _t("RCH 110", "Business Research Methods"),
            _t("FIN 111", "Introduction to Financial Management"),
            _lab("PRC 113", "Fintech Practicum"),
        ),
        5: (
            _t("MGT 115", "Entrepreneurship and Innovation"),
            _t("MIS 110", "Information System"),
            _t("MGT 117", "Project Management (Concentration I)"),
            _t("MGT 116", "Fundamentals of Operations Management"),
            _lab("PRC 114", "Academic Writing"),
        ),
        6: (
            _t("MIS 111", "Essentials of e-Business"),
            _t("MGT 118", "International Business"),
            _t("MGT 121", "Service Marketing (Concentration II)"),
            _t("MGT 131", "Elective I: Consumer Behavior"),
            _prj("PRJ 110", "Project Work"),
            _prj("PRJ 111", "Business Development Project"),
        ),
        7: (
            _t("MGT 119", "Strategic Management"),
            _t("LAW 110", "Business Law"),
            _t("MGT 120", "Business Environment"),
            _t("MGT 122", "Supply Chain Management (Concentration III)"),
            _t("MGT 132", "Elective II: Investment Management"),
            _prj("PRJ 112", "Community Engagement Project"),
        ),
        8: (
            _int("INT 110", "Internship"),
        ),
    },
)


# ═════════════════════════════════════════════════════════════════════════════
#  B.Pharm — Bachelor of Pharmacy
#  4 years / 8 semesters / 166 credit hours
#
#  PU publishes this one as a semester total plus the rule that theory is three
#  credits and every practical or seminar is one. CCT's page confirms the shape:
#  six theory courses, three laboratories and a seminar in a full semester.
# ═════════════════════════════════════════════════════════════════════════════
B_PHARM = Programme(
    code="B.Pharm",
    name="Bachelor of Pharmacy",
    roll_code="BPHM",
    mail_slug="bpharm",
    semesters=8,
    seats=40,
    faculty="Health Sciences",
    courses={
        1: (
            _t("PHM 111", "Pharmaceutics I (Fundamentals of Pharmacy)"),
            _t("PHC 111", "Pharmaceutical Chemistry I (Inorganic)"),
            _t("PHC 112", "Pharmaceutical Chemistry II (Physical)"),
            _t("PCG 111", "Pharmacognosy I"),
            _t("MTH 115", "Mathematics"),
            _t("APL 111", "Anatomy and Physiology I"),
            _lab("PHM 191", "Pharmaceutics Laboratory I"),
            _lab("PHC 191", "Pharmaceutical Chemistry Laboratory I"),
            _lab("PCG 191", "Pharmacognosy Laboratory I"),
        ),
        2: (
            _t("PHM 112", "Pharmaceutics II (Unit Operations)"),
            _t("BCM 111", "Biochemistry"),
            _t("APL 112", "Anatomy and Physiology II"),
            _t("PHC 113", "Pharmaceutical Chemistry III (Organic)"),
            _t("MCB 111", "Molecular Cell Biology"),
            _t("STT 115", "Biostatistics and Computer Application"),
            _lab("PHM 192", "Pharmaceutics Laboratory II"),
            _lab("PHC 192", "Pharmaceutical Chemistry Laboratory II"),
            _lab("APL 192", "Anatomy and Physiology Laboratory"),
            _sem("PHS 191", "Pharmaceutical Seminar I"),
        ),
        3: (
            _t("PHM 211", "Pharmaceutics III (Physical Pharmacy)"),
            _t("MBL 211", "Pharmaceutical Microbiology I"),
            _t("PHC 211", "Pharmaceutical Chemistry IV"),
            _t("PCG 211", "Pharmacognosy II"),
            _t("APL 211", "Pathophysiology"),
            _t("IML 211", "Immunology"),
            _lab("PHM 291", "Pharmaceutics Laboratory III"),
            _lab("MBL 291", "Pharmaceutical Microbiology Laboratory I"),
            _lab("PCG 291", "Pharmacognosy Laboratory II"),
            _sem("PHS 291", "Pharmaceutical Seminar II"),
        ),
        4: (
            _t("PHM 212", "Pharmaceutics IV (Dispensing Pharmacy)"),
            _t("PHM 213", "Pharmaceutics V (Dosage Forms)"),
            _t("MBL 212", "Pharmaceutical Microbiology II"),
            _t("PHC 212", "Pharmaceutical Chemistry V"),
            _t("PCG 212", "Pharmacognosy III"),
            _t("PCL 211", "Pharmacology I"),
            _lab("PHM 292", "Pharmaceutics Laboratory IV"),
            _lab("PCL 291", "Pharmacology Laboratory I"),
            _lab("PHC 292", "Pharmaceutical Chemistry Laboratory III"),
            _sem("PHS 292", "Pharmaceutical Seminar III"),
        ),
        5: (
            _t("PHM 311", "Pharmaceutics VI (Biopharmaceutics)"),
            _t("PHM 312", "Pharmaceutics VII (Pharmacokinetics)"),
            _t("PCL 311", "Pharmacology II"),
            _t("PHC 311", "Pharmaceutical Chemistry VI (Analysis)"),
            _t("MDC 311", "Medicinal Chemistry I"),
            _t("PCG 311", "Pharmacognosy IV"),
            _lab("PHM 391", "Pharmaceutics Laboratory V"),
            _lab("PCL 391", "Pharmacology Laboratory II"),
            _lab("MDC 391", "Medicinal Chemistry Laboratory I"),
            _sem("PHS 391", "Pharmaceutical Seminar IV"),
        ),
        6: (
            _t("PHM 313", "Pharmaceutics VIII (Industrial Pharmacy)"),
            _t("PHM 314", "Pharmaceutics IX (Quality Assurance)"),
            _t("PCL 312", "Pharmacology III"),
            _t("PHC 312", "Pharmaceutical Chemistry VII (Instrumentation)"),
            _t("MDC 312", "Medicinal Chemistry II"),
            _t("PCG 312", "Pharmacognosy V (Phytochemistry)"),
            _lab("PHM 392", "Pharmaceutics Laboratory VI"),
            _lab("PHC 392", "Instrumental Analysis Laboratory"),
            _lab("PCG 392", "Pharmacognosy Laboratory III"),
            _sem("PHS 392", "Pharmaceutical Seminar V"),
        ),
        7: (
            _t("PHM 411", "Pharmaceutics X (Hospital and Clinical Pharmacy)"),
            _t("PHM 412", "Pharmaceutics XI (Novel Drug Delivery Systems)"),
            _t("PCL 411", "Clinical Pharmacology and Pharmacotherapeutics"),
            _t("MDC 411", "Medicinal Chemistry III"),
            _t("PCG 411", "Pharmacognosy VI (Herbal Drug Technology)"),
            _t("RCH 411", "Research Methodology"),
            _lab("PHM 491", "Pharmaceutics Laboratory VII"),
            _lab("PCL 491", "Clinical Pharmacy Laboratory"),
            _lab("MDC 491", "Medicinal Chemistry Laboratory II"),
            _sem("PHS 491", "Pharmaceutical Seminar VI"),
        ),
        8: (
            _t("PHM 413", "Social Pharmacy and Pharmaceutical Jurisprudence"),
            _t("PHM 414", "Pharmacoeconomics and Pharmaceutical Management"),
            _t("PHM 415", "Pharmacy Practice"),
            _prj("PRJ 491", "Project Work / Dissertation", 6),
        ),
    },
)


# ═════════════════════════════════════════════════════════════════════════════
#  B.Sc.MLT — Medical Laboratory Technology
#  4 years / 8 semesters / 138 credit hours — credits as published
# ═════════════════════════════════════════════════════════════════════════════
B_SC_MLT = Programme(
    code="B.Sc.MLT",
    name="B.Sc. Medical Laboratory Technology",
    roll_code="BMLT",
    mail_slug="mlt",
    semesters=8,
    seats=20,
    faculty="Health Sciences",
    courses={
        1: (
            _t("MLS 101", "Medical Laboratory Science"),
            _t("MBL 101", "Microbiology I (Fundamentals)"),
            _t("BCM 122", "Biochemistry I (Fundamental)"),
            _t("APL 133", "Anatomy and Physiology I"),
            _t("CHM 171", "General Chemistry"),
            _t("CHM 172", "Analytical Chemistry", 2),
            _lab("MBL 191", "Lab 1 (Microbiology)"),
            _lab("BCM 192", "Lab 2 (Biochemistry)"),
            _lab("CHM 191", "Lab 3 (Analytical Chemistry)"),
        ),
        2: (
            _t("MBL 102", "Microbiology II (Bacteriology I)"),
            _t("BCM 123", "Biochemistry II"),
            _t("APL 134", "Anatomy and Physiology II"),
            _t("PTL 111", "General Pathology"),
            _t("MBL 103", "Microbiology III (Parasitology)"),
            _lab("MBL 192", "Lab 4 (Microbiology)"),
            _lab("BCM 193", "Lab 5 (Biochemistry)"),
            _lab("MBL 193", "Lab 6 (Parasitology)"),
            _lab("APL 192", "Lab 7 (Anatomy and Physiology)"),
            _sem("MLS 191", "Seminar 1"),
        ),
        3: (
            _t("MBL 201", "Microbiology IV (Bacteriology II)"),
            _t("BCM 221", "Biochemistry III"),
            _t("HML 211", "Hematology I"),
            _t("BCM 222", "Biochemistry IV (Systemic)"),
            _t("IML 262", "Immunology"),
            _lab("MBL 291", "Lab 9 (Microbiology)"),
            _lab("BCM 291", "Lab 10 (Biochemistry)"),
            _lab("HML 291", "Lab 11 (Hematology)"),
            _lab("IML 291", "Lab 12 (Immunology)"),
            _sem("MLS 291", "Seminar 2"),
        ),
        4: (
            _t("MBL 202", "Microbiology V (Virology)"),
            _t("BCM 223", "Biochemistry V (Clinical)"),
            _t("HML 212", "Hematology II"),
            _t("PTL 212", "Cytopathology"),
            _t("PTL 213", "Histopathology"),
            _lab("MBL 292", "Lab 13 (Microbiology)"),
            _lab("BCM 292", "Lab 14 (Biochemistry)"),
            _lab("HML 292", "Lab 15 (Hematology)"),
            _lab("PTL 292", "Lab 16 (Cytopathology)"),
            _lab("PTL 293", "Lab 17 (Histopathology)"),
            _sem("MLS 292", "Seminar 3"),
        ),
        5: (
            _t("MBL 301", "Microbiology VI (Mycology)"),
            _t("BCM 321", "Biochemistry VI"),
            _t("HML 321", "Hematology III (Immunohematology)"),
            _t("BCM 322", "Molecular Cell Biology & Biotechnology"),
            _t("MTH 391", "Biostatistics"),
            _lab("MBL 391", "Lab 18 (Microbiology)"),
            _lab("BCM 391", "Lab 19 (Biochemistry)"),
            _lab("HML 391", "Lab 20 (Hematology)"),
            _sem("MLS 391", "Seminar 4"),
        ),
        6: (
            _t("MBL 302", "Microbiology VII (Clinical)"),
            _t("BCM 323", "Biochemistry VII (Diagnostic)"),
            _t("PHL 391", "Clinical Pharmacology and Toxicology"),
            _t("PTL 311", "Forensic and Medical Jurisprudence"),
            _t("PSM 381", "Epidemiology"),
            _lab("MBL 392", "Lab 21 (Microbiology)"),
            _lab("BCM 392", "Lab 22 (Biochemistry)"),
            _lab("HML 392", "Lab 23 (Toxicology)"),
            _sem("MLS 392", "Seminar 5"),
        ),
        7: (
            _t("RES 493", "Clinical Laboratory Research"),
            _t("MLS 491", "Laboratory Management"),
            _prj("RES 494", "Project Work", 6),
            _sem("MLS 492", "Seminar 6"),
        ),
        8: (
            _int("MLS 494", "Internship (Six Months)"),
        ),
    },
)


# ═════════════════════════════════════════════════════════════════════════════
#  B.Sc. Nursing
#  4 years / 239 credit hours — published year-wise, split across semesters
# ═════════════════════════════════════════════════════════════════════════════
B_SC_NURSING = Programme(
    code="B.Sc.Nursing",
    name="B.Sc. Nursing",
    roll_code="BSCN",
    mail_slug="nursing",
    semesters=8,
    seats=40,
    faculty="Health Sciences",
    courses={
        # ── First year ───────────────────────────────────────────────────────
        1: (
            _t("BSN 111", "Anatomy and Physiology (T)", 6),
            _t("BSN 112", "Microbiology & Immunology (T)"),
            _t("BSN 113", "Biochemistry (T)"),
            _t("BSN 114", "Pharmacology (T)"),
            _t("BSN 115", "Pathophysiology (T)"),
            _lab("BSN 151", "Integrated Basic Science (P)", 3),
        ),
        2: (
            _t("BSN 116", "Foundation of Nursing (T)", 9),
            _lab("BSN 156", "Foundation of Nursing (P)", 20),
            _t("BSN 117", "Nutrition & Dietetics (T)"),
            _t("BSN 118", "Community Health Nursing I (T)", 5),
            _lab("BSN 158", "Community Health Nursing I (P)", 4),
        ),
        # ── Second year ──────────────────────────────────────────────────────
        3: (
            _t("BSN 211", "Community Health Nursing II (T)", 6),
            _lab("BSN 251", "Community Health Nursing II (P)", 5),
            _t("BSN 212", "Basic Epidemiology"),
            _t("BSN 217", "Social & Behavioral Science (T)"),
        ),
        4: (
            _t("BSN 213", "Medical Surgical Nursing I (T)", 6),
            _t("BSN 214", "Medical Surgical Nursing II (T)", 6),
            _t("BSN 215", "Geriatric Nursing (T)"),
            _lab("BSN 252", "Medical Surgical & Geriatric Nursing (P)", 22),
            _t("BSN 216", "Nursing Concepts & Theories (T)", 6),
        ),
        # ── Third year ───────────────────────────────────────────────────────
        5: (
            _t("BSN 311", "Midwifery I (T)", 6),
            _t("BSN 312", "Midwifery II (T)", 6),
            _t("BSN 313", "Midwifery III (T)", 6),
            _lab("BSN 351", "Midwifery I, II & III (P)", 20),
        ),
        6: (
            _t("BSN 314", "Pediatric Nursing (T)", 6),
            _lab("BSN 352", "Pediatric Nursing (P)", 7),
            _t("BSN 315", "Mental Health Nursing (T)", 5),
            _lab("BSN 353", "Mental Health Nursing (P)", 4),
            _t("BSN 316", "Gynecological Nursing (T)"),
            _lab("BSN 354", "Gynecological Nursing (P)", 2),
        ),
        # ── Fourth year ──────────────────────────────────────────────────────
        7: (
            _t("BSN 411", "Leadership & Management (T)", 6),
            _lab("BSN 451", "Leadership & Management (P)", 12),
            _t("BSN 412", "Health Economics in Nursing (T)"),
            _t("BSN 416", "Biostatistics (T)"),
        ),
        8: (
            _t("BSN 413", "Education Science (T)", 6),
            _lab("BSN 453", "Education Science (P)", 5),
            _t("BSN 414", "Nursing Research (T)", 6),
            _prj("BSN 415", "Nursing Research (Thesis)", 9),
        ),
    },
)


# ═════════════════════════════════════════════════════════════════════════════
#  BPH — Bachelor of Public Health
#  4 years / 8 semesters — credits as published
# ═════════════════════════════════════════════════════════════════════════════
BPH = Programme(
    code="BPH",
    name="Bachelor of Public Health",
    roll_code="BPH",
    mail_slug="bph",
    semesters=8,
    seats=10,
    faculty="Health Sciences",
    courses={
        1: (
            _t("PHS 111", "Introduction to Public Health I"),
            _t("BHS 111", "Anatomy and Physiology"),
            _lab("PHA 111", "Anatomy and Physiology Lab"),
            _t("BHS 112", "Biochemistry"),
            _lab("PHA 112", "Biochemistry Lab"),
            _t("BHS 113", "Microbiology and Immunology"),
            _lab("PHA 113", "Microbiology and Immunology Lab"),
            _t("PHA 121", "Professional English"),
            _lab("PHA 114", "Professional English Practical"),
        ),
        2: (
            _t("BHS 151", "Environmental Science"),
            _lab("PHA 151", "Environmental Science Lab"),
            _t("BHS 152", "First Aid"),
            _lab("PHA 152", "First Aid Lab"),
            _t("BHS 153", "Nutritional Science"),
            _lab("PHA 153", "Nutritional Science Lab"),
            _t("BHS 154", "Parasitology and Entomology"),
            _lab("PHA 154", "Parasitology and Entomology Lab"),
            _t("BHS 155", "Pharmacy, Pharmacology and Toxicology"),
            _lab("PHA 155", "Pharmacy, Pharmacology and Toxicology Lab"),
        ),
        3: (
            _t("PHS 211", "Communicable Diseases"),
            _t("PHS 212", "Environmental Health"),
            _t("PHS 213", "Non-communicable Diseases"),
            _t("PHS 214", "Public Health Nutrition"),
            _t("PHS 215", "Reproductive Health and Demography"),
            _lab("PHA 211", "Integrated Concurrent Field Practice I", 5),
        ),
        4: (
            _t("PHT 251", "Basic Epidemiology"),
            _t("PHS 251", "Introduction to Public Health II"),
            _t("PHT 252", "Public Health Behavior and Anthropology"),
            _t("PHS 252", "Maternal, Child and Elderly Health"),
            _t("PHS 253", "Occupational Health and Safety"),
            _lab("PHA 251", "Integrated Concurrent Field Practice II", 5),
        ),
        5: (
            _t("PHM 311", "Basic Public Health Management"),
            _t("PHI 311", "Health Promotion and Education"),
            _t("PHT 311", "Epidemiological Methods and Management"),
            _t("PHT 312", "Public Health Sociology and Social Psychology"),
            _t("PHT 313", "Public Health Statistics I"),
            _lab("PHA 311", "Integrated Concurrent Field Practice III", 5),
        ),
        6: (
            _t("PHI 351", "Community Health Diagnosis and Program Implementation"),
            _t("PHM 351", "Health System Management in Nepal I"),
            _t("PHM 352", "Health Finance and Health Economics"),
            _t("PHI 352", "Health Education Communication"),
            _t("PHT 352", "Public Health Statistics II"),
            _lab("PHA 351", "Residential Field Practice", 3),
        ),
        7: (
            _t("PHT 411", "Health Research Methodology"),
            _t("PHM 411", "Human Resource Development and Management"),
            _t("PHM 412", "Health Monitoring and Evaluation"),
            _t("PHM 413", "Health System Management in Nepal II"),
            _lab("PHA 411", "Residential Field Practice (Comprehensive)", 3),
        ),
        8: (
            _t("PHM 451", "Disaster Management"),
            _t("PHI 451", "Public Health Policies, Laws and Acts"),
            _sem("PHA 451", "Journal Club / Health Seminar"),
            _prj("PHT 451", "Public Health Dissertation", 6),
        ),
    },
)


# ═════════════════════════════════════════════════════════════════════════════
#  BNS — Bachelor of Nursing Science (Oncology)
#  3 years / 6 semesters / 174 credit hours — published year-wise
#
#  CCT runs the Oncology specialisation, so the third-year elective block is
#  fixed to Oncology rather than left as the three-way choice PU allows.
# ═════════════════════════════════════════════════════════════════════════════
BNS = Programme(
    code="BNS",
    name="Bachelor of Nursing Science (Oncology)",
    roll_code="BNS",
    mail_slug="bns",
    semesters=6,
    seats=10,
    faculty="Health Sciences",
    courses={
        1: (
            _t("BSC 121", "Basic Sciences I (Theory)", 6),
            _t("BSC 122", "Basic Sciences II (Theory)", 6),
            _t("BSC 123", "Basic Sciences III (Theory)", 6),
            _lab("BSC 151", "Basic Sciences I (Practical)", 6),
            _t("ENG 148", "English"),
        ),
        2: (
            _t("NSC 114", "Nursing Concept & Principles", 6),
            _t("AHN 115", "Adult Health Nursing (Theory)"),
            _lab("AHN 152", "Adult Health Nursing (Practical)", 5),
            _t("CHN 116", "Community Health Nursing (Theory)", 6),
            _lab("CHN 153", "Community Health Nursing (Practical)", 10),
            _t("MSO 147", "Health Sociology and Psychology"),
        ),
        3: (
            _t("GRN 211", "Gerontology Nursing I (Theory)"),
            _lab("GRN 251", "Gerontology Nursing I (Practical)", 5),
            _t("PSY 212", "Psychiatric Nursing I (Theory)"),
            _lab("PSY 252", "Psychiatric Nursing I (Practical)", 5),
            _t("ONC 213", "Oncology Nursing I (Theory)"),
            _lab("ONC 253", "Oncology Nursing I (Practical)", 5),
        ),
        4: (
            _t("OBG 214", "Obstetrical & Gynaecological Nursing (Theory)"),
            _lab("OBG 254", "Obstetrical & Gynaecological Nursing (Practical)", 5),
            _t("PED 215", "Child Health Nursing (Theory)"),
            _lab("PED 255", "Child Health Nursing (Practical)", 5),
            _t("EDS 236", "Educational Science (Theory)", 6),
            _lab("EDS 256", "Educational Science (Practical)", 10),
        ),
        5: (
            _t("ONC 313", "Oncology Nursing II (Theory)", 9),
            _lab("ONC 353", "Oncology Nursing II (Practical)", 15),
        ),
        6: (
            _t("REM 334", "Research and Biostatistics (Theory)", 6),
            _lab("REM 354", "Research and Biostatistics (Practical)", 10),
            _t("LNM 335", "Leadership and Management (Theory)", 8),
            _lab("LNM 355", "Leadership and Management (Practical)", 10),
        ),
    },
)


# ═════════════════════════════════════════════════════════════════════════════
#  BCS — Bachelor of Computer Science
#  4 years / 8 semesters
#
#  Reconstructed, not transcribed. CCT does not publish a BCS syllabus, so this
#  follows the standard Pokhara University semester shape — five or six courses,
#  a project in the even semesters, an internship at the end — with a computer
#  science core: theory of computation, compilers, algorithms, distributed
#  systems. That is the line BCS draws against BCSIT next door, which is the
#  systems-and-IT programme, and against BIT, which is the applied one.
# ═════════════════════════════════════════════════════════════════════════════
BCS = Programme(
    code="BCS",
    name="Bachelor of Computer Science",
    roll_code="BCS",
    mail_slug="bcs",
    semesters=8,
    seats=36,
    faculty="Science & Technology",
    courses={
        1: (
            _t("ENG 101", "English I"),
            _t("MTH 101", "Calculus and Analytical Geometry"),
            _t("CSC 101", "Introduction to Computer Science"),
            _t("CSC 102", "Structured Programming in C"),
            _t("PHY 101", "Physics for Computing"),
        ),
        2: (
            _t("ENG 102", "Technical Writing"),
            _t("MTH 102", "Discrete Mathematics"),
            _t("CSC 103", "Object-Oriented Programming in C++"),
            _t("CSC 104", "Digital Logic Design"),
            _t("STT 101", "Probability and Statistics"),
            _prj("PRJ 101", "Project I"),
        ),
        3: (
            _t("MTH 201", "Linear Algebra"),
            _t("CSC 201", "Data Structures and Algorithms"),
            _t("CSC 202", "Computer Organization and Architecture"),
            _t("CSC 203", "Database Systems"),
            _t("CSC 204", "Web Programming"),
        ),
        4: (
            _t("MTH 202", "Numerical Analysis"),
            _t("CSC 205", "Operating Systems"),
            _t("CSC 206", "Theory of Computation"),
            _t("CSC 207", "Computer Networks"),
            _t("CSC 208", "Java Programming"),
            _prj("PRJ 201", "Project II"),
        ),
        5: (
            _t("CSC 301", "Design and Analysis of Algorithms"),
            _t("CSC 302", "Software Engineering"),
            _t("CSC 303", "Artificial Intelligence"),
            _t("CSC 304", "Compiler Design"),
            _t("MGT 301", "Principles of Management"),
        ),
        6: (
            _t("CSC 305", "Machine Learning"),
            _t("CSC 306", "Computer Graphics"),
            _t("CSC 307", "Distributed Systems"),
            _t("CSC 308", "Cryptography and Network Security"),
            _t("RCH 301", "Research Methodology"),
            _prj("PRJ 301", "Project III"),
        ),
        7: (
            _t("CSC 401", "Big Data Analytics"),
            _t("CSC 402", "Parallel and Cloud Computing"),
            _t("CSC 403", "Elective I: Natural Language Processing"),
            _t("ECO 401", "Applied Economics"),
            _prj("PRJ 401", "Major Project", 4),
        ),
        8: (
            _t("CSC 404", "Elective II: Deep Learning"),
            _t("CSC 405", "Professional Ethics and Cyber Law"),
            _int("INT 401", "Internship"),
        ),
    },
)


# ═════════════════════════════════════════════════════════════════════════════
#  BIT — Bachelor of Information Technology
#  4 years / 8 semesters
#
#  Reconstructed on the same basis as BCS, following the shape Nepali BIT
#  programmes share: the applied, deployment-facing side of computing —
#  networks and administration, enterprise systems, e-governance — rather than
#  the theory core BCS carries.
# ═════════════════════════════════════════════════════════════════════════════
BIT = Programme(
    code="BIT",
    name="Bachelor of Information Technology",
    roll_code="BIT",
    mail_slug="bit",
    semesters=8,
    seats=36,
    faculty="Science & Technology",
    courses={
        1: (
            _t("ENG 141", "Communication English"),
            _t("MTH 141", "Mathematics I"),
            _t("ITC 101", "Introduction to Information Technology"),
            _t("ITC 102", "Programming in C"),
            _t("ACC 141", "Financial Accounting"),
        ),
        2: (
            _t("ENG 142", "Professional Communication"),
            _t("MTH 142", "Mathematics II"),
            _t("ITC 103", "Object-Oriented Programming"),
            _t("ITC 104", "Computer Hardware and Maintenance"),
            _t("ITC 105", "Data Structures"),
            _prj("PRJ 141", "Project I"),
        ),
        3: (
            _t("ITC 201", "Database Management Systems"),
            _t("ITC 202", "System Analysis and Design"),
            _t("ITC 203", "Web Technology I"),
            _t("ITC 204", "Operating Systems"),
            _t("STT 241", "Statistics for Information Technology"),
        ),
        4: (
            _t("ITC 205", "Computer Networks"),
            _t("ITC 206", "Web Technology II"),
            _t("ITC 207", "Software Engineering"),
            _t("ITC 208", "Java Programming"),
            _t("MGT 241", "Organizational Behaviour"),
            _prj("PRJ 241", "Project II"),
        ),
        5: (
            _t("ITC 301", "Network Administration"),
            _t("ITC 302", "Mobile Application Development"),
            _t("ITC 303", "Information Security"),
            _t("MIS 341", "Management Information Systems"),
            _t("RCH 341", "Research Methods"),
        ),
        6: (
            _t("ITC 304", "Cloud Computing"),
            _t("ITC 305", "Data Warehousing and Mining"),
            _t("ITC 306", "E-Governance and E-Commerce"),
            _t("ITC 307", "Elective I: Internet of Things"),
            _prj("PRJ 341", "Project III"),
        ),
        7: (
            _t("ITC 401", "IT Project Management"),
            _t("ITC 402", "Enterprise Resource Planning"),
            _t("ITC 403", "Elective II: DevOps and Automation"),
            _t("LAW 441", "Cyber Law and IT Policy"),
            _prj("PRJ 441", "Major Project", 4),
        ),
        8: (
            _t("ITC 404", "Digital Transformation"),
            _t("ITC 405", "IT Entrepreneurship"),
            _int("INT 441", "Internship"),
        ),
    },
)


# ═════════════════════════════════════════════════════════════════════════════
#  THE CATALOGUE
# ═════════════════════════════════════════════════════════════════════════════
PROGRAMMES: Final[Sequence[Programme]] = (
    BCSIT, BCA, BCS, BIT, BBA, B_PHARM, B_SC_MLT, B_SC_NURSING, BPH, BNS,
)

BY_CODE: Final[Dict[str, Programme]] = {p.code: p for p in PROGRAMMES}

# The value stored in every `department` column, in display order.
DEPARTMENT_CODES: Final[Tuple[str, ...]] = tuple(p.code for p in PROGRAMMES)

COLLEGE_NAME: Final[str] = "Crimson College of Technology"
COLLEGE_SHORT: Final[str] = "CCT"
UNIVERSITY: Final[str] = "Pokhara University"
MAIL_DOMAIN: Final[str] = "crimson.edu.np"


def total_courses() -> int:
    return sum(len(p.all_courses()) for p in PROGRAMMES)


def total_seats() -> int:
    """Every seat in every running semester — the size of the student body."""
    return sum(p.seats * p.semesters for p in PROGRAMMES)


def validate_catalogue() -> None:
    """
    Fail loudly, here, on anything the database would reject much later.

    ``subjects.code`` is globally unique, so a course code repeated inside a
    programme surfaces thousands of rows into a seed as an ``IntegrityError``
    naming a constraint, with nothing to say which course was wrong. The same
    goes for two programmes sharing a ``code`` — silently merging two
    departments — or a ``mail_slug``, which would collide on the head of
    department's address and take out one of the two logins.

    Called by the seeder before it writes anything.
    """
    problems: list[str] = []

    for field in ("code", "roll_code", "mail_slug"):
        seen: Dict[str, str] = {}
        for programme in PROGRAMMES:
            value = getattr(programme, field)
            if value in seen:
                problems.append(
                    f"{field} {value!r} is used by both {seen[value]} and {programme.name}"
                )
            seen[value] = programme.name

    for programme in PROGRAMMES:
        codes: Dict[str, str] = {}
        for semester in sorted(programme.courses):
            for course in programme.courses[semester]:
                if course.code in codes:
                    problems.append(
                        f"{programme.code}: course code {course.code!r} appears twice "
                        f"({codes[course.code]} and semester {semester} {course.name})"
                    )
                codes[course.code] = f"semester {semester} {course.name}"
        missing = [s for s in range(1, programme.semesters + 1) if not programme.courses.get(s)]
        if missing:
            problems.append(f"{programme.code}: no courses for semester(s) {missing}")
        untaught = [
            s for s in range(1, programme.semesters + 1)
            if programme.courses.get(s) and not programme.taught(s)
        ]
        # A semester of nothing but internship or project work is legitimate —
        # the final semester of BBA and B.Sc.MLT is exactly that — so this is
        # not an error, only something the catalogue should state on purpose.
        del untaught

    if problems:
        raise ValueError(
            "The catalogue is inconsistent:\n  " + "\n  ".join(problems)
        )


def subject_code(programme: Programme, course: Course) -> str:
    """
    Globally unique subject code.

    The published codes are only unique *within* a programme — BCSIT and BCA
    both use ``MGT 322`` for different courses — while ``subjects.code`` is
    unique across the table, so the programme has to be part of it.
    """
    return f"{programme.roll_code}/{course.code}"
