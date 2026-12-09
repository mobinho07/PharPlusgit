import os
import re
from datetime import datetime
from flask import Blueprint, request, jsonify

logs_api = Blueprint("logs_api", __name__)

# Dossier logs (non public, ignoré par Git)
BASE_DIR = os.path.dirname(os.path.dirname(__file__))   # .../Server
LOG_DIR = os.path.join(BASE_DIR, "logs")
os.makedirs(LOG_DIR, exist_ok=True)

MAX_LINE_LEN = 2000  # limite sécurité
MAX_BATCH_LINES = 100

_SENSITIVE_RE = re.compile(
    r'("(?:password|mot_de_passe|new_password|token|authorization)"\s*:\s*)"[^"]*"',
    re.IGNORECASE,
)


def _sanitize_line(line: str) -> str:
    line = (line or "").replace("\r", " ").replace("\n", " ").strip()
    if not line:
        return ""
    line = _SENSITIVE_RE.sub(r'\1"[REDACTED]"', line)
    if len(line) > MAX_LINE_LEN:
        line = line[:MAX_LINE_LEN] + "…[TRUNCATED]"
    return line


def _append_line(line: str):
    clean = _sanitize_line(line)
    if not clean:
        return

    filename = f"pharplus_{datetime.now().strftime('%Y%m%d')}.log"
    filepath = os.path.join(LOG_DIR, filename)

    with open(filepath, "a", encoding="utf-8") as f:
        f.write(clean + "\n")


@logs_api.post("")
def write_client_log():
    data = request.get_json(silent=True) or {}

    # ✅ batch plafonné
    lines = data.get("lines")
    if isinstance(lines, list) and lines:
        batch = lines[:MAX_BATCH_LINES]
        written = 0
        for line in batch:
            if isinstance(line, str) and line.strip():
                _append_line(line)
                written += 1
        return jsonify({"success": True, "count": written}), 200

    # ✅ single
    line = data.get("line")
    if isinstance(line, str) and line.strip():
        _append_line(line)
        return jsonify({"success": True, "count": 1}), 200

    return jsonify({"success": False, "error": "Missing 'line' or 'lines'"}), 400