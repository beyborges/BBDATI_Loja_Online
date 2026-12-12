"""Authentication, session management, and module permission guards for ModaFiscal ERP."""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from datetime import datetime, timedelta
from typing import Callable, Optional

from fastapi import Depends, HTTPException, Request, status

from app.database import db_session

PBKDF2_ITERATIONS = 120_000
SESSION_HOURS = 12

ALL_MODULES: list[str] = [
    "dashboard",
    "pdv",
    "caixa",
    "products",
    "sales",
    "reports",
    "accounting",
    "settings",
    "controle",
]

MODULE_DEFINITIONS: list[dict[str, str]] = [
    {"id": "dashboard", "label": "Dashboard Master", "description": "Indicadores gerais, gráficos e previsão tributária"},
    {"id": "pdv", "label": "PDV / Vender Roupas", "description": "Frente de caixa, nova venda e recebimentos"},
    {"id": "caixa", "label": "Caixa & Movimentações", "description": "Abertura, suprimentos, sangrias, movimentações e fechamento"},
    {"id": "products", "label": "Cadastro de Produtos", "description": "Catálogo de roupas, grade, campos fiscais e validador Sefaz"},
    {"id": "sales", "label": "Cupons & Notas", "description": "Histórico NFC-e/NF-e, XML, PDF, WhatsApp e cancelamentos"},
    {"id": "reports", "label": "Relatório", "description": "Vendas e movimentações do caixa por período, com impressão"},
    {"id": "accounting", "label": "Contábeis", "description": "Consulta por período e exportação de dados para a contabilidade"},
    {"id": "settings", "label": "Emitente & Regime", "description": "Dados fiscais da loja, CRT, CSC e séries"},
    {"id": "controle", "label": "Controle de Usuários", "description": "Cadastro de usuários, senhas e permissões por módulo"},
]


def parse_user_permissions(role: str, permissions_json: str | None, username: str = "") -> list[str]:
    """Resolve effective list of allowed modules for a user."""
    if role == "master" and username == "master":
        return list(ALL_MODULES)
    if permissions_json:
        try:
            parsed = json.loads(permissions_json)
            if isinstance(parsed, list):
                valid = [m for m in parsed if m in ALL_MODULES]
                if valid:
                    return valid
        except json.JSONDecodeError:
            pass
    return ["pdv"]


def hash_password(password: str, salt: Optional[str] = None) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random salt."""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    ).hex()
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    try:
        algo, iter_str, salt, expected = stored_hash.split("$", 3)
        if algo != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
    except ValueError:
        return False

    actual = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        iterations,
    ).hex()
    return hmac.compare_digest(actual, expected)


def create_session(user_id: int) -> tuple[str, str]:
    """Create a persistent session token for the given user ID."""
    token = secrets.token_urlsafe(32)
    expires_at = (datetime.now() + timedelta(hours=SESSION_HOURS)).strftime("%Y-%m-%d %H:%M:%S")
    with db_session() as conn:
        conn.execute(
            "INSERT INTO sessions (token, user_id, expires_at) VALUES (?, ?, ?)",
            (token, user_id, expires_at),
        )
    return token, expires_at


def delete_session(token: str) -> None:
    """Invalidate a session token."""
    with db_session() as conn:
        conn.execute("DELETE FROM sessions WHERE token = ?", (token,))


def session_cookie_name(request: Request) -> str:
    slug = getattr(request.state, "tenant_slug", "")
    return f"modafiscal_token_{slug}" if slug else "modafiscal_token"


def _extract_token(request: Request) -> Optional[str]:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:].strip()
    cookie_token = request.cookies.get(session_cookie_name(request))
    if cookie_token:
        return cookie_token.strip()
    return None


def get_current_user(request: Request) -> dict:
    """FastAPI dependency that validates the current user session."""
    token = _extract_token(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sessão não autenticada. Faça login para acessar.",
        )

    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with db_session() as conn:
        row = conn.execute(
            """
            SELECT u.id, u.username, u.full_name, u.role, u.active, u.permissions_json, s.expires_at
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token = ?
            """,
            (token,),
        ).fetchone()

        if not row or not row["active"]:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Sessão inválida ou usuário inativo.",
            )

        if row["expires_at"] < now_str:
            conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Sessão expirada. Faça login novamente.",
            )

    perms = parse_user_permissions(row["role"], row["permissions_json"], row["username"])
    return {
        "id": row["id"],
        "username": row["username"],
        "full_name": row["full_name"],
        "role": row["role"],
        "permissions": perms,
        "token": token,
    }


def require_module(*allowed_modules: str) -> Callable:
    """Dependency enforcing that the authenticated user has permission for at least one listed module."""

    def _guard(user: dict = Depends(get_current_user)) -> dict:
        if user.get("username") == "master" and user.get("role") == "master":
            return user
        user_perms = set(user.get("permissions") or [])
        if not any(m in user_perms for m in allowed_modules):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Seu usuário não possui permissão para acessar este módulo.",
            )
        return user

    return _guard
