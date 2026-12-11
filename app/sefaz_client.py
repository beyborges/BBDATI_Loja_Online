"""SEFAZ-SP NF-e / NFC-e 4.00 XMLDSig signer and SOAP 1.2 webservice client using A1 (.pfx) mTLS."""

from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import tempfile
import ssl
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from app.cert_manager import unprotect_cert_password
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.serialization.pkcs12 import load_key_and_certificates


SEFAZ_ENDPOINTS: dict[str, dict[str, dict[int, str]]] = {
    "SP": {
        "65": {
            2: "https://homologacao.nfce.fazenda.sp.gov.br/ws",
            1: "https://nfce.fazenda.sp.gov.br/ws",
        },
        "55": {
            2: "https://homologacao.nfe.fazenda.sp.gov.br/ws",
            1: "https://nfe.fazenda.sp.gov.br/ws",
        },
    }
}


def _compact_sefaz_message(xml: str) -> str:
    """Remove formatting between XML tags, rejected by SEFAZ as cStat 588."""
    return re.sub(r">\s+<", "><", xml.lstrip("\ufeff").strip())


def decode_cert_password(cert_password_enc: str, fallback_password: str = "") -> str:
    """Decrypt the server-protected certificate password or use provided fallback."""
    if fallback_password:
        return fallback_password
    if cert_password_enc and cert_password_enc.startswith(("dpapi:", "fernet:")):
        return unprotect_cert_password(cert_password_enc)
    return ""


def _load_a1(pfx_path: str, encrypted_password: str):
    password = decode_cert_password(encrypted_password)
    if not password:
        raise ValueError("Senha do certificado A1 indisponível neste servidor.")
    key, cert, chain = load_key_and_certificates(Path(pfx_path).read_bytes(), password.encode("utf-8"))
    if not isinstance(key, rsa.RSAPrivateKey) or cert is None:
        raise ValueError("O certificado A1 precisa conter uma chave privada RSA.")
    return key, cert, chain or []


def _linux_post_with_cert(url: str, soap_xml: str, pfx_path: str, encrypted_password: str) -> dict[str, Any]:
    """Send SOAP 1.2 over verified TLS with the A1 client certificate."""
    key, cert, chain = _load_a1(pfx_path, encrypted_password)
    cert_pem = cert.public_bytes(serialization.Encoding.PEM)
    cert_pem += b"".join(c.public_bytes(serialization.Encoding.PEM) for c in chain)
    key_pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    with tempfile.TemporaryDirectory(prefix="modafiscal_tls_") as tmp:
        cert_file = Path(tmp) / "cert.pem"
        key_file = Path(tmp) / "key.pem"
        cert_file.write_bytes(cert_pem)
        key_file.write_bytes(key_pem)
        os.chmod(cert_file, 0o600)
        os.chmod(key_file, 0o600)
        context = ssl.create_default_context()
        extra_ca_bundle = os.environ.get("MODAFISCAL_SEFAZ_CA_BUNDLE", "")
        if extra_ca_bundle:
            context.load_verify_locations(cafile=extra_ca_bundle)
        context.load_cert_chain(str(cert_file), str(key_file))
        request = urllib.request.Request(
            url, data=soap_xml.encode("utf-8"),
            headers={"Content-Type": "application/soap+xml; charset=utf-8"}, method="POST",
        )
        try:
            with urllib.request.urlopen(request, context=context, timeout=25) as response:
                return {"status_code": response.status, "body": response.read().decode("utf-8", errors="replace")}
        except urllib.error.HTTPError as exc:
            return {"status_code": exc.code, "body": exc.read().decode("utf-8", errors="replace")}


def _linux_sign_xml(xml_str: str, pfx_path: str, encrypted_password: str, chave_acesso: str) -> str:
    """Sign infNFe using the XMLDSig transforms required by NF-e 4.00."""
    from lxml import etree

    key, cert, _ = _load_a1(pfx_path, encrypted_password)
    parser = etree.XMLParser(resolve_entities=False, no_network=True, remove_blank_text=False)
    root = etree.fromstring(xml_str.encode("utf-8"), parser)
    inf_nodes = root.xpath("//*[local-name()='infNFe' and @Id=$ref]", ref=f"NFe{chave_acesso}")
    if len(inf_nodes) != 1:
        raise ValueError("infNFe não corresponde à chave de acesso.")
    inf_nfe = inf_nodes[0]
    # Detach before C14N: libxml2 can otherwise emit spurious xmlns="" on
    # descendants that inherit the NF-e default namespace from <NFe>.
    canonical_inf = etree.fromstring(etree.tostring(inf_nfe))
    digest = base64.b64encode(__import__("hashlib").sha1(etree.tostring(canonical_inf, method="c14n", exclusive=False, with_comments=False)).digest()).decode("ascii")
    ds = "http://www.w3.org/2000/09/xmldsig#"
    signature = etree.Element(f"{{{ds}}}Signature", nsmap={None: ds})
    info = etree.SubElement(signature, f"{{{ds}}}SignedInfo")
    etree.SubElement(info, f"{{{ds}}}CanonicalizationMethod", Algorithm="http://www.w3.org/TR/2001/REC-xml-c14n-20010315")
    etree.SubElement(info, f"{{{ds}}}SignatureMethod", Algorithm=f"{ds}rsa-sha1")
    reference = etree.SubElement(info, f"{{{ds}}}Reference", URI=f"#NFe{chave_acesso}")
    transforms = etree.SubElement(reference, f"{{{ds}}}Transforms")
    etree.SubElement(transforms, f"{{{ds}}}Transform", Algorithm=f"{ds}enveloped-signature")
    etree.SubElement(transforms, f"{{{ds}}}Transform", Algorithm="http://www.w3.org/TR/2001/REC-xml-c14n-20010315")
    etree.SubElement(reference, f"{{{ds}}}DigestMethod", Algorithm=f"{ds}sha1")
    etree.SubElement(reference, f"{{{ds}}}DigestValue").text = digest
    supplement = root.find("{http://www.portalfiscal.inf.br/nfe}infNFeSupl")
    if supplement is not None:
        root.insert(root.index(supplement) + 1, signature)
    else:
        root.append(signature)
    canonical_info = etree.fromstring(etree.tostring(info))
    signed_info = etree.tostring(canonical_info, method="c14n", exclusive=False, with_comments=False)
    etree.SubElement(signature, f"{{{ds}}}SignatureValue").text = base64.b64encode(key.sign(signed_info, padding.PKCS1v15(), hashes.SHA1())).decode("ascii")
    key_info = etree.SubElement(signature, f"{{{ds}}}KeyInfo")
    x509_data = etree.SubElement(key_info, f"{{{ds}}}X509Data")
    etree.SubElement(x509_data, f"{{{ds}}}X509Certificate").text = base64.b64encode(cert.public_bytes(serialization.Encoding.DER)).decode("ascii")
    return etree.tostring(root, encoding="unicode")


def _run_ps_with_cert(pfx_path: str, password: str, ps_body: str, extra_env: dict[str, str] | None = None) -> str:
    env = os.environ.copy()
    env["MODAFISCAL_CERT_PATH"] = pfx_path
    env["MODAFISCAL_CERT_PASS"] = password
    if extra_env:
        env.update(extra_env)

    proc = subprocess.run(
        ["powershell", "-NoProfile", "-Command", ps_body],
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=30,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"Falha na comunicação com SEFAZ: {err}")
    return proc.stdout.strip()


def check_sefaz_status_servico(
    pfx_path: str,
    cert_password_enc: str,
    cuf: str,
    uf: str,
    modelo: str,
    ambiente: int,
) -> dict[str, Any]:
    """Call SEFAZ NFeStatusServico4 using the active A1 certificate."""
    ws_base = SEFAZ_ENDPOINTS.get(uf.upper(), {}).get(str(modelo))
    if not ws_base or int(ambiente) not in ws_base:
        raise ValueError(f"Endpoint SEFAZ não mapeado para UF={uf}, Modelo={modelo}, Ambiente={ambiente}.")

    url = f"{ws_base[int(ambiente)]}/NFeStatusServico4.asmx"
    soap_xml = _compact_sefaz_message(f"""<?xml version="1.0" encoding="utf-8"?>
<soap12:Envelope xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:soap12="http://www.w3.org/2003/05/soap-envelope">
  <soap12:Body>
    <nfeDadosMsg xmlns="http://www.portalfiscal.inf.br/nfe/wsdl/NFeStatusServico4">
      <consStatServ versao="4.00" xmlns="http://www.portalfiscal.inf.br/nfe">
        <tpAmb>{int(ambiente)}</tpAmb>
        <cUF>{cuf}</cUF>
        <xServ>STATUS</xServ>
      </consStatServ>
    </nfeDadosMsg>
  </soap12:Body>
</soap12:Envelope>""")

    ps_script = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Net.Http
[System.Net.ServicePointManager]::SecurityProtocol = [System.Net.SecurityProtocolType]::Tls12
$certPath = $env:MODAFISCAL_CERT_PATH
$certPass = $env:MODAFISCAL_CERT_PASS
$url = $env:MODAFISCAL_WS_URL
$soap = $env:MODAFISCAL_SOAP_XML

$flags = [System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::UserKeySet
$cert = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2($certPath, $certPass, $flags)

$handler = New-Object System.Net.Http.HttpClientHandler
$handler.ClientCertificates.Add($cert) | Out-Null
$client = New-Object System.Net.Http.HttpClient($handler)
$client.Timeout = [TimeSpan]::FromSeconds(20)

$content = New-Object System.Net.Http.StringContent($soap, [System.Text.Encoding]::UTF8, "application/soap+xml")
try {
    $resp = $client.PostAsync($url, $content).GetAwaiter().GetResult()
} catch {
    $parts = @()
    $cause = $_.Exception
    while ($null -ne $cause) {
        $parts += ("{0}: {1}" -f $cause.GetType().Name, $cause.Message)
        $cause = $cause.InnerException
    }
    [Console]::Error.WriteLine("SEFAZ HTTP/TLS: " + ($parts -join " -> "))
    exit 1
}
$body = $resp.Content.ReadAsStringAsync().GetAwaiter().GetResult()
@{ status_code = [int]$resp.StatusCode; body = $body } | ConvertTo-Json -Compress
"""
    if os.name != "nt":
        res = _linux_post_with_cert(url, soap_xml, pfx_path, cert_password_enc)
        return {"http_status": res["status_code"], "endpoint": url, **_parse_sefaz_xml_response(res["body"])}

    raw_out = _run_ps_with_cert(
        pfx_path,
        decode_cert_password(cert_password_enc),
        ps_script,
        extra_env={"MODAFISCAL_WS_URL": url, "MODAFISCAL_SOAP_XML": soap_xml},
    )
    res = json.loads(raw_out)
    parsed = _parse_sefaz_xml_response(res["body"])
    return {
        "http_status": res["status_code"],
        "endpoint": url,
        **parsed,
    }


def sign_nfe_xml(xml_str: str, pfx_path: str, cert_password_enc: str, chave_acesso: str) -> str:
    """Sign <infNFe Id="NFe..."> inside an NFe/NFCe XML using XMLDSig RSA-SHA1 (SEFAZ 4.00)."""
    if os.name != "nt":
        return _linux_sign_xml(xml_str, pfx_path, cert_password_enc, chave_acesso)
    with tempfile.NamedTemporaryFile("w", suffix=".xml", encoding="utf-8", delete=False) as tmp_in:
        tmp_in.write(xml_str)
        in_path = tmp_in.name

    ps_script = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Security
$certPath = $env:MODAFISCAL_CERT_PATH
$certPass = $env:MODAFISCAL_CERT_PASS
$xmlPath = $env:MODAFISCAL_XML_IN
$refUri = "#" + $env:MODAFISCAL_REF_ID

$flags = [System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::Exportable
$cert = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2($certPath, $certPass, $flags)

$doc = New-Object System.Xml.XmlDocument
$doc.PreserveWhitespace = $true
$doc.Load($xmlPath)

$signedXml = New-Object System.Security.Cryptography.Xml.SignedXml($doc)
$signedXml.SigningKey = [System.Security.Cryptography.X509Certificates.RSACertificateExtensions]::GetRSAPrivateKey($cert)
$signedXml.SignedInfo.SignatureMethod = "http://www.w3.org/2000/09/xmldsig#rsa-sha1"
$signedXml.SignedInfo.CanonicalizationMethod = "http://www.w3.org/TR/2001/REC-xml-c14n-20010315"

$reference = New-Object System.Security.Cryptography.Xml.Reference
$reference.Uri = $refUri
$reference.DigestMethod = "http://www.w3.org/2000/09/xmldsig#sha1"
$reference.AddTransform((New-Object System.Security.Cryptography.Xml.XmlDsigEnvelopedSignatureTransform))
$reference.AddTransform((New-Object System.Security.Cryptography.Xml.XmlDsigC14NTransform))
$signedXml.AddReference($reference)

$keyInfo = New-Object System.Security.Cryptography.Xml.KeyInfo
$keyInfo.AddClause((New-Object System.Security.Cryptography.Xml.KeyInfoX509Data($cert)))
$signedXml.KeyInfo = $keyInfo

$signedXml.ComputeSignature()
$xmlSig = $signedXml.GetXml()

$nfeNode = $doc.DocumentElement
$imported = $doc.ImportNode($xmlSig, $true)
$supl = $nfeNode.SelectSingleNode("*[local-name()='infNFeSupl']")
if ($null -ne $supl) {
    $nfeNode.InsertAfter($imported, $supl) | Out-Null
} else {
    $nfeNode.AppendChild($imported) | Out-Null
}

$doc.OuterXml
"""
    try:
        signed_xml = _run_ps_with_cert(
            pfx_path,
            decode_cert_password(cert_password_enc),
            ps_script,
            extra_env={"MODAFISCAL_XML_IN": in_path, "MODAFISCAL_REF_ID": f"NFe{chave_acesso}"},
        )
        return signed_xml
    finally:
        Path(in_path).unlink(missing_ok=True)


def transmit_nfe_sefaz(
    signed_xml: str,
    pfx_path: str,
    cert_password_enc: str,
    uf: str,
    modelo: str,
    ambiente: int,
    id_lote: str,
) -> dict[str, Any]:
    """Transmit a signed NF-e / NFC-e XML synchronously to SEFAZ NFeAutorizacao4."""
    ws_base = SEFAZ_ENDPOINTS.get(uf.upper(), {}).get(str(modelo))
    if not ws_base or int(ambiente) not in ws_base:
        raise ValueError(f"Endpoint SEFAZ não mapeado para UF={uf}, Modelo={modelo}, Ambiente={ambiente}.")

    url = f"{ws_base[int(ambiente)]}/NFeAutorizacao4.asmx"
    clean_nfe = signed_xml.lstrip("\ufeff")
    if clean_nfe.startswith("<?xml"):
        clean_nfe = clean_nfe.split("?>", 1)[1].lstrip()

    soap_xml = _compact_sefaz_message(f"""<?xml version="1.0" encoding="utf-8"?>
<soap12:Envelope xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance" xmlns:xsd="http://www.w3.org/2001/XMLSchema" xmlns:soap12="http://www.w3.org/2003/05/soap-envelope">
  <soap12:Body>
    <nfeDadosMsg xmlns="http://www.portalfiscal.inf.br/nfe/wsdl/NFeAutorizacao4">
      <enviNFe versao="4.00" xmlns="http://www.portalfiscal.inf.br/nfe">
        <idLote>{id_lote}</idLote>
        <indSinc>1</indSinc>
        {clean_nfe}
      </enviNFe>
    </nfeDadosMsg>
  </soap12:Body>
</soap12:Envelope>""")

    if os.name != "nt":
        res = _linux_post_with_cert(url, soap_xml, pfx_path, cert_password_enc)
        return {"http_status": res["status_code"], "endpoint": url, "raw_response": res["body"], **_parse_sefaz_xml_response(res["body"])}

    with tempfile.NamedTemporaryFile("w", suffix=".xml", encoding="utf-8", delete=False) as tmp_soap:
        tmp_soap.write(soap_xml)
        soap_path = tmp_soap.name

    ps_script = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Net.Http
[System.Net.ServicePointManager]::SecurityProtocol = [System.Net.SecurityProtocolType]::Tls12
$certPath = $env:MODAFISCAL_CERT_PATH
$certPass = $env:MODAFISCAL_CERT_PASS
$url = $env:MODAFISCAL_WS_URL
$soap = [System.IO.File]::ReadAllText($env:MODAFISCAL_SOAP_PATH, [System.Text.Encoding]::UTF8)

$flags = [System.Security.Cryptography.X509Certificates.X509KeyStorageFlags]::UserKeySet
$cert = New-Object System.Security.Cryptography.X509Certificates.X509Certificate2($certPath, $certPass, $flags)

$handler = New-Object System.Net.Http.HttpClientHandler
$handler.ClientCertificates.Add($cert) | Out-Null
$client = New-Object System.Net.Http.HttpClient($handler)
$client.Timeout = [TimeSpan]::FromSeconds(25)

$content = New-Object System.Net.Http.StringContent($soap, [System.Text.Encoding]::UTF8, "application/soap+xml")
try {
    $resp = $client.PostAsync($url, $content).GetAwaiter().GetResult()
} catch {
    $parts = @()
    $cause = $_.Exception
    while ($null -ne $cause) {
        $parts += ("{0}: {1}" -f $cause.GetType().Name, $cause.Message)
        $cause = $cause.InnerException
    }
    [Console]::Error.WriteLine("SEFAZ HTTP/TLS: " + ($parts -join " -> "))
    exit 1
}
$body = $resp.Content.ReadAsStringAsync().GetAwaiter().GetResult()
@{ status_code = [int]$resp.StatusCode; body = $body } | ConvertTo-Json -Compress
"""
    try:
        raw_out = _run_ps_with_cert(
            pfx_path,
            decode_cert_password(cert_password_enc),
            ps_script,
            extra_env={"MODAFISCAL_WS_URL": url, "MODAFISCAL_SOAP_PATH": soap_path},
        )
        res = json.loads(raw_out)
        parsed = _parse_sefaz_xml_response(res["body"])
        return {
            "http_status": res["status_code"],
            "endpoint": url,
            "raw_response": res["body"],
            **parsed,
        }
    finally:
        Path(soap_path).unlink(missing_ok=True)


def _parse_sefaz_xml_response(xml_body: str) -> dict[str, Any]:
    """Extract cStat, xMotivo, nProt, dhRecbto from SEFAZ SOAP XML response."""
    result: dict[str, Any] = {"cStat": "", "xMotivo": "", "nProt": "", "dhRecbto": ""}
    try:
        root = ET.fromstring(xml_body)
        # Prefer protNFe/infProt if present (inner authorization status)
        inf_prot = None
        for elem in root.iter():
            tag = elem.tag.split("}")[-1]
            if tag == "infProt":
                inf_prot = elem
                break
        target = inf_prot if inf_prot is not None else root
        for elem in target.iter():
            tag = elem.tag.split("}")[-1]
            if tag in result and not result[tag] and elem.text:
                result[tag] = elem.text.strip()
        # Fallback cStat/xMotivo from outer retEnviNFe if infProt didn't have them
        if not result["cStat"]:
            for elem in root.iter():
                tag = elem.tag.split("}")[-1]
                if tag in ("cStat", "xMotivo", "dhRecbto") and not result[tag] and elem.text:
                    result[tag] = elem.text.strip()
    except ET.ParseError:
        result["xMotivo"] = xml_body[:300]
    return result
