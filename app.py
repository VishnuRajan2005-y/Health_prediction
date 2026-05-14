from flask import Flask, render_template, request, session, redirect, url_for, jsonify, make_response, g
from flask_mysqldb import MySQL
import numpy as np
import pandas as pd
import pickle
import MySQLdb
import os
import sqlite3
import re
import csv
import io
import secrets
import time
import json
import logging
import smtplib
import ssl
import threading
try:
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas
except Exception:
    canvas = None
    letter = None
from email.message import EmailMessage
import urllib.parse
import urllib.request
import urllib.error
try:
    from dotenv import load_dotenv
except Exception:
    load_dotenv = None
from itsdangerous import URLSafeSerializer, BadSignature
from urllib.parse import quote_plus
from datetime import datetime, timedelta
from sklearn.preprocessing import LabelEncoder
from werkzeug.security import generate_password_hash, check_password_hash
from health_analytics import HealthAnalytics
from functools import wraps

app = Flask(__name__)
if load_dotenv:
    load_dotenv()
app.config["TEMPLATES_AUTO_RELOAD"] = True
app.jinja_env.auto_reload = True
app.secret_key = os.getenv("FLASK_SECRET_KEY") or "safepulse-dev-secret"
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.getenv("SESSION_COOKIE_SECURE", "0") == "1"
app.permanent_session_lifetime = timedelta(days=int(os.getenv("SESSION_LIFETIME_DAYS", "30")))
logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))

# MySQL Configuration
app.config["MYSQL_HOST"] = os.getenv("MYSQL_HOST", "localhost")
app.config["MYSQL_PORT"] = int(os.getenv("MYSQL_PORT", "3306"))
app.config["MYSQL_USER"] = os.getenv("MYSQL_USER", "root")
app.config["MYSQL_PASSWORD"] = os.getenv("MYSQL_PASSWORD", "")
app.config["MYSQL_DB"] = os.getenv("MYSQL_DB", "multi_risk_health")

mysql = MySQL(app)
AUTH_SQLITE_PATH = os.path.join(os.path.dirname(__file__), "auth.db")
RESET_TOKEN_TTL_SECONDS = 30 * 60
VERIFY_TOKEN_TTL_SECONDS = 24 * 60 * 60
ADMIN_PANEL_USERNAME = os.getenv("ADMIN_PANEL_USERNAME", "vishnu")
ADMIN_PANEL_ALT_USERNAME = os.getenv("ADMIN_PANEL_ALT_USERNAME", "nico@gmail.com")
ADMIN_PANEL_PASSWORD = os.getenv("ADMIN_PANEL_PASSWORD", "932005")
ADMIN_SEED_EMAIL = os.getenv("ADMIN_SEED_EMAIL", "nico@gmail.com")
ADMIN_SEED_PASSWORD = os.getenv("ADMIN_SEED_PASSWORD", "932005")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
GEMINI_FALLBACK_MODELS = [
    m.strip() for m in os.getenv("GEMINI_FALLBACK_MODELS", "gemini-2.0-flash,gemini-1.5-flash").split(",")
    if m.strip()
]

MEDICAL_DISCLAIMER = "This tool is for risk screening support only and is not a diagnosis."

RANGE_HINTS = {
    "bmi": "Normal reference BMI is about 18.5 to 24.9.",
    "bp": "Typical healthy resting blood pressure is around 90/60 to 120/80 mmHg.",
    "glucose": "Fasting glucose below 100 mg/dL is generally considered normal.",
}

TRANSLATIONS = {
    "en": {
        "disclaimer": MEDICAL_DISCLAIMER,
        "bmi_hint": RANGE_HINTS["bmi"],
        "bp_hint": RANGE_HINTS["bp"],
        "glucose_hint": RANGE_HINTS["glucose"],
        "login": "Login",
        "sign_up": "Sign Up",
        "forgot_password": "Forgot password?",
        "resend_verification": "Resend verification code",
        "health_prediction_form": "Health Prediction Form",
        "enter_health_data": "Enter your health data to get prediction",
        "home_command_center": "Health Prediction Command Center",
        "simple_home_mode": "Simple Home Mode",
        "search_option_home": "Search option in Home",
        "profile": "Profile",
    },
}

def _now_ts():
    return int(time.time())

def _client_ip():
    # Only trust X-Forwarded-For when explicitly enabled behind a trusted proxy.
    trust_forwarded = os.getenv("TRUST_X_FORWARDED_FOR", "0") == "1"
    if trust_forwarded:
        forwarded = request.headers.get("X-Forwarded-For", "")
        if forwarded:
            return forwarded.split(",")[0].strip()[:64]
    return (request.remote_addr or "unknown")[:64]

def _allow_rate_limit(scope, identity, limit, window_seconds):
    now = _now_ts()
    cutoff = now - int(window_seconds)
    with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS rate_limit_events (
                scope TEXT NOT NULL,
                identity TEXT NOT NULL,
                ts INTEGER NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_rate_limit_scope_identity_ts ON rate_limit_events(scope, identity, ts)")
        conn.execute("DELETE FROM rate_limit_events WHERE ts < ?", (cutoff,))
        count = conn.execute(
            "SELECT COUNT(*) FROM rate_limit_events WHERE scope=? AND identity=? AND ts>=?",
            (scope, identity, cutoff),
        ).fetchone()[0]
        if count >= int(limit):
            return False
        conn.execute(
            "INSERT INTO rate_limit_events(scope, identity, ts) VALUES(?, ?, ?)",
            (scope, identity, now),
        )
        conn.commit()
    return True

def _get_lang():
    lang = request.args.get("lang") or session.get("lang") or "en"
    return lang if lang in TRANSLATIONS else "en"

def _tr(key, lang=None):
    lang = lang or _get_lang()
    return TRANSLATIONS.get(lang, TRANSLATIONS["en"]).get(key, TRANSLATIONS["en"].get(key, key))

@app.context_processor
def inject_i18n():
    return {
        "tr": lambda key: _tr(key),
        "current_lang": _get_lang(),
        "current_theme": session.get("theme", "light"),
        "current_text_size": session.get("text_size", "md"),
    }

@app.before_request
def _request_started():
    g.request_started_at = time.time()
    g.request_id = request.headers.get("X-Request-ID") or secrets.token_hex(8)
    # In local HTTP setups, don't enforce secure cookies or sessions won't persist.
    if not request.is_secure and app.config.get("SESSION_COOKIE_SECURE"):
        app.config["SESSION_COOKIE_SECURE"] = False
    if request.method == "GET" and "user_id" in session:
        path = request.path.rstrip("/") or "/"
        if path in {"/start", "/login"}:
            return redirect(url_for("home"))
    if _should_force_profile_completion():
        return redirect(url_for("complete_profile"))

def _should_force_profile_completion():
    if request.method == "OPTIONS":
        return False
    if "user_id" not in session:
        return False
    if not session.get("require_profile_completion"):
        return False
    if request.path.startswith("/static/"):
        return False
    allowed_endpoints = {
        "complete_profile",
        "logout",
        "login",
        "register",
        "google_oauth_start",
        "google_oauth_callback",
        "forgot_password",
        "reset_password",
        "verify_email",
        "static",
    }
    return request.endpoint not in allowed_endpoints

@app.after_request
def _request_finished(response):
    duration_ms = int((time.time() - getattr(g, "request_started_at", time.time())) * 1000)
    response.headers["X-Request-ID"] = getattr(g, "request_id", "")
    app.logger.info(
        "request_id=%s method=%s path=%s status=%s duration_ms=%s ip=%s",
        getattr(g, "request_id", ""),
        request.method,
        request.path,
        response.status_code,
        duration_ms,
        _client_ip(),
    )
    return response

def rate_limit(scope, limit, window_seconds):
    def decorator(func):
        @wraps(func)
        def wrapped(*args, **kwargs):
            if not _allow_rate_limit(scope, _client_ip(), limit, window_seconds):
                app.logger.warning("rate_limit_exceeded scope=%s ip=%s", scope, _client_ip())
                return jsonify({"ok": False, "message": "Too many requests. Please wait and retry."}), 429
            return func(*args, **kwargs)
        return wrapped
    return decorator

def _init_sqlite_auth_db():
    with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                phone TEXT,
                password TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        cols = [row[1] for row in conn.execute("PRAGMA table_info(users)").fetchall()]
        if "phone" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN phone TEXT")
        if "role" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN role TEXT DEFAULT 'user'")
        if "email_verified" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN email_verified INTEGER DEFAULT 0")
        if "age" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN age INTEGER")
        if "gender" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN gender TEXT")
        if "bmi" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN bmi REAL")
        if "theme" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN theme TEXT DEFAULT 'light'")
        if "text_size" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN text_size TEXT DEFAULT 'md'")
        if "notify_daily" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN notify_daily INTEGER DEFAULT 1")
        if "notify_weekly" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN notify_weekly INTEGER DEFAULT 0")
        if "notify_tips" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN notify_tips INTEGER DEFAULT 0")
        if "notify_daily_time" not in cols:
            conn.execute("ALTER TABLE users ADD COLUMN notify_daily_time TEXT DEFAULT '08:00'")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS prediction_history (
                history_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                age INTEGER,
                gender TEXT,
                diabetes_risk TEXT,
                heart_risk TEXT,
                overall_risk TEXT,
                generated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS password_reset_tokens (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                expires_at INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS password_reset_otps (
                user_id INTEGER PRIMARY KEY,
                code_hash TEXT NOT NULL,
                expires_at INTEGER NOT NULL,
                sent_at INTEGER NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS email_verification_tokens (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                email TEXT NOT NULL,
                expires_at INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_verify_user ON email_verification_tokens(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_verify_exp ON email_verification_tokens(expires_at)")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS prediction_snapshots (
                user_id INTEGER PRIMARY KEY,
                payload TEXT NOT NULL,
                updated_at INTEGER NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS emergency_contacts (
                user_id INTEGER PRIMARY KEY,
                doctor_number TEXT,
                friend_number TEXT,
                updated_at INTEGER NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS care_plan_tasks (
                task_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                detail TEXT NOT NULL,
                category TEXT NOT NULL,
                frequency TEXT NOT NULL,
                due_date TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                created_at INTEGER NOT NULL,
                completed_at INTEGER
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_care_plan_user_due ON care_plan_tasks(user_id, due_date)")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS rate_limit_events (
                scope TEXT NOT NULL,
                identity TEXT NOT NULL,
                ts INTEGER NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_rate_limit_scope_identity_ts ON rate_limit_events(scope, identity, ts)")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS admin_messages (
                message_id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                admin_id INTEGER,
                message TEXT NOT NULL,
                created_at INTEGER NOT NULL,
                read_at INTEGER
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_admin_messages_user ON admin_messages(user_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_admin_messages_read ON admin_messages(user_id, read_at)")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS email_notifications (
                user_id INTEGER NOT NULL,
                notif_key TEXT NOT NULL,
                notif_date TEXT NOT NULL,
                created_at INTEGER NOT NULL,
                PRIMARY KEY (user_id, notif_key, notif_date)
            )
            """
        )
        conn.commit()

def _init_mysql_history_table():
    try:
        cur = mysql.connection.cursor()
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS prediction_history (
                history_id INT NOT NULL AUTO_INCREMENT,
                user_id INT NOT NULL,
                age INT,
                gender VARCHAR(20),
                diabetes_risk VARCHAR(20),
                heart_risk VARCHAR(20),
                overall_risk VARCHAR(20),
                generated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (history_id),
                INDEX idx_history_user (user_id),
                INDEX idx_history_user_time (user_id, generated_at)
            )
            """
        )
        mysql.connection.commit()
        cur.close()
    except MySQLdb.Error:
        # MySQL may be unavailable in some setups; SQLite fallback still works.
        pass

def _init_mysql_security_tables():
    try:
        cur = mysql.connection.cursor()
        try:
            cur.execute("ALTER TABLE users ADD COLUMN role VARCHAR(20) DEFAULT 'user'")
        except MySQLdb.Error:
            pass
        try:
            cur.execute("ALTER TABLE users ADD COLUMN email_verified TINYINT(1) DEFAULT 0")
        except MySQLdb.Error:
            pass
        try:
            cur.execute("ALTER TABLE users ADD COLUMN age INT NULL")
        except MySQLdb.Error:
            pass
        try:
            cur.execute("ALTER TABLE users ADD COLUMN gender VARCHAR(20) NULL")
        except MySQLdb.Error:
            pass
        try:
            cur.execute("ALTER TABLE users ADD COLUMN bmi FLOAT NULL")
        except MySQLdb.Error:
            pass
        try:
            cur.execute("ALTER TABLE users ADD COLUMN theme VARCHAR(20) DEFAULT 'light'")
        except MySQLdb.Error:
            pass
        try:
            cur.execute("ALTER TABLE users ADD COLUMN text_size VARCHAR(10) DEFAULT 'md'")
        except MySQLdb.Error:
            pass
        try:
            cur.execute("ALTER TABLE users ADD COLUMN notify_daily TINYINT(1) DEFAULT 1")
        except MySQLdb.Error:
            pass
        try:
            cur.execute("ALTER TABLE users ADD COLUMN notify_weekly TINYINT(1) DEFAULT 0")
        except MySQLdb.Error:
            pass
        try:
            cur.execute("ALTER TABLE users ADD COLUMN notify_tips TINYINT(1) DEFAULT 0")
        except MySQLdb.Error:
            pass
        try:
            cur.execute("ALTER TABLE users ADD COLUMN notify_daily_time VARCHAR(10) DEFAULT '08:00'")
        except MySQLdb.Error:
            pass
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS password_reset_tokens (
                token VARCHAR(180) NOT NULL,
                user_id INT NOT NULL,
                expires_at BIGINT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (token),
                INDEX idx_reset_user (user_id),
                INDEX idx_reset_exp (expires_at)
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS password_reset_otps (
                user_id INT NOT NULL,
                code_hash VARCHAR(255) NOT NULL,
                expires_at BIGINT NOT NULL,
                sent_at BIGINT NOT NULL,
                attempts INT NOT NULL DEFAULT 0,
                PRIMARY KEY (user_id),
                INDEX idx_otp_exp (expires_at)
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS email_verification_tokens (
                token VARCHAR(180) NOT NULL,
                user_id INT NOT NULL,
                email VARCHAR(255) NOT NULL,
                expires_at BIGINT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (token),
                INDEX idx_verify_user (user_id),
                INDEX idx_verify_exp (expires_at)
            )
            """
        )
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS admin_messages (
                message_id INT NOT NULL AUTO_INCREMENT,
                user_id INT NOT NULL,
                admin_id INT NULL,
                message TEXT NOT NULL,
                created_at BIGINT NOT NULL,
                read_at BIGINT NULL,
                PRIMARY KEY (message_id),
                INDEX idx_admin_messages_user (user_id),
                INDEX idx_admin_messages_read (user_id, read_at)
            )
            """
        )
        mysql.connection.commit()
        cur.close()
    except MySQLdb.Error:
        pass

def _get_prediction_history(user_id, limit=20):
    try:
        _init_mysql_history_table()
        cur = mysql.connection.cursor()
        cur.execute(
            """
            SELECT history_id, age, gender, diabetes_risk, heart_risk, overall_risk,
                   DATE_FORMAT(generated_at, '%%Y-%%m-%%d %%H:%%i:%%s') AS generated_at
            FROM prediction_history
            WHERE user_id=%s
            ORDER BY generated_at DESC, history_id DESC
            LIMIT %s
            """,
            (user_id, int(limit)),
        )
        rows = cur.fetchall()
        cur.close()
        return [
            {
                "history_id": row[0],
                "age": row[1],
                "gender": row[2],
                "diabetes_risk": row[3],
                "heart_risk": row[4],
                "overall_risk": row[5],
                "generated_at": row[6],
            }
            for row in rows
        ]
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT history_id, age, gender, diabetes_risk, heart_risk, overall_risk, generated_at
                FROM prediction_history
                WHERE user_id=?
                ORDER BY datetime(generated_at) DESC, history_id DESC
                LIMIT ?
                """,
                (user_id, int(limit)),
            )
            rows = cur.fetchall()
            return [
                {
                    "history_id": row[0],
                    "age": row[1],
                    "gender": row[2],
                    "diabetes_risk": row[3],
                    "heart_risk": row[4],
                    "overall_risk": row[5],
                    "generated_at": row[6],
                }
                for row in rows
            ]

def _add_prediction_history(user_id, age, gender, diabetes_risk, heart_risk, overall_risk):
    try:
        _init_mysql_history_table()
        cur = mysql.connection.cursor()
        cur.execute(
            """
            INSERT INTO prediction_history
            (user_id, age, gender, diabetes_risk, heart_risk, overall_risk)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (user_id, age, gender, diabetes_risk, heart_risk, overall_risk),
        )
        # Keep only latest 20 entries per user.
        cur.execute(
            """
            DELETE FROM prediction_history
            WHERE user_id=%s AND history_id NOT IN (
                SELECT history_id FROM (
                    SELECT history_id
                    FROM prediction_history
                    WHERE user_id=%s
                    ORDER BY generated_at DESC, history_id DESC
                    LIMIT 20
                ) AS keep_rows
            )
            """,
            (user_id, user_id),
        )
        mysql.connection.commit()
        cur.close()
        return True
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute(
                """
                INSERT INTO prediction_history
                (user_id, age, gender, diabetes_risk, heart_risk, overall_risk)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (user_id, age, gender, diabetes_risk, heart_risk, overall_risk),
            )
            cur.execute(
                """
                DELETE FROM prediction_history
                WHERE user_id=? AND history_id NOT IN (
                    SELECT history_id FROM prediction_history
                    WHERE user_id=?
                    ORDER BY datetime(generated_at) DESC, history_id DESC
                    LIMIT 20
                )
                """,
                (user_id, user_id),
            )
            conn.commit()
        return True

def _delete_prediction_history_by_index(user_id, item_index):
    items = _get_prediction_history(user_id, limit=200)
    if item_index < 0 or item_index >= len(items):
        return False
    history_id = items[item_index]["history_id"]
    return _delete_prediction_history_by_id(user_id, history_id)

def _delete_prediction_history_by_id(user_id, history_id):
    try:
        _init_mysql_history_table()
        cur = mysql.connection.cursor()
        cur.execute(
            "DELETE FROM prediction_history WHERE user_id=%s AND history_id=%s",
            (user_id, history_id),
        )
        mysql.connection.commit()
        deleted = cur.rowcount > 0
        cur.close()
        return deleted
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute(
                "DELETE FROM prediction_history WHERE user_id=? AND history_id=?",
                (user_id, history_id),
            )
            conn.commit()
            return cur.rowcount > 0

def _delete_all_prediction_history(user_id):
    try:
        _init_mysql_history_table()
        cur = mysql.connection.cursor()
        cur.execute("DELETE FROM prediction_history WHERE user_id=%s", (user_id,))
        mysql.connection.commit()
        cur.close()
        return True
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM prediction_history WHERE user_id=?", (user_id,))
            conn.commit()
        return True

def _find_user(email, password):
    email = _normalize_email(email)
    try:
        cur = mysql.connection.cursor()
        try:
            cur.execute(
                "SELECT user_id, name, email, phone, password FROM users WHERE LOWER(email)=LOWER(%s)",
                (email,),
            )
        except MySQLdb.Error:
            cur.execute(
                "SELECT user_id, name, email, NULL AS phone, password FROM users WHERE LOWER(email)=LOWER(%s)",
                (email,),
            )
        user = cur.fetchone()
        cur.close()
        if user and _password_matches(user[4], password):
            _upgrade_plain_password_if_needed(user[0], user[4], password)
            return (user[0], user[1], user[2], user[3])
        return None
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT user_id, name, email, phone, password FROM users WHERE lower(email)=lower(?)",
                (email,),
            )
            user = cur.fetchone()
            if user and _password_matches(user[4], password):
                _upgrade_plain_password_if_needed(user[0], user[4], password)
                return (user[0], user[1], user[2], user[3])
            return None

def _email_exists(email):
    email = _normalize_email(email)
    try:
        cur = mysql.connection.cursor()
        cur.execute("SELECT 1 FROM users WHERE LOWER(email)=LOWER(%s)", (email,))
        user = cur.fetchone()
        cur.close()
        return user is not None
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute("SELECT 1 FROM users WHERE lower(email)=lower(?)", (email,))
            return cur.fetchone() is not None

def _get_user_by_email(email):
    email = _normalize_email(email)
    try:
        cur = mysql.connection.cursor()
        try:
            cur.execute("SELECT user_id, name, email, phone FROM users WHERE LOWER(email)=LOWER(%s)", (email,))
        except MySQLdb.Error:
            cur.execute("SELECT user_id, name, email, NULL AS phone FROM users WHERE LOWER(email)=LOWER(%s)", (email,))
        user = cur.fetchone()
        cur.close()
        return user
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute("SELECT user_id, name, email, phone FROM users WHERE lower(email)=lower(?)", (email,))
            return cur.fetchone()

def _get_user_role(user_id):
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute("SELECT role FROM users WHERE user_id=%s", (user_id,))
        row = cur.fetchone()
        cur.close()
        return (row[0] if row and row[0] else "user")
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute("SELECT role FROM users WHERE user_id=?", (user_id,))
            row = cur.fetchone()
            return (row[0] if row and row[0] else "user")

def _is_email_verified(email):
    email = _normalize_email(email)
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute("SELECT email_verified FROM users WHERE LOWER(email)=LOWER(%s)", (email,))
        row = cur.fetchone()
        cur.close()
        return bool(row[0]) if row else False
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute("SELECT email_verified FROM users WHERE lower(email)=lower(?)", (email,))
            row = cur.fetchone()
            return bool(row[0]) if row else False

def _set_email_verified(email, verified=True):
    email = _normalize_email(email)
    value = 1 if verified else 0
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute("UPDATE users SET email_verified=%s WHERE LOWER(email)=LOWER(%s)", (value, email))
        mysql.connection.commit()
        cur.close()
        return True
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute("UPDATE users SET email_verified=? WHERE lower(email)=lower(?)", (value, email))
            conn.commit()
        return True

def _set_user_role(email, role):
    email = _normalize_email(email)
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute("UPDATE users SET role=%s WHERE LOWER(email)=LOWER(%s)", (role, email))
        mysql.connection.commit()
        cur.close()
        return True
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute("UPDATE users SET role=? WHERE lower(email)=lower(?)", (role, email))
            conn.commit()
        return True

def _get_user_profile_by_id(user_id):
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        try:
            cur.execute(
                "SELECT user_id, name, email, phone, role, email_verified, created_at, age, gender, bmi FROM users WHERE user_id=%s",
                (user_id,),
            )
        except MySQLdb.Error:
            cur.execute(
                "SELECT user_id, name, email, NULL AS phone, role, email_verified, created_at, age, gender, bmi FROM users WHERE user_id=%s",
                (user_id,),
            )
        row = cur.fetchone()
        cur.close()
        if not row:
            return None
        return {
            "user_id": row[0],
            "name": row[1],
            "email": row[2],
            "phone": row[3] if row[3] else "Not set",
            "role": row[4] or "user",
            "email_verified": bool(row[5]) if row[5] is not None else False,
            "created_at": str(row[6]) if row[6] else "",
            "age": row[7],
            "gender": row[8],
            "bmi": row[9],
        }
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT user_id, name, email, phone, role, email_verified, created_at, age, gender, bmi FROM users WHERE user_id=?",
                (user_id,),
            )
            row = cur.fetchone()
            if not row:
                return None
            return {
                "user_id": row[0],
                "name": row[1],
                "email": row[2],
                "phone": row[3] if row[3] else "Not set",
                "role": row[4] or "user",
                "email_verified": bool(row[5]) if row[5] is not None else False,
                "created_at": str(row[6]) if row[6] else "",
                "age": row[7],
                "gender": row[8],
                "bmi": row[9],
            }

def _ensure_admin_seed():
    email = (ADMIN_SEED_EMAIL or "").strip().lower()
    password = (ADMIN_SEED_PASSWORD or "").strip()
    if not email or not password:
        return
    existing = _get_user_by_email(email)
    if not existing:
        name = email.split("@")[0].replace(".", " ").title()
        _create_user(name, email, password, "")
    _set_email_verified(email, True)
    _set_user_role(email, "admin")

def _smtp_configured():
    host = os.getenv("SMTP_HOST", "").strip()
    sender = (os.getenv("SMTP_FROM") or os.getenv("SMTP_USER", "")).strip()
    return bool(host and sender)

def _google_oauth_configured():
    return bool(os.getenv("GOOGLE_CLIENT_ID") and os.getenv("GOOGLE_CLIENT_SECRET"))

def _prime_oauth_session():
    # Establish a lightweight first-party session before starting the OAuth redirect.
    # This makes the initial Google round-trip less likely to lose newly created state.
    if "_oauth_bootstrap" not in session:
        session["_oauth_bootstrap"] = secrets.token_urlsafe(8)

def _oauth_state_serializer():
    return URLSafeSerializer(app.secret_key, salt="google-oauth-state")

def _set_oauth_state_cookie(response, state):
    serializer = _oauth_state_serializer()
    signed = serializer.dumps({"state": state, "ts": _now_ts()})
    secure_flag = request.is_secure
    response.set_cookie(
        "google_oauth_state",
        signed,
        max_age=300,
        httponly=True,
        samesite="Lax",
        secure=secure_flag,
    )

def _get_oauth_state_from_cookie():
    signed = request.cookies.get("google_oauth_state", "")
    if not signed:
        return None
    try:
        data = _oauth_state_serializer().loads(signed)
    except BadSignature:
        return None
    if _now_ts() - int(data.get("ts", 0)) > 300:
        return None
    return data.get("state")

def _send_email(to_email, subject, text_body, html_body=None):
    if not _smtp_configured():
        return False
    host = os.getenv("SMTP_HOST", "").strip()
    port = int(os.getenv("SMTP_PORT", "0") or 0)
    user = os.getenv("SMTP_USER", "").strip()
    password = os.getenv("SMTP_PASSWORD", "").strip()
    sender = (os.getenv("SMTP_FROM") or user).strip()
    use_ssl = os.getenv("SMTP_USE_SSL", "0") == "1"
    use_tls = os.getenv("SMTP_USE_TLS", "1") == "1"
    if port <= 0:
        port = 465 if use_ssl else 587

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(text_body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    try:
        context = ssl.create_default_context()
        if use_ssl:
            with smtplib.SMTP_SSL(host, port, context=context, timeout=10) as server:
                if user and password:
                    server.login(user, password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=10) as server:
                server.ehlo()
                if use_tls:
                    server.starttls(context=context)
                    server.ehlo()
                if user and password:
                    server.login(user, password)
                server.send_message(msg)
        return True
    except Exception as exc:
        app.logger.exception("email_send_failed to=%s error=%s", to_email, exc)
        return False

def _send_email_with_error(to_email, subject, text_body, html_body=None):
    if not _smtp_configured():
        return False, "SMTP not configured."
    host = os.getenv("SMTP_HOST", "").strip()
    port = int(os.getenv("SMTP_PORT", "0") or 0)
    user = os.getenv("SMTP_USER", "").strip()
    password = os.getenv("SMTP_PASSWORD", "").strip()
    sender = (os.getenv("SMTP_FROM") or user).strip()
    use_ssl = os.getenv("SMTP_USE_SSL", "0") == "1"
    use_tls = os.getenv("SMTP_USE_TLS", "1") == "1"
    if port <= 0:
        port = 465 if use_ssl else 587

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(text_body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")

    try:
        context = ssl.create_default_context()
        if use_ssl:
            with smtplib.SMTP_SSL(host, port, context=context, timeout=10) as server:
                if user and password:
                    server.login(user, password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=10) as server:
                server.ehlo()
                if use_tls:
                    server.starttls(context=context)
                    server.ehlo()
                if user and password:
                    server.login(user, password)
                server.send_message(msg)
        return True, ""
    except Exception as exc:
        app.logger.exception("email_send_failed to=%s error=%s", to_email, exc)
        return False, str(exc)

def _send_email_with_attachments(to_email, subject, text_body, attachments):
    if not _smtp_configured():
        return False
    host = os.getenv("SMTP_HOST", "").strip()
    port = int(os.getenv("SMTP_PORT", "0") or 0)
    user = os.getenv("SMTP_USER", "").strip()
    password = os.getenv("SMTP_PASSWORD", "").strip()
    sender = (os.getenv("SMTP_FROM") or user).strip()
    use_ssl = os.getenv("SMTP_USE_SSL", "0") == "1"
    use_tls = os.getenv("SMTP_USE_TLS", "1") == "1"
    if port <= 0:
        port = 465 if use_ssl else 587

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to_email
    msg.set_content(text_body)
    for att in attachments:
        if not att:
            continue
        filename = att.get("filename")
        content = att.get("content")
        maintype = att.get("maintype", "application")
        subtype = att.get("subtype", "octet-stream")
        if filename and content:
            msg.add_attachment(content, maintype=maintype, subtype=subtype, filename=filename)

    try:
        context = ssl.create_default_context()
        if use_ssl:
            with smtplib.SMTP_SSL(host, port, context=context, timeout=10) as server:
                if user and password:
                    server.login(user, password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=10) as server:
                server.ehlo()
                if use_tls:
                    server.starttls(context=context)
                    server.ehlo()
                if user and password:
                    server.login(user, password)
                server.send_message(msg)
        return True
    except Exception as exc:
        app.logger.exception("email_send_failed to=%s error=%s", to_email, exc)
        return False

def _create_email_verification_token(user_id, email):
    token = secrets.token_urlsafe(32)
    expires_at = _now_ts() + VERIFY_TOKEN_TTL_SECONDS
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute(
            "INSERT INTO email_verification_tokens(token, user_id, email, expires_at) VALUES(%s, %s, %s, %s)",
            (token, user_id, email, expires_at),
        )
        mysql.connection.commit()
        cur.close()
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO email_verification_tokens(token, user_id, email, expires_at) VALUES(?, ?, ?, ?)",
                (token, user_id, email, expires_at),
            )
            conn.commit()
    return token

def _consume_email_verification_token(token):
    now = _now_ts()
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute(
            "SELECT user_id, email, expires_at FROM email_verification_tokens WHERE token=%s",
            (token,),
        )
        row = cur.fetchone()
        if not row or int(row[2]) < now:
            cur.execute("DELETE FROM email_verification_tokens WHERE token=%s", (token,))
            mysql.connection.commit()
            cur.close()
            return None
        user_id, email = row[0], row[1]
        cur.execute("DELETE FROM email_verification_tokens WHERE token=%s", (token,))
        mysql.connection.commit()
        cur.close()
        return {"user_id": user_id, "email": email}
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT user_id, email, expires_at FROM email_verification_tokens WHERE token=?",
                (token,),
            )
            row = cur.fetchone()
            if not row or int(row[2]) < now:
                cur.execute("DELETE FROM email_verification_tokens WHERE token=?", (token,))
                conn.commit()
                return None
            user_id, email = row[0], row[1]
            cur.execute("DELETE FROM email_verification_tokens WHERE token=?", (token,))
            conn.commit()
            return {"user_id": user_id, "email": email}

def _create_password_reset_token(user_id):
    token = secrets.token_urlsafe(32)
    expires_at = _now_ts() + RESET_TOKEN_TTL_SECONDS
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute(
            "INSERT INTO password_reset_tokens(token, user_id, expires_at) VALUES(%s, %s, %s)",
            (token, user_id, expires_at),
        )
        mysql.connection.commit()
        cur.close()
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO password_reset_tokens(token, user_id, expires_at) VALUES(?, ?, ?)",
                (token, user_id, expires_at),
            )
            conn.commit()
    return token

def _consume_password_reset_token(token):
    now = _now_ts()
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute(
            "SELECT user_id, expires_at FROM password_reset_tokens WHERE token=%s",
            (token,),
        )
        row = cur.fetchone()
        if not row or int(row[1]) < now:
            cur.execute("DELETE FROM password_reset_tokens WHERE token=%s", (token,))
            mysql.connection.commit()
            cur.close()
            return None
        user_id = row[0]
        cur.execute("DELETE FROM password_reset_tokens WHERE token=%s", (token,))
        mysql.connection.commit()
        cur.close()
        return user_id
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT user_id, expires_at FROM password_reset_tokens WHERE token=?",
                (token,),
            )
            row = cur.fetchone()
            if not row or int(row[1]) < now:
                cur.execute("DELETE FROM password_reset_tokens WHERE token=?", (token,))
                conn.commit()
                return None
            user_id = row[0]
            cur.execute("DELETE FROM password_reset_tokens WHERE token=?", (token,))
            conn.commit()
            return user_id

def _get_password_reset_otp(user_id):
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute(
            "SELECT code_hash, expires_at, sent_at, attempts FROM password_reset_otps WHERE user_id=%s",
            (int(user_id),),
        )
        row = cur.fetchone()
        cur.close()
        if not row:
            return None
        return {"code_hash": row[0], "expires_at": int(row[1]), "sent_at": int(row[2]), "attempts": int(row[3])}
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute(
                "SELECT code_hash, expires_at, sent_at, attempts FROM password_reset_otps WHERE user_id=?",
                (int(user_id),),
            )
            row = cur.fetchone()
            if not row:
                return None
            return {"code_hash": row[0], "expires_at": int(row[1]), "sent_at": int(row[2]), "attempts": int(row[3])}

def _set_password_reset_otp(user_id, code_hash, expires_at, sent_at):
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute(
            """
            INSERT INTO password_reset_otps (user_id, code_hash, expires_at, sent_at, attempts)
            VALUES (%s, %s, %s, %s, 0)
            ON DUPLICATE KEY UPDATE code_hash=VALUES(code_hash), expires_at=VALUES(expires_at), sent_at=VALUES(sent_at), attempts=0
            """,
            (int(user_id), code_hash, int(expires_at), int(sent_at)),
        )
        mysql.connection.commit()
        cur.close()
        return True
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            try:
                cur.execute(
                    """
                    INSERT INTO password_reset_otps (user_id, code_hash, expires_at, sent_at, attempts)
                    VALUES (?, ?, ?, ?, 0)
                    ON CONFLICT(user_id) DO UPDATE SET
                        code_hash=excluded.code_hash,
                        expires_at=excluded.expires_at,
                        sent_at=excluded.sent_at,
                        attempts=0
                    """,
                    (int(user_id), code_hash, int(expires_at), int(sent_at)),
                )
            except sqlite3.Error:
                cur.execute("DELETE FROM password_reset_otps WHERE user_id=?", (int(user_id),))
                cur.execute(
                    "INSERT INTO password_reset_otps (user_id, code_hash, expires_at, sent_at, attempts) VALUES (?, ?, ?, ?, 0)",
                    (int(user_id), code_hash, int(expires_at), int(sent_at)),
                )
            conn.commit()
        return True

def _bump_password_reset_otp_attempts(user_id):
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute("UPDATE password_reset_otps SET attempts=attempts+1 WHERE user_id=%s", (int(user_id),))
        mysql.connection.commit()
        cur.close()
        return True
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute("UPDATE password_reset_otps SET attempts=attempts+1 WHERE user_id=?", (int(user_id),))
            conn.commit()
        return True

def _clear_password_reset_otp(user_id):
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute("DELETE FROM password_reset_otps WHERE user_id=%s", (int(user_id),))
        mysql.connection.commit()
        cur.close()
        return True
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute("DELETE FROM password_reset_otps WHERE user_id=?", (int(user_id),))
            conn.commit()
        return True

def _issue_password_reset_otp(user_id):
    now = _now_ts()
    code = f"{secrets.randbelow(900000) + 100000}"
    code_hash = generate_password_hash(code)
    expires_at = now + 120  # 2 minutes
    _set_password_reset_otp(user_id, code_hash, expires_at, now)
    return code, expires_at, now

def _can_resend_password_reset_otp(user_id):
    rec = _get_password_reset_otp(user_id)
    if not rec:
        return True, 0
    wait = 30 - (_now_ts() - int(rec.get("sent_at", 0)))
    if wait > 0:
        return False, wait
    return True, 0

def _get_admin_summary():
    try:
        cur = mysql.connection.cursor()
        users_count = _count_non_test_users()
        cur.execute("SELECT COUNT(*) FROM prediction_history")
        predictions_count = int(cur.fetchone()[0])
        cur.execute(
            """
            SELECT u.user_id, u.name, u.email, u.phone, u.role, u.email_verified, u.created_at,
                   h.overall_risk, h.generated_at
            FROM users u
            LEFT JOIN prediction_history h
                ON h.history_id = (
                    SELECT h2.history_id
                    FROM prediction_history h2
                    WHERE h2.user_id = u.user_id
                    ORDER BY h2.generated_at DESC, h2.history_id DESC
                    LIMIT 1
                )
            ORDER BY u.created_at DESC, u.user_id DESC
            LIMIT 50
            """
        )
        user_rows = cur.fetchall()
        cur.close()
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            users_count = _count_non_test_users()
            cur.execute("SELECT COUNT(*) FROM prediction_history")
            predictions_count = int(cur.fetchone()[0])
            cur.execute(
                """
                SELECT u.user_id, u.name, u.email, u.phone, u.role, u.email_verified, u.created_at,
                       h.overall_risk, h.generated_at
                FROM users u
                LEFT JOIN prediction_history h
                    ON h.history_id = (
                        SELECT h2.history_id
                        FROM prediction_history h2
                        WHERE h2.user_id = u.user_id
                        ORDER BY datetime(h2.generated_at) DESC, h2.history_id DESC
                        LIMIT 1
                    )
                ORDER BY datetime(u.created_at) DESC, u.user_id DESC
                LIMIT 50
                """
            )
            user_rows = cur.fetchall()
    users = []
    abnormal_users = []
    for r in user_rows:
        if _is_test_user(r[1], r[2]):
            continue
        latest_pct = _parse_risk_pct(r[7])
        users.append(
            {
                "user_id": r[0],
                "name": r[1],
                "email": r[2],
                "phone": r[3] if r[3] else "Not set",
                "role": r[4] or "user",
                "email_verified": bool(r[5]) if r[5] is not None else False,
                "created_at": str(r[6]) if r[6] else "",
                "latest_overall_risk": r[7],
                "latest_generated_at": str(r[8]) if r[8] else "",
            }
        )
        if latest_pct >= 75:
            abnormal_users.append(
                {
                    "user_id": r[0],
                    "name": r[1],
                    "latest_overall_risk": r[7],
                    "latest_generated_at": str(r[8]) if r[8] else "",
                }
            )
    return {
        "users_count": users_count,
        "predictions_count": predictions_count,
        "users": users,
        "abnormal_users": abnormal_users,
        "abnormal_count": len(abnormal_users),
    }

def _update_user_phone(email, phone):
    email = _normalize_email(email)
    try:
        cur = mysql.connection.cursor()
        cur.execute("UPDATE users SET phone=%s WHERE LOWER(email)=LOWER(%s)", (phone, email))
        mysql.connection.commit()
        cur.close()
        return True
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute("UPDATE users SET phone=? WHERE lower(email)=lower(?)", (phone, email))
            conn.commit()
        return True

def _email_used_by_other(email, user_id):
    email = _normalize_email(email)
    try:
        cur = mysql.connection.cursor()
        cur.execute("SELECT user_id FROM users WHERE LOWER(email)=LOWER(%s) AND user_id<>%s", (email, user_id))
        row = cur.fetchone()
        cur.close()
        return row is not None
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute("SELECT user_id FROM users WHERE lower(email)=lower(?) AND user_id<>?", (email, user_id))
            return cur.fetchone() is not None

def _update_user_profile(user_id, name, email, phone):
    email = _normalize_email(email)
    try:
        cur = mysql.connection.cursor()
        try:
            cur.execute(
                "UPDATE users SET name=%s, email=%s, phone=%s WHERE user_id=%s",
                (name, email, phone, user_id),
            )
        except MySQLdb.Error:
            try:
                cur.execute("ALTER TABLE users ADD COLUMN phone VARCHAR(20) NULL")
                cur.execute(
                    "UPDATE users SET name=%s, email=%s, phone=%s WHERE user_id=%s",
                    (name, email, phone, user_id),
                )
            except MySQLdb.Error:
                cur.execute(
                    "UPDATE users SET name=%s, email=%s WHERE user_id=%s",
                    (name, email, user_id),
                )
        mysql.connection.commit()
        cur.close()
        return True
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute(
                "UPDATE users SET name=?, email=?, phone=? WHERE user_id=?",
                (name, email, phone, user_id),
            )
            conn.commit()
        return True

def _create_user(name, email, password, phone):
    email = _normalize_email(email)
    hashed_password = generate_password_hash(password)
    try:
        cur = mysql.connection.cursor()
        try:
            cur.execute(
                "INSERT INTO users(name, email, phone, password) VALUES(%s, %s, %s, %s)",
                (name, email, phone, hashed_password),
            )
        except MySQLdb.Error:
            # Older MySQL schema may not have phone column yet.
            try:
                cur.execute("ALTER TABLE users ADD COLUMN phone VARCHAR(20) NULL")
                cur.execute(
                    "INSERT INTO users(name, email, phone, password) VALUES(%s, %s, %s, %s)",
                    (name, email, phone, hashed_password),
                )
            except MySQLdb.Error:
                cur.execute(
                    "INSERT INTO users(name, email, password) VALUES(%s, %s, %s)",
                    (name, email, hashed_password),
                )
        mysql.connection.commit()
        cur.close()
        return True
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO users(name, email, phone, password) VALUES(?, ?, ?, ?)",
                (name, email, phone, hashed_password),
            )
            conn.commit()
        return True

def _verify_user_password(user_id, password):
    try:
        cur = mysql.connection.cursor()
        cur.execute("SELECT password FROM users WHERE user_id=%s", (user_id,))
        row = cur.fetchone()
        cur.close()
        if not row:
            return False
        stored_password = row[0]
        ok = _password_matches(stored_password, password)
        if ok:
            _upgrade_plain_password_if_needed(user_id, stored_password, password)
        return ok
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute("SELECT password FROM users WHERE user_id=?", (user_id,))
            row = cur.fetchone()
            if not row:
                return False
            stored_password = row[0]
            ok = _password_matches(stored_password, password)
            if ok:
                _upgrade_plain_password_if_needed(user_id, stored_password, password)
            return ok

def _user_has_password(user_id):
    try:
        cur = mysql.connection.cursor()
        cur.execute("SELECT password FROM users WHERE user_id=%s", (user_id,))
        row = cur.fetchone()
        cur.close()
        return bool(row and row[0])
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute("SELECT password FROM users WHERE user_id=?", (user_id,))
            row = cur.fetchone()
            return bool(row and row[0])

def _password_matches(stored_password, input_password):
    if not stored_password:
        return False
    try:
        if check_password_hash(stored_password, input_password):
            return True
    except ValueError:
        pass
    return stored_password == input_password

def _set_user_password_hash(user_id, new_hash):
    try:
        cur = mysql.connection.cursor()
        cur.execute("UPDATE users SET password=%s WHERE user_id=%s", (new_hash, user_id))
        mysql.connection.commit()
        cur.close()
        return True
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute("UPDATE users SET password=? WHERE user_id=?", (new_hash, user_id))
            conn.commit()
        return True

def _upgrade_plain_password_if_needed(user_id, stored_password, input_password):
    if stored_password == input_password:
        _set_user_password_hash(user_id, generate_password_hash(input_password))

def _is_valid_email(email):
    return bool(re.fullmatch(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$", email or ""))

def _normalize_email(email):
    return (email or "").strip().lower()

def _is_test_user(name, email):
    name_val = (name or "").strip().lower()
    email_val = (email or "").strip().lower()
    if not name_val and not email_val:
        return False
    test_markers = ("test", "demo", "example", "dummy", "sample")
    if any(marker in name_val for marker in test_markers):
        return True
    if any(marker in email_val for marker in test_markers):
        return True
    return False

def _clean_phone(phone):
    return re.sub(r"\D", "", phone or "")

def _parse_risk_pct(value):
    try:
        return float(str(value or "0").replace("%", "").strip())
    except ValueError:
        return 0.0

def _count_non_test_users():
    try:
        cur = mysql.connection.cursor()
        cur.execute("SELECT name, email FROM users")
        rows = cur.fetchall()
        cur.close()
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute("SELECT name, email FROM users")
            rows = cur.fetchall()
    count = 0
    for r in rows:
        if _is_test_user(r[0], r[1]):
            continue
        count += 1
    return count

def _create_admin_message(user_id, admin_id, message):
    text = (message or "").strip()
    if not text:
        return False
    now = _now_ts()
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute(
            "INSERT INTO admin_messages(user_id, admin_id, message, created_at) VALUES(%s, %s, %s, %s)",
            (int(user_id), int(admin_id) if admin_id is not None else None, text, now),
        )
        mysql.connection.commit()
        cur.close()
        return True
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute(
                "INSERT INTO admin_messages(user_id, admin_id, message, created_at) VALUES(?, ?, ?, ?)",
                (int(user_id), int(admin_id) if admin_id is not None else None, text, now),
            )
            conn.commit()
        return True

def _get_user_demographics(user_id):
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute("SELECT age, gender, bmi FROM users WHERE user_id=%s", (user_id,))
        row = cur.fetchone()
        cur.close()
        if not row:
            return {"age": None, "gender": None, "bmi": None}
        return {"age": row[0], "gender": row[1], "bmi": row[2]}
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            row = conn.execute(
                "SELECT age, gender, bmi FROM users WHERE user_id=?",
                (user_id,),
            ).fetchone()
            if not row:
                return {"age": None, "gender": None, "bmi": None}
            return {"age": row[0], "gender": row[1], "bmi": row[2]}

def _update_user_demographics(user_id, age, gender, bmi):
    age_val = int(age) if age is not None else None
    gender_val = str(gender) if gender is not None else None
    bmi_val = float(bmi) if bmi is not None else None
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute(
            "UPDATE users SET age=%s, gender=%s, bmi=%s WHERE user_id=%s",
            (age_val, gender_val, bmi_val, int(user_id)),
        )
        mysql.connection.commit()
        cur.close()
        return True
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            conn.execute(
                "UPDATE users SET age=?, gender=?, bmi=? WHERE user_id=?",
                (age_val, gender_val, bmi_val, int(user_id)),
            )
            conn.commit()
        return True

def _get_user_theme(user_id):
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute("SELECT theme FROM users WHERE user_id=%s", (user_id,))
        row = cur.fetchone()
        cur.close()
        return row[0] if row and row[0] else "light"
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            row = conn.execute(
                "SELECT theme FROM users WHERE user_id=?",
                (user_id,),
            ).fetchone()
            return row[0] if row and row[0] else "light"

def _set_user_theme(user_id, theme):
    theme_val = theme if theme in {"light", "dark", "calm", "cinema"} else "light"
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute("UPDATE users SET theme=%s WHERE user_id=%s", (theme_val, int(user_id)))
        mysql.connection.commit()
        cur.close()
        return True
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            conn.execute(
                "UPDATE users SET theme=? WHERE user_id=?",
                (theme_val, int(user_id)),
            )
            conn.commit()
        return True

def _get_user_text_size(user_id):
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute("SELECT text_size FROM users WHERE user_id=%s", (user_id,))
        row = cur.fetchone()
        cur.close()
        return row[0] if row and row[0] else "md"
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            row = conn.execute(
                "SELECT text_size FROM users WHERE user_id=?",
                (user_id,),
            ).fetchone()
            return row[0] if row and row[0] else "md"

def _set_user_text_size(user_id, text_size):
    size_val = text_size if text_size in {"sm", "md", "lg"} else "md"
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute("UPDATE users SET text_size=%s WHERE user_id=%s", (size_val, int(user_id)))
        mysql.connection.commit()
        cur.close()
        return True
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            conn.execute(
                "UPDATE users SET text_size=? WHERE user_id=?",
                (size_val, int(user_id)),
            )
            conn.commit()
        return True

def _get_user_notification_settings(user_id):
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute(
            "SELECT notify_daily, notify_weekly, notify_tips, notify_daily_time FROM users WHERE user_id=%s",
            (user_id,),
        )
        row = cur.fetchone()
        cur.close()
        if not row:
            return {"daily": True, "weekly": False, "tips": False, "daily_time": "08:00"}
        return {
            "daily": bool(row[0]),
            "weekly": bool(row[1]),
            "tips": bool(row[2]),
            "daily_time": row[3] or "08:00",
        }
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            row = conn.execute(
                "SELECT notify_daily, notify_weekly, notify_tips, notify_daily_time FROM users WHERE user_id=?",
                (user_id,),
            ).fetchone()
            if not row:
                return {"daily": True, "weekly": False, "tips": False, "daily_time": "08:00"}
            return {
                "daily": bool(row[0]),
                "weekly": bool(row[1]),
                "tips": bool(row[2]),
                "daily_time": row[3] or "08:00",
            }

def _set_user_notification_settings(user_id, daily, weekly, tips, daily_time):
    daily_val = 1 if daily else 0
    weekly_val = 1 if weekly else 0
    tips_val = 1 if tips else 0
    time_val = daily_time if daily_time else "08:00"
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute(
            "UPDATE users SET notify_daily=%s, notify_weekly=%s, notify_tips=%s, notify_daily_time=%s WHERE user_id=%s",
            (daily_val, weekly_val, tips_val, time_val, int(user_id)),
        )
        mysql.connection.commit()
        cur.close()
        return True
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            conn.execute(
                "UPDATE users SET notify_daily=?, notify_weekly=?, notify_tips=?, notify_daily_time=? WHERE user_id=?",
                (daily_val, weekly_val, tips_val, time_val, int(user_id)),
            )
            conn.commit()
        return True
        return True
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            conn.execute(
                "UPDATE users SET theme=? WHERE user_id=?",
                (theme_val, int(user_id)),
            )
            conn.commit()
        return True
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            conn.execute(
                "UPDATE users SET age=?, gender=?, bmi=? WHERE user_id=?",
                (age_val, gender_val, bmi_val, int(user_id)),
            )
            conn.commit()
        return True
def _get_admin_messages(user_id, limit=10):
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute(
            """
            SELECT message_id, message, created_at, read_at
            FROM admin_messages
            WHERE user_id=%s
            ORDER BY created_at DESC, message_id DESC
            LIMIT %s
            """,
            (int(user_id), int(limit)),
        )
        rows = cur.fetchall()
        cur.execute(
            "SELECT COUNT(*) FROM admin_messages WHERE user_id=%s AND read_at IS NULL",
            (int(user_id),),
        )
        unread = int(cur.fetchone()[0])
        cur.close()
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute(
                """
                SELECT message_id, message, created_at, read_at
                FROM admin_messages
                WHERE user_id=?
                ORDER BY created_at DESC, message_id DESC
                LIMIT ?
                """,
                (int(user_id), int(limit)),
            )
            rows = cur.fetchall()
            cur.execute(
                "SELECT COUNT(*) FROM admin_messages WHERE user_id=? AND read_at IS NULL",
                (int(user_id),),
            )
            unread = int(cur.fetchone()[0])
    messages = [
        {
            "message_id": r[0],
            "message": r[1],
            "created_at": int(r[2]) if r[2] is not None else 0,
            "read_at": int(r[3]) if r[3] is not None else None,
        }
        for r in rows
    ]
    return messages, unread

def _mark_admin_messages_read(user_id):
    now = _now_ts()
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute(
            "UPDATE admin_messages SET read_at=%s WHERE user_id=%s AND read_at IS NULL",
            (now, int(user_id)),
        )
        mysql.connection.commit()
        cur.close()
        return True
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            cur = conn.cursor()
            cur.execute(
                "UPDATE admin_messages SET read_at=? WHERE user_id=? AND read_at IS NULL",
                (now, int(user_id)),
            )
            conn.commit()
        return True

def _notification_sent_today(user_id, notif_key, date_iso):
    with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
        row = conn.execute(
            "SELECT 1 FROM email_notifications WHERE user_id=? AND notif_key=? AND notif_date=?",
            (int(user_id), str(notif_key), str(date_iso)),
        ).fetchone()
        return row is not None

def _mark_notification_sent(user_id, notif_key, date_iso):
    with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
        conn.execute(
            "INSERT OR IGNORE INTO email_notifications(user_id, notif_key, notif_date, created_at) VALUES(?, ?, ?, ?)",
            (int(user_id), str(notif_key), str(date_iso), _now_ts()),
        )
        conn.commit()

def _send_admin_message_email(user_id, message):
    if not _smtp_configured():
        return False
    profile = _get_user_profile_by_id(user_id)
    if not profile:
        return False
    to_email = profile.get("email")
    if not to_email:
        return False
    subject = "New message from SafePulse Admin"
    text_body = (
        "You have a new message from SafePulse Admin.\n\n"
        f"Message:\n{message}\n\n"
        "Log in to your dashboard for details."
    )
    return _send_email(to_email, subject, text_body)

def _send_due_task_email(user_id):
    if not _smtp_configured():
        return False
    profile = _get_user_profile_by_id(user_id)
    if not profile:
        return False
    to_email = profile.get("email")
    if not to_email:
        return False
    tasks = _get_care_plan_tasks(user_id, include_archived=False, limit=200)
    due_today = [t for t in tasks if t["status"] == "pending" and t["due_date"] <= _today_iso()]
    upcoming = [t for t in tasks if t["status"] == "pending" and t["due_date"] > _today_iso()]
    missed = [t for t in tasks if t["status"] == "missed"]
    subject = "SafePulse care plan reminder"
    if due_today:
        task_lines = "\n".join([f"- {t['title']} (due {t['due_date']})" for t in due_today[:6]])
        text_body = (
            "SafePulse Daily Care Plan Reminder\n\n"
            "Tasks due today:\n"
            f"{task_lines}\n\n"
            "Please sign in to mark tasks complete and keep your adherence on track."
        )
    else:
        next_tasks = upcoming[:5]
        next_lines = "\n".join([f"- {t['title']} (due {t['due_date']})" for t in next_tasks]) if next_tasks else "None scheduled yet."
        missed_line = f"Missed tasks: {len(missed)}" if missed else "Missed tasks: 0"
        text_body = (
            "SafePulse Daily Care Plan Check‑in\n\n"
            "No tasks are due today.\n\n"
            "Upcoming tasks:\n"
            f"{next_lines}\n\n"
            f"{missed_line}\n\n"
            "Sign in to review your care plan and update task status."
        )
    return _send_email(to_email, subject, text_body)

def _should_send_daily_reminder(user_id):
    settings = _get_user_notification_settings(user_id)
    if not settings.get("daily"):
        return False
    try:
        target = settings.get("daily_time") or "08:00"
        now = datetime.now()
        target_time = datetime.strptime(target, "%H:%M").time()
        if now.time() < target_time:
            return False
    except Exception:
        pass
    return True

def _week_key(dt=None):
    dt = dt or datetime.now()
    year, week, _ = dt.isocalendar()
    return f"{year}-W{week:02d}"

def _filter_history_last_7_days(items):
    cutoff = datetime.now() - timedelta(days=7)
    filtered = []
    for item in items:
        ts = item.get("generated_at")
        if not ts:
            continue
        try:
            dt = datetime.strptime(str(ts), "%Y-%m-%d %H:%M:%S")
        except Exception:
            try:
                dt = datetime.fromisoformat(str(ts))
            except Exception:
                continue
        if dt >= cutoff:
            filtered.append(item)
    return filtered

def _build_weekly_report_pdf(user_profile, latest, trend_text, total_readings):
    if canvas is None or letter is None:
        return None
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    width, height = letter
    y = height - 60
    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, y, "SafePulse Weekly Health Report")
    y -= 30
    c.setFont("Helvetica", 11)
    c.drawString(50, y, f"Name: {user_profile.get('name','')}")
    y -= 16
    c.drawString(50, y, f"Email: {user_profile.get('email','')}")
    y -= 16
    c.drawString(50, y, f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}")
    y -= 26
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "Summary")
    y -= 18
    c.setFont("Helvetica", 11)
    c.drawString(50, y, f"Latest overall risk: {latest.get('overall_risk','N/A')}")
    y -= 16
    c.drawString(50, y, f"Trend vs previous: {trend_text}")
    y -= 16
    c.drawString(50, y, f"Total readings this week: {total_readings}")
    y -= 26
    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "Notes")
    y -= 18
    c.setFont("Helvetica", 11)
    c.drawString(50, y, "This report is for risk screening support only and is not a diagnosis.")
    c.showPage()
    c.save()
    buffer.seek(0)
    return buffer.read()

def _send_weekly_report_email(user_id):
    if not _smtp_configured():
        return False
    profile = _get_user_profile_by_id(user_id)
    if not profile:
        return False
    to_email = profile.get("email")
    if not to_email:
        return False
    history_items = _get_prediction_history(user_id, limit=200)
    last_week = _filter_history_last_7_days(history_items)
    if not last_week:
        return False
    latest = last_week[0]
    trend = _risk_trend_delta(last_week)
    trend_text = f"{trend:+.1f}%" if trend is not None else "N/A"
    subject = "SafePulse weekly health report"
    text_body = (
        "Your SafePulse weekly report is ready.\n\n"
        f"Latest overall risk: {latest.get('overall_risk', 'N/A')}\n"
        f"Trend vs previous: {trend_text}\n"
        f"Total readings this week: {len(last_week)}\n\n"
        "Log in to view full details and charts."
    )
    pdf_bytes = _build_weekly_report_pdf(profile, latest, trend_text, len(last_week))
    if pdf_bytes:
        return _send_email_with_attachments(
            to_email,
            subject,
            text_body,
            attachments=[{
                "filename": "weekly_report.pdf",
                "content": pdf_bytes,
                "maintype": "application",
                "subtype": "pdf",
            }],
        )
    return _send_email(to_email, subject, text_body + "\n\nPDF attachment unavailable on this server.")

def _send_health_tip_email(user_id):
    if not _smtp_configured():
        return False
    profile = _get_user_profile_by_id(user_id)
    if not profile:
        return False
    to_email = profile.get("email")
    if not to_email:
        return False
    tips = [
        "Aim for a 30-minute walk today to support cardiovascular health.",
        "Swap one sugary drink for water to lower glucose spikes.",
        "Add one fiber-rich food (oats, beans, veggies) to improve metabolic health.",
        "Take 5 minutes to stretch or breathe deeply to reduce stress load.",
    ]
    tip = tips[int(time.time()) % len(tips)]
    subject = "SafePulse health tip"
    text_body = (
        "Quick health tip for today:\n\n"
        f"{tip}\n\n"
        "Log in to SafePulse to track your progress."
    )
    return _send_email(to_email, subject, text_body)

def _get_all_user_ids():
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute("SELECT user_id FROM users WHERE email_verified=1")
        rows = cur.fetchall()
        cur.close()
        return [r[0] for r in rows]
    except MySQLdb.Error:
        with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
            rows = conn.execute("SELECT user_id FROM users WHERE email_verified=1").fetchall()
            return [r[0] for r in rows]

def _run_notification_cycle():
    if not _smtp_configured():
        return
    today_iso = _today_iso()
    week_key = _week_key()
    for user_id in _get_all_user_ids():
        settings = _get_user_notification_settings(user_id)
        if settings.get("daily") and _should_send_daily_reminder(user_id):
            if not _notification_sent_today(user_id, "care_plan_daily", today_iso):
                if _send_due_task_email(user_id):
                    _mark_notification_sent(user_id, "care_plan_daily", today_iso)
        if settings.get("weekly"):
            if not _notification_sent_today(user_id, "weekly_report", week_key):
                if _send_weekly_report_email(user_id):
                    _mark_notification_sent(user_id, "weekly_report", week_key)
        if settings.get("tips"):
            if not _notification_sent_today(user_id, "health_tip", today_iso):
                if _send_health_tip_email(user_id):
                    _mark_notification_sent(user_id, "health_tip", today_iso)

def _start_notification_worker():
    if os.getenv("ENABLE_NOTIFICATION_WORKER", "1") != "1":
        return
    if not _smtp_configured():
        return
    # Avoid double-start under Flask reloader.
    if os.getenv("WERKZEUG_RUN_MAIN") == "true":
        return
    interval_seconds = int(os.getenv("NOTIFICATION_POLL_SECONDS", "900"))
    def loop():
        while True:
            try:
                with app.app_context():
                    _run_notification_cycle()
            except Exception:
                app.logger.exception("notification_worker_failed")
            time.sleep(max(60, interval_seconds))
    t = threading.Thread(target=loop, daemon=True)
    t.start()

def _validate_password(password):
    if len(password or "") < 8:
        return "Password must be at least 8 characters."
    if not re.search(r"[A-Z]", password):
        return "Password must contain at least one uppercase letter."
    if not re.search(r"[a-z]", password):
        return "Password must contain at least one lowercase letter."
    if not re.search(r"\d", password):
        return "Password must contain at least one number."
    return None

def _validate_register_input(name, email, phone, password):
    if not name or len(name.strip()) < 2:
        return "Name must be at least 2 characters."
    if not _is_valid_email(email):
        return "Please enter a valid Gmail/Email address."
    clean_phone = _clean_phone(phone)
    if not (10 <= len(clean_phone) <= 15):
        return "Phone number must contain 10 to 15 digits."
    pwd_error = _validate_password(password)
    if pwd_error:
        return pwd_error
    return None

def _validate_profile_completion(name, phone):
    if name and len(name.strip()) < 2:
        return "Name must be at least 2 characters."
    if phone:
        clean_phone = _clean_phone(phone)
        if not (10 <= len(clean_phone) <= 15):
            return "Phone number must contain 10 to 15 digits."
    return None

def _validate_predict_input(form):
    try:
        age = float(form.get("age", ""))
        bmi = float(form.get("bmi", ""))
        bp = float(form.get("bp", ""))
        glucose = float(form.get("glucose", ""))
    except ValueError:
        return "Please enter valid numeric values."

    if not (1 <= age <= 120):
        return "Age must be between 1 and 120."
    if not (10 <= bmi <= 70):
        return "BMI must be between 10 and 70."
    if not (60 <= bp <= 250):
        return "Blood pressure must be between 60 and 250."
    if not (40 <= glucose <= 500):
        return "Glucose must be between 40 and 500."

    if form.get("gender") not in gender_map:
        return "Please select a valid gender."
    if form.get("activity") not in activity_map:
        return "Please select a valid physical activity level."
    if form.get("smoking") not in smoking_map:
        return "Please select a valid smoking status."
    if form.get("alcohol") not in alcohol_map:
        return "Please select a valid alcohol intake."
    return None

def _save_prediction_snapshot(user_id, payload):
    with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
        conn.execute(
            """
            INSERT INTO prediction_snapshots(user_id, payload, updated_at)
            VALUES(?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET payload=excluded.payload, updated_at=excluded.updated_at
            """,
            (int(user_id), json.dumps(payload), _now_ts()),
        )
        conn.commit()

def _load_prediction_snapshot(user_id):
    with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
        row = conn.execute(
            "SELECT payload FROM prediction_snapshots WHERE user_id=?",
            (int(user_id),),
        ).fetchone()
        if not row:
            return None
        try:
            return json.loads(row[0])
        except (TypeError, json.JSONDecodeError):
            return None

def _build_follow_up_plan(age, bmi, bp, glucose, diabetes_pct, heart_pct, activity, smoking, alcohol):
    actions = [
        {
            "title": "Daily movement target",
            "timeline": "Start today",
            "detail": "Aim for 30 minutes of brisk walking on at least 5 days this week.",
        },
        {
            "title": "Weekly trend check",
            "timeline": "Every 7 days",
            "detail": "Re-check weight, blood pressure, and fasting glucose pattern to track direction.",
        },
    ]

    if bmi >= 27:
        actions.append({
            "title": "Weight-risk reduction",
            "timeline": "Next 30 days",
            "detail": "Target a 1-2% weight drop through portion control and activity consistency.",
        })
    if bp >= 130:
        actions.append({
            "title": "Blood pressure control",
            "timeline": "Within 2 weeks",
            "detail": "Reduce sodium intake and schedule a BP review if repeated readings stay high.",
        })
    if glucose >= 126:
        actions.append({
            "title": "Glucose escalation check",
            "timeline": "Within 7 days",
            "detail": "Book a clinician follow-up for confirmatory blood tests and treatment planning.",
        })
    if smoking != "Never":
        actions.append({
            "title": "Smoking cessation step",
            "timeline": "This week",
            "detail": "Set a quit date and remove daily trigger situations to reduce relapse risk.",
        })
    if alcohol == "Regular":
        actions.append({
            "title": "Alcohol moderation",
            "timeline": "This week",
            "detail": "Keep alcohol-free days and cap total weekly intake.",
        })
    if diabetes_pct >= 50 or heart_pct >= 50:
        actions.insert(0, {
            "title": "Priority clinician review",
            "timeline": "Within 72 hours",
            "detail": "Discuss these risk results with a doctor to align on diagnostics and treatment priorities.",
        })

    return actions[:6]

def _save_emergency_contacts(user_id, doctor_number, friend_number):
    with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
        conn.execute(
            """
            INSERT INTO emergency_contacts(user_id, doctor_number, friend_number, updated_at)
            VALUES(?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                doctor_number=excluded.doctor_number,
                friend_number=excluded.friend_number,
                updated_at=excluded.updated_at
            """,
            (int(user_id), str(doctor_number or "").strip(), str(friend_number or "").strip(), _now_ts()),
        )
        conn.commit()

def _get_emergency_contacts(user_id):
    with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
        row = conn.execute(
            "SELECT doctor_number, friend_number FROM emergency_contacts WHERE user_id=?",
            (int(user_id),),
        ).fetchone()
    if not row:
        return {"doctor_number": "", "friend_number": ""}
    return {
        "doctor_number": row[0] or "",
        "friend_number": row[1] or "",
    }

def _today_iso():
    return datetime.now().strftime("%Y-%m-%d")

def _build_weekly_plan_tasks(age, bmi, bp, glucose, diabetes_pct, heart_pct, activity, smoking, alcohol):
    base_tasks = [
        {
            "title": "Walking routine",
            "detail": "Walk briskly for 30 minutes on at least 5 days this week.",
            "category": "activity",
            "frequency": "daily",
            "due_in_days": 1,
        },
        {
            "title": "Diet quality check",
            "detail": "Use high-fiber, low-sugar meals and avoid sugary drinks for 6 of 7 days.",
            "category": "diet",
            "frequency": "daily",
            "due_in_days": 1,
        },
    ]

    if bp >= 130:
        base_tasks.append({
            "title": "Blood pressure check",
            "detail": "Record BP at least 2 times this week and compare trend.",
            "category": "bp",
            "frequency": "weekly",
            "due_in_days": 3,
        })
    if glucose >= 110:
        base_tasks.append({
            "title": "Glucose check",
            "detail": "Record fasting glucose 1-2 times this week and note meal patterns.",
            "category": "glucose",
            "frequency": "weekly",
            "due_in_days": 4,
        })
    if smoking != "Never":
        base_tasks.append({
            "title": "Quit-smoking step",
            "detail": "Set a quit date and avoid top trigger situations every day this week.",
            "category": "smoking",
            "frequency": "daily",
            "due_in_days": 1,
        })
    if alcohol == "Regular":
        base_tasks.append({
            "title": "Alcohol-free days",
            "detail": "Keep at least 4 alcohol-free days this week.",
            "category": "alcohol",
            "frequency": "weekly",
            "due_in_days": 5,
        })

    review_days = 7 if (diabetes_pct >= 60 or heart_pct >= 60) else 14
    base_tasks.append({
        "title": "Re-predict review",
        "detail": f"Run prediction again in {review_days} days and compare your trend.",
        "category": "review",
        "frequency": "weekly",
        "due_in_days": review_days,
    })
    return base_tasks[:8]

def _save_care_plan_tasks(user_id, tasks):
    now_ts = _now_ts()
    today = _today_iso()
    with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
        # Keep existing pending tasks; only replace pending review tasks to avoid duplicate re-predict reminders.
        conn.execute(
            "UPDATE care_plan_tasks SET status='archived' WHERE user_id=? AND status='pending' AND category='review'",
            (int(user_id),),
        )
        for task in tasks:
            due_date = (datetime.now() + timedelta(days=int(task.get("due_in_days", 1)))).strftime("%Y-%m-%d")
            exists = conn.execute(
                """
                SELECT 1
                FROM care_plan_tasks
                WHERE user_id=? AND title=? AND category=? AND status='pending' AND due_date>=?
                LIMIT 1
                """,
                (int(user_id), task.get("title", ""), task.get("category", "general"), today),
            ).fetchone()
            if exists:
                continue
            conn.execute(
                """
                INSERT INTO care_plan_tasks(user_id, title, detail, category, frequency, due_date, status, created_at)
                VALUES(?, ?, ?, ?, ?, ?, 'pending', ?)
                """,
                (
                    int(user_id),
                    task.get("title", ""),
                    task.get("detail", ""),
                    task.get("category", "general"),
                    task.get("frequency", "weekly"),
                    due_date,
                    now_ts,
                ),
            )
        conn.commit()

def _mark_overdue_tasks_as_missed(user_id):
    with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
        conn.execute(
            """
            UPDATE care_plan_tasks
            SET status='missed'
            WHERE user_id=? AND status='pending' AND due_date < ?
            """,
            (int(user_id), _today_iso()),
        )
        conn.commit()

def _get_care_plan_tasks(user_id, include_archived=False, limit=20):
    _mark_overdue_tasks_as_missed(user_id)
    with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
        cur = conn.cursor()
        if include_archived:
            cur.execute(
                """
                SELECT task_id, title, detail, category, frequency, due_date, status, created_at, completed_at
                FROM care_plan_tasks
                WHERE user_id=?
                ORDER BY due_date ASC, task_id DESC
                LIMIT ?
                """,
                (int(user_id), int(limit)),
            )
        else:
            cur.execute(
                """
                SELECT task_id, title, detail, category, frequency, due_date, status, created_at, completed_at
                FROM care_plan_tasks
                WHERE user_id=? AND status<>'archived'
                ORDER BY due_date ASC, task_id DESC
                LIMIT ?
                """,
                (int(user_id), int(limit)),
            )
        rows = cur.fetchall()
    items = []
    for row in rows:
        items.append(
            {
                "task_id": row[0],
                "title": row[1],
                "detail": row[2],
                "category": row[3],
                "frequency": row[4],
                "due_date": row[5],
                "status": row[6],
                "created_at": row[7],
                "completed_at": row[8],
            }
        )
    return items

def _set_care_task_status(user_id, task_id, status):
    if status not in {"completed", "missed", "pending"}:
        return
    completed_at = _now_ts() if status == "completed" else None
    with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
        conn.execute(
            """
            UPDATE care_plan_tasks
            SET status=?, completed_at=?
            WHERE task_id=? AND user_id=?
            """,
            (status, completed_at, int(task_id), int(user_id)),
        )
        conn.commit()

def _care_plan_stats(user_id):
    _mark_overdue_tasks_as_missed(user_id)
    tasks = _get_care_plan_tasks(user_id, include_archived=False, limit=200)
    total = len(tasks)
    completed = sum(1 for t in tasks if t["status"] == "completed")
    missed = sum(1 for t in tasks if t["status"] == "missed")
    pending = sum(1 for t in tasks if t["status"] == "pending")
    adherence = round((completed / total) * 100, 1) if total else 0.0
    return {
        "total": total,
        "completed": completed,
        "missed": missed,
        "pending": pending,
        "adherence": adherence,
    }

def _risk_trend_delta(history_items):
    if len(history_items) < 2:
        return None
    try:
        current = float(str(history_items[0].get("overall_risk", "0")).replace("%", ""))
        previous = float(str(history_items[1].get("overall_risk", "0")).replace("%", ""))
        return round(current - previous, 1)
    except (ValueError, TypeError):
        return None

def _build_reminder_nudges(user_id, history_items, current_overall_pct):
    tasks = _get_care_plan_tasks(user_id, include_archived=False, limit=30)
    due_today = [t for t in tasks if t["status"] == "pending" and t["due_date"] <= _today_iso()]
    missed = [t for t in tasks if t["status"] == "missed"]
    reminders = []
    if due_today:
        reminders.append(f"{len(due_today)} care-plan task(s) due today.")
    if missed:
        reminders.append(f"{len(missed)} missed task(s). Update them to keep your adherence score healthy.")
    next_review = next((t for t in tasks if t["category"] == "review" and t["status"] == "pending"), None)
    if next_review:
        reminders.append(f"Re-predict reminder: due on {next_review['due_date']}.")
    delta = _risk_trend_delta(history_items)
    if delta is not None:
        if delta > 0:
            reminders.append(f"Overall risk increased by {delta:.1f}% vs previous reading.")
        elif delta < 0:
            reminders.append(f"Overall risk improved by {abs(delta):.1f}% vs previous reading.")
    if current_overall_pct >= 70:
        reminders.append("High risk alert: open Emergency Context and contact care support now.")
    return reminders[:6]

_init_sqlite_auth_db()
with app.app_context():
    _ensure_admin_seed()
    _start_notification_worker()

# Load models
model = pickle.load(open("health_model.pkl", "rb"))
try:
    heart_model = pickle.load(open("heart_model.pkl", "rb"))
except Exception:
    heart_model = None

# Must match train_model.py exactly: Male=1, Female=0
gender_map = {"Male": 1, "Female": 0}

# Maps must match training preprocessing
activity_map = {
    "Low": 0,
    "Moderate": 1,
    "High": 2
}

smoking_map = {
    "Current": 2,
    "Former": 1,
    "Never": 0
}

alcohol_map = {
    "Regular": 2,
    "Occasional": 1,
    "Never": 0
}

def _age_to_category(a):
    a = int(a)
    if a < 25:
        return "18-24"
    if a < 30:
        return "25-29"
    if a < 35:
        return "30-34"
    if a < 40:
        return "35-39"
    if a < 45:
        return "40-44"
    if a < 50:
        return "45-49"
    if a < 55:
        return "50-54"
    if a < 60:
        return "55-59"
    if a < 65:
        return "60-64"
    if a < 70:
        return "65-69"
    if a < 75:
        return "70-74"
    if a < 80:
        return "75-79"
    return "80 or older"

def _build_heart_model_input(gender, age, activity, bmi, smoking, alcohol, physical_health):
    age_categories = [
        "18-24", "25-29", "30-34", "35-39", "40-44", "45-49",
        "50-54", "55-59", "60-64", "65-69", "70-74", "75-79", "80 or older"
    ]
    age_encoder = LabelEncoder()
    age_encoder.fit(age_categories)
    age_cat_encoded = age_encoder.transform([_age_to_category(age)])[0]
    return pd.DataFrame([{
        "BMI": float(bmi),
        "Smoking": 1 if smoking > 0 else 0,
        "AlcoholDrinking": 1 if alcohol != 0 else 0,
        "PhysicalHealth": float(physical_health),
        "Sex": gender,
        "AgeCategory": age_cat_encoded,
        "PhysicalActivity": 1 if activity >= 1 else 0,
    }])

def _estimate_physical_health_days(bp, glucose, bmi, smoking):
    days = 0.0
    if bmi >= 30:
        days += 2.0
    elif bmi >= 27:
        days += 1.0
    if bp >= 160:
        days += 4.0
    elif bp >= 140:
        days += 3.0
    elif bp >= 130:
        days += 1.5
    if glucose >= 200:
        days += 4.0
    elif glucose >= 160:
        days += 2.5
    elif glucose >= 126:
        days += 1.5
    if smoking > 0:
        days += 2.0
    return max(0.0, min(30.0, days))

def _clinical_heart_risk_pct(age, bmi, bp, glucose, smoking, activity, alcohol):
    score = 4.0
    if age >= 70:
        score += 24.0
    elif age >= 60:
        score += 19.0
    elif age >= 50:
        score += 13.0
    elif age >= 40:
        score += 8.0
    elif age >= 30:
        score += 3.0

    if bmi >= 35:
        score += 12.0
    elif bmi >= 30:
        score += 8.0
    elif bmi >= 27:
        score += 4.0

    if bp >= 180:
        score += 28.0
    elif bp >= 160:
        score += 21.0
    elif bp >= 140:
        score += 14.0
    elif bp >= 130:
        score += 7.0

    if glucose >= 220:
        score += 18.0
    elif glucose >= 180:
        score += 13.0
    elif glucose >= 140:
        score += 8.0
    elif glucose >= 126:
        score += 5.0

    if smoking > 0:
        score += 12.0
    if alcohol >= 2:
        score += 4.0
    elif alcohol == 1:
        score += 2.0
    if activity <= 0:
        score += 7.0
    elif activity == 1:
        score += 2.0
    else:
        score -= 3.0

    return max(1.0, min(95.0, score))

def _predict_heart_risk_pct(gender, age, activity, glucose, bp, bmi, smoking, alcohol):
    physical_health = _estimate_physical_health_days(bp, glucose, bmi, smoking)
    model_pct = None
    if heart_model is not None:
        try:
            heart_input = _build_heart_model_input(gender, age, activity, bmi, smoking, alcohol, physical_health)
            model_pct = float(heart_model.predict_proba(heart_input)[0][1] * 100)
        except Exception:
            model_pct = None
    clinical_pct = _clinical_heart_risk_pct(age, bmi, bp, glucose, smoking, activity, alcohol)
    if model_pct is None:
        return round(clinical_pct, 1)
    heart_pct = (model_pct * 0.65) + (clinical_pct * 0.35)
    return round(max(1.0, min(95.0, heart_pct)), 1)

def _predict_risk_metrics(raw_gender, age, raw_activity, glucose, bp, bmi, raw_smoking, raw_alcohol):
    gender = gender_map.get(raw_gender, 0)
    activity = activity_map.get(raw_activity, 0)
    smoking = smoking_map.get(raw_smoking, 0)
    alcohol = alcohol_map.get(raw_alcohol, 0)

    data = pd.DataFrame([{
        "Gender": gender,
        "Age": float(age),
        "Physical Activity": activity,
        "Glucose": float(glucose),
        "Blood Pressure": float(bp),
        "BMI": float(bmi),
        "Smoking Status": smoking,
        "Alcohol Intake": alcohol,
    }])

    diabetes_pct = 0.0
    try:
        diabetes_pct = float(model.predict_proba(data)[0][1] * 100)
    except Exception:
        diabetes_pct = 0.0

    heart_pct = _predict_heart_risk_pct(gender, age, activity, glucose, bp, bmi, smoking, alcohol)

    overall_pct = (diabetes_pct + heart_pct) / 2
    return {
        "diabetes_pct": round(diabetes_pct, 1),
        "heart_pct": round(heart_pct, 1),
        "overall_pct": round(overall_pct, 1),
    }

def _build_what_if_action_rankings(pred):
    if not pred:
        return []
    baseline = float(pred.get("overall_risk_pct", 0))
    age = pred.get("age")
    gender = pred.get("gender")
    glucose = pred.get("glucose")
    bp = pred.get("bp")
    bmi = pred.get("bmi")
    activity = pred.get("activity")
    smoking = pred.get("smoking")
    alcohol = pred.get("alcohol")

    candidates = []
    if activity != "High":
        candidates.append(("Increase activity to High", {"activity": "High", "smoking": smoking, "alcohol": alcohol}))
    if smoking != "Never":
        candidates.append(("Quit smoking (set to Never)", {"activity": activity, "smoking": "Never", "alcohol": alcohol}))
    if alcohol != "Never":
        candidates.append(("Stop alcohol (set to Never)", {"activity": activity, "smoking": smoking, "alcohol": "Never"}))
    if not candidates:
        candidates.append(("Maintain current healthy habits", {"activity": activity, "smoking": smoking, "alcohol": alcohol}))

    ranked = []
    for label, c in candidates:
        sim = _predict_risk_metrics(gender, age, c["activity"], glucose, bp, bmi, c["smoking"], c["alcohol"])
        improvement = round(baseline - sim["overall_pct"], 1)
        ranked.append({
            "action": label,
            "new_overall_pct": sim["overall_pct"],
            "improvement_pct": improvement,
        })
    ranked.sort(key=lambda x: x["improvement_pct"], reverse=True)
    return ranked[:3]

def _build_store_recommendations(pred):
    if not pred:
        return []

    age = float(pred.get("age", 0) or 0)
    bmi = float(pred.get("bmi", 0) or 0)
    bp = float(pred.get("bp", 0) or 0)
    glucose = float(pred.get("glucose", 0) or 0)
    activity = str(pred.get("activity", "Moderate"))
    smoking = str(pred.get("smoking", "Never"))
    overall_risk = float(pred.get("overall_risk_pct", 0) or 0)

    recs = []

    def add_item(name, reason, query, image_file, image_url, image_exact):
        recs.append(
            {
                "name": name,
                "reason": reason,
                "amazon_url": f"https://www.amazon.in/s?k={quote_plus(query)}",
                "image": image_file,
                "image_url": image_url,
                "image_exact": image_exact,
            }
        )

    if bp >= 130:
        add_item(
            "Digital Blood Pressure Monitor",
            "Your blood pressure is elevated. Home BP tracking can improve follow-up decisions.",
            "upper arm digital blood pressure monitor",
            "store/bp-monitor.svg",
            "https://cdn.pixabay.com/photo/2018/06/11/01/09/blood-pressure-monitor-3467664_1280.jpg",
            "store/exact/bp-monitor.jpg",
        )
    if glucose >= 110:
        add_item(
            "Glucometer Kit",
            "Your glucose is above ideal range. Regular fasting checks help monitor trend.",
            "glucometer test strips kit",
            "store/glucometer.svg",
            "https://cdn.pixabay.com/photo/2021/02/03/09/01/glucometer-5977165_1280.jpg",
            "store/exact/glucometer.jpg",
        )
    if bmi >= 27 or activity == "Low":
        add_item(
            "Fitness Band / Pedometer",
            "Increasing daily steps is one of the highest-impact risk reducers for your profile.",
            "fitness band step counter",
            "store/fitness-band.svg",
            "https://cdn.pixabay.com/photo/2021/11/03/05/33/fitness-band-6764739_1280.jpg",
            "store/exact/fitness-band.jpg",
        )
        add_item(
            "Resistance Bands",
            "Simple strength training at home can improve metabolic health and weight trend.",
            "resistance bands workout set",
            "store/resistance-bands.svg",
            "https://cdn.pixabay.com/photo/2021/06/28/13/53/resistance-bands-6371695_1280.jpg",
            "store/exact/resistance-bands.jpg",
        )
    if smoking != "Never":
        add_item(
            "Nicotine Replacement Support",
            "Smoking contributes strongly to your risk profile. Quit support tools can help reduce relapse.",
            "nicotine replacement gum",
            "store/nicotine-support.svg",
            "https://commons.wikimedia.org/wiki/Special:FilePath/Stingfree%20nicotine%20pouches.png",
            "store/exact/nicotine-support.jpg",
        )
    if overall_risk >= 50 or age >= 45:
        add_item(
            "Weekly Pill Organizer",
            "A structured routine helps improve adherence to daily health habits or medications.",
            "weekly pill organizer box",
            "store/pill-organizer.svg",
            "https://commons.wikimedia.org/wiki/Special:FilePath/Pill%20Organizer%20With%20Vitamins%20And%20Medicines.jpg",
            "store/exact/pill-organizer.jpg",
        )

    if not recs:
        add_item(
            "General Wellness Starter Kit",
            "Your profile is relatively controlled. Focus on maintenance and prevention habits.",
            "healthy lifestyle starter kit water bottle yoga mat",
            "store/wellness-kit.svg",
            "https://pikwizard.com/pw/medium/67eb61e0b27aa53e66262bf3e820e843.jpg",
            "store/exact/wellness-kit.jpg",
        )

    return recs[:6]

def _get_latest_risks(pred, history_items):
    latest_diabetes = None
    latest_heart = None
    latest_overall = None
    latest_timestamp = None

    if pred:
        latest_diabetes = round(float(pred.get("diabetes_risk_pct", 0)), 1)
        latest_heart = round(float(pred.get("heart_risk_pct", 0)), 1)
        latest_overall = round(float(pred.get("overall_risk_pct", 0)), 1)
        latest_timestamp = pred.get("generated_at")
    elif history_items:
        try:
            latest_overall = float(str(history_items[0].get("overall_risk", "0")).replace("%", ""))
        except (ValueError, TypeError):
            latest_overall = None

    return latest_diabetes, latest_heart, latest_overall, latest_timestamp

def _get_trend_info(history_items):
    trend_direction = "neutral"
    trend_label = "No trend yet"

    if len(history_items) >= 2:
        try:
            current = float(str(history_items[0].get("overall_risk", "0")).replace("%", ""))
            previous = float(str(history_items[1].get("overall_risk", "0")).replace("%", ""))
            delta_value = round(current - previous, 1)
            if delta_value < 0:
                trend_direction = "better"
                trend_label = f"{abs(delta_value):.1f}% better than previous"
            elif delta_value > 0:
                trend_direction = "worse"
                trend_label = f"{delta_value:.1f}% higher than previous"
            else:
                trend_label = "Same as previous"
        except (ValueError, TypeError):
            pass

    return trend_direction, trend_label

def _build_chat_context(user_id):
    pred = session.get("prediction_data") or _load_prediction_snapshot(user_id)
    history_items = _get_prediction_history(user_id, limit=20)
    latest_summary = {}
    if pred:
        latest_summary = {
            "age": pred.get("age"),
            "gender": pred.get("gender"),
            "bmi": pred.get("bmi"),
            "bp": pred.get("bp"),
            "glucose": pred.get("glucose"),
            "activity": pred.get("activity"),
            "smoking": pred.get("smoking"),
            "alcohol": pred.get("alcohol"),
            "diabetes_risk_pct": pred.get("diabetes_risk_pct"),
            "heart_risk_pct": pred.get("heart_risk_pct"),
            "overall_risk_pct": pred.get("overall_risk_pct"),
            "generated_at": pred.get("generated_at"),
        }
    history_compact = []
    for item in history_items:
        history_compact.append({
            "age": item.get("age"),
            "gender": item.get("gender"),
            "diabetes_risk": item.get("diabetes_risk"),
            "heart_risk": item.get("heart_risk"),
            "overall_risk": item.get("overall_risk"),
            "generated_at": item.get("generated_at"),
        })
    return latest_summary, history_compact

def _build_chat_system_prompt(user_id):
    latest_summary, history_compact = _build_chat_context(user_id)
    prompt = [
        "You are SafePulse Health Assistant.",
        "Provide concise, practical wellness guidance based on the user's health risk data.",
        "Do not provide a medical diagnosis. Encourage consulting a clinician for medical decisions.",
        "If the user mentions severe symptoms or emergency signs, advise seeking urgent medical care.",
        "",
        "Latest prediction summary:",
        json.dumps(latest_summary, ensure_ascii=False),
        "",
        "Prediction history (most recent first):",
        json.dumps(history_compact, ensure_ascii=False),
    ]
    return "\n".join(prompt)

def _extract_response_text(payload):
    if isinstance(payload, dict):
        if payload.get("output_text"):
            return str(payload.get("output_text"))
        output = payload.get("output", [])
        texts = []
        for item in output:
            if item.get("type") == "message":
                for block in item.get("content", []):
                    if block.get("type") in ("output_text", "text"):
                        texts.append(block.get("text", ""))
        return "\n".join([t for t in texts if t]).strip()
    return ""

def _gemini_generate(system_prompt, contents, model_name):
    payload = json.dumps({
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": contents,
    }).encode("utf-8")
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent",
        data=payload,
        headers={
            "Content-Type": "application/json",
            "x-goog-api-key": GEMINI_API_KEY,
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))

def _is_emergency_ready(emergency_contacts):
    doctor_number = str(emergency_contacts.get("doctor_number", "")).strip()
    friend_number = str(emergency_contacts.get("friend_number", "")).strip()
    return bool(doctor_number and friend_number)

@app.route("/")
def home():
    if "user_id" not in session:
        _prime_oauth_session()
        return render_template("start.html")
    if _smtp_configured():
        today_iso = _today_iso()
        user_id = session["user_id"]
        notify_settings = _get_user_notification_settings(user_id)
        if notify_settings.get("daily") and _should_send_daily_reminder(user_id):
            if not _notification_sent_today(user_id, "care_plan_daily", today_iso):
                sent = _send_due_task_email(user_id)
                if sent:
                    _mark_notification_sent(user_id, "care_plan_daily", today_iso)
        if notify_settings.get("weekly"):
            week_key = _week_key()
            if not _notification_sent_today(user_id, "weekly_report", week_key):
                sent = _send_weekly_report_email(user_id)
                if sent:
                    _mark_notification_sent(user_id, "weekly_report", week_key)
        if notify_settings.get("tips"):
            if not _notification_sent_today(user_id, "health_tip", today_iso):
                sent = _send_health_tip_email(user_id)
                if sent:
                    _mark_notification_sent(user_id, "health_tip", today_iso)
    simple_mode = request.args.get("simple", "0") == "1"
    pred = session.get("prediction_data") or _load_prediction_snapshot(session["user_id"])
    history_items = _get_prediction_history(session["user_id"], limit=20)
    emergency_contacts = _get_emergency_contacts(session["user_id"])
    passkey_set = _user_has_password(session["user_id"])
    care_plan_all = _get_care_plan_tasks(session["user_id"], include_archived=False, limit=200)
    care_plan_tasks = [t for t in care_plan_all if t["status"] != "completed"][:3]
    care_plan_stats = _care_plan_stats(session["user_id"])

    latest_diabetes, latest_heart, latest_overall, latest_timestamp = _get_latest_risks(pred, history_items)
    trend_direction, trend_label = _get_trend_info(history_items)
    emergency_ready = _is_emergency_ready(emergency_contacts)
    return render_template(
        "home.html",
        user_name=session.get("user_name", ""),
        user_email=session.get("user_email", "Not set"),
        user_phone=session.get("user_phone", "Not set"),
        latest_diabetes=latest_diabetes,
        latest_heart=latest_heart,
        latest_overall=latest_overall,
        latest_timestamp=latest_timestamp,
        trend_direction=trend_direction,
        trend_label=trend_label,
        emergency_ready=emergency_ready,
        simple_mode=simple_mode,
        passkey_set=passkey_set,
        care_plan_tasks=care_plan_tasks,
        care_plan_stats=care_plan_stats,
        lang=_get_lang(),
    )

@app.route("/start")
def start():
    if "user_id" in session:
        return redirect(url_for("home"))
    _prime_oauth_session()
    return render_template("start.html")

@app.route("/home")
def home_alias():
    return home()

@app.route("/care_plan")
def care_plan():
    if "user_id" not in session:
        return redirect(url_for("login"))
    tasks = _get_care_plan_tasks(session["user_id"], include_archived=False, limit=200)
    missed_tasks = [t for t in tasks if t.get("status") == "missed"]
    return render_template(
        "care_plan.html",
        tasks=tasks,
        missed_tasks=missed_tasks,
        user_name=session.get("user_name", ""),
        user_email=session.get("user_email", "Not set"),
        user_phone=session.get("user_phone", "Not set"),
        care_plan_stats=_care_plan_stats(session["user_id"]),
    )

@app.route("/store")
def store():
    if "user_id" not in session:
        return redirect(url_for("login"))
    pred = session.get("prediction_data") or _load_prediction_snapshot(session["user_id"])
    store_recommendations = _build_store_recommendations(pred)
    return render_template(
        "store.html",
        user_name=session.get("user_name", ""),
        user_email=session.get("user_email", "Not set"),
        user_phone=session.get("user_phone", "Not set"),
        store_recommendations=store_recommendations,
        lang=_get_lang(),
    )

@app.route("/chat")
def chat():
    if "user_id" not in session:
        return redirect(url_for("login"))
    latest_summary, history_compact = _build_chat_context(session["user_id"])
    return render_template(
        "chat.html",
        user_name=session.get("user_name", ""),
        latest_summary=latest_summary,
        history_compact=history_compact,
    )

@app.route("/chat/message", methods=["POST"])
@rate_limit("chat_message", limit=20, window_seconds=300)
def chat_message():
    if "user_id" not in session:
        return jsonify({"ok": False, "message": "Login required"}), 401
    if not GEMINI_API_KEY:
        return jsonify({"ok": False, "message": "Gemini API key not configured."}), 500
    data = request.get_json(silent=True) or {}
    user_message = (data.get("message") or "").strip()
    if not user_message:
        return jsonify({"ok": False, "message": "Message is required."}), 400

    chat_history = session.get("chat_history") or []
    chat_history = chat_history[-12:]

    system_prompt = _build_chat_system_prompt(session["user_id"])
    contents = []
    for item in chat_history:
        role = item.get("role")
        content = item.get("content", "")
        if role in ("user", "assistant") and content:
            contents.append({
                "role": "user" if role == "user" else "model",
                "parts": [{"text": content}],
            })
    contents.append({
        "role": "user",
        "parts": [{"text": user_message}],
    })

    models_to_try = [GEMINI_MODEL] + [m for m in GEMINI_FALLBACK_MODELS if m != GEMINI_MODEL]
    response_payload = None
    last_error = None
    for model_name in models_to_try:
        for attempt in range(3):
            try:
                response_payload = _gemini_generate(system_prompt, contents, model_name)
                last_error = None
                break
            except urllib.error.HTTPError as e:
                try:
                    err = e.read().decode("utf-8")
                except Exception:
                    err = str(e)
                app.logger.error("chat_http_error %s", err)
                last_error = (e.code, err)
                # Retry on 503 with backoff, otherwise stop this model.
                if e.code == 503 and attempt < 2:
                    time.sleep(0.6 * (attempt + 1))
                    continue
                break
            except urllib.error.URLError:
                last_error = ("url", "Unable to reach chat service.")
                break
        if response_payload:
            break

    if response_payload is None:
        if last_error and last_error[0] == "url":
            return jsonify({"ok": False, "message": "Unable to reach chat service."}), 502
        friendly_message = "Chat service error."
        detail = ""
        if last_error and isinstance(last_error[0], int):
            code, err = last_error
            detail = f"HTTP {code}: {err}"
            try:
                err_json = json.loads(err)
                err_msg = (err_json.get("error") or {}).get("message")
                if err_msg:
                    friendly_message = err_msg
            except Exception:
                pass
        return jsonify({"ok": False, "message": friendly_message, "detail": detail}), 502

    assistant_text = ""
    try:
        candidates = response_payload.get("candidates", [])
        if candidates:
            parts = candidates[0].get("content", {}).get("parts", [])
            assistant_text = "\n".join([p.get("text", "") for p in parts if p.get("text")]).strip()
    except Exception:
        assistant_text = ""
    if not assistant_text:
        assistant_text = "I could not generate a response. Please try again."

    chat_history.append({"role": "user", "content": user_message})
    chat_history.append({"role": "assistant", "content": assistant_text})
    session["chat_history"] = chat_history[-20:]

    return jsonify({"ok": True, "reply": assistant_text})

@app.route("/set_language/<lang>")
def set_language(lang):
    session["lang"] = "en"
    return redirect(request.referrer or url_for("home"))

@app.route("/set_theme/<theme>")
def set_theme(theme):
    theme_val = theme if theme in {"light", "dark", "calm", "cinema"} else "light"
    session["theme"] = theme_val
    if "user_id" in session:
        _set_user_theme(session["user_id"], theme_val)
    return redirect(request.referrer or url_for("home"))

@app.route("/predict_form")
def predict_form():
    guest_mode = "user_id" not in session
    demographics = _get_user_demographics(session["user_id"]) if not guest_mode else {}
    lang = _get_lang()
    return render_template(
        "predict_form.html",
        user_name=session.get("user_name", "Guest") if guest_mode else session.get("user_name", ""),
        user_email=session.get("user_email", "Not set") if not guest_mode else "Guest",
        user_phone=session.get("user_phone", "Not set") if not guest_mode else "Not set",
        prefill_age=None if guest_mode else demographics.get("age"),
        prefill_gender=None if guest_mode else demographics.get("gender"),
        prefill_bmi=None if guest_mode else demographics.get("bmi"),
        error=None,
        form_data={},
        medical_disclaimer=_tr("disclaimer", lang),
        bmi_hint=_tr("bmi_hint", lang),
        bp_hint=_tr("bp_hint", lang),
        glucose_hint=_tr("glucose_hint", lang),
        lang=lang,
        guest_mode=guest_mode,
    )

@app.route("/verify_call_password", methods=["POST"])
@rate_limit("verify_call_password", limit=8, window_seconds=300)
def verify_call_password():
    if "user_id" not in session:
        return jsonify({"ok": False, "message": "Login required"}), 401
    password = (request.json or {}).get("password", "")
    if not password:
        return jsonify({"ok": False, "message": "Password is required"}), 400
    valid = _verify_user_password(session["user_id"], password)
    if not valid:
        return jsonify({"ok": False, "message": "Incorrect password"}), 403
    return jsonify({"ok": True})

@app.route("/set_passkey", methods=["POST"])
@rate_limit("set_passkey", limit=6, window_seconds=300)
def set_passkey():
    if "user_id" not in session:
        return jsonify({"ok": False, "message": "Login required"}), 401
    payload = request.json or {}
    current = payload.get("current_passkey", "")
    new = payload.get("new_passkey", "")
    confirm = payload.get("confirm_passkey", "")
    if not new:
        return jsonify({"ok": False, "message": "Password is required."}), 400
    if new != confirm:
        return jsonify({"ok": False, "message": "Passwords do not match."}), 400
    pwd_error = _validate_password(new)
    if pwd_error:
        return jsonify({"ok": False, "message": pwd_error}), 400
    if _user_has_password(session["user_id"]):
        if not current:
            return jsonify({"ok": False, "message": "Current password is required."}), 400
        if not _verify_user_password(session["user_id"], current):
            return jsonify({"ok": False, "message": "Current password is incorrect."}), 403
    _set_user_password_hash(session["user_id"], generate_password_hash(new))
    return jsonify({"ok": True, "message": "Password updated."})

@app.route("/emergency")
def emergency():
    if "user_id" not in session:
        return redirect(url_for("login"))
    return render_template(
        "emergency.html",
        user_name=session.get("user_name", ""),
        user_email=session.get("user_email", "Not set"),
        user_phone=session.get("user_phone", "Not set"),
    )

@app.route("/emergency_context", methods=["GET", "POST"])
def emergency_context():
    if "user_id" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":
        doctor_number = request.form.get("doctor_number", "").strip()
        friend_number = request.form.get("friend_number", "").strip()
        _save_emergency_contacts(session["user_id"], doctor_number, friend_number)
        return redirect(url_for("emergency_context"))

    pred = session.get("prediction_data") or _load_prediction_snapshot(session["user_id"])
    user_name = session.get("user_name", "User")
    user_email = session.get("user_email", "Not set")
    user_phone = session.get("user_phone", "Not set")
    contact_data = _get_emergency_contacts(session["user_id"])
    doctor_number = contact_data.get("doctor_number", "")
    friend_number = contact_data.get("friend_number", "")

    if pred:
        diabetes_risk = float(pred.get("diabetes_risk_pct", 0))
        heart_risk = float(pred.get("heart_risk_pct", 0))
        overall_risk = float(pred.get("overall_risk_pct", 0))
        age = pred.get("age", "N/A")
        bmi = pred.get("bmi", "N/A")
        bp = pred.get("bp", "N/A")
        glucose = pred.get("glucose", "N/A")
    else:
        history_items = _get_prediction_history(session["user_id"], limit=1)
        if history_items:
            latest = history_items[0]
            age = latest.get("age", "N/A")
            bmi = bp = glucose = "N/A"
            try:
                diabetes_risk = float(str(latest.get("diabetes_risk", "0")).replace("%", ""))
            except (ValueError, TypeError):
                diabetes_risk = 0.0
            try:
                heart_risk = float(str(latest.get("heart_risk", "0")).replace("%", ""))
            except (ValueError, TypeError):
                heart_risk = 0.0
            try:
                overall_risk = float(str(latest.get("overall_risk", "0")).replace("%", ""))
            except (ValueError, TypeError):
                overall_risk = 0.0
        else:
            diabetes_risk = 0.0
            heart_risk = 0.0
            overall_risk = 0.0
            age = bmi = bp = glucose = "N/A"

    if overall_risk >= 75 or heart_risk >= 70:
        priority = "Critical"
        priority_note = "Immediate medical support strongly recommended."
    elif overall_risk >= 50:
        priority = "High"
        priority_note = "Contact healthcare support as soon as possible."
    elif overall_risk >= 25:
        priority = "Moderate"
        priority_note = "Seek guidance and monitor symptoms closely."
    else:
        priority = "Low"
        priority_note = "Maintain monitoring and preventive care."

    generated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    share_text = (
        f"EMERGENCY CONTEXT\n"
        f"Generated: {generated_at}\n"
        f"Name: {user_name}\n"
        f"Phone: {user_phone}\n"
        f"Gmail: {user_email}\n"
        f"Age: {age}, BMI: {bmi}, BP: {bp}, Glucose: {glucose}\n"
        f"Diabetes Risk: {diabetes_risk:.1f}%\n"
        f"Heart Risk: {heart_risk:.1f}%\n"
        f"Overall Risk: {overall_risk:.1f}%\n"
        f"Priority: {priority}\n"
        f"Note: {priority_note}\n"
        f"Emergency contacts: 112 / 108 / 102"
    )

    return render_template(
        "emergency_context.html",
        user_name=user_name,
        user_email=user_email,
        user_phone=user_phone,
        age=age,
        bmi=bmi,
        bp=bp,
        glucose=glucose,
        diabetes_risk=f"{diabetes_risk:.1f}%",
        heart_risk=f"{heart_risk:.1f}%",
        overall_risk=f"{overall_risk:.1f}%",
        priority=priority,
        priority_note=priority_note,
        generated_at=generated_at,
        share_text=share_text,
        doctor_number=doctor_number,
        friend_number=friend_number,
    )

@app.route("/care_plan/task/<int:task_id>/status", methods=["POST"])
def update_care_plan_task_status(task_id):
    if "user_id" not in session:
        return redirect(url_for("login"))
    status = request.form.get("status", "pending").strip().lower()
    _set_care_task_status(session["user_id"], task_id, status)
    return redirect(request.referrer or url_for("history"))

def _doctor_summary_payload(user_id):
    pred = session.get("prediction_data") or _load_prediction_snapshot(user_id) or {}
    history_items = _get_prediction_history(user_id, limit=20)
    stats = _care_plan_stats(user_id)
    tasks = _get_care_plan_tasks(user_id, include_archived=False, limit=50)
    trend_delta = _risk_trend_delta(history_items)
    latest_overall = None
    if pred:
        latest_overall = float(pred.get("overall_risk_pct", 0))
    elif history_items:
        try:
            latest_overall = float(str(history_items[0].get("overall_risk", "0")).replace("%", ""))
        except (ValueError, TypeError):
            latest_overall = 0.0
    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "user_name": session.get("user_name", ""),
        "user_email": session.get("user_email", ""),
        "age": pred.get("age", ""),
        "bmi": pred.get("bmi", ""),
        "bp": pred.get("bp", ""),
        "glucose": pred.get("glucose", ""),
        "diabetes_risk": f"{float(pred.get('diabetes_risk_pct', 0)):.1f}%" if pred else "",
        "heart_risk": f"{float(pred.get('heart_risk_pct', 0)):.1f}%" if pred else "",
        "overall_risk": f"{float(latest_overall or 0):.1f}%",
        "trend_delta": trend_delta,
        "care_stats": stats,
        "tasks": tasks,
        "history_items": history_items,
    }

@app.route("/doctor_summary/csv")
def doctor_summary_csv():
    if "user_id" not in session:
        return redirect(url_for("login"))
    payload = _doctor_summary_payload(session["user_id"])
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Doctor Summary", payload["generated_at"]])
    writer.writerow(["Name", payload["user_name"]])
    writer.writerow(["Email", payload["user_email"]])
    writer.writerow([])
    writer.writerow(["Current Metrics", "Value"])
    writer.writerow(["Age", payload["age"]])
    writer.writerow(["BMI", payload["bmi"]])
    writer.writerow(["Blood Pressure", payload["bp"]])
    writer.writerow(["Glucose", payload["glucose"]])
    writer.writerow(["Diabetes Risk", payload["diabetes_risk"]])
    writer.writerow(["Heart Risk", payload["heart_risk"]])
    writer.writerow(["Overall Risk", payload["overall_risk"]])
    writer.writerow(["Trend Delta vs Previous", f"{payload['trend_delta']}%" if payload["trend_delta"] is not None else "N/A"])
    writer.writerow([])
    writer.writerow(["Care Plan Stats", "Value"])
    writer.writerow(["Total Tasks", payload["care_stats"]["total"]])
    writer.writerow(["Completed", payload["care_stats"]["completed"]])
    writer.writerow(["Missed", payload["care_stats"]["missed"]])
    writer.writerow(["Pending", payload["care_stats"]["pending"]])
    writer.writerow(["Adherence %", payload["care_stats"]["adherence"]])
    writer.writerow([])
    writer.writerow(["Task Title", "Category", "Frequency", "Due Date", "Status"])
    for task in payload["tasks"]:
        writer.writerow([task["title"], task["category"], task["frequency"], task["due_date"], task["status"]])
    response = make_response(output.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = "attachment; filename=doctor_summary.csv"
    return response

@app.route("/doctor_summary/pdf")
def doctor_summary_pdf():
    if "user_id" not in session:
        return redirect(url_for("login"))
    payload = _doctor_summary_payload(session["user_id"])
    return render_template("doctor_summary_pdf.html", summary=payload)

@app.route("/history")
def history():
    if "user_id" not in session:
        return redirect(url_for("login"))
    show_all = request.args.get("all") == "1"
    history_limit = 1000 if show_all else 3
    history_items = _get_prediction_history(session["user_id"], limit=history_limit)
    return render_template(
        "history.html",
        history_items=history_items,
        medical_disclaimer=MEDICAL_DISCLAIMER,
        show_all=show_all,
    )

@app.route("/history/export/csv")
def export_history_csv():
    if "user_id" not in session:
        return redirect(url_for("login"))
    history_items = _get_prediction_history(session["user_id"], limit=1000)
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Age", "Gender", "Diabetes Risk", "Heart Risk", "Overall Risk", "Generated At"])
    for item in history_items:
        writer.writerow([
            item.get("age", ""),
            item.get("gender", ""),
            item.get("diabetes_risk", ""),
            item.get("heart_risk", ""),
            item.get("overall_risk", ""),
            item.get("generated_at", ""),
        ])
    response = make_response(output.getvalue())
    response.headers["Content-Type"] = "text/csv; charset=utf-8"
    response.headers["Content-Disposition"] = "attachment; filename=prediction_history.csv"
    return response

@app.route("/history/export/pdf")
def export_history_pdf():
    if "user_id" not in session:
        return redirect(url_for("login"))
    history_items = _get_prediction_history(session["user_id"], limit=1000)
    return render_template("history_pdf.html", history_items=history_items, generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

@app.route("/history/data")
def history_data():
    if "user_id" not in session:
        return jsonify({"ok": False, "message": "Login required"}), 401
    show_all = request.args.get("all") == "1"
    history_limit = 1000 if show_all else 3
    return jsonify({"ok": True, "history_items": _get_prediction_history(session["user_id"], limit=history_limit)})

@app.route("/history/delete/<int:item_index>", methods=["POST"])
def delete_history_item(item_index):
    if "user_id" not in session:
        return redirect(url_for("login"))
    _delete_prediction_history_by_index(session["user_id"], item_index)
    return redirect(url_for("history"))

@app.route("/history/delete_all", methods=["POST"])
def delete_all_history():
    if "user_id" not in session:
        return redirect(url_for("login"))
    _delete_all_prediction_history(session["user_id"])
    return redirect(url_for("history"))

@app.route("/edit_profile", methods=["GET", "POST"])
def edit_profile():
    if "user_id" not in session:
        return redirect(url_for("login"))
    error = None
    success = None
    demographics = _get_user_demographics(session["user_id"])
    display_age = demographics.get("age")
    display_gender = demographics.get("gender")
    display_bmi = demographics.get("bmi")
    if request.method == "POST":
        name = request.form["name"].strip()
        email = request.form["email"].strip()
        phone = request.form["phone"].strip()
        age_raw = (request.form.get("age") or "").strip()
        gender_raw = (request.form.get("gender") or "").strip()
        bmi_raw = (request.form.get("bmi") or "").strip()
        age_val = None
        bmi_val = None
        display_age = age_raw if age_raw else None
        display_gender = gender_raw if gender_raw else None
        display_bmi = bmi_raw if bmi_raw else None
        if not name or not email:
            error = "Name and Gmail are required."
        elif _email_used_by_other(email, session["user_id"]):
            error = "This Gmail is already used by another account."
        else:
            if age_raw:
                try:
                    age_val = int(float(age_raw))
                except ValueError:
                    error = "Please enter a valid age."
                if age_val is not None and not (1 <= age_val <= 120):
                    error = "Age must be between 1 and 120."
            if bmi_raw and not error:
                try:
                    bmi_val = float(bmi_raw)
                except ValueError:
                    error = "Please enter a valid BMI."
                if bmi_val is not None and not (10 <= bmi_val <= 70):
                    error = "BMI must be between 10 and 70."
            if gender_raw and gender_raw not in gender_map:
                error = "Please select a valid gender."
        if not error:
            try:
                _update_user_profile(session["user_id"], name, email, phone)
                _update_user_demographics(
                    session["user_id"],
                    age=age_val,
                    gender=gender_raw if gender_raw else None,
                    bmi=bmi_val,
                )
                session["user_name"] = name
                session["user_email"] = email
                session["user_phone"] = phone if phone else "Not set"
                session["user_age"] = age_val
                session["user_gender"] = gender_raw if gender_raw else None
                session["user_bmi"] = bmi_val
                display_age = age_val
                display_gender = gender_raw if gender_raw else None
                display_bmi = bmi_val
                success = "Profile updated successfully."
            except Exception:
                error = "Unable to update profile right now."

    return render_template(
        "edit_profile.html",
        error=error,
        success=success,
        user_name=session.get("user_name", ""),
        user_email=session.get("user_email", ""),
        user_phone=session.get("user_phone", ""),
        user_age=display_age,
        user_gender=display_gender,
        user_bmi=display_bmi,
        lock_email=False,
        require_phone=False,
        show_back_home=True,
    )

@app.route("/settings", methods=["GET", "POST"])
def settings():
    if "user_id" not in session:
        return redirect(url_for("login"))
    error = None
    success = None
    current_theme = session.get("theme") or _get_user_theme(session["user_id"])
    current_text_size = session.get("text_size") or _get_user_text_size(session["user_id"])
    notify_settings = _get_user_notification_settings(session["user_id"])
    if request.method == "POST":
        theme_raw = (request.form.get("theme") or "").strip()
        text_size_raw = (request.form.get("text_size") or "").strip()
        notify_daily = request.form.get("notify_daily") == "1"
        notify_weekly = request.form.get("notify_weekly") == "1"
        notify_tips = request.form.get("notify_tips") == "1"
        notify_daily_time = (request.form.get("notify_daily_time") or "").strip()
        if theme_raw and theme_raw not in {"light", "dark", "calm", "cinema"}:
            error = "Please select a valid theme."
        if not error and text_size_raw and text_size_raw not in {"sm", "md", "lg"}:
            error = "Please select a valid text size."
        if not error and notify_daily_time:
            try:
                datetime.strptime(notify_daily_time, "%H:%M")
            except ValueError:
                error = "Please enter a valid time (HH:MM)."
        if not error:
            try:
                if theme_raw:
                    _set_user_theme(session["user_id"], theme_raw)
                    session["theme"] = theme_raw
                    current_theme = theme_raw
                if text_size_raw:
                    _set_user_text_size(session["user_id"], text_size_raw)
                    session["text_size"] = text_size_raw
                    current_text_size = text_size_raw
                _set_user_notification_settings(
                    session["user_id"],
                    daily=notify_daily,
                    weekly=notify_weekly,
                    tips=notify_tips,
                    daily_time=notify_daily_time or "08:00",
                )
                notify_settings = {
                    "daily": notify_daily,
                    "weekly": notify_weekly,
                    "tips": notify_tips,
                    "daily_time": notify_daily_time or "08:00",
                }
                success = "Settings updated successfully."
            except Exception:
                error = "Unable to update settings right now."
    return render_template(
        "settings.html",
        user_name=session.get("user_name", ""),
        user_email=session.get("user_email", ""),
        user_phone=session.get("user_phone", ""),
        current_theme=current_theme or "light",
        current_text_size=current_text_size or "md",
        notify_settings=notify_settings,
        error=error,
        success=success,
    )

def _delete_user_account_sqlite(user_id):
    with sqlite3.connect(AUTH_SQLITE_PATH) as conn:
        cur = conn.cursor()
        for stmt, args in [
            ("DELETE FROM prediction_history WHERE user_id=?", (user_id,)),
            ("DELETE FROM prediction_snapshots WHERE user_id=?", (user_id,)),
            ("DELETE FROM emergency_contacts WHERE user_id=?", (user_id,)),
            ("DELETE FROM care_plan_tasks WHERE user_id=?", (user_id,)),
            ("DELETE FROM admin_messages WHERE user_id=?", (user_id,)),
            ("DELETE FROM email_notifications WHERE user_id=?", (user_id,)),
            ("DELETE FROM password_reset_tokens WHERE user_id=?", (user_id,)),
            ("DELETE FROM password_reset_otps WHERE user_id=?", (user_id,)),
            ("DELETE FROM email_verification_tokens WHERE user_id=?", (user_id,)),
            ("DELETE FROM users WHERE user_id=?", (user_id,)),
        ]:
            try:
                cur.execute(stmt, args)
            except sqlite3.Error:
                # Best-effort cleanup: ignore missing tables/columns.
                pass
        conn.commit()
    return True

def _user_exists_in_mysql(user_id):
    try:
        _init_mysql_security_tables()
        cur = mysql.connection.cursor()
        cur.execute("SELECT 1 FROM users WHERE user_id=%s", (int(user_id),))
        row = cur.fetchone()
        cur.close()
        return row is not None
    except MySQLdb.Error:
        return False

def _delete_user_account_mysql(user_id):
    _init_mysql_security_tables()
    _init_mysql_history_table()
    cur = mysql.connection.cursor()
    # Some installs may not have all tables; ignore per-statement errors.
    for stmt in [
        "DELETE FROM prediction_history WHERE user_id=%s",
        "DELETE FROM prediction_snapshots WHERE user_id=%s",
        "DELETE FROM emergency_contacts WHERE user_id=%s",
        "DELETE FROM care_plan_tasks WHERE user_id=%s",
        "DELETE FROM admin_messages WHERE user_id=%s",
        "DELETE FROM email_notifications WHERE user_id=%s",
        "DELETE FROM password_reset_tokens WHERE user_id=%s",
        "DELETE FROM password_reset_otps WHERE user_id=%s",
        "DELETE FROM email_verification_tokens WHERE user_id=%s",
        "DELETE FROM users WHERE user_id=%s",
    ]:
        try:
            cur.execute(stmt, (int(user_id),))
        except MySQLdb.Error:
            pass
    mysql.connection.commit()
    cur.close()
    return True

def _delete_user_account(user_id):
    # Delete from the active backing store (MySQL if present for this user, otherwise SQLite).
    if _user_exists_in_mysql(user_id):
        try:
            return _delete_user_account_mysql(user_id)
        except MySQLdb.Error:
            return False
    return _delete_user_account_sqlite(user_id)

@app.route("/settings/delete_account", methods=["POST"])
def delete_account():
    if "user_id" not in session:
        return redirect(url_for("login"))
    user_id = session["user_id"]
    current_theme = session.get("theme") or _get_user_theme(user_id)
    current_text_size = session.get("text_size") or _get_user_text_size(user_id)
    notify_settings = _get_user_notification_settings(user_id)

    confirm_email = _normalize_email(request.form.get("confirm_email", ""))
    confirm_phrase = (request.form.get("confirm_phrase") or "").strip().upper()
    password = request.form.get("password", "")

    session_email = _normalize_email(session.get("user_email", ""))
    if not confirm_email or confirm_email != session_email:
        error = "Please enter your account email to confirm."
    elif confirm_phrase != "DELETE":
        error = "Please type DELETE to confirm account deletion."
    elif password and not _verify_user_password(user_id, password):
        error = "Incorrect password."
    else:
        error = None

    if error:
        return render_template(
            "settings.html",
            user_name=session.get("user_name", ""),
            user_email=session.get("user_email", ""),
            user_phone=session.get("user_phone", ""),
            current_theme=current_theme or "light",
            current_text_size=current_text_size or "md",
            notify_settings=notify_settings,
            error=error,
            success=None,
        )

    ok = False
    try:
        ok = _delete_user_account(user_id)
    except Exception:
        ok = False

    if not ok:
        return render_template(
            "settings.html",
            user_name=session.get("user_name", ""),
            user_email=session.get("user_email", ""),
            user_phone=session.get("user_phone", ""),
            current_theme=current_theme or "light",
            current_text_size=current_text_size or "md",
            notify_settings=notify_settings,
            error="Unable to delete your account right now. Please try again.",
            success=None,
        )

    session.clear()
    return redirect(url_for("start"))

@app.route("/test_email", methods=["GET", "POST"])
def test_email():
    if "user_id" not in session:
        return redirect(url_for("login"))
    error = None
    success = None
    test_to = ""
    if request.method == "POST":
        test_to = (request.form.get("test_to") or "").strip()
        if not _is_valid_email(test_to):
            error = "Please enter a valid email address."
        elif not _smtp_configured():
            error = "SMTP is not configured. Add SMTP settings in .env and restart."
        else:
            sent, err_detail = _send_email_with_error(
                test_to,
                "SafePulse test email",
                "This is a test email from SafePulse. Your SMTP settings are working.",
            )
            if sent:
                success = "Test email sent successfully."
            else:
                error = f"Unable to send test email. {err_detail}"
    return render_template(
        "test_email.html",
        user_name=session.get("user_name", ""),
        user_email=session.get("user_email", ""),
        user_phone=session.get("user_phone", ""),
        current_theme=session.get("theme", "light"),
        current_text_size=session.get("text_size", "md"),
        error=error,
        success=success,
        test_to=test_to,
    )

@app.route("/about")
def about():
    return render_template("about.html")

@app.route("/admin")
def admin_panel():
    if "user_id" not in session:
        return redirect(url_for("login"))
    role = session.get("user_role") or _get_user_role(session["user_id"])
    if role != "admin":
        return redirect(url_for("home"))
    if not session.get("admin_panel_auth"):
        return redirect(url_for("admin_login"))
    summary = _get_admin_summary()
    return render_template("admin.html", summary=summary)

@app.route("/admin/user/<int:user_id>")
def admin_user_detail(user_id):
    if "user_id" not in session:
        return redirect(url_for("login"))
    role = session.get("user_role") or _get_user_role(session["user_id"])
    if role != "admin":
        return redirect(url_for("home"))
    if not session.get("admin_panel_auth"):
        return redirect(url_for("admin_login"))
    user_profile = _get_user_profile_by_id(user_id)
    if not user_profile:
        return redirect(url_for("admin_panel"))
    show_all_history = request.args.get("all_history") == "1"
    show_all_care = request.args.get("all_care") == "1"
    history_items = _get_prediction_history(user_id, limit=200 if show_all_history else 3)
    latest = history_items[0] if history_items else None
    emergency_contacts = _get_emergency_contacts(user_id)
    care_plan_tasks = _get_care_plan_tasks(user_id, include_archived=True, limit=200 if show_all_care else 3)
    prediction_snapshot = _load_prediction_snapshot(user_id) or {}
    sent = request.args.get("sent") == "1"
    return render_template(
        "admin_user.html",
        user_profile=user_profile,
        history_items=history_items,
        latest=latest,
        emergency_contacts=emergency_contacts,
        care_plan_tasks=care_plan_tasks,
        prediction_snapshot=prediction_snapshot,
        show_all_history=show_all_history,
        show_all_care=show_all_care,
        message_sent=sent,
    )

@app.route("/admin/user/<int:user_id>/message", methods=["POST"])
def admin_user_message(user_id):
    if "user_id" not in session:
        return redirect(url_for("login"))
    role = session.get("user_role") or _get_user_role(session["user_id"])
    if role != "admin":
        return redirect(url_for("home"))
    if not session.get("admin_panel_auth"):
        return redirect(url_for("admin_login"))
    message = (request.form.get("admin_message") or "").strip()
    send_email = request.form.get("send_email") == "1"
    if message:
        _create_admin_message(user_id, session.get("user_id"), message[:500])
        if send_email:
            _send_admin_message_email(user_id, message[:500])
    return redirect(url_for("admin_user_detail", user_id=user_id, sent=1))

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if "user_id" not in session:
        return redirect(url_for("login"))
    role = session.get("user_role") or _get_user_role(session["user_id"])
    if role != "admin":
        return redirect(url_for("home"))
    error = None
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "").strip()
        if username in {ADMIN_PANEL_USERNAME, ADMIN_PANEL_ALT_USERNAME} and password == ADMIN_PANEL_PASSWORD:
            session.permanent = True
            session["admin_panel_auth"] = True
            session["admin_panel_auth_at"] = _now_ts()
            return redirect(url_for("admin_panel"))
        error = "Invalid admin username or password."
    return render_template("admin_login.html", error=error)

@app.route("/admin/logout")
def admin_logout():
    session.pop("admin_panel_auth", None)
    session.pop("admin_panel_auth_at", None)
    return redirect(url_for("home"))

@app.route("/notifications/admin_messages")
def admin_messages_notifications():
    if "user_id" not in session:
        return jsonify({"ok": False, "message": "Login required"}), 401
    messages, unread = _get_admin_messages(session["user_id"], limit=10)
    return jsonify({"ok": True, "messages": messages, "unread": unread})

@app.route("/notifications/admin_messages/read", methods=["POST"])
def admin_messages_mark_read():
    if "user_id" not in session:
        return jsonify({"ok": False, "message": "Login required"}), 401
    _mark_admin_messages_read(session["user_id"])
    return jsonify({"ok": True})

@app.route("/verify_email", methods=["GET", "POST"])
def verify_email():
    error = None
    success = None
    pending = session.get("pending_verification")
    token = request.args.get("token", "").strip()
    if token:
        payload = _consume_email_verification_token(token)
        if not payload:
            error = "Invalid or expired verification link."
        else:
            _set_email_verified(payload["email"], True)
            success = "Email verified. You can log in now."
            session.pop("pending_verification", None)
    if request.method == "POST":
        code = request.form.get("code", "").strip()
        if not pending:
            error = "No verification pending. Please register again."
        elif not pending.get("show_code"):
            error = "Please use the verification link sent to your email."
        elif _now_ts() > int(pending.get("expires_at", 0)):
            error = "Verification code expired. Please register again."
            session.pop("pending_verification", None)
        elif code != str(pending.get("code", "")):
            error = "Invalid verification code."
        else:
            _set_email_verified(pending["email"], True)
            success = "Email verified. You can log in now."
            session.pop("pending_verification", None)
    return render_template("verify_email.html", error=error, success=success, pending=pending)

@app.route("/resend_verification", methods=["GET", "POST"])
@rate_limit("resend_verification", limit=6, window_seconds=300)
def resend_verification():
    error = None
    success = None
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        if not _is_valid_email(email):
            error = "Enter a valid email address."
        else:
            user = _get_user_by_email(email)
            if not user:
                error = "No account found for this email."
            elif _is_email_verified(email):
                success = "This email is already verified. You can log in."
            else:
                if _smtp_configured():
                    token = _create_email_verification_token(user[0], email)
                    verify_link = url_for("verify_email", token=token, _external=True)
                    text_body = (
                        f"Verify your email by clicking the link below:\n\n{verify_link}\n\n"
                        "If you did not request this, you can ignore this email."
                    )
                    sent = _send_email(email, "Verify your SafePulse account", text_body)
                    if sent:
                        session["pending_verification"] = {
                            "email": email,
                            "message": "Verification email sent. Check your inbox.",
                            "show_code": False,
                            "expires_at": _now_ts() + 15 * 60,
                        }
                        return redirect(url_for("verify_email"))
                    error = "Unable to send verification email right now."
                verification_code = f"{secrets.randbelow(900000) + 100000}"
                session["pending_verification"] = {
                    "email": email,
                    "code": verification_code,
                    "show_code": True,
                    "expires_at": _now_ts() + 15 * 60,
                }
                return redirect(url_for("verify_email"))
    return render_template("resend_verification.html", error=error, success=success)

@app.route("/forgot_password", methods=["GET", "POST"])
@rate_limit("forgot_password", limit=5, window_seconds=300)
def forgot_password():
    error = None
    success = None
    stage = "request"  # request | verify | done
    email_value = ""
    otp_hint = None
    resend_wait = 0
    otp_expires_in = 0
    if request.method == "POST":
        mode = (request.form.get("mode") or "send").strip().lower()
        email = request.form.get("email", "").strip()
        email_value = email
        if not _is_valid_email(email):
            error = "Enter a valid email address."
        else:
            user = _get_user_by_email(email)
            if mode in {"send", "resend"}:
                if not user:
                    error = "No account found for this email."
                    stage = "request"
                else:
                    stage = "verify"
                    can_resend, wait_seconds = _can_resend_password_reset_otp(user[0])
                    if not can_resend:
                        error = f"Please wait {wait_seconds}s before resending a new code."
                        resend_wait = int(wait_seconds)
                        rec = _get_password_reset_otp(user[0])
                        if rec:
                            otp_expires_in = max(0, int(rec.get("expires_at", 0)) - _now_ts())
                    else:
                        code, expires_at, sent_at = _issue_password_reset_otp(user[0])
                        otp_expires_in = max(0, int(expires_at) - _now_ts())
                        if _smtp_configured():
                            text_body = (
                                "Your SafePulse password reset code is:\n\n"
                                f"{code}\n\n"
                                "This code is valid for 2 minutes.\n\n"
                                "If you did not request this, you can ignore this email."
                            )
                            sent = _send_email(email, "SafePulse password reset code", text_body)
                            if sent:
                                success = "A 6-digit code has been sent to your email."
                            else:
                                # Fallback for dev/local setups
                                success = "Unable to send email right now. Use the code shown below."
                                otp_hint = code
                        else:
                            success = "Code generated. Use the code shown below."
                            otp_hint = code
                        resend_wait = 30
            elif mode == "verify":
                stage = "verify"
                otp = (request.form.get("otp") or "").strip()
                password = request.form.get("password", "")
                confirm_password = request.form.get("confirm_password", "")
                if not otp or not otp.isdigit() or len(otp) != 6:
                    error = "Enter the 6-digit OTP."
                elif password != confirm_password:
                    error = "Passwords do not match."
                else:
                    pwd_error = _validate_password(password)
                    if pwd_error:
                        error = pwd_error
                if not error:
                    if not user:
                        error = "No account found for this email."
                        stage = "request"
                    else:
                        rec = _get_password_reset_otp(user[0])
                        if rec:
                            otp_expires_in = max(0, int(rec.get("expires_at", 0)) - _now_ts())
                        if not rec or _now_ts() > int(rec.get("expires_at", 0)):
                            error = "OTP expired. Please request a new one."
                        elif int(rec.get("attempts", 0)) >= 8:
                            error = "Too many attempts. Please request a new code."
                        elif not _password_matches(rec.get("code_hash", ""), otp):
                            _bump_password_reset_otp_attempts(user[0])
                            error = "Invalid OTP."
                        else:
                            _set_user_password_hash(user[0], generate_password_hash(password))
                            _clear_password_reset_otp(user[0])
                            success = "Password updated. Please log in."
                            stage = "done"
            else:
                error = "Invalid request."
    else:
        email_value = (request.args.get("email") or "").strip()
    return render_template(
        "forgot_password.html",
        error=error,
        success=success,
        stage=stage,
        email_value=email_value,
        otp_hint=otp_hint,
        resend_wait=resend_wait,
        otp_expires_in=otp_expires_in,
    )

@app.route("/reset_password", methods=["GET", "POST"])
def reset_password():
    token = request.args.get("token", "").strip()
    error = None
    success = None
    if request.method == "POST":
        token = request.form.get("token", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        if password != confirm_password:
            error = "Passwords do not match."
        else:
            pwd_error = _validate_password(password)
            if pwd_error:
                error = pwd_error
            else:
                user_id = _consume_password_reset_token(token)
                if not user_id:
                    error = "Invalid or expired reset token."
                else:
                    _set_user_password_hash(user_id, generate_password_hash(password))
                    success = "Password reset successful. Please log in."
    return render_template("reset_password.html", token=token, error=error, success=success)

@app.route("/login", methods=["GET", "POST"])
@rate_limit("login", limit=10, window_seconds=300)
def login():
    if "user_id" in session:
        return redirect(url_for("home"))
    error = None
    form_data = {}
    oauth_error = request.args.get("oauth_error", "").strip()
    if oauth_error and request.method == "GET":
        error = oauth_error
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        form_data = {"email": email}
        if not _is_valid_email(email):
            error = "Enter a valid email address."
            return render_template("login.html", error=error, form_data=form_data)
        if not password:
            error = "Password is required."
            return render_template("login.html", error=error, form_data=form_data)
        user = _find_user(email, password)

        if user:
            if not _is_email_verified(email):
                error = "Please verify your email before login."
                return render_template("login.html", error=error, form_data=form_data)
            session.permanent = False
            session["user_id"] = user[0]
            session["user_name"] = user[1]
            session["user_email"] = user[2]
            session["user_phone"] = user[3] if len(user) > 3 and user[3] else "Not set"
            session["user_role"] = _get_user_role(user[0])
            demo = _get_user_demographics(user[0])
            session["user_age"] = demo.get("age")
            session["user_gender"] = demo.get("gender")
            session["user_bmi"] = demo.get("bmi")
            session["theme"] = _get_user_theme(user[0])
            session["text_size"] = _get_user_text_size(user[0])
            if session["user_role"] == "admin":
                return redirect(url_for("admin_login"))
            require_profile = (not session.get("user_name")) or (session.get("user_phone") in (None, "", "Not set"))
            if require_profile:
                session["require_profile_completion"] = True
                return redirect(url_for("complete_profile"))
            session.pop("require_profile_completion", None)
            return redirect(url_for("home"))
        error = "Invalid Email or Password"

    if request.method == "GET":
        _prime_oauth_session()
    return render_template("login.html", error=error, form_data=form_data)

@app.route("/register", methods=["GET", "POST"])
@rate_limit("register", limit=8, window_seconds=300)
def register():
    error = None
    form_data = {}
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        email = request.form.get("email", "").strip()
        password = request.form.get("password", "")
        form_data = {"name": name, "phone": phone, "email": email}
        validation_error = _validate_register_input(name, email, phone, password)
        if validation_error:
            error = validation_error
        elif _email_exists(email):
            error = "Account already exists for this email. Please log in."
        else:
            try:
                _create_user(name, email, password, phone)
            except Exception:
                error = "Unable to create your account. Please try again."
            if not error:
                user = _get_user_by_email(email)
                if user and _smtp_configured():
                    token = _create_email_verification_token(user[0], email)
                    verify_link = url_for("verify_email", token=token, _external=True)
                    text_body = (
                        f"Verify your email by clicking the link below:\n\n{verify_link}\n\n"
                        "If you did not request this, you can ignore this email."
                    )
                    sent = _send_email(email, "Verify your SafePulse account", text_body)
                    if sent:
                        session["pending_verification"] = {
                            "email": email,
                            "message": "Verification email sent. Check your inbox.",
                            "show_code": False,
                            "expires_at": _now_ts() + 15 * 60,
                        }
                        return redirect(url_for("verify_email"))
                verification_code = f"{secrets.randbelow(900000) + 100000}"
                session["pending_verification"] = {
                    "email": email,
                    "code": verification_code,
                    "show_code": True,
                    "expires_at": _now_ts() + 15 * 60,
                }
                return redirect(url_for("verify_email"))
    else:
        _prime_oauth_session()
    return render_template("register.html", error=error, form_data=form_data)

@app.route("/complete_profile", methods=["GET", "POST"])
def complete_profile():
    if "user_id" not in session:
        return redirect(url_for("login"))
    error = None
    require_profile = session.get("require_profile_completion") is True
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        phone = request.form.get("phone", "").strip()
        new_password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
        if require_profile:
            if not name:
                validation_error = "Name is required."
            elif not phone:
                validation_error = "Phone number is required."
            elif not new_password:
                validation_error = "Password is required."
            elif new_password != confirm_password:
                validation_error = "Passwords do not match."
            else:
                validation_error = _validate_profile_completion(name, phone) or _validate_password(new_password)
        else:
            validation_error = _validate_profile_completion(name, phone) if name or phone else None
        if validation_error:
            error = validation_error
        else:
            try:
                if not name:
                    email = session.get("user_email", "")
                    name = email.split("@")[0].replace(".", " ").title() if email else ""
                if new_password:
                    _set_user_password_hash(session["user_id"], generate_password_hash(new_password))
                _update_user_profile(session["user_id"], name, session.get("user_email", ""), phone)
                session["user_name"] = name
                session["user_phone"] = phone
                session.pop("require_profile_completion", None)
                return redirect(url_for("home"))
            except Exception:
                error = "Unable to update profile right now."
    return render_template(
        "edit_profile.html",
        error=error,
        success=None,
        user_name=session.get("user_name", ""),
        user_email=session.get("user_email", ""),
        user_phone="" if session.get("user_phone") in (None, "", "Not set") else session.get("user_phone", ""),
        lock_email=True,
        require_phone=require_profile,
        require_name=require_profile,
        require_profile=require_profile,
        show_back_home=False,
    )

@app.route("/logout")
def logout():
    session.pop("user_id", None)
    session.pop("user_name", None)
    session.pop("user_email", None)
    session.pop("user_phone", None)
    session.pop("user_role", None)
    session.pop("user_age", None)
    session.pop("user_gender", None)
    session.pop("user_bmi", None)
    session.pop("theme", None)
    session.pop("text_size", None)
    session.pop("admin_panel_auth", None)
    session.pop("admin_panel_auth_at", None)
    session.pop("prediction_data", None)
    session.pop("prediction_history", None)
    session.pop("pending_verification", None)
    return redirect(url_for("start"))

@app.route("/auth/google")
def google_oauth_start():
    if not _google_oauth_configured():
        return redirect(url_for("login", oauth_error="Google login is not configured."))
    state = secrets.token_urlsafe(16)
    nonce = secrets.token_urlsafe(16)
    session["google_oauth_state"] = state
    session["google_oauth_nonce"] = nonce
    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI") or url_for("google_oauth_callback", _external=True)
    session["google_oauth_redirect_uri"] = redirect_uri
    client_id = os.getenv("GOOGLE_CLIENT_ID")
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "nonce": nonce,
        "prompt": "select_account",
    }
    auth_url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(params)
    resp = redirect(auth_url)
    _set_oauth_state_cookie(resp, state)
    return resp

@app.route("/auth/google/callback")
def google_oauth_callback():
    if not _google_oauth_configured():
        return redirect(url_for("login", oauth_error="Google login is not configured."))
    state = request.args.get("state", "")
    code = request.args.get("code", "")
    error = request.args.get("error", "")
    if error:
        return redirect(url_for("login", oauth_error="Google login failed."))
    session_state = session.get("google_oauth_state")
    cookie_state = _get_oauth_state_from_cookie()
    if not code or state != session_state:
        if not cookie_state or state != cookie_state:
            return redirect(url_for("login", oauth_error="Invalid Google login state."))

    client_id = os.getenv("GOOGLE_CLIENT_ID")
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET")
    redirect_uri = session.get("google_oauth_redirect_uri") or os.getenv("GOOGLE_REDIRECT_URI") or url_for("google_oauth_callback", _external=True)
    token_data = urllib.parse.urlencode({
        "code": code,
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
        "grant_type": "authorization_code",
    }).encode("utf-8")

    try:
        req = urllib.request.Request(
            "https://oauth2.googleapis.com/token",
            data=token_data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            token_payload = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, json.JSONDecodeError):
        return redirect(url_for("login", oauth_error="Unable to complete Google login."))

    id_token = token_payload.get("id_token")
    if not id_token:
        return redirect(url_for("login", oauth_error="Google login failed (no token)."))

    try:
        info_url = "https://oauth2.googleapis.com/tokeninfo?" + urllib.parse.urlencode({"id_token": id_token})
        with urllib.request.urlopen(info_url, timeout=10) as resp:
            info = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, json.JSONDecodeError):
        return redirect(url_for("login", oauth_error="Unable to verify Google login."))

    if info.get("aud") != client_id:
        return redirect(url_for("login", oauth_error="Google login verification failed."))
    email = _normalize_email(info.get("email"))
    email_verified = str(info.get("email_verified", "")).lower() == "true"
    name = (info.get("name") or "").strip()
    if not email or not email_verified:
        return redirect(url_for("login", oauth_error="Google login requires a verified email."))

    user = _get_user_by_email(email)
    created_new_user = False
    if not user:
        if not name:
            name = email.split("@")[0].replace(".", " ").title()
        random_password = secrets.token_urlsafe(24)
        _create_user(name, email, random_password, "")
        _set_email_verified(email, True)
        created_new_user = True
        admin_emails = [e.strip().lower() for e in os.getenv("ADMIN_EMAILS", "").split(",") if e.strip()]
        if email.lower() in admin_emails:
            _set_user_role(email, "admin")
        user = _get_user_by_email(email)
    else:
        _set_email_verified(email, True)

    if not user:
        return redirect(url_for("login", oauth_error="Unable to create your account."))

    session.permanent = True
    session["user_id"] = user[0]
    session["user_name"] = user[1]
    session["user_email"] = user[2]
    session["user_phone"] = user[3] if len(user) > 3 and user[3] else "Not set"
    session["user_role"] = _get_user_role(user[0])
    demo = _get_user_demographics(user[0])
    session["user_age"] = demo.get("age")
    session["user_gender"] = demo.get("gender")
    session["user_bmi"] = demo.get("bmi")
    session["theme"] = _get_user_theme(user[0])
    session["text_size"] = _get_user_text_size(user[0])
    session.pop("google_oauth_state", None)
    session.pop("google_oauth_nonce", None)
    session.pop("google_oauth_redirect_uri", None)
    session.pop("_oauth_bootstrap", None)
    resp = redirect(url_for("home"))
    if session.get("user_role") == "admin":
        resp = redirect(url_for("admin_login"))
    resp.delete_cookie("google_oauth_state")
    require_profile = created_new_user or (not session.get("user_name")) or (session.get("user_phone") in (None, "", "Not set"))
    if require_profile:
        session["require_profile_completion"] = True
        profile_resp = redirect(url_for("complete_profile"))
        profile_resp.delete_cookie("google_oauth_state")
        return profile_resp
    session.pop("require_profile_completion", None)
    return resp

def _get_user_risk_multiplier(feature_name, pred):
    """Compute user-specific risk multiplier (0.5=low risk, 1.5=high risk) for each feature."""
    age = pred.get("age", 40)
    glucose = pred.get("glucose", 100)
    bp = pred.get("bp", 120)
    bmi = pred.get("bmi", 24)
    activity = pred.get("activity", "Moderate")
    smoking = pred.get("smoking", "Never")
    alcohol = pred.get("alcohol", "Never")
    if feature_name == "Gender":
        return 1.0
    if feature_name in ("Age", "Age Category"):
        return 0.6 + (age / 100)
    if feature_name in ("Physical Activity",):
        return 1.5 if activity == "Low" else (1.0 if activity == "Moderate" else 0.5)
    if feature_name == "Glucose":
        if glucose < 100: return 0.5
        if glucose < 126: return 1.0
        if glucose < 140: return 1.3
        return 1.5
    if feature_name in ("Blood Pressure",):
        if bp < 120: return 0.5
        if bp < 130: return 1.0
        if bp < 140: return 1.2
        return 1.5
    if feature_name == "BMI":
        if bmi < 25: return 0.5
        if bmi < 30: return 1.0
        if bmi < 35: return 1.3
        return 1.5
    if feature_name == "Smoking":
        return 1.5 if smoking == "Current" else (1.0 if smoking == "Former" else 0.5)
    if feature_name == "Alcohol":
        return 1.5 if alcohol == "Regular" else (1.0 if alcohol == "Occasional" else 0.5)
    if feature_name in ("Physical Health", "Sex"):
        return 1.0
    return 1.0

def _get_risk_dna(pred):
    """Compute Risk DNA Profile - personalized by user input, includes Alcohol."""
    diabetes_feature_names = ["Gender", "Age", "Physical Activity", "Glucose", "Blood Pressure", "BMI", "Smoking", "Alcohol"]
    heart_feature_names = ["BMI", "Smoking", "Alcohol", "Physical Health", "Sex", "Age Category", "Physical Activity"]
    base_importance = {}
    try:
        base = model
        if hasattr(model, "calibrated_classifiers_") and model.calibrated_classifiers_:
            base = model.calibrated_classifiers_[0].estimator
        elif hasattr(model, "estimator"):
            base = model.estimator
        imps = base.feature_importances_
        for i, name in enumerate(diabetes_feature_names):
            if i < len(imps):
                base_importance[name] = base_importance.get(name, 0) + float(imps[i]) * 0.5
    except Exception:
        pass
    if heart_model is not None:
        try:
            imps = heart_model.feature_importances_
            for i, name in enumerate(heart_feature_names):
                base_importance[name] = base_importance.get(name, 0) + float(imps[i]) * 0.5
        except Exception:
            pass
    # Merge Age+Age Category, Gender+Sex; ensure Alcohol and all 8 factors included
    merged = {}
    merged["Age"] = base_importance.get("Age", 0) + base_importance.get("Age Category", 0)
    merged["Gender"] = base_importance.get("Gender", 0) + base_importance.get("Sex", 0)
    for name in ["Glucose", "BMI", "Blood Pressure", "Physical Activity", "Smoking", "Alcohol"]:
        merged[name] = base_importance.get(name, 0)
    # Ensure Alcohol always appears (minimal floor if model gave 0)
    if merged.get("Alcohol", 0) == 0:
        merged["Alcohol"] = 0.02
    # Apply user-specific multiplier so bars change based on input
    for name in list(merged.keys()):
        if merged[name] > 0:
            merged[name] *= _get_user_risk_multiplier(name, pred)
    sorted_factors = sorted([(k, v) for k, v in merged.items() if v > 0], key=lambda x: x[1], reverse=True)
    total = sum(f[1] for f in sorted_factors) or 1
    return [{"factor": f[0], "weight": round(f[1] / total * 100, 1)} for f in sorted_factors]

def _get_preventive_window(age, diabetes_pct, heart_pct):
    """Compute Preventive Window Index - estimated time for intervention."""
    if age < 40:
        base_months = 120
    elif age < 60:
        base_months = 60
    else:
        base_months = 24
    risk_avg = (diabetes_pct + heart_pct) / 2
    discount = risk_avg / 100 * 80
    pwi_months = max(6, base_months - discount)
    if pwi_months > 60:
        urgency = "Low"
        urgency_desc = "You have adequate time for lifestyle modifications."
    elif pwi_months > 24:
        urgency = "Medium"
        urgency_desc = "Consider preventive actions within the next few years."
    else:
        urgency = "High"
        urgency_desc = "Immediate preventive consultation recommended."
    return {"months": int(pwi_months), "years": round(pwi_months / 12, 1), "urgency": urgency, "description": urgency_desc}

def _get_pathway_map(diabetes_pct, heart_pct, age):
    """Compute Chronic Risk Pathway Map - potential disease progression stages."""
    pathways = []
    pathways.append({"stage": "Current", "description": "Present health status", "timeframe": "Now", "risk_level": "Baseline"})
    if diabetes_pct >= 30:
        t1 = "2-4 years" if age < 50 else "1-3 years"
        pathways.append({"stage": "Pre-diabetic", "description": "Elevated glucose risk zone", "timeframe": t1, "risk_level": "Moderate"})
    if diabetes_pct >= 50:
        t2 = "5-8 years" if age < 50 else "3-5 years"
        pathways.append({"stage": "Type 2 Diabetic", "description": "If left unmanaged", "timeframe": t2, "risk_level": "High"})
    if diabetes_pct >= 70 or heart_pct >= 50:
        pathways.append({"stage": "Complications", "description": "Cardiovascular/metabolic complications risk", "timeframe": "10+ years", "risk_level": "Critical"})
    if not pathways[1:]:
        pathways.append({"stage": "Low Risk", "description": "Maintain healthy lifestyle to stay low risk", "timeframe": "Ongoing", "risk_level": "Low"})
    return pathways

def _build_explainability(age, bmi, bp, glucose, activity, smoking, alcohol):
    items = []
    if glucose >= 140:
        items.append("High glucose is a major risk driver.")
    elif glucose >= 100:
        items.append("Glucose is above normal fasting range and adds moderate risk.")
    if bp >= 140:
        items.append("High blood pressure increases cardiovascular risk.")
    elif bp >= 120:
        items.append("Blood pressure is elevated and should be monitored.")
    if bmi >= 30:
        items.append("BMI is in obesity range and raises both diabetes and heart risk.")
    elif bmi >= 25:
        items.append("BMI is above ideal range and can increase long-term risk.")
    if smoking == "Current":
        items.append("Current smoking significantly increases heart risk.")
    elif smoking == "Former":
        items.append("Former smoking history may still contribute to risk.")
    if alcohol == "Regular":
        items.append("Regular alcohol intake can increase long-term risk.")
    if activity == "Low":
        items.append("Low physical activity reduces protective effects.")
    if age >= 50:
        items.append("Age contributes to baseline chronic disease risk.")
    if not items:
        items.append("Current inputs suggest relatively controlled risk factors.")
    return items[:5]

@app.route("/features")
def features():
    if "user_id" not in session:
        return redirect(url_for("login"))
    pred = session.get("prediction_data") or _load_prediction_snapshot(session["user_id"])
    if not pred:
        return redirect(url_for("home"))
    risk_dna = _get_risk_dna(pred)
    pwi = _get_preventive_window(pred["age"], pred["diabetes_risk_pct"], pred["heart_risk_pct"])
    pathway = _get_pathway_map(pred["diabetes_risk_pct"], pred["heart_risk_pct"], pred["age"])
    return render_template("features.html",
        age=pred["age"], gender=pred["gender"], bmi=pred["bmi"], bp=pred["bp"], glucose=pred["glucose"],
        activity=pred["activity"], smoking=pred["smoking"], alcohol=pred["alcohol"],
        diabetes_risk=f"{pred['diabetes_risk_pct']:.1f}%", heart_risk=f"{pred['heart_risk_pct']:.1f}%",
        overall_risk=f"{pred['overall_risk_pct']:.1f}%",
        risk_dna=risk_dna, preventive_window=pwi, pathway_map=pathway)

@app.route("/predict", methods=["POST"])
@rate_limit("predict", limit=25, window_seconds=300)
def predict():
    guest_mode = "user_id" not in session
    validation_error = _validate_predict_input(request.form)
    if validation_error:
        demographics = _get_user_demographics(session["user_id"]) if not guest_mode else {}
        return render_template(
            "predict_form.html",
            user_name=session.get("user_name", "Guest") if guest_mode else session.get("user_name", ""),
            user_email=session.get("user_email", "Not set") if not guest_mode else "Guest",
            user_phone=session.get("user_phone", "Not set") if not guest_mode else "Not set",
            prefill_age=None if guest_mode else demographics.get("age"),
            prefill_gender=None if guest_mode else demographics.get("gender"),
            prefill_bmi=None if guest_mode else demographics.get("bmi"),
            error=validation_error,
            form_data=request.form.to_dict(),
            medical_disclaimer=_tr("disclaimer"),
            bmi_hint=_tr("bmi_hint"),
            bp_hint=_tr("bp_hint"),
            glucose_hint=_tr("glucose_hint"),
            lang=_get_lang(),
            guest_mode=guest_mode,
        )
    # Get form data (keep raw values for display)
    raw_gender = request.form["gender"]
    age = float(request.form["age"])
    raw_activity = request.form["activity"]
    glucose = float(request.form["glucose"])
    bp = float(request.form["bp"])
    bmi = float(request.form["bmi"])
    raw_smoking = request.form["smoking"]
    raw_alcohol = request.form["alcohol"]

    # Encode for model (must match training)
    gender = gender_map.get(raw_gender, 0)
    activity = activity_map.get(raw_activity, 0)
    smoking = smoking_map.get(raw_smoking, 0)
    alcohol = alcohol_map.get(raw_alcohol, 0)

    # Arrange in correct order for diabetes model
    data = pd.DataFrame([{
        "Gender": gender,
        "Age": age,
        "Physical Activity": activity,
        "Glucose": glucose,
        "Blood Pressure": bp,
        "BMI": bmi,
        "Smoking Status": smoking,
        "Alcohol Intake": alcohol,
    }])

    # Diabetes prediction probability
    try:
        diabetes_proba = model.predict_proba(data)[0][1]
    except Exception:
        diabetes_proba = None

    if diabetes_proba is not None:
        diabetes_risk = f"{diabetes_proba*100:.1f}%"
        result = "High Risk of Diabetes" if diabetes_proba >= 0.5 else "Low Risk of Diabetes"
    else:
        diabetes_risk = "N/A"
        result = "Prediction unavailable"

    # Heart disease prediction
    heart_pct = _predict_heart_risk_pct(gender, age, activity, glucose, bp, bmi, smoking, alcohol)
    heart_risk = f"{heart_pct:.1f}%"
    overall_pct = ((diabetes_proba * 100) + heart_pct) / 2 if diabetes_proba is not None else heart_pct
    overall_risk = f"{overall_pct:.1f}%"

    system_message = "Predictions combine trained models with clinical risk adjustments for heart health."
    explainability_items = _build_explainability(age, bmi, bp, glucose, raw_activity, raw_smoking, raw_alcohol)

    # Store in session for Advanced Features page
    diabetes_pct = diabetes_proba * 100 if diabetes_proba is not None else 0
    overall_pct = (diabetes_pct + heart_pct) / 2 if diabetes_proba is not None else heart_pct
    pred_sess = {
        "age": int(age), "gender": raw_gender, "bmi": bmi, "bp": bp, "glucose": glucose,
        "activity": raw_activity, "smoking": raw_smoking, "alcohol": raw_alcohol,
        "diabetes_risk_pct": diabetes_pct, "heart_risk_pct": heart_pct,
        "overall_risk_pct": overall_pct,
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    session["prediction_data"] = pred_sess
    if not guest_mode:
        _update_user_demographics(session["user_id"], age=int(age), gender=raw_gender, bmi=float(bmi))
        session["user_age"] = int(age)
        session["user_gender"] = raw_gender
        session["user_bmi"] = float(bmi)
        _save_prediction_snapshot(session["user_id"], pred_sess)
        _add_prediction_history(
            user_id=session["user_id"],
            age=int(age),
            gender=raw_gender,
            diabetes_risk=diabetes_risk,
            heart_risk=heart_risk,
            overall_risk=overall_risk,
        )
        weekly_plan_tasks = _build_weekly_plan_tasks(
            age=int(age),
            bmi=bmi,
            bp=bp,
            glucose=glucose,
            diabetes_pct=diabetes_pct,
            heart_pct=heart_pct,
            activity=raw_activity,
            smoking=raw_smoking,
            alcohol=raw_alcohol,
        )
        _save_care_plan_tasks(session["user_id"], weekly_plan_tasks)
        care_plan_tasks = _get_care_plan_tasks(session["user_id"], include_archived=False, limit=12)
        care_plan_stats = _care_plan_stats(session["user_id"])
        history_items = _get_prediction_history(session["user_id"], limit=20)
        reminders = _build_reminder_nudges(session["user_id"], history_items, overall_pct)
        trend_delta = _risk_trend_delta(history_items)
    else:
        session["guest_prediction"] = True
        care_plan_tasks = []
        care_plan_stats = {"total": 0, "completed": 0, "missed": 0, "pending": 0, "adherence": 0.0}
        history_items = []
        reminders = []
        trend_delta = None
    red_flag = bool(overall_pct >= 70 or heart_pct >= 65 or bp >= 160 or glucose >= 180)
    red_flag_message = (
        "Urgent risk signal detected. Use Emergency Context and contact your doctor immediately."
        if red_flag else ""
    )
    follow_up_actions = _build_follow_up_plan(
        age=int(age),
        bmi=bmi,
        bp=bp,
        glucose=glucose,
        diabetes_pct=diabetes_pct,
        heart_pct=heart_pct,
        activity=raw_activity,
        smoking=raw_smoking,
        alcohol=raw_alcohol,
    )
    what_if_rankings = _build_what_if_action_rankings(pred_sess)

    return render_template(
        "dashboard.html",
        age=int(age),
        gender=raw_gender,
        bmi=bmi,
        bp=bp,
        glucose=glucose,
        activity=raw_activity,
        smoking=raw_smoking,
        alcohol=raw_alcohol,
        diabetes_risk=diabetes_risk,
        heart_risk=heart_risk,
        overall_risk=overall_risk,
        system_message=system_message,
        result=result,
        explainability_items=explainability_items,
        follow_up_actions=follow_up_actions,
        care_plan_tasks=care_plan_tasks,
        care_plan_stats=care_plan_stats,
        reminders=reminders,
        trend_delta=trend_delta,
        red_flag=red_flag,
        red_flag_message=red_flag_message,
        what_if_input={"activity": raw_activity, "smoking": raw_smoking, "alcohol": raw_alcohol},
        what_if_result=None,
        what_if_rankings=what_if_rankings,
        medical_disclaimer=MEDICAL_DISCLAIMER,
        guest_mode=guest_mode,
    )

@app.route("/what_if", methods=["POST"])
def what_if():
    guest_mode = "user_id" not in session
    pred = session.get("prediction_data") or (_load_prediction_snapshot(session["user_id"]) if not guest_mode else None)
    if not pred:
        return redirect(url_for("predict_form"))

    activity = request.form.get("activity", pred.get("activity", "Moderate"))
    smoking = request.form.get("smoking", pred.get("smoking", "Never"))
    alcohol = request.form.get("alcohol", pred.get("alcohol", "Never"))

    if activity not in activity_map:
        activity = pred.get("activity", "Moderate")
    if smoking not in smoking_map:
        smoking = pred.get("smoking", "Never")
    if alcohol not in alcohol_map:
        alcohol = pred.get("alcohol", "Never")

    sim = _predict_risk_metrics(
        pred.get("gender", "Male"),
        pred.get("age", 40),
        activity,
        pred.get("glucose", 100),
        pred.get("bp", 120),
        pred.get("bmi", 24),
        smoking,
        alcohol,
    )
    baseline_overall = float(pred.get("overall_risk_pct", 0))
    change_pct = round(sim["overall_pct"] - baseline_overall, 1)
    if change_pct < 0:
        what_if_note = f"Good impact: overall risk improved by {abs(change_pct):.1f}% in this scenario."
    elif change_pct > 0:
        what_if_note = f"Risk increased by {change_pct:.1f}% in this scenario. Try a different habit combination."
    else:
        what_if_note = "No meaningful overall-risk change in this scenario."
    what_if_result = {
        "baseline_overall_pct": round(baseline_overall, 1),
        "new_diabetes_pct": sim["diabetes_pct"],
        "new_heart_pct": sim["heart_pct"],
        "new_overall_pct": sim["overall_pct"],
        "change_pct": change_pct,
        "note": what_if_note,
    }

    follow_up_actions = _build_follow_up_plan(
        age=int(pred.get("age", 40)),
        bmi=float(pred.get("bmi", 24)),
        bp=float(pred.get("bp", 120)),
        glucose=float(pred.get("glucose", 100)),
        diabetes_pct=float(pred.get("diabetes_risk_pct", 0)),
        heart_pct=float(pred.get("heart_risk_pct", 0)),
        activity=pred.get("activity", "Moderate"),
        smoking=pred.get("smoking", "Never"),
        alcohol=pred.get("alcohol", "Never"),
    )
    if not guest_mode:
        care_plan_tasks = _get_care_plan_tasks(session["user_id"], include_archived=False, limit=12)
        care_plan_stats = _care_plan_stats(session["user_id"])
        history_items = _get_prediction_history(session["user_id"], limit=20)
        reminders = _build_reminder_nudges(session["user_id"], history_items, baseline_overall)
        trend_delta = _risk_trend_delta(history_items)
    else:
        care_plan_tasks = []
        care_plan_stats = {"total": 0, "completed": 0, "missed": 0, "pending": 0, "adherence": 0.0}
        history_items = []
        reminders = []
        trend_delta = None
    red_flag = bool(baseline_overall >= 70 or float(pred.get("heart_risk_pct", 0)) >= 65 or float(pred.get("bp", 0)) >= 160 or float(pred.get("glucose", 0)) >= 180)
    red_flag_message = (
        "Urgent risk signal detected. Use Emergency Context and contact your doctor immediately."
        if red_flag else ""
    )

    return render_template(
        "dashboard.html",
        age=int(pred.get("age", 0)),
        gender=pred.get("gender", ""),
        bmi=pred.get("bmi", ""),
        bp=pred.get("bp", ""),
        glucose=pred.get("glucose", ""),
        activity=pred.get("activity", ""),
        smoking=pred.get("smoking", ""),
        alcohol=pred.get("alcohol", ""),
        diabetes_risk=f"{float(pred.get('diabetes_risk_pct', 0)):.1f}%",
        heart_risk=f"{float(pred.get('heart_risk_pct', 0)):.1f}%",
        overall_risk=f"{baseline_overall:.1f}%",
        system_message="What-if simulation compares lifestyle adjustments against your latest prediction.",
        result="What-if Simulation",
        explainability_items=_build_explainability(float(pred.get("age", 0)), float(pred.get("bmi", 0)), float(pred.get("bp", 0)), float(pred.get("glucose", 0)), pred.get("activity", "Moderate"), pred.get("smoking", "Never"), pred.get("alcohol", "Never")),
        follow_up_actions=follow_up_actions,
        care_plan_tasks=care_plan_tasks,
        care_plan_stats=care_plan_stats,
        reminders=reminders,
        trend_delta=trend_delta,
        red_flag=red_flag,
        red_flag_message=red_flag_message,
        what_if_input={"activity": activity, "smoking": smoking, "alcohol": alcohol},
        what_if_result=what_if_result,
        what_if_rankings=_build_what_if_action_rankings(pred),
        medical_disclaimer=MEDICAL_DISCLAIMER,
        guest_mode=guest_mode,
    )

@app.route("/advanced_analytics")
def advanced_analytics():
    """Advanced Health Analytics Page - All 7 new features"""
    if "user_id" not in session:
        return redirect(url_for("login"))
    pred = session.get("prediction_data") or _load_prediction_snapshot(session["user_id"])
    if not pred:
        return redirect(url_for("home"))
    
    # Extract user data
    age = pred["age"]
    bmi = pred["bmi"]
    bp = pred["bp"]
    glucose = pred["glucose"]
    smoking = pred["smoking"]
    alcohol = pred["alcohol"]
    activity = pred["activity"]
    gender = pred["gender"]
    diabetes_risk = pred["diabetes_risk_pct"]
    heart_risk = pred["heart_risk_pct"]
    
    # Calculate all analytics
    health_age_data = HealthAnalytics.calculate_health_age(
        age, bmi, bp, glucose, smoking, alcohol, activity
    )
    
    risk_acceleration = HealthAnalytics.calculate_risk_acceleration(
        diabetes_risk, heart_risk, age, bmi, bp, glucose, smoking, alcohol, activity
    )
    
    reversibility_score = HealthAnalytics.calculate_reversibility_score(
        diabetes_risk, heart_risk, bmi, bp, glucose, smoking, alcohol, activity
    )
    
    critical_thresholds = HealthAnalytics.detect_critical_thresholds(
        bmi, bp, glucose, smoking, diabetes_risk, heart_risk
    )
    
    risk_personality = HealthAnalytics.classify_risk_personality(
        age, bmi, bp, glucose, smoking, alcohol, activity, diabetes_risk, heart_risk
    )
    
    habit_ranking = HealthAnalytics.rank_habit_impact(
        diabetes_risk, heart_risk, bmi, bp, glucose, smoking, alcohol, activity, age
    )
    
    health_twin = HealthAnalytics.simulate_health_scenarios(
        age, bmi, bp, glucose, smoking, alcohol, activity, diabetes_risk, heart_risk
    )
    
    return render_template(
        "advanced_health_analytics.html",
        # User Profile
        age=age, gender=gender, bmi=bmi, bp=bp, glucose=glucose,
        activity=activity, smoking=smoking, alcohol=alcohol,
        diabetes_risk=f"{diabetes_risk:.1f}%",
        heart_risk=f"{heart_risk:.1f}%",
        # Feature 1: Health Age
        health_age_data=health_age_data,
        # Feature 2: Risk Acceleration
        risk_acceleration=risk_acceleration,
        # Feature 3: Reversibility Score
        reversibility_score=reversibility_score,
        # Feature 4: Critical Thresholds
        critical_thresholds=critical_thresholds,
        # Feature 5: Risk Personality
        risk_personality=risk_personality,
        # Feature 6: Habit Ranking
        habit_ranking=habit_ranking,
        # Feature 7: Health Digital Twin
        health_twin=health_twin
    )

if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG", "0") == "1")
