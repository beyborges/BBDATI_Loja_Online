import { apiFetch, brl, escapeHtml } from "../api.js";
import { printElementInIframe } from "../ui_patterns.js?v=20261212padroes3";

let selected = null;

function monthPeriod() {
  const today = new Date().toLocaleDateString("sv-SE");
  return { inicio: `${today.slice(0, 7)}-01`, fim: today, tipo: "vendas" };
}

function shortDate(value) {
  return String(value || "").slice(0, 10).split("-").reverse().join("/");
}

export async function renderReports(container) {
  const filters = selected || monthPeriod();
  container.innerHTML = `<div class="card">Carregando relatório...</div>`;
  try {
    const data = await apiFetch(`/api/reports?start_date=${filters.inicio}&end_date=${filters.fim}`);
    const sales = data.vendas.items || [];
    const movements = data.caixa.movimentacoes || [];
    const registers = data.caixa.caixas || [];
    const totals = data.caixa.resumo;
    const reportTitle = filters.tipo === "vendas" ? "Relatório de Vendas" : "Relatório de Caixa";
    container.innerHTML = `
      <form id="report-filters" class="card period-toolbar no-print">
        <div><strong>Relatório</strong><div class="form-hint">Selecione o tipo e o período para consultar ou imprimir.</div></div>
        <label>Tipo
          <select name="tipo"><option value="vendas" ${filters.tipo === "vendas" ? "selected" : ""}>Vendas</option><option value="caixa" ${filters.tipo === "caixa" ? "selected" : ""}>Caixa</option></select>
        </label>
        <label>De <input type="date" name="inicio" value="${filters.inicio}" required /></label>
        <label>Até <input type="date" name="fim" value="${filters.fim}" required /></label>
        <button type="submit" class="btn btn-primary btn-sm">Consultar</button>
        <button type="button" id="report-print-button" class="btn btn-outline btn-sm">Imprimir</button>
      </form>
      <section id="report-print" class="card report-sheet">
        <div class="report-heading">
          <div><div class="form-hint">${escapeHtml(data.empresa.nome_fantasia || data.empresa.razao_social || "ModaFiscal ERP")}</div><h2>${reportTitle}</h2><div>Período: ${shortDate(filters.inicio)} a ${shortDate(filters.fim)}</div></div>
          <div class="form-hint">Emitido em ${new Date().toLocaleString("pt-BR")}</div>
        </div>
        ${filters.tipo === "vendas" ? `
          <div class="report-summary">
            <div><span>Faturamento</span><strong>${brl(data.vendas.resumo.total)}</strong></div>
            <div><span>Vendas</span><strong>${data.vendas.resumo.quantidade}</strong></div>
            <div><span>NFC-e / NF-e</span><strong>${data.vendas.resumo.nfce} / ${data.vendas.resumo.nfe}</strong></div>
            <div><span>Canceladas</span><strong>${data.vendas.resumo.canceladas}</strong></div>
          </div>
          <div class="table-wrap"><table><thead><tr><th>Data / Hora</th><th>Documento</th><th>Cliente</th><th>Status</th><th class="num">Valor</th></tr></thead><tbody>
            ${sales.length ? sales.map((sale) => `<tr><td>${escapeHtml(sale.created_at)}</td><td>${sale.modelo === "65" ? "NFC-e" : "NF-e"} ${escapeHtml(sale.serie)} / ${String(sale.numero).padStart(6, "0")}</td><td>${escapeHtml(sale.dest_nome)}</td><td>${sale.status === "CANCELADA" ? "Cancelada" : sale.status === "AUTORIZADA_HOMOLOG" ? "Autorizada em homologação" : sale.status === "AUTORIZADA" ? "Autorizada em produção" : "Prévia"}</td><td class="num">${brl(sale.total)}</td></tr>`).join("") : '<tr class="grid-empty-row"><td colspan="5" class="report-empty">Nenhuma venda no período.</td></tr>'}
          </tbody></table></div>
        ` : `
          <div class="report-summary">
            <div><span>Vendas no caixa</span><strong>${brl(totals.VENDA)}</strong></div>
            <div><span>Aberturas</span><strong>${brl(totals.ABERTURA)}</strong></div>
            <div><span>Suprimentos</span><strong>${brl(totals.SUPRIMENTO)}</strong></div>
            <div><span>Sangrias / Estornos</span><strong>${brl(Math.abs(totals.SANGRIA) + Math.abs(totals.ESTORNO))}</strong></div>
          </div>
          <h3>Movimentações (${movements.length})</h3>
          <div class="table-wrap"><table><thead><tr><th>Data / Hora</th><th>Caixa</th><th>Tipo</th><th>Forma</th><th>Descrição / Operador</th><th class="num">Valor</th></tr></thead><tbody>
            ${movements.length ? movements.map((m) => `<tr><td>${escapeHtml(m.created_at)}</td><td>#${m.register_id}</td><td>${escapeHtml(m.movement_type)}</td><td>${escapeHtml(m.payment_method)}</td><td>${escapeHtml(m.description)}<div class="form-hint">${escapeHtml(m.user_name)}</div></td><td class="num">${brl(m.amount)}</td></tr>`).join("") : '<tr class="grid-empty-row"><td colspan="6" class="report-empty">Nenhuma movimentação no período.</td></tr>'}
          </tbody></table></div>
          <h3>Caixas abertos ou fechados no período (${registers.length})</h3>
          <div class="table-wrap"><table><thead><tr><th>Caixa</th><th>Abertura</th><th>Fechamento</th><th>Observações</th><th class="num">Saldo inicial</th><th class="num">Contado</th></tr></thead><tbody>
            ${registers.length ? registers.map((r) => `<tr><td>#${r.id} · ${escapeHtml(r.status)}</td><td>${escapeHtml(r.opened_at)}<div class="form-hint">${escapeHtml(r.opened_by_name)}</div></td><td>${escapeHtml(r.closed_at || "—")}</td><td>${r.notes ? `Abertura: ${escapeHtml(r.notes)}` : ""}${r.closing_notes ? `<div>Fechamento: ${escapeHtml(r.closing_notes)}</div>` : ""}</td><td class="num">${brl(r.opening_balance)}</td><td class="num">${r.closed_at ? brl(r.closing_balance_counted) : "—"}</td></tr>`).join("") : '<tr class="grid-empty-row"><td colspan="6" class="report-empty">Nenhum caixa aberto ou fechado no período.</td></tr>'}
          </tbody></table></div>
        `}
      </section>`;

    container.querySelector("#report-filters").addEventListener("submit", (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const inicio = form.elements.inicio.value;
      const fim = form.elements.fim.value;
      if (inicio > fim) { form.elements.fim.setCustomValidity("A data final deve ser igual ou posterior à inicial."); form.reportValidity(); return; }
      form.elements.fim.setCustomValidity("");
      selected = { tipo: form.elements.tipo.value, inicio, fim };
      renderReports(container);
    });
    container.querySelector("#report-print-button").addEventListener("click", () => {
      printElementInIframe(container.querySelector("#report-print"), {
        title: `${reportTitle} — ${data.empresa.nome_fantasia || data.empresa.razao_social || "Loja Online"}`,
        pageCss: "@page { size: A4; margin: 12mm; }",
      });
    });
    container.querySelector('#report-filters [name="fim"]').addEventListener("input", (event) => event.currentTarget.setCustomValidity(""));
  } catch (error) {
    container.innerHTML = `<div class="alert alert-danger">Erro ao carregar relatório: ${escapeHtml(error.message)}</div>`;
  }
}
