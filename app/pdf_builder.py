"""ReportLab PDF generator for DANFE NFC-e (Modelo 65) and DANFE NF-e (Modelo 55)."""

from __future__ import annotations

import io
from textwrap import wrap
from typing import Any

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode import qr
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas


def _brl(val: float) -> str:
    formatted = f"{float(val):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {formatted}"


def _fmt_doc(doc: str) -> str:
    d = "".join(ch for ch in (doc or "") if ch.isdigit())
    if len(d) == 14:
        return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"
    if len(d) == 11:
        return f"{d[:3]}.{d[3:6]}.{d[6:9]}-{d[9:]}"
    return doc or ""


def _fmt_chave(chave: str) -> str:
    return " ".join(chave[i : i + 4] for i in range(0, len(chave or ""), 4))


def build_sale_pdf(sale: dict[str, Any]) -> bytes:
    """Generate PDF bytes for either NFC-e (80mm receipt) or NF-e (A4 DANFE)."""
    if str(sale["modelo"]) == "65":
        return _build_nfce_pdf(sale)
    return _build_nfe_pdf(sale)


def _build_nfce_pdf(sale: dict[str, Any]) -> bytes:
    emit = sale["emitente"]
    items = sale["items"]
    payments = sale["payments"]
    has_ibs_cbs = "<IBSCBS>" in (sale.get("xml_conteudo") or "")

    # Estimate dynamic receipt height in mm so everything fits cleanly on a single thermal page
    estimated_lines = 34 + (len(items) * 4) + len(payments)
    page_width = 80 * mm
    page_height = max(165 * mm, (estimated_lines * 4.2 + 52) * mm)

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(page_width, page_height))
    c.setTitle(f"NFCe_{sale['chave_acesso']}")

    y = page_height - 7 * mm
    left = 4 * mm
    right = page_width - 4 * mm
    center = page_width / 2

    def line_sep():
        nonlocal y
        y -= 2 * mm
        c.setDash(2, 2)
        c.setStrokeColor(colors.grey)
        c.line(left, y, right, y)
        c.setDash()
        c.setStrokeColor(colors.black)
        y -= 3.5 * mm

    def draw_center(text: str, size: float = 7.5, bold: bool = False):
        nonlocal y
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        for part in wrap(text, 44):
            c.drawCentredString(center, y, part)
            y -= (size * 0.44) * mm

    def draw_lr(l_text: str, r_text: str, size: float = 7.5, bold: bool = False):
        nonlocal y
        c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        c.drawString(left, y, l_text[:34])
        c.drawRightString(right, y, r_text)
        y -= (size * 0.45) * mm

    draw_center(emit["razao_social"], size=8, bold=True)
    draw_center(emit["nome_fantasia"], size=7.2)
    draw_center(f"CNPJ: {_fmt_doc(emit['cnpj'])}  IE: {emit['ie']}", size=7)
    draw_center(
        f"{emit['logradouro']}, {emit['numero']} - {emit['bairro']} - {emit['municipio']}/{emit['uf']}",
        size=6.8,
    )
    line_sep()

    is_auth = sale["status"] in ("AUTORIZADA_HOMOLOG", "AUTORIZADA")
    if is_auth:
        draw_center("DOCUMENTO AUXILIAR DA NOTA FISCAL DE CONSUMIDOR ELETRÔNICA", size=7.2, bold=True)
        draw_center(
            "EMITIDA EM AMBIENTE DE HOMOLOGAÇÃO - SEM VALOR FISCAL"
            if int(sale["ambiente"]) == 2
            else "DOCUMENTO FISCAL AUTORIZADO PELA SEFAZ",
            size=6.5,
        )
    else:
        draw_center("PRÉVIA DE NFC-e - NÃO TRANSMITIDA À SEFAZ", size=7.2, bold=True)
        draw_center(
            "SIMULAÇÃO FISCAL - SEM AUTORIZAÇÃO SEFAZ / SEM VALOR FISCAL",
            size=6.5,
        )
    if sale["status"] == "CANCELADA":
        c.setFillColor(colors.red)
        draw_center("*** DOCUMENTO CANCELADO ***", size=8, bold=True)
        c.setFillColor(colors.black)
    line_sep()

    c.setFont("Helvetica-Bold", 6.8)
    c.drawString(left, y, "#  CÓD / DESCRIÇÃO / GRADE")
    c.drawRightString(right, y, "TOTAL")
    y -= 3.5 * mm

    for it in items:
        grade = f" ({it['tamanho']}/{it['cor']})" if it.get("tamanho") else ""
        desc_line = f"{it['n_item']:03d} {it['codigo_interno']} {it['descricao']}{grade}"
        c.setFont("Helvetica", 6.8)
        for part in wrap(desc_line, 44):
            c.drawString(left, y, part)
            y -= 3.1 * mm

        detail_l = f"NCM {it['ncm']} | CFOP {it['cfop']} | {it['quantidade']:g} {it['u_com']} x {_brl(it['valor_unitario'])}"
        c.setFont("Helvetica", 6.4)
        c.drawString(left, y, detail_l[:38])
        c.setFont("Helvetica-Bold", 7.0)
        c.drawRightString(right, y, _brl(it["valor_total"]))
        y -= 3.0 * mm

        c.setFont("Helvetica", 6.0)
        c.setFillColor(colors.HexColor("#475569"))
        c.drawString(
            left,
            y,
            (f"CSOSN/CST {it['csosn_cst']} | IBS/CBS ({it['cst_ibs_cbs']}/{it['c_class_trib']}): {_brl(it['valor_ibs'] + it['valor_cbs'])}"
             if has_ibs_cbs else f"CSOSN/CST {it['csosn_cst']}"),
        )
        c.setFillColor(colors.black)
        y -= 3.4 * mm

    line_sep()
    total_qty = sum(i["quantidade"] for i in items)
    draw_lr("Qtd. total de itens", f"{total_qty:g}", size=7.2)
    draw_lr("Subtotal", _brl(sale["subtotal"]), size=7.2)
    draw_lr("Descontos", f"- {_brl(sale['desconto'])}", size=7.2)
    draw_lr("VALOR A PAGAR", _brl(sale["total"]), size=9.0, bold=True)
    line_sep()

    c.setFont("Helvetica-Bold", 7.0)
    c.drawString(left, y, "FORMA DE PAGAMENTO")
    y -= 3.4 * mm
    for p in payments:
        draw_lr(p["descricao_pag"], _brl(p["valor"]), size=7.2)
    draw_lr("Troco", _brl(sale["troco"]), size=7.2)
    line_sep()

    draw_center("CONSUMIDOR", size=7.0, bold=True)
    if sale.get("dest_doc"):
        draw_center(f"{sale['dest_nome']} ({_fmt_doc(sale['dest_doc'])})", size=6.8)
    else:
        draw_center("CONSUMIDOR NÃO IDENTIFICADO", size=6.8)
    line_sep()

    draw_center(f"NFC-e nº {sale['numero']:06d} • Série {sale['serie']:03d}", size=7.4, bold=True)
    draw_center(f"Emissão: {sale['created_at']}", size=6.8)
    draw_center(f"Protocolo SEFAZ: {sale['protocolo'] or 'não autorizado'}", size=6.8)
    draw_center("Chave de Acesso:", size=6.6, bold=True)
    draw_center(_fmt_chave(sale["chave_acesso"]), size=6.3)

    # Real QR Code vector widget
    qr_payload = sale.get("qrcode_url") or sale["chave_acesso"]
    qr_widget = qr.QrCodeWidget(qr_payload)
    bounds = qr_widget.getBounds()
    qw = bounds[2] - bounds[0]
    qh = bounds[3] - bounds[1]
    qr_size = 28 * mm
    d = Drawing(qr_size, qr_size, transform=[qr_size / qw, 0, 0, qr_size / qh, 0, 0])
    d.add(qr_widget)
    y -= qr_size + 1 * mm
    renderPDF.draw(d, c, center - (qr_size / 2), y)
    y -= 4 * mm

    line_sep()
    draw_center(f"Tributos Aprox. (Lei 12.741/2012): {_brl(sale['total_aprox_tributos'])}", size=6.4)
    if has_ibs_cbs:
        draw_center(f"Previsão NT 2025.002 — IBS: {_brl(sale['total_ibs'])} | CBS: {_brl(sale['total_cbs'])}", size=6.4)

    c.showPage()
    c.save()
    return buf.getvalue()


def _build_nfe_pdf(sale: dict[str, Any]) -> bytes:
    emit = sale["emitente"]
    items = sale["items"]

    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    width, height = A4
    c.setTitle(f"NFe_{sale['chave_acesso']}")

    margin = 12 * mm
    usable_w = width - 2 * margin
    y = height - 14 * mm
    c.setFont("Helvetica-Bold", 8)
    c.drawString(margin, y, "SIMULACAO FISCAL - SEM AUTORIZACAO SEFAZ / SEM VALOR FISCAL")
    y -= 5 * mm

    # Header Box
    c.setStrokeColor(colors.HexColor("#334155"))
    c.rect(margin, y - 28 * mm, usable_w, 28 * mm)
    c.line(margin + usable_w * 0.54, y - 28 * mm, margin + usable_w * 0.54, y)

    c.setFont("Helvetica-Bold", 10)
    c.drawString(margin + 3 * mm, y - 6 * mm, emit["razao_social"][:45])
    c.setFont("Helvetica", 8)
    c.drawString(margin + 3 * mm, y - 11 * mm, f"{emit['logradouro']}, {emit['numero']} - {emit['bairro']}")
    c.drawString(margin + 3 * mm, y - 15.5 * mm, f"{emit['municipio']}/{emit['uf']} • CEP {emit['cep']}")
    c.drawString(margin + 3 * mm, y - 20 * mm, f"CNPJ: {_fmt_doc(emit['cnpj'])} • IE: {emit['ie']}")

    rx = margin + usable_w * 0.56
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(rx, y - 6 * mm, "PRÉVIA NF-e (Modelo 55)")
    c.setFont("Helvetica", 8)
    c.drawString(rx, y - 11 * mm, f"Nº {sale['numero']:06d} • Série {sale['serie']:03d} • {sale['created_at']}")
    c.drawString(rx, y - 15.5 * mm, f"Protocolo SEFAZ: {sale['protocolo'] or 'não autorizado'}")
    c.setFont("Helvetica-Bold", 6.8)
    c.drawString(rx, y - 20.5 * mm, "CHAVE DE ACESSO:")
    c.setFont("Helvetica", 6.8)
    c.drawString(rx, y - 24.5 * mm, _fmt_chave(sale["chave_acesso"]))

    y -= 33 * mm

    # Destinatário
    c.rect(margin, y - 17 * mm, usable_w, 17 * mm)
    c.setFont("Helvetica-Bold", 7.5)
    c.drawString(margin + 3 * mm, y - 4.5 * mm, "DESTINATÁRIO / REMETENTE")
    c.setFont("Helvetica", 8)
    c.drawString(
        margin + 3 * mm,
        y - 9.5 * mm,
        f"{sale['dest_nome']} • CPF/CNPJ: {_fmt_doc(sale.get('dest_doc', '')) or 'N/I'} • UF: {sale.get('dest_uf', '')}",
    )
    c.drawString(
        margin + 3 * mm,
        y - 14 * mm,
        f"Endereço: {sale.get('dest_endereco') or 'Não informado'} {sale.get('dest_municipio') or ''}",
    )
    y -= 22 * mm

    # Impostos
    c.rect(margin, y - 19 * mm, usable_w, 19 * mm)
    c.setFont("Helvetica-Bold", 7.5)
    has_ibs_cbs = "<IBSCBS>" in (sale.get("xml_conteudo") or "")
    c.drawString(margin + 3 * mm, y - 4.5 * mm, "CÁLCULO DO IMPOSTO & PREVISÃO NT 2025.002 (IBS / CBS)" if has_ibs_cbs else "CÁLCULO DO IMPOSTO")
    c.setFont("Helvetica", 8)
    c.drawString(
        margin + 3 * mm,
        y - 9.5 * mm,
        f"Subtotal: {_brl(sale['subtotal'])} | Desconto: {_brl(sale['desconto'])} | Total NF-e: {_brl(sale['total'])}",
    )
    c.drawString(
        margin + 3 * mm,
        y - 14.5 * mm,
        (f"ICMS: {_brl(sale['total_icms'])} | PIS: {_brl(sale['total_pis'])} | COFINS: {_brl(sale['total_cofins'])} | IBS: {_brl(sale['total_ibs'])} | CBS: {_brl(sale['total_cbs'])} | IBPT: {_brl(sale['total_aprox_tributos'])}"
         if has_ibs_cbs else f"ICMS: {_brl(sale['total_icms'])} | PIS: {_brl(sale['total_pis'])} | COFINS: {_brl(sale['total_cofins'])} | IBPT: {_brl(sale['total_aprox_tributos'])}"),
    )
    y -= 25 * mm

    # Itens Header
    c.setFont("Helvetica-Bold", 7.5)
    c.drawString(margin, y, "DADOS DOS PRODUTOS / SERVIÇOS")
    y -= 4 * mm
    c.setFillColor(colors.HexColor("#f1f5f9"))
    c.rect(margin, y - 5.5 * mm, usable_w, 6 * mm, fill=1, stroke=1)
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 6.8)
    cols = [
        (margin + 2 * mm, "CÓD"),
        (margin + 24 * mm, "DESCRIÇÃO / GRADE"),
        (margin + 96 * mm, "NCM"),
        (margin + 114 * mm, "CST/CSOSN"),
        (margin + 132 * mm, "CFOP"),
        (margin + 144 * mm, "QTD"),
        (margin + 157 * mm, "V.UNIT"),
        (margin + 174 * mm, "TOTAL"),
    ]
    for cx, label in cols:
        c.drawString(cx, y - 3.8 * mm, label)
    y -= 7 * mm

    for it in items:
        if y < 22 * mm:
            c.showPage()
            y = height - 20 * mm
        grade = f" ({it['tamanho']}/{it['cor']})" if it.get("tamanho") else ""
        c.setFont("Helvetica", 6.8)
        c.drawString(margin + 2 * mm, y, str(it["codigo_interno"])[:12])
        c.drawString(margin + 24 * mm, y, f"{it['descricao']}{grade}"[:42])
        c.drawString(margin + 96 * mm, y, str(it["ncm"]))
        c.drawString(margin + 114 * mm, y, str(it["csosn_cst"]))
        c.drawString(margin + 132 * mm, y, str(it["cfop"]))
        c.drawString(margin + 144 * mm, y, f"{it['quantidade']:g}")
        c.drawString(margin + 157 * mm, y, _brl(it["valor_unitario"]))
        c.setFont("Helvetica-Bold", 6.8)
        c.drawString(margin + 174 * mm, y, _brl(it["valor_total"]))
        y -= 4.5 * mm

    c.showPage()
    c.save()
    return buf.getvalue()
