"""
CareerOrbit — Complete Django + PyMySQL Backend
-----------------------------------------------
- Serves your existing `index.html` frontend at `/`
- Exposes all REST API endpoints for your 16-table `job_portal_system` MySQL database
- Runs locally in VS Code:  python app.py runserver 8000
- Deploys directly to Vercel as a Django WSGI application (`app`)
"""

import datetime
import decimal
import json
import os
import random
import ssl
import sys
import time
from pathlib import Path

import django
from django.conf import settings
from dotenv import load_dotenv
import pymysql
from pymysql.cursors import DictCursor

# Load local .env file (DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME, DB_SSL)
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")

# =============================================================================
# 1. DJANGO CONFIGURATION (Must run before importing Django URL/WSGI modules)
# =============================================================================
if not settings.configured:
    settings.configure(
        DEBUG=os.getenv("DJANGO_DEBUG", "True").lower() == "true",
        SECRET_KEY=os.getenv("DJANGO_SECRET_KEY", "careerorbit-django-secret-key-2026"),
        ROOT_URLCONF=__name__,
        ALLOWED_HOSTS=["*"],
        MIDDLEWARE=[
            "django.middleware.common.CommonMiddleware",
        ],
        DEFAULT_CHARSET="utf-8",
    )
    django.setup()

from django.core.wsgi import get_wsgi_application  # noqa: E402
from django.http import HttpResponse, JsonResponse  # noqa: E402
from django.urls import path  # noqa: E402
from django.views.decorators.csrf import csrf_exempt  # noqa: E402


# =============================================================================
# 2. MYSQL CONNECTION & JSON SERIALIZATION HELPERS
# =============================================================================
def get_db_connection():
    """Create a fresh PyMySQL connection using .env or Vercel Environment Variables."""
    use_ssl = os.getenv("DB_SSL", "false").lower() == "true"
    conn_kwargs = {
        "host": os.getenv("DB_HOST", "localhost"),
        "port": int(os.getenv("DB_PORT", "3306")),
        "user": os.getenv("DB_USER", "root"),
        "password": os.getenv("DB_PASSWORD", "root"),
        "database": os.getenv("DB_NAME", "job_portal_system"),
        "cursorclass": DictCursor,
        "autocommit": False,
        "connect_timeout": 8,
    }
    if use_ssl:
        ssl_ctx = ssl.create_default_context()
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode = ssl.CERT_NONE
        conn_kwargs["ssl"] = ssl_ctx
    return pymysql.connect(**conn_kwargs)


def serialize_value(val):
    """Convert MySQL Python types (datetime, date, Decimal) into clean JSON values."""
    if isinstance(val, datetime.datetime):
        return val.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(val, datetime.date):
        return val.strftime("%Y-%m-%d")
    if isinstance(val, decimal.Decimal):
        return float(val)
    return val


def normalize_rows(rows, bool_fields=None):
    """Normalize MySQL TINYINT(1) booleans and date/decimal types for the frontend."""
    bool_fields = set(bool_fields or [])
    result = []
    for row in rows:
        clean = {}
        for k, v in row.items():
            if k in bool_fields and v is not None:
                clean[k] = bool(v)
            else:
                clean[k] = serialize_value(v)
        result.append(clean)
    return result


def parse_json_body(request):
    """Safely parse JSON request bodies."""
    try:
        return json.loads(request.body.decode("utf-8") or "{}")
    except json.JSONDecodeError:
        return {}


def api_json(data, status=200):
    """Return a Django JsonResponse with CORS headers enabled."""
    response = JsonResponse(data, status=status, safe=False)
    response["Access-Control-Allow-Origin"] = "*"
    response["Access-Control-Allow-Methods"] = "GET, POST, PUT, PATCH, DELETE, OPTIONS"
    response["Access-Control-Allow-Headers"] = "Content-Type, Authorization"
    return response


# =============================================================================
# 3. FRONTEND ENTRYPOINT (SERVES index.html)
# =============================================================================
def serve_frontend(request):
    """Serve the CareerOrbit index.html single-page frontend."""
    index_path = BASE_DIR / "index.html"
    if not index_path.exists():
        return HttpResponse(
            "<h1>index.html not found</h1><p>Make sure index.html is in the same folder as app.py.</p>",
            status=404,
        )
    return HttpResponse(index_path.read_text(encoding="utf-8"), content_type="text/html; charset=utf-8")


# =============================================================================
# 4. API VIEWS — HEALTH & BOOTSTRAP (ALL 16 MYSQL TABLES)
# =============================================================================
@csrf_exempt
def api_health(request):
    if request.method == "OPTIONS":
        return api_json({})
    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute("SELECT 1 AS ok")
        return api_json({
            "status": "ok",
            "framework": "Django",
            "database": os.getenv("DB_NAME", "job_portal_system"),
        })
    except Exception as exc:
        return api_json({"status": "error", "error": str(exc)}, status=503)
    finally:
        if conn:
            conn.close()


@csrf_exempt
def api_bootstrap(request):
    if request.method == "OPTIONS":
        return api_json({})
    conn = None
    try:
        conn = get_db_connection()
        queries = [
            ("Users", "SELECT user_id, first_name, last_name, email, phone_number, user_role, account_status, email_verified, created_at FROM Users", ["email_verified"]),
            ("Job_Seekers", "SELECT * FROM Job_Seekers", []),
            ("Companies", "SELECT * FROM Companies", []),
            ("Recruiters", "SELECT * FROM Recruiters", []),
            ("Categories", "SELECT * FROM Categories ORDER BY display_order ASC", []),
            ("Skills", "SELECT * FROM Skills", ["is_verified"]),
            ("Job_Types", "SELECT * FROM Job_Types", ["is_remote_allowed", "paid_status"]),
            ("Jobs", "SELECT * FROM Jobs ORDER BY job_id DESC", []),
            ("Applications", "SELECT * FROM Applications", ["interview_required"]),
            ("Resumes", "SELECT * FROM Resumes", ["is_primary"]),
            ("Saved_Jobs", "SELECT * FROM Saved_Jobs", ["notification_enabled"]),
            ("Interviews", "SELECT * FROM Interviews", []),
            ("Notifications", "SELECT * FROM Notifications ORDER BY notification_id DESC", ["is_read"]),
            ("Job_Alerts", "SELECT * FROM Job_Alerts", ["is_active"]),
            ("Application_Status_History", "SELECT * FROM Application_Status_History", ["notification_sent"]),
            ("Company_Reviews", "SELECT * FROM Company_Reviews", ["is_anonymous"]),
        ]
        payload = {}
        with conn.cursor() as cur:
            for table_name, sql, bool_cols in queries:
                cur.execute(sql)
                payload[table_name] = normalize_rows(cur.fetchall(), bool_cols)
        return api_json(payload)
    except Exception as exc:
        return api_json({"error": str(exc)}, status=500)
    finally:
        if conn:
            conn.close()


# =============================================================================
# 5. API VIEWS — AUTH / USER REGISTRATION
# =============================================================================
@csrf_exempt
def api_users_register(request):
    if request.method == "OPTIONS":
        return api_json({})
    if request.method != "POST":
        return api_json({"error": "Method not allowed"}, status=405)

    body = parse_json_body(request)
    first_name = body.get("first_name", "Demo")
    last_name = body.get("last_name", "User")
    email = body.get("email", "")
    role = body.get("user_role") or "Job_Seeker"

    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM Users WHERE email = %s", (email,))
            existing = cur.fetchone()
            if existing:
                conn.commit()
                return api_json({"user": normalize_rows([existing], ["email_verified"])[0]})

            phone = "98" + str(random.randint(10000000, 99999999))
            cur.execute(
                """INSERT INTO Users
                   (first_name, last_name, email, password_hash, phone_number, user_role, account_status, email_verified)
                   VALUES (%s, %s, %s, %s, %s, %s, 'Active', TRUE)""",
                (first_name, last_name, email, f"hash_demo_{int(time.time())}", phone, role),
            )
            user_id = cur.lastrowid

            if role == "Job_Seeker":
                cur.execute(
                    """INSERT INTO Job_Seekers
                       (user_id, date_of_birth, gender, current_location, professional_headline,
                        professional_summary, experience_years, highest_qualification,
                        current_salary, expected_salary, availability_status)
                       VALUES (%s, '2001-06-15', 'Not Specified', 'Mumbai', 'Software Professional',
                               'Registered via CareerOrbit Django portal.', 2, 'Bachelors',
                               350000, 550000, 'Available')""",
                    (user_id,),
                )
                seeker_id = cur.lastrowid
                cur.execute(
                    """INSERT INTO Resumes
                       (seeker_id, resume_title, file_name, file_url, file_type, file_size_kb,
                        professional_summary, experience_years, education_details, is_primary, visibility_status)
                       VALUES (%s, %s, %s, %s, 'PDF', 240, 'Primary resume created on signup.',
                               2, 'Bachelors Degree', TRUE, 'Visible')""",
                    (
                        seeker_id,
                        f"{first_name} {last_name} Resume",
                        f"{first_name.lower()}_resume.pdf",
                        f"https://example.com/resumes/{first_name.lower()}.pdf",
                    ),
                )
            else:
                work_phone = "92" + str(random.randint(10000000, 99999999))
                cur.execute(
                    """INSERT INTO Recruiters
                       (user_id, company_id, job_title, department, work_email, work_phone, linkedin_url, recruiter_status)
                       VALUES (%s, 1, 'Talent Partner', 'Hiring', %s, %s, 'https://linkedin.com', 'Active')""",
                    (user_id, email, work_phone),
                )

            conn.commit()
            cur.execute("SELECT * FROM Users WHERE user_id = %s", (user_id,))
            created = cur.fetchone()
            return api_json({"user": normalize_rows([created], ["email_verified"])[0]}, status=201)
    except Exception as exc:
        if conn:
            conn.rollback()
        return api_json({"error": str(exc)}, status=500)
    finally:
        if conn:
            conn.close()


# =============================================================================
# 6. API VIEWS — JOBS
# =============================================================================
@csrf_exempt
def api_jobs(request):
    if request.method == "OPTIONS":
        return api_json({})
    if request.method != "POST":
        return api_json({"error": "Method not allowed"}, status=405)

    body = parse_json_body(request)
    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute(
                """INSERT INTO Jobs
                   (company_id, recruiter_id, category_id, job_title, job_description, required_skills,
                    job_type, experience_required, qualification_required, salary_min, salary_max,
                    job_location, vacancies, application_deadline, job_status)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'Bachelors Degree', %s, %s, %s, 2, '2027-03-31', 'Open')""",
                (
                    body.get("company_id"),
                    body.get("recruiter_id"),
                    body.get("category_id"),
                    body.get("job_title"),
                    body.get("job_description"),
                    body.get("required_skills"),
                    body.get("job_type"),
                    body.get("experience_required"),
                    body.get("salary_min"),
                    body.get("salary_max"),
                    body.get("job_location"),
                ),
            )
            job_id = cur.lastrowid
            conn.commit()
            return api_json({"job_id": job_id}, status=201)
    except Exception as exc:
        if conn:
            conn.rollback()
        return api_json({"error": str(exc)}, status=500)
    finally:
        if conn:
            conn.close()


# =============================================================================
# 7. API VIEWS — APPLICATIONS & STAGE TRANSITIONS
# =============================================================================
@csrf_exempt
def api_applications(request):
    if request.method == "OPTIONS":
        return api_json({})
    if request.method != "POST":
        return api_json({"error": "Method not allowed"}, status=405)

    body = parse_json_body(request)
    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute(
                """SELECT J.job_title, C.company_name, R.user_id AS recruiter_user_id
                   FROM Jobs J
                   JOIN Companies C ON J.company_id = C.company_id
                   JOIN Recruiters R ON J.recruiter_id = R.recruiter_id
                   WHERE J.job_id = %s""",
                (body.get("job_id"),),
            )
            job_row = cur.fetchone()
            if not job_row:
                return api_json({"error": "Job not found"}, status=404)

            cur.execute("SELECT first_name, last_name FROM Users WHERE user_id = %s", (body.get("user_id"),))
            u_row = cur.fetchone()
            if not u_row:
                return api_json({"error": "User not found"}, status=404)
            applicant_name = f"{u_row['first_name']} {u_row['last_name']}"

            cur.execute(
                """INSERT INTO Applications
                   (job_id, seeker_id, application_status, cover_letter, resume_url,
                    expected_salary, notice_period_days, interview_required, application_source)
                   VALUES (%s, %s, 'Pending', %s, %s, %s, %s, FALSE, 'Website')""",
                (
                    body.get("job_id"),
                    body.get("seeker_id"),
                    body.get("cover_letter"),
                    body.get("resume_url"),
                    body.get("expected_salary"),
                    body.get("notice_period_days", 15),
                ),
            )
            app_id = cur.lastrowid

            cur.execute(
                """INSERT INTO Application_Status_History
                   (application_id, changed_by, previous_status, new_status, change_reason,
                    change_source, remarks, notification_sent)
                   VALUES (%s, %s, NULL, 'Pending', 'Candidate submitted a new job application.',
                           'System', 'Application received successfully.', TRUE)""",
                (app_id, job_row["recruiter_user_id"]),
            )

            cur.execute(
                """INSERT INTO Notifications
                   (user_id, application_id, notification_title, notification_message,
                    notification_type, delivery_channel, is_read, priority_level, notification_status)
                   VALUES
                   (%s, %s, 'Application Submitted', %s, 'Application', 'In-App', FALSE, 'Medium', 'Sent'),
                   (%s, %s, 'Candidate Application Received', %s, 'Application', 'In-App', FALSE, 'Medium', 'Sent')""",
                (
                    body.get("user_id"),
                    app_id,
                    f"Your application for {job_row['job_title']} at {job_row['company_name']} has been submitted.",
                    job_row["recruiter_user_id"],
                    app_id,
                    f"{applicant_name} applied for {job_row['job_title']}.",
                ),
            )
            conn.commit()
            return api_json({"application_id": app_id}, status=201)
    except Exception as exc:
        if conn:
            conn.rollback()
        return api_json({"error": str(exc)}, status=500)
    finally:
        if conn:
            conn.close()


@csrf_exempt
def api_application_stage(request, app_id):
    if request.method == "OPTIONS":
        return api_json({})
    if request.method != "PATCH":
        return api_json({"error": "Method not allowed"}, status=405)

    body = parse_json_body(request)
    new_status = body.get("new_status")
    changed_by = body.get("changed_by")

    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute(
                """SELECT A.application_status, J.job_title, C.company_name, JS.user_id AS seeker_user_id
                   FROM Applications A
                   JOIN Jobs J ON A.job_id = J.job_id
                   JOIN Companies C ON J.company_id = C.company_id
                   JOIN Job_Seekers JS ON A.seeker_id = JS.seeker_id
                   WHERE A.application_id = %s""",
                (app_id,),
            )
            row = cur.fetchone()
            if not row:
                return api_json({"error": "Application not found"}, status=404)

            prev_status = row["application_status"]
            feedback = f"Stage updated to {new_status} by {row['company_name']}."

            cur.execute(
                "UPDATE Applications SET application_status = %s, recruiter_feedback = %s WHERE application_id = %s",
                (new_status, feedback, app_id),
            )
            cur.execute(
                """INSERT INTO Application_Status_History
                   (application_id, changed_by, previous_status, new_status, change_reason,
                    change_source, remarks, notification_sent)
                   VALUES (%s, %s, %s, %s, %s, 'Recruiter', %s, TRUE)""",
                (app_id, changed_by, prev_status, new_status, f"Recruiter moved application from {prev_status} to {new_status}.", feedback),
            )
            cur.execute(
                """INSERT INTO Notifications
                   (user_id, application_id, notification_title, notification_message,
                    notification_type, delivery_channel, is_read, priority_level, notification_status)
                   VALUES (%s, %s, %s, %s, 'Application', 'In-App', FALSE, 'High', 'Sent')""",
                (
                    row["seeker_user_id"],
                    app_id,
                    f"Application {new_status}",
                    f"Your application for {row['job_title']} at {row['company_name']} is now {new_status}.",
                ),
            )
            conn.commit()
            return api_json({"ok": True})
    except Exception as exc:
        if conn:
            conn.rollback()
        return api_json({"error": str(exc)}, status=500)
    finally:
        if conn:
            conn.close()


# =============================================================================
# 8. API VIEWS — INTERVIEWS, SAVED JOBS, REVIEWS, PROFILE, ALERTS, NOTIFICATIONS
# =============================================================================
@csrf_exempt
def api_interviews(request):
    if request.method == "OPTIONS":
        return api_json({})
    if request.method != "POST":
        return api_json({"error": "Method not allowed"}, status=405)

    body = parse_json_body(request)
    is_online = body.get("interview_mode") == "Online"
    iv_round = body.get("interview_round", "Technical Round")
    iv_type = "HR" if "HR" in iv_round else "Technical"
    loc_or_link = body.get("location_or_link")

    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute(
                """INSERT INTO Interviews
                   (application_id, recruiter_id, interview_round, interview_type, interview_mode,
                    interview_date, interview_duration, interview_location, meeting_link,
                    interview_status, interview_result)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'Scheduled', 'Pending')""",
                (
                    body.get("application_id"),
                    body.get("recruiter_id"),
                    iv_round,
                    iv_type,
                    body.get("interview_mode"),
                    body.get("interview_date"),
                    body.get("interview_duration", 45),
                    None if is_online else loc_or_link,
                    loc_or_link if is_online else None,
                ),
            )
            iv_id = cur.lastrowid

            cur.execute(
                """UPDATE Applications
                   SET interview_required = TRUE,
                       application_status = IF(application_status = 'Pending', 'Shortlisted', application_status)
                   WHERE application_id = %s""",
                (body.get("application_id"),),
            )

            cur.execute(
                """SELECT J.job_title, JS.user_id AS seeker_user_id
                   FROM Applications A
                   JOIN Jobs J ON A.job_id = J.job_id
                   JOIN Job_Seekers JS ON A.seeker_id = JS.seeker_id
                   WHERE A.application_id = %s""",
                (body.get("application_id"),),
            )
            row = cur.fetchone()
            if row:
                cur.execute(
                    """INSERT INTO Notifications
                       (user_id, application_id, notification_title, notification_message,
                        notification_type, delivery_channel, is_read, priority_level, notification_status)
                       VALUES (%s, %s, 'Interview Scheduled', %s, 'Interview', 'In-App', FALSE, 'High', 'Sent')""",
                    (
                        row["seeker_user_id"],
                        body.get("application_id"),
                        f"{iv_round} scheduled on {body.get('interview_date')} for {row['job_title']}.",
                    ),
                )
            conn.commit()
            return api_json({"interview_id": iv_id}, status=201)
    except Exception as exc:
        if conn:
            conn.rollback()
        return api_json({"error": str(exc)}, status=500)
    finally:
        if conn:
            conn.close()


@csrf_exempt
def api_saved_jobs_toggle(request):
    if request.method == "OPTIONS":
        return api_json({})
    if request.method != "POST":
        return api_json({"error": "Method not allowed"}, status=405)

    body = parse_json_body(request)
    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute(
                "SELECT saved_job_id, saved_status FROM Saved_Jobs WHERE seeker_id = %s AND job_id = %s",
                (body.get("seeker_id"), body.get("job_id")),
            )
            existing = cur.fetchone()
            if existing:
                next_status = "Removed" if existing["saved_status"] == "Active" else "Active"
                cur.execute(
                    "UPDATE Saved_Jobs SET saved_status = %s WHERE saved_job_id = %s",
                    (next_status, existing["saved_job_id"]),
                )
                conn.commit()
                return api_json({"saved_status": next_status})

            cur.execute(
                """INSERT INTO Saved_Jobs
                   (seeker_id, job_id, reminder_date, notes, priority_level, notification_enabled, saved_status)
                   VALUES (%s, %s, '2026-12-28', 'Bookmarked from CareerOrbit.', 'High', TRUE, 'Active')""",
                (body.get("seeker_id"), body.get("job_id")),
            )
            saved_id = cur.lastrowid
            conn.commit()
            return api_json({"saved_job_id": saved_id, "saved_status": "Active"}, status=201)
    except Exception as exc:
        if conn:
            conn.rollback()
        return api_json({"error": str(exc)}, status=500)
    finally:
        if conn:
            conn.close()


@csrf_exempt
def api_reviews(request):
    if request.method == "OPTIONS":
        return api_json({})
    if request.method != "POST":
        return api_json({"error": "Method not allowed"}, status=405)

    body = parse_json_body(request)
    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute(
                """INSERT INTO Company_Reviews
                   (company_id, seeker_id, application_id, overall_rating, work_environment_rating,
                    management_rating, salary_benefits_rating, review_title, review_description,
                    employment_status, is_anonymous, review_status)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, 'Applicant', %s, 'Published')
                   ON DUPLICATE KEY UPDATE
                     overall_rating = VALUES(overall_rating),
                     review_title = VALUES(review_title),
                     review_description = VALUES(review_description)""",
                (
                    body.get("company_id"),
                    body.get("seeker_id"),
                    body.get("application_id"),
                    body.get("overall_rating"),
                    body.get("work_environment_rating"),
                    body.get("management_rating"),
                    body.get("salary_benefits_rating"),
                    body.get("review_title"),
                    body.get("review_description"),
                    bool(body.get("is_anonymous", False)),
                ),
            )
            rev_id = cur.lastrowid
            conn.commit()
            return api_json({"review_id": rev_id}, status=201)
    except Exception as exc:
        if conn:
            conn.rollback()
        return api_json({"error": str(exc)}, status=500)
    finally:
        if conn:
            conn.close()


@csrf_exempt
def api_seeker_update(request, seeker_id):
    if request.method == "OPTIONS":
        return api_json({})
    if request.method != "PUT":
        return api_json({"error": "Method not allowed"}, status=405)

    body = parse_json_body(request)
    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute(
                """UPDATE Job_Seekers
                   SET professional_headline = %s,
                       current_location = %s,
                       expected_salary = %s,
                       availability_status = %s,
                       professional_summary = %s
                   WHERE seeker_id = %s""",
                (
                    body.get("professional_headline"),
                    body.get("current_location"),
                    body.get("expected_salary"),
                    body.get("availability_status"),
                    body.get("professional_summary"),
                    seeker_id,
                ),
            )
            conn.commit()
            return api_json({"ok": True})
    except Exception as exc:
        if conn:
            conn.rollback()
        return api_json({"error": str(exc)}, status=500)
    finally:
        if conn:
            conn.close()


@csrf_exempt
def api_alerts(request):
    if request.method == "OPTIONS":
        return api_json({})
    if request.method != "POST":
        return api_json({"error": "Method not allowed"}, status=405)

    body = parse_json_body(request)
    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute(
                """INSERT INTO Job_Alerts
                   (seeker_id, category_id, job_type_id, alert_name, preferred_location,
                    minimum_salary, maximum_salary, experience_level, alert_frequency, is_active)
                   VALUES (%s, 1, 5, %s, %s, %s, %s, '1-3 Years', 'Daily', TRUE)""",
                (
                    body.get("seeker_id"),
                    body.get("alert_name"),
                    body.get("preferred_location"),
                    body.get("minimum_salary"),
                    body.get("maximum_salary"),
                ),
            )
            alert_id = cur.lastrowid
            conn.commit()
            return api_json({"alert_id": alert_id}, status=201)
    except Exception as exc:
        if conn:
            conn.rollback()
        return api_json({"error": str(exc)}, status=500)
    finally:
        if conn:
            conn.close()


@csrf_exempt
def api_alert_toggle(request, alert_id):
    if request.method == "OPTIONS":
        return api_json({})
    if request.method != "PATCH":
        return api_json({"error": "Method not allowed"}, status=405)

    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            cur.execute("UPDATE Job_Alerts SET is_active = NOT is_active WHERE alert_id = %s", (alert_id,))
            conn.commit()
            return api_json({"ok": True})
    except Exception as exc:
        if conn:
            conn.rollback()
        return api_json({"error": str(exc)}, status=500)
    finally:
        if conn:
            conn.close()


@csrf_exempt
def api_notifications_read(request):
    if request.method == "OPTIONS":
        return api_json({})
    if request.method != "PATCH":
        return api_json({"error": "Method not allowed"}, status=405)

    body = parse_json_body(request)
    conn = None
    try:
        conn = get_db_connection()
        with conn.cursor() as cur:
            if body.get("notification_id"):
                cur.execute(
                    "UPDATE Notifications SET is_read = TRUE, read_at = NOW() WHERE notification_id = %s",
                    (body.get("notification_id"),),
                )
            elif body.get("user_id"):
                cur.execute(
                    "UPDATE Notifications SET is_read = TRUE, read_at = NOW() WHERE user_id = %s",
                    (body.get("user_id"),),
                )
            conn.commit()
            return api_json({"ok": True})
    except Exception as exc:
        if conn:
            conn.rollback()
        return api_json({"error": str(exc)}, status=500)
    finally:
        if conn:
            conn.close()


# =============================================================================
# 9. DJANGO URL ROUTES & WSGI ENTRYPOINT
# =============================================================================
urlpatterns = [
    path("", serve_frontend),
    path("api/health", api_health),
    path("api/bootstrap", api_bootstrap),
    path("api/users/register", api_users_register),
    path("api/jobs", api_jobs),
    path("api/applications", api_applications),
    path("api/applications/<int:app_id>/stage", api_application_stage),
    path("api/interviews", api_interviews),
    path("api/saved-jobs/toggle", api_saved_jobs_toggle),
    path("api/reviews", api_reviews),
    path("api/seekers/<int:seeker_id>", api_seeker_update),
    path("api/alerts", api_alerts),
    path("api/alerts/<int:alert_id>/toggle", api_alert_toggle),
    path("api/notifications/read", api_notifications_read),
]

# WSGI application (Vercel automatically detects `app` or `application`)
application = get_wsgi_application()
app = application

if __name__ == "__main__":
    from django.core.management import execute_from_command_line

    # Default to running the dev server on port 8000 if no command is passed
    args = sys.argv if len(sys.argv) > 1 else [sys.argv[0], "runserver", "127.0.0.1:8000"]
    execute_from_command_line(args)