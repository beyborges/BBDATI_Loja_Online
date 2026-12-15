"""End-to-end tests against live Uvicorn server for ModaFiscal ERP."""

from __future__ import annotations

import json
from datetime import date
import io
import os
import sqlite3
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

from app.fiscal import calculate_mod11_dv, generate_valid_ean13, ibs_cbs_applies, validate_gtin


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class ModaFiscalTests(unittest.TestCase):
    def test_12_consult_recovers_authorization_protocol(self):
        from unittest.mock import patch
        from app import sefaz_client

        chave = "1" * 44
        response = (
            "<Envelope><retConsSitNFe><tpAmb>1</tpAmb><chNFe>" + chave + "</chNFe>"
            "<cStat>100</cStat><xMotivo>Autorizado o uso da NF-e</xMotivo>"
            "<protNFe><infProt><chNFe>" + chave + "</chNFe>"
            "<nProt>13526000000000001</nProt><dhRecbto>2026-12-15T09:00:00-03:00</dhRecbto>"
            "</infProt></protNFe></retConsSitNFe></Envelope>"
        )
        with patch.object(sefaz_client, "_post_event_soap", return_value={"body": response}):
            result = sefaz_client.consult_nfe_status(
                pfx_path="unused", cert_password_enc="unused", uf="SP",
                modelo="65", ambiente=1, chave=chave,
            )
        self.assertEqual(result["cStat"], "100")
        self.assertEqual(result["nProt"], "13526000000000001")
        self.assertEqual(result["dhRecbto"], "2026-12-15T09:00:00-03:00")

    def test_01b_environment_numbering_isolated(self):
        headers = self._login_master()
        status, original = self._req("GET", "/api/fiscal/config", headers=headers)
        self.assertEqual(status, 200)
        first_environment = int(original["ambiente"])
        other_environment = 1 if first_environment == 2 else 2
        first_number = int(original["prox_num_nfce"])
        try:
            status, other = self._req(
                "PUT", "/api/fiscal/config",
                {**original, "ambiente": other_environment}, headers,
            )
            self.assertEqual(status, 200, other)
            self.assertEqual(int(other["ambiente"]), other_environment)
            self.assertNotEqual(other["csc_token"], original["csc_token"])
            status, returned = self._req(
                "PUT", "/api/fiscal/config",
                {**other, "ambiente": first_environment}, headers,
            )
            self.assertEqual(status, 200, returned)
            self.assertEqual(int(returned["prox_num_nfce"]), first_number)
            self.assertEqual(returned["csc_token"], original["csc_token"])
        finally:
            self._req("PUT", "/api/fiscal/config", original, headers)

    def test_simples_ibs_cbs_transition(self):
        self.assertFalse(ibs_cbs_applies(1, date(2026, 12, 31)))
        self.assertTrue(ibs_cbs_applies(1, date(2027, 1, 1)))
        self.assertTrue(ibs_cbs_applies(3, date(2026, 12, 31)))

    @classmethod
    def setUpClass(cls):
        cls.tmp_dir = tempfile.TemporaryDirectory()
        cls.db_path = Path(cls.tmp_dir.name) / "test_lojafiscal.db"
        cls.port = _free_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}"

        env = os.environ.copy()
        env["LOJA_DB_PATH"] = str(cls.db_path)
        env["MODAFISCAL_MASTER_PASSWORD"] = "TestMasterPassword@0102"

        cls.proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(cls.port)],
            cwd=str(Path(__file__).resolve().parent.parent),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        # Wait until server accepts connections
        deadline = time.time() + 15
        while time.time() < deadline:
            try:
                with urllib.request.urlopen(f"{cls.base_url}/", timeout=1) as resp:
                    if resp.status == 200:
                        break
            except Exception:
                time.sleep(0.2)
        else:
            cls.proc.kill()
            raise RuntimeError("Uvicorn server failed to start in time")

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        try:
            cls.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            cls.proc.kill()
        cls.tmp_dir.cleanup()

    def _req(self, method: str, path: str, body: dict | None = None, headers: dict | None = None) -> tuple[int, dict | str]:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        req_headers = {"Content-Type": "application/json", **(headers or {})}
        req = urllib.request.Request(f"{self.base_url}{path}", data=data, headers=req_headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                raw = resp.read().decode("utf-8")
                ctype = resp.headers.get("Content-Type", "")
                return resp.status, (json.loads(raw) if "application/json" in ctype else raw)
        except urllib.error.HTTPError as e:
            raw = e.read().decode("utf-8")
            try:
                return e.code, json.loads(raw)
            except Exception:
                return e.code, raw

    def _login_master(self) -> dict[str, str]:
        status, body = self._req("POST", "/api/auth/login", {"username": "master", "password": "TestMasterPassword@0102"})
        self.assertEqual(status, 200)
        return {"Authorization": f"Bearer {body['token']}"}

    def test_01_auth_master_and_protection(self):
        status, _ = self._req("GET", "/api/dashboard")
        self.assertEqual(status, 401)

        legacy_status, _ = self._req("POST", "/api/auth/login", {"username": "master", "password": "Master@0102"})
        self.assertEqual(legacy_status, 401)

        status_bad, _ = self._req("POST", "/api/auth/login", {"username": "master", "password": "WrongPassword"})
        self.assertEqual(status_bad, 401)

        headers = self._login_master()
        status_me, me = self._req("GET", "/api/auth/me", headers=headers)
        self.assertEqual(status_me, 200)
        self.assertEqual(me["username"], "master")
        self.assertEqual(me["role"], "master")

    def test_02_gtin_and_mod11(self):
        ean = generate_valid_ean13(777)
        ok, _ = validate_gtin(ean)
        self.assertTrue(ok)
        bad_ean = ean[:-1] + str((int(ean[-1]) + 1) % 10)
        ok_bad, _ = validate_gtin(bad_ean)
        self.assertFalse(ok_bad)

        prefix43 = "3526124512378900015565001000000001112345678"
        dv = calculate_mod11_dv(prefix43)
        self.assertEqual(len(dv), 1)
        self.assertTrue(dv.isdigit())

    def test_03_sefaz_product_validation_blocks_rejections(self):
        headers = self._login_master()
        _, config = self._req("GET", "/api/fiscal/config", headers=headers)
        status_config, _ = self._req("PUT", "/api/fiscal/config", {
            **config, "cst_pis_padrao": "07", "cst_cofins_padrao": "07",
            "cst_ipi_padrao": "53", "c_enq_ipi_padrao": "999",
        }, headers=headers)
        self.assertEqual(status_config, 200)

        bad_product = {
            "codigo_interno": "ERR-001",
            "descricao": "Roupa",
            "categoria": "Camisetas",
            "ncm": "6109",
            "u_com": "UN",
            "u_trib": "UN",
            "sem_gtin": False,
            "gtin": "7898900001019",
            "preco_venda": 50.0,
            "usa_grade": True,
            "origem": 0,
            "cest": "",
            "csosn": "500",
            "cst_icms": "60",
            "cfop_interno": "5405",
            "cfop_interestadual": "6404",
            "cst_pis": "04",
            "cst_cofins": "04",
            "cst_ibs_cbs": "000",
            "c_class_trib": "000001",
            "variants": [{"sku_variacao": "ERR-P", "tamanho": "P", "cor": "Preto", "estoque": 5}],
        }
        st_val, body = self._req("POST", "/api/products/validate", bad_product, headers=headers)
        self.assertEqual(st_val, 200)
        self.assertFalse(body["valid"])
        fields = {e["campo"] for e in body["errors"]}
        self.assertIn("ncm", fields)
        self.assertIn("gtin", fields)
        self.assertIn("cest", fields)
        self.assertIn("cst_pis", fields)

        good_product = {
            "codigo_interno": "TST-VEST-99",
            "descricao": "Vestido Longo Seda Mista Estampado",
            "categoria": "Vestidos (Tecido Plano Cap. 62)",
            "composicao": "70% Viscose, 30% Seda",
            "ncm": "62044300",
            "u_com": "UN",
            "u_trib": "UN",
            "sem_gtin": False,
            "gtin": generate_valid_ean13(999),
            "preco_custo": 120.0,
            "preco_venda": 320.0,
            "usa_grade": True,
            "origem": 0,
            "cest": "2805900",
            "csosn": "500",
            "cst_icms": "60",
            "cfop_interno": "5405",
            "cfop_interestadual": "6404",
            "cst_pis": "07",
            "aliq_pis": 0.0,
            "cst_cofins": "07",
            "aliq_cofins": 0.0,
            "cst_ibs_cbs": "000",
            "c_class_trib": "000001",
            "aliq_ibs_uf": 0.10,
            "aliq_ibs_mun": 0.00,
            "aliq_cbs": 0.90,
            "variants": [
                {"sku_variacao": "TST-VEST-99-P-AZ", "tamanho": "P", "cor": "Azul", "estoque": 10, "estoque_minimo": 2},
                {"sku_variacao": "TST-VEST-99-M-AZ", "tamanho": "M", "cor": "Azul", "estoque": 6, "estoque_minimo": 2},
            ],
        }
        st_create, created = self._req("POST", "/api/products", good_product, headers=headers)
        self.assertEqual(st_create, 201)
        self.assertTrue(created["validacao_sefaz"]["valid"])
        self.assertEqual(created["estoque_total"], 16)

        # Accounting fiscal fields configuration: mark CEST required
        st_fget, fget = self._req("GET", "/api/fiscal/fields-config", headers=headers)
        self.assertEqual(st_fget, 200)
        self.assertGreaterEqual(len(fget["fields"]), 10)

        updated_fields = [
            {
                "key": f["key"],
                "visible": True if f["key"] == "cest" else f["visible"],
                "required": True if f["key"] == "cest" else f["required"],
            }
            for f in fget["fields"]
        ]
        st_fput, fput = self._req("PUT", "/api/fiscal/fields-config", {"fields": updated_fields}, headers=headers)
        self.assertEqual(st_fput, 200)
        cest_cfg = [f for f in fput["fields"] if f["key"] == "cest"][0]
        self.assertTrue(cest_cfg["visible"])
        self.assertTrue(cest_cfg["required"])

        # Product without ST but missing CEST now fails accounting requirement
        no_cest_prod = {**good_product, "codigo_interno": "TST-NO-CEST", "csosn": "102", "cest": ""}
        _, val_no_cest = self._req("POST", "/api/products/validate", no_cest_prod, headers=headers)
        self.assertFalse(val_no_cest["valid"])
        self.assertIn("cest", {e["campo"] for e in val_no_cest["errors"]})

    def test_04_pdv_emit_nfce_xml_and_cancel_restores_stock(self):
        headers = self._login_master()
        _, prods = self._req("GET", "/api/products?search=TST-VEST-99", headers=headers)
        self.assertEqual(len(prods), 1)
        prod = prods[0]
        var_p = prod["variants"][0]
        initial_stock = var_p["estoque"]

        st_inter, _ = self._req(
            "POST",
            "/api/sales/preview",
            {
                "modelo": "65",
                "dest_uf": "RJ",
                "items": [{"product_id": prod["id"], "variant_id": var_p["id"], "quantidade": 1}],
            },
            headers=headers,
        )
        self.assertEqual(st_inter, 422)

        st_emit, sale = self._req(
            "POST",
            "/api/sales/emit",
            {
                "modelo": "65",
                "dest_uf": "SP",
                "dest_nome": "CLIENTE TESTE SP",
                "dest_doc": "39053344705",
                "desconto_global": 20.0,
                "items": [{"product_id": prod["id"], "variant_id": var_p["id"], "quantidade": 2}],
                "payments": [{"t_pag": "17", "valor": 620.0}],
            },
            headers=headers,
        )
        self.assertEqual(st_emit, 201)
        self.assertEqual(sale["total"], 620.0)
        self.assertEqual(len(sale["chave_acesso"]), 44)
        self.assertEqual(sale["chave_acesso"][-1], calculate_mod11_dv(sale["chave_acesso"][:-1]))
        self.assertEqual(sale["total_ibs"] > 0, ibs_cbs_applies(1))
        self.assertEqual(sale["total_cbs"] > 0, ibs_cbs_applies(1))

        st_xml, xml_text = self._req("GET", f"/api/sales/{sale['id']}/xml", headers=headers)
        self.assertEqual(st_xml, 200)
        root = ET.fromstring(xml_text)
        self.assertEqual("IBSCBSTot" in xml_text, ibs_cbs_applies(1))
        self.assertNotIn("<IPI>", xml_text)
        self.assertIn("<PISNT><CST>07</CST></PISNT>", xml_text)
        self.assertIn("<COFINSNT><CST>07</CST></COFINSNT>", xml_text)
        self.assertIn("qrCode", xml_text)
        self.assertTrue(root.tag.endswith("NFe"))

        with sqlite3.connect(self.db_path) as conn:
            conn.execute("UPDATE fiscal_config SET ambiente = 1 WHERE id = 1")
        try:
            st_cross_env, cross_env = self._req("POST", f"/api/sales/{sale['id']}/transmit", {}, headers=headers)
            self.assertEqual(st_cross_env, 409)
            self.assertIn("outro ambiente", cross_env["detail"])
        finally:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute("UPDATE fiscal_config SET ambiente = 2 WHERE id = 1")

        from app.xml_builder import build_nfe_xml
        nfe_xml = build_nfe_xml(
            sale["emitente"], {**sale, "modelo": "55"},
            sale["items"], sale["payments"], sale["chave_acesso"][35:43],
        )
        self.assertIn("<IPINT><CST>53</CST></IPINT>", nfe_xml)

        # Verify PDF generation for NFC-e 65 and seeded NF-e 55
        for target_id in (sale["id"], 3):
            req_pdf = urllib.request.Request(
                f"{self.base_url}/api/sales/{target_id}/pdf",
                headers=headers,
                method="GET",
            )
            with urllib.request.urlopen(req_pdf, timeout=10) as pdf_resp:
                self.assertEqual(pdf_resp.status, 200)
                self.assertEqual(pdf_resp.headers.get("Content-Type"), "application/pdf")
                pdf_bytes = pdf_resp.read()
                self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
                self.assertGreater(len(pdf_bytes), 1000)

        _, after_emit = self._req("GET", f"/api/products/{prod['id']}", headers=headers)
        self.assertEqual(after_emit["variants"][0]["estoque"], initial_stock - 2)

        st_today, today_list = self._req("GET", "/api/sales?today_only=true", headers=headers)
        self.assertEqual(st_today, 200)
        matching_today = [s for s in today_list if s["id"] == sale["id"]]
        self.assertEqual(len(matching_today), 1)
        self.assertEqual(matching_today[0]["forma_pagamento"], "PIX")

        sale_date = sale["created_at"][:10]
        st_period, period_list = self._req(
            "GET", f"/api/sales?start_date={sale_date}&end_date={sale_date}", headers=headers,
        )
        self.assertEqual(st_period, 200)
        self.assertIn(sale["id"], [item["id"] for item in period_list])
        st_other, other_list = self._req(
            "GET", "/api/sales?start_date=2020-01-01&end_date=2020-01-01", headers=headers,
        )
        self.assertEqual(st_other, 200)
        self.assertNotIn(sale["id"], [item["id"] for item in other_list])
        st_invalid, _ = self._req(
            "GET", "/api/sales?start_date=2026-12-15&end_date=2026-12-14", headers=headers,
        )
        self.assertEqual(st_invalid, 422)

        st_cancel, canceled = self._req(
            "POST",
            f"/api/sales/{sale['id']}/cancel",
            {"justificativa": "Erro de digitacao no teste automatizado"},
            headers=headers,
        )
        self.assertEqual(st_cancel, 200)
        self.assertEqual(canceled["status"], "CANCELADA")

        _, after_cancel = self._req("GET", f"/api/products/{prod['id']}", headers=headers)
        self.assertEqual(after_cancel["variants"][0]["estoque"], initial_stock)

    def test_05_cash_register_and_user_permissions(self):
        headers = self._login_master()

        # 1. Verify seeded open cash register & add suprimento / sangria
        st_cash, cash = self._req("GET", "/api/cash/status", headers=headers)
        self.assertEqual(st_cash, 200)
        self.assertIsNotNone(cash["open_register"])
        initial_drawer = cash["open_register"]["resumo"]["saldo_gaveta_dinheiro"]

        st_sup, after_sup = self._req(
            "POST",
            "/api/cash/movement",
            {"movement_type": "SUPRIMENTO", "amount": 50.0, "description": "Troco extra"},
            headers=headers,
        )
        self.assertEqual(st_sup, 201)
        self.assertAlmostEqual(after_sup["resumo"]["saldo_gaveta_dinheiro"], initial_drawer + 50.0, places=2)

        st_san, after_san = self._req(
            "POST",
            "/api/cash/movement",
            {"movement_type": "SANGRIA", "amount": 20.0, "description": "Pagamento motoboy"},
            headers=headers,
        )
        self.assertEqual(st_san, 201)
        self.assertAlmostEqual(after_san["resumo"]["saldo_gaveta_dinheiro"], initial_drawer + 30.0, places=2)

        # Close and reopen register
        st_cls, closed = self._req(
            "POST",
            "/api/cash/close",
            {"closing_balance_counted": initial_drawer + 30.0, "notes": "Fechamento teste"},
            headers=headers,
        )
        self.assertEqual(st_cls, 200)
        self.assertEqual(closed["status"], "FECHADO")
        self.assertEqual(closed["closing_notes"], "Fechamento teste")

        with sqlite3.connect(self.db_path) as conn:
            before = conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0]
            next_number = conn.execute("SELECT prox_num_nfce FROM fiscal_config WHERE id=1").fetchone()[0]
        st_blocked, blocked = self._req(
            "POST", "/api/sales/emit",
            {"modelo": "65", "dest_uf": "SP", "items": [{"product_id": 1, "quantidade": 1}],
             "payments": [{"t_pag": "17", "valor": 10000.0}]},
            headers=headers,
        )
        self.assertEqual(st_blocked, 409)
        self.assertIn("Abra o caixa", blocked["detail"])
        with sqlite3.connect(self.db_path) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0], before)
            self.assertEqual(conn.execute("SELECT prox_num_nfce FROM fiscal_config WHERE id=1").fetchone()[0], next_number)

        st_reopen, reopened = self._req(
            "POST",
            "/api/cash/open",
            {"opening_balance": 150.0, "notes": "Novo turno"},
            headers=headers,
        )
        self.assertEqual(st_reopen, 201)
        self.assertEqual(reopened["resumo"]["saldo_gaveta_dinheiro"], 150.0)
        self.assertEqual(reopened["notes"], "Novo turno")
        st_close_again, closed_again = self._req(
            "POST", "/api/cash/close",
            {"closing_balance_counted": 150.0, "notes": "Fechamento do novo turno"}, headers=headers,
        )
        self.assertEqual(st_close_again, 200)
        self.assertEqual(closed_again["notes"], "Novo turno")
        self.assertEqual(closed_again["closing_notes"], "Fechamento do novo turno")
        st_status, status_body = self._req("GET", "/api/cash/status", headers=headers)
        self.assertEqual(st_status, 200)
        self.assertEqual(status_body["history"][0]["notes"], "Novo turno")
        self._req("POST", "/api/cash/open", {"opening_balance": 150.0}, headers=headers)

        # 2. User control & module permissions
        st_ucreate, created_u = self._req(
            "POST",
            "/api/users",
            {
                "username": "caixa1",
                "full_name": "Operador Caixa 1",
                "role": "operador",
                "password": "Senha@123",
                "permissions": ["pdv", "caixa"],
            },
            headers=headers,
        )
        self.assertEqual(st_ucreate, 201)
        self.assertEqual(created_u["permissions"], ["pdv", "caixa"])

        # Log in as caixa1
        st_ulogin, ulogin = self._req("POST", "/api/auth/login", {"username": "caixa1", "password": "Senha@123"})
        self.assertEqual(st_ulogin, 200)
        op_headers = {"Authorization": f"Bearer {ulogin['token']}"}

        # Allowed: caixa & pdv products list
        st_op_cash, _ = self._req("GET", "/api/cash/status", headers=op_headers)
        self.assertEqual(st_op_cash, 200)
        st_op_prod, _ = self._req("GET", "/api/products", headers=op_headers)
        self.assertEqual(st_op_prod, 200)
        st_op_cfg, op_cfg = self._req("GET", "/api/fiscal/config", headers=op_headers)
        self.assertEqual(st_op_cfg, 200)
        self.assertNotIn("csc_token", op_cfg)

        # Forbidden: dashboard & controle & settings
        st_op_dash, _ = self._req("GET", "/api/dashboard", headers=op_headers)
        self.assertEqual(st_op_dash, 403)
        st_op_ctrl, _ = self._req("GET", "/api/users", headers=op_headers)
        self.assertEqual(st_op_ctrl, 403)

        # Update permissions from master
        st_updt, updated_u = self._req(
            "PUT",
            f"/api/users/{created_u['id']}",
            {"permissions": ["pdv", "caixa", "dashboard"]},
            headers=headers,
        )
        self.assertEqual(st_updt, 200)
        self.assertIn("dashboard", updated_u["permissions"])
        st_op_dash2, _ = self._req("GET", "/api/dashboard", headers=op_headers)
        self.assertEqual(st_op_dash2, 200)

        # A delegated user-control permission never exposes or modifies the root master.
        _, master_list = self._req("GET", "/api/users", headers=headers)
        root_master = next(u for u in master_list["users"] if u["username"] == "master")
        st_control, _ = self._req(
            "PUT", f"/api/users/{created_u['id']}",
            {"permissions": ["pdv", "caixa", "dashboard", "controle"]}, headers=headers,
        )
        self.assertEqual(st_control, 200)
        st_visible, delegated = self._req("GET", "/api/users", headers=op_headers)
        self.assertEqual(st_visible, 200)
        self.assertNotIn("master", {u["username"] for u in delegated["users"]})
        self.assertIn("caixa1", {u["username"] for u in delegated["users"]})
        st_root_edit, _ = self._req("PUT", f"/api/users/{root_master['id']}", {"full_name": "Alterado"}, headers=op_headers)
        self.assertEqual(st_root_edit, 404)
        st_root_delete, _ = self._req("DELETE", f"/api/users/{root_master['id']}", headers=op_headers)
        self.assertEqual(st_root_delete, 404)
        st_create_master, _ = self._req(
            "POST", "/api/users",
            {"username": "outro_master", "full_name": "Outro Master", "role": "master", "password": "Senha@123"},
            headers=op_headers,
        )
        self.assertEqual(st_create_master, 422)
        st_promote, _ = self._req("PUT", f"/api/users/{created_u['id']}", {"role": "master"}, headers=op_headers)
        self.assertEqual(st_promote, 422)
        _, master_list_after = self._req("GET", "/api/users", headers=headers)
        self.assertIn("master", {u["username"] for u in master_list_after["users"]})
        st_own_edit, _ = self._req("PUT", f"/api/users/{root_master['id']}", {"full_name": root_master["full_name"]}, headers=headers)
        self.assertEqual(st_own_edit, 200)

    def test_06_digital_certificate_a1_upload_validate_remove(self):
        import base64

        headers = self._login_master()
        pfx_path = Path(self.tmp_dir.name) / "teste_a1.pfx"
        ps_gen = """
$ErrorActionPreference = 'Stop'
$rsa = [System.Security.Cryptography.RSA]::Create(2048)
$req = [System.Security.Cryptography.X509Certificates.CertificateRequest]::new('CN=ATELIER PAULISTA TESTE A1', $rsa, [System.Security.Cryptography.HashAlgorithmName]::SHA256, [System.Security.Cryptography.RSASignaturePadding]::Pkcs1)
$cert = $req.CreateSelfSigned([DateTimeOffset]::Now.AddDays(-1), [DateTimeOffset]::Now.AddYears(1))
[System.IO.File]::WriteAllBytes($env:MODAFISCAL_TEST_PFX, $cert.Export([System.Security.Cryptography.X509Certificates.X509ContentType]::Pfx, 'Cert@2026'))
"""
        proc = subprocess.run(["powershell", "-NoProfile", "-Command", ps_gen], env={**os.environ, "MODAFISCAL_TEST_PFX": str(pfx_path)}, capture_output=True, text=True, timeout=20)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        b64 = base64.b64encode(pfx_path.read_bytes()).decode("ascii")

        # Wrong password rejected
        st_bad, _ = self._req(
            "POST",
            "/api/fiscal/certificate",
            {"filename": "teste_a1.pfx", "content_base64": b64, "password": "SenhaErrada"},
            headers=headers,
        )
        self.assertEqual(st_bad, 422)

        # Valid password accepted
        st_ok, cfg_with_cert = self._req(
            "POST",
            "/api/fiscal/certificate",
            {"filename": "teste_a1.pfx", "content_base64": b64, "password": "Cert@2026"},
            headers=headers,
        )
        self.assertEqual(st_ok, 200)
        self.assertTrue(cfg_with_cert["has_certificate"])
        self.assertEqual(cfg_with_cert["cert_filename"], "teste_a1.pfx")
        self.assertIn("ATELIER PAULISTA TESTE A1", cfg_with_cert["cert_subject"])
        self.assertNotIn("cert_password_enc", cfg_with_cert)

        # Remove certificate
        st_del, cfg_removed = self._req("DELETE", "/api/fiscal/certificate", headers=headers)
        self.assertEqual(st_del, 200)
        self.assertFalse(cfg_removed["has_certificate"])
        self.assertEqual(cfg_removed["cert_filename"], "")

    def test_07_sale_guards_prevent_invalid_stock_payment_and_fiscal_status(self):
        headers = self._login_master()
        _, products = self._req("GET", "/api/products?search=TST-VEST-99", headers=headers)
        product = products[0]
        variant = product["variants"][0]
        item = {"product_id": product["id"], "variant_id": variant["id"], "quantidade": 1}
        base = {"modelo": "65", "dest_uf": "SP", "items": [item], "payments": [{"t_pag": "17", "valor": 320.0}]}

        st_fraction, _ = self._req("POST", "/api/sales/preview", {**base, "items": [{**item, "quantidade": 1.5}]}, headers)
        self.assertEqual(st_fraction, 422)

        requested = variant["estoque"] // 2 + 1
        st_duplicate, _ = self._req("POST", "/api/sales/preview", {**base, "items": [{**item, "quantidade": requested}] * 2}, headers)
        self.assertEqual(st_duplicate, 422)

        st_pix, _ = self._req("POST", "/api/sales/emit", {**base, "payments": [{"t_pag": "17", "valor": 500.0}]}, headers)
        self.assertEqual(st_pix, 422)

        st_authorized, _ = self._req("POST", "/api/sales/emit", {**base, "emitir_como": "AUTORIZADA_HOMOLOG"}, headers)
        self.assertEqual(st_authorized, 422)

        st_config, config = self._req("GET", "/api/fiscal/config", headers=headers)
        self.assertEqual(st_config, 200)
        st_update, _ = self._req("PUT", "/api/fiscal/config", {**config, "ambiente": 1}, headers)
        self.assertEqual(st_update, 200)
        try:
            st_production, _ = self._req("POST", "/api/sales/emit", base, headers)
            self.assertEqual(st_production, 422)
            from app.cert_manager import protect_cert_password
            from app.database import reset_tenant_db_path, set_tenant_db_path

            cert_file = Path(self.tmp_dir.name) / "production-preview-test.pfx"
            cert_file.write_bytes(b"certificate-presence-check-only")
            token = set_tenant_db_path(self.db_path)
            try:
                encrypted_password = protect_cert_password("TestCertificatePassword")
            finally:
                reset_tenant_db_path(token)
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    """UPDATE fiscal_config SET production_numbering_confirmed = 1,
                       csc_id = '000001', csc_token = '1234567890ABCDEF1234567890ABCDEF',
                       cert_path = ?, cert_password_enc = ?, cert_subject = ? WHERE id = 1""",
                    (str(cert_file), encrypted_password, f"CN=TESTE {config['cnpj']}"),
                )
            st_prod_sale, prod_sale = self._req("POST", "/api/sales/emit", base, headers)
            self.assertEqual(st_prod_sale, 201, prod_sale)
            self.assertEqual(prod_sale["ambiente"], 1)
            st_cancel, _ = self._req(
                "POST", f"/api/sales/{prod_sale['id']}/cancel",
                {"justificativa": "Cancelamento da prévia em teste automatizado"}, headers,
            )
            self.assertEqual(st_cancel, 200)
        finally:
            with sqlite3.connect(self.db_path) as conn:
                conn.execute(
                    "UPDATE fiscal_config SET cert_path = '', cert_password_enc = '', cert_subject = '' WHERE id = 1"
                )
            self._req("PUT", "/api/fiscal/config", {**config, "ambiente": 2}, headers)

    def test_07b_homolog_qrcode_dpapi_and_xmldsig_signature(self):
        import base64
        import hashlib
        from datetime import datetime, timedelta, timezone
        from cryptography import x509
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding, rsa
        from cryptography.hazmat.primitives.serialization.pkcs12 import serialize_key_and_certificates
        from lxml import etree
        from app.cert_manager import protect_cert_password, unprotect_cert_password
        from app.fiscal import generate_nfce_qrcode_url
        from app.sefaz_client import sign_nfe_xml, _linux_sign_xml

        headers = self._login_master()

        # Verify SP homolog vs production QR code URLs
        qr_hom = generate_nfce_qrcode_url("35261241413138000108650010000000051123456789", 2, "000001", "ABC-123", "SP")
        self.assertTrue(qr_hom.startswith("https://www.homologacao.nfce.fazenda.sp.gov.br/qrcode?p="))
        qr_prod = generate_nfce_qrcode_url("35261241413138000108650010000000051123456789", 1, "000001", "ABC-123", "SP")
        self.assertTrue(qr_prod.startswith("https://www.nfce.fazenda.sp.gov.br/qrcode?p="))

        # Verify DPAPI round-trip on Windows
        if os.name == "nt":
            enc = protect_cert_password("Cert@2026")
            self.assertTrue(enc.startswith("dpapi:"))
            self.assertEqual(unprotect_cert_password(enc), "Cert@2026")

        # Verify XMLDSig signing with a generated test certificate on both platforms.
        pfx_path = Path(self.tmp_dir.name) / "sign_test.pfx"
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "SIGN TEST A1")])
        now = datetime.now(timezone.utc)
        cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
                .public_key(key.public_key()).serial_number(x509.random_serial_number())
                .not_valid_before(now - timedelta(days=1)).not_valid_after(now + timedelta(days=365))
                .sign(key, hashes.SHA256()))
        pfx_path.write_bytes(serialize_key_and_certificates(b"sign-test", key, cert, None, serialization.BestAvailableEncryption(b"Cert@2026")))

        _, sales = self._req("GET", "/api/sales?modelo=65", headers=headers)
        homolog_sales = [s for s in sales if s.get("ambiente") == 2]
        self.assertTrue(homolog_sales, "Expected at least one homologation NFC-e sale")
        sale_id = homolog_sales[0]["id"]
        _, sale = self._req("GET", f"/api/sales/{sale_id}", headers=headers)
        _, raw_xml = self._req("GET", f"/api/sales/{sale_id}/xml", headers=headers)
        self.assertIn("https://www.homologacao.nfce.fazenda.sp.gov.br/consulta", raw_xml)

        signed = sign_nfe_xml(raw_xml, str(pfx_path), protect_cert_password("Cert@2026"), sale["chave_acesso"])
        self.assertIn("<Signature ", signed)
        self.assertIn("<DigestValue>", signed)
        self.assertIn("<SignatureValue>", signed)
        ET.fromstring(signed)
        portable = _linux_sign_xml(raw_xml, str(pfx_path), protect_cert_password("Cert@2026"), sale["chave_acesso"])
        root = etree.fromstring(portable.encode("utf-8"))
        ns = {"ds": "http://www.w3.org/2000/09/xmldsig#"}
        info = root.find("ds:Signature/ds:SignedInfo", ns)
        self.assertIsNotNone(info)
        signed_value = root.findtext("ds:Signature/ds:SignatureValue", namespaces=ns)
        detached_info = etree.fromstring(etree.tostring(info))
        key.public_key().verify(base64.b64decode(signed_value), etree.tostring(detached_info, method="c14n"), padding.PKCS1v15(), hashes.SHA1())
        inf = root.xpath("//*[local-name()='infNFe']")[0]
        detached_inf = etree.fromstring(etree.tostring(inf))
        digest = base64.b64encode(hashlib.sha1(etree.tostring(detached_inf, method="c14n")).digest()).decode("ascii")
        self.assertEqual(root.findtext("ds:Signature/ds:SignedInfo/ds:Reference/ds:DigestValue", namespaces=ns), digest)
        if os.name == "nt":
            windows_root = etree.fromstring(signed.encode("utf-8"))
            self.assertEqual(
                windows_root.findtext("ds:Signature/ds:SignedInfo/ds:Reference/ds:DigestValue", namespaces=ns), digest,
            )

    def test_07c_cancel_event_signature_and_sefaz_response(self):
        import base64
        import hashlib
        from unittest.mock import patch
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import padding
        from lxml import etree
        from app.cert_manager import protect_cert_password
        from app.sefaz_client import build_signed_cancel_event, transmit_cancel_event

        pfx_path = Path(self.tmp_dir.name) / "sign_test.pfx"
        if not pfx_path.exists():
            from datetime import datetime, timedelta, timezone
            from cryptography import x509
            from cryptography.hazmat.primitives import serialization
            from cryptography.hazmat.primitives.asymmetric import rsa
            from cryptography.hazmat.primitives.serialization.pkcs12 import serialize_key_and_certificates
            key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "CANCEL TEST A1")])
            now = datetime.now(timezone.utc)
            cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
                    .serial_number(x509.random_serial_number()).not_valid_before(now - timedelta(days=1))
                    .not_valid_after(now + timedelta(days=365)).sign(key, hashes.SHA256()))
            pfx_path.write_bytes(serialize_key_and_certificates(b"cancel-test", key, cert, None, serialization.BestAvailableEncryption(b"Cert@2026")))
        chave = "35261241413138000108650010000000051123456789"
        event_17 = build_signed_cancel_event(
            chave=chave, protocolo="13526008669452549", justificativa="Erro de emissão comprovado no teste",
            cnpj="41413138000108", cuf="35", ambiente=1, pfx_path=str(pfx_path),
            cert_password_enc=protect_cert_password("Cert@2026"),
        )
        self.assertIn("<nProt>13526008669452549</nProt>", event_17)
        self.assertNotIn("<nfe:", event_17)
        self.assertNotIn("<ds:", event_17)
        event = build_signed_cancel_event(
            chave=chave, protocolo="135260000123456", justificativa="Erro de emissão comprovado no teste",
            cnpj="41413138000108", cuf="35", ambiente=2, pfx_path=str(pfx_path),
            cert_password_enc=protect_cert_password("Cert@2026"),
        )
        root = etree.fromstring(event.encode())
        inf = root.xpath("//*[local-name()='infEvento']")[0]
        self.assertEqual(inf.get("Id"), f"ID110111{chave}01")
        self.assertEqual(inf.xpath("string(./*[local-name()='detEvento']/*[local-name()='xJust'])"), "Erro de emissão comprovado no teste")
        ns = {"ds": "http://www.w3.org/2000/09/xmldsig#"}
        info = root.find("ds:Signature/ds:SignedInfo", ns)
        digest = base64.b64encode(hashlib.sha1(etree.tostring(etree.fromstring(etree.tostring(inf)), method="c14n")).digest()).decode()
        self.assertEqual(root.findtext("ds:Signature/ds:SignedInfo/ds:Reference/ds:DigestValue", namespaces=ns), digest)
        cert_der = base64.b64decode(root.findtext("ds:Signature/ds:KeyInfo/ds:X509Data/ds:X509Certificate", namespaces=ns))
        from cryptography import x509
        cert = x509.load_der_x509_certificate(cert_der)
        cert.public_key().verify(
            base64.b64decode(root.findtext("ds:Signature/ds:SignatureValue", namespaces=ns)),
            etree.tostring(etree.fromstring(etree.tostring(info)), method="c14n"), padding.PKCS1v15(), hashes.SHA1(),
        )
        response = f"<Envelope><retEnvEvento><cStat>128</cStat><retEvento><infEvento><tpAmb>2</tpAmb><chNFe>{chave}</chNFe><tpEvento>110111</tpEvento><cStat>135</cStat><xMotivo>Evento registrado e vinculado</xMotivo><nProt>135260000987654</nProt></infEvento></retEvento></retEnvEvento></Envelope>"
        with patch("app.sefaz_client._post_event_soap", return_value={"status_code": 200, "body": response}) as post:
            result = transmit_cancel_event(
                signed_event=event, pfx_path=str(pfx_path), cert_password_enc="test",
                uf="SP", modelo="65", ambiente=2, id_lote="000000000000001", chave=chave,
            )
        self.assertTrue(result["authorized"])
        self.assertEqual(result["cStat"], "135")
        self.assertIn("NFeRecepcaoEvento4.asmx", post.call_args.args[0])
        self.assertIn("<envEvento", post.call_args.args[1])
        self.assertNotIn("<nfe:", post.call_args.args[1])
        self.assertNotIn("<ws:", post.call_args.args[1])
        soap_xml = post.call_args.args[1]
        evento_start = soap_xml.index("<evento ")
        evento_end = soap_xml.index("</evento>") + len("</evento>")
        detached_evento = etree.fromstring(soap_xml[evento_start:evento_end].encode())
        soap_info = detached_evento.xpath("./*[local-name()='Signature']/*[local-name()='SignedInfo']")[0]
        soap_signature = detached_evento.xpath("./*[local-name()='Signature']/*[local-name()='SignatureValue']")[0].text
        cert.public_key().verify(base64.b64decode(soap_signature), etree.tostring(etree.fromstring(etree.tostring(soap_info)), method="c14n"), padding.PKCS1v15(), hashes.SHA1())
        soap_inf = detached_evento.xpath("./*[local-name()='infEvento']")[0]
        soap_digest = base64.b64encode(hashlib.sha1(etree.tostring(etree.fromstring(etree.tostring(soap_inf)), method="c14n")).digest()).decode()
        self.assertEqual(soap_digest, digest)

    def test_08_local_master_reset_revokes_existing_sessions(self):
        old_headers = self._login_master()
        env = {**os.environ, "LOJA_DB_PATH": str(self.db_path), "MODAFISCAL_MASTER_PASSWORD": "AnotherStrongMasterPassword@2026"}
        proc = subprocess.run([sys.executable, "-m", "app.reset_master"], cwd=str(Path(__file__).resolve().parent.parent), env=env, capture_output=True, text=True, timeout=10)
        self.assertEqual(proc.returncode, 0, msg=proc.stderr)
        st_old, _ = self._req("GET", "/api/auth/me", headers=old_headers)
        self.assertEqual(st_old, 401)
        st_login, _ = self._req("POST", "/api/auth/login", {"username": "master", "password": "AnotherStrongMasterPassword@2026"})
        self.assertEqual(st_login, 200)

    def test_09_installable_mobile_app_assets(self):
        with urllib.request.urlopen(f"{self.base_url}/static/manifest.json", timeout=10) as response:
            self.assertEqual(response.status, 200)
            manifest = json.load(response)
        self.assertEqual(manifest["display"], "standalone")
        self.assertEqual(manifest["start_url"], "../")
        self.assertEqual({icon["sizes"] for icon in manifest["icons"]}, {"192x192", "512x512"})
        for icon in manifest["icons"]:
            with urllib.request.urlopen(f"{self.base_url}/static/{icon['src']}", timeout=10) as response:
                self.assertEqual(response.status, 200)
                self.assertTrue(response.read().startswith(b"\x89PNG\r\n\x1a\n"))
        with urllib.request.urlopen(f"{self.base_url}/sw.js", timeout=10) as response:
            self.assertEqual(response.status, 200)
            self.assertIn("no-store", response.headers.get("Cache-Control", ""))

    def test_10_dashboard_period_and_reports(self):
        status, login = self._req("POST", "/api/auth/login", {"username": "master", "password": "AnotherStrongMasterPassword@2026"})
        self.assertEqual(status, 200)
        headers = {"Authorization": f"Bearer {login['token']}"}
        status_dash, dashboard = self._req("GET", "/api/dashboard", headers=headers)
        self.assertEqual(status_dash, 200)
        self.assertTrue(dashboard["periodo"]["inicio"].endswith("-01"))
        status_empty, empty = self._req("GET", "/api/dashboard?start_date=2099-01-01&end_date=2099-01-31", headers=headers)
        self.assertEqual(status_empty, 200)
        self.assertEqual(empty["kpis"]["qtd_vendas"], 0)
        self.assertEqual(empty["kpis"]["faturamento_total"], 0)
        self.assertEqual(empty["graficos"]["vendas_por_dia"], [])
        status_reports, report = self._req("GET", "/api/reports", headers=headers)
        self.assertEqual(status_reports, 200)
        self.assertIn("vendas", report)
        self.assertIn("caixa", report)
        self.assertAlmostEqual(report["vendas"]["resumo"]["total"], dashboard["kpis"]["faturamento_total"], places=2)
        status_invalid, _ = self._req("GET", "/api/reports?start_date=2026-12-31&end_date=2026-12-01", headers=headers)
        self.assertEqual(status_invalid, 422)
        status_unauth, _ = self._req("GET", "/api/reports")
        self.assertEqual(status_unauth, 401)

    def test_11_accounting_export_filters_and_permissions(self):
        status, login = self._req("POST", "/api/auth/login", {"username": "master", "password": "AnotherStrongMasterPassword@2026"})
        self.assertEqual(status, 200)
        headers = {"Authorization": f"Bearer {login['token']}"}
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute("SELECT id FROM sales WHERE status != 'CANCELADA' ORDER BY id LIMIT 1").fetchone()
            self.assertIsNotNone(row)
            conn.execute("UPDATE sales SET status = 'AUTORIZADA_HOMOLOG', protocolo = 'TESTE123', xml_conteudo = '<NFe><Signature>teste</Signature></NFe>', created_at = datetime('now', 'localtime') WHERE id = ?", (row[0],))
        conn.close()
        status_list, accounting = self._req("GET", "/api/accounting", headers=headers)
        self.assertEqual(status_list, 200)
        self.assertGreaterEqual(accounting["resumo"]["autorizados_homologacao"], 1)
        self.assertTrue(any(s["id"] == row[0] for s in accounting["documentos"]))
        empty_status, empty = self._req("GET", "/api/accounting?start_date=2099-01-01&end_date=2099-01-31", headers=headers)
        self.assertEqual(empty_status, 200)
        self.assertEqual(empty["resumo"]["total_documentos"], 0)
        request = urllib.request.Request(f"{self.base_url}/api/accounting/export", headers=headers)
        with urllib.request.urlopen(request, timeout=10) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers["Content-Type"], "application/zip")
            archive = zipfile.ZipFile(io.BytesIO(response.read()))
        names = archive.namelist()
        self.assertIn("vendas.csv", names)
        self.assertIn("itens.csv", names)
        self.assertIn("pagamentos.csv", names)
        self.assertIn("caixa_movimentacoes.csv", names)
        self.assertIn("LEIA-ME.txt", names)
        self.assertTrue(any(name.startswith("xml_homologacao/") for name in names))
        self.assertFalse(any(name.endswith(".pfx") or name.endswith(".p12") for name in names))
        self.assertTrue(archive.read("vendas.csv").startswith(b"\xef\xbb\xbf"))
        invalid_status, _ = self._req("GET", "/api/accounting?start_date=2026-12-31&end_date=2026-12-01", headers=headers)
        self.assertEqual(invalid_status, 422)
        unauth_status, _ = self._req("GET", "/api/accounting")
        self.assertEqual(unauth_status, 401)
        operator_status, operator = self._req("POST", "/api/auth/login", {"username": "caixa1", "password": "Senha@123"})
        self.assertEqual(operator_status, 200)
        forbidden_status, _ = self._req("GET", "/api/accounting", headers={"Authorization": f"Bearer {operator['token']}"})
        self.assertEqual(forbidden_status, 403)

    def test_12_cancel_authorized_only_after_sefaz_confirmation(self):
        from datetime import datetime, timedelta
        from unittest.mock import patch
        from fastapi import HTTPException
        from app import database, main
        from app.seed import seed_database
        from app.schemas import CancelSaleRequest

        db_path = Path(self.tmp_dir.name) / "cancel_flow.db"
        user = {"id": 1, "full_name": "Master do Sistema"}
        payload = CancelSaleRequest(justificativa="Erro de emissão no teste de cancelamento")
        issued = datetime.now().astimezone().isoformat(timespec="seconds")
        with patch.object(database, "DB_PATH", db_path):
            database.init_db()
            with patch.dict(os.environ, {"MODAFISCAL_MASTER_PASSWORD": "TestOnlyCancelPassword@2026"}):
                seed_database()
            with database.db_session() as conn:
                ids = [row[0] for row in conn.execute("SELECT id FROM sales WHERE modelo = '65' ORDER BY id LIMIT 2").fetchall()]
                self.assertEqual(len(ids), 2)
                cfg = dict(conn.execute("SELECT * FROM fiscal_config WHERE id = 1").fetchone())
                cfg["cert_path"] = "test-only.pfx"
                for sale_id in ids:
                    conn.execute(
                        "UPDATE sales SET status = 'AUTORIZADA_HOMOLOG', protocolo = '135260000123456', xml_conteudo = ?, authorization_at = ? WHERE id = ?",
                        (f"<NFe><dhEmi>{issued}</dhEmi></NFe>", issued, sale_id),
                    )
            accepted = {"authorized": True, "matched_event": True, "cStat": "135", "xMotivo": "Evento registrado", "nProt": "135260000987654", "raw_response": "<retEvento/>", "endpoint": "teste"}
            rejected = {"authorized": False, "matched_event": True, "cStat": "501", "xMotivo": "Prazo expirado", "nProt": "", "raw_response": "<retEvento/>", "endpoint": "teste"}
            with patch.object(main, "_resolve_cert_for_sefaz", return_value=(cfg, "test-password")), \
                 patch.object(main, "protect_cert_password", return_value="test-protected"), \
                 patch.object(main, "build_signed_cancel_event", return_value="<evento/>"):
                with database.db_session() as conn:
                    conn.execute("UPDATE sales SET authorization_at = ? WHERE id = ?", ((datetime.now().astimezone() - timedelta(hours=1)).isoformat(timespec="seconds"), ids[0]))
                with patch.object(main, "transmit_cancel_event") as post:
                    with self.assertRaises(HTTPException) as expired_error:
                        main.cancel_sale(ids[0], payload, user)
                    self.assertEqual(expired_error.exception.status_code, 409)
                    post.assert_not_called()
                with database.db_session() as conn:
                    conn.execute("UPDATE sales SET authorization_at = ? WHERE id = ?", (issued, ids[0]))
                with patch.object(main, "transmit_cancel_event", return_value=accepted):
                    canceled = main.cancel_sale(ids[0], payload, user)
                self.assertEqual(canceled["status"], "CANCELADA")
                self.assertEqual(canceled["cancel_event_status"], "CONFIRMADO")
                self.assertEqual(canceled["cancel_protocol"], "135260000987654")
                with database.db_session() as conn:
                    self.assertGreater(conn.execute("SELECT COUNT(*) FROM cash_movements WHERE sale_id = ? AND movement_type = 'ESTORNO'", (ids[0],)).fetchone()[0], 0)
                with patch.object(main, "transmit_cancel_event", return_value=rejected):
                    with self.assertRaises(HTTPException) as rejected_error:
                        main.cancel_sale(ids[1], payload, user)
                self.assertEqual(rejected_error.exception.status_code, 409)
                with database.db_session() as conn:
                    row = conn.execute("SELECT status, cancel_event_status FROM sales WHERE id = ?", (ids[1],)).fetchone()
                    self.assertEqual((row["status"], row["cancel_event_status"]), ("AUTORIZADA_HOMOLOG", "REJEITADO"))
                    self.assertEqual(conn.execute("SELECT COUNT(*) FROM cash_movements WHERE sale_id = ? AND movement_type = 'ESTORNO'", (ids[1],)).fetchone()[0], 0)
                batch_404 = {"authorized": False, "matched_event": False, "cStat": "404", "xMotivo": "Uso de prefixo de namespace não permitido", "nProt": "", "raw_response": "<retEnvEvento/>", "endpoint": "teste"}
                with patch.object(main, "transmit_cancel_event", return_value=batch_404):
                    with self.assertRaises(HTTPException) as batch_error:
                        main.cancel_sale(ids[1], payload, user)
                self.assertEqual(batch_error.exception.status_code, 409)
                with database.db_session() as conn:
                    row = conn.execute("SELECT status, cancel_event_status FROM sales WHERE id = ?", (ids[1],)).fetchone()
                    self.assertEqual((row["status"], row["cancel_event_status"]), ("AUTORIZADA_HOMOLOG", "REJEITADO"))
                with patch.object(main, "transmit_cancel_event", side_effect=OSError("timeout")):
                    with self.assertRaises(HTTPException) as uncertain_error:
                        main.cancel_sale(ids[1], payload, user)
                self.assertEqual(uncertain_error.exception.status_code, 502)
                with database.db_session() as conn:
                    row = conn.execute("SELECT status, cancel_event_status FROM sales WHERE id = ?", (ids[1],)).fetchone()
                    self.assertEqual((row["status"], row["cancel_event_status"]), ("AUTORIZADA_HOMOLOG", "PENDENTE"))
                with patch.object(main, "consult_nfe_status", return_value={"cStat": "101", "xMotivo": "Cancelamento homologado", "cancel_protocol": "135260000987654", "raw_response": "<retConsSitNFe/>"}):
                    reconciled = main.check_cancel_result(ids[1], user)
                self.assertTrue(reconciled["confirmed"])
                self.assertEqual(reconciled["sale"]["status"], "CANCELADA")
            expired = {"status": "AUTORIZADA_HOMOLOG", "modelo": "65", "xml_conteudo": f"<NFe><dhEmi>{(datetime.now().astimezone() - timedelta(hours=1)).isoformat(timespec='seconds')}</dhEmi></NFe>", "authorization_at": "", "created_at": issued, "cancel_event_status": ""}
            self.assertFalse(main._cancel_availability(expired)["cancel_allowed"])

    def test_13_sale_error_logs_period_and_resolve(self):
        status, login = self._req("POST", "/api/auth/login", {"username": "master", "password": "AnotherStrongMasterPassword@2026"})
        self.assertEqual(status, 200)
        headers = {"Authorization": f"Bearer {login['token']}"}
        _, products = self._req("GET", "/api/products", headers=headers)
        product = products[0]
        variant = product["variants"][0]
        bad_sale = {
            "modelo": "65",
            "dest_uf": "SP",
            "dest_doc": "123",
            "items": [{"product_id": product["id"], "variant_id": variant["id"], "quantidade": 1}],
            "payments": [{"t_pag": "17", "valor": 100.0}],
        }
        st_err, _ = self._req("POST", "/api/sales/emit", bad_sale, headers)
        self.assertEqual(st_err, 422)

        today = date.today().isoformat()
        st_logs, logs = self._req("GET", f"/api/fiscal/error-logs?start_date={today}&end_date={today}&status=pending", headers=headers)
        self.assertEqual(st_logs, 200)
        self.assertGreaterEqual(logs["pending_count"], 1)
        matching = [row for row in logs["items"] if row["stage"] == "EMITIR_VENDA" and "11 ou 14 dígitos" in row["message"]]
        self.assertTrue(matching, logs["items"])
        log_id = matching[0]["id"]

        st_res, resolved = self._req("POST", f"/api/fiscal/error-logs/{log_id}/resolve", {"resolved": True}, headers)
        self.assertEqual(st_res, 200)
        self.assertEqual(resolved["resolved"], 1)
        self.assertTrue(resolved["resolved_by"])
        self.assertTrue(resolved["resolved_at"])

        st_done, done_logs = self._req("GET", f"/api/fiscal/error-logs?start_date={today}&end_date={today}&status=resolved", headers=headers)
        self.assertEqual(st_done, 200)
        self.assertTrue(any(row["id"] == log_id for row in done_logs["items"]))

        st_bulk, bulk_res = self._req("POST", f"/api/fiscal/error-logs/resolve-pending?start_date={today}&end_date={today}", {}, headers)
        self.assertEqual(st_bulk, 200)
        self.assertIn("resolved_count", bulk_res)
        st_after, after_logs = self._req("GET", f"/api/fiscal/error-logs?start_date={today}&end_date={today}&status=pending", headers=headers)
        self.assertEqual(st_after, 200)
        self.assertEqual(after_logs["pending_count"], 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
