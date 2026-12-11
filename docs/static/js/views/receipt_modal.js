import { apiFetch, brl, escapeHtml, formatChave, formatCnpj, renderQrSvg, showToast } from "../api.js";

async function fetchSalePdfFile(sale) {
  const res = await fetch(`/api/sales/${sale.id}/pdf`, {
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
  if (window.__MODAFISCAL_DEMO__) {
    await openFiscalDocumentModal(saleId);
    showToast("Use Imprimir Prévia e escolha Salvar como PDF no navegador.", "info");
    return;
  }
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
  const docLabel = String(sale.modelo) === "65" ? "NFC-e (Cupom Fiscal)" : "NF-e";
  const itensTxt = (sale.items || [])
    .slice(0, 6)
    .map(
      (i) =>
        `• ${i.quantidade}x ${i.descricao}${i.tamanho ? ` (${i.tamanho}/${i.cor})` : ""} — ${brl(i.valor_total)}`
    )
    .join("\n");
  const extra = (sale.items || []).length > 6 ? `\n... +${sale.items.length - 6} item(ns)` : "";
  return (
    `Olá! Segue o comprovante fiscal da sua compra na *${sale.emitente.nome_fantasia}*:\n\n` +
    `*Documento:* ${docLabel} nº ${String(sale.numero).padStart(6, "0")} (Série ${String(sale.serie).padStart(3, "0")})\n` +
    `*Total:* ${brl(sale.total)}\n` +
    `*Itens:*\n${itensTxt}${extra}\n\n` +
    `*Chave de Acesso:*\n${formatChave(sale.chave_acesso)}\n\n` +
    `Segue em anexo o PDF do documento fiscal.`
  );
}

export async function openWhatsAppSendModal(saleId) {
  if (window.__MODAFISCAL_DEMO__) {
    showToast("O envio por WhatsApp não está disponível na demonstração pública.", "info");
    return;
  }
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

  const docLabel = String(sale.modelo) === "65" ? "NFC-e 65" : "NF-e 55";
  const defaultMsg = buildWhatsAppMessage(sale);

  modalRoot.innerHTML = `
    <div class="modal-backdrop" id="wa-modal-backdrop">
      <div class="modal-box" style="max-width:520px;">
        <div class="modal-head">
          <div>
            <strong>Enviar ${docLabel} nº ${String(sale.numero).padStart(6, "0")} por WhatsApp</strong>
          </div>
          <button class="btn btn-outline btn-sm" id="wa-close">Fechar</button>
        </div>
        <form id="wa-form">
          <div class="modal-body">
            <div class="alert alert-info">
              Ao confirmar, o sistema gera o <strong>PDF oficial do cupom/nota</strong> e abre o WhatsApp logado no seu dispositivo/navegador para o número informado.
            </div>

            <div class="grid-2">
              <div class="form-group">
                <label for="wa-phone">Número do Celular / WhatsApp (com DDD) *</label>
                <input id="wa-phone" class="mono" type="text" placeholder="(11) 99999-8888" autocomplete="tel" required />
                <div class="form-hint">Ex.: (11) 98765-4321 ou 5511987654321</div>
              </div>
              <div class="form-group">
                <label for="wa-channel">Canal de Envio</label>
                <select id="wa-channel">
                  <option value="web" selected>WhatsApp Web (direto no navegador)</option>
                  <option value="app">App WhatsApp (Celular / Desktop)</option>
                </select>
                <div class="form-hint">Usa a sessão logada no navegador ou aparelho</div>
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
            <button type="submit" class="btn btn-emerald" id="wa-submit">Gerar PDF e Enviar por WhatsApp</button>
          </div>
        </form>
      </div>
    </div>
  `;

  const closeModal = () => (modalRoot.innerHTML = "");
  modalRoot.querySelector("#wa-close").addEventListener("click", closeModal);
  modalRoot.querySelector("#wa-cancel").addEventListener("click", closeModal);
  modalRoot.querySelector("#wa-modal-backdrop").addEventListener("click", (e) => {
    if (e.target.id === "wa-modal-backdrop") closeModal();
  });

  const phoneInput = modalRoot.querySelector("#wa-phone");
  phoneInput.focus();

  modalRoot.querySelector("#wa-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const phoneDigits = normalizeWhatsAppBrazil(phoneInput.value);
    if (phoneDigits.length < 12 || phoneDigits.length > 13) {
      showToast("Informe um número de celular válido com DDD (10 ou 11 dígitos).", "error");
      phoneInput.focus();
      return;
    }

    const submitBtn = modalRoot.querySelector("#wa-submit");
    const statusBox = modalRoot.querySelector("#wa-status");
    const customMsg = modalRoot.querySelector("#wa-msg").value;
    const channel = modalRoot.querySelector("#wa-channel").value;

    submitBtn.disabled = true;
    submitBtn.textContent = "Gerando PDF...";

    try {
      const { blob, filename, file } = await fetchSalePdfFile(sale);

      // 1. Mobile / Web Share API Level 2 with PDF file directly attached (when channel = app)
      if (channel === "app" && navigator.canShare && navigator.canShare({ files: [file] })) {
        try {
          await navigator.share({
            files: [file],
            title: `${docLabel} - ${sale.emitente.nome_fantasia}`,
            text: customMsg,
          });
          showToast("Compartilhamento do PDF concluído!", "success");
          closeModal();
          return;
        } catch (shareErr) {
          if (shareErr?.name === "AbortError") {
            submitBtn.disabled = false;
            submitBtn.textContent = "Gerar PDF e Enviar por WhatsApp";
            return;
          }
          // Fall through to download + wa.me
        }
      }

      // 2. WhatsApp Web (web.whatsapp.com/send) or App (wa.me):
      // Download the generated PDF file & open the conversation directly with prefilled message
      triggerBlobDownload(blob, filename);
      const waUrl =
        channel === "web"
          ? `https://web.whatsapp.com/send?phone=${phoneDigits}&text=${encodeURIComponent(customMsg)}`
          : `https://wa.me/${phoneDigits}?text=${encodeURIComponent(customMsg)}`;
      window.open(waUrl, "_blank", "noopener");

      statusBox.innerHTML = `
        <div class="alert alert-success" style="margin-bottom:0;">
          <strong>PDF gerado (${escapeHtml(filename)}) e ${channel === "web" ? "WhatsApp Web" : "WhatsApp"} aberto!</strong><br/>
          O arquivo PDF foi baixado automaticamente para o seu dispositivo. Na conversa que abriu para <strong>+${escapeHtml(phoneDigits)}</strong>, basta anexar (ou arrastar) o PDF baixado e enviar.
        </div>
      `;
      showToast(`PDF gerado e ${channel === "web" ? "WhatsApp Web" : "WhatsApp"} aberto!`, "success");
    } catch (err) {
      showToast(err.message || "Erro ao gerar PDF para WhatsApp.", "error");
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "Gerar PDF e Enviar por WhatsApp";
    }
  });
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
    alert(err.message);
  }
}

function renderModal(modalRoot, sale) {
  let activeTab = "danfe";
  const isNfce = sale.modelo === "65";

  const draw = () => {
    modalRoot.innerHTML = `
      <div class="modal-backdrop" id="doc-modal-backdrop">
        <div class="modal-box">
          <div class="modal-head">
            <div>
              <strong>${isNfce ? "Prévia NFC-e (Modelo 65)" : "Prévia NF-e (Modelo 55)"}</strong>
              <span class="badge ${sale.status === "CANCELADA" ? "badge-danger" : "badge-success"}" style="margin-left:8px;">
                ${sale.status === "CANCELADA" ? "CANCELADA" : "SIMULAÇÃO FISCAL"}
              </span>
            </div>
            <button class="btn btn-outline btn-sm" id="doc-close">Fechar</button>
          </div>
          <div class="modal-body">
            <div class="tabs">
              <button class="tab-btn ${activeTab === "danfe" ? "active" : ""}" data-tab="danfe">
                ${isNfce ? "Prévia Térmica 80mm" : "Prévia Retrato (NF-e 55)"}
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
            <a class="btn btn-outline" href="/api/sales/${sale.id}/xml" target="_blank" id="doc-dl-xml">Baixar XML</a>
            <button type="button" class="btn btn-outline" id="doc-dl-pdf">Baixar PDF</button>
            <button type="button" class="btn btn-emerald" id="doc-whatsapp">Enviar WhatsApp</button>
            <button class="btn btn-primary" id="doc-print">Imprimir Prévia</button>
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
    modalRoot.querySelector("#doc-whatsapp").addEventListener("click", () => openWhatsAppSendModal(sale.id));
    modalRoot.querySelector("#doc-print").addEventListener("click", () => window.print());
  };

  draw();
}

function buildNfceHtml(sale) {
  const e = sale.emitente;
  const qrSvg = renderQrSvg(sale.qrcode_url || sale.chave_acesso, 128);
  return `
    <div class="danfe-nfce-paper">
      <div class="center bold" style="font-size:12.5px;">${escapeHtml(e.razao_social)}</div>
      <div class="center">${escapeHtml(e.nome_fantasia)}</div>
      <div class="center">CNPJ: ${formatCnpj(e.cnpj)} • IE: ${escapeHtml(e.ie)}</div>
      <div class="center">${escapeHtml(e.logradouro)}, ${escapeHtml(e.numero)} - ${escapeHtml(e.bairro)}</div>
      <div class="center">${escapeHtml(e.municipio)}/${escapeHtml(e.uf)} • CEP ${escapeHtml(e.cep)}</div>
      <div class="sep"></div>
      <div class="center bold">PRÉVIA DE NFC-e — DOCUMENTO SEM VALOR FISCAL</div>
      <div class="center" style="font-size:10px;">SIMULAÇÃO FISCAL — SEM AUTORIZAÇÃO SEFAZ / SEM VALOR FISCAL</div>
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
