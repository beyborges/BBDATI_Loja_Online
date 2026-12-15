"""SQLite database initialization and connection management for ModaFiscal ERP."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Iterator

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = Path(os.environ.get("LOJA_DB_PATH", str(DATA_DIR / "lojafiscal.db")))
_tenant_db_path: ContextVar[Path | None] = ContextVar("tenant_db_path", default=None)


def current_db_path() -> Path:
    return _tenant_db_path.get() or DB_PATH


def set_tenant_db_path(path: Path):
    return _tenant_db_path.set(path)


def reset_tenant_db_path(token) -> None:
    _tenant_db_path.reset(token)


def get_connection() -> sqlite3.Connection:
    """Create a configured SQLite connection with foreign keys enabled."""
    db_path = current_db_path()
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_session() -> Iterator[sqlite3.Connection]:
    """Context manager yielding a transactional SQLite connection."""
    conn = get_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    full_name TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'operator',
    password_hash TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    expires_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS fiscal_config (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    razao_social TEXT NOT NULL,
    nome_fantasia TEXT NOT NULL,
    cnpj TEXT NOT NULL,
    ie TEXT NOT NULL,
    im TEXT DEFAULT '',
    crt INTEGER NOT NULL DEFAULT 1, -- 1=Simples Nacional, 2=Simples Excesso, 3=Regime Normal
    uf TEXT NOT NULL DEFAULT 'SP',
    cuf TEXT NOT NULL DEFAULT '35',
    municipio TEXT NOT NULL DEFAULT 'São Paulo',
    cmun TEXT NOT NULL DEFAULT '3550308',
    logradouro TEXT NOT NULL,
    numero TEXT NOT NULL,
    complemento TEXT DEFAULT '',
    bairro TEXT NOT NULL,
    cep TEXT NOT NULL,
    telefone TEXT DEFAULT '',
    ambiente INTEGER NOT NULL DEFAULT 2, -- 1=Produção, 2=Homologação/Previsão
    serie_nfce INTEGER NOT NULL DEFAULT 1,
    prox_num_nfce INTEGER NOT NULL DEFAULT 1,
    production_numbering_confirmed INTEGER NOT NULL DEFAULT 0,
    serie_nfe INTEGER NOT NULL DEFAULT 1,
    prox_num_nfe INTEGER NOT NULL DEFAULT 1,
    csc_id TEXT NOT NULL DEFAULT '000001',
    csc_token TEXT NOT NULL DEFAULT 'MODA-FISCAL-SP-2026-CSC',
    cst_pis_padrao TEXT NOT NULL DEFAULT '49',
    cst_cofins_padrao TEXT NOT NULL DEFAULT '49',
    cst_ipi_padrao TEXT NOT NULL DEFAULT '',
    c_enq_ipi_padrao TEXT NOT NULL DEFAULT '',
    aliq_ibs_uf_padrao REAL NOT NULL DEFAULT 0.10,
    aliq_ibs_mun_padrao REAL NOT NULL DEFAULT 0.00,
    aliq_cbs_padrao REAL NOT NULL DEFAULT 0.90,
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS fiscal_numbering (
    ambiente INTEGER NOT NULL CHECK (ambiente IN (1, 2)),
    modelo TEXT NOT NULL CHECK (modelo IN ('55', '65')),
    serie INTEGER NOT NULL,
    prox_numero INTEGER NOT NULL CHECK (prox_numero >= 1),
    PRIMARY KEY (ambiente, modelo)
);

CREATE TABLE IF NOT EXISTS fiscal_environment_csc (
    ambiente INTEGER PRIMARY KEY CHECK (ambiente IN (1, 2)),
    csc_id TEXT NOT NULL DEFAULT '',
    csc_token TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo_interno TEXT NOT NULL UNIQUE,
    descricao TEXT NOT NULL,
    categoria TEXT NOT NULL,
    marca TEXT DEFAULT '',
    composicao TEXT DEFAULT '',
    ncm TEXT NOT NULL,
    u_com TEXT NOT NULL DEFAULT 'UN',
    u_trib TEXT NOT NULL DEFAULT 'UN',
    sem_gtin INTEGER NOT NULL DEFAULT 0,
    gtin TEXT DEFAULT '',
    preco_custo REAL NOT NULL DEFAULT 0.0,
    preco_venda REAL NOT NULL,
    usa_grade INTEGER NOT NULL DEFAULT 1,
    estoque_unico INTEGER NOT NULL DEFAULT 0,
    estoque_minimo INTEGER NOT NULL DEFAULT 5,
    -- Fiscal parameters
    origem INTEGER NOT NULL DEFAULT 0,
    cest TEXT DEFAULT '',
    csosn TEXT DEFAULT '102',
    cst_icms TEXT DEFAULT '00',
    aliq_icms REAL NOT NULL DEFAULT 18.0,
    red_bc_icms REAL NOT NULL DEFAULT 0.0,
    mva_st REAL NOT NULL DEFAULT 0.0,
    cfop_interno TEXT NOT NULL DEFAULT '5102',
    cfop_interestadual TEXT NOT NULL DEFAULT '6102',
    cst_pis TEXT NOT NULL DEFAULT '49',
    aliq_pis REAL NOT NULL DEFAULT 0.0,
    cst_cofins TEXT NOT NULL DEFAULT '49',
    aliq_cofins REAL NOT NULL DEFAULT 0.0,
    -- Reforma Tributaria NT 2025.002 (IBS / CBS / cClassTrib)
    cst_ibs_cbs TEXT NOT NULL DEFAULT '000',
    c_class_trib TEXT NOT NULL DEFAULT '000001',
    aliq_ibs_uf REAL NOT NULL DEFAULT 0.10,
    aliq_ibs_mun REAL NOT NULL DEFAULT 0.00,
    aliq_cbs REAL NOT NULL DEFAULT 0.90,
    -- Transparency law approximate tax %
    aliq_aprox_tributos REAL NOT NULL DEFAULT 26.40,
    ativo INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE TABLE IF NOT EXISTS product_variants (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL,
    sku_variacao TEXT NOT NULL,
    tamanho TEXT NOT NULL,
    cor TEXT NOT NULL,
    gtin_variacao TEXT DEFAULT '',
    estoque INTEGER NOT NULL DEFAULT 0,
    estoque_minimo INTEGER NOT NULL DEFAULT 3,
    ativo INTEGER NOT NULL DEFAULT 1,
    UNIQUE(product_id, tamanho, cor),
    FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS sales (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    modelo TEXT NOT NULL, -- '65' (NFC-e) or '55' (NF-e)
    serie INTEGER NOT NULL,
    numero INTEGER NOT NULL,
    chave_acesso TEXT NOT NULL UNIQUE,
    protocolo TEXT NOT NULL,
    authorization_at TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'PREVISAO_EMITIDA', -- PREVISAO_EMITIDA | CANCELADA
    ambiente INTEGER NOT NULL DEFAULT 2,
    crt_emitente INTEGER NOT NULL,
    dest_nome TEXT DEFAULT 'CONSUMIDOR NÃO IDENTIFICADO',
    dest_doc TEXT DEFAULT '',
    dest_ie TEXT DEFAULT '',
    dest_uf TEXT DEFAULT 'SP',
    dest_municipio TEXT DEFAULT '',
    dest_endereco TEXT DEFAULT '',
    dest_email TEXT DEFAULT '',
    subtotal REAL NOT NULL,
    desconto REAL NOT NULL DEFAULT 0.0,
    total REAL NOT NULL,
    total_icms REAL NOT NULL DEFAULT 0.0,
    total_pis REAL NOT NULL DEFAULT 0.0,
    total_cofins REAL NOT NULL DEFAULT 0.0,
    total_ibs REAL NOT NULL DEFAULT 0.0,
    total_cbs REAL NOT NULL DEFAULT 0.0,
    total_aprox_tributos REAL NOT NULL DEFAULT 0.0,
    valor_recebido REAL NOT NULL DEFAULT 0.0,
    troco REAL NOT NULL DEFAULT 0.0,
    qrcode_url TEXT NOT NULL,
    xml_conteudo TEXT NOT NULL,
    justificativa_cancelamento TEXT DEFAULT '',
    cancelado_em TEXT DEFAULT '',
    cancel_event_status TEXT DEFAULT '',
    cancel_event_xml TEXT DEFAULT '',
    cancel_response_xml TEXT DEFAULT '',
    cancel_protocol TEXT DEFAULT '',
    cancel_attempted_at TEXT DEFAULT '',
    user_id INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS sale_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sale_id INTEGER NOT NULL,
    product_id INTEGER NOT NULL,
    variant_id INTEGER,
    n_item INTEGER NOT NULL,
    codigo_interno TEXT NOT NULL,
    gtin TEXT NOT NULL,
    descricao TEXT NOT NULL,
    tamanho TEXT DEFAULT '',
    cor TEXT DEFAULT '',
    ncm TEXT NOT NULL,
    cest TEXT DEFAULT '',
    cfop TEXT NOT NULL,
    u_com TEXT NOT NULL,
    quantidade REAL NOT NULL,
    valor_unitario REAL NOT NULL,
    desconto REAL NOT NULL DEFAULT 0.0,
    valor_total REAL NOT NULL,
    origem INTEGER NOT NULL,
    csosn_cst TEXT NOT NULL,
    base_icms REAL NOT NULL DEFAULT 0.0,
    aliq_icms REAL NOT NULL DEFAULT 0.0,
    valor_icms REAL NOT NULL DEFAULT 0.0,
    cst_pis TEXT NOT NULL,
    aliq_pis REAL NOT NULL DEFAULT 0.0,
    valor_pis REAL NOT NULL DEFAULT 0.0,
    cst_cofins TEXT NOT NULL,
    aliq_cofins REAL NOT NULL DEFAULT 0.0,
    valor_cofins REAL NOT NULL DEFAULT 0.0,
    cst_ibs_cbs TEXT NOT NULL,
    c_class_trib TEXT NOT NULL,
    aliq_ibs_uf REAL NOT NULL DEFAULT 0.0,
    aliq_ibs_mun REAL NOT NULL DEFAULT 0.0,
    valor_ibs REAL NOT NULL DEFAULT 0.0,
    aliq_cbs REAL NOT NULL DEFAULT 0.0,
    valor_cbs REAL NOT NULL DEFAULT 0.0,
    valor_aprox_tributos REAL NOT NULL DEFAULT 0.0,
    FOREIGN KEY (sale_id) REFERENCES sales(id) ON DELETE CASCADE,
    FOREIGN KEY (product_id) REFERENCES products(id)
);

CREATE TABLE IF NOT EXISTS sale_payments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sale_id INTEGER NOT NULL,
    t_pag TEXT NOT NULL, -- 01=Dinheiro, 03=Cartão Crédito, 04=Cartão Débito, 17=PIX, 99=Outros
    descricao_pag TEXT NOT NULL,
    valor REAL NOT NULL,
    FOREIGN KEY (sale_id) REFERENCES sales(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS cash_registers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    opened_by_user_id INTEGER,
    opened_by_name TEXT NOT NULL,
    opened_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    closed_by_user_id INTEGER,
    closed_by_name TEXT DEFAULT '',
    closed_at TEXT DEFAULT '',
    opening_balance REAL NOT NULL DEFAULT 0.0,
    closing_balance_expected REAL DEFAULT 0.0,
    closing_balance_counted REAL DEFAULT 0.0,
    notes TEXT DEFAULT '',
    closing_notes TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ABERTO', -- ABERTO | FECHADO
    FOREIGN KEY (opened_by_user_id) REFERENCES users(id),
    FOREIGN KEY (closed_by_user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS cash_movements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    register_id INTEGER NOT NULL,
    sale_id INTEGER,
    user_id INTEGER,
    user_name TEXT NOT NULL,
    movement_type TEXT NOT NULL, -- ABERTURA | VENDA | SUPRIMENTO | SANGRIA | ESTORNO
    payment_method TEXT NOT NULL DEFAULT 'Dinheiro',
    description TEXT NOT NULL,
    amount REAL NOT NULL, -- positivo para entradas, negativo para saídas/sangrias/estornos
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime')),
    FOREIGN KEY (register_id) REFERENCES cash_registers(id) ON DELETE CASCADE,
    FOREIGN KEY (sale_id) REFERENCES sales(id) ON DELETE SET NULL,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS sale_error_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    stage TEXT NOT NULL,
    http_status INTEGER NOT NULL DEFAULT 500,
    error_code TEXT DEFAULT '',
    message TEXT NOT NULL,
    details TEXT DEFAULT '',
    sale_id INTEGER,
    sale_numero INTEGER,
    sale_modelo TEXT DEFAULT '',
    ambiente INTEGER,
    user_id INTEGER,
    user_name TEXT DEFAULT '',
    resolved INTEGER NOT NULL DEFAULT 0,
    resolved_at TEXT DEFAULT '',
    resolved_by TEXT DEFAULT '',
    created_at TEXT NOT NULL DEFAULT (datetime('now', 'localtime'))
);

CREATE INDEX IF NOT EXISTS idx_sale_error_logs_created ON sale_error_logs(created_at DESC);
"""


def init_db() -> None:
    """Create all tables if they do not exist and apply safe column migrations."""
    with db_session() as conn:
        conn.executescript(SCHEMA_SQL)
        cfg_row = conn.execute("SELECT ambiente, serie_nfce, prox_num_nfce, serie_nfe, prox_num_nfe, csc_id, csc_token FROM fiscal_config WHERE id = 1").fetchone()
        if cfg_row:
            conn.execute(
                "INSERT OR IGNORE INTO fiscal_environment_csc (ambiente, csc_id, csc_token) VALUES (?, ?, ?)",
                (int(cfg_row["ambiente"]), cfg_row["csc_id"], cfg_row["csc_token"]),
            )
            conn.execute(
                "INSERT OR IGNORE INTO fiscal_environment_csc (ambiente) VALUES (?)",
                (2 if int(cfg_row["ambiente"]) == 1 else 1,),
            )
            for ambiente in (1, 2):
                for modelo, serie_field, next_field in (
                    ("65", "serie_nfce", "prox_num_nfce"),
                    ("55", "serie_nfe", "prox_num_nfe"),
                ):
                    if conn.execute(
                        "SELECT 1 FROM fiscal_numbering WHERE ambiente = ? AND modelo = ?",
                        (ambiente, modelo),
                    ).fetchone():
                        continue
                    serie = int(cfg_row[serie_field])
                    max_sale = conn.execute(
                        "SELECT MAX(numero) AS max_num FROM sales WHERE ambiente = ? AND modelo = ? AND serie = ?",
                        (ambiente, modelo, serie),
                    ).fetchone()["max_num"]
                    next_number = max(1, (max_sale or 0) + 1)
                    if ambiente == int(cfg_row["ambiente"]):
                        # The configured number may reflect fiscal documents issued
                        # outside this installation; never silently decrease it.
                        next_number = max(next_number, int(cfg_row[next_field]))
                    conn.execute(
                        "INSERT INTO fiscal_numbering (ambiente, modelo, serie, prox_numero) VALUES (?, ?, ?, ?)",
                        (ambiente, modelo, serie, next_number),
                    )
            current = {
                row["modelo"]: row for row in conn.execute(
                    "SELECT * FROM fiscal_numbering WHERE ambiente = ?", (int(cfg_row["ambiente"]),)
                ).fetchall()
            }
            conn.execute(
                "UPDATE fiscal_config SET serie_nfce = ?, prox_num_nfce = ?, serie_nfe = ?, prox_num_nfe = ? WHERE id = 1",
                (current["65"]["serie"], current["65"]["prox_numero"],
                 current["55"]["serie"], current["55"]["prox_numero"]),
            )
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(fiscal_config)").fetchall()}
        if "production_numbering_confirmed" not in cols:
            conn.execute("ALTER TABLE fiscal_config ADD COLUMN production_numbering_confirmed INTEGER NOT NULL DEFAULT 0")
        if "fiscal_fields_config" not in cols:
            conn.execute("ALTER TABLE fiscal_config ADD COLUMN fiscal_fields_config TEXT DEFAULT ''")
        for col_name, default in (
            ("cst_pis_padrao", "49"), ("cst_cofins_padrao", "49"),
            ("cst_ipi_padrao", ""), ("c_enq_ipi_padrao", ""),
        ):
            if col_name not in cols:
                conn.execute(f"ALTER TABLE fiscal_config ADD COLUMN {col_name} TEXT NOT NULL DEFAULT '{default}'")
        for col_name in (
            "cert_filename",
            "cert_path",
            "cert_password_enc",
            "cert_subject",
            "cert_serial",
            "cert_thumbprint",
            "cert_valid_until",
            "cert_uploaded_at",
        ):
            if col_name not in cols:
                conn.execute(f"ALTER TABLE fiscal_config ADD COLUMN {col_name} TEXT DEFAULT ''")
        user_cols = {row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "permissions_json" not in user_cols:
            conn.execute("ALTER TABLE users ADD COLUMN permissions_json TEXT DEFAULT ''")
        sale_cols = {row["name"] for row in conn.execute("PRAGMA table_info(sales)").fetchall()}
        for col_name in (
            "authorization_at", "cancel_event_status", "cancel_event_xml",
            "cancel_response_xml", "cancel_protocol", "cancel_attempted_at",
        ):
            if col_name not in sale_cols:
                conn.execute(f"ALTER TABLE sales ADD COLUMN {col_name} TEXT DEFAULT ''")
        cash_cols = {row["name"] for row in conn.execute("PRAGMA table_info(cash_registers)").fetchall()}
        if "closing_notes" not in cash_cols:
            conn.execute("ALTER TABLE cash_registers ADD COLUMN closing_notes TEXT DEFAULT ''")
            conn.execute("""
                UPDATE cash_registers
                SET closing_notes = notes,
                    notes = COALESCE(NULLIF((
                        SELECT description FROM cash_movements
                        WHERE register_id = cash_registers.id AND movement_type = 'ABERTURA'
                        ORDER BY id LIMIT 1
                    ), 'Abertura de caixa'), '')
                WHERE status = 'FECHADO' AND COALESCE(notes, '') != ''
                  AND notes != COALESCE((
                      SELECT description FROM cash_movements
                      WHERE register_id = cash_registers.id AND movement_type = 'ABERTURA'
                      ORDER BY id LIMIT 1
                  ), 'Abertura de caixa')
            """)
        # Clear only legacy reversible storage. A DPAPI value must survive restarts.
        conn.execute("UPDATE fiscal_config SET cert_password_enc = '' WHERE cert_password_enc != '' AND cert_password_enc NOT LIKE 'dpapi:%' AND cert_password_enc NOT LIKE 'fernet:%'")
        # Earlier versions created local protocol numbers and allowed a client-supplied
        # authorization status without a SEFAZ response. Correct existing preview rows.
        conn.execute("UPDATE sales SET protocolo = '' WHERE status = 'PREVISAO_EMITIDA'")
        conn.execute("UPDATE sales SET protocolo = '' WHERE status = 'AUTORIZADA_HOMOLOG' AND xml_conteudo NOT LIKE '%<Signature%'")
        conn.execute("UPDATE sales SET status = 'PREVISAO_EMITIDA' WHERE status = 'AUTORIZADA_HOMOLOG' AND xml_conteudo NOT LIKE '%<Signature%'")
