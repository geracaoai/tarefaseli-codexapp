from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse
import json
import secrets
import sqlite3


BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DB_PATH = BASE_DIR / "tasks.db"

USERNAME = "elirigobeli"
PASSWORD = "geracaoai"

sessions: set[str] = set()


def init_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                description TEXT NOT NULL,
                priority TEXT NOT NULL CHECK(priority IN ('p1', 'p2', 'p3')),
                due_date TEXT NOT NULL,
                completed INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )


def row_to_task(row: sqlite3.Row) -> dict:
    return {
        "id": row["id"],
        "name": row["name"],
        "description": row["description"],
        "priority": row["priority"],
        "due_date": row["due_date"],
        "completed": bool(row["completed"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def validate_task(payload: dict) -> tuple[bool, str]:
    name = str(payload.get("name", "")).strip()
    description = str(payload.get("description", "")).strip()
    priority = str(payload.get("priority", "")).strip().lower()
    due_date = str(payload.get("due_date", "")).strip()

    if not name:
        return False, "Informe o nome da tarefa."
    if not description:
        return False, "Informe a descricao da tarefa."
    if priority not in {"p1", "p2", "p3"}:
        return False, "Prioridade invalida."
    if not due_date:
        return False, "Informe a data de vencimento."
    return True, ""


class TaskHandler(BaseHTTPRequestHandler):
    server_version = "TaskControl/1.0"

    def log_message(self, format: str, *args) -> None:
        return

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/session":
            return self.json_response({"authenticated": self.is_authenticated()})
        if parsed.path == "/api/tasks":
            if not self.require_auth():
                return
            return self.list_tasks()
        return self.serve_static(parsed.path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/login":
            return self.login()
        if parsed.path == "/api/logout":
            return self.logout()
        if parsed.path == "/api/tasks":
            if not self.require_auth():
                return
            return self.create_task()
        return self.not_found()

    def do_PUT(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/tasks/"):
            if not self.require_auth():
                return
            return self.update_task(parsed.path)
        return self.not_found()

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/tasks/"):
            if not self.require_auth():
                return
            return self.delete_task(parsed.path)
        return self.not_found()

    def get_session_id(self) -> str | None:
        header = self.headers.get("Cookie")
        if not header:
            return None
        jar = cookies.SimpleCookie(header)
        morsel = jar.get("task_session")
        return morsel.value if morsel else None

    def is_authenticated(self) -> bool:
        session_id = self.get_session_id()
        return bool(session_id and session_id in sessions)

    def require_auth(self) -> bool:
        if self.is_authenticated():
            return True
        self.json_response({"error": "Sessao expirada. Faca login novamente."}, status=401)
        return False

    def read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", 0))
        if length == 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {}

    def json_response(self, data: dict | list, status: int = 200, headers: dict | None = None) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        if headers:
            for key, value in headers.items():
                self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def serve_static(self, path: str) -> None:
        file_path = STATIC_DIR / "index.html" if path in {"", "/"} else STATIC_DIR / path.lstrip("/")
        if not file_path.exists() or not file_path.is_file() or STATIC_DIR not in file_path.resolve().parents:
            return self.not_found()

        content_types = {
            ".html": "text/html; charset=utf-8",
            ".css": "text/css; charset=utf-8",
            ".js": "application/javascript; charset=utf-8",
            ".svg": "image/svg+xml",
        }
        body = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_types.get(file_path.suffix, "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def login(self) -> None:
        payload = self.read_json()
        if payload.get("username") != USERNAME or payload.get("password") != PASSWORD:
            return self.json_response({"error": "Usuario ou senha invalidos."}, status=401)

        session_id = secrets.token_urlsafe(32)
        sessions.add(session_id)
        headers = {"Set-Cookie": f"task_session={session_id}; HttpOnly; SameSite=Lax; Path=/"}
        self.json_response({"ok": True}, headers=headers)

    def logout(self) -> None:
        session_id = self.get_session_id()
        if session_id:
            sessions.discard(session_id)
        headers = {"Set-Cookie": "task_session=; Max-Age=0; HttpOnly; SameSite=Lax; Path=/"}
        self.json_response({"ok": True}, headers=headers)

    def list_tasks(self) -> None:
        with sqlite3.connect(DB_PATH) as conn:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                """
                SELECT * FROM tasks
                ORDER BY
                    completed ASC,
                    CASE priority WHEN 'p1' THEN 1 WHEN 'p2' THEN 2 ELSE 3 END,
                    due_date ASC,
                    id DESC
                """
            ).fetchall()
        self.json_response([row_to_task(row) for row in rows])

    def create_task(self) -> None:
        payload = self.read_json()
        ok, message = validate_task(payload)
        if not ok:
            return self.json_response({"error": message}, status=400)

        completed = 1 if payload.get("completed") else 0
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.execute(
                """
                INSERT INTO tasks (name, description, priority, due_date, completed)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    payload["name"].strip(),
                    payload["description"].strip(),
                    payload["priority"].lower(),
                    payload["due_date"],
                    completed,
                ),
            )
            task_id = cursor.lastrowid
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        self.json_response(row_to_task(row), status=201)

    def update_task(self, path: str) -> None:
        task_id = self.extract_task_id(path)
        if task_id is None:
            return self.not_found()

        payload = self.read_json()
        ok, message = validate_task(payload)
        if not ok:
            return self.json_response({"error": message}, status=400)

        completed = 1 if payload.get("completed") else 0
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.execute(
                """
                UPDATE tasks
                SET name = ?, description = ?, priority = ?, due_date = ?,
                    completed = ?, updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (
                    payload["name"].strip(),
                    payload["description"].strip(),
                    payload["priority"].lower(),
                    payload["due_date"],
                    completed,
                    task_id,
                ),
            )
            if cursor.rowcount == 0:
                return self.not_found()
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        self.json_response(row_to_task(row))

    def delete_task(self, path: str) -> None:
        task_id = self.extract_task_id(path)
        if task_id is None:
            return self.not_found()
        with sqlite3.connect(DB_PATH) as conn:
            cursor = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        if cursor.rowcount == 0:
            return self.not_found()
        self.json_response({"ok": True})

    def extract_task_id(self, path: str) -> int | None:
        try:
            return int(path.rstrip("/").split("/")[-1])
        except ValueError:
            return None

    def not_found(self) -> None:
        self.json_response({"error": "Nao encontrado."}, status=404)


if __name__ == "__main__":
    init_db()
    server = ThreadingHTTPServer(("127.0.0.1", 8000), TaskHandler)
    print("Aplicacao de tarefas rodando em http://127.0.0.1:8000")
    server.serve_forever()
