"""PyNexus backend — SEN GROUP 06.

A small Flask application that delegates identity and row-level authorization to
Supabase Auth/Postgres. No service-role key is used by this app.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
from datetime import datetime, timedelta, timezone
from functools import wraps
from typing import Any
from urllib.parse import quote

import requests
from dotenv import load_dotenv

load_dotenv()

from flask import Flask, g, jsonify, render_template, request

app = Flask(__name__, template_folder="templates", static_folder="static")
app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET_KEY") or secrets.token_hex(32)
app.config["JSON_SORT_KEYS"] = False

SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_PUBLISHABLE_KEY = os.getenv("SUPABASE_PUBLISHABLE_KEY", "")
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY", "")
SHARE_PASSWORD_PEPPER = os.getenv("SHARE_PASSWORD_PEPPER", "")
APP_BASE_URL = os.getenv("APP_BASE_URL", "https://pynexus-iota.vercel.app").rstrip("/")
REQUEST_TIMEOUT = 15


class ApiError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.message = message
        self.status = status


def json_body() -> dict[str, Any]:
    return request.get_json(silent=True) or {}


def api_response(data: Any, status: int = 200):
    return jsonify(data), status


def supabase_ready() -> bool:
    return bool(SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY and SUPABASE_ANON_KEY)


def request_headers(token: str | None = None, *, anon: bool = False, prefer: str | None = None):
    key = SUPABASE_ANON_KEY if anon else SUPABASE_PUBLISHABLE_KEY
    headers = {"apikey": key, "Accept": "application/json"}
    bearer = SUPABASE_ANON_KEY if anon else token
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
    if prefer:
        headers["Prefer"] = prefer
    return headers


def decode_response(response: requests.Response):
    try:
        payload = response.json()
    except ValueError:
        payload = {"message": response.text[:300]}

    if response.status_code >= 400:
        if not isinstance(payload, dict):
            payload = {"message": "The upstream service returned an unexpected response."}
        code = str(payload.get("code") or "").lower()
        message = payload.get("message") or payload.get("msg") or payload.get("error_description") or payload.get("error") or "The database request failed."
        if isinstance(message, dict):
            message = message.get("message", "The request failed.")
        normalized = str(message).lower()
        if code == "invalid_api_key" or "invalid api key" in normalized:
            raise ApiError("PyNexus could not authenticate with its Supabase project. The project URL and API key must belong to the same project.", 503)
        if "invalid login credentials" in normalized or code in ("invalid_credentials", "invalid_grant"):
            raise ApiError("The email or password is incorrect.", 401)
        raise ApiError(str(message), response.status_code)
    return payload

def sb_request(method: str, path: str, token: str, *, payload=None, params=None, prefer=None):
    if not supabase_ready():
        raise ApiError("The database connection is not configured yet.", 503)
    headers = request_headers(token, prefer=prefer)
    if payload is not None:
        headers["Content-Type"] = "application/json"
    response = requests.request(
        method,
        f"{SUPABASE_URL}/rest/v1/{path.lstrip('/')}",
        headers=headers,
        json=payload,
        params=params,
        timeout=REQUEST_TIMEOUT,
    )
    return decode_response(response)


def auth_request(path: str, *, method="POST", payload=None, token=None):
    if not supabase_ready():
        raise ApiError("Authentication is not configured yet.", 503)
    headers = request_headers(token)
    if payload is not None:
        headers["Content-Type"] = "application/json"
    response = requests.request(
        method,
        f"{SUPABASE_URL}/auth/v1/{path.lstrip('/')}",
        headers=headers,
        json=payload,
        timeout=REQUEST_TIMEOUT,
    )
    return decode_response(response)


def _is_secure_request() -> bool:
    return request.is_secure or request.headers.get("X-Forwarded-Proto", "").lower() == "https" or os.getenv("VERCEL") == "1"


@app.after_request
def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if request.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    if getattr(g, "new_auth_tokens", None):
        tokens = g.new_auth_tokens
        secure = _is_secure_request()
        if tokens.get("access_token"):
            response.set_cookie(
                "pynexus_access", tokens["access_token"],
                max_age=int(tokens.get("expires_in", 3600)),
                httponly=True, secure=secure, samesite="Lax", path="/",
            )
        if tokens.get("refresh_token"):
            response.set_cookie(
                "pynexus_refresh", tokens["refresh_token"],
                max_age=60 * 60 * 24 * 30,
                httponly=True, secure=secure, samesite="Lax", path="/",
            )
    if getattr(g, "clear_auth_cookies", False):
        secure = _is_secure_request()
        response.delete_cookie("pynexus_access", path="/", secure=secure, httponly=True, samesite="Lax")
        response.delete_cookie("pynexus_refresh", path="/", secure=secure, httponly=True, samesite="Lax")
    return response


def current_identity():
    """Return (user, access_token), refreshing an expired access token when possible."""
    access = request.cookies.get("pynexus_access")
    refresh = request.cookies.get("pynexus_refresh")
    if not access and not refresh:
        return None, None

    if access:
        try:
            user = auth_request("user", method="GET", token=access)
            if user and user.get("id"):
                return user, access
        except ApiError as exc:
            if exc.status not in (400, 401, 403):
                raise

    if refresh:
        try:
            tokens = auth_request("token?grant_type=refresh_token", payload={"refresh_token": refresh})
            if tokens.get("access_token") and tokens.get("refresh_token") and tokens.get("user"):
                g.new_auth_tokens = tokens
                return tokens["user"], tokens["access_token"]
        except ApiError as exc:
            if exc.status not in (400, 401, 403):
                raise
        # Do not leave stale cookies behind after a rotated, expired or revoked
        # refresh token; otherwise every later request can fail in a loop.
        g.clear_auth_cookies = True
    return None, None


def require_identity():
    user, token = current_identity()
    if not user or not token:
        raise ApiError("Please sign in to continue.", 401)
    return user, token


def current_membership(user: dict, token: str):
    rows = sb_request(
        "GET", "pynexus_members", token,
        params={
            "select": "id,workspace_id,user_id,full_name,email,matric_number,role,created_at",
            "user_id": f"eq.{user['id']}",
            "limit": "1",
        },
    )
    return rows[0] if rows else None


def require_context():
    user, token = require_identity()
    member = current_membership(user, token)
    if not member:
        raise ApiError("Your PyNexus account profile could not be loaded. Please sign in again.", 403)
    return user, token, member


def require_admin(user: dict, token: str, member: dict):
    if member.get("role") != "admin":
        raise ApiError("Only a project administrator can do that.", 403)


def require_project_access(user: dict, token: str, project_id: str, *, admin=False):
    """Return a project and its current user's project membership."""
    project_rows = sb_request(
        "GET", "pynexus_projects", token,
        params={"select": "id,workspace_id,name,description,accent,is_archived,created_by,created_at,updated_at",
                "id": f"eq.{project_id}", "limit": "1"},
    )
    if not project_rows:
        raise ApiError("Project not found or you do not have access to it.", 404)
    memberships = sb_request(
        "GET", "pynexus_project_members", token,
        params={"select": "project_id,user_id,role",
                "project_id": f"eq.{project_id}", "user_id": f"eq.{user['id']}", "limit": "1"},
    )
    if not memberships:
        raise ApiError("You are not a member of this project.", 403)
    membership = memberships[0]
    if admin and membership.get("role") != "admin":
        raise ApiError("Only a project admin can do that.", 403)
    return project_rows[0], membership


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_share_password(password: str) -> str | None:
    if not password:
        return None
    if not SHARE_PASSWORD_PEPPER:
        raise ApiError("Share-password protection is not configured.", 503)
    return hmac.new(
        SHARE_PASSWORD_PEPPER.encode("utf-8"),
        password.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def insert_activity(token: str, member: dict, event_type: str, details: dict, project_id=None, task_id=None):
    sb_request(
        "POST", "pynexus_activity", token,
        payload={
            "workspace_id": member["workspace_id"],
            "project_id": project_id,
            "task_id": task_id,
            "actor_id": member["user_id"],
            "event_type": event_type,
            "details": details,
        },
        prefer="return=minimal",
    )


def safe_text(value, field: str, maximum: int, *, required=False):
    value = str(value or "").strip()
    if required and not value:
        raise ApiError(f"{field} is required.")
    if len(value) > maximum:
        raise ApiError(f"{field} must be {maximum} characters or fewer.")
    return value

def normalize_matric_number(value: Any) -> str:
    matric = re.sub(r"\s+", "", safe_text(value, "Matric number", 30, required=True)).upper()
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9/.-]{4,29}", matric):
        raise ApiError("Enter a valid matric number using 5–30 letters, numbers, /, . or -.")
    return matric


@app.errorhandler(ApiError)
def handle_api_error(error: ApiError):
    return api_response({"error": error.message}, error.status)


@app.errorhandler(requests.RequestException)
def handle_network_error(error):
    app.logger.warning("Supabase network request failed: %s", error)
    return api_response({"error": "Could not reach the data service. Please try again."}, 503)


@app.errorhandler(404)
def handle_not_found(_error):
    if request.path.startswith("/api/"):
        return api_response({"error": "That API route does not exist."}, 404)
    return render_template("index.html", share_token=None)


@app.get("/")
def home():
    return render_template("index.html", share_token=None)


@app.get("/join/<token>")
def join_page(token):
    return render_template("index.html", share_token=None, invite_token=token)


@app.get("/s/<token>")
def shared_page(token):
    return render_template("index.html", share_token=token)


@app.get("/api/health")
def health():
    return api_response({
        "ok": True,
        "service": "PyNexus",
        "group": "SEN GROUP 06",
        "database_configured": supabase_ready(),
    })


@app.post("/api/auth/signup")
def signup():
    data = json_body()
    email = safe_text(data.get("email"), "Email", 254, required=True).lower()
    password = str(data.get("password") or "")
    full_name = safe_text(data.get("full_name"), "Full name", 100, required=True)
    matric_number = normalize_matric_number(data.get("matric_number"))
    if len(password) < 8:
        raise ApiError("Use a password with at least 8 characters.")
    if not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", email):
        raise ApiError("Enter a valid email address.")

    # Pin the confirmation redirect to the live app as a fallback if the
    # hosted Supabase setting is ever re-enabled; never fall back to localhost.
    redirect_to = quote(APP_BASE_URL, safe="")
    result = auth_request(f"signup?redirect_to={redirect_to}", payload={
        "email": email,
        "password": password,
        "data": {"full_name": full_name, "matric_number": matric_number},
    })
    session = result.get("session") or result
    if session.get("access_token") and session.get("refresh_token"):
        g.new_auth_tokens = session
        return api_response({"ok": True, "signed_in": True, "message": "Your account is ready."}, 201)

    # Never show a false success state. PyNexus expects an immediate session;
    # a user object without tokens means Supabase still requires confirmation.
    raise ApiError(
        "Supabase is still asking for email confirmation. Turn off Confirm email in the PyNexus Supabase Auth provider settings, then try again.",
        503,
    )


@app.post("/api/auth/login")
def login():
    data = json_body()
    email = safe_text(data.get("email"), "Email", 254, required=True).lower()
    password = str(data.get("password") or "")
    if not password:
        raise ApiError("Password is required.")
    tokens = auth_request("token?grant_type=password", payload={"email": email, "password": password})
    if not tokens.get("access_token") or not tokens.get("refresh_token"):
        raise ApiError("The email or password is incorrect.", 401)
    g.new_auth_tokens = tokens
    return api_response({"ok": True, "user": tokens.get("user", {})})


@app.post("/api/auth/logout")
def logout():
    access = request.cookies.get("pynexus_access")
    if access:
        try:
            auth_request("logout", token=access)
        except ApiError:
            pass
    g.clear_auth_cookies = True
    return api_response({"ok": True})


@app.get("/api/me")
def me():
    user, token, member = require_context()
    return api_response({
        "authenticated": True,
        "needs_workspace": False,
        "user": {
            "id": user.get("id"),
            "email": user.get("email"),
            "full_name": member.get("full_name", ""),
            "matric_number": member.get("matric_number", ""),
        },
        "member": member,
    })



@app.post("/api/invites/accept")
def accept_invite():
    user, token = require_identity()
    invite = safe_text(json_body().get("invite_token"), "Invite link", 200, required=True)
    result = sb_request(
        "POST", "rpc/pynexus_accept_invite", token,
        payload={"p_token_hash": hash_token(invite)},
    )
    return api_response({"ok": True, "membership": result})

@app.get("/api/projects")
def list_projects():
    user, token, member = require_context()
    projects = sb_request(
        "GET", "pynexus_projects", token,
        params={"select": "*", "workspace_id": f"eq.{member['workspace_id']}",
                "order": "created_at.desc"},
    )
    memberships = sb_request(
        "GET", "pynexus_project_members", token,
        params={"select": "project_id,role", "user_id": f"eq.{user['id']}"},
    )
    roles = {row["project_id"]: row["role"] for row in memberships}
    visible = []
    for item in projects:
        role = roles.get(item["id"])
        if role:
            item["role"] = role
            visible.append(item)
    return api_response({"projects": visible})


@app.post("/api/projects")
def create_project():
    user, token, member = require_context()
    data = json_body()
    name = safe_text(data.get("name"), "Project name", 100, required=True)
    description = safe_text(data.get("description"), "Description", 1000)
    accent = data.get("accent") if data.get("accent") in ("green", "blue", "amber", "violet") else "green"
    rows = sb_request(
        "POST", "pynexus_projects", token,
        payload={
            "workspace_id": member["workspace_id"],
            "name": name,
            "description": description,
            "accent": accent,
            "created_by": user["id"],
        },
        prefer="return=representation",
    )
    project = rows[0]
    project["role"] = "admin"
    insert_activity(token, member, "project_created", {"name": name}, project_id=project["id"])
    return api_response({"project": project}, 201)

@app.patch("/api/projects/<project_id>")
def update_project(project_id):
    user, token, member = require_context()
    project, _ = require_project_access(user, token, project_id, admin=True)
    data = json_body()
    updates = {}
    if "name" in data:
        updates["name"] = safe_text(data["name"], "Project name", 100, required=True)
    if "description" in data:
        updates["description"] = safe_text(data["description"], "Description", 1000)
    if "is_archived" in data:
        updates["is_archived"] = bool(data["is_archived"])
    if not updates:
        raise ApiError("There are no project changes to save.")
    rows = sb_request(
        "PATCH", "pynexus_projects", token,
        payload=updates,
        params={"id": f"eq.{project_id}", "workspace_id": f"eq.{project['workspace_id']}"},
        prefer="return=representation",
    )
    if not rows:
        raise ApiError("Project not found.", 404)
    insert_activity(token, member, "project_updated", {"name": rows[0]["name"]}, project_id=project_id)
    return api_response({"project": rows[0]})

@app.get("/api/members")
def list_members():
    user, token, _profile = require_context()
    project_id = safe_text(request.args.get("project_id"), "Project", 80, required=True)
    project, _membership = require_project_access(user, token, project_id)
    project_members = sb_request(
        "GET", "pynexus_project_members", token,
        params={"select": "user_id,role,created_at", "project_id": f"eq.{project_id}",
                "order": "created_at.asc"},
    )
    user_ids = [row["user_id"] for row in project_members]
    if not user_ids:
        return api_response({"members": [], "role": _membership["role"]})
    profiles = sb_request(
        "GET", "pynexus_members", token,
        params={"select": "user_id,full_name,email,matric_number,created_at",
                "workspace_id": f"eq.{project['workspace_id']}",
                "user_id": "in.(" + ",".join(user_ids) + ")"},
    )
    profile_by_id = {row["user_id"]: row for row in profiles}
    members = []
    for row in project_members:
        profile = profile_by_id.get(row["user_id"])
        if profile:
            members.append({**profile, "role": row["role"]})
    return api_response({"members": members, "role": _membership["role"]})


@app.patch("/api/members/<user_id>")
def update_member(user_id):
    user, token, _profile = require_context()
    data = json_body()
    project_id = safe_text(data.get("project_id"), "Project", 80, required=True)
    project, _membership = require_project_access(user, token, project_id, admin=True)
    new_role = data.get("role")
    if new_role not in ("admin", "member"):
        raise ApiError("Role must be admin or member.")
    if user_id == user["id"]:
        raise ApiError("You cannot change your own project role.")
    target = sb_request(
        "GET", "pynexus_project_members", token,
        params={"select": "project_id,user_id,role", "project_id": f"eq.{project_id}",
                "user_id": f"eq.{user_id}", "limit": "1"},
    )
    if not target:
        raise ApiError("Project member not found.", 404)
    if target[0]["role"] == "admin" and new_role == "member":
        admins = sb_request(
            "GET", "pynexus_project_members", token,
            params={"select": "user_id", "project_id": f"eq.{project_id}", "role": "eq.admin"},
        )
        if len(admins) <= 1:
            raise ApiError("The project must keep at least one admin.")
    rows = sb_request(
        "PATCH", "pynexus_project_members", token,
        payload={"role": new_role},
        params={"project_id": f"eq.{project_id}", "user_id": f"eq.{user_id}"},
        prefer="return=representation",
    )
    return api_response({"member": rows[0] if rows else None})


@app.delete("/api/members/<user_id>")
def remove_member(user_id):
    user, token, _profile = require_context()
    project_id = safe_text(request.args.get("project_id"), "Project", 80, required=True)
    project, _membership = require_project_access(user, token, project_id, admin=True)
    if user_id == user["id"]:
        raise ApiError("You cannot remove your own project admin account.")
    target = sb_request(
        "GET", "pynexus_project_members", token,
        params={"select": "project_id,user_id,role", "project_id": f"eq.{project_id}",
                "user_id": f"eq.{user_id}", "limit": "1"},
    )
    if not target:
        raise ApiError("Project member not found.", 404)
    if target[0]["role"] == "admin":
        admins = sb_request(
            "GET", "pynexus_project_members", token,
            params={"select": "user_id", "project_id": f"eq.{project_id}", "role": "eq.admin"},
        )
        if len(admins) <= 1:
            raise ApiError("The project must keep at least one admin.")
    sb_request(
        "DELETE", "pynexus_project_members", token,
        params={"project_id": f"eq.{project_id}", "user_id": f"eq.{user_id}"},
    )
    return api_response({"ok": True})

@app.route("/api/invites", methods=["GET", "POST"])
def invites():
    user, token, member = require_context()
    if request.method == "GET":
        project_id = safe_text(request.args.get("project_id"), "Project", 80, required=True)
        project, _membership = require_project_access(user, token, project_id, admin=True)
        rows = sb_request(
            "GET", "pynexus_invites", token,
            params={
                "select": "id,project_id,email,expires_at,accepted_at,revoked_at,created_at",
                "workspace_id": f"eq.{project['workspace_id']}",
                "project_id": f"eq.{project_id}",
                "order": "created_at.desc",
            },
        )
        return api_response({"invites": rows})

    data = json_body()
    project_id = safe_text(data.get("project_id"), "Project", 80, required=True)
    project, _membership = require_project_access(user, token, project_id, admin=True)
    email = safe_text(data.get("email"), "Invite email", 254).lower() or None
    if email and not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", email):
        raise ApiError("Enter a valid email address.")
    raw_token = secrets.token_urlsafe(32)
    rows = sb_request(
        "POST", "pynexus_invites", token,
        payload={
            "workspace_id": project["workspace_id"],
            "project_id": project_id,
            "token_hash": hash_token(raw_token),
            "email": email,
            "expires_at": None,
            "created_by": user["id"],
        },
        prefer="return=representation",
    )
    invite_url = APP_BASE_URL + "/join/" + raw_token
    return api_response({"invite": rows[0], "invite_url": invite_url, "expires": False}, 201)


@app.delete("/api/invites/<invite_id>")
def revoke_invite(invite_id):
    user, token, member = require_context()
    rows = sb_request(
        "GET", "pynexus_invites", token,
        params={"select": "id,workspace_id,project_id",
                "id": f"eq.{invite_id}", "workspace_id": f"eq.{member['workspace_id']}", "limit": "1"},
    )
    if not rows:
        raise ApiError("Invitation not found.", 404)
    invite = rows[0]
    if invite.get("project_id"):
        require_project_access(user, token, invite["project_id"], admin=True)
    else:
        require_admin(user, token, member)
    sb_request(
        "PATCH", "pynexus_invites", token,
        payload={"revoked_at": datetime.now(timezone.utc).isoformat()},
        params={"id": f"eq.{invite_id}", "workspace_id": f"eq.{invite['workspace_id']}"},
        prefer="return=minimal",
    )
    return api_response({"ok": True})

@app.route("/api/projects/<project_id>/tasks", methods=["GET", "POST"])
def project_tasks(project_id):
    user, token, member = require_context()
    project, project_member = require_project_access(user, token, project_id)
    if request.method == "GET":
        rows = sb_request(
            "GET", "pynexus_tasks", token,
            params={
                "select": "*",
                "workspace_id": f"eq.{project['workspace_id']}",
                "project_id": f"eq.{project_id}",
                "order": "created_at.desc",
            },
        )
        return api_response({"tasks": rows})

    if project_member.get("role") != "admin":
        raise ApiError("Only a project admin can create tasks.", 403)
    data = json_body()
    title = safe_text(data.get("title"), "Task title", 160, required=True)
    description = safe_text(data.get("description"), "Description", 3000)
    status = data.get("status", "todo")
    priority = data.get("priority", "medium")
    if status not in ("todo", "in_progress", "review", "done"):
        raise ApiError("Choose a valid task status.")
    if priority not in ("low", "medium", "high", "urgent"):
        raise ApiError("Choose a valid priority.")
    assignee_id = data.get("assignee_id") or None
    if assignee_id:
        matching = sb_request(
            "GET", "pynexus_project_members", token,
            params={"select": "user_id", "project_id": f"eq.{project_id}",
                    "user_id": f"eq.{assignee_id}", "limit": "1"},
        )
        if not matching:
            raise ApiError("Choose a member of this project.")
    due_date = data.get("due_date") or None
    if due_date and not re.match(r"^\d{4}-\d{2}-\d{2}$", due_date):
        raise ApiError("Enter a valid due date.")
    rows = sb_request(
        "POST", "pynexus_tasks", token,
        payload={
            "workspace_id": project["workspace_id"],
            "project_id": project_id,
            "title": title,
            "description": description,
            "status": status,
            "priority": priority,
            "assignee_id": assignee_id,
            "due_date": due_date,
            "created_by": user["id"],
        },
        prefer="return=representation",
    )
    task = rows[0]
    insert_activity(token, member, "task_created", {"title": title}, project_id=project_id, task_id=task["id"])
    return api_response({"task": task}, 201)


@app.patch("/api/tasks/<task_id>")
def update_task(task_id):
    user, token, _profile = require_context()
    tasks = sb_request(
        "GET", "pynexus_tasks", token,
        params={"select": "id,project_id", "id": f"eq.{task_id}", "limit": "1"},
    )
    if not tasks:
        raise ApiError("Task not found.", 404)
    require_project_access(user, token, tasks[0]["project_id"])
    data = json_body()
    allowed = {"title", "description", "status", "priority", "assignee_id", "due_date"}
    updates = {key: data[key] for key in allowed if key in data}
    if not updates:
        raise ApiError("There are no task changes to save.")
    if "title" in updates:
        updates["title"] = safe_text(updates["title"], "Task title", 160, required=True)
    if "description" in updates:
        updates["description"] = safe_text(updates["description"], "Description", 3000)
    if "status" in updates and updates["status"] not in ("todo", "in_progress", "review", "done"):
        raise ApiError("Choose a valid task status.")
    if "priority" in updates and updates["priority"] not in ("low", "medium", "high", "urgent"):
        raise ApiError("Choose a valid priority.")
    if "due_date" in updates and updates["due_date"] and not re.match(r"^\d{4}-\d{2}-\d{2}$", updates["due_date"]):
        raise ApiError("Enter a valid due date.")
    result = sb_request(
        "POST", "rpc/pynexus_update_task", token,
        payload={"p_task_id": task_id, "p_updates": updates},
    )
    return api_response({"task": result})


@app.delete("/api/tasks/<task_id>")
def delete_task(task_id):
    user, token, member = require_context()
    tasks = sb_request(
        "GET", "pynexus_tasks", token,
        params={"select": "id,project_id", "id": f"eq.{task_id}", "limit": "1"},
    )
    if not tasks:
        raise ApiError("Task not found.", 404)
    project, _project_member = require_project_access(user, token, tasks[0]["project_id"], admin=True)
    sb_request(
        "DELETE", "pynexus_tasks", token,
        params={"id": f"eq.{task_id}", "workspace_id": f"eq.{project['workspace_id']}"},
    )
    return api_response({"ok": True})

@app.get("/api/activity")
def activity():
    user, token, member = require_context()
    rows = sb_request(
        "GET", "pynexus_activity", token,
        params={
            "select": "id,project_id,task_id,actor_id,event_type,details,created_at",
            "workspace_id": f"eq.{member['workspace_id']}",
            "order": "created_at.desc",
            "limit": "12",
        },
    )
    return api_response({"activity": rows})


@app.route("/api/share-links", methods=["GET", "POST"])
def share_links():
    user, token, member = require_context()
    if request.method == "GET":
        rows = sb_request(
            "GET", "pynexus_share_links", token,
            params={
                "select": "id,project_id,expires_at,revoked_at,created_at,last_accessed_at",
                "workspace_id": f"eq.{member['workspace_id']}",
                "order": "created_at.desc",
            },
        )
        return api_response({"share_links": rows})

    data = json_body()
    project_id = safe_text(data.get("project_id"), "Project", 80, required=True)
    project, _project_member = require_project_access(user, token, project_id, admin=True)
    password = str(data.get("password") or "")
    if password and len(password) < 6:
        raise ApiError("Use at least 6 characters for a share password.")
    days = data.get("expires_in_days")
    expires_at = None
    if days not in (None, "", "never"):
        try:
            days = int(days)
        except (TypeError, ValueError):
            raise ApiError("Choose a valid expiry period.")
        if days < 1 or days > 90:
            raise ApiError("Share links can expire in 1–90 days.")
        expires_at = (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()
    raw_token = secrets.token_urlsafe(32)
    rows = sb_request(
        "POST", "pynexus_share_links", token,
        payload={
            "workspace_id": project["workspace_id"],
            "project_id": project_id,
            "token_hash": hash_token(raw_token),
            "password_hash": hash_share_password(password),
            "expires_at": expires_at,
            "created_by": user["id"],
        },
        prefer="return=representation",
    )
    insert_activity(token, member, "share_link_created", {"project_id": project_id}, project_id=project_id)
    return api_response({
        "share_link": rows[0],
        "share_url": APP_BASE_URL + "/s/" + raw_token,
        "password_protected": bool(password),
    }, 201)


@app.delete("/api/share-links/<link_id>")
def revoke_share_link(link_id):
    user, token, member = require_context()
    rows = sb_request(
        "GET", "pynexus_share_links", token,
        params={"select": "id,project_id,workspace_id", "id": f"eq.{link_id}",
                "workspace_id": f"eq.{member['workspace_id']}", "limit": "1"},
    )
    if not rows:
        raise ApiError("Share link not found.", 404)
    link = rows[0]
    require_project_access(user, token, link["project_id"], admin=True)
    sb_request(
        "PATCH", "pynexus_share_links", token,
        payload={"revoked_at": datetime.now(timezone.utc).isoformat()},
        params={"id": f"eq.{link_id}", "workspace_id": f"eq.{link['workspace_id']}"},
        prefer="return=minimal",
    )
    return api_response({"ok": True})

def get_shared_project(raw_token: str, password: str | None = None):
    if not SUPABASE_URL or not SUPABASE_ANON_KEY:
        raise ApiError("The sharing service is not configured.", 503)
    payload = {
        "p_token_hash": hash_token(raw_token),
        "p_password_hash": hash_share_password(password or ""),
    }
    response = requests.post(
        f"{SUPABASE_URL}/rest/v1/rpc/pynexus_get_shared_project",
        headers={
            "apikey": SUPABASE_ANON_KEY,
            "Authorization": f"Bearer {SUPABASE_ANON_KEY}",
            "Content-Type": "application/json",
        },
        json=payload,
        timeout=REQUEST_TIMEOUT,
    )
    return decode_response(response)


@app.get("/api/share/<token>")
def read_share(token):
    result = get_shared_project(token)
    if result.get("error"):
        raise ApiError(result["error"], 404)
    if result.get("locked"):
        raise ApiError("This link is temporarily locked after repeated incorrect passwords. Try again in 15 minutes.", 429)
    if result.get("needs_password"):
        return api_response({"password_required": True})
    return api_response(result)


@app.post("/api/share/<token>/unlock")
def unlock_share(token):
    password = str((json_body().get("password") or ""))
    if len(password) > 128:
        raise ApiError("Password is too long.")
    result = get_shared_project(token, password)
    if result.get("error"):
        raise ApiError(result["error"], 404)
    if result.get("locked"):
        raise ApiError("Too many incorrect passwords. This link is locked for 15 minutes.", 429)
    if result.get("needs_password"):
        raise ApiError("That password is incorrect.", 401)
    return api_response(result)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "5000")), debug=os.getenv("FLASK_DEBUG") == "1")
