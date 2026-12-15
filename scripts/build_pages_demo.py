"""Build the isolated browser-only GitHub Pages demo from seeded sample data."""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
sys.path.insert(0, str(ROOT))


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["LOJA_DB_PATH"] = str(Path(tmp) / "demo.db")
        os.environ["MODAFISCAL_MASTER_PASSWORD"] = "DemoOnlyBuildPassword123"
        from app.database import init_db
        from app.seed import seed_database
        from app import main as api

        init_db()
        seed_database()
        products = api.list_products(search="", only_active=False, _=None)
        sales = api.list_sales(modelo="", status_filter="", today_only=False, start_date="", end_date="", _=None)
        seed = {
            "catalogs": api.get_fiscal_catalogs(None),
            "config": api.get_fiscal_config({"permissions": ["settings"]}),
            "fields": api.get_fiscal_fields_config(None)["fields"],
            "products": products,
            "sales": [api.get_sale(sale["id"], None) for sale in sales],
            "cash": api.get_cash_status(None),
            "users": api.list_users({"username": "master"})["users"],
            "modules": api.MODULE_DEFINITIONS,
            "dashboard": api.get_dashboard(start_date="", end_date="", _=None),
        }

    DOCS.mkdir(exist_ok=True)
    shutil.copytree(ROOT / "static", DOCS / "static", dirs_exist_ok=True)
    (DOCS / "demo-seed.json").write_text(json.dumps(seed, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (DOCS / ".nojekyll").touch()
    index = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    index = index.replace('href="/static/', 'href="./static/').replace('src="/static/', 'src="./static/')
    index = index.replace('  <link rel="manifest" href="static/manifest.json" />\n', '')
    index = index.replace('<div id="app"></div>', '<div id="demo-banner" style="background:#fef3c7;color:#78350f;padding:9px 16px;text-align:center;font:600 13px system-ui;">DEMONSTRAÇÃO ONLINE — dados salvos somente neste navegador; sem emissão fiscal real. Login: master / Demo@2026</div>\n  <div id="app"></div>')
    index = index.replace('<script type="module"', '<script>window.__MODAFISCAL_DEMO__ = true;</script>\n  <script type="module"')
    (DOCS / "index.html").write_text(index, encoding="utf-8")


if __name__ == "__main__":
    main()
