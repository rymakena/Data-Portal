import json
import logging
import os
import re
import uuid
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path

from dotenv import load_dotenv
from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.utils import secure_filename

from integrations import webex_bot
from processors.image_processor import analyze_image
from processors.pdf_processor import analyze_pdf
from processors.tabular import (
    apply_filters,
    build_chart_configs,
    load_dataset,
    summarize_columns,
)

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")  # local .env only; Render uses Environment variables

logging.basicConfig(level=logging.INFO)

DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
DATA_DIR.mkdir(exist_ok=True)
UPLOAD_DIR.mkdir(exist_ok=True)

TABULAR_EXT = {"csv", "json"}
IMAGE_EXT = {"png", "jpg", "jpeg", "gif", "webp"}
PDF_EXT = {"pdf"}
ALLOWED_EXTENSIONS = TABULAR_EXT | IMAGE_EXT | PDF_EXT

MAX_CONTENT_LENGTH = int(os.environ.get("MAX_UPLOAD_MB", "15")) * 1024 * 1024

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get(
    "FLASK_SECRET_KEY", "dev-only-change-in-production"
)
app.config["MAX_CONTENT_LENGTH"] = MAX_CONTENT_LENGTH
app.config["SESSION_COOKIE_SECURE"] = os.environ.get("FLASK_ENV") == "production"
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

DEMO_EMAIL = os.environ.get("DEMO_EMAIL", "demo@example.com").lower()
DEMO_PASSWORD = os.environ.get("DEMO_PASSWORD", "demo1234")
DEMO_PASSWORD_HASH = generate_password_hash(DEMO_PASSWORD)

JOBS_FILE = DATA_DIR / "jobs.json"


def load_jobs():
    if not JOBS_FILE.exists():
        return []
    try:
        with open(JOBS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return []


def save_jobs(jobs):
    with open(JOBS_FILE, "w", encoding="utf-8") as f:
        json.dump(jobs, f, indent=2)


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("user_email"):
            flash("Please sign in to continue.", "info")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def file_type_for_ext(ext):
    ext = ext.lower()
    if ext in TABULAR_EXT:
        return "tabular"
    if ext in PDF_EXT:
        return "pdf"
    if ext in IMAGE_EXT:
        return "image"
    return None


def get_job_for_user(job_id):
    jobs = load_jobs()
    job = next(
        (j for j in jobs if j["id"] == job_id and j["owner"] == session["user_email"]),
        None,
    )
    return job, jobs


def ingest_upload(path, ftype, safe_name):
    if ftype == "tabular":
        rows, columns = load_dataset(path)
        return {
            "row_count": len(rows),
            "columns": columns,
            "meta": {"columns": columns},
        }
    if ftype == "pdf":
        analysis = analyze_pdf(path)
        return {
            "row_count": analysis["page_count"],
            "columns": [],
            "meta": {
                "page_count": analysis["page_count"],
                "word_count": analysis["word_count"],
            },
        }
    if ftype == "image":
        analysis = analyze_image(path)
        return {
            "row_count": 1,
            "columns": [],
            "meta": {
                "width": analysis["width"],
                "height": analysis["height"],
                "format": analysis["format"],
                "thumb_name": analysis["thumb_name"],
            },
        }
    raise ValueError("Unsupported file type")


@app.route("/")
def index():
    if session.get("user_email"):
        return redirect(url_for("dashboard"))
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if session.get("user_email"):
        return redirect(url_for("dashboard"))

    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if email == DEMO_EMAIL and check_password_hash(DEMO_PASSWORD_HASH, password):
            session.clear()
            session["user_email"] = email
            session.permanent = True
            flash("Welcome back!", "success")
            return redirect(url_for("dashboard"))

        flash("Invalid email or password.", "error")

    return render_template("login.html")


@app.route("/logout")
@login_required
def logout():
    session.clear()
    flash("You have been signed out.", "info")
    return redirect(url_for("login"))


@app.route("/dashboard")
@login_required
def dashboard():
    jobs = [j for j in load_jobs() if j.get("owner") == session["user_email"]]
    jobs.sort(key=lambda j: j.get("created_at", ""), reverse=True)
    return render_template("dashboard.html", jobs=jobs[:10])


@app.route("/api/upload", methods=["POST"])
@login_required
def upload():
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files["file"]
    if not file or not file.filename:
        return jsonify({"error": "No file selected"}), 400

    if not allowed_file(file.filename):
        return jsonify(
            {
                "error": "Allowed: CSV, JSON, PDF, PNG, JPG, GIF, WEBP",
            }
        ), 400

    safe_name = secure_filename(file.filename)
    if not safe_name:
        return jsonify({"error": "Invalid filename"}), 400

    ext = safe_name.rsplit(".", 1)[1].lower()
    ftype = file_type_for_ext(ext)
    if not ftype:
        return jsonify({"error": "Unsupported file type"}), 400

    job_id = str(uuid.uuid4())
    stored_name = f"{job_id}.{ext}"
    dest = UPLOAD_DIR / stored_name
    file.save(dest)

    user_email = session["user_email"]
    try:
        ingested = ingest_upload(dest, ftype, safe_name)
    except Exception as exc:
        dest.unlink(missing_ok=True)
        thumb = UPLOAD_DIR / f"{job_id}_thumb.jpg"
        thumb.unlink(missing_ok=True)
        webex_bot.notify_error(
            event="upload failed",
            detail=f"{safe_name}: {exc}",
            user_email=user_email,
        )
        return jsonify({"error": f"Could not process file: {exc}"}), 400

    job = {
        "id": job_id,
        "owner": session["user_email"],
        "filename": safe_name,
        "stored_name": stored_name,
        "file_type": ftype,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "row_count": ingested["row_count"],
        "columns": ingested.get("columns", []),
        "meta": ingested.get("meta", {}),
        "status": "uploaded",
    }
    jobs = load_jobs()
    jobs.append(job)
    save_jobs(jobs)

    webex_bot.notify_upload(
        filename=safe_name,
        file_type=ftype,
        row_count=ingested["row_count"],
        user_email=user_email,
    )

    return jsonify(
        {
            "job_id": job_id,
            "filename": safe_name,
            "file_type": ftype,
            "row_count": ingested["row_count"],
            "columns": ingested.get("columns", []),
            "meta": ingested.get("meta", {}),
        }
    )


@app.route("/api/files/<job_id>")
@login_required
def serve_file(job_id):
    job, _ = get_job_for_user(job_id)
    if not job:
        return jsonify({"error": "Not found"}), 404

    name = request.args.get("name", job["stored_name"])
    if name != job["stored_name"] and name != job.get("meta", {}).get("thumb_name"):
        return jsonify({"error": "Forbidden"}), 403

    path = UPLOAD_DIR / name
    if not path.exists():
        return jsonify({"error": "File missing"}), 404

    return send_file(path)


def process_tabular(job, path, body):
    rows, columns = load_dataset(path)
    search = (body.get("search") or "").strip()
    column = (body.get("column") or "").strip() or None
    dedupe = bool(body.get("dedupe"))
    sort_by = (body.get("sort_by") or "").strip() or None
    sort_dir = (body.get("sort_dir") or "asc").lower()

    if column and column not in columns:
        return None, ("Unknown column", 400)

    processed = apply_filters(rows, search, column)

    if dedupe and columns:
        seen = set()
        unique = []
        for row in processed:
            key = tuple(str(row.get(c, "")) for c in columns)
            if key not in seen:
                seen.add(key)
                unique.append(row)
        processed = unique

    if sort_by and sort_by in columns:
        reverse = sort_dir == "desc"

        def sort_key(row):
            val = row.get(sort_by, "")
            try:
                return float(str(val).replace(",", ""))
            except ValueError:
                return str(val).lower()

        processed = sorted(processed, key=sort_key, reverse=reverse)

    summary = summarize_columns(processed, columns)
    charts = build_chart_configs(
        processed,
        columns,
        summary,
        {
            "chart_type": body.get("chart_type", "bar"),
            "group_by": body.get("group_by"),
            "value_column": body.get("value_column"),
            "aggregate": body.get("aggregate", "sum"),
        },
    )

    return {
        "file_type": "tabular",
        "row_count": len(processed),
        "original_count": len(rows),
        "columns": columns,
        "summary": summary,
        "preview": processed[:50],
        "charts": charts,
        "insights": _tabular_insights(processed, summary),
    }, None


def _tabular_insights(rows, summary):
    insights = []
    if not rows:
        insights.append("No rows match your filters.")
        return insights
    numeric = [s for s in summary if s.get("is_numeric")]
    if numeric:
        top = max(numeric, key=lambda s: s.get("avg", 0))
        insights.append(
            f"Highest average in '{top['name']}': {top.get('avg')} (range {top.get('min')}–{top.get('max')})."
        )
    insights.append(f"Dataset has {len(rows)} row(s) after processing.")
    return insights


def process_pdf(path):
    analysis = analyze_pdf(path)
    return {
        "file_type": "pdf",
        "page_count": analysis["page_count"],
        "total_chars": analysis["total_chars"],
        "word_count": analysis["word_count"],
        "unique_words": analysis["unique_words"],
        "pages": analysis["pages"],
        "text_preview": analysis["text_preview"],
        "metadata": analysis["metadata"],
        "charts": analysis["charts"],
        "insights": [
            f"{analysis['page_count']} page(s), {analysis['word_count']:,} words extracted.",
            f"{analysis['unique_words']:,} unique words detected.",
        ],
    }


def process_image(path, job):
    analysis = analyze_image(path)
    job_meta = job.get("meta", {})
    job_meta["thumb_name"] = analysis["thumb_name"]
    return {
        "file_type": "image",
        "width": analysis["width"],
        "height": analysis["height"],
        "format": analysis["format"],
        "mode": analysis["mode"],
        "aspect_ratio": analysis["aspect_ratio"],
        "megapixels": analysis["megapixels"],
        "exif": analysis["exif"],
        "preview_url": url_for(
            "serve_file",
            job_id=job["id"],
            name=analysis["thumb_name"],
        ),
        "full_url": url_for("serve_file", job_id=job["id"]),
        "charts": analysis["charts"],
        "insights": [
            f"Resolution {analysis['width']}×{analysis['height']} ({analysis['megapixels']} MP).",
            f"Format: {analysis['format']}, color mode: {analysis['mode']}.",
        ],
    }


@app.route("/api/process/<job_id>", methods=["POST"])
@login_required
def process(job_id):
    job, jobs = get_job_for_user(job_id)
    if not job:
        return jsonify({"error": "Job not found"}), 404

    path = UPLOAD_DIR / job["stored_name"]
    if not path.exists():
        return jsonify({"error": "File no longer available"}), 404

    body = request.get_json(silent=True) or {}
    ftype = job.get("file_type", "tabular")

    user_email = session["user_email"]
    try:
        if ftype == "tabular":
            result, err = process_tabular(job, path, body)
            if err:
                webex_bot.notify_error(
                    event="processing failed",
                    detail=f"{job['filename']}: {err[0]}",
                    user_email=user_email,
                )
                return jsonify({"error": err[0]}), err[1]
        elif ftype == "pdf":
            result = process_pdf(path)
        elif ftype == "image":
            result = process_image(path, job)
        else:
            return jsonify({"error": "Unknown file type"}), 400
    except Exception as exc:
        webex_bot.notify_error(
            event="processing failed",
            detail=f"{job['filename']}: {exc}",
            user_email=user_email,
        )
        return jsonify({"error": f"Processing failed: {exc}"}), 400

    job["status"] = "processed"
    job["last_processed_at"] = datetime.now(timezone.utc).isoformat()
    if ftype == "tabular":
        job["result_count"] = result.get("row_count", 0)
    if ftype == "image" and "meta" in job:
        job["meta"] = job.get("meta", {})
    save_jobs(jobs)

    webex_bot.notify_process(
        filename=job["filename"],
        file_type=ftype,
        user_email=user_email,
        result=result,
    )

    return jsonify(result)


@app.route("/api/export/<job_id>")
@login_required
def export(job_id):
    job, _ = get_job_for_user(job_id)
    if not job:
        return jsonify({"error": "Job not found"}), 404

    if job.get("file_type") != "tabular":
        return jsonify({"error": "Export is only available for CSV/JSON data"}), 400

    path = UPLOAD_DIR / job["stored_name"]
    if not path.exists():
        return jsonify({"error": "File not found"}), 404

    search = request.args.get("search", "").strip()
    column = request.args.get("column", "").strip() or None
    dedupe = request.args.get("dedupe") == "1"

    rows, columns = load_dataset(path)
    if column and column not in columns:
        return jsonify({"error": "Unknown column"}), 400

    processed = apply_filters(rows, search, column)
    if dedupe and columns:
        seen = set()
        unique = []
        for row in processed:
            key = tuple(str(row.get(c, "")) for c in columns)
            if key not in seen:
                seen.add(key)
                unique.append(row)
        processed = unique

    export_name = re.sub(r"[^\w\-.]", "_", job["filename"].rsplit(".", 1)[0])
    export_path = UPLOAD_DIR / f"{job_id}_export.json"
    with open(export_path, "w", encoding="utf-8") as f:
        json.dump(processed, f, indent=2)

    return send_file(
        export_path,
        as_attachment=True,
        download_name=f"{export_name}_processed.json",
        mimetype="application/json",
    )


@app.route("/health")
def health():
    return jsonify(
        {
            "status": "ok",
            "webex_notifications": webex_bot.is_configured(),
        }
    )


@app.route("/api/webex/test", methods=["POST"])
@login_required
def webex_test():
    """Send a test Webex message using server env vars (debug production setup)."""
    return jsonify(webex_bot.probe_connection())


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    debug = os.environ.get("FLASK_ENV") != "production"
    app.run(debug=debug, host="0.0.0.0", port=port)
