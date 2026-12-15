import { apiFetch, apiUrl, brl, escapeHtml, formatChave, formatCnpj, renderQrSvg, showToast } from "../api.js";
import { WinMsg, printElementInIframe } from "../ui_patterns.js?v=20261212padroes3";

async function fetchSalePdfFile(sale) {
  if (window.__MODAFISCAL_DEMO__) {
    const { buildDemoSalePdf } = await import("../demo-pdf.js?v=20261211share1");
    const blob = buildDemoSalePdf(sale);
    const filename = `Previa_Cupom_${String(sale.numero).padStart(6, "0")}.pdf`;
    return { blob, filename, file: new File([blob], filename, { type: "application/pdf" }) };
  }
  const res = await fetch(apiUrl(`/api/sales/${sale.id}/pdf`), {
    credentials: "same-origin",
  });
  if (!res.ok) {
    throw new Error("Não foi possível gerar o PDF do documento fiscal.");
  }
  const blob = await res.blob();
  const prefix = String(sale.modelo) === "65" ? "NFCe" : "NFe";
  const filename = `${prefix}_${sale.chave_acesso}.pdf`;
  return { blob, filename, file: new File([blob], filename, { type: "application/pdf" }) };
}

function triggerBlobDownload(blob, filename) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 4000);
}

export async function downloadSalePdf(saleId) {
  try {
    const sale = await apiFetch(`/api/sales/${saleId}`);
    const { blob, filename } = await fetchSalePdfFile(sale);
    triggerBlobDownload(blob, filename);
    showToast(`PDF ${filename} gerado com sucesso!`, "success");
  } catch (err) {
    showToast(err.message, "error");
  }
}

function normalizeWhatsAppBrazil(raw) {
  let digits = String(raw || "").replace(/\D/g, "");
  if (digits.startsWith("00")) digits = digits.slice(2);
  if (digits.startsWith("0") && digits.length >= 11) digits = digits.slice(1);
  if (digits.length === 10 || digits.length === 11) {
    digits = `55${digits}`;
  }
  return digits;
}

function buildWhatsAppMessage(sale) {
  const isPreview = window.__MODAFISCAL_DEMO__ || sale.status === "PREVISAO_EMITIDA";
  const docLabel = isPreview ? "Prévia de cupom (sem valor fiscal)" : String(sale.modelo) === "65" ? "NFC-e (Cupom Fiscal)" : "NF-e";
  const itensTxt = (sale.items || [])
    .slice(0, 6)
    .map(
      (i) =>
        `• ${i.quantidade}x ${i.descricao}${i.tamanho ? ` (${i.tamanho}/${i.cor})` : ""} — ${brl(i.valor_total)}`
    )
    .join("\n");
  const extra = (sale.items || []).length > 6 ? `\n... +${sale.items.length - 6} item(ns)` : "";
  return (
    `Olá! Segue ${isPreview ? "a prévia" : "o comprovante"} da sua compra na *${sale.emitente.nome_fantasia}*:\n\n` +
    `*Documento:* ${docLabel} nº ${String(sale.numero).padStart(6, "0")} (Série ${String(sale.serie).padStart(3, "0")})\n` +
    `*Total:* ${brl(sale.total)}\n` +
    `*Itens:*\n${itensTxt}${extra}\n\n` +
    (isPreview ? "" : `*Chave de Acesso:*\n${formatChave(sale.chave_acesso)}\n\n`) +
    `Segue em anexo o PDF ${isPreview ? "da prévia, sem valor fiscal" : "do documento fiscal"}.`
  );
}

export async function openWhatsAppSendModal(saleId, fiscalNotice = null) {
  const modalRoot = document.getElementById("modal-root");
  modalRoot.innerHTML = `
    <div class="modal-backdrop">
      <div class="modal-box" style="max-width:460px;">
        <div class="modal-body" style="text-align:center;padding:32px;">Preparando envio via WhatsApp...</div>
      </div>
    </div>`;

  let sale;
  try {
    sale = await apiFetch(`/api/sales/${saleId}`);
  } catch (err) {
    modalRoot.innerHTML = "";
    showToast(err.message, "error");
    return;
  }

  const docLabel = window.__MODAFISCAL_DEMO__ ? "prévia do cupom" : String(sale.modelo) === "65" ? "NFC-e 65" : "NF-e 55";
  const defaultMsg = buildWhatsAppMessage(sale);
  const canSharePdf = Boolean(navigator.share && navigator.canShare?.({ files: [new File(["pdf"], "cupom.pdf", { type: "application/pdf" })] }));
  const isMobileDevice = /Android|iPhone|iPad|iPod/i.test(navigator.userAgent || "") || (navigator.maxTouchPoints > 1 && window.innerWidth <= 900);
  const defaultChannel = canSharePdf && isMobileDevice ? "app" : "web";

  modalRoot.innerHTML = `
    <div class="modal-backdrop whatsapp-modal-backdrop" id="wa-modal-backdrop">
      <div class="modal-box whatsapp-modal-box" style="max-width:520px;">
        <div class="modal-head">
          <div>
            <strong>Enviar ${docLabel} nº ${String(sale.numero).padStart(6, "0")} por WhatsApp</strong>
          </div>
          <button class="btn btn-outline btn-sm" id="wa-close">Fechar</button>
        </div>
        <form id="wa-form">
          <div class="modal-body">
            ${fiscalNotice ? `<div class="alert ${fiscalNotice.authorized ? "alert-success" : "alert-warn"}" role="status"><strong>${fiscalNotice.authorized ? "Autorizada pela SEFAZ" : "Venda salva como prévia, sem autorização SEFAZ"}</strong><br>${escapeHtml(fiscalNotice.message)}</div>` : ""}
            <div class="alert alert-info">
              ${window.__MODAFISCAL_DEMO__ ? "Esta é uma prévia de demonstração sem valor fiscal. " : ""}
              Informe o celular do cliente para abrir a conversa no WhatsApp com o comprovante, ou escolha compartilhar o PDF no celular.
            </div>

            <div class="grid-2">
              <div class="form-group" id="wa-phone-group" style="${defaultChannel === "app" ? "display:none;" : ""}">
                <label for="wa-phone">Número do WhatsApp (com DDD) *</label>
                <input id="wa-phone" class="mono" type="text" inputmode="numeric" placeholder="(11) 99999-8888" autocomplete="tel" ${defaultChannel === "web" ? "required" : ""} />
                <div class="form-hint">Celular do consumidor com DDD para enviar pelo WhatsApp.</div>
              </div>
              <div class="form-group">
                <label for="wa-channel">Canal de Envio</label>
                <select id="wa-channel">
                  <option value="web" ${defaultChannel === "web" ? "selected" : ""}>Abrir conversa pelo número</option>
                  ${canSharePdf ? `<option value="app" ${defaultChannel === "app" ? "selected" : ""}>Compartilhar PDF no celular</option>` : ""}
                </select>
                <div class="form-hint">O envio é concluído no WhatsApp pelo usuário.</div>
              </div>
            </div>

            <div class="form-group" style="margin-bottom:0;">
              <label for="wa-msg">Mensagem que acompanhará o PDF</label>
              <textarea id="wa-msg" rows="7" style="font-size:12.5px;">${escapeHtml(defaultMsg)}</textarea>
            </div>

            <div id="wa-status" style="margin-top:12px;"></div>
          </div>
          <div class="modal-foot">
            <button type="button" class="btn btn-outline" id="wa-cancel">Cancelar</button>
            <button type="button" class="btn btn-outline" id="wa-print">Imprimir</button>
            <button type="submit" class="btn btn-emerald" id="wa-submit">${defaultChannel === "app" ? "Gerar e Compartilhar PDF" : "Gerar PDF e Abrir WhatsApp"}</button>
          </div>
        </form>
      </div>
    </div>
  `;

  const closeModal = () => (modalRoot.innerHTML = "");
  modalRoot.querySelector("#wa-close").addEventListener("click", closeModal);
  modalRoot.querySelector("#wa-cancel").addEventListener("click", closeModal);
  modalRoot.querySelector("#wa-print").addEventListener("click", () => {
    renderModal(modalRoot, sale);
    const printable = modalRoot.querySelector("#printable-danfe");
    const isNfce = String(sale.modelo) === "65";
    printElementInIframe(printable, {
      title: isNfce ? `DANFE NFC-e #${sale.numero}` : `DANFE NF-e #${sale.numero}`,
      pageCss: isNfce ? "@page { size: 80mm auto; margin: 4mm; }" : "@page { size: A4; margin: 10mm; }",
    });
  });
  modalRoot.querySelector("#wa-modal-backdrop").addEventListener("click", (e) => {
    if (e.target.id === "wa-modal-backdrop") closeModal();
  });

  const phoneInput = modalRoot.querySelector("#wa-phone");
  const channelInput = modalRoot.querySelector("#wa-channel");
  if (defaultChannel === "web") {
    phoneInput.focus();
  }
  channelInput.addEventListener("change", () => {
    phoneInput.required = channelInput.value === "web";
    modalRoot.querySelector("#wa-phone-group").style.display = channelInput.value === "app" ? "none" : "";
    modalRoot.querySelector("#wa-submit").textContent = channelInput.value === "app"
      ? "Gerar e Compartilhar PDF"
      : "Gerar PDF e Abrir WhatsApp";
    if (channelInput.value === "web") phoneInput.focus();
  });

  modalRoot.querySelector("#wa-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const channel = channelInput.value;
    const phoneDigits = normalizeWhatsAppBrazil(phoneInput.value);
    if (channel === "web" && (phoneDigits.length < 12 || phoneDigits.length > 13)) {
      showToast("Informe um número de celular válido com DDD (10 ou 11 dígitos).", "error");
      phoneInput.focus();
      return;
    }

    const submitBtn = modalRoot.querySelector("#wa-submit");
    const statusBox = modalRoot.querySelector("#wa-status");
    const customMsg = modalRoot.querySelector("#wa-msg").value;

    submitBtn.disabled = true;
    submitBtn.textContent = "Gerando PDF...";

    try {
      const { blob, filename, file } = await fetchSalePdfFile(sale);

      if (channel === "app") {
        try {
          await navigator.share({
            files: [file],
            title: `${docLabel} - ${sale.emitente.nome_fantasia}`,
            text: customMsg,
          });
          showToast("PDF compartilhado com o aplicativo escolhido.", "success");
          closeModal();
          return;
        } catch (shareErr) {
          if (shareErr?.name === "AbortError") {
            return;
          }
          triggerBlobDownload(blob, filename);
          statusBox.innerHTML = `<div class="alert alert-warn">Não foi possível abrir o compartilhamento. O PDF foi baixado; abra o WhatsApp e anexe o arquivo ${escapeHtml(filename)}.</div>`;
          return;
        }
      }

      // Browsers cannot attach a local file to a WhatsApp Web conversation automatically.
      triggerBlobDownload(blob, filename);
      const waUrl = `https://wa.me/${phoneDigits}?text=${encodeURIComponent(customMsg)}`;
      window.open(waUrl, "_blank", "noopener");

      statusBox.innerHTML = `
        <div class="alert alert-success" style="margin-bottom:0;">
          <strong>PDF ${escapeHtml(filename)} baixado.</strong><br/>
          <a href="${waUrl}" target="_blank" rel="noopener noreferrer">Abrir conversa +${escapeHtml(phoneDigits)}</a>, anexar o PDF baixado e tocar em enviar.
        </div>
      `;
      showToast("PDF gerado. Anexe o arquivo na conversa do WhatsApp.", "success");
    } catch (err) {
      showToast(err.message || "Erro ao gerar PDF para WhatsApp.", "error");
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = channelInput.value === "app" ? "Gerar e Compartilhar PDF" : "Gerar PDF e Abrir WhatsApp";
    }
  });
}

export async function transmitSaleToSefaz(saleId, onDone) {
  let certPassword = "";
  try {
    const cfg = await apiFetch("/api/fiscal/config");
    if (!cfg.has_certificate) {
      showToast("Instale o Certificado Digital A1 em 'Emitente & Regime' primeiro.", "error");
      return;
    }
    if (!cfg.has_cert_password) {
      certPassword =
        (await WinMsg.prompt("Informe a senha do Certificado A1 para assinar e transmitir na SEFAZ:", {
          title: "Certificado Digital A1",
          inputType: "password",
        })) || "";
      if (!certPassword) return;
    }
  } catch (err) {
    showToast(err.message, "error");
    return;
  }

  try {
    showToast("Assinando XML e transmitindo para SEFAZ...", "info");
    const res = await apiFetch(`/api/sales/${saleId}/transmit`, {
      method: "POST",
      body: JSON.stringify({ cert_password: certPassword }),
    });
    if (res.authorized) {
      showToast(`Autorizada na SEFAZ! Protocolo ${res.nProt || "-"}`, "success");
    } else {
      showToast(`Retorno SEFAZ cStat ${res.cStat}: ${res.xMotivo}`, "error");
    }
    if (onDone) onDone(res);
  } catch (err) {
    showToast(err.message, "error");
  }
}

export async function openFiscalDocumentModal(saleId) {
  const modalRoot = document.getElementById("modal-root");
  modalRoot.innerHTML = `
    <div class="modal-backdrop">
      <div class="modal-box" style="max-width:480px;">
        <div class="modal-body" style="text-align:center;padding:36px;">Carregando documento fiscal...</div>
      </div>
    </div>`;

  try {
    const sale = await apiFetch(`/api/sales/${saleId}`);
    renderModal(modalRoot, sale);
  } catch (err) {
    modalRoot.innerHTML = "";
    WinMsg.error(err.message);
  }
}

function renderModal(modalRoot, sale) {
  let activeTab = "danfe";
  const isNfce = sale.modelo === "65";
  const isAuthorized = sale.status === "AUTORIZADA" || sale.status === "AUTORIZADA_HOMOLOG";

  const draw = () => {
    modalRoot.innerHTML = `
      <div class="modal-backdrop" id="doc-modal-backdrop">
        <div class="modal-box">
          <div class="modal-head">
            <div>
              <strong>${isAuthorized ? "Documento" : "Prévia"} ${isNfce ? "NFC-e (Modelo 65)" : "NF-e (Modelo 55)"}</strong>
              <span class="badge ${sale.status === "CANCELADA" ? "badge-danger" : sale.status.startsWith("AUTORIZADA") ? "badge-success" : "badge-warn"}" style="margin-left:8px;">
                ${sale.status === "CANCELADA" ? "CANCELADA" : sale.status.startsWith("AUTORIZADA") ? "AUTORIZADA SEFAZ" : "PRÉVIA / NÃO TRANSMITIDA"}
              </span>
            </div>
            <button class="btn btn-outline btn-sm" id="doc-close">Fechar</button>
          </div>
          <div class="modal-body">
            <div class="tabs">
              <button class="tab-btn ${activeTab === "danfe" ? "active" : ""}" data-tab="danfe">
                ${isNfce ? `${isAuthorized ? "Cupom" : "Prévia"} Térmica 80mm` : `${isAuthorized ? "Documento" : "Prévia"} Retrato (NF-e 55)`}
              </button>
              <button class="tab-btn ${activeTab === "xml" ? "active" : ""}" data-tab="xml">
                XML Layout 4.00 + NT 2025.002 (IBS/CBS)
              </button>
            </div>
            <div id="printable-danfe">
              ${activeTab === "danfe" ? (isNfce ? buildNfceHtml(sale) : buildNfeHtml(sale)) : buildXmlHtml(sale)}
            </div>
          </div>
          <div class="modal-foot">
            <a class="btn btn-outline" href="${apiUrl(`/api/sales/${sale.id}/xml`)}" target="_blank" id="doc-dl-xml">Baixar XML</a>
            <button type="button" class="btn btn-outline" id="doc-dl-pdf">Baixar PDF</button>
            ${
              sale.status === "PREVISAO_EMITIDA"
                ? `<button type="button" class="btn btn-primary" id="doc-transmit">Transmitir SEFAZ</button>`
                : ""
            }
            <button type="button" class="btn btn-emerald" id="doc-whatsapp">Enviar WhatsApp</button>
            <button class="btn btn-primary" id="doc-print">Imprimir ${isAuthorized ? "Documento" : "Prévia"}</button>
          </div>
        </div>
      </div>
    `;

    modalRoot.querySelector("#doc-close").addEventListener("click", () => (modalRoot.innerHTML = ""));
    modalRoot.querySelector("#doc-modal-backdrop").addEventListener("click", (e) => {
      if (e.target.id === "doc-modal-backdrop") modalRoot.innerHTML = "";
    });
    modalRoot.querySelectorAll(".tab-btn").forEach((b) =>
      b.addEventListener("click", () => {
        activeTab = b.dataset.tab;
        draw();
      })
    );
    modalRoot.querySelector("#doc-dl-xml").addEventListener("click", async (event) => {
      if (!window.__MODAFISCAL_DEMO__) return;
      event.preventDefault();
      const xml = await apiFetch(`/api/sales/${sale.id}/xml`);
      triggerBlobDownload(new Blob([xml], { type: "application/xml" }), `Previa_${sale.chave_acesso}.xml`);
    });
    modalRoot.querySelector("#doc-dl-pdf").addEventListener("click", () => downloadSalePdf(sale.id));
    modalRoot.querySelector("#doc-transmit")?.addEventListener("click", () =>
      transmitSaleToSefaz(sale.id, (res) => {
        if (res?.sale) renderModal(modalRoot, res.sale);
      })
    );
    modalRoot.querySelector("#doc-whatsapp").addEventListener("click", () => openWhatsAppSendModal(sale.id));
    modalRoot.querySelector("#doc-print").addEventListener("click", () => {
      const printable = modalRoot.querySelector("#printable-danfe");
      printElementInIframe(printable, {
        title: isNfce ? `DANFE NFC-e #${sale.numero}` : `DANFE NF-e #${sale.numero}`,
        pageCss: isNfce ? "@page { size: 80mm auto; margin: 4mm; }" : "@page { size: A4; margin: 10mm; }",
      });
    });
  };

  draw();
}

function buildNfceHtml(sale) {
  const e = sale.emitente;
  const qrSvg = renderQrSvg(sale.qrcode_url || sale.chave_acesso, 128);
  const isAuth = sale.status === "AUTORIZADA_HOMOLOG" || sale.status === "AUTORIZADA";
  return `
    <div class="danfe-nfce-paper">
      <div class="center bold" style="font-size:12.5px;">${escapeHtml(e.razao_social)}</div>
      <div class="center">${escapeHtml(e.nome_fantasia)}</div>
      <div class="center">CNPJ: ${formatCnpj(e.cnpj)} • IE: ${escapeHtml(e.ie)}</div>
      <div class="center">${escapeHtml(e.logradouro)}, ${escapeHtml(e.numero)} - ${escapeHtml(e.bairro)}</div>
      <div class="center">${escapeHtml(e.municipio)}/${escapeHtml(e.uf)} • CEP ${escapeHtml(e.cep)}</div>
      <div class="sep"></div>
      <div class="center bold">${isAuth ? "DOCUMENTO AUXILIAR DA NOTA FISCAL DE CONSUMIDOR ELETRÔNICA" : "PRÉVIA DE NFC-e — NÃO TRANSMITIDA À SEFAZ"}</div>
      <div class="center" style="font-size:10px;">${isAuth ? (sale.ambiente === 2 ? "EMITIDA EM AMBIENTE DE HOMOLOGAÇÃO — SEM VALOR FISCAL" : "AUTORIZADA PELA SEFAZ") : "SIMULAÇÃO FISCAL — SEM AUTORIZAÇÃO SEFAZ / SEM VALOR FISCAL"}</div>
      ${sale.status === "CANCELADA" ? `<div class="center bold" style="color:#dc2626;margin-top:4px;">*** DOCUMENTO CANCELADO ***</div>` : ""}
      <div class="sep"></div>
      <div class="bold" style="font-size:10px;"># | CÓD | DESCRIÇÃO | QTD x VL UNIT | TOTAL</div>
      ${sale.items
        .map(
          (it) => `
        <div style="margin-top:5px;">
          <div>${String(it.n_item).padStart(3, "0")} ${escapeHtml(it.codigo_interno)} ${escapeHtml(it.descricao)}${it.tamanho ? ` (${escapeHtml(it.tamanho)}/${escapeHtml(it.cor)})` : ""}</div>
          <div class="row" style="font-size:10px;">
            <span>NCM ${escapeHtml(it.ncm)} | CFOP ${escapeHtml(it.cfop)} | ${escapeHtml(it.quantidade)} ${escapeHtml(it.u_com)} x ${brl(it.valor_unitario)}</span>
            <span class="bold">${brl(it.valor_total)}</span>
          </div>
          <div style="font-size:9.5px;color:#4b5563;">
            CSOSN/CST ${escapeHtml(it.csosn_cst)} | IBS/CBS (${escapeHtml(it.cst_ibs_cbs)}/${escapeHtml(it.c_class_trib)}): ${brl(it.valor_ibs + it.valor_cbs)}
          </div>
        </div>`
        )
        .join("")}
      <div class="sep"></div>
      <div class="row"><span>Qtd. total de itens</span><span>${sale.items.reduce((acc, i) => acc + i.quantidade, 0)}</span></div>
      <div class="row"><span>Subtotal</span><span>${brl(sale.subtotal)}</span></div>
      <div class="row"><span>Descontos</span><span>- ${brl(sale.desconto)}</span></div>
      <div class="row bold" style="font-size:13px;margin-top:2px;"><span>VALOR A PAGAR</span><span>${brl(sale.total)}</span></div>
      <div class="sep"></div>
      <div class="bold">FORMA DE PAGAMENTO</div>
      ${sale.payments.map((p) => `<div class="row"><span>${escapeHtml(p.descricao_pag)}</span><span>${brl(p.valor)}</span></div>`).join("")}
      <div class="row"><span>Troco</span><span>${brl(sale.troco)}</span></div>
      <div class="sep"></div>
      <div class="center bold">CONSUMIDOR</div>
      <div class="center">${sale.dest_doc ? `${escapeHtml(sale.dest_nome)} (${formatCnpj(sale.dest_doc)})` : "CONSUMIDOR NÃO IDENTIFICADO"}</div>
      <div class="sep"></div>
      <div class="center bold">NFC-e nº ${String(sale.numero).padStart(6, "0")} • Série ${String(sale.serie).padStart(3, "0")}</div>
      <div class="center">Emissão: ${escapeHtml(sale.created_at)}</div>
      <div class="center">Protocolo SEFAZ: ${escapeHtml(sale.protocolo || "não autorizado")}</div>
      <div class="center" style="margin-top:6px;word-break:break-all;font-size:10px;">
        <strong>Chave de Acesso:</strong><br/>${formatChave(sale.chave_acesso)}
      </div>
      <div class="center" style="margin:10px 0;">${qrSvg}</div>
      <div class="sep"></div>
      <div class="center" style="font-size:9.5px;">
        Tributos Aprox. (Lei 12.741/2012): ${brl(sale.total_aprox_tributos)}<br/>
        Previsão NT 2025.002 — IBS: ${brl(sale.total_ibs)} | CBS: ${brl(sale.total_cbs)}
      </div>
    </div>
  `;
}

function buildNfeHtml(sale) {
  const e = sale.emitente;
  return `
    <div class="danfe-nfe-paper">
      <div class="danfe-nfe-grid">
        <div class="danfe-box">
          <div class="danfe-box-label">Identificação do Emitente</div>
          <div style="font-weight:700;font-size:13px;">${escapeHtml(e.razao_social)}</div>
          <div>${escapeHtml(e.logradouro)}, ${escapeHtml(e.numero)} - ${escapeHtml(e.bairro)} - ${escapeHtml(e.municipio)}/${escapeHtml(e.uf)}</div>
          <div>CNPJ: ${formatCnpj(e.cnpj)} • IE: ${escapeHtml(e.ie)}</div>
        </div>
        <div class="danfe-box">
          <div class="danfe-box-label">Prévia NF-e (Modelo 55) — Sem autorização SEFAZ</div>
          <div><strong>Nº ${String(sale.numero).padStart(6, "0")}</strong> • Série ${String(sale.serie).padStart(3, "0")} • Emissão: ${escapeHtml(sale.created_at)}</div>
          <div>Protocolo SEFAZ: ${escapeHtml(sale.protocolo || "não autorizado")}</div>
          <div class="mono" style="font-size:10px;margin-top:4px;">Chave: ${formatChave(sale.chave_acesso)}</div>
        </div>
      </div>

      <div class="danfe-box" style="margin-bottom:10px;">
        <div class="danfe-box-label">Destinatário / Remetente</div>
        <div><strong>${escapeHtml(sale.dest_nome)}</strong> • CPF/CNPJ: ${formatCnpj(sale.dest_doc) || "N/I"} • UF: ${escapeHtml(sale.dest_uf)}</div>
        <div>${escapeHtml(sale.dest_endereco || "Endereço não informado")} ${sale.dest_municipio ? `• ${escapeHtml(sale.dest_municipio)}` : ""}</div>
      </div>

      <div class="danfe-nfe-grid">
        <div class="danfe-box">
          <div class="danfe-box-label">Cálculo do Imposto (Regime Atual)</div>
          <div>ICMS: ${brl(sale.total_icms)} • PIS: ${brl(sale.total_pis)} • COFINS: ${brl(sale.total_cofins)}</div>
          <div>Valor Total Produtos: ${brl(sale.subtotal)} • Desconto: ${brl(sale.desconto)} • <strong>Total NF-e: ${brl(sale.total)}</strong></div>
        </div>
        <div class="danfe-box">
          <div class="danfe-box-label">Reforma Tributária NT 2025.002 (IBS / CBS)</div>
          <div>Total IBS: ${brl(sale.total_ibs)} • Total CBS: ${brl(sale.total_cbs)}</div>
          <div>Tributos Aprox. (Lei 12.741/2012): ${brl(sale.total_aprox_tributos)}</div>
        </div>
      </div>

      <div class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Cód</th>
              <th>Descrição / Grade</th>
              <th>NCM</th>
              <th>CST/CSOSN</th>
              <th>CFOP</th>
              <th>Qtd</th>
              <th>V. Unit</th>
              <th>V. Total</th>
              <th>IBS/CBS</th>
            </tr>
          </thead>
          <tbody>
            ${sale.items
              .map(
                (it) => `
              <tr>
                <td class="mono">${escapeHtml(it.codigo_interno)}</td>
                <td>${escapeHtml(it.descricao)} ${it.tamanho ? `<br/><span class="form-hint">${escapeHtml(it.tamanho)} / ${escapeHtml(it.cor)}</span>` : ""}</td>
                <td class="mono">${escapeHtml(it.ncm)}</td>
                <td class="mono">${escapeHtml(it.csosn_cst)}</td>
                <td class="mono">${escapeHtml(it.cfop)}</td>
                <td>${it.quantidade} ${escapeHtml(it.u_com)}</td>
                <td>${brl(it.valor_unitario)}</td>
                <td><strong>${brl(it.valor_total)}</strong></td>
                <td class="mono">${brl(it.valor_ibs + it.valor_cbs)}</td>
              </tr>`
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function buildXmlHtml(sale) {
  return `
    <div class="alert alert-info">XML gerado no padrão SEFAZ NF-e 4.00 com grupo <strong>&lt;IBSCBS&gt;</strong> e <strong>&lt;IBSCBSTot&gt;</strong> conforme NT 2025.002.</div>
    <pre class="mono" style="background:#0f172a;color:#e2e8f0;padding:14px;border-radius:8px;overflow:auto;max-height:460px;font-size:11.5px;">${escapeHtml(sale.xml_conteudo)}</pre>
  `;
}
