import { apiFetch, apiUrl, brl, escapeHtml, showToast } from "../api.js";

let selectedPeriod = null;

function currentMonth() {
  const today = new Date().toLocaleDateString("sv-SE");
  return { inicio: `${today.slice(0, 7)}-01`, fim: today };
}

function demoCsv(documents) {
  const columns = ["id", "created_at", "modelo", "serie", "numero", "chave_acesso", "status", "ambiente", "protocolo", "dest_nome", "dest_doc", "total"];
  const cell = (value) => {
    const safe = String(value ?? "").replace(/^[=+@-]/, (match) => `'${match}`);
    return `"${safe.replaceAll('"', '""')}"`;
  };
  return "\ufeff" + [columns.join(";"), ...documents.map((row) => columns.map((key) => cell(row[key])).join(";"))].join("\r\n");
}

function saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}

export async function renderAccounting(container) {
  const period = selectedPeriod || currentMonth();
  container.innerHTML = `<div class="card">Carregando dados contábeis...</div>`;
  try {
    const query = `start_date=${period.inicio}&end_date=${period.fim}`;
    const data = await apiFetch(`/api/accounting?${query}`);
    const { resumo, documentos } = data;
    container.innerHTML = `
      <form id="accounting-filter" class="card period-toolbar">
        <div><strong>Consulta contábil</strong><div class="form-hint">Documentos gerados no período selecionado.</div></div>
        <label>De <input type="date" name="inicio" value="${period.inicio}" required /></label>
        <label>Até <input type="date" name="fim" value="${period.fim}" required /></label>
        <button type="submit" class="btn btn-primary btn-sm">Pesquisar</button>
        <button type="button" id="accounting-export" class="btn btn-emerald btn-sm">${window.__MODAFISCAL_DEMO__ ? "Exportar CSV de teste" : "Exportar ZIP para contabilidade"}</button>
      </form>
      <div class="alert alert-info">${window.__MODAFISCAL_DEMO__
        ? "Demonstração: exportação CSV com dados locais de teste, sem XML autorizado."
        : "O ZIP contém CSVs de vendas, itens, pagamentos e caixa, além dos XMLs assinados de documentos autorizados. Homologação e produção ficam em pastas separadas."}</div>
      <div class="report-summary">
        <div><span>Autorizados em produção</span><strong>${resumo.autorizados_producao}</strong></div>
        <div><span>Autorizados em homologação</span><strong>${resumo.autorizados_homologacao}</strong></div>
        <div><span>Prévias sem transmissão</span><strong>${resumo.previas}</strong></div>
        <div><span>Cancelados</span><strong>${resumo.cancelados}</strong></div>
      </div>
      <div class="card">
        <div class="card-header"><h3 class="card-title">Documentos do período (${documentos.length})</h3></div>
        <div class="table-wrap"><table><thead><tr><th>Data / Hora</th><th>Documento</th><th>Destinatário</th><th>Ambiente</th><th>Status</th><th>Protocolo</th><th style="text-align:right;">Valor</th></tr></thead><tbody>
          ${documentos.length ? documentos.map((sale) => `<tr>
            <td>${escapeHtml(sale.created_at)}</td>
            <td>${sale.modelo === "65" ? "NFC-e" : "NF-e"} ${escapeHtml(sale.serie)} / ${String(sale.numero).padStart(6, "0")}</td>
            <td>${escapeHtml(sale.dest_nome)}</td>
            <td>${Number(sale.ambiente) === 1 ? "Produção" : "Homologação"}</td>
            <td>${sale.status === "CANCELADA" ? "Cancelado" : sale.status === "AUTORIZADA_HOMOLOG" ? "Autorizado em homologação" : sale.status === "AUTORIZADA" ? "Autorizado em produção" : "Prévia"}</td>
            <td class="mono">${escapeHtml(sale.protocolo || "—")}</td>
            <td style="text-align:right;">${brl(sale.total)}</td>
          </tr>`).join("") : '<tr><td colspan="7" class="report-empty">Nenhum documento neste período.</td></tr>'}
        </tbody></table></div>
      </div>
      <p class="form-hint" style="margin-top:14px;">Os XMLs armazenados são assinados; os protocolos constam no CSV. Cancelamentos fiscais confirmados incluem o pedido e o retorno da SEFAZ. O pacote não inclui nfeProc nem procEventoNFe consolidado.</p>`;

    const form = container.querySelector("#accounting-filter");
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      const inicio = form.elements.inicio.value;
      const fim = form.elements.fim.value;
      if (inicio > fim) { form.elements.fim.setCustomValidity("A data final deve ser igual ou posterior à inicial."); form.reportValidity(); return; }
      form.elements.fim.setCustomValidity("");
      selectedPeriod = { inicio, fim };
      renderAccounting(container);
    });
    form.elements.fim.addEventListener("input", () => form.elements.fim.setCustomValidity(""));
    container.querySelector("#accounting-export").addEventListener("click", async (event) => {
      const button = event.currentTarget;
      button.disabled = true;
      try {
        if (window.__MODAFISCAL_DEMO__) {
          saveBlob(new Blob([demoCsv(documentos)], { type: "text/csv;charset=utf-8" }), `Contabeis_Demo_${period.inicio}_${period.fim}.csv`);
        } else {
          const response = await fetch(apiUrl(`/api/accounting/export?${query}`), { credentials: "same-origin" });
          if (!response.ok) throw new Error(response.status === 401 ? "Sessão expirada. Entre novamente." : `Não foi possível exportar (HTTP ${response.status}).`);
          saveBlob(await response.blob(), `Contabeis_${period.inicio}_${period.fim}.zip`);
        }
        showToast("Exportação iniciada.", "success");
      } catch (error) {
        showToast(error.message, "error");
      } finally {
        button.disabled = false;
      }
    });
  } catch (error) {
    container.innerHTML = `<div class="alert alert-danger">Erro ao carregar dados contábeis: ${escapeHtml(error.message)}</div>`;
  }
}
