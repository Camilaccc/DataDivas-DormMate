"""Local DormMate demo. Run with Python 3.10+."""
import json
import sqlite3
from contextlib import closing
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from secrets import token_urlsafe
from urllib.parse import urlsplit

from matching import assess

ROOT = Path(__file__).resolve().parent
DB = ROOT / "demo.sqlite3"
STUDENTS = [
    (1, "Jamie Rivera", 800, "Early riser", 4),
    (2, "Maya Chen", 825, "Early riser", 5),
    (3, "Jordan Brooks", 940, "Night owl", 4),
    (4, "Sam Taylor", 1125, "Night owl", 2),
    (5, "Alex Morgan", 750, "Early riser", 4),
    (6, "Casey Patel", 1000, "Night owl", 3),
]
# Sample answers for the extra questionnaire fields.
DEMO_ANSWERS = {
    1: {"room_type": "Double", "move_in": "2027-08-24", "interests": "music, hiking"},
    2: {"room_type": "Double", "move_in": "2027-08-27", "interests": "music, cooking"},
    3: {"room_type": "Single", "move_in": "2027-08-30", "smoker": True},
    4: {"room_type": "Double", "move_in": "2027-09-15", "pets": True},
    5: {"room_type": "Single", "move_in": "2027-08-25", "interests": "hiking, games"},
}
FILES = {
    "/": ("index.html", "text/html"),
    "/index.html": ("index.html", "text/html"),
    "/housing.html": ("housing.html", "text/html"),
    "/sign-up.html": ("sign-up.html", "text/html"),
    "/edit-profile.html": ("edit-profile.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/account-created.html": ("account-created.html", "text/html"),
    "/dashboard.html": ("dashboard.html", "text/html"),
    "/styles.css": ("styles.css", "text/css"),
    "/dashboard.js": ("dashboard.js", "text/javascript"),
}

def connect():
    db = sqlite3.connect(DB)
    db.row_factory = sqlite3.Row
    return db

def initialize():
    with closing(connect()) as db, db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS students (
                id INTEGER PRIMARY KEY, name TEXT, budget INTEGER,
                sleep TEXT, cleanliness INTEGER
            );
            CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, student INTEGER);
            CREATE TABLE IF NOT EXISTS interests (
                sender INTEGER, recipient INTEGER, PRIMARY KEY (sender, recipient)
            );
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY, sender INTEGER, recipient INTEGER,
                body TEXT, sent_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
        """)
        db.executemany("INSERT OR IGNORE INTO students VALUES (?, ?, ?, ?, ?)", STUDENTS)

def read_student(db, student_id):
    return db.execute("SELECT * FROM students WHERE id = ?", (student_id,)).fetchone()

def mutually_interested(db, student, peer):
    count = db.execute("""
        SELECT COUNT(*) FROM interests
        WHERE (sender = ? AND recipient = ?) OR (sender = ? AND recipient = ?)
    """, (student, peer, peer, student)).fetchone()[0]
    return count == 2

class Handler(BaseHTTPRequestHandler):
    def respond(self, status, body, content_type="application/json", cookie=None):
        payload = json.dumps(body).encode() if content_type == "application/json" else body
        self.send_response(status)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        path = urlsplit(self.path).path
        if path in ("/signup2.html", "/account-created(1).html", "/account-created%281%29.html"):
            destination = "/sign-up.html" if path == "/signup2.html" else "/account-created.html"
            self.send_response(302)
            self.send_header("Location", destination)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if path in FILES:
            name, mime = FILES[path]
            return self.respond(200, (ROOT / name).read_bytes(), mime)
        if not path.startswith("/api/"):
            return self.respond(404, {"error": "Page unavailable."})
        with closing(connect()) as db:
            self.api(db, path)

    def do_POST(self):
        if self.headers.get_content_type() != "application/json":
            return self.respond(415, {"error": "Send JSON."})
        try:
            length = int(self.headers.get("Content-Length", 0))
            if not 0 < length <= 8192:
                return self.respond(400, {"error": "Invalid request length."})
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError
        except (ValueError, UnicodeError):
            return self.respond(400, {"error": "Invalid JSON."})
        with closing(connect()) as db:
            self.api(db, urlsplit(self.path).path, data)

    def api(self, db, path, data=None):
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        token = cookie["dormmate"].value if "dormmate" in cookie else ""
        if path == "/api/demo" and data is not None:
            student = data.get("student")
            if type(student) is not int or student not in (1, 2):
                return self.respond(400, {"error": "Choose Jamie or Maya."})
            new_token = token_urlsafe(32)
            with db:
                db.execute("DELETE FROM sessions WHERE token = ?", (token,))
                db.execute("INSERT INTO sessions VALUES (?, ?)", (new_token, student))
            return self.respond(200, {}, cookie=f"dormmate={new_token}; HttpOnly; SameSite=Strict; Path=/")
        session = db.execute("SELECT student FROM sessions WHERE token = ?", (token,)).fetchone()
        if not session:
            return self.respond(401, {"error": "Choose a demo account to continue."})
        student = session["student"]
        if path == "/api/dashboard" and data is None:
            profile = dict(read_student(db, student))
            my_answers = {**profile, **DEMO_ANSWERS.get(student, {})}
            cards = []
            for row in db.execute("SELECT * FROM students WHERE id != ?", (student,)):
                card = dict(row)
                peer = card["id"]
                card["sent"] = db.execute(
                    "SELECT 1 FROM interests WHERE sender = ? AND recipient = ?", (student, peer)
                ).fetchone() is not None
                card["matched"] = mutually_interested(db, student, peer)
                their_answers = {**card, **DEMO_ANSWERS.get(peer, {})}
                card.update(assess(my_answers, their_answers))
                cards.append(card)
            return self.respond(200, {"profile": profile, "cards": cards})
        if path == "/api/settings" and data is not None:
            name, budget = data.get("name"), data.get("budget")
            sleep, clean = data.get("sleep"), data.get("cleanliness")
            if not (isinstance(name, str) and 1 <= len(name.strip()) <= 60
                    and type(budget) is int and 0 <= budget <= 10000
                    and sleep in ("Early riser", "Night owl", "Flexible")
                    and type(clean) is int and 1 <= clean <= 5):
                return self.respond(400, {"error": "Check your display name and preferences."})
            with db:
                db.execute(
                    "UPDATE students SET name=?, budget=?, sleep=?, cleanliness=? WHERE id=?",
                    (name.strip(), budget, sleep, clean, student),
                )
            return self.respond(200, {})
        parts = path.strip("/").split("/")
        if len(parts) != 3 or parts[0] != "api" or not parts[2].isascii() or not parts[2].isdigit() or len(parts[2]) > 8:
            return self.respond(404, {"error": "Page unavailable."})
        peer = int(parts[2])
        if peer == student or not read_student(db, peer):
            return self.respond(404, {"error": "Student unavailable."})
        if parts[1] == "interest" and data is not None:
            with db:
                db.execute("INSERT OR IGNORE INTO interests VALUES (?, ?)", (student, peer))
            return self.respond(200, {"matched": mutually_interested(db, student, peer)})
        if parts[1] != "messages":
            return self.respond(404, {"error": "Page unavailable."})
        if not mutually_interested(db, student, peer):
            return self.respond(403, {"error": "You can chat once both students express interest."})
        if data is not None:
            body = data.get("body")
            if not isinstance(body, str) or not 1 <= len(body.strip()) <= 1000:
                return self.respond(400, {"error": "Enter a message between 1 and 1,000 characters."})
            with db:
                db.execute("INSERT INTO messages (sender, recipient, body) VALUES (?, ?, ?)",
                           (student, peer, body.strip()))
            return self.respond(201, {})
        rows = db.execute("""
            SELECT * FROM (
                SELECT id, sender, body, sent_at FROM messages
                WHERE (sender=? AND recipient=?) OR (sender=? AND recipient=?)
                ORDER BY id DESC LIMIT 200
            ) ORDER BY id
        """, (student, peer, peer, student))
        return self.respond(200, [dict(row) for row in rows])

if __name__ == "__main__":
    initialize()
    print("Open http://127.0.0.1:8765", flush=True)
    ThreadingHTTPServer(("127.0.0.1", 8765), Handler).serve_forever()


