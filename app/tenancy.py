"""Isolated Loja Online tenants controlled by the BBDATI license monitor."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

from app.auth import ALL_MODULES, hash_password
from app.database import db_session, init_db

TENANT_SLUG = re.compile(r"^[a-z][a-z0-9-]{2,39}$")
RESERVED_SLUGS = {
    "api", "api_remote", "area-cliente", "bbdati", "delivery", "delivery-api",
    "downloads", "agente", "eventos", "eventos-api", "webhotel",
    "loja_online", "static", "admin", "contato", "servicos", "sw", "favicon",
}


def tenant_db_path(slug: str) -> Path:
    if not TENANT_SLUG.fullmatch(slug) or slug in RESERVED_SLUGS:
        raise ValueError("Endereço da loja inválido.")
    root = Path(os.environ.get("LOJA_TENANT_ROOT", "/var/lib/modafiscal/tenants"))
    return root / slug / "lojafiscal.db"


def monitor_call(action: str, slug: str, code: str = "") -> dict:
    """Call the local, CLI-only monitor helper. Never accept its path from HTTP input."""
    helper = os.environ.get("MODAFISCAL_LICENSE_HELPER", "")
    if not helper or not Path(helper).is_file():
        raise RuntimeError("Monitor de licenças indisponível.")
    try:
        proc = subprocess.run(
            [os.environ.get("MODAFISCAL_PHP_BIN", "/opt/lampp/bin/php"), helper],
            input=json.dumps({"action": action, "slug": slug, "code": code}),
            text=True, capture_output=True, timeout=5, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as err:
        raise RuntimeError("Falha na consulta ao monitor de licenças.") from err
    if proc.returncode != 0:
        raise RuntimeError("Falha na consulta ao monitor de licenças.")
    try:
        result = json.loads(proc.stdout)
    except json.JSONDecodeError as err:
        raise RuntimeError("Resposta inválida do monitor de licenças.") from err
    if not isinstance(result, dict):
        raise RuntimeError("Resposta inválida do monitor de licenças.")
    return result


def initialize_tenant(company: str, password: str) -> None:
    """Create a blank, isolated store after its activation code was validated."""
    init_db()
    with db_session() as conn:
        existing = conn.execute("SELECT id FROM users WHERE username = 'master'").fetchone()
        if existing:
            conn.execute(
                "UPDATE users SET password_hash = ?, active = 1 WHERE id = ?",
                (hash_password(password), existing["id"]),
            )
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (existing["id"],))
        else:
            conn.execute(
                "INSERT INTO users (username, full_name, role, password_hash, active, permissions_json) "
                "VALUES ('master', ?, 'master', ?, 1, ?)",
                ("Administrador da Loja", hash_password(password), json.dumps(ALL_MODULES)),
            )
        if not conn.execute("SELECT id FROM fiscal_config WHERE id = 1").fetchone():
            conn.execute(
                """INSERT INTO fiscal_config
                   (id, razao_social, nome_fantasia, cnpj, ie, logradouro, numero, bairro, cep,
                    csc_id, csc_token, ambiente)
                   VALUES (1, ?, ?, '', '', '', '', '', '', '', '', 2)""",
                (company, company),
            )
    # The fiscal config is inserted after the first schema creation. Initialize
    # both environment sequences and CSC slots before the new store is used.
    init_db()
