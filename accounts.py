"""Local accounts and opaque browser sessions. OAuth identities are never linked by email."""
import hashlib
import os
import secrets
import sqlite3
import time
from contextvars import ContextVar
from contextlib import contextmanager
from uuid import uuid4

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from authlib.integrations.starlette_client import OAuth, OAuthError
import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, EmailStr, Field
from starlette.middleware.sessions import SessionMiddleware

import scan_history

router = APIRouter(prefix="/api/auth")
owner = ContextVar("review_owner", default=None)
COOKIE = "repolens_session"
UI = os.getenv("REPOLENS_UI_URL", "http://127.0.0.1:3000").rstrip("/")
API = os.getenv("REPOLENS_API_URL", "http://127.0.0.1:8001").rstrip("/")
SECURE = API.startswith("https://")
TTL = 7 * 86400
hasher = PasswordHasher()
dummy = hasher.hash(secrets.token_urlsafe(24))
oauth = OAuth()
providers = {}
for provider in ("github", "google"):
    client_id = os.getenv("REPOLENS_" + provider.upper() + "_ID")
    secret = os.getenv("REPOLENS_" + provider.upper() + "_SECRET")
    providers[provider] = bool(client_id and secret and os.getenv("REPOLENS_OAUTH_SESSION_SECRET"))
    if providers[provider]:
        config = ({"server_metadata_url": "https://accounts.google.com/.well-known/openid-configuration",
                   "client_kwargs": {"scope": "openid email profile", "code_challenge_method": "S256"}}
                  if provider == "google" else
                  {"authorize_url": "https://github.com/login/oauth/authorize",
                   "access_token_url": "https://github.com/login/oauth/access_token",
                   "api_base_url": "https://api.github.com/",
                   "client_kwargs": {"scope": "read:user user:email", "code_challenge_method": "S256"}})
        oauth.register(provider, client_id=client_id, client_secret=secret, **config)


class Login(BaseModel):
    email: EmailStr = Field(max_length=254)
    password: str = Field(min_length=1, max_length=256)


class Registration(Login):
    password: str = Field(min_length=12, max_length=256)
    name: str = Field(min_length=1, max_length=80, pattern=r".*\S.*")


class Profile(BaseModel):
    name: str = Field(min_length=1, max_length=80, pattern=r".*\S.*")


@contextmanager
def account_connection():
    path = scan_history.DB_PATH.with_name(scan_history.DB_PATH.stem + "-accounts.sqlite3")
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    try:
        with db:
            yield db
    finally:
        db.close()


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS accounts (
        id TEXT PRIMARY KEY, provider TEXT NOT NULL, subject TEXT NOT NULL, name TEXT NOT NULL,
        email TEXT, password TEXT, UNIQUE(provider,subject))""")
    db.execute("CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY, user_id TEXT NOT NULL, expires INTEGER NOT NULL)")
    db.execute("CREATE TABLE IF NOT EXISTS auth_limits (bucket TEXT PRIMARY KEY, count INTEGER, until INTEGER)")


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def identify(request):
    token = request.cookies.get(COOKIE)
    if not token or len(token) > 128:
        return None
    with account_connection() as db:
        schema(db)
        return db.execute("""SELECT a.id,a.provider,a.name,a.email FROM accounts a JOIN sessions s
                             ON a.id=s.user_id WHERE token=? AND expires>?""",
                          (digest(token), int(time.time()))).fetchone()


def limit(request, kind):
    with account_connection() as db:
        schema(db)
        now = int(time.time())
        db.execute("DELETE FROM auth_limits WHERE until<=?", (now,))
        bucket = kind + ":" + (request.client.host if request.client else "local")
        db.execute("""INSERT INTO auth_limits VALUES (?,1,?) ON CONFLICT(bucket)
                      DO UPDATE SET count=count+1""", (bucket, now + 300))
        count = db.execute("SELECT count FROM auth_limits WHERE bucket=?", (bucket,)).fetchone()[0]
    if count > 25:
        raise HTTPException(429, "Too many attempts. Try again in five minutes.")


def session(db, user_id, request, response):
    token = secrets.token_urlsafe(40)
    now = int(time.time())
    db.execute("DELETE FROM sessions WHERE token=? OR expires<=?", (digest(request.cookies.get(COOKIE, "")), now))
    db.execute("INSERT INTO sessions VALUES (?,?,?)", (digest(token), user_id, now + TTL))
    response.set_cookie(COOKIE, token, max_age=TTL, httponly=True, secure=SECURE, samesite="lax", path="/")
    return {"ok": True}


@router.get("/providers")
def provider_status():
    return providers


@router.get("/me")
def me(request: Request):
    profile = identify(request)
    if not profile:
        raise HTTPException(401, "Sign in or continue as a guest")
    return dict(profile)


@router.post("/guest")
def guest(body: Profile | None = None, request: Request = None, response: Response = None):
    existing = identify(request)
    if existing:
        name = body.name.strip() if body else existing["name"]
        with account_connection() as db:
            db.execute("UPDATE accounts SET name=? WHERE id=?", (name, existing["id"]))
        return {"ok": True}

    limit(request, "guest")
    user_id = uuid4().hex
    name = body.name.strip() if body else "Guest"
    with account_connection() as db:
        schema(db)
        db.execute("INSERT INTO accounts VALUES (?,?,?,?,NULL,NULL)", (user_id, "guest", user_id, name))
        return session(db, user_id, request, response)


@router.post("/register")
def register(body: Registration, request: Request, response: Response):
    limit(request, "register")
    user_id, email = uuid4().hex, str(body.email).casefold()
    password_hash = hasher.hash(body.password)
    with account_connection() as db:
        schema(db)
        try:
            db.execute("INSERT INTO accounts VALUES (?,?,?,?,?,?)",
                       (user_id, "email", email, body.name.strip(), email, password_hash))
        except sqlite3.IntegrityError as exc:
            raise HTTPException(409, "An account with this email already exists") from exc
        return session(db, user_id, request, response)


@router.post("/login")
def login(body: Login, request: Request, response: Response):
    limit(request, "login")
    with account_connection() as db:
        schema(db)
        row = db.execute("SELECT id,password FROM accounts WHERE provider='email' AND subject=?",
                         (str(body.email).casefold(),)).fetchone()
        try:
            hasher.verify(row["password"] if row else dummy, body.password)
        except VerifyMismatchError:
            raise HTTPException(401, "Invalid email or password") from None
        if not row:
            raise HTTPException(401, "Invalid email or password")
        return session(db, row["id"], request, response)


@router.post("/profile")
def update(body: Profile, request: Request):
    profile = me(request)
    with account_connection() as db:
        db.execute("UPDATE accounts SET name=? WHERE id=?", (body.name.strip(), profile["id"]))
    return {**profile, "name": body.name.strip()}


@router.post("/logout")
def logout(request: Request, response: Response):
    with account_connection() as db:
        schema(db)
        db.execute("DELETE FROM sessions WHERE token=?", (digest(request.cookies.get(COOKIE, "")),))
    response.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@router.get("/oauth/{provider}")
async def authorize(provider: str, request: Request):
    if not providers.get(provider):
        raise HTTPException(503, "Provider is unconfigured")
    return await oauth.create_client(provider).authorize_redirect(request, API + "/api/auth/callback/" + provider)


@router.get("/callback/{provider}")
async def callback(provider: str, request: Request):
    if not providers.get(provider):
        raise HTTPException(503, "Provider is unconfigured")
    client = oauth.create_client(provider)
    try:
        token = await client.authorize_access_token(request)
        if provider == "google":
            info = token["userinfo"]
            subject, name = info["sub"], info.get("name") or info["sub"]
            email = info.get("email") if info.get("email_verified") else None
        else:
            upstream = await client.get("user", token=token)
            upstream.raise_for_status()
            info = upstream.json()
            subject, name, email = str(info["id"]), info.get("name") or info["login"], info.get("email")
    except (OAuthError, httpx.HTTPError, KeyError, ValueError):
        return RedirectResponse(UI + "/login?error=oauth", status_code=303)
    response = RedirectResponse(UI + "/dashboard", status_code=303)
    with account_connection() as db:
        schema(db)
        db.execute("INSERT OR IGNORE INTO accounts VALUES (?,?,?,?,?,NULL)",
                   (uuid4().hex, provider, subject, name, email))
        account = db.execute("SELECT id FROM accounts WHERE provider=? AND subject=?", (provider, subject)).fetchone()
        session(db, account["id"], request, response)
    return response


def install(app):
    app.include_router(router)
    app.add_middleware(SessionMiddleware, secret_key=os.getenv("REPOLENS_OAUTH_SESSION_SECRET") or secrets.token_urlsafe(40),
                       session_cookie="repolens_oauth", https_only=SECURE, max_age=600, same_site="lax")

