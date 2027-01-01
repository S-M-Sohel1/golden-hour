"""Sign-up, sign-in, and who may use which pages. The server checks every request."""
import asyncio
import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass
from typing import Annotated

import asyncpg
from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator

from app.config import get_settings
from app.portal.attempts import Attempts, address_of

COOKIE = "golden_hour"
SIGNED_IN_FOR = 12 * 3600

# Wrong passwords in five minutes: for one login from one address, for all logins from one address, and for one login from anywhere.
# The last one is high, so that a stranger can't easily lock out an officer by typing wrong passwords.
MOST_FOR_LOGIN_AND_ADDRESS, MOST_FOR_ADDRESS, MOST_FOR_LOGIN = 8, 30, 60
MOST_SIGN_UPS = 10

router = APIRouter(prefix="/api", tags=["auth"])
_failures = Attempts(300, "Too many tries. Wait five minutes.")
_sign_ups = Attempts(3600, "Too many requests from here. Try again in an hour.")


@dataclass(frozen=True)
class User:
    id: int
    name: str
    email: str
    role: str
    bank: str | None


class SignUp(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=120)
    password: str = Field(min_length=8, max_length=200)
    bank: str

    @field_validator("password")
    @classmethod
    def strong_enough(cls, password: str) -> str:
        if not (any(c.isalpha() for c in password) and any(c.isdigit() for c in password)):
            raise ValueError("Use at least one letter and one number.")
        return password


class SignIn(BaseModel):
    email: str
    password: str


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return salt.hex() + ":" + _scrypt(password, salt)


def is_password(password: str, stored: str) -> bool:
    salt, digest = stored.split(":")
    return hmac.compare_digest(_scrypt(password, bytes.fromhex(salt)), digest)


def _scrypt(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()


NO_SUCH_LOGIN = hash_password(secrets.token_hex(16))


def make_token(user_id: int, now: float) -> str:
    body = f"{user_id}.{int(now + SIGNED_IN_FOR)}"
    return f"{body}.{_sign(body)}"


def read_token(token: str, now: float) -> int | None:
    try:
        user_id, expires, signature = token.split(".")
        valid = hmac.compare_digest(signature, _sign(f"{user_id}.{expires}")) and int(expires) > now
        return int(user_id) if valid else None
    except ValueError:
        return None


def _sign(body: str) -> str:
    return hmac.new(get_settings().session_secret.encode(), body.encode(), hashlib.sha256).hexdigest()


def pool_of(request: Request) -> asyncpg.Pool:
    return request.app.state.pool


Pool = Annotated[asyncpg.Pool, Depends(pool_of)]


async def signed_in(pool: Pool, golden_hour: Annotated[str, Cookie()] = "") -> User:
    """Read from the database each time, so a suspension works at once."""
    user_id = read_token(golden_hour, time.time())
    row = user_id and await pool.fetchrow(
        "SELECT u.*, b.status AS bank_status FROM golden.users u LEFT JOIN golden.banks b ON b.id = u.bank WHERE u.id = $1", user_id,
    )
    if not row:
        raise HTTPException(401, "Please sign in.")
    _check_access(row)
    return User(row["id"], row["name"], row["email"], row["role"], row["bank"])


def _check_access(row: asyncpg.Record) -> None:
    if row["status"] == "SUSPENDED" or row["bank_status"] == "SUSPENDED":
        raise HTTPException(403, "Access for this bank is suspended.")
    if row["status"] != "APPROVED" or (row["bank"] and row["bank_status"] != "APPROVED"):
        raise HTTPException(403, "This account is waiting for approval.")


async def admin_only(user: Annotated[User, Depends(signed_in)]) -> User:
    if user.role != "ADMIN":
        raise HTTPException(403, "Only for administrators.")
    return user


async def officer_only(user: Annotated[User, Depends(signed_in)]) -> User:
    if user.role != "OFFICER":
        raise HTTPException(403, "Only for bank officers.")
    return user


Admin = Annotated[User, Depends(admin_only)]
Officer = Annotated[User, Depends(officer_only)]


@router.post("/signup", status_code=201)
async def sign_up(form: SignUp, pool: Pool, request: Request) -> dict:
    limits = {address_of(request): MOST_SIGN_UPS}
    _sign_ups.check(limits)
    _sign_ups.add(limits)
    hashed = await asyncio.to_thread(hash_password, form.password)
    async with pool.acquire() as connection, connection.transaction():
        bank = await connection.fetchrow("SELECT id, status FROM golden.banks WHERE id = $1", form.bank)
        if not bank:
            raise HTTPException(422, "Choose one of the five banks.")
        created = await connection.fetchval(
            """INSERT INTO golden.users (email, name, password_hash, role, bank) VALUES (lower($1), $2, $3, 'OFFICER', $4)
               ON CONFLICT (email) DO NOTHING RETURNING id""",
            form.email, form.name, hashed, form.bank,
        )
        if created is None:
            raise HTTPException(409, "This email already has an account.")
        if bank["status"] == "NOT_JOINED":
            await connection.execute("UPDATE golden.banks SET status = 'PENDING' WHERE id = $1", form.bank)
    return {"status": "PENDING"}


@router.post("/login")
async def sign_in(form: SignIn, pool: Pool, request: Request, response: Response) -> dict:
    email, now = form.email.lower(), time.time()
    address = address_of(request)
    here = f"{email} {address}"
    limits = {here: MOST_FOR_LOGIN_AND_ADDRESS, address: MOST_FOR_ADDRESS, email: MOST_FOR_LOGIN}
    _failures.check(limits)
    _failures.add(limits)  # Counted before the password is checked, so that many tries at once don't slip through.
    row = await pool.fetchrow(
        "SELECT u.*, b.status AS bank_status FROM golden.users u LEFT JOIN golden.banks b ON b.id = u.bank WHERE email = $1", email,
    )
    # An unknown email takes as long as a known one, so the time doesn't show which logins exist.
    right = await asyncio.to_thread(is_password, form.password, row["password_hash"] if row else NO_SUCH_LOGIN)
    if not row or not right:
        raise HTTPException(401, "The email or password is wrong.")
    _failures.take_back(limits)
    _failures.forget(here)
    _check_access(row)
    https = request.headers.get("x-forwarded-proto", request.url.scheme) == "https"
    response.set_cookie(COOKIE, make_token(row["id"], now), max_age=SIGNED_IN_FOR, httponly=True, samesite="lax", secure=https)
    return {"name": row["name"], "role": row["role"], "bank": row["bank"]}


@router.post("/logout")
async def sign_out(response: Response) -> dict:
    response.delete_cookie(COOKIE)
    return {"signed_out": True}


@router.get("/me")
async def me(user: Annotated[User, Depends(signed_in)]) -> dict:
    return {"name": user.name, "role": user.role, "bank": user.bank}


async def create_first_logins(pool: asyncpg.Pool) -> None:
    """The administrator and two approved banks, so that the judges can sign in."""
    settings = get_settings()
    if settings.admin_password:
        await _add_login(pool, settings.admin_email, "Administrator", settings.admin_password, "ADMIN", None)
    if settings.demo_bank_password:
        for bank in ("BCB", "NEON"):
            await _add_login(pool, f"{bank.lower()}@goldenhour.app", f"{bank} fraud officer", settings.demo_bank_password, "OFFICER", bank)
            await pool.execute("UPDATE golden.banks SET status = 'APPROVED' WHERE id = $1 AND status IN ('NOT_JOINED', 'PENDING')", bank)


async def _add_login(pool: asyncpg.Pool, email: str, name: str, password: str, role: str, bank: str | None) -> None:
    await pool.execute(
        """INSERT INTO golden.users (email, name, password_hash, role, bank, status) VALUES (lower($1), $2, $3, $4, $5, 'APPROVED')
           ON CONFLICT (email) DO NOTHING""",
        email, name, hash_password(password), role, bank,
    )
