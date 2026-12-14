"""SEFAZ Fiscal Engine for clothing retail (NFC-e 65, NF-e 55, NT 2025.002 IBS/CBS)."""

from __future__ import annotations

import hashlib
import random
from datetime import date, datetime
import re
from typing import Any
from zoneinfo import ZoneInfo

# Clothing NCM reference catalog (Chapters 61 = Malha, 62 = Tecido Plano)
CLOTHING_NCM_CATALOG: list[dict[str, str]] = [
    {"ncm": "61091000", "capitulo": "61 (Malha)", "descricao": "Camisetas (T-shirts) e camisolas interiores, de malha, de algodão"},
    {"ncm": "61099000", "capitulo": "61 (Malha)", "descricao": "Camisetas (T-shirts) e camisolas interiores, de malha, de outras matérias têxteis"},
    {"ncm": "61102000", "capitulo": "61 (Malha)", "descricao": "Suéteres, pulôveres, cardigãs, coletes e moletons de malha, de algodão"},
    {"ncm": "61103000", "capitulo": "61 (Malha)", "descricao": "Suéteres, pulôveres e moletons de malha, de fibras sintéticas ou artificiais"},
    {"ncm": "61051000", "capitulo": "61 (Malha)", "descricao": "Camisas de malha (ex.: Polo), de uso masculino, de algodão"},
    {"ncm": "61061000", "capitulo": "61 (Malha)", "descricao": "Camisas, blusas e blusas-camisetas de malha, de uso feminino, de algodão"},
    {"ncm": "61046200", "capitulo": "61 (Malha)", "descricao": "Calças, jardineiras, bermudas e shorts de malha, femininos, de algodão"},
    {"ncm": "61034200", "capitulo": "61 (Malha)", "descricao": "Calças, jardineiras, bermudas e shorts de malha, masculinos, de algodão"},
    {"ncm": "61044200", "capitulo": "61 (Malha)", "descricao": "Vestidos de malha, de algodão"},
    {"ncm": "61159500", "capitulo": "61 (Malha)", "descricao": "Meias e artefatos semelhantes de malha, de algodão"},
    {"ncm": "62034200", "capitulo": "62 (Tecido Plano)", "descricao": "Calças, jardineiras, bermudas e shorts (ex.: jeans/sarja), masculinos, de algodão"},
    {"ncm": "62046200", "capitulo": "62 (Tecido Plano)", "descricao": "Calças, jardineiras, bermudas e shorts (ex.: jeans/sarja), femininos, de algodão"},
    {"ncm": "62052000", "capitulo": "62 (Tecido Plano)", "descricao": "Camisas sociais e casuais de tecido plano, masculinas, de algodão"},
    {"ncm": "62063000", "capitulo": "62 (Tecido Plano)", "descricao": "Camisas, blusas e blusas-camisetas de tecido plano, femininas, de algodão"},
    {"ncm": "62044200", "capitulo": "62 (Tecido Plano)", "descricao": "Vestidos de tecido plano, de algodão"},
    {"ncm": "62044300", "capitulo": "62 (Tecido Plano)", "descricao": "Vestidos de tecido plano, de fibras sintéticas"},
    {"ncm": "62014000", "capitulo": "62 (Tecido Plano)", "descricao": "Sobretudos, jaquetas, anoraques e blusões masculinos de fibras sintéticas"},
    {"ncm": "62024000", "capitulo": "62 (Tecido Plano)", "descricao": "Sobretudos, jaquetas, anoraques e blusões femininos de fibras sintéticas"},
    {"ncm": "62045200", "capitulo": "62 (Tecido Plano)", "descricao": "Saias e saias-calças de tecido plano, de algodão"},
    {"ncm": "62114200", "capitulo": "62 (Tecido Plano)", "descricao": "Outro vestuário feminino de tecido plano, de algodão"},
]

ORIGENS_MERCADORIA: list[dict[str, str]] = [
    {"codigo": "0", "descricao": "0 - Nacional, exceto as indicadas nos códigos 3, 4, 5 e 8"},
    {"codigo": "1", "descricao": "1 - Estrangeira - Importação direta, exceto a indicada no código 6"},
    {"codigo": "2", "descricao": "2 - Estrangeira - Adquirida no mercado interno, exceto a indicada no código 7"},
    {"codigo": "3", "descricao": "3 - Nacional, conteúdo de importação > 40% e <= 70%"},
    {"codigo": "4", "descricao": "4 - Nacional, produção conforme processos produtivos básicos (PPB)"},
    {"codigo": "5", "descricao": "5 - Nacional, conteúdo de importação <= 40%"},
    {"codigo": "6", "descricao": "6 - Estrangeira - Importação direta, sem similar nacional (CAMEX)"},
    {"codigo": "7", "descricao": "7 - Estrangeira - Adquirida no mercado interno, sem similar nacional (CAMEX)"},
    {"codigo": "8", "descricao": "8 - Nacional, conteúdo de importação > 70%"},
]

CSOSN_LIST: list[dict[str, str]] = [
    {"codigo": "102", "descricao": "102 - Tributada pelo Simples Nacional sem permissão de crédito"},
    {"codigo": "101", "descricao": "101 - Tributada pelo Simples Nacional com permissão de crédito"},
    {"codigo": "103", "descricao": "103 - Isenção do ICMS no Simples Nacional para faixa de receita bruta"},
    {"codigo": "201", "descricao": "201 - Tributada com permissão de crédito e com cobrança do ICMS por ST"},
    {"codigo": "202", "descricao": "202 - Tributada sem permissão de crédito e com cobrança do ICMS por ST"},
    {"codigo": "203", "descricao": "203 - Isenção do ICMS para faixa de receita bruta e com cobrança de ST"},
    {"codigo": "300", "descricao": "300 - Imune"},
    {"codigo": "400", "descricao": "400 - Não tributada pelo Simples Nacional"},
    {"codigo": "500", "descricao": "500 - ICMS cobrado anteriormente por ST (substituído) ou por antecipação"},
    {"codigo": "900", "descricao": "900 - Outros"},
]

CST_ICMS_LIST: list[dict[str, str]] = [
    {"codigo": "00", "descricao": "00 - Tributada integralmente"},
    {"codigo": "10", "descricao": "10 - Tributada e com cobrança do ICMS por substituição tributária"},
    {"codigo": "20", "descricao": "20 - Com redução de base de cálculo"},
    {"codigo": "30", "descricao": "30 - Isenta ou não tributada e com cobrança do ICMS por ST"},
    {"codigo": "40", "descricao": "40 - Isenta"},
    {"codigo": "41", "descricao": "41 - Não tributada"},
    {"codigo": "50", "descricao": "50 - Suspensão"},
    {"codigo": "51", "descricao": "51 - Diferimento"},
    {"codigo": "60", "descricao": "60 - ICMS cobrado anteriormente por substituição tributária"},
    {"codigo": "70", "descricao": "70 - Com redução de base de cálculo e cobrança do ICMS por ST"},
    {"codigo": "90", "descricao": "90 - Outras"},
]

CST_PIS_COFINS_LIST: list[dict[str, str]] = [
    {"codigo": "01", "descricao": "01 - Operação Tributável com Alíquota Básica (Lucro Presumido / Real)"},
    {"codigo": "02", "descricao": "02 - Operação Tributável com Alíquota Diferenciada"},
    {"codigo": "06", "descricao": "06 - Operação Tributável a Alíquota Zero"},
    {"codigo": "07", "descricao": "07 - Operação Isenta da Contribuição"},
    {"codigo": "08", "descricao": "08 - Operação sem Incidência da Contribuição"},
    {"codigo": "49", "descricao": "49 - Outras Operações de Saída (padrão Simples Nacional)"},
    {"codigo": "99", "descricao": "99 - Outras Operações"},
]

CST_IBS_CBS_LIST: list[dict[str, str]] = [
    {"codigo": "000", "descricao": "000 - Tributação integral pelo IBS e CBS (NT 2025.002)"},
    {"codigo": "200", "descricao": "200 - Alíquota reduzida (Cesta/Regimes específicos LC 214/2025)"},
    {"codigo": "400", "descricao": "400 - Isenção de IBS/CBS"},
    {"codigo": "410", "descricao": "410 - Imunidade e não incidência"},
    {"codigo": "510", "descricao": "510 - Diferimento"},
    {"codigo": "550", "descricao": "550 - Suspensão"},
    {"codigo": "620", "descricao": "620 - Tributação Monofásica"},
    {"codigo": "800", "descricao": "800 - Transferência de crédito"},
]

CCLASS_TRIB_LIST: list[dict[str, str]] = [
    {"codigo": "000001", "descricao": "000001 - Situações tributadas integralmente pelo IBS e CBS (Vestuário padrão)"},
    {"codigo": "000002", "descricao": "000002 - Exploração de via / operações específicas"},
    {"codigo": "200001", "descricao": "200001 - Operações com redução de alíquota (quando aplicável em lei)"},
    {"codigo": "410001", "descricao": "410001 - Operação imune / não incidência (ex.: exportação)"},
    {"codigo": "999999", "descricao": "999999 - Outra classificação tributária conforme tabela oficial"},
]

CEST_VESTUARIO_CATALOG: list[dict[str, str]] = [
    {"cest": "2805900", "descricao": "28.059.00 - Vestuário e seus acessórios, calçados, polainas e artefatos semelhantes e suas partes"},
    {"cest": "2806000", "descricao": "28.060.00 - Outros artigos de vestuário e acessórios de uso pessoal (Porta a Porta)"},
]

UF_CUF_MAP: dict[str, str] = {
    "RO": "11", "AC": "12", "AM": "13", "RR": "14", "PA": "15", "AP": "16", "TO": "17",
    "MA": "21", "PI": "22", "CE": "23", "RN": "24", "PB": "25", "PE": "26", "AL": "27",
    "SE": "28", "BA": "29", "MG": "31", "ES": "32", "RJ": "33", "SP": "35", "PR": "41",
    "SC": "42", "RS": "43", "MS": "50", "MT": "51", "GO": "52", "DF": "53",
}

GENERIC_DESCRIPTIONS = {
    "roupa", "roupas", "camisa", "camiseta", "calca", "calça", "peca", "peça",
    "vestido", "blusa", "produto", "mercadoria", "item", "vestuario", "vestuário",
    "moda", "bermuda", "short", "jaqueta", "saia",
}

ST_CSOSN = {"201", "202", "203", "500"}
ST_CST = {"10", "30", "60", "70"}


def only_digits(value: str) -> str:
    """Strip all non-numeric characters."""
    return re.sub(r"\D", "", value or "")


def validate_gtin(gtin: str) -> tuple[bool, str]:
    """Validate GTIN-8, GTIN-12, GTIN-13 or GTIN-14 using the GS1 check digit algorithm."""
    digits = only_digits(gtin)
    if len(digits) not in (8, 12, 13, 14):
        return False, "GTIN deve possuir exatamente 8, 12, 13 ou 14 dígitos numéricos (ou marcar 'SEM GTIN')."

    body = digits[:-1]
    check_digit = int(digits[-1])
    total = 0
    for idx, ch in enumerate(reversed(body)):
        weight = 3 if idx % 2 == 0 else 1
        total += int(ch) * weight
    expected = (10 - (total % 10)) % 10
    if expected != check_digit:
        return False, f"Dígito verificador do GTIN inválido (esperado {expected}, encontrado {check_digit})."
    return True, "GTIN válido"


def generate_valid_ean13(prefix_seed: int) -> str:
    """Generate a valid Brazilian GS1-789 EAN-13 barcode for sample products."""
    base = f"789890{prefix_seed:06d}"[:12]
    total = 0
    for idx, ch in enumerate(reversed(base)):
        weight = 3 if idx % 2 == 0 else 1
        total += int(ch) * weight
    dv = (10 - (total % 10)) % 10
    return base + str(dv)


def ibs_cbs_applies(crt: int, on_date: date | None = None) -> bool:
    """Simples Nacional starts reporting IBS/CBS in fiscal documents in 2027."""
    fiscal_date = on_date or datetime.now(ZoneInfo("America/Sao_Paulo")).date()
    return int(crt) not in (1, 2) or fiscal_date >= date(2027, 1, 1)


def validate_product_fiscal(product: dict[str, Any], crt: int = 1) -> dict[str, Any]:
    """
    Validate a clothing product against SEFAZ NF-e / NFC-e rules & NT 2025.002.
    Returns {valid, errors, warnings, sefaz_status}.
    """
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    codigo = (product.get("codigo_interno") or "").strip()
    descricao = (product.get("descricao") or "").strip()
    ncm = only_digits(product.get("ncm") or "")
    u_com = (product.get("u_com") or "").strip().upper()
    u_trib = (product.get("u_trib") or "").strip().upper()
    sem_gtin = bool(product.get("sem_gtin"))
    gtin = (product.get("gtin") or "").strip()
    origem = product.get("origem")
    cest = only_digits(product.get("cest") or "")
    csosn = (product.get("csosn") or "").strip()
    cst_icms = (product.get("cst_icms") or "").strip()
    cfop_interno = only_digits(product.get("cfop_interno") or "")
    cfop_interestadual = only_digits(product.get("cfop_interestadual") or "")
    cst_pis = (product.get("cst_pis") or "").strip()
    cst_cofins = (product.get("cst_cofins") or "").strip()
    cst_ibs_cbs = (product.get("cst_ibs_cbs") or "").strip()
    c_class_trib = only_digits(product.get("c_class_trib") or "")

    # 1. Identificação
    if not codigo:
        errors.append({"campo": "codigo_interno", "rejeicao": "Rejeição 225/Schema", "mensagem": "Código interno (SKU) é obrigatório."})

    desc_words = [w for w in re.split(r"\s+", descricao.lower()) if w]
    if len(descricao) < 8 or descricao.lower() in GENERIC_DESCRIPTIONS or len(desc_words) < 2:
        warnings.append({
            "campo": "descricao",
            "rejeicao": "Alerta Sefaz / Fiscal",
            "mensagem": "Descrição genérica ou curta. Informe tipo, modelo e material/composição (ex.: 'Camiseta Masculina Gola Careca Algodão').",
        })

    # 2. NCM 8 dígitos e capítulos 61/62 para vestuário
    if len(ncm) != 8:
        errors.append({"campo": "ncm", "rejeicao": "Rejeição 778", "mensagem": "NCM deve conter exatamente 8 dígitos numéricos."})
    elif not (ncm.startswith("61") or ncm.startswith("62") or ncm.startswith("63") or ncm.startswith("64") or ncm.startswith("65")):
        warnings.append({
            "campo": "ncm",
            "rejeicao": "Alerta NCM Vestuário",
            "mensagem": f"NCM {ncm} fora dos capítulos típicos de vestuário (61 malha / 62 tecido plano). Confirme a classificação.",
        })

    # 3. Unidade comercial e tributável
    if not u_com or not u_trib:
        errors.append({"campo": "u_com", "rejeicao": "Rejeição Schema", "mensagem": "Unidade comercial e unidade tributável são obrigatórias (ex.: UN)."})
    elif u_com != u_trib:
        warnings.append({
            "campo": "u_trib",
            "rejeicao": "Alerta Coerência UN",
            "mensagem": f"Unidade comercial ({u_com}) difere da tributável ({u_trib}); garanta coerência de fator de conversão na NF-e/NFC-e.",
        })

    # 4. GTIN / EAN
    if not sem_gtin:
        if not gtin:
            errors.append({"campo": "gtin", "rejeicao": "Rejeição 611/882", "mensagem": "Informe um GTIN válido (8, 12, 13 ou 14 dígitos) ou marque 'SEM GTIN'."})
        else:
            ok, msg = validate_gtin(gtin)
            if not ok:
                errors.append({"campo": "gtin", "rejeicao": "Rejeição 611/883", "mensagem": msg})

    # 5. Preço
    preco_venda = float(product.get("preco_venda") or 0)
    if preco_venda <= 0:
        errors.append({"campo": "preco_venda", "rejeicao": "Rejeição 629", "mensagem": "Preço de venda deve ser maior que zero."})

    # 6. Origem 0-8
    if origem is None or int(origem) not in range(0, 9):
        errors.append({"campo": "origem", "rejeicao": "Rejeição Schema", "mensagem": "Origem da mercadoria deve estar entre 0 e 8."})

    # 7. CRT vs CSOSN / CST & CEST
    is_st = False
    if crt in (1, 2):
        valid_csosn = {c["codigo"] for c in CSOSN_LIST}
        if csosn not in valid_csosn:
            errors.append({"campo": "csosn", "rejeicao": "Rejeição 382", "mensagem": f"CSOSN '{csosn}' inválido para Simples Nacional."})
        if csosn in ST_CSOSN:
            is_st = True
    else:
        valid_cst = {c["codigo"] for c in CST_ICMS_LIST}
        if cst_icms not in valid_cst:
            errors.append({"campo": "cst_icms", "rejeicao": "Rejeição 381", "mensagem": f"CST ICMS '{cst_icms}' inválido para Regime Normal."})
        if cst_icms in ST_CST:
            is_st = True

    if is_st and len(cest) != 7:
        errors.append({
            "campo": "cest",
            "rejeicao": "Rejeição 806",
            "mensagem": "CEST de 7 dígitos (ex.: 2805900) é obrigatório quando há Substituição Tributária (ST) ou antecipação.",
        })
    elif cest and len(cest) != 7:
        errors.append({"campo": "cest", "rejeicao": "Rejeição 805", "mensagem": "CEST informado deve ter exatamente 7 dígitos numéricos."})

    # 8. CFOP
    if len(cfop_interno) != 4 or not cfop_interno.startswith("5"):
        errors.append({"campo": "cfop_interno", "rejeicao": "Rejeição 519/733", "mensagem": "CFOP interno deve ter 4 dígitos e iniciar com '5' (ex.: 5102 ou 5405)."})
    if len(cfop_interestadual) != 4 or not cfop_interestadual.startswith("6"):
        errors.append({"campo": "cfop_interestadual", "rejeicao": "Rejeição 519/733", "mensagem": "CFOP interestadual deve ter 4 dígitos e iniciar com '6' (ex.: 6102)."})

    # 9. PIS / COFINS (vestuário não é monofásico)
    if cst_pis == "04" or cst_cofins == "04":
        errors.append({
            "campo": "cst_pis",
            "rejeicao": "Erro Tributário Vestuário",
            "mensagem": "Itens de vestuário NÃO estão no regime monofásico (CST 04). Use 49/99 (Simples) ou 01/06 conforme seu regime.",
        })

    # 10. Reforma Tributária NT 2025.002 (IBS / CBS / cClassTrib)
    if ibs_cbs_applies(crt) and (len(cst_ibs_cbs) != 3 or not cst_ibs_cbs.isdigit()):
        errors.append({"campo": "cst_ibs_cbs", "rejeicao": "Rejeição NT 2025.002", "mensagem": "CST IBS/CBS deve possuir 3 dígitos (ex.: 000)."})
    if ibs_cbs_applies(crt) and len(c_class_trib) != 6:
        errors.append({"campo": "c_class_trib", "rejeicao": "Rejeição NT 2025.002", "mensagem": "cClassTrib do IBS/CBS deve possuir 6 dígitos conforme tabela Sefaz (ex.: 000001)."})

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "sefaz_status": "APTO_EMISSAO" if len(errors) == 0 else "BLOQUEIO_PREVENTIVO",
    }


def calculate_mod11_dv(key_43: str) -> str:
    """Compute official SEFAZ Modulo 11 check digit for a 43-digit key prefix."""
    weights = [2, 3, 4, 5, 6, 7, 8, 9]
    total = 0
    for idx, ch in enumerate(reversed(key_43)):
        total += int(ch) * weights[idx % len(weights)]
    remainder = total % 11
    dv = 0 if remainder in (0, 1) else 11 - remainder
    return str(dv)


def generate_access_key(
    cuf: str,
    cnpj: str,
    modelo: str,
    serie: int,
    numero: int,
    tp_emis: str = "1",
    dt: datetime | None = None,
) -> tuple[str, str]:
    """Generate a valid 44-digit SEFAZ access key and the 8-digit cNF."""
    dt = dt or datetime.now()
    aamm = dt.strftime("%y%m")
    cnpj_digits = only_digits(cnpj).zfill(14)[:14]
    cuf_digits = only_digits(cuf).zfill(2)[:2]
    mod_digits = str(modelo).zfill(2)[:2]
    serie_digits = f"{int(serie):03d}"
    nnf_digits = f"{int(numero):09d}"
    cnf = f"{random.randint(10000000, 99999999)}"
    key_43 = f"{cuf_digits}{aamm}{cnpj_digits}{mod_digits}{serie_digits}{nnf_digits}{tp_emis}{cnf}"
    dv = calculate_mod11_dv(key_43)
    return key_43 + dv, cnf


def generate_nfce_qrcode_url(
    chave_acesso: str,
    ambiente: int,
    csc_id: str,
    csc_token: str,
    uf: str = "SP",
) -> str:
    """Build SP online QR Code v3, or legacy v2 with CSC for other UFs."""
    if uf.upper() == "SP":
        base_url = (
            "https://www.homologacao.nfce.fazenda.sp.gov.br/qrcode"
            if int(ambiente) == 2
            else "https://www.nfce.fazenda.sp.gov.br/qrcode"
        )
        return f"{base_url}?p={chave_acesso}|3|{int(ambiente)}"

    versao_qr = "2"
    csc_id_num = str(int(only_digits(csc_id) or "1"))
    payload_base = f"{chave_acesso}|{versao_qr}|{ambiente}|{csc_id_num}"
    hash_qr = hashlib.sha1((payload_base + csc_token).encode("utf-8")).hexdigest().upper()
    prefix = "homologacao." if int(ambiente) == 2 else ""
    base_url = f"https://www.{prefix}nfce.fazenda.{uf.lower()}.gov.br/qrcode"
    return f"{base_url}?p={payload_base}|{hash_qr}"


def calculate_item_taxes(
    product: dict[str, Any],
    quantidade: float,
    valor_unitario: float,
    desconto: float,
    crt: int,
    modelo: str,
    uf_emitente: str,
    uf_destinatario: str,
) -> dict[str, Any]:
    """Compute exact tax preview for one clothing item under current regime + NT 2025.002 IBS/CBS."""
    bruto = round(quantidade * valor_unitario, 2)
    desc = round(min(max(desconto, 0.0), bruto), 2)
    valor_total = round(bruto - desc, 2)

    is_interestadual = (
        modelo == "55"
        and uf_destinatario
        and uf_destinatario.upper() != uf_emitente.upper()
    )
    cfop = product["cfop_interestadual"] if is_interestadual else product["cfop_interno"]

    # NFC-e 65 only allows internal consumer CFOP (5xxx)
    if modelo == "65" and not str(cfop).startswith("5"):
        cfop = "5102"

    csosn_cst = product["csosn"] if crt in (1, 2) else product["cst_icms"]

    # ICMS calculation
    red_bc = float(product.get("red_bc_icms") or 0.0)
    aliq_icms = float(product.get("aliq_icms") or 0.0)
    if crt in (1, 2):
        # Simples Nacional: ICMS is collected inside DAS (highlighted only for credit or info)
        base_icms = 0.0
        valor_icms = 0.0
        aliq_icms_eff = 0.0
    else:
        if csosn_cst in ("40", "41", "50", "60"):
            base_icms = 0.0
            valor_icms = 0.0
            aliq_icms_eff = 0.0
        else:
            fator_red = max(0.0, 1.0 - (red_bc / 100.0))
            base_icms = round(valor_total * fator_red, 2)
            aliq_icms_eff = aliq_icms
            valor_icms = round(base_icms * (aliq_icms_eff / 100.0), 2)

    # PIS & COFINS
    aliq_pis = float(product.get("aliq_pis") or 0.0)
    aliq_cofins = float(product.get("aliq_cofins") or 0.0)
    if int(crt) in (1, 2) or str(product.get("cst_pis") or "") == "07":
        aliq_pis = 0.0
    if int(crt) in (1, 2) or str(product.get("cst_cofins") or "") == "07":
        aliq_cofins = 0.0
    valor_pis = round(valor_total * (aliq_pis / 100.0), 2)
    valor_cofins = round(valor_total * (aliq_cofins / 100.0), 2)

    # Reforma Tributária NT 2025.002 (IBS UF + IBS Mun + CBS)
    aliq_ibs_uf = float(product.get("aliq_ibs_uf") or 0.0)
    aliq_ibs_mun = float(product.get("aliq_ibs_mun") or 0.0)
    aliq_cbs = float(product.get("aliq_cbs") or 0.0)
    cst_ibs_cbs = product.get("cst_ibs_cbs") or "000"

    if not ibs_cbs_applies(crt) or cst_ibs_cbs in ("400", "410", "550"):
        valor_ibs = 0.0
        valor_cbs = 0.0
    else:
        valor_ibs = round(valor_total * ((aliq_ibs_uf + aliq_ibs_mun) / 100.0), 2)
        valor_cbs = round(valor_total * (aliq_cbs / 100.0), 2)

    # Lei da Transparência 12.741/2012 (aproximação de tributos IBPT)
    aliq_aprox = float(product.get("aliq_aprox_tributos") or 26.40)
    valor_aprox_tributos = round(valor_total * (aliq_aprox / 100.0), 2)

    return {
        "cfop": cfop,
        "csosn_cst": csosn_cst,
        "valor_bruto": bruto,
        "desconto": desc,
        "valor_total": valor_total,
        "base_icms": base_icms,
        "aliq_icms": aliq_icms_eff,
        "valor_icms": valor_icms,
        "cst_pis": product.get("cst_pis") or "49",
        "aliq_pis": aliq_pis,
        "valor_pis": valor_pis,
        "cst_cofins": product.get("cst_cofins") or "49",
        "aliq_cofins": aliq_cofins,
        "valor_cofins": valor_cofins,
        "cst_ibs_cbs": cst_ibs_cbs,
        "c_class_trib": product.get("c_class_trib") or "000001",
        "aliq_ibs_uf": aliq_ibs_uf,
        "aliq_ibs_mun": aliq_ibs_mun,
        "valor_ibs": valor_ibs,
        "aliq_cbs": aliq_cbs,
        "valor_cbs": valor_cbs,
        "valor_aprox_tributos": valor_aprox_tributos,
    }
