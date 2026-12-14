"""SEFAZ NF-e / NFC-e Layout 4.00 + NT 2025.002 (IBS/CBS) XML generator."""

from __future__ import annotations

from datetime import datetime
import re
from typing import Any
from xml.sax.saxutils import escape

from app.fiscal import ibs_cbs_applies


def _fmt(val: float, decimals: int = 2) -> str:
    return f"{float(val):.{decimals}f}"


def build_nfe_xml(
    config: dict[str, Any],
    sale_header: dict[str, Any],
    items: list[dict[str, Any]],
    payments: list[dict[str, Any]],
    cnf: str,
    dt: datetime | None = None,
) -> str:
    """Build a structured SEFAZ NF-e (55) or NFC-e (65) XML."""
    dt = dt or datetime.now()
    dh_emi = dt.strftime("%Y-%m-%dT%H:%M:%S-03:00")
    chave = sale_header["chave_acesso"]
    cdv = chave[-1]
    modelo = str(sale_header["modelo"])
    crt = int(config["crt"])
    include_ibs_cbs = ibs_cbs_applies(crt, dt.date())
    cnpj_emit = "".join(ch for ch in config["cnpj"] if ch.isdigit()).zfill(14)

    ind_pres = "1"  # Operação presencial
    tp_imp = "4" if modelo == "65" else "1"  # 4=DANFE NFC-e, 1=DANFE Retrato
    fin_nfe = "1"
    ind_final = "1"

    dest_xml = ""
    dest_doc = "".join(ch for ch in (sale_header.get("dest_doc") or "") if ch.isdigit())
    dest_nome = sale_header.get("dest_nome") or ""
    if modelo == "55" or dest_doc:
        tag_doc = f"<CNPJ>{dest_doc}</CNPJ>" if len(dest_doc) == 14 else (f"<CPF>{dest_doc}</CPF>" if len(dest_doc) == 11 else "")
        nome_val = dest_nome if int(config["ambiente"]) == 1 else "NF-E EMITIDA EM AMBIENTE DE HOMOLOGACAO - SEM VALOR FISCAL"
        ind_ie = "9"
        if len(dest_doc) == 14 and sale_header.get("dest_ie"):
            ind_ie = "1"
        dest_xml = f"""
    <dest>
      {tag_doc}
      <xNome>{escape(nome_val)}</xNome>
      <indIEDest>{ind_ie}</indIEDest>
    </dest>"""

    det_blocks: list[str] = []
    for item in items:
        cest_tag = f"\n        <CEST>{escape(item['cest'])}</CEST>" if item.get("cest") else ""
        item_discount_tag = f"<vDesc>{_fmt(item['desconto'])}</vDesc>" if float(item['desconto']) > 0 else ""
        gtin = item["gtin"] if item["gtin"] and item["gtin"] != "SEM GTIN" else "SEM GTIN"
        origem = item["origem"]
        csosn_cst = item["csosn_cst"]

        if crt in (1, 2):
            icms_inner = f"""<ICMSSN{csosn_cst if csosn_cst in ('102','103','300','400') else '102'}>
            <orig>{origem}</orig>
            <CSOSN>{csosn_cst}</CSOSN>
          </ICMSSN{csosn_cst if csosn_cst in ('102','103','300','400') else '102'}>"""
            if csosn_cst == "500":
                icms_inner = f"""<ICMSSN500>
            <orig>{origem}</orig>
            <CSOSN>500</CSOSN>
          </ICMSSN500>"""
            elif csosn_cst == "900":
                icms_inner = f"""<ICMSSN900>
            <orig>{origem}</orig>
            <CSOSN>900</CSOSN>
          </ICMSSN900>"""
        else:
            icms_inner = f"""<ICMS{csosn_cst if csosn_cst in ('00','20','40','60','90') else '00'}>
            <orig>{origem}</orig>
            <CST>{csosn_cst}</CST>
            <modBC>3</modBC>
            <vBC>{_fmt(item['base_icms'])}</vBC>
            <pICMS>{_fmt(item['aliq_icms'])}</pICMS>
            <vICMS>{_fmt(item['valor_icms'])}</vICMS>
          </ICMS{csosn_cst if csosn_cst in ('00','20','40','60','90') else '00'}>"""

        desc_grade = item["descricao"]
        if item.get("tamanho") or item.get("cor"):
            desc_grade = f"{desc_grade} ({item.get('tamanho','')}/{item.get('cor','')})".strip()
        if int(config["ambiente"]) == 2 and modelo == "65" and int(item["n_item"]) == 1:
            desc_grade = "NOTA FISCAL EMITIDA EM AMBIENTE DE HOMOLOGACAO - SEM VALOR FISCAL"

        ibs_cbs_xml = f"""
        <IBSCBS>
          <CST>{escape(item['cst_ibs_cbs'])}</CST>
          <cClassTrib>{escape(item['c_class_trib'])}</cClassTrib>
          <gIBSCBS>
            <vBC>{_fmt(item['valor_total'])}</vBC>
            <gIBSUF>
              <pIBSUF>{_fmt(item['aliq_ibs_uf'], 4)}</pIBSUF>
              <vIBSUF>{_fmt(item['valor_total'] * item['aliq_ibs_uf'] / 100.0)}</vIBSUF>
            </gIBSUF>
            <gIBSMun>
              <pIBSMun>{_fmt(item['aliq_ibs_mun'], 4)}</pIBSMun>
              <vIBSMun>{_fmt(item['valor_total'] * item['aliq_ibs_mun'] / 100.0)}</vIBSMun>
            </gIBSMun>
            <vIBS>{_fmt(item['valor_ibs'])}</vIBS>
            <gCBS>
              <pCBS>{_fmt(item['aliq_cbs'], 4)}</pCBS>
              <vCBS>{_fmt(item['valor_cbs'])}</vCBS>
            </gCBS>
          </gIBSCBS>
        </IBSCBS>""" if include_ibs_cbs else ""
        pis_cst = str(item['cst_pis'])
        cofins_cst = str(item['cst_cofins'])
        pis_xml = (f"<PISNT><CST>{pis_cst}</CST></PISNT>" if pis_cst in ("04", "05", "06", "07", "08", "09")
                   else f"<PISOutr><CST>{escape(pis_cst)}</CST><vBC>{_fmt(item['valor_total'])}</vBC><pPIS>{_fmt(item['aliq_pis'], 4)}</pPIS><vPIS>{_fmt(item['valor_pis'])}</vPIS></PISOutr>")
        cofins_xml = (f"<COFINSNT><CST>{cofins_cst}</CST></COFINSNT>" if cofins_cst in ("04", "05", "06", "07", "08", "09")
                      else f"<COFINSOutr><CST>{escape(cofins_cst)}</CST><vBC>{_fmt(item['valor_total'])}</vBC><pCOFINS>{_fmt(item['aliq_cofins'], 4)}</pCOFINS><vCOFINS>{_fmt(item['valor_cofins'])}</vCOFINS></COFINSOutr>")
        ipi_cst = str(config.get("cst_ipi_padrao") or "")
        ipi_enq = str(config.get("c_enq_ipi_padrao") or "")
        # SEFAZ rejects IPI in NFC-e (model 65) with cStat 742. Keep the
        # configured non-taxed IPI group for NF-e (model 55) only.
        ipi_xml = f"<IPI><cEnq>{escape(ipi_enq)}</cEnq><IPINT><CST>{escape(ipi_cst)}</CST></IPINT></IPI>" if modelo == "55" and (ipi_cst, ipi_enq) == ("53", "999") else ""
        det_blocks.append(f"""
    <det nItem="{item['n_item']}">
      <prod>
        <cProd>{escape(item['codigo_interno'])}</cProd>
        <cEAN>{escape(gtin)}</cEAN>
        <xProd>{escape(desc_grade)}</xProd>
        <NCM>{escape(item['ncm'])}</NCM>{cest_tag}
        <CFOP>{escape(item['cfop'])}</CFOP>
        <uCom>{escape(item['u_com'])}</uCom>
        <qCom>{_fmt(item['quantidade'], 4)}</qCom>
        <vUnCom>{_fmt(item['valor_unitario'], 4)}</vUnCom>
        <vProd>{_fmt(item['valor_total'] + item['desconto'])}</vProd>
        <cEANTrib>{escape(gtin)}</cEANTrib>
        <uTrib>{escape(item['u_com'])}</uTrib>
        <qTrib>{_fmt(item['quantidade'], 4)}</qTrib>
        <vUnTrib>{_fmt(item['valor_unitario'], 4)}</vUnTrib>
        {item_discount_tag}
        <indTot>1</indTot>
      </prod>
      <imposto>
        <vTotTrib>{_fmt(item['valor_aprox_tributos'])}</vTotTrib>
        <ICMS>
          {icms_inner}
        </ICMS>
        {ipi_xml}
        <PIS>{pis_xml}</PIS>
        <COFINS>{cofins_xml}</COFINS>
        {ibs_cbs_xml}
      </imposto>
    </det>""")

    pag_blocks = []
    for p in payments:
        # The PDV records these methods manually; there is no TEF integration.
        card_group = "<card><tpIntegra>2</tpIntegra></card>" if p["t_pag"] in ("03", "04", "17") else ""
        pag_blocks.append(f"""
      <detPag>
        <tPag>{escape(p['t_pag'])}</tPag>
        <vPag>{_fmt(p['valor'])}</vPag>
        {card_group}
      </detPag>""")

    supl_xml = ""
    if modelo == "65":
        if config["uf"].upper() == "SP":
            url_chave = (
                "https://www.homologacao.nfce.fazenda.sp.gov.br/consulta"
                if int(config["ambiente"]) == 2
                else "https://www.nfce.fazenda.sp.gov.br/consulta"
            )
        else:
            prefix = "homologacao." if int(config["ambiente"]) == 2 else ""
            url_chave = f"https://www.{prefix}nfce.fazenda.{config['uf'].lower()}.gov.br/consulta"
        supl_xml = f"""
  <infNFeSupl>
    <qrCode><![CDATA[{sale_header['qrcode_url']}]]></qrCode>
    <urlChave>{url_chave}</urlChave>
  </infNFeSupl>"""

    total_vbc = sum(i["base_icms"] for i in items)
    total_ibs_uf = sum(round(i["valor_total"] * i["aliq_ibs_uf"] / 100.0, 2) for i in items)
    total_ibs_mun = sum(round(i["valor_total"] * i["aliq_ibs_mun"] / 100.0, 2) for i in items)
    ibs_cbs_total_xml = f"""
      <IBSCBSTot>
        <vBCIBSCBS>{_fmt(sale_header['total'])}</vBCIBSCBS>
        <gIBS>
          <gIBSUF>
            <vDif>0.00</vDif>
            <vDevTrib>0.00</vDevTrib>
            <vIBSUF>{_fmt(total_ibs_uf)}</vIBSUF>
          </gIBSUF>
          <gIBSMun>
            <vDif>0.00</vDif>
            <vDevTrib>0.00</vDevTrib>
            <vIBSMun>{_fmt(total_ibs_mun)}</vIBSMun>
          </gIBSMun>
          <vIBS>{_fmt(sale_header['total_ibs'])}</vIBS>
          <vCredPres>0.00</vCredPres>
          <vCredPresCondSus>0.00</vCredPresCondSus>
        </gIBS>
        <gCBS>
          <vDif>0.00</vDif>
          <vDevTrib>0.00</vDevTrib>
          <vCBS>{_fmt(sale_header['total_cbs'])}</vCBS>
          <vCredPres>0.00</vCredPres>
          <vCredPresCondSus>0.00</vCredPresCondSus>
        </gCBS>
      </IBSCBSTot>""" if include_ibs_cbs else ""
    fiscal_note = (
        "PREVISAO FISCAL GERADA PELO MODAFISCAL ERP (NT 2025.002 IBS/CBS)."
        if include_ibs_cbs else "DOCUMENTO GERADO PELO MODAFISCAL ERP."
    )
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<NFe xmlns="http://www.portalfiscal.inf.br/nfe">
  <infNFe versao="4.00" Id="NFe{chave}">
    <ide>
      <cUF>{escape(config['cuf'])}</cUF>
      <cNF>{escape(cnf)}</cNF>
      <natOp>VENDA DE MERCADORIA DE VESTUARIO</natOp>
      <mod>{modelo}</mod>
      <serie>{sale_header['serie']}</serie>
      <nNF>{sale_header['numero']}</nNF>
      <dhEmi>{dh_emi}</dhEmi>
      <tpNF>1</tpNF>
      <idDest>{'2' if modelo == '55' and sale_header.get('dest_uf','SP') != config['uf'] else '1'}</idDest>
      <cMunFG>{escape(config['cmun'])}</cMunFG>
      <tpImp>{tp_imp}</tpImp>
      <tpEmis>1</tpEmis>
      <cDV>{cdv}</cDV>
      <tpAmb>{config['ambiente']}</tpAmb>
      <finNFe>{fin_nfe}</finNFe>
      <indFinal>{ind_final}</indFinal>
      <indPres>{ind_pres}</indPres>
      <procEmi>0</procEmi>
      <verProc>ModaFiscal-2026.1</verProc>
    </ide>
    <emit>
      <CNPJ>{cnpj_emit}</CNPJ>
      <xNome>{escape(config['razao_social'])}</xNome>
      <xFant>{escape(config['nome_fantasia'])}</xFant>
      <enderEmit>
        <xLgr>{escape(config['logradouro'])}</xLgr>
        <nro>{escape(config['numero'])}</nro>
        <xBairro>{escape(config['bairro'])}</xBairro>
        <cMun>{escape(config['cmun'])}</cMun>
        <xMun>{escape(config['municipio'])}</xMun>
        <UF>{escape(config['uf'])}</UF>
        <CEP>{escape(''.join(c for c in config['cep'] if c.isdigit()))}</CEP>
        <cPais>1058</cPais>
        <xPais>BRASIL</xPais>
      </enderEmit>
      <IE>{escape(''.join(c for c in config['ie'] if c.isdigit()))}</IE>
      <CRT>{crt}</CRT>
    </emit>{dest_xml}{''.join(det_blocks)}
    <total>
      <ICMSTot>
        <vBC>{_fmt(total_vbc)}</vBC>
        <vICMS>{_fmt(sale_header['total_icms'])}</vICMS>
        <vICMSDeson>0.00</vICMSDeson>
        <vFCP>0.00</vFCP>
        <vBCST>0.00</vBCST>
        <vST>0.00</vST>
        <vFCPST>0.00</vFCPST>
        <vFCPSTRet>0.00</vFCPSTRet>
        <vProd>{_fmt(sale_header['subtotal'])}</vProd>
        <vFrete>0.00</vFrete>
        <vSeg>0.00</vSeg>
        <vDesc>{_fmt(sale_header['desconto'])}</vDesc>
        <vII>0.00</vII>
        <vIPI>0.00</vIPI>
        <vIPIDevol>0.00</vIPIDevol>
        <vPIS>{_fmt(sale_header['total_pis'])}</vPIS>
        <vCOFINS>{_fmt(sale_header['total_cofins'])}</vCOFINS>
        <vOutro>0.00</vOutro>
        <vNF>{_fmt(sale_header['total'])}</vNF>
        <vTotTrib>{_fmt(sale_header['total_aprox_tributos'])}</vTotTrib>
      </ICMSTot>
      {ibs_cbs_total_xml}
    </total>
    <transp>
      <modFrete>9</modFrete>
    </transp>
    <pag>{''.join(pag_blocks)}
      <vTroco>{_fmt(sale_header['troco'])}</vTroco>
    </pag>
    <infAdic>
      <infCpl>{fiscal_note} Val. Aprox. Tributos R$ {_fmt(sale_header['total_aprox_tributos'])} (Fonte IBPT).</infCpl>
    </infAdic>
  </infNFe>{supl_xml}
</NFe>"""
    # SEFAZ rejects formatting whitespace (cStat 588). Compact before XMLDSig,
    # because changing whitespace inside infNFe after signing breaks the digest.
    return re.sub(r">\s+<", "><", xml.strip())
