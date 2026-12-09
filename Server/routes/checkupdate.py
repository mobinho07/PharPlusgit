from flask import Blueprint, jsonify
from config import Config
import subprocess
import os
import sys

system_bp = Blueprint("system_bp", __name__)

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SERVER_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

@system_bp.route("/version", methods=["GET"])
def system_version():
    try:
        result = subprocess.run(
            ["git", "describe", "--tags", "--always"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True
        )
        branch = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True
        )

        return jsonify({
            "success": True,
            "version": result.stdout.strip(),
            "branch": branch.stdout.strip()
        })

    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500


@system_bp.route("/update", methods=["POST"])
def system_update():
    if not Config.ALLOW_GIT_UPDATE:
        return jsonify({
            "success": False,
            "error": "Mise à jour Git à distance désactivée par sécurité (activer PHARMAPLUS_ALLOW_GIT_UPDATE=1 dans .env si souhaité)."
        }), 403

    try:
        branch_res = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True
        )
        current_branch = branch_res.stdout.strip() or "main"

        pull_result = subprocess.run(
            ["git", "pull", "origin", current_branch],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True
        )

        if pull_result.returncode != 0:
            return jsonify({
                "success": False,
                "error": pull_result.stderr
            }), 500

        req_file = os.path.join(SERVER_DIR, "requirements.txt")
        pip_result = subprocess.run(
            [sys.executable, "-m", "pip", "install", "-r", req_file],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True
        )

        return jsonify({
            "success": True,
            "message": f"Mise à jour terminée sur la branche '{current_branch}'. Redémarre l'application.",
            "branch": current_branch,
            "git": pull_result.stdout,
            "pip": pip_result.stdout
        })

    except Exception as e:
        return jsonify({
            "success": False,
            "error": str(e)
        }), 500