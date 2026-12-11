"""Local maintenance command for resetting the master account password."""

from __future__ import annotations

import os
import secrets

from app.auth import hash_password
from app.database import db_session, init_db


def main() -> None:
    password = os.environ.get("MODAFISCAL_MASTER_PASSWORD") or secrets.token_urlsafe(24)
    if len(password) < 12:
        raise ValueError("MODAFISCAL_MASTER_PASSWORD deve ter pelo menos 12 caracteres.")
    init_db()
    with db_session() as conn:
        row = conn.execute("SELECT id FROM users WHERE username = 'master'").fetchone()
        if not row:
            raise RuntimeError("Usuário master não existe; inicie o servidor primeiro.")
        conn.execute("UPDATE users SET password_hash = ? WHERE id = ?", (hash_password(password), row["id"]))
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (row["id"],))
    if not os.environ.get("MODAFISCAL_MASTER_PASSWORD"):
        print(f"[ModaFiscal] Nova senha do usuário master: {password}")
    else:
        print("[ModaFiscal] Senha do usuário master atualizada; sessões anteriores encerradas.")


if __name__ == "__main__":
    main()
