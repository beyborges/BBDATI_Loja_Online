"""FastAPI application entrypoint for ModaFiscal ERP."""

from __future__ import annotations

import base64
import csv
import html
import io
import json
import os
import traceback
import zipfile
import xml.etree.ElementTree as ET
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import Body, Depends, FastAPI, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.auth import (
    ALL_MODULES,
    MODULE_DEFINITIONS,
    create_session,
    delete_session,
    get_current_user,
    hash_password,
    parse_user_permissions,
    require_module,
    session_cookie_name,
    verify_password,
)
from app.cert_manager import inspect_pfx_certificate, protect_cert_password, unprotect_cert_password
from app.database import current_db_path, db_session, init_db, reset_tenant_db_path, set_tenant_db_path
from app.tenancy import initialize_tenant, monitor_call, tenant_db_path
from app.sefaz_client import (
    build_signed_cancel_event, check_sefaz_status_servico, consult_nfe_status, sign_nfe_xml,
    transmit_cancel_event, transmit_nfe_sefaz,
)
from app.fiscal import (
    CCLASS_TRIB_LIST,
    CEST_VESTUARIO_CATALOG,
    CLOTHING_NCM_CATALOG,
    CSOSN_LIST,
    CST_IBS_CBS_LIST,
    CST_ICMS_LIST,
    CST_PIS_COFINS_LIST,
    ORIGENS_MERCADORIA,
    UF_CUF_MAP,
    calculate_item_taxes,
    generate_access_key,
    generate_nfce_qrcode_url,
    only_digits,
    validate_product_fiscal,
)
from app.schemas import (
    CancelSaleRequest,
    FiscalConfigInput,
    LoginRequest,
    ProductInput,
    SaleEmitRequest,
    SalePreviewRequest,
)
from app.seed import seed_database
from app.pdf_builder import build_sale_pdf
from app.xml_builder import build_nfe_xml

BASE_DIR = Path(__file__).resolve().parent.parent
STATIC_DIR = BASE_DIR / "static"

PAYMENT_LABELS = {
    "01": "Dinheiro",
    "03": "Cartão de Crédito",
    "04": "Cartão de Débito",
    "17": "PIX",
    "99": "Outros",
}


@asynccontextmanager
async def lifespan(_: FastAPI):
    if os.environ.get("LOJA_MULTI_TENANT") != "1":
        init_db()
        seed_database()
    else:
        tenant_root = Path(os.environ.get("LOJA_TENANT_ROOT", "/var/lib/modafiscal/tenants")).resolve()
        for db_path in tenant_root.glob("*/lojafiscal.db"):
            if not db_path.resolve().is_relative_to(tenant_root):
                continue
            token = set_tenant_db_path(db_path)
            try:
                init_db()
            finally:
                reset_tenant_db_path(token)
    yield


app = FastAPI(
    title="ModaFiscal ERP — Venda de Roupas & Cupons Fiscais SEFAZ",
    version="1.0.0",
    lifespan=lifespan,
)

if STATIC_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.middleware("http")
async def no_cache_static(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/static") or request.url.path == "/":
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate"
    return response


@app.middleware("http")
async def tenant_access(request: Request, call_next):
    if os.environ.get("LOJA_MULTI_TENANT") != "1":
        return await call_next(request)
    parts = request.scope["path"].split("/", 2)
    slug = parts[1] if len(parts) > 1 else ""
    try:
        path = tenant_db_path(slug)
    except ValueError:
        return JSONResponse({"detail": "Loja não encontrada."}, status_code=404)
    if len(parts) == 2 or (len(parts) == 3 and not parts[2]):
        if request.scope["path"] == f"/{slug}":
            return RedirectResponse(f"/{slug}/", status_code=308)
    route_path = "/" + (parts[2] if len(parts) == 3 else "")
    request.scope["root_path"] = f"/{slug}"
    request.state.tenant_slug = slug
    token = set_tenant_db_path(path)
    try:
        try:
            license_info = monitor_call("status", slug)
        except RuntimeError:
            return JSONResponse({"detail": "Monitor de licenças indisponível. Tente novamente."}, status_code=503)
        if not license_info.get("found"):
            return JSONResponse({"detail": "Loja não encontrada."}, status_code=404)
        request.state.license_info = license_info
        activation_route = route_path in ("/api/activation/status", "/api/activation/activate")
        if not license_info.get("active") or not license_info.get("activated"):
            if route_path == "/" and request.method == "GET":
                page = "license_blocked.html" if not license_info.get("active") else "activation.html"
                return FileResponse(str(STATIC_DIR / page), headers={"Cache-Control": "no-store"})
            if not activation_route:
                return JSONResponse(
                    {"detail": "Licença vencida ou suspensa." if not license_info.get("active") else "Ative esta loja antes de acessar."},
                    status_code=403,
                )
        return await call_next(request)
    finally:
        reset_tenant_db_path(token)


def _hydrate_product(conn, prod_row) -> dict[str, Any]:
    prod = dict(prod_row)
    variants = [
        dict(v)
        for v in conn.execute(
            "SELECT * FROM product_variants WHERE product_id = ? ORDER BY id",
            (prod["id"],),
        ).fetchall()
    ]
    cfg = conn.execute("SELECT crt FROM fiscal_config WHERE id = 1").fetchone()
    crt = cfg["crt"] if cfg else 1
    prod["usa_grade"] = bool(prod["usa_grade"])
    prod["sem_gtin"] = bool(prod["sem_gtin"])
    prod["ativo"] = bool(prod["ativo"])
    prod["variants"] = variants
    if prod["usa_grade"]:
        prod["estoque_total"] = sum(v["estoque"] for v in variants)
        prod["estoque_baixo"] = any(v["estoque"] <= v["estoque_minimo"] for v in variants)
    else:
        prod["estoque_total"] = prod["estoque_unico"]
        prod["estoque_baixo"] = prod["estoque_unico"] <= prod["estoque_minimo"]
    prod["validacao_sefaz"] = validate_product_fiscal(prod, crt=crt)
    return prod


@app.get("/")
def serve_index():
    index_file = STATIC_DIR / "index.html"
    if not index_file.exists():
        return {"status": "ok", "message": "ModaFiscal API running"}
    if os.environ.get("LOJA_MULTI_TENANT") == "1":
        html = index_file.read_text(encoding="utf-8").replace(
            'href="static/manifest.json"', 'href="manifest.webmanifest"', 1
        )
        return HTMLResponse(
            content=html,
            headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
        )
    return FileResponse(
        str(index_file),
        headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
    )


@app.get("/sw.js")
def serve_service_worker():
    return FileResponse(str(STATIC_DIR / "sw.js"), media_type="application/javascript",
                        headers={"Cache-Control": "no-store"})


@app.get("/manifest.webmanifest")
def tenant_manifest(request: Request):
    if os.environ.get("LOJA_MULTI_TENANT") != "1":
        raise HTTPException(status_code=404, detail="Recurso indisponível.")
    company = str(request.state.license_info.get("company") or "Minha Loja")
    return JSONResponse({
        "id": "./", "name": company, "short_name": company[:24],
        "description": f"Acesso à loja e ao PDV de {company}",
        "start_url": "./", "scope": "./", "display": "standalone",
        "background_color": "#fff9f0", "theme_color": "#ff9800", "lang": "pt-BR",
        "icons": [
            {"src": "static/icons/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "static/icons/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "maskable"},
            {"src": "static/icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": "static/icons/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ],
    }, media_type="application/manifest+json", headers={"Cache-Control": "no-store"})


@app.get("/instalar/")
@app.get("/instalar")
def tenant_install_page(request: Request):
    if os.environ.get("LOJA_MULTI_TENANT") != "1":
        raise HTTPException(status_code=404, detail="Recurso indisponível.")
    name = html.escape(str(request.state.license_info.get("company") or "Loja Online"))
    app_path = f"/{request.state.tenant_slug}/"
    page = (STATIC_DIR / "tenant_install.html").read_text(encoding="utf-8")
    page = page.replace("{{STORE_NAME}}", name).replace("{{APP_PATH}}", app_path)
    return HTMLResponse(page, headers={"Cache-Control": "no-store, no-cache, must-revalidate"})


class ActivateStoreRequest(BaseModel):
    code: str = Field(min_length=16, max_length=100)
    password: str = Field(min_length=12, max_length=128)


@app.get("/api/activation/status")
def activation_status(request: Request):
    if os.environ.get("LOJA_MULTI_TENANT") != "1":
        raise HTTPException(status_code=404, detail="Recurso indisponível.")
    info = request.state.license_info
    return {key: info.get(key) for key in ("company", "active", "activated", "license_status", "expires_at")}


@app.post("/api/activation/activate")
def activate_store(payload: ActivateStoreRequest, request: Request):
    if os.environ.get("LOJA_MULTI_TENANT") != "1":
        raise HTTPException(status_code=404, detail="Recurso indisponível.")
    info = request.state.license_info
    if not info.get("active") or info.get("activated"):
        raise HTTPException(status_code=409, detail="Esta loja não pode ser ativada neste momento.")
    try:
        result = monitor_call("activate", request.state.tenant_slug, payload.code.strip())
    except RuntimeError as err:
        raise HTTPException(status_code=503, detail="Monitor de licenças indisponível.") from err
    if not result.get("ok"):
        raise HTTPException(status_code=403, detail="Código de ativação inválido ou expirado.")
    try:
        initialize_tenant(result.get("company") or "Minha Loja", payload.password)
    except Exception as err:
        try:
            monitor_call("release", request.state.tenant_slug, payload.code.strip())
        except RuntimeError:
            pass
        raise HTTPException(status_code=503, detail="Não foi possível preparar a loja. Tente novamente.") from err
    return {"ok": True, "message": "Loja ativada. Entre com o usuário master e a senha escolhida."}


# ── Authentication ─────────────────────────────────────────────────────────────

@app.post("/api/auth/login")
def login(payload: LoginRequest, response: Response, request: Request):
    with db_session() as conn:
        user = conn.execute(
            "SELECT * FROM users WHERE username = ?", (payload.username.strip(),)
        ).fetchone()
        if not user or not user["active"] or not verify_password(payload.password, user["password_hash"]):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Usuário ou senha inválidos.",
            )

    token, expires_at = create_session(user["id"])
    response.set_cookie(
        key=session_cookie_name(request),
        value=token,
        httponly=True,
        samesite="lax",
        path=request.scope.get("root_path", "") + "/",
        max_age=12 * 3600,
    )
    perms = parse_user_permissions(user["role"], user["permissions_json"], user["username"])
    return {
        "token": token,
        "expires_at": expires_at,
        "user": {
            "id": user["id"],
            "username": user["username"],
            "full_name": user["full_name"],
            "role": user["role"],
            "permissions": perms,
        },
    }


@app.post("/api/auth/logout")
def logout(response: Response, request: Request, user: dict = Depends(get_current_user)):
    delete_session(user["token"])
    response.delete_cookie(session_cookie_name(request), path=request.scope.get("root_path", "") + "/")
    return {"ok": True}


@app.get("/api/auth/me")
def me(user: dict = Depends(get_current_user)):
    return {
        "id": user["id"],
        "username": user["username"],
        "full_name": user["full_name"],
        "role": user["role"],
        "permissions": user["permissions"],
    }


# ── Fiscal Catalogs & Config ───────────────────────────────────────────────────

@app.get("/api/fiscal/catalogs")
def get_fiscal_catalogs(_: dict = Depends(get_current_user)):
    return {
        "ncm_vestuario": CLOTHING_NCM_CATALOG,
        "origens": ORIGENS_MERCADORIA,
        "csosn": CSOSN_LIST,
        "cst_icms": CST_ICMS_LIST,
        "cst_pis_cofins": CST_PIS_COFINS_LIST,
        "cst_ibs_cbs": CST_IBS_CBS_LIST,
        "c_class_trib": CCLASS_TRIB_LIST,
        "cest_vestuario": CEST_VESTUARIO_CATALOG,
        "ufs": sorted(UF_CUF_MAP.keys()),
        "payment_methods": [
            {"codigo": k, "descricao": v} for k, v in PAYMENT_LABELS.items()
        ],
    }


def _safe_fiscal_config(row, *, include_csc: bool = False) -> dict[str, Any]:
    d = dict(row)
    has_cert = bool(d.get("cert_filename") and d.get("cert_path") and Path(d["cert_path"]).exists())
    has_cert_pwd = bool(d.get("cert_password_enc"))
    d.pop("cert_password_enc", None)
    d.pop("cert_path", None)
    if not include_csc:
        d.pop("csc_token", None)
    d["has_certificate"] = has_cert
    d["has_cert_password"] = has_cert_pwd
    return d


@app.get("/api/fiscal/config")
def get_fiscal_config(user: dict = Depends(get_current_user)):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM fiscal_config WHERE id = 1").fetchone()
        return _safe_fiscal_config(row, include_csc="settings" in user["permissions"])


@app.post("/api/fiscal/certificate")
def upload_fiscal_certificate(payload: dict = Body(...), _: dict = Depends(require_module("settings"))):
    filename = Path(str(payload.get("filename") or "")).name
    content_b64 = str(payload.get("content_base64") or "").strip()
    password = str(payload.get("password") or "")

    if not filename or not filename.lower().endswith((".pfx", ".p12")):
        raise HTTPException(status_code=422, detail="Selecione um arquivo de certificado A1 válido (.pfx ou .p12).")
    if not content_b64:
        raise HTTPException(status_code=422, detail="Arquivo do certificado vazio.")
    if not password:
        raise HTTPException(status_code=422, detail="Informe a senha do certificado digital.")

    try:
        if "," in content_b64:
            content_b64 = content_b64.split(",", 1)[1]
        raw_bytes = base64.b64decode(content_b64)
    except Exception:
        raise HTTPException(status_code=422, detail="Conteúdo do arquivo inválido.")

    if len(raw_bytes) < 64:
        raise HTTPException(status_code=422, detail="Arquivo de certificado inválido ou corrompido.")

    certs_dir = current_db_path().parent / "certs"
    certs_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name != "nt":
        certs_dir.chmod(0o700)
    target_path = certs_dir / f"a1_emitente{Path(filename).suffix.lower()}"
    tmp_path = certs_dir / f"tmp_validate{Path(filename).suffix.lower()}"
    tmp_path.write_bytes(raw_bytes)
    if os.name != "nt":
        tmp_path.chmod(0o600)

    try:
        cert_info = inspect_pfx_certificate(tmp_path, password)
    except ValueError as err:
        tmp_path.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail=str(err))

    # Move validated cert into permanent slot & remove old other extension if present
    for old in certs_dir.glob("a1_emitente.*"):
        if old != target_path:
            old.unlink(missing_ok=True)
    tmp_path.replace(target_path)

    with db_session() as conn:
        conn.execute(
            """
            UPDATE fiscal_config SET
                cert_filename = ?,
                cert_path = ?,
                cert_password_enc = ?,
                cert_subject = ?,
                cert_serial = ?,
                cert_thumbprint = ?,
                cert_valid_until = ?,
                cert_uploaded_at = datetime('now', 'localtime'),
                updated_at = datetime('now', 'localtime')
            WHERE id = 1
            """,
            (
                filename,
                str(target_path),
                protect_cert_password(password),
                cert_info["subject"],
                cert_info["serial"],
                cert_info["thumbprint"],
                cert_info["valid_until"],
            ),
        )
        row = conn.execute("SELECT * FROM fiscal_config WHERE id = 1").fetchone()
        return _safe_fiscal_config(row, include_csc=True)


@app.delete("/api/fiscal/certificate")
def remove_fiscal_certificate(_: dict = Depends(require_module("settings"))):
    with db_session() as conn:
        row = conn.execute("SELECT cert_path FROM fiscal_config WHERE id = 1").fetchone()
        if row and row["cert_path"]:
            Path(row["cert_path"]).unlink(missing_ok=True)
        conn.execute(
            """
            UPDATE fiscal_config SET
                cert_filename = '',
                cert_path = '',
                cert_password_enc = '',
                cert_subject = '',
                cert_serial = '',
                cert_thumbprint = '',
                cert_valid_until = '',
                cert_uploaded_at = '',
                updated_at = datetime('now', 'localtime')
            WHERE id = 1
            """
        )
        updated = conn.execute("SELECT * FROM fiscal_config WHERE id = 1").fetchone()
        return _safe_fiscal_config(updated, include_csc=True)


def _resolve_cert_for_sefaz(conn, provided_password: str = "") -> tuple[dict[str, Any], str]:
    cfg = dict(conn.execute("SELECT * FROM fiscal_config WHERE id = 1").fetchone())
    cert_path = cfg.get("cert_path") or ""
    if not (cfg.get("cert_filename") and cert_path and Path(cert_path).exists()):
        raise HTTPException(
            status_code=422,
            detail="Nenhum Certificado Digital A1 (.pfx/.p12) instalado em 'Emitente & Regime'.",
        )
    pwd = unprotect_cert_password(cfg.get("cert_password_enc") or "")
    if not pwd and provided_password:
        inspect_pfx_certificate(Path(cert_path), provided_password)
        pwd = provided_password
        enc = protect_cert_password(pwd)
        if enc:
            conn.execute("UPDATE fiscal_config SET cert_password_enc = ? WHERE id = 1", (enc,))
    if not pwd:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "CERT_PASSWORD_REQUIRED",
                "message": "Informe a senha do Certificado Digital A1 para assinar e comunicar com a SEFAZ.",
            },
        )
    return cfg, pwd


@app.post("/api/fiscal/sefaz-status")
def test_sefaz_status(payload: dict = Body(default={}), _: dict = Depends(require_module("settings"))):
    modelo = str(payload.get("modelo") or "65")
    cert_password = str(payload.get("cert_password") or "")
    if modelo not in ("55", "65"):
        raise HTTPException(status_code=422, detail="Modelo deve ser 65 (NFC-e) ou 55 (NF-e).")

    with db_session() as conn:
        try:
            cfg, pwd = _resolve_cert_for_sefaz(conn, cert_password)
        except ValueError as err:
            raise HTTPException(status_code=422, detail=str(err))

    try:
        res = check_sefaz_status_servico(
            cfg["cert_path"],
            protect_cert_password(pwd) or "",
            cfg["cuf"],
            cfg["uf"],
            modelo,
            int(cfg["ambiente"]),
        )
        return {
            "ok": res.get("cStat") == "107",
            "modelo": modelo,
            "ambiente": cfg["ambiente"],
            **res,
        }
    except Exception as err:
        raise HTTPException(status_code=502, detail=str(err))


DEFAULT_FISCAL_FIELDS: list[dict[str, Any]] = [
    {"key": "ncm", "label": "NCM (8 dígitos — Cap. 61 Malha / 62 Tecido Plano)", "group": "Identificação Fiscal", "visible": True, "required": True},
    {"key": "u_com_utrib", "label": "Unidade Comercial e Tributável (UN, PC, CJ, KIT)", "group": "Identificação Fiscal", "visible": True, "required": True},
    {"key": "gtin", "label": "Código de Barras (GTIN / EAN / SEM GTIN)", "group": "Identificação Fiscal", "visible": True, "required": False},
    {"key": "origem", "label": "Origem da Mercadoria (Tabela 0 a 8)", "group": "ICMS & Origem", "visible": True, "required": True},
    {"key": "csosn", "label": "CSOSN (Simples Nacional)", "group": "ICMS & Origem", "visible": True, "required": True},
    {"key": "cst_icms", "label": "CST ICMS (Regime Normal — Lucro Presumido/Real)", "group": "ICMS & Origem", "visible": False, "required": False},
    {"key": "cest", "label": "CEST (7 dígitos — Substituição Tributária / Antecipação)", "group": "ICMS & Origem", "visible": True, "required": False},
    {"key": "aliq_icms_red_mva", "label": "Alíquota ICMS (%), Redução Base (%) e MVA ST (%)", "group": "ICMS & Origem", "visible": False, "required": False},
    {"key": "cfop_interno", "label": "CFOP Venda Interna (NFC-e / NF-e Estadual — ex.: 5102)", "group": "Operação (CFOP)", "visible": True, "required": True},
    {"key": "cfop_interestadual", "label": "CFOP Venda Interestadual (NF-e Mod. 55 — ex.: 6102)", "group": "Operação (CFOP)", "visible": False, "required": False},
    {"key": "pis_cofins", "label": "PIS e COFINS (CST e Alíquotas de Saída)", "group": "PIS / COFINS", "visible": False, "required": False},
    {"key": "ibs_cbs", "label": "Reforma Tributária NT 2025.002 (CST IBS/CBS, cClassTrib e Alíquotas)", "group": "Reforma Tributária (LC 214/2025)", "visible": True, "required": True},
    {"key": "aliq_aprox_tributos", "label": "Carga Aproximada de Tributos Lei 12.741/2012 (% IBPT)", "group": "Transparência Fiscal", "visible": False, "required": False},
]


def _load_fiscal_fields_config(conn) -> list[dict[str, Any]]:
    row = conn.execute("SELECT fiscal_fields_config FROM fiscal_config WHERE id = 1").fetchone()
    raw = (row["fiscal_fields_config"] if row else "") or ""
    saved_map: dict[str, dict[str, bool]] = {}
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                for item in parsed:
                    if isinstance(item, dict) and item.get("key"):
                        saved_map[item["key"]] = {
                            "visible": bool(item.get("visible", True)),
                            "required": bool(item.get("required", False)),
                        }
        except json.JSONDecodeError:
            pass

    merged = []
    for base in DEFAULT_FISCAL_FIELDS:
        ov = saved_map.get(base["key"])
        visible = ov["visible"] if ov else base["visible"]
        required = ov["required"] if ov else base["required"]
        if required:
            visible = True
        merged.append({**base, "visible": visible, "required": required})
    return merged


@app.get("/api/fiscal/fields-config")
def get_fiscal_fields_config(_: dict = Depends(get_current_user)):
    with db_session() as conn:
        return {"fields": _load_fiscal_fields_config(conn)}


@app.put("/api/fiscal/fields-config")
def update_fiscal_fields_config(payload: dict = Body(...), _: dict = Depends(require_module("products"))):
    incoming = payload.get("fields", [])
    if not isinstance(incoming, list):
        raise HTTPException(status_code=422, detail="Lista de campos inválida.")

    valid_keys = {f["key"] for f in DEFAULT_FISCAL_FIELDS}
    sanitized = []
    for item in incoming:
        if isinstance(item, dict) and item.get("key") in valid_keys:
            req = bool(item.get("required", False))
            vis = True if req else bool(item.get("visible", False))
            sanitized.append({"key": item["key"], "visible": vis, "required": req})

    with db_session() as conn:
        conn.execute(
            "UPDATE fiscal_config SET fiscal_fields_config = ?, updated_at = datetime('now', 'localtime') WHERE id = 1",
            (json.dumps(sanitized),),
        )
        return {"fields": _load_fiscal_fields_config(conn)}


@app.put("/api/fiscal/config")
def update_fiscal_config(payload: FiscalConfigInput, _: dict = Depends(require_module("settings"))):
    uf_upper = payload.uf.upper()
    cuf = UF_CUF_MAP.get(uf_upper, payload.cuf)
    data = payload.model_dump()
    data["uf"] = uf_upper
    data["cuf"] = cuf
    data["cnpj"] = only_digits(data["cnpj"])
    data["ie"] = only_digits(data["ie"])
    data["cep"] = only_digits(data["cep"])

    if len(data["cnpj"]) != 14:
        raise HTTPException(status_code=422, detail="CNPJ do emitente deve ter 14 dígitos.")
    if data["cst_pis_padrao"] not in {"07", "49"} or data["cst_cofins_padrao"] not in {"07", "49"}:
        raise HTTPException(status_code=422, detail="CST padrão de PIS/COFINS deve ser 07 ou 49.")
    if (data["cst_ipi_padrao"], data["c_enq_ipi_padrao"]) not in {("", ""), ("53", "999")}:
        raise HTTPException(status_code=422, detail="IPI padrão deve ficar vazio ou usar CST 53 / enquadramento 999.")

    with db_session() as conn:
        previous_cfg = conn.execute(
            "SELECT ambiente, serie_nfce, prox_num_nfce, serie_nfe, prox_num_nfe, csc_id, csc_token FROM fiscal_config WHERE id = 1"
        ).fetchone()
        if previous_cfg and int(previous_cfg["ambiente"]) != int(data["ambiente"]):
            data["production_numbering_confirmed"] = False
            conn.execute(
                """INSERT INTO fiscal_environment_csc (ambiente, csc_id, csc_token)
                   VALUES (?, ?, ?)
                   ON CONFLICT(ambiente) DO UPDATE SET
                     csc_id = excluded.csc_id, csc_token = excluded.csc_token""",
                (int(previous_cfg["ambiente"]), previous_cfg["csc_id"], previous_cfg["csc_token"]),
            )
            target_csc = conn.execute(
                "SELECT csc_id, csc_token FROM fiscal_environment_csc WHERE ambiente = ?",
                (int(data["ambiente"]),),
            ).fetchone()
            data["csc_id"] = target_csc["csc_id"] if target_csc else ""
            data["csc_token"] = target_csc["csc_token"] if target_csc else ""
            # Never carry a test counter into production (or vice versa).
            for modelo, serie_field, next_field in (
                ("65", "serie_nfce", "prox_num_nfce"),
                ("55", "serie_nfe", "prox_num_nfe"),
            ):
                conn.execute(
                    """INSERT INTO fiscal_numbering (ambiente, modelo, serie, prox_numero)
                       VALUES (?, ?, ?, ?)
                       ON CONFLICT(ambiente, modelo) DO UPDATE SET
                         serie = excluded.serie, prox_numero = excluded.prox_numero""",
                    (int(previous_cfg["ambiente"]), modelo,
                     int(previous_cfg[serie_field]), int(previous_cfg[next_field])),
                )
                target = conn.execute(
                    "SELECT serie, prox_numero FROM fiscal_numbering WHERE ambiente = ? AND modelo = ?",
                    (int(data["ambiente"]), modelo),
                ).fetchone()
                if target is None:
                    raise HTTPException(status_code=409, detail="Numeração do ambiente SEFAZ selecionado não está configurada.")
                data[serie_field], data[next_field] = target["serie"], target["prox_numero"]
        for modelo, serie_field, next_field in (
            ("65", "serie_nfce", "prox_num_nfce"),
            ("55", "serie_nfe", "prox_num_nfe"),
        ):
            max_sale = conn.execute(
                "SELECT MAX(numero) AS max_num FROM sales WHERE ambiente = ? AND modelo = ? AND serie = ?",
                (int(data["ambiente"]), modelo, int(data[serie_field])),
            ).fetchone()["max_num"]
            if max_sale is not None and int(data[next_field]) <= int(max_sale):
                raise HTTPException(status_code=409, detail="O próximo número deve ser maior que o último documento registrado neste ambiente e série.")
        existing_tax_defaults = conn.execute(
            "SELECT cst_pis_padrao, cst_cofins_padrao, cst_ipi_padrao, c_enq_ipi_padrao FROM fiscal_config WHERE id = 1"
        ).fetchone()
        if existing_tax_defaults:
            for field in ("cst_pis_padrao", "cst_cofins_padrao", "cst_ipi_padrao", "c_enq_ipi_padrao"):
                if field not in payload.model_fields_set:
                    data[field] = existing_tax_defaults[field]
        conn.execute(
            """
            UPDATE fiscal_config SET
                razao_social = :razao_social,
                nome_fantasia = :nome_fantasia,
                cnpj = :cnpj,
                ie = :ie,
                im = :im,
                crt = :crt,
                uf = :uf,
                cuf = :cuf,
                municipio = :municipio,
                cmun = :cmun,
                logradouro = :logradouro,
                numero = :numero,
                complemento = :complemento,
                bairro = :bairro,
                cep = :cep,
                telefone = :telefone,
                ambiente = :ambiente,
                serie_nfce = :serie_nfce,
                prox_num_nfce = :prox_num_nfce,
                production_numbering_confirmed = :production_numbering_confirmed,
                serie_nfe = :serie_nfe,
                prox_num_nfe = :prox_num_nfe,
                csc_id = :csc_id,
                csc_token = :csc_token,
                cst_pis_padrao = :cst_pis_padrao,
                cst_cofins_padrao = :cst_cofins_padrao,
                cst_ipi_padrao = :cst_ipi_padrao,
                c_enq_ipi_padrao = :c_enq_ipi_padrao,
                aliq_ibs_uf_padrao = :aliq_ibs_uf_padrao,
                aliq_ibs_mun_padrao = :aliq_ibs_mun_padrao,
                aliq_cbs_padrao = :aliq_cbs_padrao,
                updated_at = datetime('now', 'localtime')
            WHERE id = 1
            """,
            data,
        )
        for modelo, serie_field, next_field in (
            ("65", "serie_nfce", "prox_num_nfce"),
            ("55", "serie_nfe", "prox_num_nfe"),
        ):
            conn.execute(
                """INSERT INTO fiscal_numbering (ambiente, modelo, serie, prox_numero)
                   VALUES (?, ?, ?, ?)
                   ON CONFLICT(ambiente, modelo) DO UPDATE SET
                     serie = excluded.serie, prox_numero = excluded.prox_numero""",
                (int(data["ambiente"]), modelo, int(data[serie_field]), int(data[next_field])),
            )
        conn.execute(
            """INSERT INTO fiscal_environment_csc (ambiente, csc_id, csc_token)
               VALUES (?, ?, ?)
               ON CONFLICT(ambiente) DO UPDATE SET
                 csc_id = excluded.csc_id, csc_token = excluded.csc_token""",
            (int(data["ambiente"]), data["csc_id"], data["csc_token"]),
        )
        row = conn.execute("SELECT * FROM fiscal_config WHERE id = 1").fetchone()
        return _safe_fiscal_config(row, include_csc=True)


@app.get("/api/fiscal/error-logs")
def list_sale_error_logs(
    start_date: str = Query(""),
    end_date: str = Query(""),
    status_filter: str = Query("all", alias="status"),
    limit: int = Query(100, ge=1, le=500),
    _: dict = Depends(require_module("settings")),
):
    start_date, end_date = _report_period(start_date, end_date)
    if status_filter not in ("all", "pending", "resolved"):
        raise HTTPException(status_code=422, detail="Filtro de status inválido.")
    clauses = ["substr(created_at, 1, 10) BETWEEN ? AND ?"]
    params: list[Any] = [start_date, end_date]
    if status_filter == "pending":
        clauses.append("resolved = 0")
    elif status_filter == "resolved":
        clauses.append("resolved = 1")
    where = " AND ".join(clauses)
    with db_session() as conn:
        counts = conn.execute(
            """SELECT COUNT(*) AS total_count,
                      COALESCE(SUM(CASE WHEN resolved = 0 THEN 1 ELSE 0 END), 0) AS pending_count
               FROM sale_error_logs WHERE substr(created_at, 1, 10) BETWEEN ? AND ?""",
            (start_date, end_date),
        ).fetchone()
        rows = conn.execute(
            f"SELECT * FROM sale_error_logs WHERE {where} ORDER BY id DESC LIMIT ?",
            (*params, limit),
        ).fetchall()
    return {
        "start_date": start_date,
        "end_date": end_date,
        "total_count": int(counts["total_count"] or 0),
        "pending_count": int(counts["pending_count"] or 0),
        "items": [dict(r) for r in rows],
    }


@app.post("/api/fiscal/error-logs/{log_id}/resolve")
def resolve_sale_error_log(
    log_id: int,
    payload: dict = Body(default={}),
    user: dict = Depends(require_module("settings")),
):
    resolved = bool(payload.get("resolved", True))
    with db_session() as conn:
        row = conn.execute("SELECT * FROM sale_error_logs WHERE id = ?", (log_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Registro de log não encontrado.")
        if resolved:
            conn.execute(
                "UPDATE sale_error_logs SET resolved = 1, resolved_at = datetime('now', 'localtime'), resolved_by = ? WHERE id = ?",
                (user.get("full_name") or user.get("username") or "", log_id),
            )
        else:
            conn.execute(
                "UPDATE sale_error_logs SET resolved = 0, resolved_at = '', resolved_by = '' WHERE id = ?",
                (log_id,),
            )
        updated = conn.execute("SELECT * FROM sale_error_logs WHERE id = ?", (log_id,)).fetchone()
    return dict(updated)


@app.post("/api/fiscal/error-logs/resolve-pending")
def resolve_pending_sale_error_logs(
    start_date: str = Query(""),
    end_date: str = Query(""),
    user: dict = Depends(require_module("settings")),
):
    start_date, end_date = _report_period(start_date, end_date)
    actor = user.get("full_name") or user.get("username") or ""
    with db_session() as conn:
        cur = conn.execute(
            """UPDATE sale_error_logs
               SET resolved = 1, resolved_at = datetime('now', 'localtime'), resolved_by = ?
               WHERE resolved = 0 AND substr(created_at, 1, 10) BETWEEN ? AND ?""",
            (actor, start_date, end_date),
        )
    return {"resolved_count": cur.rowcount, "start_date": start_date, "end_date": end_date}


# ── Master Dashboard ───────────────────────────────────────────────────────────

def _report_period(start_date: str, end_date: str) -> tuple[str, str]:
    today = date.today()
    first_day = today.replace(day=1).isoformat()
    start_date = start_date or first_day
    end_date = end_date or today.isoformat()
    try:
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Informe datas válidas no formato AAAA-MM-DD.") from exc
    if start.isoformat() != start_date or end.isoformat() != end_date or start > end:
        raise HTTPException(status_code=422, detail="O período informado é inválido.")
    return start_date, end_date

@app.get("/api/dashboard")
def get_dashboard(
    start_date: str = Query(""),
    end_date: str = Query(""),
    _: dict = Depends(require_module("dashboard")),
):
    start_date, end_date = _report_period(start_date, end_date)
    with db_session() as conn:
        cfg = _safe_fiscal_config(conn.execute("SELECT * FROM fiscal_config WHERE id = 1").fetchone())

        active_sales = conn.execute(
            "SELECT * FROM sales WHERE status != 'CANCELADA' AND substr(created_at, 1, 10) BETWEEN ? AND ? ORDER BY created_at DESC",
            (start_date, end_date),
        ).fetchall()
        all_sales = conn.execute(
            "SELECT * FROM sales WHERE substr(created_at, 1, 10) BETWEEN ? AND ? ORDER BY created_at DESC LIMIT 12",
            (start_date, end_date),
        ).fetchall()

        today_str = datetime.now().strftime("%Y-%m-%d")
        month_str = datetime.now().strftime("%Y-%m")

        faturamento_total = round(sum(s["total"] for s in active_sales), 2)
        faturamento_hoje = round(
            sum(s["total"] for s in active_sales if s["created_at"].startswith(today_str)), 2
        )
        faturamento_mes = round(
            sum(s["total"] for s in active_sales if s["created_at"].startswith(month_str)), 2
        )
        qtd_vendas = len(active_sales)
        ticket_medio = round(faturamento_total / qtd_vendas, 2) if qtd_vendas else 0.0

        qtd_nfce = sum(1 for s in active_sales if s["modelo"] == "65")
        qtd_nfe = sum(1 for s in active_sales if s["modelo"] == "55")

        total_icms = round(sum(s["total_icms"] for s in active_sales), 2)
        total_pis = round(sum(s["total_pis"] for s in active_sales), 2)
        total_cofins = round(sum(s["total_cofins"] for s in active_sales), 2)
        total_ibs = round(sum(s["total_ibs"] for s in active_sales), 2)
        total_cbs = round(sum(s["total_cbs"] for s in active_sales), 2)
        total_aprox = round(sum(s["total_aprox_tributos"] for s in active_sales), 2)

        # Inventory & SEFAZ readiness
        prod_rows = conn.execute("SELECT * FROM products WHERE ativo = 1").fetchall()
        products_hydrated = [_hydrate_product(conn, p) for p in prod_rows]
        pecas_em_estoque = sum(p["estoque_total"] for p in products_hydrated)
        alertas_estoque = [
            {
                "id": p["id"],
                "codigo_interno": p["codigo_interno"],
                "descricao": p["descricao"],
                "estoque_total": p["estoque_total"],
                "variacoes_baixas": [
                    f"{v['tamanho']}/{v['cor']} ({v['estoque']} un)"
                    for v in p["variants"]
                    if v["estoque"] <= v["estoque_minimo"]
                ],
            }
            for p in products_hydrated
            if p["estoque_baixo"]
        ]
        produtos_aptos = sum(1 for p in products_hydrated if p["validacao_sefaz"]["valid"])

        # Revenue by day (last 7 entries)
        by_day_rows = conn.execute(
            """
            SELECT substr(created_at, 1, 10) AS dia,
                   ROUND(SUM(total), 2) AS total,
                   COUNT(*) AS qtd
            FROM sales
            WHERE status != 'CANCELADA' AND substr(created_at, 1, 10) BETWEEN ? AND ?
            GROUP BY substr(created_at, 1, 10)
            ORDER BY dia ASC
            LIMIT 14
            """,
            (start_date, end_date),
        ).fetchall()

        # Revenue by NCM chapter (61 Malha vs 62 Tecido Plano)
        ncm_rows = conn.execute(
            """
            SELECT CASE
                     WHEN si.ncm LIKE '61%' THEN 'Cap. 61 (Malha)'
                     WHEN si.ncm LIKE '62%' THEN 'Cap. 62 (Tecido Plano)'
                     ELSE 'Outros Vestuário'
                   END AS grupo,
                   ROUND(SUM(si.valor_total), 2) AS total,
                   SUM(si.quantidade) AS pecas
            FROM sale_items si
            JOIN sales s ON s.id = si.sale_id
            WHERE s.status != 'CANCELADA' AND substr(s.created_at, 1, 10) BETWEEN ? AND ?
            GROUP BY grupo
            """,
            (start_date, end_date),
        ).fetchall()

        # Payment methods breakdown
        pag_rows = conn.execute(
            """
            SELECT sp.descricao_pag AS metodo,
                   ROUND(SUM(sp.valor), 2) AS total,
                   COUNT(*) AS qtd
            FROM sale_payments sp
            JOIN sales s ON s.id = sp.sale_id
            WHERE s.status != 'CANCELADA' AND substr(s.created_at, 1, 10) BETWEEN ? AND ?
            GROUP BY sp.descricao_pag
            ORDER BY total DESC
            """,
            (start_date, end_date),
        ).fetchall()

        return {
            "periodo": {"inicio": start_date, "fim": end_date},
            "empresa": {
                "nome_fantasia": cfg["nome_fantasia"],
                "razao_social": cfg["razao_social"],
                "cnpj": cfg["cnpj"],
                "uf": cfg["uf"],
                "crt": cfg["crt"],
                "ambiente": cfg["ambiente"],
            },
            "kpis": {
                "faturamento_hoje": faturamento_hoje,
                "faturamento_mes": faturamento_mes,
                "faturamento_total": faturamento_total,
                "qtd_vendas": qtd_vendas,
                "ticket_medio": ticket_medio,
                "qtd_nfce": qtd_nfce,
                "qtd_nfe": qtd_nfe,
                "pecas_em_estoque": pecas_em_estoque,
                "total_produtos": len(products_hydrated),
                "produtos_aptos_sefaz": produtos_aptos,
                "qtd_alertas_estoque": len(alertas_estoque),
            },
            "previsao_tributaria": {
                "total_icms": total_icms,
                "total_pis": total_pis,
                "total_cofins": total_cofins,
                "total_ibs": total_ibs,
                "total_cbs": total_cbs,
                "total_ibs_cbs": round(total_ibs + total_cbs, 2),
                "total_aprox_tributos": total_aprox,
            },
            "graficos": {
                "vendas_por_dia": [dict(r) for r in by_day_rows],
                "vendas_por_capitulo_ncm": [dict(r) for r in ncm_rows],
                "vendas_por_pagamento": [dict(r) for r in pag_rows],
            },
            "alertas_estoque": alertas_estoque,
            "ultimas_vendas": [
                {
                    "id": s["id"],
                    "modelo": s["modelo"],
                    "serie": s["serie"],
                    "numero": s["numero"],
                    "chave_acesso": s["chave_acesso"],
                    "status": s["status"],
                    "dest_nome": s["dest_nome"],
                    "total": s["total"],
                    "total_ibs": s["total_ibs"],
                    "total_cbs": s["total_cbs"],
                    "created_at": s["created_at"],
                }
                for s in all_sales
            ],
        }


@app.get("/api/reports")
def get_reports(
    start_date: str = Query(""),
    end_date: str = Query(""),
    _: dict = Depends(require_module("reports")),
):
    start_date, end_date = _report_period(start_date, end_date)
    with db_session() as conn:
        cfg = conn.execute("SELECT nome_fantasia, razao_social, cnpj FROM fiscal_config WHERE id = 1").fetchone()
        sales = [dict(row) for row in conn.execute(
            """SELECT id, created_at, modelo, serie, numero, dest_nome, status, total,
                      total_ibs, total_cbs
               FROM sales WHERE substr(created_at, 1, 10) BETWEEN ? AND ?
               ORDER BY created_at DESC, id DESC""",
            (start_date, end_date),
        ).fetchall()]
        active = [sale for sale in sales if sale["status"] != "CANCELADA"]
        movements = [dict(row) for row in conn.execute(
            """SELECT id, register_id, created_at, movement_type, payment_method,
                      description, user_name, amount
               FROM cash_movements WHERE substr(created_at, 1, 10) BETWEEN ? AND ?
               ORDER BY created_at DESC, id DESC""",
            (start_date, end_date),
        ).fetchall()]
        registers = [dict(row) for row in conn.execute(
            """SELECT id, opened_at, closed_at, opened_by_name, closed_by_name,
                      opening_balance, closing_balance_expected, closing_balance_counted,
                      notes, closing_notes, status
               FROM cash_registers
               WHERE substr(opened_at, 1, 10) BETWEEN ? AND ?
                  OR substr(closed_at, 1, 10) BETWEEN ? AND ?
               ORDER BY id DESC""",
            (start_date, end_date, start_date, end_date),
        ).fetchall()]
        totals_by_type = {
            movement_type: round(sum(float(m["amount"]) for m in movements if m["movement_type"] == movement_type), 2)
            for movement_type in ("ABERTURA", "VENDA", "SUPRIMENTO", "SANGRIA", "ESTORNO")
        }
        return {
            "periodo": {"inicio": start_date, "fim": end_date},
            "empresa": dict(cfg) if cfg else {},
            "vendas": {
                "resumo": {
                    "quantidade": len(active),
                    "canceladas": len(sales) - len(active),
                    "total": round(sum(float(s["total"]) for s in active), 2),
                    "nfce": sum(s["modelo"] == "65" for s in active),
                    "nfe": sum(s["modelo"] == "55" for s in active),
                },
                "items": sales,
            },
            "caixa": {
                "resumo": totals_by_type,
                "movimentacoes": movements,
                "caixas": registers,
            },
        }


def _accounting_sales(conn, start_date: str, end_date: str) -> list[dict[str, Any]]:
    return [dict(row) for row in conn.execute(
        """SELECT id, created_at, modelo, serie, numero, chave_acesso, status,
                  ambiente, protocolo, dest_nome, dest_doc, subtotal, desconto,
                  total, total_icms, total_pis, total_cofins, total_ibs,
                  total_cbs, total_aprox_tributos, cancelado_em,
                  authorization_at, cancel_event_status, cancel_protocol
           FROM sales WHERE substr(created_at, 1, 10) BETWEEN ? AND ?
           ORDER BY created_at DESC, id DESC""",
        (start_date, end_date),
    ).fetchall()]


def _accounting_summary(sales: list[dict[str, Any]]) -> dict[str, Any]:
    authorized = [s for s in sales if s["status"] in ("AUTORIZADA", "AUTORIZADA_HOMOLOG")]
    previews = [s for s in sales if s["status"] == "PREVISAO_EMITIDA"]
    canceled = [s for s in sales if s["status"] == "CANCELADA"]
    return {
        "total_documentos": len(sales),
        "autorizados_producao": sum(s["status"] == "AUTORIZADA" for s in authorized),
        "autorizados_homologacao": sum(s["status"] == "AUTORIZADA_HOMOLOG" for s in authorized),
        "previas": len(previews),
        "cancelados": len(canceled),
        "valor_autorizado_producao": round(sum(float(s["total"]) for s in authorized if s["status"] == "AUTORIZADA"), 2),
        "valor_autorizado_homologacao": round(sum(float(s["total"]) for s in authorized if s["status"] == "AUTORIZADA_HOMOLOG"), 2),
    }


def _accounting_csv(headers: list[str], rows: list[list[Any]]) -> bytes:
    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter=";", lineterminator="\r\n")
    writer.writerow(headers)
    for row in rows:
        writer.writerow([f"'{value}" if isinstance(value, str) and value.startswith(("=", "+", "-", "@")) else value for value in row])
    return ("\ufeff" + output.getvalue()).encode("utf-8")


@app.get("/api/accounting")
def get_accounting(
    start_date: str = Query(""),
    end_date: str = Query(""),
    _: dict = Depends(require_module("accounting")),
):
    start_date, end_date = _report_period(start_date, end_date)
    with db_session() as conn:
        sales = _accounting_sales(conn, start_date, end_date)
    return {"periodo": {"inicio": start_date, "fim": end_date}, "resumo": _accounting_summary(sales), "documentos": sales}


@app.get("/api/accounting/export")
def export_accounting(
    start_date: str = Query(""),
    end_date: str = Query(""),
    _: dict = Depends(require_module("accounting")),
):
    start_date, end_date = _report_period(start_date, end_date)
    with db_session() as conn:
        sales = _accounting_sales(conn, start_date, end_date)
        ids = [s["id"] for s in sales]
        items = []
        payments = []
        if ids:
            marks = ",".join("?" for _ in ids)
            items = [dict(row) for row in conn.execute(
                f"""SELECT sale_id, n_item, codigo_interno, gtin, descricao, tamanho, cor,
                           ncm, cest, cfop, quantidade, valor_unitario, desconto, valor_total,
                           csosn_cst, valor_icms, valor_pis, valor_cofins, valor_ibs, valor_cbs
                    FROM sale_items WHERE sale_id IN ({marks}) ORDER BY sale_id, n_item""", ids,
            ).fetchall()]
            payments = [dict(row) for row in conn.execute(
                f"""SELECT sale_id, t_pag, descricao_pag, valor FROM sale_payments
                    WHERE sale_id IN ({marks}) ORDER BY sale_id, id""", ids,
            ).fetchall()]
        authorized_xml = [dict(row) for row in conn.execute(
            """SELECT id, modelo, chave_acesso, status, xml_conteudo FROM sales
               WHERE substr(created_at, 1, 10) BETWEEN ? AND ?
                 AND status IN ('AUTORIZADA', 'AUTORIZADA_HOMOLOG')
               ORDER BY id""", (start_date, end_date),
        ).fetchall()]
        cancel_events = [dict(row) for row in conn.execute(
            """SELECT chave_acesso, cancel_event_xml, cancel_response_xml FROM sales
               WHERE substr(created_at, 1, 10) BETWEEN ? AND ?
                 AND cancel_event_status = 'CONFIRMADO'
               ORDER BY id""", (start_date, end_date),
        ).fetchall()]
        cash_movements = [dict(row) for row in conn.execute(
            """SELECT register_id, sale_id, created_at, movement_type, payment_method,
                      description, user_name, amount
               FROM cash_movements WHERE substr(created_at, 1, 10) BETWEEN ? AND ?
               ORDER BY created_at, id""", (start_date, end_date),
        ).fetchall()]

    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as bundle:
        sale_columns = ["id", "created_at", "modelo", "serie", "numero", "chave_acesso", "status", "ambiente", "protocolo", "dest_nome", "dest_doc", "subtotal", "desconto", "total", "total_icms", "total_pis", "total_cofins", "total_ibs", "total_cbs", "total_aprox_tributos", "cancelado_em", "authorization_at", "cancel_event_status", "cancel_protocol"]
        item_columns = ["sale_id", "n_item", "codigo_interno", "gtin", "descricao", "tamanho", "cor", "ncm", "cest", "cfop", "quantidade", "valor_unitario", "desconto", "valor_total", "csosn_cst", "valor_icms", "valor_pis", "valor_cofins", "valor_ibs", "valor_cbs"]
        pay_columns = ["sale_id", "t_pag", "descricao_pag", "valor"]
        cash_columns = ["register_id", "sale_id", "created_at", "movement_type", "payment_method", "description", "user_name", "amount"]
        bundle.writestr("vendas.csv", _accounting_csv(sale_columns, [[row.get(key, "") for key in sale_columns] for row in sales]))
        bundle.writestr("itens.csv", _accounting_csv(item_columns, [[row.get(key, "") for key in item_columns] for row in items]))
        bundle.writestr("pagamentos.csv", _accounting_csv(pay_columns, [[row.get(key, "") for key in pay_columns] for row in payments]))
        bundle.writestr("caixa_movimentacoes.csv", _accounting_csv(cash_columns, [[row.get(key, "") for key in cash_columns] for row in cash_movements]))
        for sale in authorized_xml:
            folder = "xml_producao" if sale["status"] == "AUTORIZADA" else "xml_homologacao"
            filename = f"{folder}/{'NFCe' if sale['modelo'] == '65' else 'NFe'}_{sale['chave_acesso']}.xml"
            bundle.writestr(filename, sale["xml_conteudo"])
        for sale in cancel_events:
            if sale["cancel_event_xml"]:
                bundle.writestr(f"cancelamentos/{sale['chave_acesso']}_evento_assinado.xml", sale["cancel_event_xml"])
            if sale["cancel_response_xml"]:
                bundle.writestr(f"cancelamentos/{sale['chave_acesso']}_retorno_sefaz.xml", sale["cancel_response_xml"])
        summary = _accounting_summary(sales)
        notes = (
            f"EXPORTAÇÃO CONTÁBIL - {start_date} a {end_date}\n"
            f"Autorizados em produção: {summary['autorizados_producao']}\n"
            f"Autorizados em homologação: {summary['autorizados_homologacao']} (sem valor fiscal)\n"
            f"Prévias: {summary['previas']} (não transmitidas)\n"
            f"Cancelados: {summary['cancelados']}\n\n"
            "vendas.csv inclui todos os documentos e seus status. itens.csv, pagamentos.csv e caixa_movimentacoes.csv se relacionam pelo sale_id.\n"
            "Os XMLs incluídos são os assinados armazenados pelo sistema; o protocolo consta em vendas.csv.\n"
            "O pacote inclui pedido assinado e retorno SEFAZ dos cancelamentos confirmados, quando disponíveis.\n"
            "Este pacote não contém o XML completo nfeProc com protNFe nem procEventoNFe consolidado.\n"
            "Confirme com o escritório se esses arquivos atendem à importação contábil pretendida.\n"
        )
        bundle.writestr("LEIA-ME.txt", notes.encode("utf-8"))
    return Response(
        content=archive.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="Contabeis_{start_date}_{end_date}.zip"', "Cache-Control": "no-store"},
    )


# ── Products & Grade Variations ────────────────────────────────────────────────

def _apply_accounting_required_validation(conn, data: dict[str, Any], validation: dict[str, Any]) -> dict[str, Any]:
    fields_cfg = {f["key"]: f for f in _load_fiscal_fields_config(conn)}
    existing_fields = {e["campo"] for e in validation["errors"]}
    if fields_cfg.get("cest", {}).get("required") and len(only_digits(data.get("cest") or "")) != 7 and "cest" not in existing_fields:
        validation["errors"].append({
            "campo": "cest",
            "rejeicao": "Obrigatório Contábil",
            "mensagem": "CEST (7 dígitos) foi marcado como obrigatório pelo Contábil em 'Campos Fiscais'.",
        })
    if fields_cfg.get("gtin", {}).get("required") and not data.get("sem_gtin") and not only_digits(data.get("gtin") or "") and "gtin" not in existing_fields:
        validation["errors"].append({
            "campo": "gtin",
            "rejeicao": "Obrigatório Contábil",
            "mensagem": "GTIN/EAN foi marcado como obrigatório pelo Contábil em 'Campos Fiscais'.",
        })
    validation["valid"] = len(validation["errors"]) == 0
    validation["sefaz_status"] = "APTO_EMISSAO" if validation["valid"] else "BLOQUEIO_PREVENTIVO"
    return validation


@app.post("/api/products/validate")
def validate_product_endpoint(payload: ProductInput, _: dict = Depends(require_module("products"))):
    data = payload.model_dump()
    with db_session() as conn:
        cfg = conn.execute("SELECT crt FROM fiscal_config WHERE id = 1").fetchone()
        crt = cfg["crt"] if cfg else 1
        validation = validate_product_fiscal(data, crt=crt)
        return _apply_accounting_required_validation(conn, data, validation)


@app.get("/api/products")
def list_products(
    search: str = Query("", description="Filtro por código, descrição, GTIN ou NCM"),
    only_active: bool = Query(False),
    _: dict = Depends(require_module("products", "pdv")),
):
    with db_session() as conn:
        sql = "SELECT * FROM products WHERE 1=1"
        params: list[Any] = []
        if only_active:
            sql += " AND ativo = 1"
        if search.strip():
            term = f"%{search.strip()}%"
            sql += " AND (codigo_interno LIKE ? OR descricao LIKE ? OR ncm LIKE ? OR gtin LIKE ? OR categoria LIKE ?)"
            params.extend([term, term, term, term, term])
        sql += " ORDER BY id DESC"
        rows = conn.execute(sql, params).fetchall()
        return [_hydrate_product(conn, r) for r in rows]


@app.get("/api/products/{product_id}")
def get_product(product_id: int, _: dict = Depends(require_module("products", "pdv"))):
    with db_session() as conn:
        row = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Produto não encontrado.")
        return _hydrate_product(conn, row)


@app.post("/api/products", status_code=status.HTTP_201_CREATED)
def create_product(payload: ProductInput, _: dict = Depends(require_module("products"))):
    data = payload.model_dump()
    data["ncm"] = only_digits(data["ncm"])
    data["cest"] = only_digits(data["cest"])
    data["gtin"] = "" if data["sem_gtin"] else only_digits(data["gtin"])
    data["cfop_interno"] = only_digits(data["cfop_interno"])
    data["cfop_interestadual"] = only_digits(data["cfop_interestadual"])
    data["c_class_trib"] = only_digits(data["c_class_trib"])
    data["u_com"] = data["u_com"].strip().upper()
    data["u_trib"] = data["u_trib"].strip().upper()
    if data["cst_pis"] == "07":
        data["aliq_pis"] = 0.0
    if data["cst_cofins"] == "07":
        data["aliq_cofins"] = 0.0

    with db_session() as conn:
        cfg = conn.execute("SELECT crt FROM fiscal_config WHERE id = 1").fetchone()
        crt = cfg["crt"] if cfg else 1
        if crt in (1, 2):
            data["aliq_pis"] = data["aliq_cofins"] = 0.0
        validation = _apply_accounting_required_validation(
            conn, data, validate_product_fiscal(data, crt=crt)
        )
        if not validation["valid"]:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": "Cadastro bloqueado pela validação preventiva Sefaz.",
                    "errors": validation["errors"],
                    "warnings": validation["warnings"],
                },
            )

        dup = conn.execute(
            "SELECT id FROM products WHERE codigo_interno = ?", (data["codigo_interno"].strip(),)
        ).fetchone()
        if dup:
            raise HTTPException(status_code=409, detail="Já existe um produto com este código interno.")

        if data["usa_grade"] and not payload.variants:
            raise HTTPException(
                status_code=422,
                detail="Quando o controle por grade está ativo, adicione ao menos 1 variação (Tamanho/Cor).",
            )

        cur = conn.execute(
            """
            INSERT INTO products (
                codigo_interno, descricao, categoria, marca, composicao,
                ncm, u_com, u_trib, sem_gtin, gtin, preco_custo, preco_venda,
                usa_grade, estoque_unico, estoque_minimo, origem, cest,
                csosn, cst_icms, aliq_icms, red_bc_icms, mva_st,
                cfop_interno, cfop_interestadual, cst_pis, aliq_pis,
                cst_cofins, aliq_cofins, cst_ibs_cbs, c_class_trib,
                aliq_ibs_uf, aliq_ibs_mun, aliq_cbs, aliq_aprox_tributos, ativo
            ) VALUES (
                :codigo_interno, :descricao, :categoria, :marca, :composicao,
                :ncm, :u_com, :u_trib, :sem_gtin, :gtin, :preco_custo, :preco_venda,
                :usa_grade, :estoque_unico, :estoque_minimo, :origem, :cest,
                :csosn, :cst_icms, :aliq_icms, :red_bc_icms, :mva_st,
                :cfop_interno, :cfop_interestadual, :cst_pis, :aliq_pis,
                :cst_cofins, :aliq_cofins, :cst_ibs_cbs, :c_class_trib,
                :aliq_ibs_uf, :aliq_ibs_mun, :aliq_cbs, :aliq_aprox_tributos, :ativo
            )
            """,
            {
                **data,
                "codigo_interno": data["codigo_interno"].strip(),
                "sem_gtin": 1 if data["sem_gtin"] else 0,
                "usa_grade": 1 if data["usa_grade"] else 0,
                "ativo": 1 if data["ativo"] else 0,
            },
        )
        pid = cur.lastrowid
        if data["usa_grade"]:
            for v in payload.variants:
                conn.execute(
                    """
                    INSERT INTO product_variants (
                        product_id, sku_variacao, tamanho, cor, gtin_variacao, estoque, estoque_minimo
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (pid, v.sku_variacao.strip(), v.tamanho.strip(), v.cor.strip(), only_digits(v.gtin_variacao), v.estoque, v.estoque_minimo),
                )

        created = conn.execute("SELECT * FROM products WHERE id = ?", (pid,)).fetchone()
        return _hydrate_product(conn, created)


@app.put("/api/products/{product_id}")
def update_product(product_id: int, payload: ProductInput, _: dict = Depends(require_module("products"))):
    data = payload.model_dump()
    data["ncm"] = only_digits(data["ncm"])
    data["cest"] = only_digits(data["cest"])
    data["gtin"] = "" if data["sem_gtin"] else only_digits(data["gtin"])
    data["cfop_interno"] = only_digits(data["cfop_interno"])
    data["cfop_interestadual"] = only_digits(data["cfop_interestadual"])
    data["c_class_trib"] = only_digits(data["c_class_trib"])
    data["u_com"] = data["u_com"].strip().upper()
    data["u_trib"] = data["u_trib"].strip().upper()
    if data["cst_pis"] == "07":
        data["aliq_pis"] = 0.0
    if data["cst_cofins"] == "07":
        data["aliq_cofins"] = 0.0

    with db_session() as conn:
        existing = conn.execute("SELECT id FROM products WHERE id = ?", (product_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Produto não encontrado.")

        cfg = conn.execute("SELECT crt FROM fiscal_config WHERE id = 1").fetchone()
        crt = cfg["crt"] if cfg else 1
        if crt in (1, 2):
            data["aliq_pis"] = data["aliq_cofins"] = 0.0
        validation = _apply_accounting_required_validation(
            conn, data, validate_product_fiscal(data, crt=crt)
        )
        if not validation["valid"]:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={
                    "message": "Atualização bloqueada pela validação preventiva Sefaz.",
                    "errors": validation["errors"],
                    "warnings": validation["warnings"],
                },
            )

        dup = conn.execute(
            "SELECT id FROM products WHERE codigo_interno = ? AND id != ?",
            (data["codigo_interno"].strip(), product_id),
        ).fetchone()
        if dup:
            raise HTTPException(status_code=409, detail="Já existe outro produto com este código interno.")

        if data["usa_grade"] and not payload.variants:
            raise HTTPException(
                status_code=422,
                detail="Quando o controle por grade está ativo, adicione ao menos 1 variação (Tamanho/Cor).",
            )

        conn.execute(
            """
            UPDATE products SET
                codigo_interno = :codigo_interno,
                descricao = :descricao,
                categoria = :categoria,
                marca = :marca,
                composicao = :composicao,
                ncm = :ncm,
                u_com = :u_com,
                u_trib = :u_trib,
                sem_gtin = :sem_gtin,
                gtin = :gtin,
                preco_custo = :preco_custo,
                preco_venda = :preco_venda,
                usa_grade = :usa_grade,
                estoque_unico = :estoque_unico,
                estoque_minimo = :estoque_minimo,
                origem = :origem,
                cest = :cest,
                csosn = :csosn,
                cst_icms = :cst_icms,
                aliq_icms = :aliq_icms,
                red_bc_icms = :red_bc_icms,
                mva_st = :mva_st,
                cfop_interno = :cfop_interno,
                cfop_interestadual = :cfop_interestadual,
                cst_pis = :cst_pis,
                aliq_pis = :aliq_pis,
                cst_cofins = :cst_cofins,
                aliq_cofins = :aliq_cofins,
                cst_ibs_cbs = :cst_ibs_cbs,
                c_class_trib = :c_class_trib,
                aliq_ibs_uf = :aliq_ibs_uf,
                aliq_ibs_mun = :aliq_ibs_mun,
                aliq_cbs = :aliq_cbs,
                aliq_aprox_tributos = :aliq_aprox_tributos,
                ativo = :ativo,
                updated_at = datetime('now', 'localtime')
            WHERE id = :id
            """,
            {
                **data,
                "id": product_id,
                "codigo_interno": data["codigo_interno"].strip(),
                "sem_gtin": 1 if data["sem_gtin"] else 0,
                "usa_grade": 1 if data["usa_grade"] else 0,
                "ativo": 1 if data["ativo"] else 0,
            },
        )

        # Sync variants cleanly without breaking historical sale_items FK
        existing_variants = {
            r["id"]: dict(r)
            for r in conn.execute(
                "SELECT * FROM product_variants WHERE product_id = ?", (product_id,)
            ).fetchall()
        }
        kept_ids = set()
        if data["usa_grade"]:
            for v in payload.variants:
                if v.id and v.id in existing_variants:
                    kept_ids.add(v.id)
                    conn.execute(
                        """
                        UPDATE product_variants
                        SET sku_variacao = ?, tamanho = ?, cor = ?, gtin_variacao = ?, estoque = ?, estoque_minimo = ?
                        WHERE id = ? AND product_id = ?
                        """,
                        (v.sku_variacao.strip(), v.tamanho.strip(), v.cor.strip(), only_digits(v.gtin_variacao), v.estoque, v.estoque_minimo, v.id, product_id),
                    )
                else:
                    cur_v = conn.execute(
                        """
                        INSERT INTO product_variants (
                            product_id, sku_variacao, tamanho, cor, gtin_variacao, estoque, estoque_minimo
                        ) VALUES (?, ?, ?, ?, ?, ?, ?)
                        """,
                        (product_id, v.sku_variacao.strip(), v.tamanho.strip(), v.cor.strip(), only_digits(v.gtin_variacao), v.estoque, v.estoque_minimo),
                    )
                    kept_ids.add(cur_v.lastrowid)

        for vid in existing_variants:
            if vid not in kept_ids:
                in_sale = conn.execute(
                    "SELECT 1 FROM sale_items WHERE variant_id = ? LIMIT 1", (vid,)
                ).fetchone()
                if in_sale:
                    conn.execute("UPDATE product_variants SET ativo = 0, estoque = 0 WHERE id = ?", (vid,))
                else:
                    conn.execute("DELETE FROM product_variants WHERE id = ?", (vid,))

        updated = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
        return _hydrate_product(conn, updated)


@app.delete("/api/products/{product_id}")
def delete_product(product_id: int, _: dict = Depends(require_module("products"))):
    with db_session() as conn:
        row = conn.execute("SELECT id FROM products WHERE id = ?", (product_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Produto não encontrado.")
        used = conn.execute("SELECT 1 FROM sale_items WHERE product_id = ? LIMIT 1", (product_id,)).fetchone()
        if used:
            conn.execute("UPDATE products SET ativo = 0 WHERE id = ?", (product_id,))
            return {"ok": True, "archived": True, "message": "Produto possui vendas vinculadas e foi inativado."}
        conn.execute("DELETE FROM products WHERE id = ?", (product_id,))
        return {"ok": True, "archived": False, "message": "Produto removido com sucesso."}


# ── Sales Preview & Fiscal Coupon / NF-e Emission ──────────────────────────────

def _prepare_sale_calculation(conn, payload: SalePreviewRequest) -> dict[str, Any]:
    cfg = _safe_fiscal_config(conn.execute("SELECT * FROM fiscal_config WHERE id = 1").fetchone(), include_csc=True)
    crt = int(cfg["crt"])

    if payload.modelo == "65" and payload.dest_uf.upper() != cfg["uf"].upper():
        raise HTTPException(
            status_code=422,
            detail=f"NFC-e (modelo 65) só permite operação interna presencial em {cfg['uf']}. Para venda interestadual ({payload.dest_uf}), selecione NF-e (modelo 55).",
        )

    calc_items = []
    requested_stock: dict[tuple[str, int], int] = {}
    raw_subtotal = 0.0
    item_discounts = 0.0

    for idx, item_req in enumerate(payload.items, start=1):
        prod_row = conn.execute("SELECT * FROM products WHERE id = ? AND ativo = 1", (item_req.product_id,)).fetchone()
        if not prod_row:
            raise HTTPException(status_code=404, detail=f"Produto ID {item_req.product_id} não encontrado ou inativo.")
        prod = dict(prod_row)

        val_check = validate_product_fiscal(prod, crt=crt)
        if not val_check["valid"]:
            raise HTTPException(
                status_code=422,
                detail=f"Produto '{prod['codigo_interno']}' bloqueado na pré-validação Sefaz: {val_check['errors'][0]['mensagem']}",
            )

        variant = None
        if prod["usa_grade"]:
            if not item_req.variant_id:
                raise HTTPException(
                    status_code=422,
                    detail=f"Selecione Tamanho/Cor na grade para o produto '{prod['descricao']}'.",
                )
            v_row = conn.execute(
                "SELECT * FROM product_variants WHERE id = ? AND product_id = ?",
                (item_req.variant_id, prod["id"]),
            ).fetchone()
            if not v_row:
                raise HTTPException(status_code=404, detail="Variação de grade não encontrada.")
            variant = dict(v_row)
            stock_key = ("variant", variant["id"])
            requested_stock[stock_key] = requested_stock.get(stock_key, 0) + item_req.quantidade
            if variant["estoque"] < requested_stock[stock_key]:
                raise HTTPException(
                    status_code=422,
                    detail=f"Estoque insuficiente para {prod['codigo_interno']} ({variant['tamanho']}/{variant['cor']}): disponível {variant['estoque']} un.",
                )
        else:
            stock_key = ("product", prod["id"])
            requested_stock[stock_key] = requested_stock.get(stock_key, 0) + item_req.quantidade
            if prod["estoque_unico"] < requested_stock[stock_key]:
                raise HTTPException(
                    status_code=422,
                    detail=f"Estoque insuficiente para {prod['codigo_interno']}: disponível {prod['estoque_unico']} un.",
                )

        unit_price = float(item_req.valor_unitario if item_req.valor_unitario is not None else prod["preco_venda"])
        raw_subtotal = round(raw_subtotal + (unit_price * item_req.quantidade), 2)
        item_discounts = round(item_discounts + item_req.desconto, 2)

        calc_items.append({
            "n_item": idx,
            "prod": prod,
            "variant": variant,
            "quantidade": item_req.quantidade,
            "valor_unitario": unit_price,
            "item_desconto": item_req.desconto,
        })

    # Distribute global discount proportionally across items if provided
    remaining_global = round(min(payload.desconto_global, max(0.0, raw_subtotal - item_discounts)), 2)
    final_items = []
    subtotal = 0.0
    total_desconto = 0.0
    total_icms = total_pis = total_cofins = total_ibs = total_cbs = total_aprox = 0.0

    for i, entry in enumerate(calc_items):
        prod = entry["prod"]
        variant = entry["variant"]
        item_bruto = round(entry["quantidade"] * entry["valor_unitario"], 2)
        net_before_global = max(0.0, item_bruto - entry["item_desconto"])
        base_for_ratio = max(0.01, raw_subtotal - item_discounts)

        if i == len(calc_items) - 1:
            extra_disc = remaining_global
        else:
            extra_disc = round(payload.desconto_global * (net_before_global / base_for_ratio), 2)
            extra_disc = min(extra_disc, remaining_global)
            remaining_global = round(remaining_global - extra_disc, 2)

        total_item_desc = round(entry["item_desconto"] + extra_disc, 2)
        tax = calculate_item_taxes(
            prod,
            entry["quantidade"],
            entry["valor_unitario"],
            total_item_desc,
            crt,
            payload.modelo,
            cfg["uf"],
            payload.dest_uf,
        )

        subtotal = round(subtotal + tax["valor_bruto"], 2)
        total_desconto = round(total_desconto + tax["desconto"], 2)
        total_icms = round(total_icms + tax["valor_icms"], 2)
        total_pis = round(total_pis + tax["valor_pis"], 2)
        total_cofins = round(total_cofins + tax["valor_cofins"], 2)
        total_ibs = round(total_ibs + tax["valor_ibs"], 2)
        total_cbs = round(total_cbs + tax["valor_cbs"], 2)
        total_aprox = round(total_aprox + tax["valor_aprox_tributos"], 2)

        gtin_val = "SEM GTIN" if prod["sem_gtin"] else (
            (variant["gtin_variacao"] if variant and variant["gtin_variacao"] else prod["gtin"]) or "SEM GTIN"
        )
        final_items.append({
            "product_id": prod["id"],
            "variant_id": variant["id"] if variant else None,
            "n_item": entry["n_item"],
            "codigo_interno": prod["codigo_interno"],
            "gtin": gtin_val,
            "descricao": prod["descricao"],
            "tamanho": variant["tamanho"] if variant else "",
            "cor": variant["cor"] if variant else "",
            "ncm": prod["ncm"],
            "cest": prod["cest"],
            "cfop": tax["cfop"],
            "u_com": prod["u_com"],
            "quantidade": entry["quantidade"],
            "valor_unitario": entry["valor_unitario"],
            "desconto": tax["desconto"],
            "valor_total": tax["valor_total"],
            "origem": prod["origem"],
            "csosn_cst": tax["csosn_cst"],
            "base_icms": tax["base_icms"],
            "aliq_icms": tax["aliq_icms"],
            "valor_icms": tax["valor_icms"],
            "cst_pis": tax["cst_pis"],
            "aliq_pis": tax["aliq_pis"],
            "valor_pis": tax["valor_pis"],
            "cst_cofins": tax["cst_cofins"],
            "aliq_cofins": tax["aliq_cofins"],
            "valor_cofins": tax["valor_cofins"],
            "cst_ibs_cbs": tax["cst_ibs_cbs"],
            "c_class_trib": tax["c_class_trib"],
            "aliq_ibs_uf": tax["aliq_ibs_uf"],
            "aliq_ibs_mun": tax["aliq_ibs_mun"],
            "valor_ibs": tax["valor_ibs"],
            "aliq_cbs": tax["aliq_cbs"],
            "valor_cbs": tax["valor_cbs"],
            "valor_aprox_tributos": tax["valor_aprox_tributos"],
        })

    total = round(subtotal - total_desconto, 2)
    return {
        "config": cfg,
        "modelo": payload.modelo,
        "subtotal": subtotal,
        "desconto": total_desconto,
        "total": total,
        "total_icms": total_icms,
        "total_pis": total_pis,
        "total_cofins": total_cofins,
        "total_ibs": total_ibs,
        "total_cbs": total_cbs,
        "total_aprox_tributos": total_aprox,
        "items": final_items,
    }


@app.post("/api/sales/preview")
def preview_sale(payload: SalePreviewRequest, _: dict = Depends(require_module("pdv"))):
    with db_session() as conn:
        calc = _prepare_sale_calculation(conn, payload)
        cfg = calc.pop("config")
        serie = cfg["serie_nfce"] if payload.modelo == "65" else cfg["serie_nfe"]
        prox_num = cfg["prox_num_nfce"] if payload.modelo == "65" else cfg["prox_num_nfe"]
        return {
            **calc,
            "serie_prevista": serie,
            "numero_previsto": prox_num,
            "crt": cfg["crt"],
            "uf_emitente": cfg["uf"],
            "ambiente": cfg["ambiente"],
        }


def _record_sale_error(
    *,
    stage: str,
    message: str,
    http_status: int = 500,
    error_code: str = "",
    details: str = "",
    sale_id: int | None = None,
    sale_numero: int | None = None,
    sale_modelo: str = "",
    ambiente: int | None = None,
    user: dict | None = None,
) -> None:
    """Persist any sale/SEFAZ error outside the failed transaction so operators can audit and resolve it."""
    try:
        with db_session() as log_conn:
            if sale_id is not None and (sale_numero is None or ambiente is None or not sale_modelo):
                s_row = log_conn.execute(
                    "SELECT numero, modelo, ambiente FROM sales WHERE id = ?", (sale_id,)
                ).fetchone()
                if s_row:
                    sale_numero = sale_numero if sale_numero is not None else s_row["numero"]
                    sale_modelo = sale_modelo or str(s_row["modelo"] or "")
                    ambiente = ambiente if ambiente is not None else s_row["ambiente"]
            if ambiente is None:
                cfg_row = log_conn.execute("SELECT ambiente FROM fiscal_config WHERE id = 1").fetchone()
                if cfg_row:
                    ambiente = cfg_row["ambiente"]
            log_conn.execute(
                """INSERT INTO sale_error_logs (
                       stage, http_status, error_code, message, details,
                       sale_id, sale_numero, sale_modelo, ambiente,
                       user_id, user_name
                   ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    stage,
                    int(http_status),
                    str(error_code or "")[:80],
                    str(message or "Erro não especificado")[:1000],
                    str(details or "")[:4000],
                    sale_id,
                    sale_numero,
                    str(sale_modelo or ""),
                    ambiente,
                    user.get("id") if user else None,
                    (user.get("full_name") or user.get("username") or "") if user else "",
                ),
            )
    except Exception:
        pass


def _run_logged_sale_action(
    stage: str,
    action,
    *,
    sale_id: int | None = None,
    sale_modelo: str = "",
    user: dict | None = None,
):
    """Run a sale/SEFAZ action and persist HTTPException or unexpected failures in sale_error_logs."""
    try:
        return action()
    except HTTPException as exc:
        _record_sale_error(
            stage=stage,
            http_status=exc.status_code,
            error_code=f"HTTP_{exc.status_code}",
            message=str(exc.detail),
            sale_id=sale_id,
            sale_modelo=sale_modelo,
            user=user,
        )
        raise
    except Exception as exc:
        _record_sale_error(
            stage=stage,
            http_status=500,
            error_code=type(exc).__name__,
            message=str(exc) or type(exc).__name__,
            details=traceback.format_exc()[-2000:],
            sale_id=sale_id,
            sale_modelo=sale_modelo,
            user=user,
        )
        raise


@app.post("/api/sales/emit", status_code=status.HTTP_201_CREATED)
def emit_sale(payload: SaleEmitRequest, user: dict = Depends(require_module("pdv"))):
    return _run_logged_sale_action(
        "EMITIR_VENDA",
        lambda: _emit_sale_impl(payload, user),
        sale_modelo=payload.modelo,
        user=user,
    )


def _emit_sale_impl(payload: SaleEmitRequest, user: dict):
    if payload.emitir_como != "PREVISAO_EMITIDA":
        raise HTTPException(status_code=422, detail="O sistema gera somente previsão fiscal, sem autorização da SEFAZ.")
    dest_doc_digits = only_digits(payload.dest_doc)
    if payload.modelo == "55" and len(dest_doc_digits) not in (11, 14):
        raise HTTPException(
            status_code=422,
            detail="NF-e (modelo 55) exige CPF (11 dígitos) ou CNPJ (14 dígitos) do destinatário.",
        )
    if payload.modelo == "65" and dest_doc_digits and len(dest_doc_digits) not in (11, 14):
        raise HTTPException(status_code=422, detail="CPF/CNPJ na NFC-e deve ter 11 ou 14 dígitos.")

    with db_session() as conn:
        conn.execute("BEGIN IMMEDIATE")
        open_reg = conn.execute(
            "SELECT id FROM cash_registers WHERE status = 'ABERTO' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if not open_reg:
            raise HTTPException(status_code=409, detail="Não há caixa aberto. Abra o caixa antes de realizar a venda.")
        calc = _prepare_sale_calculation(conn, payload)
        cfg = calc["config"]
        if int(cfg["ambiente"]) == 1:
            if not cfg["production_numbering_confirmed"]:
                raise HTTPException(status_code=422, detail="Confirme a série e o próximo número da NFC-e de produção em Emitente & Regime antes de vender.")
            if not str(cfg["csc_id"] or "").isdigit() or not str(cfg["csc_token"] or "").strip() or cfg["csc_token"] == "MODA-FISCAL-SP-2026-CSC":
                raise HTTPException(status_code=422, detail="Configure o ID numérico e o Código CSC de produção nos campos corretos em Emitente & Regime.")
            cert = conn.execute(
                "SELECT cert_path, cert_password_enc, cert_subject FROM fiscal_config WHERE id = 1"
            ).fetchone()
            cert_path = str(cert["cert_path"] or "")
            if not cert_path or not Path(cert_path).is_file() or not unprotect_cert_password(str(cert["cert_password_enc"] or "")):
                raise HTTPException(status_code=422, detail="Certificado A1 ou senha indisponível neste servidor para a emissão em produção.")
            if only_digits(str(cfg["cnpj"])) not in only_digits(str(cert["cert_subject"] or "")):
                raise HTTPException(status_code=422, detail="O CNPJ do certificado A1 não corresponde ao emitente configurado.")
        total = calc["total"]

        valor_recebido = round(sum(p.valor for p in payload.payments), 2)
        if valor_recebido + 0.001 < total:
            raise HTTPException(
                status_code=422,
                detail=f"Valor pago (R$ {valor_recebido:.2f}) é menor que o total da venda (R$ {total:.2f}).",
            )
        troco = round(max(0.0, valor_recebido - total), 2)
        if troco > 0 and not any(p.t_pag == "01" and round(p.valor, 2) >= troco for p in payload.payments):
            raise HTTPException(status_code=422, detail="Valor acima do total só é permitido quando o troco pode sair do pagamento em dinheiro.")

        modelo = payload.modelo
        serie = cfg["serie_nfce"] if modelo == "65" else cfg["serie_nfe"]
        numero = cfg["prox_num_nfce"] if modelo == "65" else cfg["prox_num_nfe"]
        dt = datetime.now()

        chave, cnf = generate_access_key(cfg["cuf"], cfg["cnpj"], modelo, serie, numero, dt=dt)
        qr_url = (
            generate_nfce_qrcode_url(chave, cfg["ambiente"], cfg["csc_id"], cfg["csc_token"], cfg["uf"])
            if modelo == "65"
            else ""
        )
        status_doc = "PREVISAO_EMITIDA"
        protocolo = ""

        payments = [
            {
                "t_pag": p.t_pag,
                "descricao_pag": PAYMENT_LABELS.get(p.t_pag, "Outros"),
                "valor": round(p.valor, 2),
            }
            for p in payload.payments
        ]

        sale_header = {
            "modelo": modelo,
            "serie": serie,
            "numero": numero,
            "chave_acesso": chave,
            "protocolo": protocolo,
            "status": status_doc,
            "ambiente": cfg["ambiente"],
            "crt_emitente": cfg["crt"],
            "dest_nome": payload.dest_nome.strip() or "CONSUMIDOR NÃO IDENTIFICADO",
            "dest_doc": dest_doc_digits,
            "dest_ie": only_digits(payload.dest_ie),
            "dest_uf": payload.dest_uf.upper(),
            "dest_municipio": payload.dest_municipio.strip(),
            "dest_endereco": payload.dest_endereco.strip(),
            "dest_email": payload.dest_email.strip(),
            "subtotal": calc["subtotal"],
            "desconto": calc["desconto"],
            "total": total,
            "total_icms": calc["total_icms"],
            "total_pis": calc["total_pis"],
            "total_cofins": calc["total_cofins"],
            "total_ibs": calc["total_ibs"],
            "total_cbs": calc["total_cbs"],
            "total_aprox_tributos": calc["total_aprox_tributos"],
            "valor_recebido": valor_recebido,
            "troco": troco,
            "qrcode_url": qr_url,
        }

        xml_str = build_nfe_xml(cfg, sale_header, calc["items"], payments, cnf, dt=dt)

        cur_sale = conn.execute(
            """
            INSERT INTO sales (
                modelo, serie, numero, chave_acesso, protocolo, status, ambiente,
                crt_emitente, dest_nome, dest_doc, dest_ie, dest_uf, dest_municipio,
                dest_endereco, dest_email, subtotal, desconto, total, total_icms,
                total_pis, total_cofins, total_ibs, total_cbs, total_aprox_tributos,
                valor_recebido, troco, qrcode_url, xml_conteudo, user_id, created_at
            ) VALUES (
                :modelo, :serie, :numero, :chave_acesso, :protocolo, :status, :ambiente,
                :crt_emitente, :dest_nome, :dest_doc, :dest_ie, :dest_uf, :dest_municipio,
                :dest_endereco, :dest_email, :subtotal, :desconto, :total, :total_icms,
                :total_pis, :total_cofins, :total_ibs, :total_cbs, :total_aprox_tributos,
                :valor_recebido, :troco, :qrcode_url, :xml_conteudo, :user_id, :created_at
            )
            """,
            {
                **sale_header,
                "xml_conteudo": xml_str,
                "user_id": user["id"],
                "created_at": dt.strftime("%Y-%m-%d %H:%M:%S"),
            },
        )
        sale_id = cur_sale.lastrowid

        for item in calc["items"]:
            conn.execute(
                """
                INSERT INTO sale_items (
                    sale_id, product_id, variant_id, n_item, codigo_interno, gtin,
                    descricao, tamanho, cor, ncm, cest, cfop, u_com, quantidade,
                    valor_unitario, desconto, valor_total, origem, csosn_cst,
                    base_icms, aliq_icms, valor_icms, cst_pis, aliq_pis, valor_pis,
                    cst_cofins, aliq_cofins, valor_cofins, cst_ibs_cbs, c_class_trib,
                    aliq_ibs_uf, aliq_ibs_mun, valor_ibs, aliq_cbs, valor_cbs,
                    valor_aprox_tributos
                ) VALUES (
                    :sale_id, :product_id, :variant_id, :n_item, :codigo_interno, :gtin,
                    :descricao, :tamanho, :cor, :ncm, :cest, :cfop, :u_com, :quantidade,
                    :valor_unitario, :desconto, :valor_total, :origem, :csosn_cst,
                    :base_icms, :aliq_icms, :valor_icms, :cst_pis, :aliq_pis, :valor_pis,
                    :cst_cofins, :aliq_cofins, :valor_cofins, :cst_ibs_cbs, :c_class_trib,
                    :aliq_ibs_uf, :aliq_ibs_mun, :valor_ibs, :aliq_cbs, :valor_cbs,
                    :valor_aprox_tributos
                )
                """,
                {**item, "sale_id": sale_id},
            )
            # Decrement inventory
            if item["variant_id"]:
                conn.execute(
                    "UPDATE product_variants SET estoque = estoque - ? WHERE id = ?",
                    (int(item["quantidade"]), item["variant_id"]),
                )
            else:
                conn.execute(
                    "UPDATE products SET estoque_unico = estoque_unico - ? WHERE id = ?",
                    (int(item["quantidade"]), item["product_id"]),
                )

        for p in payments:
            conn.execute(
                "INSERT INTO sale_payments (sale_id, t_pag, descricao_pag, valor) VALUES (?, ?, ?, ?)",
                (sale_id, p["t_pag"], p["descricao_pag"], p["valor"]),
            )

        # Registrar movimentação automática no caixa aberto (se houver)
        if open_reg:
            for p in payments:
                net_val = round(p["valor"] - troco, 2) if p["t_pag"] == "01" else p["valor"]
                conn.execute(
                    """
                    INSERT INTO cash_movements (
                        register_id, sale_id, user_id, user_name, movement_type,
                        payment_method, description, amount, created_at
                    ) VALUES (?, ?, ?, ?, 'VENDA', ?, ?, ?, ?)
                    """,
                    (
                        open_reg["id"],
                        sale_id,
                        user["id"],
                        user["full_name"],
                        p["descricao_pag"],
                        f"Venda #{numero:06d} ({'NFC-e' if modelo == '65' else 'NF-e'})",
                        net_val,
                        dt.strftime("%Y-%m-%d %H:%M:%S"),
                    ),
                )

        if modelo == "65":
            conn.execute("UPDATE fiscal_config SET prox_num_nfce = prox_num_nfce + 1 WHERE id = 1")
        else:
            conn.execute("UPDATE fiscal_config SET prox_num_nfe = prox_num_nfe + 1 WHERE id = 1")
        conn.execute(
            "UPDATE fiscal_numbering SET prox_numero = ? WHERE ambiente = ? AND modelo = ?",
            (int(numero) + 1, int(cfg["ambiente"]), str(modelo)),
        )

        return _get_sale_detail_dict(conn, sale_id)


def _get_sale_detail_dict(conn, sale_id: int) -> dict[str, Any]:
    sale = conn.execute("SELECT * FROM sales WHERE id = ?", (sale_id,)).fetchone()
    if not sale:
        raise HTTPException(status_code=404, detail="Cupom/Nota fiscal não encontrado.")
    cfg = _safe_fiscal_config(conn.execute("SELECT * FROM fiscal_config WHERE id = 1").fetchone())
    items = [
        dict(r)
        for r in conn.execute("SELECT * FROM sale_items WHERE sale_id = ? ORDER BY n_item", (sale_id,)).fetchall()
    ]
    payments = [
        dict(r)
        for r in conn.execute("SELECT * FROM sale_payments WHERE sale_id = ?", (sale_id,)).fetchall()
    ]
    return {
        **dict(sale),
        **_cancel_availability(dict(sale)),
        "emitente": cfg,
        "items": items,
        "payments": payments,
    }


def _cancel_availability(sale: dict[str, Any]) -> dict[str, Any]:
    if sale["status"] not in ("AUTORIZADA", "AUTORIZADA_HOMOLOG") or str(sale["modelo"]) != "65":
        return {"cancel_allowed": False, "cancel_deadline": ""}
    issued = ""
    try:
        root = ET.fromstring(sale.get("xml_conteudo") or "")
        issued = next((elem.text or "" for elem in root.iter() if elem.tag.split("}")[-1] == "dhEmi"), "")
    except ET.ParseError:
        pass
    base = sale.get("authorization_at") or issued or sale.get("created_at") or ""
    try:
        dt = datetime.fromisoformat(base.strip())
        if dt.tzinfo is None:
            dt = dt.astimezone()
        deadline = dt + timedelta(minutes=30)
        return {
            "cancel_allowed": datetime.now(timezone.utc) <= deadline.astimezone(timezone.utc)
                              and sale.get("cancel_event_status") not in ("PENDENTE", "CONFIRMADO"),
            "cancel_deadline": deadline.isoformat(timespec="seconds"),
        }
    except ValueError:
        return {"cancel_allowed": False, "cancel_deadline": ""}


@app.get("/api/sales")
def list_sales(
    modelo: str = Query("", description="Filtrar por 65 (NFC-e) ou 55 (NF-e)"),
    status_filter: str = Query("", alias="status"),
    today_only: bool = Query(False, description="Somente vendas feitas hoje"),
    start_date: str = Query("", description="Data inicial no formato AAAA-MM-DD"),
    end_date: str = Query("", description="Data final no formato AAAA-MM-DD"),
    _: dict = Depends(require_module("sales", "pdv", "dashboard", "caixa")),
):
    if start_date or end_date:
        if not start_date or not end_date:
            raise HTTPException(status_code=422, detail="Informe as duas datas do período.")
        start_date, end_date = _report_period(start_date, end_date)
    with db_session() as conn:
        sql = "SELECT * FROM sales WHERE 1=1"
        params: list[Any] = []
        if modelo in ("55", "65"):
            sql += " AND modelo = ?"
            params.append(modelo)
        if status_filter:
            sql += " AND status = ?"
            params.append(status_filter)
        if start_date and end_date:
            sql += " AND substr(created_at, 1, 10) BETWEEN ? AND ?"
            params.extend((start_date, end_date))
        elif today_only:
            today_str = datetime.now().strftime("%Y-%m-%d")
            sql += " AND substr(created_at, 1, 10) = ?"
            params.append(today_str)
        sql += " ORDER BY id DESC"
        rows = conn.execute(sql, params).fetchall()
        result = []
        for r in rows:
            d = dict(r)
            d.update(_cancel_availability(d))
            d.pop("xml_conteudo", None)
            d.pop("cancel_event_xml", None)
            d.pop("cancel_response_xml", None)
            d["qtd_itens"] = conn.execute(
                "SELECT COALESCE(SUM(quantidade), 0) AS q FROM sale_items WHERE sale_id = ?", (r["id"],)
            ).fetchone()["q"]
            pay_rows = conn.execute(
                "SELECT descricao_pag FROM sale_payments WHERE sale_id = ?", (r["id"],)
            ).fetchall()
            d["forma_pagamento"] = ", ".join(p["descricao_pag"] for p in pay_rows) or "Não informado"
            result.append(d)
        return result


@app.get("/api/sales/{sale_id}")
def get_sale(sale_id: int, _: dict = Depends(require_module("sales", "pdv", "dashboard", "caixa"))):
    with db_session() as conn:
        return _get_sale_detail_dict(conn, sale_id)


@app.get("/api/sales/{sale_id}/xml")
def download_sale_xml(sale_id: int, _: dict = Depends(require_module("sales", "pdv", "dashboard", "caixa"))):
    with db_session() as conn:
        sale = conn.execute(
            "SELECT chave_acesso, modelo, xml_conteudo FROM sales WHERE id = ?", (sale_id,)
        ).fetchone()
        if not sale:
            raise HTTPException(status_code=404, detail="Nota não encontrada.")
        filename = f"{'NFCe' if sale['modelo'] == '65' else 'NFe'}_{sale['chave_acesso']}.xml"
        return PlainTextResponse(
            content=sale["xml_conteudo"],
            media_type="application/xml",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )


@app.get("/api/sales/{sale_id}/pdf")
def download_sale_pdf(sale_id: int, _: dict = Depends(require_module("sales", "pdv", "dashboard", "caixa"))):
    with db_session() as conn:
        sale = _get_sale_detail_dict(conn, sale_id)
    pdf_bytes = build_sale_pdf(sale)
    filename = f"{'NFCe' if sale['modelo'] == '65' else 'NFe'}_{sale['chave_acesso']}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.post("/api/sales/{sale_id}/transmit")
def transmit_sale_to_sefaz(
    sale_id: int,
    payload: dict = Body(default={}),
    user: dict = Depends(require_module("sales", "pdv")),
):
    return _run_logged_sale_action(
        "TRANSMITIR_SEFAZ",
        lambda: _transmit_sale_to_sefaz_impl(sale_id, payload, user),
        sale_id=sale_id,
        user=user,
    )


def _transmit_sale_to_sefaz_impl(sale_id: int, payload: dict, user: dict):
    cert_password = str(payload.get("cert_password") or "")
    with db_session() as conn:
        sale_row = conn.execute("SELECT * FROM sales WHERE id = ?", (sale_id,)).fetchone()
        if not sale_row:
            raise HTTPException(status_code=404, detail="Cupom/Nota não encontrado.")
        if sale_row["status"] == "CANCELADA":
            raise HTTPException(status_code=409, detail="Documento cancelado não pode ser transmitido.")
        if sale_row["status"] in ("AUTORIZADA", "AUTORIZADA_HOMOLOG"):
            raise HTTPException(status_code=409, detail="Documento já autorizado pela SEFAZ; não retransmita.")
        current_cfg = conn.execute("SELECT ambiente, cnpj FROM fiscal_config WHERE id = 1").fetchone()
        if int(sale_row["ambiente"]) != int(current_cfg["ambiente"]):
            raise HTTPException(status_code=409, detail="Esta prévia pertence a outro ambiente SEFAZ. Cancele a prévia ou retorne ao ambiente original; não é possível transmiti-la no ambiente atual.")
        if only_digits(current_cfg["cnpj"]) != sale_row["chave_acesso"][6:20]:
            raise HTTPException(status_code=409, detail="O CNPJ atual difere do emitente desta prévia.")
        try:
            cfg, pwd = _resolve_cert_for_sefaz(conn, cert_password)
        except ValueError as err:
            raise HTTPException(status_code=422, detail=str(err))

    with db_session() as conn:
        sale = dict(sale_row)
        cert_password_enc = protect_cert_password(pwd) or ""
        try:
            service_status = check_sefaz_status_servico(
                cfg["cert_path"], cert_password_enc, cfg["cuf"], cfg["uf"],
                str(sale["modelo"]), int(cfg["ambiente"]),
            )
        except Exception as err:
            raise HTTPException(
                status_code=503,
                detail=f"Teste de conexão SEFAZ falhou. A venda permanece como prévia: {err}",
            )
        if service_status.get("cStat") != "107":
            raise HTTPException(
                status_code=503,
                detail=("SEFAZ indisponível no teste de conexão "
                        f"(cStat {service_status.get('cStat') or '-'}: "
                        f"{service_status.get('xMotivo') or 'sem motivo'}). "
                        "A venda permanece como prévia."),
            )
        if int(cfg["ambiente"]) == 1:
            try:
                prior = consult_nfe_status(
                    pfx_path=cfg["cert_path"], cert_password_enc=cert_password_enc,
                    uf=cfg["uf"], modelo=str(sale["modelo"]),
                    ambiente=1, chave=sale["chave_acesso"],
                )
            except Exception as err:
                raise HTTPException(status_code=503, detail=f"Não foi possível consultar a chave na SEFAZ antes da transmissão: {err}")
            if prior.get("cStat") == "100":
                if not prior.get("nProt") or "Signature" not in str(sale["xml_conteudo"]):
                    raise HTTPException(status_code=409, detail="A chave já está autorizada na SEFAZ, mas o XML assinado local não está disponível. Solicite a recuperação antes de reenviar.")
                conn.execute(
                    """UPDATE sales SET status = 'AUTORIZADA', protocolo = ?, authorization_at = ?
                       WHERE id = ?""",
                    (prior["nProt"], prior.get("dhRecbto") or datetime.now().astimezone().isoformat(timespec="seconds"), sale_id),
                )
                return {
                    "authorized": True, "cStat": "100", "xMotivo": "Documento já autorizado pela SEFAZ; registro local recuperado.",
                    "nProt": prior["nProt"], "dhRecbto": prior.get("dhRecbto") or "",
                    "endpoint": prior.get("endpoint") or "", "http_status": 200,
                    "sale": _get_sale_detail_dict(conn, sale_id),
                }
            if prior.get("cStat") != "217":
                raise HTTPException(status_code=409, detail=f"Consulta prévia da chave na SEFAZ retornou cStat {prior.get('cStat') or '-'}: {prior.get('xMotivo') or 'situação não confirmada'}. Transmissão interrompida.")
        items = [
            dict(r)
            for r in conn.execute("SELECT * FROM sale_items WHERE sale_id = ? ORDER BY n_item", (sale_id,)).fetchall()
        ]
        payments = [
            dict(r)
            for r in conn.execute("SELECT * FROM sale_payments WHERE sale_id = ?", (sale_id,)).fetchall()
        ]

        now_dt = datetime.now()
        cnpj_digits = only_digits(cfg["cnpj"]).zfill(14)[:14]
        chave = sale["chave_acesso"]
        if (len(chave) != 44 or chave[6:20] != cnpj_digits
                or chave[20:22] != str(sale["modelo"])
                or chave[22:25] != str(sale["serie"]).zfill(3)
                or chave[25:34] != str(sale["numero"]).zfill(9)):
            chave, cnf = generate_access_key(
                cfg["cuf"], cfg["cnpj"], sale["modelo"], sale["serie"], sale["numero"], dt=now_dt
            )
        else:
            cnf = chave[35:43]

        qr_url = (
            generate_nfce_qrcode_url(chave, int(cfg["ambiente"]), cfg["csc_id"], cfg["csc_token"], cfg["uf"])
            if str(sale["modelo"]) == "65"
            else ""
        )
        sale_header = {**sale, "chave_acesso": chave, "qrcode_url": qr_url}
        fresh_xml = build_nfe_xml(cfg, sale_header, items, payments, cnf, dt=now_dt)

        try:
            signed_xml = sign_nfe_xml(fresh_xml, cfg["cert_path"], cert_password_enc, chave)
            # Persist the exact signed attempt before the network call. If the
            # response is lost, a retry can recover the SEFAZ authorization.
            conn.execute(
                "UPDATE sales SET chave_acesso = ?, qrcode_url = ?, xml_conteudo = ? WHERE id = ?",
                (chave, qr_url, signed_xml, sale_id),
            )
            conn.commit()
            sefaz_res = transmit_nfe_sefaz(
                signed_xml=signed_xml,
                pfx_path=cfg["cert_path"],
                cert_password_enc=cert_password_enc,
                uf=cfg["uf"],
                modelo=str(sale["modelo"]),
                ambiente=int(cfg["ambiente"]),
                id_lote=f"{sale_id:015d}",
            )
        except Exception as err:
            raise HTTPException(status_code=502, detail=str(err))

        c_stat = sefaz_res.get("cStat") or ""
        n_prot = sefaz_res.get("nProt") or ""
        authorized = c_stat == "100"
        if authorized:
            new_status = "AUTORIZADA_HOMOLOG" if int(cfg["ambiente"]) == 2 else "AUTORIZADA"
            conn.execute(
                """
                UPDATE sales
                SET status = ?, protocolo = ?, chave_acesso = ?, qrcode_url = ?, xml_conteudo = ?, authorization_at = ?
                WHERE id = ?
                """,
                (new_status, n_prot or sale["protocolo"], chave, qr_url, signed_xml, sefaz_res.get("dhRecbto") or datetime.now().astimezone().isoformat(timespec="seconds"), sale_id),
            )
        else:
            # Save the signed XML attempt and updated key/QR for inspection
            conn.execute(
                "UPDATE sales SET chave_acesso = ?, qrcode_url = ?, xml_conteudo = ? WHERE id = ?",
                (chave, qr_url, signed_xml, sale_id),
            )
            _record_sale_error(
                stage="TRANSMITIR_SEFAZ",
                http_status=int(sefaz_res.get("http_status") or 200),
                error_code=f"cStat {c_stat or '-'}",
                message=sefaz_res.get("xMotivo") or "Documento rejeitado pela SEFAZ.",
                details=f"Endpoint: {sefaz_res.get('endpoint') or ''}",
                sale_id=sale_id,
                sale_numero=int(sale["numero"]),
                sale_modelo=str(sale["modelo"]),
                ambiente=int(cfg["ambiente"]),
                user=user,
            )

        return {
            "authorized": authorized,
            "cStat": c_stat,
            "xMotivo": sefaz_res.get("xMotivo") or "",
            "nProt": n_prot,
            "dhRecbto": sefaz_res.get("dhRecbto") or "",
            "endpoint": sefaz_res.get("endpoint") or "",
            "http_status": sefaz_res.get("http_status"),
            "sale": _get_sale_detail_dict(conn, sale_id),
        }


@app.post("/api/sales/{sale_id}/cancel")
def cancel_sale(sale_id: int, payload: CancelSaleRequest, user: dict = Depends(require_module("sales"))):
    return _run_logged_sale_action(
        "CANCELAR_VENDA",
        lambda: _cancel_sale_impl(sale_id, payload, user),
        sale_id=sale_id,
        user=user,
    )


def _cancel_sale_impl(sale_id: int, payload: CancelSaleRequest, user: dict):
    justification = payload.justificativa.strip()
    if not 15 <= len(justification) <= 255:
        raise HTTPException(status_code=422, detail="A justificativa deve ter entre 15 e 255 caracteres.")
    with db_session() as conn:
        sale = conn.execute("SELECT * FROM sales WHERE id = ?", (sale_id,)).fetchone()
        if not sale:
            raise HTTPException(status_code=404, detail="Cupom/Nota não encontrado.")
        if sale["status"] == "CANCELADA":
            raise HTTPException(status_code=409, detail="Este documento fiscal já foi cancelado.")
        if sale["status"] == "PREVISAO_EMITIDA":
            _apply_local_cancellation(conn, sale, justification, user)
            return _get_sale_detail_dict(conn, sale_id)
        if sale["status"] not in ("AUTORIZADA", "AUTORIZADA_HOMOLOG") or str(sale["modelo"]) != "65":
            raise HTTPException(status_code=409, detail="Cancelamento fiscal disponível apenas para NFC-e autorizada. NF-e modelo 55 exige rotina própria.")
        if sale["cancel_event_status"] == "PENDENTE":
            raise HTTPException(status_code=409, detail="Resultado do pedido anterior ainda indefinido. Consulte a SEFAZ antes de tentar novamente.")
        if not _cancel_availability(dict(sale))["cancel_allowed"]:
            raise HTTPException(status_code=409, detail="Prazo normal de 30 minutos para cancelamento da NFC-e expirou. Verifique o procedimento extemporâneo da SEFAZ-SP.")
        cfg, pwd = _resolve_cert_for_sefaz(conn)
        if int(cfg["ambiente"]) != int(sale["ambiente"]) or only_digits(cfg["cnpj"]) != sale["chave_acesso"][6:20]:
            raise HTTPException(status_code=422, detail="Ambiente ou emitente atual difere do cupom autorizado.")
        password_enc = protect_cert_password(pwd) or ""
        try:
            signed_event = build_signed_cancel_event(
                chave=sale["chave_acesso"], protocolo=sale["protocolo"], justificativa=justification,
                cnpj=only_digits(cfg["cnpj"]), cuf=str(cfg["cuf"]), ambiente=int(sale["ambiente"]),
                pfx_path=cfg["cert_path"], cert_password_enc=password_enc,
            )
        except (ValueError, OSError) as err:
            raise HTTPException(status_code=422, detail=str(err)) from err
        conn.execute(
            """UPDATE sales SET cancel_event_status = 'PENDENTE', cancel_event_xml = ?,
                      justificativa_cancelamento = ?,
                      cancel_response_xml = '', cancel_attempted_at = datetime('now', 'localtime')
               WHERE id = ?""", (signed_event, justification, sale_id),
        )

    try:
        result = transmit_cancel_event(
            signed_event=signed_event, pfx_path=cfg["cert_path"], cert_password_enc=password_enc,
            uf=cfg["uf"], modelo="65", ambiente=int(sale["ambiente"]),
            id_lote=f"{sale_id:015d}", chave=sale["chave_acesso"],
        )
    except Exception as err:
        raise HTTPException(
            status_code=502,
            detail=f"Não foi possível confirmar o resultado na SEFAZ. O cupom permanece autorizado no sistema e o pedido foi marcado como pendente: {err}",
        ) from err

    with db_session() as conn:
        current = conn.execute("SELECT * FROM sales WHERE id = ?", (sale_id,)).fetchone()
        if not current or current["status"] not in ("AUTORIZADA", "AUTORIZADA_HOMOLOG") or current["cancel_event_status"] != "PENDENTE":
            raise HTTPException(status_code=409, detail="O estado do cupom mudou durante o cancelamento. Verifique antes de prosseguir.")
        if result["authorized"]:
            conn.execute(
                """UPDATE sales SET cancel_event_status = 'CONFIRMADO', cancel_response_xml = ?, cancel_protocol = ?
                   WHERE id = ?""", (result["raw_response"], result["nProt"], sale_id),
            )
            _apply_local_cancellation(conn, current, justification, user)
            return _get_sale_detail_dict(conn, sale_id)
        batch_rejected = bool(result["cStat"]) and result["cStat"] not in ("105", "128")
        next_status = "REJEITADO" if (result["matched_event"] or batch_rejected) else "PENDENTE"
        conn.execute(
            "UPDATE sales SET cancel_event_status = ?, cancel_response_xml = ? WHERE id = ?",
            (next_status, result["raw_response"], sale_id),
        )
    raise HTTPException(
        status_code=409 if next_status == "REJEITADO" else 502,
        detail=f"SEFAZ não confirmou o cancelamento (cStat {result['cStat'] or '-'}: {result['xMotivo'] or 'sem motivo'}). O cupom permanece autorizado.",
    )


@app.post("/api/sales/{sale_id}/cancel/check")
def check_cancel_result(sale_id: int, user: dict = Depends(require_module("sales"))):
    return _run_logged_sale_action(
        "VERIFICAR_CANCELAMENTO",
        lambda: _check_cancel_result_impl(sale_id, user),
        sale_id=sale_id,
        user=user,
    )


def _check_cancel_result_impl(sale_id: int, user: dict):
    with db_session() as conn:
        sale = conn.execute("SELECT * FROM sales WHERE id = ?", (sale_id,)).fetchone()
        if not sale:
            raise HTTPException(status_code=404, detail="Cupom não encontrado.")
        if str(sale["modelo"]) != "65" or sale["cancel_event_status"] != "PENDENTE":
            raise HTTPException(status_code=409, detail="Não há pedido de cancelamento pendente para este cupom.")
        cfg, pwd = _resolve_cert_for_sefaz(conn)
        if int(cfg["ambiente"]) != int(sale["ambiente"]) or only_digits(cfg["cnpj"]) != sale["chave_acesso"][6:20]:
            raise HTTPException(status_code=422, detail="Ambiente ou emitente atual difere do cupom.")
        password_enc = protect_cert_password(pwd) or ""
    try:
        result = consult_nfe_status(
            pfx_path=cfg["cert_path"], cert_password_enc=password_enc, uf=cfg["uf"],
            modelo="65", ambiente=int(sale["ambiente"]), chave=sale["chave_acesso"],
        )
    except Exception as err:
        raise HTTPException(status_code=502, detail=f"Consulta SEFAZ falhou; pedido permanece pendente: {err}") from err
    with db_session() as conn:
        current = conn.execute("SELECT * FROM sales WHERE id = ?", (sale_id,)).fetchone()
        if not current or current["cancel_event_status"] != "PENDENTE":
            raise HTTPException(status_code=409, detail="Estado do cupom alterado; atualize a lista.")
        if result["cStat"] == "101":
            conn.execute(
                "UPDATE sales SET cancel_event_status = 'CONFIRMADO', cancel_response_xml = ?, cancel_protocol = ? WHERE id = ?",
                (result["raw_response"], result["cancel_protocol"], sale_id),
            )
            _apply_local_cancellation(conn, current, current["justificativa_cancelamento"], user)
            return {"confirmed": True, "cStat": result["cStat"], "sale": _get_sale_detail_dict(conn, sale_id)}
        return {"confirmed": False, "cStat": result["cStat"], "xMotivo": result["xMotivo"], "sale": _get_sale_detail_dict(conn, sale_id)}


def _apply_local_cancellation(conn, sale, justification: str, user: dict) -> None:
    sale_id = sale["id"]
    items = conn.execute("SELECT * FROM sale_items WHERE sale_id = ?", (sale_id,)).fetchall()
    for item in items:
        if item["variant_id"]:
            conn.execute(
                "UPDATE product_variants SET estoque = estoque + ? WHERE id = ?",
                (int(item["quantidade"]), item["variant_id"]),
            )
        else:
            conn.execute(
                "UPDATE products SET estoque_unico = estoque_unico + ? WHERE id = ?",
                (int(item["quantidade"]), item["product_id"]),
            )

    conn.execute(
        """
        UPDATE sales
        SET status = 'CANCELADA',
            justificativa_cancelamento = ?,
            cancelado_em = datetime('now', 'localtime')
        WHERE id = ?
        """,
        (justification, sale_id),
    )

    open_reg = conn.execute(
        "SELECT id FROM cash_registers WHERE status = 'ABERTO' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if open_reg:
        pays = conn.execute(
            "SELECT t_pag, descricao_pag, valor FROM sale_payments WHERE sale_id = ?", (sale_id,)
        ).fetchall()
        for p in pays:
            net_val = round(p["valor"] - float(sale["troco"] or 0), 2) if p["t_pag"] == "01" else p["valor"]
            conn.execute(
                """
                INSERT INTO cash_movements (
                    register_id, sale_id, user_id, user_name, movement_type,
                    payment_method, description, amount
                ) VALUES (?, ?, ?, ?, 'ESTORNO', ?, ?, ?)
                """,
                (
                    open_reg["id"], sale_id, user["id"], user["full_name"],
                    p["descricao_pag"], f"Estorno Venda #{sale['numero']:06d}", -abs(net_val),
                ),
            )


# ── Caixa & Movimentações ──────────────────────────────────────────────────────

def _summarize_register(conn, reg_row) -> dict[str, Any]:
    reg = dict(reg_row)
    movs = [
        dict(m)
        for m in conn.execute(
            "SELECT * FROM cash_movements WHERE register_id = ? ORDER BY id DESC", (reg["id"],)
        ).fetchall()
    ]
    entradas_dinheiro = round(
        sum(m["amount"] for m in movs if m["movement_type"] == "VENDA" and m["payment_method"] == "Dinheiro"), 2
    )
    entradas_pix = round(
        sum(m["amount"] for m in movs if m["movement_type"] == "VENDA" and m["payment_method"] == "PIX"), 2
    )
    entradas_credito = round(
        sum(m["amount"] for m in movs if m["movement_type"] == "VENDA" and "Crédito" in m["payment_method"]), 2
    )
    entradas_debito = round(
        sum(m["amount"] for m in movs if m["movement_type"] == "VENDA" and "Débito" in m["payment_method"]), 2
    )
    suprimentos = round(sum(m["amount"] for m in movs if m["movement_type"] == "SUPRIMENTO"), 2)
    sangrias = round(abs(sum(m["amount"] for m in movs if m["movement_type"] == "SANGRIA")), 2)
    estornos_dinheiro = round(
        abs(sum(m["amount"] for m in movs if m["movement_type"] == "ESTORNO" and m["payment_method"] == "Dinheiro")), 2
    )
    estornos_total = round(abs(sum(m["amount"] for m in movs if m["movement_type"] == "ESTORNO")), 2)

    saldo_gaveta_dinheiro = round(
        float(reg["opening_balance"]) + entradas_dinheiro + suprimentos - sangrias - estornos_dinheiro, 2
    )
    total_vendas = round(
        sum(m["amount"] for m in movs if m["movement_type"] == "VENDA") - estornos_total, 2
    )
    return {
        **reg,
        "resumo": {
            "saldo_inicial": float(reg["opening_balance"]),
            "entradas_dinheiro": entradas_dinheiro,
            "entradas_pix": entradas_pix,
            "entradas_credito": entradas_credito,
            "entradas_debito": entradas_debito,
            "suprimentos": suprimentos,
            "sangrias": sangrias,
            "estornos": estornos_total,
            "saldo_gaveta_dinheiro": saldo_gaveta_dinheiro,
            "total_vendas": total_vendas,
        },
        "movements": movs,
    }


@app.get("/api/cash/status")
def get_cash_status(_: dict = Depends(require_module("caixa", "pdv"))):
    with db_session() as conn:
        open_row = conn.execute(
            "SELECT * FROM cash_registers WHERE status = 'ABERTO' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        history_rows = conn.execute(
            "SELECT * FROM cash_registers WHERE status = 'FECHADO' ORDER BY id DESC LIMIT 15"
        ).fetchall()
        return {
            "open_register": _summarize_register(conn, open_row) if open_row else None,
            "history": [dict(h) for h in history_rows],
        }


@app.post("/api/cash/open", status_code=status.HTTP_201_CREATED)
def open_cash_register(payload: dict = Body(...), user: dict = Depends(require_module("caixa", "pdv"))):
    opening_balance = round(float(payload.get("opening_balance", 0.0)), 2)
    if opening_balance < 0:
        raise HTTPException(status_code=422, detail="Saldo inicial não pode ser negativo.")
    notes = str(payload.get("notes") or "").strip()

    with db_session() as conn:
        existing = conn.execute("SELECT id FROM cash_registers WHERE status = 'ABERTO' LIMIT 1").fetchone()
        if existing:
            raise HTTPException(status_code=409, detail="Já existe um caixa aberto. Feche-o antes de abrir outro.")

        cur = conn.execute(
            """
            INSERT INTO cash_registers (opened_by_user_id, opened_by_name, opening_balance, notes, status)
            VALUES (?, ?, ?, ?, 'ABERTO')
            """,
            (user["id"], user["full_name"], opening_balance, notes),
        )
        reg_id = cur.lastrowid
        conn.execute(
            """
            INSERT INTO cash_movements (
                register_id, user_id, user_name, movement_type, payment_method, description, amount
            ) VALUES (?, ?, ?, 'ABERTURA', 'Dinheiro', ?, ?)
            """,
            (reg_id, user["id"], user["full_name"], notes or "Abertura de caixa", opening_balance),
        )
        row = conn.execute("SELECT * FROM cash_registers WHERE id = ?", (reg_id,)).fetchone()
        return _summarize_register(conn, row)


@app.post("/api/cash/movement", status_code=status.HTTP_201_CREATED)
def add_cash_movement(payload: dict = Body(...), user: dict = Depends(require_module("caixa"))):
    mov_type = str(payload.get("movement_type") or "").upper()
    if mov_type not in ("SUPRIMENTO", "SANGRIA"):
        raise HTTPException(status_code=422, detail="Tipo de movimentação deve ser SUPRIMENTO ou SANGRIA.")
    amount = round(float(payload.get("amount") or 0.0), 2)
    if amount <= 0:
        raise HTTPException(status_code=422, detail="Valor deve ser maior que zero.")
    description = str(payload.get("description") or "").strip() or (
        "Suprimento de caixa" if mov_type == "SUPRIMENTO" else "Sangria de caixa"
    )
    signed_amount = amount if mov_type == "SUPRIMENTO" else -amount

    with db_session() as conn:
        open_row = conn.execute(
            "SELECT * FROM cash_registers WHERE status = 'ABERTO' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if not open_row:
            raise HTTPException(status_code=422, detail="Não há caixa aberto. Abra o caixa primeiro.")

        conn.execute(
            """
            INSERT INTO cash_movements (
                register_id, user_id, user_name, movement_type, payment_method, description, amount
            ) VALUES (?, ?, ?, ?, 'Dinheiro', ?, ?)
            """,
            (open_row["id"], user["id"], user["full_name"], mov_type, description, signed_amount),
        )
        return _summarize_register(conn, open_row)


@app.post("/api/cash/close")
def close_cash_register(payload: dict = Body(...), user: dict = Depends(require_module("caixa"))):
    counted = round(float(payload.get("closing_balance_counted", 0.0)), 2)
    if counted < 0:
        raise HTTPException(status_code=422, detail="Valor contado não pode ser negativo.")
    notes = str(payload.get("notes") or "").strip()

    with db_session() as conn:
        open_row = conn.execute(
            "SELECT * FROM cash_registers WHERE status = 'ABERTO' ORDER BY id DESC LIMIT 1"
        ).fetchone()
        if not open_row:
            raise HTTPException(status_code=404, detail="Não há caixa aberto para fechar.")

        summary = _summarize_register(conn, open_row)
        expected = summary["resumo"]["saldo_gaveta_dinheiro"]

        conn.execute(
            """
            UPDATE cash_registers
            SET status = 'FECHADO',
                closed_by_user_id = ?,
                closed_by_name = ?,
                closed_at = datetime('now', 'localtime'),
                closing_balance_expected = ?,
                closing_balance_counted = ?,
                closing_notes = ?
            WHERE id = ?
            """,
            (user["id"], user["full_name"], expected, counted, notes, open_row["id"]),
        )
        closed_row = conn.execute("SELECT * FROM cash_registers WHERE id = ?", (open_row["id"],)).fetchone()
        return _summarize_register(conn, closed_row)


# ── Controle de Usuários & Permissões ──────────────────────────────────────────

@app.get("/api/users")
def list_users(current_user: dict = Depends(require_module("controle"))):
    with db_session() as conn:
        if current_user["username"] == "master":
            rows = conn.execute(
                "SELECT id, username, full_name, role, active, permissions_json, created_at FROM users ORDER BY id ASC"
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, username, full_name, role, active, permissions_json, created_at FROM users WHERE username != 'master' ORDER BY id ASC"
            ).fetchall()
        users = []
        for r in rows:
            users.append({
                "id": r["id"],
                "username": r["username"],
                "full_name": r["full_name"],
                "role": r["role"],
                "active": bool(r["active"]),
                "permissions": parse_user_permissions(r["role"], r["permissions_json"], r["username"]),
                "created_at": r["created_at"],
            })
        return {"users": users, "modules": MODULE_DEFINITIONS}


@app.post("/api/users", status_code=status.HTTP_201_CREATED)
def create_user(payload: dict = Body(...), _: dict = Depends(require_module("controle"))):
    username = str(payload.get("username") or "").strip().lower()
    full_name = str(payload.get("full_name") or "").strip()
    password = str(payload.get("password") or "")
    role = str(payload.get("role") or "operador").strip().lower()
    active = bool(payload.get("active", True))
    raw_perms = payload.get("permissions") or ["pdv"]
    perms = [m for m in raw_perms if m in ALL_MODULES] or ["pdv"]

    if len(username) < 3 or " " in username:
        raise HTTPException(status_code=422, detail="Usuário deve ter ao menos 3 caracteres e sem espaços.")
    if not full_name:
        raise HTTPException(status_code=422, detail="Nome completo é obrigatório.")
    if len(password) < 4:
        raise HTTPException(status_code=422, detail="Senha deve ter ao menos 4 caracteres.")
    if username == "master" or role == "master":
        raise HTTPException(status_code=422, detail="O cadastro master é exclusivo do administrador do sistema.")

    with db_session() as conn:
        dup = conn.execute("SELECT id FROM users WHERE username = ?", (username,)).fetchone()
        if dup:
            raise HTTPException(status_code=409, detail="Já existe um usuário com este login.")
        cur = conn.execute(
            """
            INSERT INTO users (username, full_name, role, password_hash, permissions_json, active)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (username, full_name, role, hash_password(password), json.dumps(perms), 1 if active else 0),
        )
        uid = cur.lastrowid
        row = conn.execute(
            "SELECT id, username, full_name, role, active, permissions_json, created_at FROM users WHERE id = ?",
            (uid,),
        ).fetchone()
        return {
            "id": row["id"],
            "username": row["username"],
            "full_name": row["full_name"],
            "role": row["role"],
            "active": bool(row["active"]),
            "permissions": parse_user_permissions(row["role"], row["permissions_json"], row["username"]),
            "created_at": row["created_at"],
        }


@app.put("/api/users/{user_id}")
def update_user(user_id: int, payload: dict = Body(...), current_user: dict = Depends(require_module("controle"))):
    with db_session() as conn:
        existing = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Usuário não encontrado.")

        is_root_master = existing["username"] == "master"
        if is_root_master and current_user["username"] != "master":
            raise HTTPException(status_code=404, detail="Usuário não encontrado.")
        full_name = str(payload.get("full_name") or existing["full_name"]).strip()
        role = "master" if is_root_master else str(payload.get("role") or existing["role"]).strip().lower()
        if role == "master" and not is_root_master:
            raise HTTPException(status_code=422, detail="O perfil master é exclusivo do administrador do sistema.")
        active = True if is_root_master else bool(payload.get("active", bool(existing["active"])))

        if is_root_master:
            perms = list(ALL_MODULES)
        else:
            raw_perms = payload.get("permissions")
            if raw_perms is None:
                perms = parse_user_permissions(role, existing["permissions_json"], existing["username"])
            else:
                perms = [m for m in raw_perms if m in ALL_MODULES] or ["pdv"]

        new_password = str(payload.get("password") or "")
        if new_password and len(new_password) < 4:
            raise HTTPException(status_code=422, detail="Nova senha deve ter ao menos 4 caracteres.")

        pwd_hash = hash_password(new_password) if new_password else existing["password_hash"]

        conn.execute(
            """
            UPDATE users
            SET full_name = ?, role = ?, password_hash = ?, permissions_json = ?, active = ?
            WHERE id = ?
            """,
            (full_name, role, pwd_hash, json.dumps(perms), 1 if active else 0, user_id),
        )
        if not active:
            conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))

        row = conn.execute(
            "SELECT id, username, full_name, role, active, permissions_json, created_at FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        return {
            "id": row["id"],
            "username": row["username"],
            "full_name": row["full_name"],
            "role": row["role"],
            "active": bool(row["active"]),
            "permissions": parse_user_permissions(row["role"], row["permissions_json"], row["username"]),
            "created_at": row["created_at"],
        }


@app.delete("/api/users/{user_id}")
def delete_user(user_id: int, current_user: dict = Depends(require_module("controle"))):
    with db_session() as conn:
        existing = conn.execute("SELECT id, username FROM users WHERE id = ?", (user_id,)).fetchone()
        if not existing:
            raise HTTPException(status_code=404, detail="Usuário não encontrado.")
        if existing["username"] == "master" and current_user["username"] != "master":
            raise HTTPException(status_code=404, detail="Usuário não encontrado.")
        if existing["username"] == "master" or existing["id"] == current_user["id"]:
            raise HTTPException(status_code=422, detail="Não é permitido excluir o usuário Master ou a si mesmo.")
        conn.execute("DELETE FROM sessions WHERE user_id = ?", (user_id,))
        conn.execute("UPDATE users SET active = 0 WHERE id = ?", (user_id,))
        return {"ok": True, "message": "Usuário desativado e sessões encerradas."}
