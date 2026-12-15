import { apiFetch, apiUrl, brl, escapeHtml, formatChave, showToast } from "../api.js";
import { WinMsg } from "../ui_patterns.js?v=20261212padroes3";
import { downloadSalePdf, openFiscalDocumentModal, openWhatsAppSendModal, transmitSaleToSefaz } from "./receipt_modal.js?v=20261212padroes3";

export async function renderSales(container) {
  container.innerHTML = `<div class="card">Carregando histórico de cupons e notas fiscais...</div>`;

  let modeloFilter = "";
  let statusFilter = "";
  let startDate = new Date().toLocaleDateString("sv-SE");
  let endDate = startDate;
  let sales = [];
  let currentEnvironment = null;

  async function loadSales() {
    const qs = new URLSearchParams();
    if (modeloFilter) qs.set("modelo", modeloFilter);
    if (statusFilter) qs.set("status", statusFilter);
    qs.set("start_date", startDate);
    qs.set("end_date", endDate);
    const [rows, cfg] = await Promise.all([
      apiFetch(`/api/sales?${qs.toString()}`),
      apiFetch("/api/fiscal/config"),
    ]);
    sales = rows;
    currentEnvironment = Number(cfg.ambiente);
  }

  function draw() {
    container.innerHTML = `
      <form id="sales-period" class="card period-toolbar" style="margin-bottom:16px;">
        <div><strong>Período das vendas</strong><div class="form-hint">Ao abrir, são exibidas as operações de hoje.</div></div>
        <label>De <input type="date" name="inicio" value="${startDate}" required /></label>
        <label>Até <input type="date" name="fim" value="${endDate}" required /></label>
        <button type="submit" class="btn btn-primary btn-sm">Buscar</button>
        <button type="button" id="sales-today" class="btn btn-outline btn-sm">Hoje</button>
      </form>
      <div class="card" style="margin-bottom:16px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;">
        <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;">
          <select id="sales-mod" style="width:180px;">
            <option value="">Todos os Modelos</option>
            <option value="65" ${modeloFilter === "65" ? "selected" : ""}>NFC-e (Modelo 65)</option>
            <option value="55" ${modeloFilter === "55" ? "selected" : ""}>NF-e (Modelo 55)</option>
          </select>
          <select id="sales-status" style="width:200px;">
            <option value="">Todos os Status</option>
            <option value="PREVISAO_EMITIDA" ${statusFilter === "PREVISAO_EMITIDA" ? "selected" : ""}>Previsão Emitida</option>
            <option value="CANCELADA" ${statusFilter === "CANCELADA" ? "selected" : ""}>Canceladas</option>
            <option value="AUTORIZADA_HOMOLOG" ${statusFilter === "AUTORIZADA_HOMOLOG" ? "selected" : ""}>Autorizadas (Homologação)</option>
            <option value="AUTORIZADA" ${statusFilter === "AUTORIZADA" ? "selected" : ""}>Autorizadas (Produção)</option>
          </select>
        </div>
        <div class="form-hint">${sales.length} documento(s) encontrado(s)</div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">Cupons Fiscais (NFC-e 65) &amp; Notas Fiscais (NF-e 55)</h3>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Documento</th>
                <th>Chave de Acesso (44 dígitos)</th>
                <th>Destinatário</th>
                <th class="num">Peças</th>
                <th class="num">Total</th>
                <th class="num">IBS / CBS</th>
                <th>Status</th>
                <th>Ações</th>
              </tr>
            </thead>
            <tbody>
              ${
                sales.length
                  ? sales
                      .map(
                        (s) => `
                    <tr>
                      <td>
                        <span class="badge ${s.modelo === "65" ? "badge-primary" : "badge-info"}">
                          ${s.modelo === "65" ? "NFC-e 65" : "NF-e 55"}
                        </span>
                        <div class="mono" style="font-size:11.5px;margin-top:3px;">Série ${s.serie} • Nº ${String(s.numero).padStart(6, "0")}</div>
                      </td>
                      <td class="mono" style="font-size:11px;max-width:210px;word-break:break-all;">
                        ${formatChave(s.chave_acesso)}
                        <div class="form-hint">${escapeHtml(s.created_at)}</div>
                      </td>
                      <td>
                        <div style="font-weight:600;">${escapeHtml(s.dest_nome)}</div>
                        <div class="form-hint">${s.dest_doc ? escapeHtml(s.dest_doc) : "Não identificado"} • ${escapeHtml(s.dest_uf)}</div>
                      </td>
                      <td class="num">${s.qtd_itens} un</td>
                      <td class="num" style="font-weight:700;">${brl(s.total)}</td>
                      <td class="mono num" style="font-size:11.5px;">${brl(s.total_ibs + s.total_cbs)}</td>
                      <td>
                        <span class="badge ${s.status === "CANCELADA" ? "badge-danger" : s.status.startsWith("AUTORIZADA") ? "badge-success" : "badge-warn"}">
                          ${s.status === "CANCELADA" ? "Cancelada" : s.status === "AUTORIZADA_HOMOLOG" ? "Autorizada em homologação" : s.status === "AUTORIZADA" ? "Autorizada em produção" : `Prévia (${Number(s.ambiente) === 2 ? "homologação" : "produção"})`}
                        </span>
                        ${s.cancel_event_status === "PENDENTE" ? '<div class="form-hint">Cancelamento pendente de verificação</div>' : ""}
                        ${s.cancel_event_status === "REJEITADO" ? '<div class="form-hint">Último pedido rejeitado</div>' : ""}
                      </td>
                      <td>
                        <div style="display:flex;gap:6px;flex-wrap:wrap;">
                          <button class="btn btn-outline btn-sm sale-view" data-id="${s.id}">DANFE / XML</button>
                          <button class="btn btn-outline btn-sm sale-pdf" data-id="${s.id}">PDF</button>
                          ${
                            s.status === "PREVISAO_EMITIDA" && Number(s.ambiente) === currentEnvironment
                              ? `<button class="btn btn-primary btn-sm sale-transmit" data-id="${s.id}">Transmitir SEFAZ</button>`
                              : s.status === "PREVISAO_EMITIDA" ? '<span class="form-hint">Prévia de outro ambiente</span>' : ""
                          }
                          <button class="btn btn-emerald btn-sm sale-whatsapp" data-id="${s.id}">Enviar WhatsApp</button>
                          <a class="btn btn-outline btn-sm" href="${apiUrl(`/api/sales/${s.id}/xml`)}" target="_blank">XML</a>
                          ${s.status === "PREVISAO_EMITIDA" ? `<button class="btn btn-outline btn-sm sale-cancel" data-id="${s.id}" style="color:var(--danger);">Cancelar prévia</button>` : ""}
                          ${s.modelo === "65" && s.status.startsWith("AUTORIZADA") && s.cancel_allowed ? `<button class="btn btn-outline btn-sm sale-cancel" data-id="${s.id}" style="color:var(--danger);">Cancelar na SEFAZ</button>` : ""}
                          ${s.cancel_event_status === "PENDENTE" ? `<button class="btn btn-outline btn-sm sale-check-cancel" data-id="${s.id}">Verificar na SEFAZ</button>` : ""}
                          ${s.modelo === "65" && s.status === "AUTORIZADA_HOMOLOG" && !s.cancel_allowed && s.cancel_event_status !== "PENDENTE" ? '<span class="form-hint">Prazo de 30 minutos encerrado (homologação)</span>' : ""}
                          ${s.modelo === "65" && s.status === "AUTORIZADA" && !s.cancel_allowed && s.cancel_event_status !== "PENDENTE" ? '<a class="btn btn-outline btn-sm" href="https://portal.fazenda.sp.gov.br/servicos/nfce/Paginas/Guia-Cancel-Extemp-NFCe.aspx" target="_blank" rel="noopener noreferrer">Cancelamento fora do prazo — SEFAZ-SP</a>' : ""}
                        </div>
                      </td>
                    </tr>`
                      )
                      .join("")
                  : `<tr class="grid-empty-row"><td colspan="8">Nenhuma operação encontrada neste período e nos filtros selecionados.</td></tr>`
              }
            </tbody>
          </table>
        </div>
      </div>
    `;

    container.querySelector("#sales-period").addEventListener("submit", async (e) => {
      e.preventDefault();
      const form = e.currentTarget;
      const inicio = form.elements.inicio.value;
      const fim = form.elements.fim.value;
      if (!inicio || !fim || inicio > fim) {
        showToast("Informe um período válido: a data inicial deve ser anterior ou igual à final.", "error");
        return;
      }
      startDate = inicio;
      endDate = fim;
      try {
        await loadSales();
        draw();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
    container.querySelector("#sales-today").addEventListener("click", async () => {
      startDate = new Date().toLocaleDateString("sv-SE");
      endDate = startDate;
      try {
        await loadSales();
        draw();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
    container.querySelector("#sales-mod").addEventListener("change", async (e) => {
      modeloFilter = e.target.value;
      await loadSales();
      draw();
    });
    container.querySelector("#sales-status").addEventListener("change", async (e) => {
      statusFilter = e.target.value;
      await loadSales();
      draw();
    });
    container.querySelectorAll(".sale-view").forEach((b) =>
      b.addEventListener("click", () => openFiscalDocumentModal(Number(b.dataset.id)))
    );
    container.querySelectorAll(".sale-pdf").forEach((b) =>
      b.addEventListener("click", () => downloadSalePdf(Number(b.dataset.id)))
    );
    container.querySelectorAll(".sale-transmit").forEach((b) =>
      b.addEventListener("click", () =>
        transmitSaleToSefaz(Number(b.dataset.id), async () => {
          await loadSales();
          draw();
        })
      )
    );
    container.querySelectorAll(".sale-whatsapp").forEach((b) =>
      b.addEventListener("click", () => openWhatsAppSendModal(Number(b.dataset.id)))
    );
    container.querySelectorAll(".sale-cancel").forEach((b) =>
      b.addEventListener("click", async () => {
        const sale = sales.find((item) => item.id === Number(b.dataset.id));
        const fiscal = sale?.status?.startsWith("AUTORIZADA");
        const just = await WinMsg.prompt("Informe a justificativa do cancelamento (mínimo 15 caracteres):", {
          title: "Cancelar Documento",
          placeholder: "Mínimo 15 caracteres",
        });
        if (!just) return;
        if (just.trim().length < 15) {
          showToast("A justificativa SEFAZ exige no mínimo 15 caracteres.", "error");
          return;
        }
        if (
          fiscal &&
          !(await WinMsg.confirm(
            "Confirme que a mercadoria ainda não saiu do estabelecimento. Enviar o cancelamento fiscal à SEFAZ agora? O estoque e o caixa só serão atualizados após a confirmação.",
            { title: "Confirmação SEFAZ" }
          ))
        )
          return;
        try {
          await apiFetch(`/api/sales/${b.dataset.id}/cancel`, {
            method: "POST",
            body: JSON.stringify({ justificativa: just.trim() }),
          });
          showToast(fiscal ? "Cancelamento confirmado pela SEFAZ. Estoque e caixa atualizados." : "Prévia cancelada. Estoque atualizado.", "success");
          await loadSales();
          draw();
        } catch (err) {
          showToast(err.message, "error");
        }
      })
    );
    container.querySelectorAll(".sale-check-cancel").forEach((b) =>
      b.addEventListener("click", async () => {
        b.disabled = true;
        try {
          const result = await apiFetch(`/api/sales/${b.dataset.id}/cancel/check`, { method: "POST" });
          showToast(result.confirmed ? "Cancelamento confirmado pela SEFAZ." : `SEFAZ ainda não confirmou: ${result.xMotivo || result.cStat || "sem resposta conclusiva"}.`, result.confirmed ? "success" : "info");
          await loadSales();
          draw();
        } catch (err) {
          showToast(err.message, "error");
          b.disabled = false;
        }
      })
    );
  }

  try {
    await loadSales();
    draw();
  } catch (err) {
    container.innerHTML = `<div class="alert alert-danger">Erro ao carregar vendas: ${escapeHtml(err.message)}</div>`;
  }
}
