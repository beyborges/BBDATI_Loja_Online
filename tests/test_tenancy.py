"""Integration checks for isolated stores without touching the real license monitor."""

import json
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path


class TenantIntegrationTests(unittest.TestCase):
    def test_activation_isolation_and_expiry(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "license.json"
            state.write_text(json.dumps({
                "alpha": {"company": "Alpha Ltda", "active": True, "activated": False},
                "beta": {"company": "Beta Ltda", "active": True, "activated": False},
            }), encoding="utf-8")
            helper = root / "license_helper.py"
            helper.write_text("""
import json, os, sys
from pathlib import Path
p = Path(os.environ['TEST_LICENSE_STATE'])
data = json.loads(p.read_text(encoding='utf-8'))
request = json.load(sys.stdin)
row = data.get(request['slug'])
if not row:
    print(json.dumps({'found': False}))
elif request['action'] == 'status':
    print(json.dumps({'found': True, 'company': row['company'], 'active': row['active'],
        'activated': row['activated'], 'license_status': 'ativa' if row['active'] else 'vencida',
        'expires_at': '2026-12-31'}))
elif request['action'] == 'activate':
    ok = row['active'] and not row['activated'] and request['code'] == 'TEST-ACTIVATION-CODE-2026'
    if ok:
        row['activated'] = True
        p.write_text(json.dumps(data), encoding='utf-8')
    print(json.dumps({'ok': ok, 'company': row['company']}))
else:
    row['activated'] = False
    p.write_text(json.dumps(data), encoding='utf-8')
    print(json.dumps({'ok': True}))
""", encoding="utf-8")
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]
            env = {**os.environ, "LOJA_MULTI_TENANT": "1", "LOJA_TENANT_ROOT": str(root / "tenants"),
                   "MODAFISCAL_LICENSE_HELPER": str(helper), "MODAFISCAL_PHP_BIN": sys.executable,
                   "TEST_LICENSE_STATE": str(state)}
            process = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
                                       cwd=str(Path(__file__).resolve().parent.parent), env=env,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            base = f"http://127.0.0.1:{port}"

            def request(method, path, body=None, headers=None):
                data = json.dumps(body).encode() if body is not None else None
                req = urllib.request.Request(base + path, data=data, method=method, headers={"Content-Type": "application/json", **(headers or {})})
                try:
                    with urllib.request.urlopen(req, timeout=5) as response:
                        raw = response.read()
                        return response.status, json.loads(raw) if response.headers.get_content_type() == "application/json" else raw.decode(), response.headers
                except urllib.error.HTTPError as err:
                    raw = err.read()
                    return err.code, json.loads(raw) if err.headers.get_content_type() == "application/json" else raw.decode(), err.headers

            try:
                for _ in range(50):
                    try:
                        status, _, _ = request("GET", "/alpha/api/activation/status")
                        if status == 200:
                            break
                    except (OSError, TimeoutError):
                        time.sleep(0.1)
                else:
                    self.fail("Multi tenant server did not start")
                status, page, _ = request("GET", "/alpha/")
                self.assertEqual(status, 200)
                self.assertIn("Ativar Loja Online", page)
                status, _, _ = request("GET", "/alpha/api/auth/me")
                self.assertEqual(status, 403)
                for slug in ("alpha", "beta"):
                    status, result, _ = request("POST", f"/{slug}/api/activation/activate",
                                                {"code": "TEST-ACTIVATION-CODE-2026", "password": "TenantPassword@2026"})
                    self.assertEqual((status, result.get("ok")), (200, True))
                status, page_html, _ = request("GET", "/alpha/")
                self.assertEqual(status, 200)
                self.assertIn('href="manifest.webmanifest"', page_html)
                status, manifest, headers = request("GET", "/alpha/manifest.webmanifest")
                self.assertEqual(status, 200)
                self.assertEqual(json.loads(manifest)["name"], "Alpha Ltda")
                self.assertEqual(json.loads(manifest)["start_url"], "./")
                self.assertEqual(headers.get_content_type(), "application/manifest+json")
                for slug, company in (("alpha", "Alpha Ltda"), ("beta", "Beta Ltda")):
                    other_slug = "beta" if slug == "alpha" else "alpha"
                    status, install_page, _ = request("GET", f"/{slug}/instalar/")
                    self.assertEqual(status, 200)
                    self.assertIn(company, install_page)
                    self.assertIn(f'href="/{slug}/manifest.webmanifest"', install_page)
                    self.assertIn(f'data-app-path="/{slug}/"', install_page)
                    self.assertNotIn(f'data-app-path="/{other_slug}/"', install_page)
                status, _, _ = request("GET", "/alpha/static/js/api.js")
                self.assertEqual(status, 200)
                status, alpha_login, login_headers = request("POST", "/alpha/api/auth/login", {"username": "master", "password": "TenantPassword@2026"})
                self.assertEqual(status, 200)
                self.assertIn("modafiscal_token_alpha=", login_headers.get("Set-Cookie", ""))
                status, alpha_user, _ = request("GET", "/alpha/api/auth/me", headers={
                    "Cookie": f"modafiscal_token=stale; modafiscal_token_alpha={alpha_login['token']}"})
                self.assertEqual((status, alpha_user.get("username")), (200, "master"))
                status, _, _ = request("GET", "/beta/api/auth/me", headers={"Authorization": "Bearer " + alpha_login["token"]})
                self.assertEqual(status, 401)
                self.assertTrue((root / "tenants" / "alpha" / "lojafiscal.db").exists())
                self.assertTrue((root / "tenants" / "beta" / "lojafiscal.db").exists())
                conn = sqlite3.connect(root / "tenants" / "alpha" / "lojafiscal.db")
                try:
                    self.assertEqual(conn.execute("SELECT COUNT(*) FROM products").fetchone()[0], 0)
                    self.assertEqual(conn.execute("SELECT cnpj FROM fiscal_config WHERE id=1").fetchone()[0], "")
                finally:
                    conn.close()
                data = json.loads(state.read_text(encoding="utf-8"))
                data["alpha"]["active"] = False
                state.write_text(json.dumps(data), encoding="utf-8")
                status, _, _ = request("GET", "/alpha/api/auth/me", headers={"Authorization": "Bearer " + alpha_login["token"]})
                self.assertEqual(status, 403)
            finally:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
