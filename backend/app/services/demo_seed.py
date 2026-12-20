"""
Generates REAL fictional case documents on disk (2 PDFs, 2 DOCX, 2 TXT, 1 CSV, 1 JSON)
for Case UT-2026-014 ("University Laptop Theft – Case UT-2026-014") plus a second
small case ("Office Equipment Audit – Case OA-2026-003") for isolation testing.
Also seeds demo user accounts for all 4 roles.
"""
import csv
import datetime
import json
from pathlib import Path
from sqlalchemy.orm import Session

from ..auth import hash_password
from ..config import settings
from ..models import Case, CaseMember, Chunk, Document, DocumentPage, User
from .chunker import chunk_pages
from .extractor import compute_sha256, detect_file_type, extract_document
from .vector_store import upsert_chunks


DEMO_USERS = [
    ("admin@forensicquery.sim", "Capt. Aria Sterling (Admin)", "Admin@123", "admin"),
    ("lead@forensicquery.sim", "Elena Vance (Lead Investigator)", "Lead@123", "lead"),
    ("investigator@forensicquery.sim", "Det. Marcus Cole (Investigator)", "Inv@123", "investigator"),
    ("reviewer@forensicquery.sim", "Judge Priya Sen (Reviewer)", "Rev@123", "reviewer"),
]


def _write_pdf(path: Path, title: str, subtitle: str, pages_paragraphs: list[list[str]]) -> None:
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, PageBreak

    doc = SimpleDocTemplate(
        str(path),
        pagesize=letter,
        leftMargin=54,
        rightMargin=54,
        topMargin=54,
        bottomMargin=54,
    )
    styles = getSampleStyleSheet()
    banner_style = ParagraphStyle(
        "Banner",
        parent=styles["Normal"],
        fontSize=8,
        textColor=colors.HexColor("#b45309"),
        spaceAfter=10,
    )
    title_style = ParagraphStyle(
        "DocTitle",
        parent=styles["Title"],
        fontSize=16,
        spaceAfter=4,
    )
    sub_style = ParagraphStyle(
        "DocSub",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#475569"),
        spaceAfter=14,
    )
    body_style = ParagraphStyle(
        "Body",
        parent=styles["Normal"],
        fontSize=10.5,
        leading=15,
        spaceAfter=10,
    )

    story = []
    for p_idx, paragraphs in enumerate(pages_paragraphs):
        story.append(Paragraph(settings.FICTIONAL_BANNER, banner_style))
        if p_idx == 0:
            story.append(Paragraph(title, title_style))
            story.append(Paragraph(subtitle, sub_style))
        for para in paragraphs:
            story.append(Paragraph(para.replace("\n", "<br/>"), body_style))
        if p_idx < len(pages_paragraphs) - 1:
            story.append(PageBreak())
        else:
            story.append(Spacer(1, 18))
            story.append(Paragraph(f"End of Record — Page {len(pages_paragraphs)} of {len(pages_paragraphs)}", sub_style))

    doc.build(story)


def _write_docx(path: Path, title: str, metadata_lines: list[str], paragraphs: list[str]) -> None:
    from docx import Document as DocxDoc

    d = DocxDoc()
    p_banner = d.add_paragraph(settings.FICTIONAL_BANNER)
    p_banner.runs[0].bold = True
    d.add_heading(title, level=1)
    for meta in metadata_lines:
        p = d.add_paragraph(meta)
        p.runs[0].italic = True
    d.add_paragraph("")
    for para in paragraphs:
        d.add_paragraph(para)
    d.save(str(path))


def generate_demo_files() -> dict[str, list[tuple[Path, str]]]:
    """Generate actual binary & text files on disk under DEMO_FILES_DIR."""
    base = settings.DEMO_FILES_DIR
    ut_dir = base / "UT-2026-014"
    oa_dir = base / "OA-2026-003"
    ut_dir.mkdir(parents=True, exist_ok=True)
    oa_dir.mkdir(parents=True, exist_ok=True)

    # 1. PDF 1: Incident Report (2 pages)
    inc_pdf = ut_dir / "UT014_Incident_Report.pdf"
    _write_pdf(
        inc_pdf,
        "CAMPUS SECURITY INCIDENT REPORT — UT-2026-014",
        "Filing Officer: Officer Maya Rao (Badge STF-1042) | Date: 2026-03-14 | Location: Westbrook Library Room 204",
        [
            [
                "<b>1. Incident Summary</b>",
                "On 2026-03-14 at 7:45 PM (19:45), undergraduate student Arjun Nair (University ID: STU-88412, "
                "email: arjun.nair@westbrook.edu.sim) reported the theft of his personal/registered MeridianBook Pro 14 "
                "silver laptop (campus asset tag EDU-4419-SIM) from Library Room 204 on the 2nd floor East Wing.",
                "Officer Maya Rao arrived at Library Room 204 at 7:52 PM (19:52) following the desk alert. "
                "The study room door latch and electronic reader appeared fully operational with zero signs of forced entry, "
                "pry marks, or broken hardware.",
                "<b>2. Victim Statement Summary</b>",
                "Arjun Nair stated he arrived at Library Room 204 at approximately 5:10 PM (17:10) and placed the silver "
                "MeridianBook Pro 14 laptop on Study Table 7 next to his charger and notebook. At 5:58 PM (17:58), he left "
                "the library to buy dinner across campus, assuming his study partner Rohan Verma would watch the table.",
                "When Arjun Nair returned at 7:40 PM (19:40), his notebook remained on Study Table 7, while both the "
                "silver MeridianBook Pro 14 laptop and the black USB-C power adapter were missing.",
            ],
            [
                "<b>3. Property Details &amp; Initial Checks</b>",
                "Asset Tag: EDU-4419-SIM | Model: MeridianBook Pro 14 | Color: Silver | Owner: Arjun Nair (Computer Science).",
                "Campus Security confirmed the student's notebook, water bottle, and textbook were left undisturbed on "
                "Table 7. No other laptops in Library Room 204 were reported missing on 2026-03-14.",
                "<b>4. Immediate Actions Taken</b>",
                "Security requested the electronic keycard access log for doors LIB-204, LIB-NORTH-STAIR, LIB-SOUTH-ELEV, "
                "and LIB-MAIN-ENTRY covering 2026-03-14 from 17:00 to 20:30. Three witnesses present near the 2nd floor "
                "East Wing agreed to submit written statements.",
                "Report Status: OPEN — Referred to Lead Investigator Elena Vance (fictional). All names, IDs, and tags "
                "in this document are entirely fictional for hackathon simulation purposes.",
            ],
        ],
    )

    # 2. PDF 2: Witness Statement C (Meera Krishnan) — 6:40 PM, dark green jacket, North Stairwell
    wit_c_pdf = ut_dir / "UT014_Witness_Statement_C_Meera.pdf"
    _write_pdf(
        wit_c_pdf,
        "WITNESS STATEMENT — MEERA KRISHNAN",
        "Case: UT-2026-014 | Role: Library Desk Volunteer | Recorded: 2026-03-14 at 8:30 PM",
        [
            [
                "I, Meera Krishnan (fictional volunteer ID VOL-219), was organizing returned journals at the 2nd Floor "
                "circulation cart facing the corridor outside Library Room 204 on 2026-03-14.",
                "At approximately <b>6:40 PM</b> (18:40), I saw a tall individual walk briskly out of Library Room 204 "
                "carrying a black messenger bag tightly against their chest. They were wearing a <b>dark green hooded "
                "jacket</b> with the hood pulled halfway up.",
                "The person glanced down the hallway, did not stop at the desk, and exited quickly through the "
                "<b>North Stairwell</b> door (LIB-NORTH-STAIR). I checked the wall clock right after the door swung shut "
                "because I was due for my break at 6:45 PM, so I am confident the time was <b>6:40 PM</b>.",
                "I did not see the person's face clearly and could not read any badge attached to their jacket. "
                "Earlier around 6:30 PM I noticed Rohan Verma leave Room 204 alone wearing a blue plaid shirt.",
            ]
        ],
    )

    # 3. DOCX 1: Witness Statement A (Rohan Verma) — supports 6:40 PM & dark green jacket & North Stairwell
    wit_a_docx = ut_dir / "UT014_Witness_Statement_A_Rohan.docx"
    _write_docx(
        wit_a_docx,
        "WITNESS STATEMENT — ROHAN VERMA",
        [
            "Case: UT-2026-014 | Date Recorded: 2026-03-14 | Fictional Witness ID: STU-71204",
            "Location: Library Room 204, Study Table 3",
        ],
        [
            "I am Rohan Verma (fictional), a third-year student who shares study hours in Library Room 204 with Arjun Nair.",
            "On 2026-03-14, Arjun stepped out for dinner just before 6:00 PM. His silver MeridianBook Pro 14 laptop "
            "remained open and plugged in at Study Table 7.",
            "At 6:30 PM I packed my backpack to attend a short robotics club check-in downstairs. Before I stepped out, "
            "Arjun's silver laptop was still resting safely on Table 7.",
            "As I reached the water fountain near the North Stairwell around 6:40 PM, I passed an individual hurrying "
            "away from Room 204 wearing a dark green hooded jacket and carrying a heavy black bag. They pushed through "
            "the North Stairwell exit door.",
            "I returned to Room 204 at 7:50 PM and saw Officer Maya Rao speaking with Arjun. Only then did I realize "
            "the laptop had been taken. I do not know Dev Kapoor well, though I heard Arjun mention cancelling a study "
            "session with him earlier that afternoon.",
        ],
    )

    # 4. DOCX 2: Witness Statement B (Priya Menon) — DELIBERATE CONTRADICTION (7:25 PM, red windbreaker, South Elevator)
    wit_b_docx = ut_dir / "UT014_Witness_Statement_B_Priya.docx"
    _write_docx(
        wit_b_docx,
        "WITNESS STATEMENT — PRIYA MENON",
        [
            "Case: UT-2026-014 | Date Recorded: 2026-03-15 | Fictional Witness ID: STU-66018",
            "Location: 2nd Floor East Corridor outside Room 204",
        ],
        [
            "I am Priya Menon (fictional), a graduate teaching assistant. On 2026-03-14 I left Seminar Room 210 to "
            "catch the elevator back to the ground floor.",
            "At precisely 7:25 PM (19:25) — I know the exact time because my phone alarm for the evening shuttle "
            "chimed while I walked past — I saw someone rush out of Library Room 204 clutching a slim laptop sleeve "
            "under their arm.",
            "That individual was wearing a bright red windbreaker jacket with white stripes along the sleeves and "
            "walked rapidly toward the South Elevator (LIB-SOUTH-ELEV), pressing the call button repeatedly before "
            "entering the elevator going down.",
            "I am completely certain the exit happened at 7:25 PM and NOT earlier in the 6:40 PM hour, and I am "
            "positive the jacket was bright red, not dark green. I did not see anyone else in the hallway at that time.",
        ],
    )

    # 5. TXT 1: Email Records (with suspicious email from Dev Kapoor)
    emails_txt = ut_dir / "UT014_Email_Records.txt"
    emails_txt.write_text(
        """CASE UT-2026-014 — EXPORTED EMAIL RECORDS (FICTIONAL SIMULATION)
Collected: 2026-03-15 | Custodian: Westbrook IT Mail Archive (Fictional)
========================================================================

MESSAGE 1
Date: 2026-03-14 14:05:00
From: arjun.nair@westbrook.edu.sim
To: dev.kapoor@westbrook.edu.sim
Subject: Cancelling tonight's study session
Hi Dev, sorry to cancel last minute. I need to finish my capstone slides alone in Library Room 204 from 5 PM onward.
Let's meet Tuesday instead. — Arjun

MESSAGE 2
Date: 2026-03-14 16:42:00
From: helpdesk@westbrook.edu.sim
To: dev.kapoor@westbrook.edu.sim
Subject: Temporary Loaner Keycard TEMP-904 Issued
Your temporary access card TEMP-904 has been activated for Westbrook Library 2nd Floor rooms from 17:00 to 20:00
on 2026-03-14 while your primary badge is being replaced. Please return it to the front desk tomorrow.

MESSAGE 3 [FLAGGED SUSPICIOUS]
Date: 2026-03-14 18:18:00
From: dev.kapoor@westbrook.edu.sim
To: quickflip.buyer@maildrop.sim
Subject: Re: Spare MeridianBook tonight
Keep this off campus chat. The silver MeridianBook in Room 204 should be unattended around 6:35 while the owner
grabs food. Leave the North side latch unclipped and meet by the loading bay if you want a quick cash pickup.
If anything slips, I will swing back around 7:20 to grab the charger too. Delete this thread after reading.

MESSAGE 4
Date: 2026-03-14 20:02:00
From: arjun.nair@westbrook.edu.sim
To: security@westbrook.edu.sim
Subject: Follow-up on Incident UT-2026-014
Thank you Officer Rao for taking my report. I confirmed my backpack still has my mouse, so only the MeridianBook
Pro 14 (asset tag EDU-4419-SIM) and its USB-C power adapter were taken from Table 7.
""",
        encoding="utf-8",
    )

    # 6. TXT 2: Investigator Notes (open questions; intentionally omits CCTV/serial/fingerprints!)
    notes_txt = ut_dir / "UT014_Investigator_Notes.txt"
    notes_txt.write_text(
        """INVESTIGATOR CASE NOTES — CASE UT-2026-014
Lead Investigator: Elena Vance (Fictional) | Updated: 2026-03-15
========================================================================

KEY OBSERVATIONS SO FAR:
- Arjun Nair left Room 204 at 17:58 (5:58 PM) and returned at 19:40 (7:40 PM).
- Witness Meera Krishnan and Witness Rohan Verma both place an individual leaving Room 204 around 6:40 PM
  wearing a dark green hooded jacket and heading to the North Stairwell.
- Witness Priya Menon contradicts BOTH the time and clothing/direction: she reports 7:25 PM, bright red
  windbreaker, and South Elevator.
- Access card log shows TEMP-904 entered LIB-204 at 18:37:05 and exited LIB-NORTH-STAIR at 18:42:19, while
  STU-77209 (Dev Kapoor) badged into LIB-SOUTH-ELEV at 19:22:08 and LIB-204 at 19:24:31.
- Hypothesis (unverified): two separate trips occurred — first taking the laptop around 6:37–6:42 PM using
  loaner card TEMP-904, and a second trip around 7:22–7:25 PM matching the flagged email about returning for
  the charger.

OPEN QUESTIONS:
1. Why did IT issue temporary card TEMP-904 to dev.kapoor@westbrook.edu.sim at 16:42 when STU-77209 was still active?
2. Who owns external address quickflip.buyer@maildrop.sim?
3. Did an accomplice wear the dark green hooded jacket while Dev wore the bright red windbreaker?
4. Can IT locate the final Wi-Fi disconnection point after 18:39:11 for asset EDU-4419-SIM?
5. Interview Dev Kapoor formally regarding Message 3 from 2026-03-14 18:18:00.
""",
        encoding="utf-8",
    )

    # 7. CSV: Security / Access-Card Log
    access_csv = ut_dir / "UT014_Access_Card_Log.csv"
    rows = [
        ["timestamp", "card_id", "person_name", "door_id", "direction", "status"],
        ["2026-03-14 17:02:11", "STU-71204", "Rohan Verma", "LIB-MAIN-ENTRY", "IN", "GRANTED"],
        ["2026-03-14 17:05:44", "STU-71204", "Rohan Verma", "LIB-204", "IN", "GRANTED"],
        ["2026-03-14 17:08:30", "STU-88412", "Arjun Nair", "LIB-MAIN-ENTRY", "IN", "GRANTED"],
        ["2026-03-14 17:10:12", "STU-88412", "Arjun Nair", "LIB-204", "IN", "GRANTED"],
        ["2026-03-14 17:20:03", "STU-66018", "Priya Menon", "LIB-SOUTH-ELEV", "IN", "GRANTED"],
        ["2026-03-14 17:35:19", "VOL-219", "Meera Krishnan", "LIB-MAIN-ENTRY", "IN", "GRANTED"],
        ["2026-03-14 17:44:50", "STU-55910", "Nisha Patel", "LIB-204", "IN", "GRANTED"],
        ["2026-03-14 17:58:40", "STU-88412", "Arjun Nair", "LIB-MAIN-ENTRY", "OUT", "GRANTED"],
        ["2026-03-14 18:04:15", "STU-55910", "Nisha Patel", "LIB-204", "OUT", "GRANTED"],
        ["2026-03-14 18:30:22", "STU-71204", "Rohan Verma", "LIB-204", "OUT", "GRANTED"],
        ["2026-03-14 18:34:10", "TEMP-904", "Temporary Loaner (Dev Kapoor)", "LIB-MAIN-ENTRY", "IN", "GRANTED"],
        ["2026-03-14 18:37:05", "TEMP-904", "Temporary Loaner (Dev Kapoor)", "LIB-204", "IN", "GRANTED"],
        ["2026-03-14 18:42:19", "TEMP-904", "Temporary Loaner (Dev Kapoor)", "LIB-NORTH-STAIR", "OUT", "GRANTED"],
        ["2026-03-14 18:45:01", "VOL-219", "Meera Krishnan", "LIB-SOUTH-ELEV", "OUT", "GRANTED"],
        ["2026-03-14 19:01:14", "STU-44108", "Kabir Joshi", "LIB-204", "IN", "DENIED_CAPACITY_TEST"],
        ["2026-03-14 19:18:52", "STU-77209", "Dev Kapoor", "LIB-MAIN-ENTRY", "IN", "GRANTED"],
        ["2026-03-14 19:22:08", "STU-77209", "Dev Kapoor", "LIB-SOUTH-ELEV", "IN", "GRANTED"],
        ["2026-03-14 19:24:31", "STU-77209", "Dev Kapoor", "LIB-204", "IN", "GRANTED"],
        ["2026-03-14 19:25:44", "STU-77209", "Dev Kapoor", "LIB-SOUTH-ELEV", "OUT", "GRANTED"],
        ["2026-03-14 19:40:09", "STU-88412", "Arjun Nair", "LIB-204", "IN", "GRANTED"],
        ["2026-03-14 19:50:12", "STU-71204", "Rohan Verma", "LIB-204", "IN", "GRANTED"],
        ["2026-03-14 19:52:00", "STF-1042", "Officer Maya Rao", "LIB-204", "IN", "GRANTED"],
    ]
    with open(access_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerows(rows)

    # 8. JSON: Registered Device Inventory Record (NO serial number!)
    device_json = ut_dir / "UT014_Device_Inventory.json"
    device_data = {
        "case_reference": "UT-2026-014",
        "asset_registration": {
            "asset_tag": "EDU-4419-SIM",
            "model": "MeridianBook Pro 14",
            "color": "Silver",
            "owner_name": "Arjun Nair",
            "owner_id": "STU-88412",
            "department": "Computer Science",
            "registered_date": "2025-09-02",
        },
        "network_activity": {
            "last_access_point": "LIB-2F-AP4",
            "last_seen_timestamp": "2026-03-14 18:39:11",
            "zone": "Westbrook Library 2nd Floor East",
            "mac_prefix": "AA:BB:CC:SIM",
            "connection_note": "Signal dropped 2 minutes after TEMP-904 entered Room 204",
        },
    }
    device_json.write_text(json.dumps(device_data, indent=2), encoding="utf-8")

    # Case 2: Isolation Demo Case ("Office Equipment Audit – Case OA-2026-003")
    oa_txt = oa_dir / "OA003_Audit_Summary.txt"
    oa_txt.write_text(
        """OFFICE EQUIPMENT AUDIT REPORT — CASE OA-2026-003 (FICTIONAL SIMULATION)
Auditor: Thomas Blake (Inventory Clerk, EMP-3012)
Location: Harborview Annex, Floor 5 Supply Cage
Audit Date: 2026-02-20
Reference Codeword: COBALT-LEDGER-77
========================================================================

FINDINGS:
During the quarterly inventory audit at Harborview Annex Floor 5 on 2026-02-20, three (3) Zebra DS2208 barcode
scanners and one (1) Dell UltraSharp 27-inch monitor (asset tag HVA-MON-992) were marked unaccounted for.
Two scanners were later located in Shipping Dock B on 2026-02-22; one scanner and the monitor remain missing.
Signed by Thomas Blake. No connection exists to Westbrook Library or laptop thefts.
""",
        encoding="utf-8",
    )

    oa_csv = oa_dir / "OA003_Shipment_Log.csv"
    with open(oa_csv, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerows([
            ["date", "item_code", "description", "location", "custodian", "status"],
            ["2026-02-18", "HVA-SCN-101", "Zebra DS2208 Scanner", "Harborview Annex F5", "Thomas Blake", "MISSING"],
            ["2026-02-19", "HVA-MON-992", "Dell UltraSharp 27 Monitor", "Harborview Annex F5", "Elena Ortiz", "MISSING"],
            ["2026-02-22", "HVA-SCN-102", "Zebra DS2208 Scanner", "Shipping Dock B", "Marcus Bell", "RECOVERED"],
        ])

    return {
        "UT-2026-014": [
            (inc_pdf, "report"),
            (wit_c_pdf, "statement"),
            (wit_a_docx, "statement"),
            (wit_b_docx, "statement"),
            (emails_txt, "email"),
            (notes_txt, "notes"),
            (access_csv, "log"),
            (device_json, "other"),
        ],
        "OA-2026-003": [
            (oa_txt, "report"),
            (oa_csv, "log"),
        ],
    }


def _ingest_seed_file(db: Session, case: Case, file_path: Path, category: str, uploader_id: str) -> Document:
    existing = (
        db.query(Document)
        .filter(Document.case_id == case.id, Document.original_name == file_path.name)
        .all()
    )
    for ex in existing:
        if ex.status == "ready":
            return ex
    # Remove any prior failed/partial rows for idempotent retry
    for ex in existing:
        db.delete(ex)
    if existing:
        db.commit()

    # Copy file into case upload storage
    dest_dir = settings.UPLOAD_DIR / case.id
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / file_path.name
    dest_path.write_bytes(file_path.read_bytes())

    sha256 = compute_sha256(dest_path)
    file_type = detect_file_type(file_path.name)
    doc = Document(
        case_id=case.id,
        filename=file_path.name,
        original_name=file_path.name,
        file_type=file_type,
        category=category,
        file_path=str(dest_path),
        file_size=dest_path.stat().st_size,
        sha256=sha256,
        status="extracting",
        uploaded_by=uploader_id,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    try:
        pages = extract_document(dest_path, file_type)
        doc.page_count = len(pages)
        doc.status = "chunking"
        db.commit()

        for p in pages:
            db.add(
                DocumentPage(
                    document_id=doc.id,
                    case_id=case.id,
                    page_number=p.page_number,
                    page_label=p.page_label,
                    text=p.text,
                )
            )
        db.commit()

        chunk_records = chunk_pages(
            pages=pages,
            case_id=case.id,
            document_id=doc.id,
            document_name=doc.original_name,
            category=category,
        )
        doc.status = "embedding"
        db.commit()

        for c in chunk_records:
            db.add(
                Chunk(
                    id=c.id,
                    case_id=c.case_id,
                    document_id=c.document_id,
                    document_name=c.document_name,
                    page_number=c.page_number,
                    page_label=c.page_label,
                    char_start=c.char_start,
                    char_end=c.char_end,
                    text=c.text,
                    detected_date=c.detected_date,
                    detected_time=c.detected_time,
                    category=c.category,
                )
            )
        db.commit()

        upsert_chunks(chunk_records)
        doc.chunk_count = len(chunk_records)
        doc.status = "ready"
        doc.error_message = None
        db.commit()
    except Exception as exc:
        doc.status = "failed"
        doc.error_message = str(exc)
        db.commit()

    return doc


def seed_demo_users(db: Session) -> dict[str, User]:
    """Ensure all 4 fictional demo role users exist."""
    users_by_role: dict[str, User] = {}
    for email, full_name, password, role in DEMO_USERS:
        user = db.query(User).filter(User.email == email).first()
        if not user:
            user = User(
                email=email,
                full_name=full_name,
                password_hash=hash_password(password),
                role=role,
                preferred_language="en-US",
            )
            db.add(user)
            db.commit()
            db.refresh(user)
        users_by_role[role] = user
    return users_by_role


def seed_demo_cases(db: Session, owner_user: User | None = None, assign_all_demo_users: bool = True) -> dict:
    """Create both fictional demo cases with REAL generated files and indexed chunks."""
    users_by_role = seed_demo_users(db)
    lead = owner_user or users_by_role["lead"]
    files_map = generate_demo_files()

    # Case 1: UT-2026-014
    case1 = db.query(Case).filter(Case.case_number == "UT-2026-014").first()
    if not case1:
        case1 = Case(
            case_number="UT-2026-014",
            title="University Laptop Theft – Case UT-2026-014",
            description=(
                "Fictional simulation investigating the reported theft of a silver MeridianBook Pro 14 laptop "
                "(asset EDU-4419-SIM) from Westbrook Library Room 204 on 2026-03-14. Contains deliberate witness "
                "contradictions (time, clothing, exit direction) and missing-evidence topics for abstention testing."
            ),
            status="open",
            owner_id=lead.id,
            is_demo=True,
        )
        db.add(case1)
        db.commit()
        db.refresh(case1)

    # Case 2: OA-2026-003 (isolation demo)
    case2 = db.query(Case).filter(Case.case_number == "OA-2026-003").first()
    if not case2:
        case2 = Case(
            case_number="OA-2026-003",
            title="Office Equipment Audit – Case OA-2026-003",
            description=(
                "Secondary fictional case for Harborview Annex Floor 5 inventory discrepancy (barcode scanners "
                "and monitor). Used to verify strict case-level RAG isolation against UT-2026-014."
            ),
            status="in_review",
            owner_id=lead.id,
            is_demo=True,
        )
        db.add(case2)
        db.commit()
        db.refresh(case2)

    if assign_all_demo_users:
        for c in (case1, case2):
            for role_key in ("investigator", "reviewer"):
                u = users_by_role.get(role_key)
                if u and not db.query(CaseMember).filter(
                    CaseMember.case_id == c.id, CaseMember.user_id == u.id
                ).first():
                    db.add(CaseMember(case_id=c.id, user_id=u.id, assigned_role=role_key))
            if owner_user and owner_user.id != lead.id and not db.query(CaseMember).filter(
                CaseMember.case_id == c.id, CaseMember.user_id == owner_user.id
            ).first():
                db.add(CaseMember(case_id=c.id, user_id=owner_user.id, assigned_role=owner_user.role))
        db.commit()

    ingested_counts = {"UT-2026-014": 0, "OA-2026-003": 0}
    for fpath, cat in files_map["UT-2026-014"]:
        doc = _ingest_seed_file(db, case1, fpath, cat, lead.id)
        if doc.status == "ready":
            ingested_counts["UT-2026-014"] += 1

    for fpath, cat in files_map["OA-2026-003"]:
        doc = _ingest_seed_file(db, case2, fpath, cat, lead.id)
        if doc.status == "ready":
            ingested_counts["OA-2026-003"] += 1

    return {
        "primary_case_id": case1.id,
        "secondary_case_id": case2.id,
        "ingested_docs": ingested_counts,
        "seeded_at": datetime.datetime.utcnow().isoformat(),
    }
