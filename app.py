import os
import re
import csv
import io
import json
import uuid
import shutil
import logging
import zipfile

from pathlib import Path
from datetime import datetime, timedelta
from collections import Counter
from xml.sax.saxutils import escape

from flask import (
    Flask,
    render_template,
    request,
    jsonify,
    send_file
)

from werkzeug.utils import secure_filename


# ============================================================
# 1. APPLICATION CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent

UPLOAD_FOLDER = BASE_DIR / "uploads"
DATA_FOLDER = BASE_DIR / "data"
ARCHIVE_FOLDER = BASE_DIR / "archive"
REPORT_FOLDER = BASE_DIR / "reports"

CHUNKS_FILE = DATA_FOLDER / "chunks.json"
ANALYSIS_FILE = DATA_FOLDER / "analysis.json"
HISTORY_FILE = DATA_FOLDER / "upload_history.json"
SESSION_FILE = DATA_FOLDER / "active_session.json"
ACTIVITY_FILE = DATA_FOLDER / "activity_log.json"

MAX_FILES = 10
MAX_FILE_SIZE = 500 * 1024 * 1024

CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150

ALLOWED_EXTENSIONS = {
    "pdf",
    "docx",
    "txt",
    "md",
    "csv",
    "xlsx",
    "pptx"
}

for folder in [
    UPLOAD_FOLDER,
    DATA_FOLDER,
    ARCHIVE_FOLDER,
    REPORT_FOLDER
]:
    folder.mkdir(parents=True, exist_ok=True)


app = Flask(__name__)

app.config["UPLOAD_FOLDER"] = str(UPLOAD_FOLDER)
app.config["MAX_CONTENT_LENGTH"] = MAX_FILE_SIZE

app.secret_key = os.environ.get(
    "FLASK_SECRET_KEY",
    "project-risk-advisor-local-secret"
)

logging.basicConfig(level=logging.INFO)

logger = logging.getLogger(__name__)


# ============================================================
# 2. OPTIONAL LIBRARIES
# ============================================================

try:
    from pypdf import PdfReader
    PDF_AVAILABLE = True
except ImportError:
    PDF_AVAILABLE = False


try:
    from docx import Document
    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False


try:
    from openpyxl import load_workbook, Workbook
    EXCEL_AVAILABLE = True
except ImportError:
    EXCEL_AVAILABLE = False


try:
    from pptx import Presentation
    PPTX_AVAILABLE = True
except ImportError:
    PPTX_AVAILABLE = False


try:
    from reportlab.lib.pagesizes import A4
    from reportlab.platypus import (
        SimpleDocTemplate,
        Paragraph,
        Spacer,
        Table,
        TableStyle
    )
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet

    PDF_REPORT_AVAILABLE = True

except ImportError:
    PDF_REPORT_AVAILABLE = False


# ============================================================
# 3. DEFAULT DATA
# ============================================================

def default_analysis():

    return {
        "analysis_available": False,
        "analysis_status": "Not Analyzed",
        "project_name": "No Project Uploaded",
        "health_score": None,
        "health_status": "No Analysis Available",

        "scope_completeness": 0,

        "goals": [],
        "requirements": [],
        "milestones": [],
        "deliverables": [],

        "in_scope": [],
        "out_of_scope": [],

        "responsibilities": [],
        "dates_found": [],

        "risks": [],
        "risk_register": [],

        "blockers": [],
        "action_items": [],

        "user_stories": [],

        "progress": 0,
        "forecast": {},

        "risk_summary": {
            "high": 0,
            "medium": 0,
            "low": 0
        },

        "created_at": None,
        "last_updated": None
    }


# ============================================================
# 4. JSON HELPERS
# ============================================================

def save_json(path, data):

    path = Path(path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    temp_path = path.with_suffix(
        path.suffix + ".tmp"
    )

    with open(
        temp_path,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            data,
            file,
            indent=4,
            ensure_ascii=False,
            default=str
        )

    temp_path.replace(path)


def load_json(path, default=None):

    if default is None:
        default = {}

    try:

        if not Path(path).exists():
            return default

        with open(
            path,
            "r",
            encoding="utf-8"
        ) as file:

            return json.load(file)

    except Exception as error:

        logger.error(
            "JSON loading error: %s",
            error
        )

        return default


def get_analysis():

    data = load_json(
        ANALYSIS_FILE,
        default_analysis()
    )

    if not isinstance(data, dict):
        return default_analysis()

    return data


def get_chunks():

    chunks = load_json(
        CHUNKS_FILE,
        []
    )

    return chunks if isinstance(chunks, list) else []


def save_analysis(data):

    data["last_updated"] = datetime.now().isoformat()

    save_json(
        ANALYSIS_FILE,
        data
    )


# ============================================================
# 5. ACTIVITY LOG
# ============================================================

def log_activity(action, details=""):

    activities = load_json(
        ACTIVITY_FILE,
        []
    )

    if not isinstance(activities, list):
        activities = []

    activities.insert(
        0,
        {
            "id": str(uuid.uuid4()),
            "action": action,
            "details": details,
            "timestamp": datetime.now().isoformat()
        }
    )

    activities = activities[:200]

    save_json(
        ACTIVITY_FILE,
        activities
    )


# ============================================================
# 6. SESSION MANAGEMENT
# ============================================================

def create_session():

    return {
        "session_id": str(uuid.uuid4()),
        "created_at": datetime.now().isoformat(),
        "document_count": 0,
        "status": "Active"
    }


def archive_previous_session():
    """
    ARCHIVING DISABLED.

    Previous session files will not be archived.
    Old uploaded documents will be permanently deleted
    when a new session starts.
    """
    return None


def start_new_session():

    # Archive disabled
    archive_previous_session()

    # Permanently delete old uploaded files
    for file in UPLOAD_FOLDER.iterdir():

        if file.is_file():
            file.unlink()

        elif file.is_dir():
            shutil.rmtree(file)

    # Clear old chunks
    save_json(
        CHUNKS_FILE,
        []
    )

    # Reset previous analysis
    save_json(
        ANALYSIS_FILE,
        default_analysis()
    )

    # Clear old activity
    save_json(
        ACTIVITY_FILE,
        []
    )

    # Create fresh session
    session = create_session()

    save_json(
        SESSION_FILE,
        session
    )

    log_activity(
        "New Session",
        "New project session started. Previous files permanently deleted."
    )

    return session

# ============================================================
# 7. TEXT PROCESSING
# ============================================================

def clean_text(text):

    if not text:
        return ""

    text = str(text)

    text = text.replace(
        "\x00",
        " "
    )

    text = re.sub(
        r"\s+",
        " ",
        text
    )

    return text.strip()


def extract_sentences(text):

    text = clean_text(text)

    if not text:
        return []

    sentences = re.split(
        r"(?<=[.!?])\s+",
        text
    )

    return [
        sentence.strip()
        for sentence in sentences
        if len(sentence.strip()) > 10
    ]


def unique_items(items, limit=100):

    result = []
    seen = set()

    for item in items:

        item = clean_text(item)

        if not item:
            continue

        key = item.lower()

        if key not in seen:

            seen.add(key)
            result.append(item)

        if len(result) >= limit:
            break

    return result


def keyword_matches(text, keywords):

    text = text.lower()

    return any(
        keyword.lower() in text
        for keyword in keywords
    )


# ============================================================
# 8. DOCUMENT EXTRACTION
# ============================================================

def extract_pdf(file_path):

    if not PDF_AVAILABLE:
        raise RuntimeError("pypdf is not installed.")

    reader = PdfReader(str(file_path))

    pages = []

    for page in reader.pages:

        page_text = page.extract_text() or ""

        if page_text:
            pages.append(page_text)

    return "\n".join(pages)


def extract_docx(file_path):

    if not DOCX_AVAILABLE:
        raise RuntimeError("python-docx is not installed.")

    document = Document(str(file_path))

    paragraphs = [
        paragraph.text
        for paragraph in document.paragraphs
    ]

    for table in document.tables:

        for row in table.rows:

            paragraphs.append(
                " | ".join(
                    cell.text
                    for cell in row.cells
                )
            )

    return "\n".join(paragraphs)


def extract_txt(file_path):

    try:

        return Path(file_path).read_text(
            encoding="utf-8"
        )

    except UnicodeDecodeError:

        return Path(file_path).read_text(
            encoding="latin-1"
        )


def extract_csv(file_path):

    rows = []

    with open(
        file_path,
        "r",
        encoding="utf-8-sig",
        errors="replace"
    ) as file:

        reader = csv.reader(file)

        for row in reader:

            rows.append(
                " | ".join(row)
            )

    return "\n".join(rows)


def extract_xlsx(file_path):

    if not EXCEL_AVAILABLE:
        raise RuntimeError("openpyxl is not installed.")

    workbook = load_workbook(
        file_path,
        read_only=True,
        data_only=True
    )

    output = []

    for sheet in workbook.worksheets:

        output.append(
            "Sheet: " + sheet.title
        )

        for row in sheet.iter_rows(
            values_only=True
        ):

            values = [
                str(value)
                for value in row
                if value is not None
            ]

            if values:
                output.append(
                    " | ".join(values)
                )

    workbook.close()

    return "\n".join(output)


def extract_pptx(file_path):

    if not PPTX_AVAILABLE:
        raise RuntimeError("python-pptx is not installed.")

    presentation = Presentation(
        str(file_path)
    )

    output = []

    for slide_number, slide in enumerate(
        presentation.slides,
        start=1
    ):

        output.append(
            f"Slide {slide_number}"
        )

        for shape in slide.shapes:

            if hasattr(shape, "text"):

                if shape.text.strip():
                    output.append(shape.text)

    return "\n".join(output)


def extract_document_text(file_path):

    extension = Path(file_path).suffix.lower()

    if extension == ".pdf":
        return extract_pdf(file_path)

    if extension == ".docx":
        return extract_docx(file_path)

    if extension in [".txt", ".md"]:
        return extract_txt(file_path)

    if extension == ".csv":
        return extract_csv(file_path)

    if extension == ".xlsx":
        return extract_xlsx(file_path)

    if extension == ".pptx":
        return extract_pptx(file_path)

    raise ValueError(
        "Unsupported document format."
    )


# ============================================================
# 9. DOCUMENT CHUNKING
# ============================================================

def create_chunks(text, filename):

    text = clean_text(text)

    chunks = []

    if not text:
        return chunks

    start = 0

    while start < len(text):

        end = start + CHUNK_SIZE

        chunk_text = text[start:end]

        if chunk_text.strip():

            chunks.append({
                "id": str(uuid.uuid4()),
                "filename": filename,
                "content": chunk_text,
                "created_at": datetime.now().isoformat()
            })

        start = end - CHUNK_OVERLAP

        if start < 0:
            start = 0

        if end >= len(text):
            break

    return chunks


# ============================================================
# 10. PROJECT NAME EXTRACTION
# ============================================================

def extract_project_name(text, filenames=None):

    sentences = extract_sentences(text)

    patterns = [
        r"project\s+name\s*[:\-]\s*(.+)",
        r"project\s+title\s*[:\-]\s*(.+)",
        r"title\s*[:\-]\s*(.+)",
        r"project\s*[:\-]\s*(.+)",
        r"system\s+name\s*[:\-]\s*(.+)"
    ]

    for sentence in sentences:

        for pattern in patterns:

            match = re.search(
                pattern,
                sentence,
                re.IGNORECASE
            )

            if match:

                name = match.group(1).strip()

                if name:
                    return name[:150]

    if filenames:

        filename = Path(
            str(filenames[0])
        ).stem

        filename = filename.replace("_", " ")
        filename = filename.replace("-", " ")

        if filename.strip():
            return filename[:150]

    return "Enterprise Project"


# ============================================================
# 11. PROJECT GOALS
# ============================================================

def extract_goals(text):

    keywords = [
        "objective",
        "goal",
        "aim",
        "purpose",
        "intention",
        "to develop",
        "to implement",
        "to create",
        "to improve"
    ]

    results = []

    for sentence in extract_sentences(text):

        if keyword_matches(
            sentence,
            keywords
        ):

            results.append(sentence)

    return unique_items(results, 50)


# ============================================================
# 12. REQUIREMENTS EXTRACTION
# ============================================================

def extract_requirements(text):

    keywords = [
        "requirement",
        "shall",
        "must",
        "should",
        "functionality",
        "feature",
        "system should",
        "system must",
        "user should",
        "user can"
    ]

    results = []

    for sentence in extract_sentences(text):

        if keyword_matches(
            sentence,
            keywords
        ):

            results.append(sentence)

    return unique_items(results, 100)


# ============================================================
# 13. MILESTONES EXTRACTION
# ============================================================

def extract_milestones(text):

    keywords = [
        "milestone",
        "phase",
        "stage",
        "sprint",
        "release",
        "deployment",
        "testing phase",
        "development phase"
    ]

    results = []

    for sentence in extract_sentences(text):

        if keyword_matches(
            sentence,
            keywords
        ):

            results.append(sentence)

    return unique_items(results, 50)


# ============================================================
# 14. DELIVERABLES EXTRACTION
# ============================================================

def extract_deliverables(text):

    keywords = [
        "deliverable",
        "documentation",
        "report",
        "dashboard",
        "application",
        "prototype",
        "module",
        "software",
        "system",
        "user manual",
        "test report",
        "deployment package"
    ]

    results = []

    for sentence in extract_sentences(text):

        if keyword_matches(
            sentence,
            keywords
        ):

            results.append(sentence)

    return unique_items(results, 100)


# ============================================================
# 15. IN-SCOPE EXTRACTION
# ============================================================

def extract_in_scope(text):

    keywords = [
        "in scope",
        "within scope",
        "included",
        "will include",
        "project includes",
        "covered by the project",
        "scope includes"
    ]

    results = []

    for sentence in extract_sentences(text):

        if keyword_matches(
            sentence,
            keywords
        ):

            results.append(sentence)

    return unique_items(results, 100)


# ============================================================
# 16. OUT-OF-SCOPE EXTRACTION
# ============================================================

def extract_out_of_scope(text):

    keywords = [
        "out of scope",
        "excluded",
        "not included",
        "will not include",
        "not covered",
        "outside the scope",
        "not part of this project"
    ]

    results = []

    for sentence in extract_sentences(text):

        if keyword_matches(
            sentence,
            keywords
        ):

            results.append(sentence)

    return unique_items(results, 100)


# ============================================================
# 17. RESPONSIBILITIES EXTRACTION
# ============================================================

def extract_responsibilities(text):

    keywords = [
        "responsible for",
        "responsibility",
        "project manager",
        "team lead",
        "developer",
        "tester",
        "administrator",
        "stakeholder",
        "owner",
        "assigned to"
    ]

    results = []

    for sentence in extract_sentences(text):

        if keyword_matches(
            sentence,
            keywords
        ):

            results.append(sentence)

    return unique_items(results, 50)


# ============================================================
# 18. PROJECT DATE EXTRACTION
# ============================================================

def extract_project_dates(text):

    date_pattern = (
        r"\b(?:"
        r"\d{1,2}[/-]\d{1,2}[/-]\d{2,4}"
        r"|"
        r"\d{4}-\d{2}-\d{2}"
        r")\b"
    )

    dates = re.findall(
        date_pattern,
        text
    )

    return unique_items(dates, 20)


# ============================================================
# 19. SCOPE ANALYSIS
# ============================================================

def analyze_project_scope(text, filenames=None):

    goals = extract_goals(text)

    requirements = extract_requirements(text)

    milestones = extract_milestones(text)

    deliverables = extract_deliverables(text)

    in_scope = extract_in_scope(text)

    out_of_scope = extract_out_of_scope(text)

    responsibilities = extract_responsibilities(text)

    dates_found = extract_project_dates(text)

    project_name = extract_project_name(
        text,
        filenames
    )

    fields = [
        goals,
        requirements,
        milestones,
        deliverables,
        in_scope,
        out_of_scope
    ]

    completeness = int(
        sum(bool(field) for field in fields)
        / len(fields)
        * 100
    )

    return {
        "project_name": project_name,

        "goals": goals,
        "requirements": requirements,
        "milestones": milestones,
        "deliverables": deliverables,

        "in_scope": in_scope,
        "out_of_scope": out_of_scope,

        "responsibilities": responsibilities,
        "dates_found": dates_found,

        "scope_completeness": completeness
    }


# ============================================================
# 20. RISK DETECTION
# ============================================================

RISK_KEYWORDS = {

    "High": [
        "critical",
        "severe",
        "failure",
        "security breach",
        "data loss",
        "project cancellation",
        "major delay",
        "budget overrun",
        "system outage",
        "unavailable"
    ],

    "Medium": [
        "delay",
        "dependency",
        "resource shortage",
        "integration issue",
        "performance issue",
        "testing issue",
        "unclear requirement",
        "technical issue"
    ],

    "Low": [
        "minor issue",
        "documentation gap",
        "small change",
        "improvement",
        "review pending"
    ]
}


def detect_risks(text):

    risks = []

    for sentence in extract_sentences(text):

        severity = None

        for level in [
            "High",
            "Medium",
            "Low"
        ]:

            if keyword_matches(
                sentence,
                RISK_KEYWORDS[level]
            ):

                severity = level
                break

        if severity:

            risks.append({
                "id": str(uuid.uuid4()),
                "risk": sentence,
                "description": sentence,
                "severity": severity,
                "category": "Project Risk",
                "status": "Open",
                "probability": "Medium",
                "impact": severity,
                "mitigation": (
                    "Review the risk, assign an owner "
                    "and define preventive actions."
                ),
                "owner": "Unassigned",
                "created_at": datetime.now().isoformat()
            })

    return risks


# ============================================================
# 21. RISK REGISTER
# ============================================================

def create_risk_register(risks):

    register = []

    for risk in risks:

        register.append({
            "id": risk["id"],
            "risk": risk["risk"],
            "severity": risk["severity"],
            "probability": risk.get(
                "probability",
                "Medium"
            ),
            "impact": risk.get(
                "impact",
                "Medium"
            ),
            "owner": risk.get(
                "owner",
                "Unassigned"
            ),
            "status": risk.get(
                "status",
                "Open"
            ),
            "mitigation": risk.get(
                "mitigation",
                ""
            )
        })

    return register


def calculate_risk_summary(risks):

    summary = {
        "high": 0,
        "medium": 0,
        "low": 0
    }

    for risk in risks:

        severity = risk.get(
            "severity",
            "Low"
        ).lower()

        if severity in summary:
            summary[severity] += 1

    return summary


# ============================================================
# 22. BLOCKER IDENTIFICATION
# ============================================================

def identify_blockers(text):

    keywords = [
        "blocked",
        "blocker",
        "waiting for",
        "pending approval",
        "dependency issue",
        "unable to proceed",
        "not available",
        "resource unavailable",
        "access denied",
        "approval required"
    ]

    blockers = []

    for sentence in extract_sentences(text):

        if keyword_matches(
            sentence,
            keywords
        ):

            blockers.append({
                "id": str(uuid.uuid4()),
                "blocker": sentence,
                "description": sentence,
                "severity": "Medium",
                "status": "Open",
                "owner": "Unassigned",
                "created_at": datetime.now().isoformat()
            })

    return blockers


# ============================================================
# 23. ACTION ITEMS
# ============================================================

def identify_action_items(text):

    keywords = [
        "action",
        "should complete",
        "must complete",
        "need to",
        "follow up",
        "review",
        "resolve",
        "assign",
        "prepare",
        "implement",
        "schedule",
        "validate",
        "test"
    ]

    actions = []

    for sentence in extract_sentences(text):

        if keyword_matches(
            sentence,
            keywords
        ):

            actions.append({
                "id": str(uuid.uuid4()),
                "action": sentence,
                "description": sentence,
                "priority": "Medium",
                "status": "Pending",
                "owner": "Unassigned",
                "due_date": "",
                "created_at": datetime.now().isoformat()
            })

    return actions


# ============================================================
# 24. USER STORY GENERATION
# ============================================================

def generate_user_story(requirement):

    requirement = clean_text(requirement)

    return {
        "id": str(uuid.uuid4()),

        "requirement": requirement,

        "user_story": (
            f"As a project stakeholder, "
            f"I want {requirement}, "
            f"so that the project objectives can be achieved."
        ),

        "acceptance_criteria": [
            "The requirement should be clearly defined.",
            "The functionality should work as expected.",
            "The output should be validated.",
            "Errors should be handled appropriately.",
            "The feature should be tested before release."
        ],

        "status": "Draft",

        "created_at": datetime.now().isoformat()
    }


# ============================================================
# 25. PROJECT PROGRESS
# ============================================================

def calculate_project_progress(text):

    sentences = extract_sentences(text)

    if not sentences:
        return 0

    completed_keywords = [
        "completed",
        "successfully completed",
        "implemented",
        "delivered",
        "approved",
        "finished",
        "released"
    ]

    completed = 0

    for sentence in sentences:

        if keyword_matches(
            sentence,
            completed_keywords
        ):

            completed += 1

    progress = int(
        completed / len(sentences) * 100
    )

    return min(progress, 100)


# ============================================================
# 26. PROJECT HEALTH SCORE
# ============================================================

def calculate_health_score(
    risks,
    blockers,
    progress
):

    if not risks and not blockers and progress == 0:
        return None

    score = 100

    for risk in risks:

        severity = risk.get(
            "severity",
            "Low"
        )

        status = risk.get(
            "status",
            "Open"
        )

        if status.lower() == "open":

            if severity == "High":
                score -= 15

            elif severity == "Medium":
                score -= 8

            elif severity == "Low":
                score -= 3

    for blocker in blockers:

        if blocker.get(
            "status",
            "Open"
        ).lower() == "open":

            score -= 8

    if progress < 20:
        score -= 5

    score = max(
        0,
        min(100, score)
    )

    return score


def get_health_status(score):

    if score is None:
        return "No Analysis Available"

    if score >= 80:
        return "Healthy"

    if score >= 60:
        return "At Risk"

    return "Critical"


# ============================================================
# 27. PROJECT FORECAST
# ============================================================

def forecast_delivery(
    progress,
    risks,
    blockers,
    actions
):

    high_risks = sum(
        1 for risk in risks
        if risk.get("severity") == "High"
        and risk.get("status") == "Open"
    )

    medium_risks = sum(
        1 for risk in risks
        if risk.get("severity") == "Medium"
        and risk.get("status") == "Open"
    )

    open_blockers = sum(
        1 for blocker in blockers
        if blocker.get("status") == "Open"
    )

    pending_actions = sum(
        1 for action in actions
        if action.get("status") != "Completed"
    )

    recommendations = []

    if high_risks:
        recommendations.append(
            "Prioritize resolution of high-severity risks."
        )

    if open_blockers:
        recommendations.append(
            "Resolve open blockers immediately."
        )

    if pending_actions:
        recommendations.append(
            "Review and assign pending action items."
        )

    if progress < 50:
        recommendations.append(
            "Monitor project progress closely."
        )

    if not recommendations:
        recommendations.append(
            "Continue monitoring project performance."
        )

    if high_risks >= 3 or open_blockers >= 3:

        status = "High Risk"

    elif high_risks or open_blockers:

        status = "At Risk"

    else:

        status = "On Track"

    return {
        "status": status,
        "completion_percentage": progress,
        "completed_actions": len(actions) - pending_actions,
        "pending_actions": pending_actions,
        "high_risks": high_risks,
        "medium_risks": medium_risks,
        "blockers": open_blockers,
        "recommendations": recommendations,
        "prediction": (
            "Project delivery may be affected by unresolved risks "
            "and blockers."
            if status != "On Track"
            else "Project is currently progressing without major identified blockers."
        )
    }


# ============================================================
# 28. COMPLETE PROJECT ANALYSIS
# ============================================================

def analyze_project():

    chunks = get_chunks()

    if not chunks:

        return {
            "success": False,
            "message": "No documents available for analysis."
        }

    full_text = "\n".join(
        chunk.get("content", "")
        for chunk in chunks
    )

    filenames = unique_items([
        chunk.get("filename", "")
        for chunk in chunks
    ])

    if not full_text.strip():

        return {
            "success": False,
            "message": "No readable text found."
        }

    scope = analyze_project_scope(
        full_text,
        filenames
    )

    risks = detect_risks(
        full_text
    )

    blockers = identify_blockers(
        full_text
    )

    actions = identify_action_items(
        full_text
    )

    progress = calculate_project_progress(
        full_text
    )

    health_score = calculate_health_score(
        risks,
        blockers,
        progress
    )

    forecast = forecast_delivery(
        progress,
        risks,
        blockers,
        actions
    )

    result = default_analysis()

    result.update(scope)

    result.update({

        "analysis_available": True,

        "analysis_status": "Completed",

        "health_score": health_score,

        "health_status": get_health_status(
            health_score
        ),

        "risks": risks,

        "risk_register": create_risk_register(
            risks
        ),

        "risk_summary": calculate_risk_summary(
            risks
        ),

        "blockers": blockers,

        "action_items": actions,

        "progress": progress,

        "forecast": forecast,

        "document_count": len(filenames),

        "documents": filenames,

        "created_at": datetime.now().isoformat(),

        "last_updated": datetime.now().isoformat()
    })

    save_analysis(result)

    log_activity(
        "Project Analysis",
        "Project analysis completed."
    )

    return {
        "success": True,
        "message": "Project analysis completed successfully.",
        "analysis": result
    }


# ============================================================
# 29. UPLOAD DOCUMENTS - LATEST UPLOAD ONLY
# ============================================================

def allowed_file(filename):
    return (
        "." in filename
        and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS
    )


@app.route("/upload", methods=["POST"])
def upload_documents():

    files = (
        request.files.getlist("files")
        or request.files.getlist("documents")
    )

    if not files:
        single_file = request.files.get("file")
        files = [single_file] if single_file else []

    files = [
        file for file in files
        if file and file.filename
    ]

    if not files:
        return jsonify({
            "success": False,
            "message": "Please select files."
        }), 400

    if len(files) > MAX_FILES:
        return jsonify({
            "success": False,
            "message": f"Maximum {MAX_FILES} files are allowed."
        }), 400

    # Temporary staging folder
    staging_folder = DATA_FOLDER / "upload_staging"

    if staging_folder.exists():
        shutil.rmtree(staging_folder)

    staging_folder.mkdir(parents=True, exist_ok=True)

    new_chunks = []
    uploaded = []
    failed = []
    used_names = set()

    # --------------------------------------------------------
    # STEP 1: PROCESS NEW FILES WITHOUT DELETING OLD FILES
    # --------------------------------------------------------

    for file in files:

        original_name = secure_filename(file.filename)

        if not allowed_file(original_name):
            failed.append({
                "filename": original_name,
                "error": "Unsupported file format."
            })
            continue

        filename = original_name
        name = Path(original_name).stem
        extension = Path(original_name).suffix

        counter = 1

        while filename.lower() in used_names:
            filename = f"{name}_{counter}{extension}"
            counter += 1

        used_names.add(filename.lower())

        destination = staging_folder / filename

        try:

            file.save(destination)

            # Extract document text
            extracted_text = extract_document_text(destination)

            if not extracted_text or not extracted_text.strip():

                failed.append({
                    "filename": original_name,
                    "error": "No readable text found."
                })

                destination.unlink(missing_ok=True)
                continue

            # Create chunks only for this new document
            document_chunks = create_chunks(
                extracted_text,
                filename
            )

            if not document_chunks:

                failed.append({
                    "filename": original_name,
                    "error": "Could not create document chunks."
                })

                destination.unlink(missing_ok=True)
                continue

            new_chunks.extend(document_chunks)

            uploaded.append({
                "filename": filename,
                "chunks": len(document_chunks),
                "status": "Uploaded"
            })

        except Exception as error:

            destination.unlink(missing_ok=True)

            failed.append({
                "filename": original_name,
                "error": str(error)
            })

    # --------------------------------------------------------
    # STEP 2: IF NO NEW FILE IS VALID, KEEP OLD DATA
    # --------------------------------------------------------

    if not uploaded:

        shutil.rmtree(staging_folder, ignore_errors=True)

        return jsonify({
            "success": False,
            "message": "No valid documents were uploaded.",
            "uploaded": [],
            "failed": failed
        }), 400

    # --------------------------------------------------------
    # STEP 3: REMOVE OLD ACTIVE DOCUMENTS
    # --------------------------------------------------------

    for old_file in UPLOAD_FOLDER.iterdir():

        if old_file.is_file():
            old_file.unlink()

        elif old_file.is_dir():
            shutil.rmtree(old_file)

    # --------------------------------------------------------
    # STEP 4: MOVE ONLY NEW FILES INTO UPLOAD FOLDER
    # --------------------------------------------------------

    for item in uploaded:

        source = staging_folder / item["filename"]
        destination = UPLOAD_FOLDER / item["filename"]

        shutil.move(str(source), str(destination))

    shutil.rmtree(staging_folder, ignore_errors=True)

    # --------------------------------------------------------
    # STEP 5: REPLACE OLD CHUNKS COMPLETELY
    # --------------------------------------------------------

    save_json(CHUNKS_FILE, new_chunks)

    # --------------------------------------------------------
    # STEP 6: RESET OLD ANALYSIS
    # --------------------------------------------------------

    save_json(ANALYSIS_FILE, default_analysis())

    # --------------------------------------------------------
    # STEP 7: UPDATE SESSION DOCUMENT COUNT
    # --------------------------------------------------------

    session = load_json(
        SESSION_FILE,
        create_session()
    )

    session["document_count"] = len(uploaded)
    session["chunk_count"] = len(new_chunks)
    session["last_upload"] = datetime.now().isoformat()
    save_json(SESSION_FILE, session)

    # --------------------------------------------------------
    # STEP 8: CLEAR OLD ACTIVITY HISTORY AND LOG NEW UPLOAD
    # --------------------------------------------------------

    save_json(ACTIVITY_FILE, [])

    log_activity(
        "Documents Uploaded",
        f"{len(uploaded)} new document(s) uploaded. Previous active documents replaced."
    )

    # --------------------------------------------------------
    # STEP 9: RESPONSE
    # --------------------------------------------------------

    return jsonify({
        "success": True,
        "message": "Previous documents replaced successfully.",
        "uploaded": uploaded,
        "documents": uploaded,
        "failed": failed,
        "total_documents": len(uploaded),
        "total_chunks": len(new_chunks)
    }), 200



# ============================================================
# 30. ANALYZE API
# ============================================================

@app.route("/api/analyze", methods=["POST"])
def analyze_api():

    result = analyze_project()

    if not result.get("success"):

        return jsonify({
            "success": False,
            "message": result.get(
                "message",
                "Project analysis failed."
            )
        }), 400

    return jsonify({
        "success": True,
        "message": result.get("message"),
        "analysis": result.get("analysis")
    })


# ============================================================
# 31. DASHBOARD API
# ============================================================

@app.route("/api/dashboard", methods=["GET"])
def dashboard_api():

    analysis = get_analysis()

    activities = load_json(
        ACTIVITY_FILE,
        []
    )

    if not isinstance(activities, list):
        activities = []

    documents = [
        file.name
        for file in UPLOAD_FOLDER.iterdir()
        if file.is_file()
    ]

    analysis_available = analysis.get(
        "analysis_available",
        False
    )

    return jsonify({

        "success": True,

        "analysis_available": analysis_available,

        "project_name": analysis.get(
            "project_name",
            "No Project Uploaded"
        ),

        "health_score": analysis.get(
            "health_score"
        ),

        "health_status": analysis.get(
            "health_status",
            "No Analysis Available"
        ),

        "progress": analysis.get(
            "progress",
            0
        ),

        "scope_completeness": analysis.get(
            "scope_completeness",
            0
        ),

        "risk_summary": analysis.get(
            "risk_summary",
            {
                "high": 0,
                "medium": 0,
                "low": 0
            }
        ),

        "risk_count": len(
            analysis.get("risks", [])
        ),

        "blocker_count": len(
            analysis.get("blockers", [])
        ),

        "action_count": len(
            analysis.get("action_items", [])
        ),

        "document_count": len(documents),

        "documents": documents,

        "risks": analysis.get(
            "risks",
            []
        ),

        "blockers": analysis.get(
            "blockers",
            []
        ),

        "action_items": analysis.get(
            "action_items",
            []
        ),

        "forecast": analysis.get(
            "forecast",
            {}
        ),

        "activities": activities[:10],

        "last_updated": analysis.get(
            "last_updated"
        )
    })


# ============================================================
# 32. PROJECT HEALTH API
# ============================================================

@app.route("/api/health", methods=["GET"])
def health_api():

    analysis = get_analysis()

    analysis_available = analysis.get(
        "analysis_available",
        False
    )

    return jsonify({

        "success": True,

        "analysis_available": analysis_available,

        "health_score": analysis.get(
            "health_score"
        ),

        "health_status": analysis.get(
            "health_status",
            "No Analysis Available"
        ),

        "risk_summary": analysis.get(
            "risk_summary",
            {
                "high": 0,
                "medium": 0,
                "low": 0
            }
        ),

        "risk_count": len(
            analysis.get("risks", [])
        ),

        "blocker_count": len(
            analysis.get("blockers", [])
        ),

        "progress": analysis.get(
            "progress",
            0
        )
    })


# ============================================================
# 33. PROJECT PROGRESS API
# ============================================================

@app.route("/api/progress", methods=["GET"])
def progress_api():

    analysis = get_analysis()

    return jsonify({

        "success": True,

        "analysis_available": analysis.get(
            "analysis_available",
            False
        ),

        "progress": analysis.get(
            "progress",
            0
        ),

        "milestones": analysis.get(
            "milestones",
            []
        ),

        "completed_actions": sum(
            1
            for action in analysis.get(
                "action_items",
                []
            )
            if action.get("status") == "Completed"
        ),

        "total_actions": len(
            analysis.get("action_items", [])
        )
    })


# ============================================================
# 34. RISKS API
# ============================================================

@app.route("/api/risks", methods=["GET"])
def risks_api():

    analysis = get_analysis()

    risks = analysis.get(
        "risks",
        []
    )

    return jsonify({

        "success": True,

        "analysis_available": analysis.get(
            "analysis_available",
            False
        ),

        "risks": risks,

        "risk_register": analysis.get(
            "risk_register",
            []
        ),

        "risk_summary": analysis.get(
            "risk_summary",
            {
                "high": 0,
                "medium": 0,
                "low": 0
            }
        ),

        "total_risks": len(risks)
    })


# ============================================================
# 35. BLOCKERS API
# ============================================================

@app.route("/api/blockers", methods=["GET"])
def blockers_api():

    analysis = get_analysis()

    blockers = analysis.get(
        "blockers",
        []
    )

    return jsonify({

        "success": True,

        "analysis_available": analysis.get(
            "analysis_available",
            False
        ),

        "blockers": blockers,

        "total_blockers": len(blockers),

        "open_blockers": sum(
            1
            for blocker in blockers
            if blocker.get("status", "Open") == "Open"
        )
    })


# ============================================================
# 36. ACTION ITEMS API
# ============================================================

@app.route("/api/action-items", methods=["GET"])
def action_items_api():

    analysis = get_analysis()

    actions = analysis.get(
        "action_items",
        []
    )

    return jsonify({

        "success": True,

        "analysis_available": analysis.get(
            "analysis_available",
            False
        ),

        "action_items": actions,

        "total_actions": len(actions),

        "completed_actions": sum(
            1
            for action in actions
            if action.get("status") == "Completed"
        ),

        "pending_actions": sum(
            1
            for action in actions
            if action.get("status") != "Completed"
        )
    })



# ============================================================
# 37. FORECAST API
# ============================================================

@app.route("/api/forecast", methods=["GET"])
def forecast_api():

    analysis = get_analysis()

    return jsonify({

        "success": True,

        "forecast": analysis.get(
            "forecast",
            {}
        )
    })


# ============================================================
# 38. ANALYTICS API
# ============================================================

@app.route("/api/analytics", methods=["GET"])
def analytics_api():

    analysis = get_analysis()

    return jsonify({

        "success": True,

        "analysis_available": analysis.get(
            "analysis_available",
            False
        ),

        "health_score": analysis.get(
            "health_score"
        ),

        "progress": analysis.get(
            "progress",
            0
        ),

        "risk_summary": analysis.get(
            "risk_summary",
            {}
        ),

        "risk_count": len(
            analysis.get("risks", [])
        ),

        "blocker_count": len(
            analysis.get("blockers", [])
        ),

        "action_count": len(
            analysis.get("action_items", [])
        )
    })


# ============================================================
# 39. SCOPE API
# ============================================================

@app.route("/api/scope", methods=["GET"])
def scope_api():

    analysis = get_analysis()

    return jsonify({

        "success": True,

        "project_name": analysis.get(
            "project_name"
        ),

        "scope_completeness": analysis.get(
            "scope_completeness",
            0
        ),

        "goals": analysis.get(
            "goals",
            []
        ),

        "requirements": analysis.get(
            "requirements",
            []
        ),

        "milestones": analysis.get(
            "milestones",
            []
        ),

        "in_scope": analysis.get(
            "in_scope",
            []
        ),

        "out_of_scope": analysis.get(
            "out_of_scope",
            []
        ),

        "deliverables": analysis.get(
            "deliverables",
            []
        ),

        "responsibilities": analysis.get(
            "responsibilities",
            []
        )
    })


# ============================================================
# 40. DELIVERABLES API
# ============================================================

@app.route("/api/deliverables", methods=["GET"])
def deliverables_api():

    analysis = get_analysis()

    return jsonify({

        "success": True,

        "deliverables": analysis.get(
            "deliverables",
            []
        )
    })


# ============================================================
# 41. DOCUMENTATION API
# ============================================================

@app.route("/api/documentation", methods=["GET"])
def documentation_api():

    analysis = get_analysis()

    return jsonify({

        "success": True,

        "analysis_available": analysis.get(
            "analysis_available",
            False
        ),

        "project_name": analysis.get(
            "project_name"
        ),

        "goals": analysis.get(
            "goals",
            []
        ),

        "requirements": analysis.get(
            "requirements",
            []
        ),

        "milestones": analysis.get(
            "milestones",
            []
        ),

        "in_scope": analysis.get(
            "in_scope",
            []
        ),

        "out_of_scope": analysis.get(
            "out_of_scope",
            []
        ),

        "deliverables": analysis.get(
            "deliverables",
            []
        ),

        "risks": analysis.get(
            "risks",
            []
        ),

        "blockers": analysis.get(
            "blockers",
            []
        ),

        "action_items": analysis.get(
            "action_items",
            []
        )
    })


# ============================================================
# 42. USER STORIES API
# ============================================================

@app.route("/api/user-stories", methods=["GET"])
def get_user_stories():

    analysis = get_analysis()

    return jsonify({

        "success": True,

        "user_stories": analysis.get(
            "user_stories",
            []
        )
    })


@app.route("/api/user-stories", methods=["POST"])
def create_user_story():

    data = request.get_json(
        silent=True
    ) or {}

    requirement = clean_text(
        data.get("requirement", "")
    )

    if not requirement:

        return jsonify({

            "success": False,

            "message": "Requirement is required."
        }), 400

    story = generate_user_story(
        requirement
    )

    analysis = get_analysis()

    analysis.setdefault(
        "user_stories",
        []
    )

    analysis["user_stories"].append(
        story
    )

    save_analysis(analysis)

    log_activity(
        "User Story Created",
        requirement
    )

    return jsonify({

        "success": True,

        "message": "User story generated.",

        "user_story": story,

        "story": story
    })


@app.route("/api/user-stories/<story_id>", methods=["PUT"])
def update_user_story(story_id):

    data = request.get_json(
        silent=True
    ) or {}

    analysis = get_analysis()

    stories = analysis.get(
        "user_stories",
        []
    )

    for story in stories:

        if story.get("id") == story_id:

            story.update({
                key: value
                for key, value in data.items()
                if key in [
                    "status",
                    "user_story",
                    "acceptance_criteria"
                ]
            })

            save_analysis(analysis)

            return jsonify({
                "success": True,
                "user_story": story
            })

    return jsonify({
        "success": False,
        "message": "User story not found."
    }), 404


# ============================================================
# 43. UPDATE RISK STATUS
# ============================================================

@app.route("/api/risks/<risk_id>", methods=["PUT"])
def update_risk(risk_id):

    data = request.get_json(
        silent=True
    ) or {}

    analysis = get_analysis()

    for risk in analysis.get("risks", []):

        if risk.get("id") == risk_id:

            risk.update({
                key: value
                for key, value in data.items()
                if key in [
                    "status",
                    "owner",
                    "mitigation",
                    "severity"
                ]
            })

            analysis["risk_register"] = create_risk_register(
                analysis["risks"]
            )

            analysis["risk_summary"] = calculate_risk_summary(
                analysis["risks"]
            )

            save_analysis(analysis)

            return jsonify({
                "success": True,
                "risk": risk
            })

    return jsonify({
        "success": False,
        "message": "Risk not found."
    }), 404


# ============================================================
# 44. UPDATE BLOCKER STATUS
# ============================================================

@app.route("/api/blockers/<blocker_id>", methods=["PUT"])
def update_blocker(blocker_id):

    data = request.get_json(
        silent=True
    ) or {}

    analysis = get_analysis()

    for blocker in analysis.get("blockers", []):

        if blocker.get("id") == blocker_id:

            blocker.update({
                key: value
                for key, value in data.items()
                if key in [
                    "status",
                    "owner",
                    "severity"
                ]
            })

            save_analysis(analysis)

            return jsonify({
                "success": True,
                "blocker": blocker
            })

    return jsonify({
        "success": False,
        "message": "Blocker not found."
    }), 404


# ============================================================
# 45. UPDATE ACTION ITEM STATUS
# ============================================================

@app.route("/api/action-items/<action_id>", methods=["PUT"])
def update_action_item(action_id):

    data = request.get_json(
        silent=True
    ) or {}

    analysis = get_analysis()

    for action in analysis.get("action_items", []):

        if action.get("id") == action_id:

            action.update({
                key: value
                for key, value in data.items()
                if key in [
                    "status",
                    "owner",
                    "priority",
                    "due_date"
                ]
            })

            save_analysis(analysis)

            return jsonify({
                "success": True,
                "action_item": action
            })

    return jsonify({
        "success": False,
        "message": "Action item not found."
    }), 404


# ============================================================
# 46. LEXICAL RAG RETRIEVAL
# ============================================================

def calculate_text_similarity(query, text):

    query_words = set(
        re.findall(
            r"\b\w+\b",
            query.lower()
        )
    )

    text_words = set(
        re.findall(
            r"\b\w+\b",
            text.lower()
        )
    )

    if not query_words:
        return 0

    common = query_words.intersection(
        text_words
    )

    return len(common) / len(query_words)


def retrieve_documents(query, top_k=5):

    chunks = get_chunks()

    scored = []

    for chunk in chunks:

        content = chunk.get(
            "content",
            ""
        )

        score = calculate_text_similarity(
            query,
            content
        )

        if score > 0:

            scored.append({
                "score": score,
                "content": content,
                "filename": chunk.get(
                    "filename",
                    ""
                )
            })

    scored.sort(
        key=lambda item: item["score"],
        reverse=True
    )

    return scored[:top_k]


# ============================================================
# 47. AI ASSISTANT
# ============================================================

def generate_ai_answer(question):

    question = clean_text(question)

    if not question:

        return "Please enter a question."

    results = retrieve_documents(
        question,
        top_k=5
    )

    if not results:

        return (
            "I could not find relevant information "
            "in the uploaded project documents. "
            "Please upload relevant project documents."
        )

    answer_parts = []

    for result in results:

        answer_parts.append(
            result["content"]
        )

    answer = "\n\n".join(
        answer_parts
    )

    return (
        "Based on the uploaded project documents:\n\n"
        + answer
    )


@app.route("/api/rag-chat", methods=["POST"])
def rag_chat_api():

    data = request.get_json(
        silent=True
    ) or {}

    question = clean_text(
        data.get(
            "question",
            data.get("message", "")
        )
    )

    if not question:

        return jsonify({
            "success": False,
            "message": "Please enter a question."
        }), 400

    answer = generate_ai_answer(
        question
    )

    log_activity(
        "AI Assistant",
        question[:150]
    )

    return jsonify({

        "success": True,

        "answer": answer,

        "response": answer,

        "question": question
    })


@app.route("/ask", methods=["POST"])
def ask_api():

    return rag_chat_api()


# ============================================================
# 48. SESSION API
# ============================================================

@app.route("/api/session", methods=["GET"])
def session_api():

    session = load_json(
        SESSION_FILE,
        {}
    )

    return jsonify({

        "success": True,

        "session": session,

        "session_id": session.get(
            "session_id",
            ""
        )
    })


@app.route("/api/session/reset", methods=["POST"])
def reset_session_api():

    session = start_new_session()

    return jsonify({

        "success": True,

        "message": "New session created.",

        "session": session
    })


# ============================================================
# 49. ACTIVITY API
# ============================================================

@app.route("/api/activity", methods=["GET"])
def activity_api():

    activities = load_json(
        ACTIVITY_FILE,
        []
    )

    return jsonify({

        "success": True,

        "activities": activities
    })


# ============================================================
# 50. DOCUMENT LIST API
# ============================================================

@app.route("/api/documents", methods=["GET"])
def documents_api():

    documents = []

    for file in UPLOAD_FOLDER.iterdir():

        if file.is_file():

            documents.append({

                "filename": file.name,

                "size": file.stat().st_size,

                "extension": file.suffix,

                "uploaded_at": datetime.fromtimestamp(
                    file.stat().st_mtime
                ).isoformat()
            })

    return jsonify({

        "success": True,

        "documents": documents,

        "total_documents": len(documents)
    })


# ============================================================
# 51. DELETE DOCUMENT API
# ============================================================

@app.route("/api/documents/<filename>", methods=["DELETE"])
def delete_document(filename):

    filename = secure_filename(
        filename
    )

    file_path = UPLOAD_FOLDER / filename

    if not file_path.exists():

        return jsonify({

            "success": False,

            "message": "Document not found."
        }), 404

    file_path.unlink()

    chunks = get_chunks()

    chunks = [
        chunk
        for chunk in chunks
        if chunk.get("filename") != filename
    ]

    save_json(
        CHUNKS_FILE,
        chunks
    )

    analysis = default_analysis()

    save_analysis(analysis)

    log_activity(
        "Document Deleted",
        filename
    )

    session = load_json(
        SESSION_FILE,
        {}
    )

    session["document_count"] = len(
        unique_items([
            chunk.get("filename", "")
            for chunk in chunks
        ])
    )

    save_json(
        SESSION_FILE,
        session
    )

    return jsonify({

        "success": True,

        "message": "Document deleted successfully."
    })


# ============================================================
# 52. RESET ANALYSIS API
# ============================================================

@app.route("/api/analysis/reset", methods=["POST"])
def reset_analysis_api():

    save_json(
        ANALYSIS_FILE,
        default_analysis()
    )

    log_activity(
        "Analysis Reset",
        "Project analysis reset."
    )

    return jsonify({

        "success": True,

        "message": "Analysis reset successfully."
    })


# ============================================================
# 53. PDF EXPORT
# ============================================================

@app.route("/api/export/pdf", methods=["GET"])
def export_pdf():

    if not PDF_REPORT_AVAILABLE:

        return jsonify({

            "success": False,

            "message": "Install reportlab to export PDF."
        }), 500

    analysis = get_analysis()

    if not analysis.get("analysis_available"):

        return jsonify({

            "success": False,

            "message": "Analyze the project before exporting."
        }), 400

    filename = (
        "Project_Risk_Report_"
        + datetime.now().strftime("%Y%m%d_%H%M%S")
        + ".pdf"
    )

    output_path = REPORT_FOLDER / filename

    document = SimpleDocTemplate(
        str(output_path),
        pagesize=A4
    )

    styles = getSampleStyleSheet()

    story = []

    story.append(
        Paragraph(
            "Enterprise AI Project Risk Advisor",
            styles["Title"]
        )
    )

    story.append(
        Spacer(1, 15)
    )

    story.append(
        Paragraph(
            "Project: " + escape(
                str(analysis.get("project_name", ""))
            ),
            styles["Heading2"]
        )
    )

    story.append(
        Paragraph(
            "Generated: " + datetime.now().strftime(
                "%d-%m-%Y %H:%M"
            ),
            styles["Normal"]
        )
    )

    story.append(
        Spacer(1, 15)
    )

    summary_data = [
        ["Metric", "Value"],

        ["Health Score", str(
            analysis.get("health_score")
        )],

        ["Health Status", str(
            analysis.get("health_status")
        )],

        ["Progress", str(
            analysis.get("progress")
        ) + "%"],

        ["Total Risks", str(
            len(analysis.get("risks", []))
        )],

        ["Total Blockers", str(
            len(analysis.get("blockers", []))
        )],

        ["Total Actions", str(
            len(analysis.get("action_items", []))
        )]
    ]

    table = Table(
        summary_data,
        colWidths=[200, 200]
    )

    table.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.darkblue),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
            ("PADDING", (0, 0), (-1, -1), 7)
        ])
    )

    story.append(table)

    sections = [
        ("Project Goals", "goals"),
        ("Requirements", "requirements"),
        ("Milestones", "milestones"),
        ("In Scope", "in_scope"),
        ("Out of Scope", "out_of_scope"),
        ("Deliverables", "deliverables")
    ]

    for title, key in sections:

        story.append(
            Spacer(1, 15)
        )

        story.append(
            Paragraph(
                title,
                styles["Heading2"]
            )
        )

        items = analysis.get(
            key,
            []
        )

        if not items:

            story.append(
                Paragraph(
                    "No information available.",
                    styles["Normal"]
                )
            )

        for item in items:

            story.append(
                Paragraph(
                    escape(str(item)),
                    styles["Normal"]
                )
            )

    story.append(
        Spacer(1, 15)
    )

    story.append(
        Paragraph(
            "Risk Register",
            styles["Heading2"]
        )
    )

    for risk in analysis.get("risks", []):

        risk_text = (
            f"{risk.get('severity')} - "
            f"{risk.get('risk')}"
        )

        story.append(
            Paragraph(
                escape(risk_text),
                styles["Normal"]
            )
        )

    document.build(story)

    log_activity(
        "PDF Export",
        filename
    )

    return send_file(
        output_path,
        as_attachment=True
    )


# ============================================================
# 54. EXCEL EXPORT
# ============================================================

@app.route("/api/export/excel", methods=["GET"])
def export_excel():

    if not EXCEL_AVAILABLE:

        return jsonify({

            "success": False,

            "message": "Install openpyxl to export Excel."
        }), 500

    analysis = get_analysis()

    if not analysis.get("analysis_available"):

        return jsonify({

            "success": False,

            "message": "Analyze the project before exporting."
        }), 400

    workbook = Workbook()

    summary = workbook.active

    summary.title = "Project Summary"

    summary.append([
        "Metric",
        "Value"
    ])

    summary_data = [
        ["Project Name", analysis.get("project_name")],
        ["Health Score", analysis.get("health_score")],
        ["Health Status", analysis.get("health_status")],
        ["Progress", analysis.get("progress")],
        ["Scope Completeness", analysis.get("scope_completeness")],
        ["Risks", len(analysis.get("risks", []))],
        ["Blockers", len(analysis.get("blockers", []))],
        ["Action Items", len(analysis.get("action_items", []))]
    ]

    for row in summary_data:
        summary.append(row)

    sheets = [
        ("Scope", [
            ("Goals", "goals"),
            ("Requirements", "requirements"),
            ("Milestones", "milestones"),
            ("In Scope", "in_scope"),
            ("Out of Scope", "out_of_scope"),
            ("Deliverables", "deliverables")
        ]),

        ("Risks", [
            ("Risk", "risks")
        ]),

        ("Blockers", [
            ("Blocker", "blockers")
        ]),

        ("Action Items", [
            ("Action", "action_items")
        ]),

        ("User Stories", [
            ("Story", "user_stories")
        ])
    ]

    for sheet_name, sections in sheets:

        sheet = workbook.create_sheet(
            sheet_name
        )

        for title, key in sections:

            sheet.append([title])

            for item in analysis.get(key, []):

                if isinstance(item, dict):

                    sheet.append([
                        json.dumps(
                            item,
                            ensure_ascii=False
                        )
                    ])

                else:

                    sheet.append([str(item)])

    filename = (
        "Project_Risk_Report_"
        + datetime.now().strftime("%Y%m%d_%H%M%S")
        + ".xlsx"
    )

    output_path = REPORT_FOLDER / filename

    workbook.save(output_path)

    log_activity(
        "Excel Export",
        filename
    )

    return send_file(
        output_path,
        as_attachment=True
    )


# ============================================================
# 55. SYSTEM TESTING API
# ============================================================

@app.route("/api/system-test", methods=["GET"])
def system_test_api():

    tests = []

    tests.append({
        "name": "Flask Application",
        "status": "PASS"
    })

    tests.append({
        "name": "Upload Directory",
        "status": (
            "PASS"
            if UPLOAD_FOLDER.exists()
            else "FAIL"
        )
    })

    tests.append({
        "name": "Data Directory",
        "status": (
            "PASS"
            if DATA_FOLDER.exists()
            else "FAIL"
        )
    })

    tests.append({
        "name": "Chunk Storage",
        "status": (
            "PASS"
            if CHUNKS_FILE.exists()
            else "FAIL"
        )
    })

    tests.append({
        "name": "Analysis Storage",
        "status": (
            "PASS"
            if ANALYSIS_FILE.exists()
            else "FAIL"
        )
    })

    tests.append({
        "name": "PDF Extraction",
        "status": (
            "PASS"
            if PDF_AVAILABLE
            else "NOT INSTALLED"
        )
    })

    tests.append({
        "name": "DOCX Extraction",
        "status": (
            "PASS"
            if DOCX_AVAILABLE
            else "NOT INSTALLED"
        )
    })

    tests.append({
        "name": "Excel Extraction",
        "status": (
            "PASS"
            if EXCEL_AVAILABLE
            else "NOT INSTALLED"
        )
    })

    tests.append({
        "name": "PPTX Extraction",
        "status": (
            "PASS"
            if PPTX_AVAILABLE
            else "NOT INSTALLED"
        )
    })

    passed = sum(
        1 for test in tests
        if test["status"] == "PASS"
    )

    return jsonify({

        "success": True,

        "total_tests": len(tests),

        "passed": passed,

        "failed": sum(
            1 for test in tests
            if test["status"] == "FAIL"
        ),

        "tests": tests
    })


# ============================================================
# 56. APPLICATION STATUS API
# ============================================================

@app.route("/api/status", methods=["GET"])
def status_api():

    session = load_json(
        SESSION_FILE,
        {}
    )

    return jsonify({

        "success": True,

        "application": "Enterprise AI Project Risk Advisor",

        "status": "Running",

        "session_id": session.get(
            "session_id",
            ""
        ),

        "timestamp": datetime.now().isoformat(),

        "document_count": len(
            unique_items([
                chunk.get("filename", "")
                for chunk in get_chunks()
            ])
        )
    })


# ============================================================
# 57. APP INFORMATION API
# ============================================================

@app.route("/api/info", methods=["GET"])
def app_info_api():

    return jsonify({

        "success": True,

        "application": "Enterprise AI Project Risk Advisor",

        "version": "2.0",

        "features": [

            "Document Upload",

            "Project Scope Analysis",

            "In Scope and Out of Scope",

            "Deliverables Extraction",

            "Risk Analysis",

            "Risk Register",

            "Blocker Detection",

            "Action Items",

            "Health Score",

            "Project Forecast",

            "User Stories",

            "RAG AI Assistant",

            "Dashboard",

            "Analytics",

            "PDF Export",

            "Excel Export",

            "Session Management",

            "Activity Log",

            "System Testing"
        ]
    })


# ============================================================
# 58. HOME PAGE
# ============================================================

@app.route("/", methods=["GET"])
def home():

    return render_template(
        "index.html"
    )


# ============================================================
# 59. ERROR HANDLING
# ============================================================

@app.errorhandler(404)
def page_not_found(error):

    return jsonify({

        "success": False,

        "message": "Requested resource not found."
    }), 404


@app.errorhandler(413)
def file_too_large(error):

    return jsonify({

        "success": False,

        "message": "Uploaded file exceeds the maximum allowed size."
    }), 413


@app.errorhandler(Exception)
def handle_exception(error):

    logger.exception(
        "Application error"
    )

    return jsonify({

        "success": False,

        "message": "An internal server error occurred.",

        "error": str(error) if app.debug else "Internal Server Error"

    }), 500


# ============================================================
# 60. APPLICATION STARTUP
# ============================================================

if __name__ == "__main__":

    debug_mode = (
        os.environ.get(
            "FLASK_DEBUG",
            "False"
        ).lower() == "true"
    )

    print("=" * 65)

    print(
        "ENTERPRISE AI PROJECT RISK ADVISOR"
    )

    print("=" * 65)

    print(
        "Application: Starting..."
    )

    print(
        f"Upload Folder: {UPLOAD_FOLDER}"
    )

    print(
        f"Data Folder: {DATA_FOLDER}"
    )

    print(
        f"Debug Mode: {debug_mode}"
    )

    print("=" * 65)

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=debug_mode
    )
