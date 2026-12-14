import { apiFetch, brl, escapeHtml, formatCnpj } from "../api.js";
import { openFiscalDocumentModal } from "./receipt_modal.js?v=20261212padroes3";

const CRT_LABELS = {
  1: "Simples Nacional",
  2: "Simples Nacional (Excesso)",
  3: "Regime Normal (Presumido/Real)",
};
let selectedPeriod = null;

function currentMonthPeriod() {
  const today = new Date().toLocaleDateString("sv-SE");
  return { inicio: `${today.slice(0, 7)}-01`, fim: today };
}

export async function renderDashboard(container, navigate) {
  container.innerHTML = `<div class="card">Carregando indicadores da Dashboard Master...</div>`;

  try {
    const period = selectedPeriod || currentMonthPeriod();
    const data = await apiFetch(`/api/dashboard?start_date=${period.inicio}&end_date=${period.fim}`);
    const { empresa, kpis, previsao_tributaria: trib, graficos, alertas_estoque, ultimas_vendas } = data;
    const ibsCbsActive = ![1, 2].includes(Number(empresa.crt)) || new Date().getFullYear() >= 2027;

    const maxDia = Math.max(1, ...(graficos.vendas_por_dia.map((d) => d.total) || [1]));
    const maxNcm = Math.max(1, ...(graficos.vendas_por_capitulo_ncm.map((d) => d.total) || [1]));
    const maxPag = Math.max(1, ...(graficos.vendas_por_pagamento.map((d) => d.total) || [1]));

    container.innerHTML = `
      <form id="dashboard-period" class="card period-toolbar">
        <div><strong>Período da dashboard</strong><div class="form-hint">Vendas, tributos e gráficos conforme as datas selecionadas.</div></div>
        <label>De <input type="date" name="inicio" value="${period.inicio}" required /></label>
        <label>Até <input type="date" name="fim" value="${period.fim}" required /></label>
        <button type="submit" class="btn btn-primary btn-sm">Aplicar</button>
        <button type="button" id="dashboard-current-month" class="btn btn-outline btn-sm">Mês atual</button>
      </form>
      <div class="alert alert-info" style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;">
        <div>
          <strong>${escapeHtml(empresa.nome_fantasia)}</strong> • CNPJ <span class="mono">${formatCnpj(empresa.cnpj)}</span> •
          UF: <strong>${escapeHtml(empresa.uf)}</strong> • Regime: <strong>${CRT_LABELS[empresa.crt] || ""}</strong>
          (${empresa.ambiente === 2 ? "Homologação / Previsão Fiscal" : "Produção SEFAZ"})
        </div>
        <div class="dashboard-actions" style="display:flex;gap:8px;">
          <button class="btn btn-primary btn-sm" id="dash-go-pdv">+ Nova Venda / Cupom</button>
          <button class="btn btn-outline btn-sm" id="dash-go-prod">+ Cadastrar Roupa</button>
        </div>
      </div>

      <div class="kpi-grid">
        <div class="kpi-card">
          <div class="kpi-label">Faturamento do Período</div>
          <div class="kpi-value">${brl(kpis.faturamento_total)}</div>
          <div class="kpi-sub">${period.inicio.split("-").reverse().join("/")} a ${period.fim.split("-").reverse().join("/")} • Ticket médio: ${brl(kpis.ticket_medio)}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Cupons / Notas Previstas</div>
          <div class="kpi-value">${kpis.qtd_vendas}</div>
          <div class="kpi-sub">NFC-e (65): ${kpis.qtd_nfce} • NF-e (55): ${kpis.qtd_nfe} • Ticket: ${brl(kpis.ticket_medio)}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Peças em Estoque (Grade)</div>
          <div class="kpi-value">${kpis.pecas_em_estoque} un</div>
          <div class="kpi-sub">${kpis.total_produtos} modelos • ${kpis.qtd_alertas_estoque} com alerta mínimo</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Conformidade SEFAZ</div>
          <div class="kpi-value" style="color:var(--emerald);">${kpis.produtos_aptos_sefaz}/${kpis.total_produtos}</div>
          <div class="kpi-sub">Peças validadas sem risco de rejeição</div>
        </div>
      </div>

      <div class="card" style="margin-bottom:18px;">
        <div class="card-header">
          <h3 class="card-title">${ibsCbsActive ? 'Previsão Tributária Consolidada (Regime Atual + Reforma Tributária NT 2025.002)' : 'Tributos do Período'}</h3>
          ${ibsCbsActive ? '<span class="badge badge-info">LC 214/2025 • IBS / CBS</span>' : ''}
        </div>
        <div class="grid-3">
          <div class="danfe-box">
            <div class="danfe-box-label">ICMS + PIS + COFINS (Regime Atual)</div>
            <div style="font-size:18px;font-weight:800;margin-top:4px;">${brl(trib.total_icms + trib.total_pis + trib.total_cofins)}</div>
            <div class="form-hint">ICMS: ${brl(trib.total_icms)} • PIS: ${brl(trib.total_pis)} • COFINS: ${brl(trib.total_cofins)}</div>
          </div>
          ${ibsCbsActive ? `<div class="danfe-box" style="background:var(--primary-soft);border-color:#c7d2fe;">
            <div class="danfe-box-label" style="color:var(--primary);">Previsão IBS + CBS (NT 2025.002)</div>
            <div style="font-size:18px;font-weight:800;margin-top:4px;color:var(--primary);">${brl(trib.total_ibs_cbs)}</div>
            <div class="form-hint">IBS (UF/Mun): ${brl(trib.total_ibs)} • CBS (Federal): ${brl(trib.total_cbs)}</div>
          </div>` : ''}
          <div class="danfe-box">
            <div class="danfe-box-label">Carga Aprox. Consumidor (Lei 12.741/2012)</div>
            <div style="font-size:18px;font-weight:800;margin-top:4px;">${brl(trib.total_aprox_tributos)}</div>
            <div class="form-hint">Valor aproximado exibido no rodapé do cupom fiscal</div>
          </div>
        </div>
      </div>

      <div class="grid-3" style="margin-bottom:18px;">
        <div class="card">
          <div class="card-header"><h3 class="card-title">Vendas por Dia</h3></div>
          <div class="bar-list">
            ${
              graficos.vendas_por_dia.length
                ? graficos.vendas_por_dia
                    .map(
                      (d) => `
                    <div class="bar-row">
                      <div class="bar-meta"><span>${escapeHtml(d.dia)} (${d.qtd} doc)</span><span>${brl(d.total)}</span></div>
                      <div class="bar-track"><div class="bar-fill" style="width:${Math.max(6, (d.total / maxDia) * 100)}%"></div></div>
                    </div>`
                    )
                    .join("")
                : `<div class="form-hint">Nenhuma venda registrada ainda.</div>`
            }
          </div>
        </div>

        <div class="card">
          <div class="card-header"><h3 class="card-title">Capítulos NCM (Malha vs Plano)</h3></div>
          <div class="bar-list">
            ${
              graficos.vendas_por_capitulo_ncm.length
                ? graficos.vendas_por_capitulo_ncm
                    .map(
                      (g) => `
                    <div class="bar-row">
                      <div class="bar-meta"><span>${escapeHtml(g.grupo)} (${g.pecas} pç)</span><span>${brl(g.total)}</span></div>
                      <div class="bar-track"><div class="bar-fill" style="background:linear-gradient(90deg,#7cb832,#96cc4f);width:${Math.max(6, (g.total / maxNcm) * 100)}%"></div></div>
                    </div>`
                    )
                    .join("")
                : `<div class="form-hint">Sem dados de itens vendidos.</div>`
            }
          </div>
        </div>

        <div class="card">
          <div class="card-header"><h3 class="card-title">Formas de Pagamento</h3></div>
          <div class="bar-list">
            ${
              graficos.vendas_por_pagamento.length
                ? graficos.vendas_por_pagamento
                    .map(
                      (p) => `
                    <div class="bar-row">
                      <div class="bar-meta"><span>${escapeHtml(p.metodo)} (${p.qtd}x)</span><span>${brl(p.total)}</span></div>
                      <div class="bar-track"><div class="bar-fill" style="background:linear-gradient(90deg,#ff9800,#e6c211);width:${Math.max(6, (p.total / maxPag) * 100)}%"></div></div>
                    </div>`
                    )
                    .join("")
                : `<div class="form-hint">Sem pagamentos registrados.</div>`
            }
          </div>
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="card-header">
            <h3 class="card-title">Últimos Cupons &amp; Notas Fiscais</h3>
            <button class="btn btn-outline btn-sm" id="dash-ver-vendas">Ver Todos</button>
          </div>
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Doc</th>
                  <th>Destinatário</th>
                  <th class="num">Total</th>
                  <th class="num">IBS/CBS</th>
                  <th>Status</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                ${ultimas_vendas.length
                  ? ultimas_vendas
                  .map(
                    (s) => `
                  <tr>
                    <td>
                      <span class="badge ${s.modelo === "65" ? "badge-primary" : "badge-info"}">
                        ${s.modelo === "65" ? "NFC-e 65" : "NF-e 55"}
                      </span>
                      <div class="mono" style="font-size:11px;margin-top:2px;">#${String(s.numero).padStart(6, "0")}</div>
                    </td>
                    <td>
                      <div style="font-weight:600;">${escapeHtml(s.dest_nome)}</div>
                      <div class="form-hint">${escapeHtml(s.created_at)}</div>
                    </td>
                    <td class="num" style="font-weight:700;">${brl(s.total)}</td>
                    <td class="mono num" style="font-size:11.5px;">${brl(s.total_ibs + s.total_cbs)}</td>
                    <td>
                      <span class="badge ${s.status === "CANCELADA" ? "badge-danger" : "badge-success"}">
                        ${s.status === "CANCELADA" ? "Cancelada" : "Emitida"}
                      </span>
                    </td>
                    <td>
                      <button class="btn btn-outline btn-sm dash-open-doc" data-id="${s.id}">Cupom</button>
                    </td>
                  </tr>`
                  )
                  .join("")
                  : `<tr class="grid-empty-row"><td colspan="6">Nenhum registro encontrado.</td></tr>`}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <div class="card-header">
            <h3 class="card-title">Alertas de Estoque por Grade</h3>
            <button class="btn btn-outline btn-sm" id="dash-ver-prod">Gerenciar Grade</button>
          </div>
          ${
            alertas_estoque.length
              ? `<div style="display:flex;flex-direction:column;gap:10px;">
                  ${alertas_estoque
                    .map(
                      (a) => `
                    <div class="alert alert-warn" style="margin-bottom:0;">
                      <strong>${escapeHtml(a.codigo_interno)}</strong> — ${escapeHtml(a.descricao)}<br />
                      <span style="font-size:11.5px;">Variações críticas: ${escapeHtml(a.variacoes_baixas.join(", ") || `${a.estoque_total} un`)}</span>
                    </div>`
                    )
                    .join("")}
                 </div>`
              : `<div class="alert alert-success">Todas as grades de roupas estão acima do estoque mínimo.</div>`
          }
        </div>
      </div>
    `;

    container.querySelector("#dashboard-period").addEventListener("submit", (event) => {
      event.preventDefault();
      const form = event.currentTarget;
      const inicio = form.elements.inicio.value;
      const fim = form.elements.fim.value;
      if (inicio > fim) { form.elements.fim.setCustomValidity("A data final deve ser igual ou posterior à inicial."); form.reportValidity(); return; }
      form.elements.fim.setCustomValidity("");
      selectedPeriod = { inicio, fim };
      renderDashboard(container, navigate);
    });
    container.querySelector("#dashboard-current-month").addEventListener("click", () => {
      selectedPeriod = currentMonthPeriod();
      renderDashboard(container, navigate);
    });
    container.querySelector('#dashboard-period [name="fim"]').addEventListener("input", (event) => event.currentTarget.setCustomValidity(""));
    container.querySelector("#dash-go-pdv").addEventListener("click", () => navigate("pdv"));
    container.querySelector("#dash-go-prod").addEventListener("click", () => navigate("products"));
    container.querySelector("#dash-ver-vendas").addEventListener("click", () => navigate("sales"));
    container.querySelector("#dash-ver-prod").addEventListener("click", () => navigate("products"));
    container.querySelectorAll(".dash-open-doc").forEach((btn) => {
      btn.addEventListener("click", () => openFiscalDocumentModal(Number(btn.dataset.id)));
    });
  } catch (err) {
    container.innerHTML = `<div class="alert alert-danger">Erro ao carregar dashboard: ${escapeHtml(err.message)}</div>`;
  }
}
