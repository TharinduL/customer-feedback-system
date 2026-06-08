from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
import traceback


BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "database" / "feedback.db"
STATIC_DIR = BASE_DIR / "static"
SESSION_COOKIE = "feedback_session"
SESSION_TTL_SECONDS = 60 * 60 * 8


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120000)
    return base64.b64encode(salt + digest).decode("ascii")


def verify_password(password, stored):
    raw = base64.b64decode(stored.encode("ascii"))
    salt, expected = raw[:16], raw[16:]
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120000)
    return hmac.compare_digest(actual, expected)


def now():
    return int(time.time())


def safe_print(message):
    try:
        print(message, flush=True)
    except OSError:
        pass


def init_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    schema = (BASE_DIR / "database" / "schema.sql").read_text(encoding="utf-8")
    with get_db() as conn:
        conn.executescript(schema)
        admin_email = os.getenv("ADMIN_EMAIL", "admin@example.com")
        admin_password = os.getenv("ADMIN_PASSWORD", "admin123")
        exists = conn.execute("SELECT id FROM users WHERE email = ?", (admin_email,)).fetchone()
        if not exists:
            conn.execute(
                "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
                ("Admin", admin_email, hash_password(admin_password), "admin"),
            )


class AppHandler(SimpleHTTPRequestHandler):
    server_version = "CustomerFeedbackHTTP/1.0"

    def log_message(self, format, *args):
        print("%s - %s" % (self.address_string(), format % args))

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/":
            return self.serve_file(STATIC_DIR / "index.html", "text/html")
        if path == "/admin":
            return self.serve_file(STATIC_DIR / "admin.html", "text/html")
        if path.startswith("/static/"):
            return self.serve_static(path)
        if path == "/api/me":
            return self.handle_me()
        if path == "/api/feedback":
            return self.require_admin(self.handle_feedback_list)
        if path == "/api/stats":
            return self.require_admin(self.handle_stats)
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_POST(self):
        path = urlparse(self.path).path
        if path == "/api/feedback":
            return self.handle_feedback_create()
        if path == "/api/login":
            return self.handle_login()
        if path == "/api/logout":
            return self.handle_logout()
        if path.startswith("/api/feedback/") and path.endswith("/reply"):
            return self.require_admin(lambda: self.handle_reply(path))
        if path.startswith("/api/feedback/") and path.endswith("/status"):
            return self.require_admin(lambda: self.handle_status(path))
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def serve_static(self, path):
        rel = path.removeprefix("/static/")
        target = (STATIC_DIR / rel).resolve()
        if STATIC_DIR.resolve() not in target.parents and target != STATIC_DIR.resolve():
            return self.send_error(HTTPStatus.FORBIDDEN, "Forbidden")
        content_type = {
            ".css": "text/css",
            ".js": "application/javascript",
            ".png": "image/png",
            ".jpg": "image/jpeg",
            ".svg": "image/svg+xml",
        }.get(target.suffix, "application/octet-stream")
        return self.serve_file(target, content_type)

    def serve_file(self, path, content_type):
        if not path.exists():
            return self.send_error(HTTPStatus.NOT_FOUND, "Not found")
        body = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except json.JSONDecodeError:
            self.send_json({"error": "Invalid JSON"}, HTTPStatus.BAD_REQUEST)
            return None

    def send_json(self, payload, status=HTTPStatus.OK, headers=None):
        body = json.dumps(payload, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def current_user(self):
        cookie = self.headers.get("Cookie", "")
        token = None
        for part in cookie.split(";"):
            key, _, value = part.strip().partition("=")
            if key == SESSION_COOKIE:
                token = value
        if not token:
            return None
        with get_db() as conn:
            row = conn.execute(
                """
                SELECT users.id, users.name, users.email, users.role
                FROM sessions
                JOIN users ON users.id = sessions.user_id
                WHERE sessions.token = ? AND sessions.expires_at > ?
                """,
                (token, now()),
            ).fetchone()
            return dict(row) if row else None

    def require_admin(self, handler):
        user = self.current_user()
        if not user or user["role"] != "admin":
            return self.send_json({"error": "Login required"}, HTTPStatus.UNAUTHORIZED)
        return handler()

    def handle_me(self):
        return self.send_json({"user": self.current_user()})

    def handle_login(self):
        data = self.read_json()
        if data is None:
            return
        email = data.get("email", "").strip().lower()
        password = data.get("password", "")
        with get_db() as conn:
            user = conn.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
            if not user or not verify_password(password, user["password_hash"]):
                return self.send_json({"error": "Invalid email or password"}, HTTPStatus.UNAUTHORIZED)
            token = secrets.token_urlsafe(32)
            conn.execute(
                "INSERT INTO sessions (token, user_id, expires_at) VALUES (?, ?, ?)",
                (token, user["id"], now() + SESSION_TTL_SECONDS),
            )
        headers = {"Set-Cookie": f"{SESSION_COOKIE}={token}; HttpOnly; SameSite=Lax; Path=/; Max-Age={SESSION_TTL_SECONDS}"}
        return self.send_json({"ok": True}, headers=headers)

    def handle_logout(self):
        token = None
        for part in self.headers.get("Cookie", "").split(";"):
            key, _, value = part.strip().partition("=")
            if key == SESSION_COOKIE:
                token = value
        with get_db() as conn:
            if token:
                conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
        headers = {"Set-Cookie": f"{SESSION_COOKIE}=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0"}
        return self.send_json({"ok": True}, headers=headers)

    def handle_feedback_create(self):
        data = self.read_json()
        if data is None:
            return
        required = ["name", "email", "title", "message", "category", "rating"]
        missing = [field for field in required if not str(data.get(field, "")).strip()]
        if missing:
            return self.send_json({"error": "Missing required fields", "fields": missing}, HTTPStatus.BAD_REQUEST)
        rating = int(data.get("rating", 0))
        if rating < 1 or rating > 5:
            return self.send_json({"error": "Rating must be between 1 and 5"}, HTTPStatus.BAD_REQUEST)
        ticket_id = "FB-" + secrets.token_hex(4).upper()
        with get_db() as conn:
            customer = conn.execute("SELECT id FROM customers WHERE email = ?", (data["email"].strip().lower(),)).fetchone()
            if customer:
                customer_id = customer["id"]
                conn.execute(
                    "UPDATE customers SET name = ?, phone = ? WHERE id = ?",
                    (data["name"].strip(), data.get("phone", "").strip(), customer_id),
                )
            else:
                cur = conn.execute(
                    "INSERT INTO customers (name, email, phone) VALUES (?, ?, ?)",
                    (data["name"].strip(), data["email"].strip().lower(), data.get("phone", "").strip()),
                )
                customer_id = cur.lastrowid
            conn.execute(
                """
                INSERT INTO feedback (ticket_id, customer_id, title, message, category, rating, status)
                VALUES (?, ?, ?, ?, ?, ?, 'new')
                """,
                (
                    ticket_id,
                    customer_id,
                    data["title"].strip(),
                    data["message"].strip(),
                    data["category"].strip(),
                    rating,
                ),
            )
        return self.send_json({"ok": True, "ticket_id": ticket_id}, HTTPStatus.CREATED)

    def handle_feedback_list(self):
        with get_db() as conn:
            rows = conn.execute(
                """
                SELECT feedback.*, customers.name AS customer_name, customers.email, customers.phone
                FROM feedback
                JOIN customers ON customers.id = feedback.customer_id
                ORDER BY feedback.created_at DESC
                """
            ).fetchall()
            replies = conn.execute(
                """
                SELECT feedback_replies.*, users.name AS user_name
                FROM feedback_replies
                JOIN users ON users.id = feedback_replies.user_id
                ORDER BY feedback_replies.created_at ASC
                """
            ).fetchall()
        grouped = {}
        for reply in replies:
            grouped.setdefault(reply["feedback_id"], []).append(dict(reply))
        items = []
        for row in rows:
            item = dict(row)
            item["replies"] = grouped.get(row["id"], [])
            items.append(item)
        return self.send_json({"items": items})

    def handle_stats(self):
        with get_db() as conn:
            total = conn.execute("SELECT COUNT(*) AS total FROM feedback").fetchone()["total"]
            avg = conn.execute("SELECT ROUND(AVG(rating), 2) AS avg_rating FROM feedback").fetchone()["avg_rating"] or 0
            by_status = conn.execute("SELECT status, COUNT(*) AS count FROM feedback GROUP BY status").fetchall()
            by_category = conn.execute("SELECT category, COUNT(*) AS count FROM feedback GROUP BY category").fetchall()
        return self.send_json(
            {
                "total": total,
                "avg_rating": avg,
                "by_status": [dict(row) for row in by_status],
                "by_category": [dict(row) for row in by_category],
            }
        )

    def handle_reply(self, path):
        data = self.read_json()
        if data is None:
            return
        message = data.get("message", "").strip()
        if not message:
            return self.send_json({"error": "Reply message is required"}, HTTPStatus.BAD_REQUEST)
        feedback_id = int(path.split("/")[3])
        user = self.current_user()
        with get_db() as conn:
            exists = conn.execute("SELECT id FROM feedback WHERE id = ?", (feedback_id,)).fetchone()
            if not exists:
                return self.send_json({"error": "Feedback not found"}, HTTPStatus.NOT_FOUND)
            conn.execute(
                "INSERT INTO feedback_replies (feedback_id, user_id, message) VALUES (?, ?, ?)",
                (feedback_id, user["id"], message),
            )
            conn.execute("UPDATE feedback SET status = 'in_progress', updated_at = CURRENT_TIMESTAMP WHERE id = ?", (feedback_id,))
        return self.send_json({"ok": True})

    def handle_status(self, path):
        data = self.read_json()
        if data is None:
            return
        status = data.get("status")
        if status not in {"new", "in_progress", "resolved", "closed"}:
            return self.send_json({"error": "Invalid status"}, HTTPStatus.BAD_REQUEST)
        feedback_id = int(path.split("/")[3])
        with get_db() as conn:
            conn.execute("UPDATE feedback SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (status, feedback_id))
        return self.send_json({"ok": True})


def main():
    init_db()
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "8000"))
    server = ThreadingHTTPServer((host, port), AppHandler)
    safe_print(f"Customer feedback system running at http://{host}:{port}")
    safe_print("Admin login: admin@example.com / admin123")
    server.serve_forever()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        (BASE_DIR / "server-error.log").write_text(traceback.format_exc(), encoding="utf-8")
        raise
