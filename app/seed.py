"""Initial seed data for Master user, SP Fiscal Config, Clothing Catalog & Sample Sales."""

from __future__ import annotations

from datetime import datetime, timedelta
import json
import os
import secrets

from app.auth import ALL_MODULES, hash_password, verify_password
from app.database import db_session
from app.fiscal import (
    calculate_item_taxes,
    generate_access_key,
    generate_nfce_qrcode_url,
    generate_valid_ean13,
)
from app.xml_builder import build_nfe_xml


def seed_database() -> None:
    """Populate initial Master user, fiscal configuration, clothing catalog, and sample sales if empty."""
    with db_session() as conn:
        # 1. Master user (only seeded when missing; never overwrites an existing master password on restart)
        existing_master = conn.execute(
            "SELECT id, permissions_json, password_hash FROM users WHERE username = ?", ("master",)
        ).fetchone()
        all_perms_json = json.dumps(ALL_MODULES)
        if not existing_master:
            configured_password = os.environ.get("MODAFISCAL_MASTER_PASSWORD")
            password = configured_password or secrets.token_urlsafe(24)
            if len(password) < 12:
                raise ValueError("MODAFISCAL_MASTER_PASSWORD deve ter pelo menos 12 caracteres.")
            conn.execute(
                """
                INSERT INTO users (username, full_name, role, password_hash, permissions_json, active)
                VALUES (?, ?, ?, ?, ?, 1)
                """,
                ("master", "Master do Sistema", "master", hash_password(password), all_perms_json),
            )
            if not configured_password:
                print(f"[ModaFiscal] Senha inicial do usuário master: {password}")
        if existing_master and not existing_master["permissions_json"]:
            conn.execute(
                "UPDATE users SET permissions_json = ? WHERE id = ?",
                (all_perms_json, existing_master["id"]),
            )

        # 2. Fiscal config
        existing_cfg = conn.execute("SELECT id FROM fiscal_config WHERE id = 1").fetchone()
        if not existing_cfg:
            conn.execute(
                """
                INSERT INTO fiscal_config (
                    id, razao_social, nome_fantasia, cnpj, ie, im, crt,
                    uf, cuf, municipio, cmun, logradouro, numero, complemento,
                    bairro, cep, telefone, ambiente, serie_nfce, prox_num_nfce,
                    serie_nfe, prox_num_nfe, csc_id, csc_token,
                    aliq_ibs_uf_padrao, aliq_ibs_mun_padrao, aliq_cbs_padrao
                ) VALUES (
                    1, 'ATELIER PAULISTA MODA E VESTUARIO LTDA', 'Atelier Paulista Store',
                    '45123789000155', '112345678910', '9876543', 1,
                    'SP', '35', 'São Paulo', '3550308', 'Rua Oscar Freire', '845', 'Loja 02',
                    'Jardins', '01426001', '(11) 3062-8840', 2, 1, 1,
                    1, 1, '000001', 'MODA-FISCAL-SP-2026-CSC',
                    0.10, 0.00, 0.90
                )
                """
            )

        # 3. Sample clothing products with grade variations
        product_count = conn.execute("SELECT COUNT(*) AS cnt FROM products").fetchone()["cnt"]
        if product_count == 0:
            sample_products = [
                {
                    "codigo_interno": "CAM-MAL-001",
                    "descricao": "Camiseta Masculina Gola Careca Malha Fio 30.1 100% Algodão",
                    "categoria": "Camisetas (Malha Cap. 61)",
                    "marca": "Atelier Basic",
                    "composicao": "100% Algodão Penteado",
                    "ncm": "61091000",
                    "u_com": "UN",
                    "u_trib": "UN",
                    "sem_gtin": 0,
                    "gtin": generate_valid_ean13(101),
                    "preco_custo": 34.90,
                    "preco_venda": 89.90,
                    "usa_grade": 1,
                    "origem": 0,
                    "cest": "",
                    "csosn": "102",
                    "cst_icms": "00",
                    "aliq_icms": 18.0,
                    "cfop_interno": "5102",
                    "cfop_interestadual": "6102",
                    "cst_pis": "49",
                    "aliq_pis": 0.0,
                    "cst_cofins": "49",
                    "aliq_cofins": 0.0,
                    "cst_ibs_cbs": "000",
                    "c_class_trib": "000001",
                    "aliq_ibs_uf": 0.10,
                    "aliq_ibs_mun": 0.00,
                    "aliq_cbs": 0.90,
                    "aliq_aprox_tributos": 26.40,
                    "variants": [
                        ("CAM-MAL-001-P-PT", "P", "Preto", 14, 4),
                        ("CAM-MAL-001-M-PT", "M", "Preto", 22, 5),
                        ("CAM-MAL-001-G-PT", "G", "Preto", 18, 5),
                        ("CAM-MAL-001-M-BR", "M", "Branco Off", 16, 5),
                        ("CAM-MAL-001-G-BR", "G", "Branco Off", 3, 5),
                    ],
                },
                {
                    "codigo_interno": "CAL-JEA-002",
                    "descricao": "Calça Jeans Feminina Slim Cintura Alta Sarja 98% Algodão 2% Elastano",
                    "categoria": "Calças Jeans (Tecido Plano Cap. 62)",
                    "marca": "Paulista Denim",
                    "composicao": "98% Algodão, 2% Elastano",
                    "ncm": "62046200",
                    "u_com": "UN",
                    "u_trib": "UN",
                    "sem_gtin": 0,
                    "gtin": generate_valid_ean13(102),
                    "preco_custo": 79.00,
                    "preco_venda": 219.90,
                    "usa_grade": 1,
                    "origem": 0,
                    "cest": "",
                    "csosn": "102",
                    "cst_icms": "00",
                    "aliq_icms": 18.0,
                    "cfop_interno": "5102",
                    "cfop_interestadual": "6102",
                    "cst_pis": "49",
                    "aliq_pis": 0.0,
                    "cst_cofins": "49",
                    "aliq_cofins": 0.0,
                    "cst_ibs_cbs": "000",
                    "c_class_trib": "000001",
                    "aliq_ibs_uf": 0.10,
                    "aliq_ibs_mun": 0.00,
                    "aliq_cbs": 0.90,
                    "aliq_aprox_tributos": 28.10,
                    "variants": [
                        ("CAL-JEA-002-36-AZ", "36", "Azul Índigo", 8, 3),
                        ("CAL-JEA-002-38-AZ", "38", "Azul Índigo", 15, 4),
                        ("CAL-JEA-002-40-AZ", "40", "Azul Índigo", 12, 4),
                        ("CAL-JEA-002-42-PT", "42", "Preto Stone", 2, 3),
                    ],
                },
                {
                    "codigo_interno": "VES-LIN-003",
                    "descricao": "Vestido Midi Evasê Tecido Plano Linho Misto Viscose",
                    "categoria": "Vestidos (Tecido Plano Cap. 62)",
                    "marca": "Atelier Collection",
                    "composicao": "55% Linho, 45% Viscose",
                    "ncm": "62044200",
                    "u_com": "UN",
                    "u_trib": "UN",
                    "sem_gtin": 0,
                    "gtin": generate_valid_ean13(103),
                    "preco_custo": 115.00,
                    "preco_venda": 299.90,
                    "usa_grade": 1,
                    "origem": 0,
                    "cest": "",
                    "csosn": "102",
                    "cst_icms": "00",
                    "aliq_icms": 18.0,
                    "cfop_interno": "5102",
                    "cfop_interestadual": "6102",
                    "cst_pis": "49",
                    "aliq_pis": 0.0,
                    "cst_cofins": "49",
                    "aliq_cofins": 0.0,
                    "cst_ibs_cbs": "000",
                    "c_class_trib": "000001",
                    "aliq_ibs_uf": 0.10,
                    "aliq_ibs_mun": 0.00,
                    "aliq_cbs": 0.90,
                    "aliq_aprox_tributos": 27.50,
                    "variants": [
                        ("VES-LIN-003-P-BG", "P", "Bege Areia", 6, 3),
                        ("VES-LIN-003-M-BG", "M", "Bege Areia", 11, 3),
                        ("VES-LIN-003-G-TR", "G", "Terracota", 7, 3),
                    ],
                },
                {
                    "codigo_interno": "MOL-CAP-004",
                    "descricao": "Moletom Canguru Unissex Felpado Malha Algodão Poliéster",
                    "categoria": "Moletons & Suéteres (Malha Cap. 61)",
                    "marca": "Urban SP",
                    "composicao": "75% Algodão, 25% Poliéster",
                    "ncm": "61102000",
                    "u_com": "UN",
                    "u_trib": "UN",
                    "sem_gtin": 0,
                    "gtin": generate_valid_ean13(104),
                    "preco_custo": 88.00,
                    "preco_venda": 229.00,
                    "usa_grade": 1,
                    "origem": 5,
                    "cest": "2805900",
                    "csosn": "500",
                    "cst_icms": "60",
                    "aliq_icms": 18.0,
                    "cfop_interno": "5405",
                    "cfop_interestadual": "6404",
                    "cst_pis": "49",
                    "aliq_pis": 0.0,
                    "cst_cofins": "49",
                    "aliq_cofins": 0.0,
                    "cst_ibs_cbs": "000",
                    "c_class_trib": "000001",
                    "aliq_ibs_uf": 0.10,
                    "aliq_ibs_mun": 0.00,
                    "aliq_cbs": 0.90,
                    "aliq_aprox_tributos": 29.30,
                    "variants": [
                        ("MOL-CAP-004-P-CZ", "P", "Cinza Mescla", 9, 3),
                        ("MOL-CAP-004-M-CZ", "M", "Cinza Mescla", 14, 4),
                        ("MOL-CAP-004-G-PT", "G", "Preto", 10, 4),
                    ],
                },
                {
                    "codigo_interno": "CMS-SOC-005",
                    "descricao": "Camisa Social Masculina Manga Longa Tricoline 100% Algodão",
                    "categoria": "Camisas Sociais (Tecido Plano Cap. 62)",
                    "marca": "Atelier Alfaiataria",
                    "composicao": "100% Algodão Egípcio",
                    "ncm": "62052000",
                    "u_com": "UN",
                    "u_trib": "UN",
                    "sem_gtin": 0,
                    "gtin": generate_valid_ean13(105),
                    "preco_custo": 92.00,
                    "preco_venda": 249.90,
                    "usa_grade": 1,
                    "origem": 0,
                    "cest": "",
                    "csosn": "102",
                    "cst_icms": "00",
                    "aliq_icms": 18.0,
                    "cfop_interno": "5102",
                    "cfop_interestadual": "6102",
                    "cst_pis": "49",
                    "aliq_pis": 0.0,
                    "cst_cofins": "49",
                    "aliq_cofins": 0.0,
                    "cst_ibs_cbs": "000",
                    "c_class_trib": "000001",
                    "aliq_ibs_uf": 0.10,
                    "aliq_ibs_mun": 0.00,
                    "aliq_cbs": 0.90,
                    "aliq_aprox_tributos": 26.80,
                    "variants": [
                        ("CMS-SOC-005-2-BR", "M (2)", "Branco", 12, 3),
                        ("CMS-SOC-005-3-AZ", "G (3)", "Azul Claro", 10, 3),
                    ],
                },
                {
                    "codigo_interno": "JAQ-NYL-006",
                    "descricao": "Jaqueta Corta-Vento Impermeável Poliamida Importada",
                    "categoria": "Jaquetas & Casacos (Tecido Plano Cap. 62)",
                    "marca": "Nordic Line",
                    "composicao": "100% Poliamida",
                    "ncm": "62014000",
                    "u_com": "UN",
                    "u_trib": "UN",
                    "sem_gtin": 1,
                    "gtin": "",
                    "preco_custo": 135.00,
                    "preco_venda": 349.00,
                    "usa_grade": 1,
                    "origem": 2,
                    "cest": "",
                    "csosn": "102",
                    "cst_icms": "00",
                    "aliq_icms": 18.0,
                    "cfop_interno": "5102",
                    "cfop_interestadual": "6102",
                    "cst_pis": "49",
                    "aliq_pis": 0.0,
                    "cst_cofins": "49",
                    "aliq_cofins": 0.0,
                    "cst_ibs_cbs": "000",
                    "c_class_trib": "000001",
                    "aliq_ibs_uf": 0.10,
                    "aliq_ibs_mun": 0.00,
                    "aliq_cbs": 0.90,
                    "aliq_aprox_tributos": 31.20,
                    "variants": [
                        ("JAQ-NYL-006-M-VD", "M", "Verde Oliva", 7, 3),
                        ("JAQ-NYL-006-G-PT", "G", "Preto", 5, 3),
                    ],
                },
            ]

            for prod in sample_products:
                variants = prod.pop("variants")
                cur = conn.execute(
                    """
                    INSERT INTO products (
                        codigo_interno, descricao, categoria, marca, composicao,
                        ncm, u_com, u_trib, sem_gtin, gtin, preco_custo, preco_venda,
                        usa_grade, estoque_unico, estoque_minimo, origem, cest,
                        csosn, cst_icms, aliq_icms, cfop_interno, cfop_interestadual,
                        cst_pis, aliq_pis, cst_cofins, aliq_cofins,
                        cst_ibs_cbs, c_class_trib, aliq_ibs_uf, aliq_ibs_mun, aliq_cbs,
                        aliq_aprox_tributos
                    ) VALUES (
                        :codigo_interno, :descricao, :categoria, :marca, :composicao,
                        :ncm, :u_com, :u_trib, :sem_gtin, :gtin, :preco_custo, :preco_venda,
                        :usa_grade, 0, 5, :origem, :cest,
                        :csosn, :cst_icms, :aliq_icms, :cfop_interno, :cfop_interestadual,
                        :cst_pis, :aliq_pis, :cst_cofins, :aliq_cofins,
                        :cst_ibs_cbs, :c_class_trib, :aliq_ibs_uf, :aliq_ibs_mun, :aliq_cbs,
                        :aliq_aprox_tributos
                    )
                    """,
                    prod,
                )
                pid = cur.lastrowid
                for sku_v, tam, cor, est, est_min in variants:
                    conn.execute(
                        """
                        INSERT INTO product_variants (
                            product_id, sku_variacao, tamanho, cor, estoque, estoque_minimo
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (pid, sku_v, tam, cor, est, est_min),
                    )

        # 4. Sample predicted fiscal sales if empty
        sale_count = conn.execute("SELECT COUNT(*) AS cnt FROM sales").fetchone()["cnt"]
        if sale_count == 0:
            cfg = dict(conn.execute("SELECT * FROM fiscal_config WHERE id = 1").fetchone())
            master_id = conn.execute("SELECT id FROM users WHERE username = 'master'").fetchone()["id"]
            prods = [dict(r) for r in conn.execute("SELECT * FROM products ORDER BY id").fetchall()]

            sample_orders = [
                {
                    "modelo": "65",
                    "days_ago": 2,
                    "dest_nome": "MARIA CLARA SILVA",
                    "dest_doc": "39053344705",
                    "dest_uf": "SP",
                    "t_pag": "17",
                    "desc_pag": "PIX",
                    "items": [(prods[0], 2, 0.0), (prods[2], 1, 10.0)],
                },
                {
                    "modelo": "65",
                    "days_ago": 1,
                    "dest_nome": "CONSUMIDOR NÃO IDENTIFICADO",
                    "dest_doc": "",
                    "dest_uf": "SP",
                    "t_pag": "03",
                    "desc_pag": "Cartão de Crédito",
                    "items": [(prods[1], 1, 0.0), (prods[3], 1, 0.0)],
                },
                {
                    "modelo": "55",
                    "days_ago": 0,
                    "dest_nome": "BOUTIQUE HORIZONTE LTDA",
                    "dest_doc": "12345678000199",
                    "dest_uf": "MG",
                    "t_pag": "04",
                    "desc_pag": "Cartão de Débito",
                    "items": [(prods[4], 2, 0.0), (prods[5], 1, 0.0)],
                },
            ]

            for order in sample_orders:
                modelo = order["modelo"]
                serie = cfg["serie_nfce"] if modelo == "65" else cfg["serie_nfe"]
                numero = cfg["prox_num_nfce"] if modelo == "65" else cfg["prox_num_nfe"]
                dt = datetime.now() - timedelta(days=order["days_ago"])

                chave, cnf = generate_access_key(
                    cfg["cuf"], cfg["cnpj"], modelo, serie, numero, dt=dt
                )
                qr_url = (
                    generate_nfce_qrcode_url(chave, cfg["ambiente"], cfg["csc_id"], cfg["csc_token"], cfg["uf"])
                    if modelo == "65"
                    else ""
                )

                calc_items = []
                subtotal = 0.0
                desconto_total = 0.0
                total_icms = total_pis = total_cofins = total_ibs = total_cbs = total_aprox = 0.0

                for idx, (prod, qty, desc) in enumerate(order["items"], start=1):
                    variant = conn.execute(
                        "SELECT * FROM product_variants WHERE product_id = ? LIMIT 1", (prod["id"],)
                    ).fetchone()
                    tax = calculate_item_taxes(
                        prod, qty, prod["preco_venda"], desc, cfg["crt"], modelo, cfg["uf"], order["dest_uf"]
                    )
                    subtotal = round(subtotal + tax["valor_bruto"], 2)
                    desconto_total = round(desconto_total + tax["desconto"], 2)
                    total_icms = round(total_icms + tax["valor_icms"], 2)
                    total_pis = round(total_pis + tax["valor_pis"], 2)
                    total_cofins = round(total_cofins + tax["valor_cofins"], 2)
                    total_ibs = round(total_ibs + tax["valor_ibs"], 2)
                    total_cbs = round(total_cbs + tax["valor_cbs"], 2)
                    total_aprox = round(total_aprox + tax["valor_aprox_tributos"], 2)

                    calc_items.append({
                        "product_id": prod["id"],
                        "variant_id": variant["id"] if variant else None,
                        "n_item": idx,
                        "codigo_interno": prod["codigo_interno"],
                        "gtin": "SEM GTIN" if prod["sem_gtin"] else (prod["gtin"] or "SEM GTIN"),
                        "descricao": prod["descricao"],
                        "tamanho": variant["tamanho"] if variant else "",
                        "cor": variant["cor"] if variant else "",
                        "ncm": prod["ncm"],
                        "cest": prod["cest"],
                        "cfop": tax["cfop"],
                        "u_com": prod["u_com"],
                        "quantidade": qty,
                        "valor_unitario": prod["preco_venda"],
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

                total = round(subtotal - desconto_total, 2)
                sale_header = {
                    "modelo": modelo,
                    "serie": serie,
                    "numero": numero,
                    "chave_acesso": chave,
                    "protocolo": "",
                    "status": "PREVISAO_EMITIDA",
                    "ambiente": cfg["ambiente"],
                    "crt_emitente": cfg["crt"],
                    "dest_nome": order["dest_nome"],
                    "dest_doc": order["dest_doc"],
                    "dest_ie": "",
                    "dest_uf": order["dest_uf"],
                    "dest_municipio": "São Paulo" if order["dest_uf"] == "SP" else "Belo Horizonte",
                    "dest_endereco": "",
                    "dest_email": "",
                    "subtotal": subtotal,
                    "desconto": desconto_total,
                    "total": total,
                    "total_icms": total_icms,
                    "total_pis": total_pis,
                    "total_cofins": total_cofins,
                    "total_ibs": total_ibs,
                    "total_cbs": total_cbs,
                    "total_aprox_tributos": total_aprox,
                    "valor_recebido": total,
                    "troco": 0.0,
                    "qrcode_url": qr_url,
                }
                payments = [{"t_pag": order["t_pag"], "descricao_pag": order["desc_pag"], "valor": total}]
                xml_str = build_nfe_xml(cfg, sale_header, calc_items, payments, cnf, dt=dt)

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
                        "user_id": master_id,
                        "created_at": dt.strftime("%Y-%m-%d %H:%M:%S"),
                    },
                )
                sale_id = cur_sale.lastrowid

                for ci in calc_items:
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
                        {**ci, "sale_id": sale_id},
                    )
                for p in payments:
                    conn.execute(
                        "INSERT INTO sale_payments (sale_id, t_pag, descricao_pag, valor) VALUES (?, ?, ?, ?)",
                        (sale_id, p["t_pag"], p["descricao_pag"], p["valor"]),
                    )

                if modelo == "65":
                    cfg["prox_num_nfce"] += 1
                    conn.execute("UPDATE fiscal_config SET prox_num_nfce = ? WHERE id = 1", (cfg["prox_num_nfce"],))
                else:
                    cfg["prox_num_nfe"] += 1
                    conn.execute("UPDATE fiscal_config SET prox_num_nfe = ? WHERE id = 1", (cfg["prox_num_nfe"],))

        # 5. Initial open cash register + today's sale movements if empty
        reg_count = conn.execute("SELECT COUNT(*) AS cnt FROM cash_registers").fetchone()["cnt"]
        if reg_count == 0:
            master_row = conn.execute("SELECT id, full_name FROM users WHERE username = 'master'").fetchone()
            today_str = datetime.now().strftime("%Y-%m-%d")
            cur_reg = conn.execute(
                """
                INSERT INTO cash_registers (opened_by_user_id, opened_by_name, opening_balance, notes, status)
                VALUES (?, ?, ?, ?, 'ABERTO')
                """,
                (master_row["id"], master_row["full_name"], 200.00, "Fundo de troco inicial do dia"),
            )
            reg_id = cur_reg.lastrowid
            conn.execute(
                """
                INSERT INTO cash_movements (register_id, user_id, user_name, movement_type, payment_method, description, amount)
                VALUES (?, ?, ?, 'ABERTURA', 'Dinheiro', 'Abertura de caixa (Fundo de troco)', 200.00)
                """,
                (reg_id, master_row["id"], master_row["full_name"]),
            )
            today_sales = conn.execute(
                "SELECT id, numero, modelo, created_at FROM sales WHERE status != 'CANCELADA' AND substr(created_at, 1, 10) = ?",
                (today_str,),
            ).fetchall()
            for s in today_sales:
                pays = conn.execute(
                    "SELECT descricao_pag, valor FROM sale_payments WHERE sale_id = ?", (s["id"],)
                ).fetchall()
                for p in pays:
                    conn.execute(
                        """
                        INSERT INTO cash_movements (
                            register_id, sale_id, user_id, user_name, movement_type,
                            payment_method, description, amount, created_at
                        ) VALUES (?, ?, ?, ?, 'VENDA', ?, ?, ?, ?)
                        """,
                        (
                            reg_id,
                            s["id"],
                            master_row["id"],
                            master_row["full_name"],
                            p["descricao_pag"],
                            f"Venda #{s['numero']:06d} ({'NFC-e' if s['modelo'] == '65' else 'NF-e'})",
                            p["valor"],
                            s["created_at"],
                        ),
                    )

        # New tenants receive separate sequences even when seeded after init_db.
        cfg = conn.execute("SELECT * FROM fiscal_config WHERE id = 1").fetchone()
        conn.execute(
            "INSERT OR IGNORE INTO fiscal_environment_csc (ambiente, csc_id, csc_token) VALUES (?, ?, ?)",
            (int(cfg["ambiente"]), cfg["csc_id"], cfg["csc_token"]),
        )
        conn.execute(
            "INSERT OR IGNORE INTO fiscal_environment_csc (ambiente) VALUES (?)",
            (2 if int(cfg["ambiente"]) == 1 else 1,),
        )
        for ambiente in (1, 2):
            for modelo, serie_field, next_field in (
                ("65", "serie_nfce", "prox_num_nfce"),
                ("55", "serie_nfe", "prox_num_nfe"),
            ):
                serie = int(cfg[serie_field])
                max_sale = conn.execute(
                    "SELECT MAX(numero) AS max_num FROM sales WHERE ambiente = ? AND modelo = ? AND serie = ?",
                    (ambiente, modelo, serie),
                ).fetchone()["max_num"]
                next_number = max(1, (max_sale or 0) + 1)
                if ambiente == int(cfg["ambiente"]):
                    next_number = max(next_number, int(cfg[next_field]))
                conn.execute(
                    "INSERT OR IGNORE INTO fiscal_numbering (ambiente, modelo, serie, prox_numero) VALUES (?, ?, ?, ?)",
                    (ambiente, modelo, serie, next_number),
                )
