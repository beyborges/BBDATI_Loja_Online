import { apiFetch, brl, escapeHtml, showToast } from "../api.js";

const MOV_BADGE = {
  ABERTURA: "badge-info",
  VENDA: "badge-success",
  SUPRIMENTO: "badge-primary",
  SANGRIA: "badge-warn",
  ESTORNO: "badge-danger",
};

export function openCashRegisterModal(onOpened = () => {}) {
  const modalRoot = document.getElementById("modal-root");
  modalRoot.innerHTML = `
    <div class="modal-backdrop" id="cash-open-backdrop">
      <div class="modal-box" style="max-width:460px;">
        <div class="modal-head">
          <strong>Abrir Caixa</strong>
          <button type="button" class="btn btn-outline btn-sm" id="co-close">Fechar</button>
        </div>
        <form id="co-form">
          <div class="modal-body">
            <div class="form-group">
              <label for="co-balance">Saldo Inicial / Fundo de Troco (R$) *</label>
              <input id="co-balance" type="number" step="0.01" min="0" value="200.00" required />
            </div>
            <div class="form-group" style="margin-bottom:0;">
              <label for="co-notes">Observação da Abertura</label>
              <input id="co-notes" type="text" maxlength="500" placeholder="Ex.: Turno manhã / Fundo de troco" />
            </div>
          </div>
          <div class="modal-foot">
            <button type="button" class="btn btn-outline" id="co-cancel">Cancelar</button>
            <button type="submit" class="btn btn-emerald">Confirmar Abertura</button>
          </div>
        </form>
      </div>
    </div>
  `;
  const close = () => (modalRoot.innerHTML = "");
  modalRoot.querySelector("#co-close").addEventListener("click", close);
  modalRoot.querySelector("#co-cancel").addEventListener("click", close);
  modalRoot.querySelector("#cash-open-backdrop").addEventListener("click", (e) => {
    if (e.target.id === "cash-open-backdrop") close();
  });

  modalRoot.querySelector("#co-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const submit = modalRoot.querySelector("#co-form button[type=submit]");
    submit.disabled = true;
    try {
      await apiFetch("/api/cash/open", {
        method: "POST",
        body: JSON.stringify({
          opening_balance: Number(modalRoot.querySelector("#co-balance").value || 0),
          notes: modalRoot.querySelector("#co-notes").value.trim(),
        }),
      });
      close();
      showToast("Caixa aberto com sucesso!", "success");
      await onOpened();
    } catch (err) {
      showToast(err.message, "error");
      submit.disabled = false;
    }
  });
}

export async function renderCash(container) {
  container.innerHTML = `<div class="card">Carregando movimentações do caixa...</div>`;

  let cashData = null;

  async function loadCash() {
    cashData = await apiFetch("/api/cash/status");
  }

  function openMovementModal(movType) {
    const isSup = movType === "SUPRIMENTO";
    const modalRoot = document.getElementById("modal-root");
    modalRoot.innerHTML = `
      <div class="modal-backdrop" id="cash-mov-backdrop">
        <div class="modal-box" style="max-width:460px;">
          <div class="modal-head">
            <strong>${isSup ? "Registrar Suprimento (Entrada)" : "Registrar Sangria (Retirada)"}</strong>
            <button type="button" class="btn btn-outline btn-sm" id="cm-close">Fechar</button>
          </div>
          <form id="cm-form">
            <div class="modal-body">
              <div class="form-group">
                <label for="cm-amount">Valor (R$) *</label>
                <input id="cm-amount" type="number" step="0.01" min="0.01" required placeholder="0.00" />
              </div>
              <div class="form-group" style="margin-bottom:0;">
                <label for="cm-desc">Motivo / Descrição *</label>
                <input id="cm-desc" type="text" required placeholder="${isSup ? "Ex.: Reforço de troco" : "Ex.: Pagamento motoboy / Depósito"}" />
              </div>
            </div>
            <div class="modal-foot">
              <button type="button" class="btn btn-outline" id="cm-cancel">Cancelar</button>
              <button type="submit" class="btn ${isSup ? "btn-primary" : "btn-danger"}">
                ${isSup ? "Lançar Suprimento" : "Lançar Sangria"}
              </button>
            </div>
          </form>
        </div>
      </div>
    `;
    const close = () => (modalRoot.innerHTML = "");
    modalRoot.querySelector("#cm-close").addEventListener("click", close);
    modalRoot.querySelector("#cm-cancel").addEventListener("click", close);
    modalRoot.querySelector("#cash-mov-backdrop").addEventListener("click", (e) => {
      if (e.target.id === "cash-mov-backdrop") close();
    });

    modalRoot.querySelector("#cm-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await apiFetch("/api/cash/movement", {
          method: "POST",
          body: JSON.stringify({
            movement_type: movType,
            amount: Number(modalRoot.querySelector("#cm-amount").value || 0),
            description: modalRoot.querySelector("#cm-desc").value.trim(),
          }),
        });
        close();
        showToast(`${isSup ? "Suprimento" : "Sangria"} registrado no caixa!`, "success");
        await loadCash();
        draw();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  }

  function openCloseRegisterModal(reg) {
    const expected = reg.resumo.saldo_gaveta_dinheiro;
    const modalRoot = document.getElementById("modal-root");
    modalRoot.innerHTML = `
      <div class="modal-backdrop" id="cash-close-backdrop">
        <div class="modal-box" style="max-width:480px;">
          <div class="modal-head">
            <strong>Fechar Caixa #${reg.id}</strong>
            <button type="button" class="btn btn-outline btn-sm" id="cc-close">Fechar</button>
          </div>
          <form id="cc-form">
            <div class="modal-body">
              <div class="alert alert-info">
                Saldo esperado em dinheiro na gaveta: <strong>${brl(expected)}</strong><br/>
                <span class="form-hint">PIX (${brl(reg.resumo.entradas_pix)}) • Crédito (${brl(reg.resumo.entradas_credito)}) • Débito (${brl(reg.resumo.entradas_debito)})</span>
              </div>
              <div class="form-group">
                <label for="cc-counted">Valor Contado em Dinheiro (R$) *</label>
                <input id="cc-counted" type="number" step="0.01" min="0" value="${expected.toFixed(2)}" required />
              </div>
              <div id="cc-diff" class="form-hint" style="margin-bottom:12px;">Diferença: R$ 0,00</div>
              <div class="form-group" style="margin-bottom:0;">
                <label for="cc-notes">Observações do Fechamento</label>
                <input id="cc-notes" type="text" placeholder="Opcional" />
              </div>
            </div>
            <div class="modal-foot">
              <button type="button" class="btn btn-outline" id="cc-cancel">Cancelar</button>
              <button type="submit" class="btn btn-danger">Confirmar Fechamento</button>
            </div>
          </form>
        </div>
      </div>
    `;
    const close = () => (modalRoot.innerHTML = "");
    modalRoot.querySelector("#cc-close").addEventListener("click", close);
    modalRoot.querySelector("#cc-cancel").addEventListener("click", close);
    modalRoot.querySelector("#cash-close-backdrop").addEventListener("click", (e) => {
      if (e.target.id === "cash-close-backdrop") close();
    });

    const countedInp = modalRoot.querySelector("#cc-counted");
    const diffEl = modalRoot.querySelector("#cc-diff");
    countedInp.addEventListener("input", () => {
      const diff = Number(countedInp.value || 0) - expected;
      diffEl.textContent = `Diferença: ${brl(diff)}`;
      diffEl.style.color = Math.abs(diff) < 0.01 ? "var(--emerald)" : "var(--danger)";
    });

    modalRoot.querySelector("#cc-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        await apiFetch("/api/cash/close", {
          method: "POST",
          body: JSON.stringify({
            closing_balance_counted: Number(countedInp.value || 0),
            notes: modalRoot.querySelector("#cc-notes").value.trim(),
          }),
        });
        close();
        showToast("Caixa fechado com sucesso!", "success");
        await loadCash();
        draw();
      } catch (err) {
        showToast(err.message, "error");
      }
    });
  }

  function draw() {
    const reg = cashData.open_register;
    const history = cashData.history || [];

    container.innerHTML = `
      ${
        reg
          ? `
        <div class="card" style="margin-bottom:18px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;">
          <div>
            <div style="display:flex;align-items:center;gap:8px;">
              <h2 style="margin:0;font-size:18px;font-weight:800;">Caixa #${reg.id}</h2>
              <span class="badge badge-success">CAIXA ABERTO</span>
            </div>
            <div class="form-hint" style="margin-top:3px;">
              Aberto por <strong>${escapeHtml(reg.opened_by_name)}</strong> em ${escapeHtml(reg.opened_at)}
              ${reg.notes ? ` • ${escapeHtml(reg.notes)}` : ""}
            </div>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <button id="cash-sup-btn" type="button" class="btn btn-primary btn-sm">+ Suprimento</button>
            <button id="cash-san-btn" type="button" class="btn btn-outline btn-sm" style="color:var(--amber);border-color:#fde68a;">- Sangria</button>
            <button id="cash-close-btn" type="button" class="btn btn-danger btn-sm">Fechar Caixa</button>
          </div>
        </div>

        <div class="kpi-grid">
          <div class="kpi-card">
            <div class="kpi-label">Saldo em Gaveta (Dinheiro)</div>
            <div class="kpi-value" style="color:var(--emerald);">${brl(reg.resumo.saldo_gaveta_dinheiro)}</div>
            <div class="kpi-sub">Inicial: ${brl(reg.resumo.saldo_inicial)} • Vendas Din.: ${brl(reg.resumo.entradas_dinheiro)}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Entradas PIX</div>
            <div class="kpi-value">${brl(reg.resumo.entradas_pix)}</div>
            <div class="kpi-sub">Crédito: ${brl(reg.resumo.entradas_credito)} • Débito: ${brl(reg.resumo.entradas_debito)}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Suprimentos &amp; Sangrias</div>
            <div class="kpi-value">${brl(reg.resumo.suprimentos - reg.resumo.sangrias)}</div>
            <div class="kpi-sub">Supr.: +${brl(reg.resumo.suprimentos)} • Sangrias: -${brl(reg.resumo.sangrias)}</div>
          </div>
          <div class="kpi-card">
            <div class="kpi-label">Total Líquido de Vendas</div>
            <div class="kpi-value" style="color:var(--primary);">${brl(reg.resumo.total_vendas)}</div>
            <div class="kpi-sub">Estornos/Cancelamentos: ${brl(reg.resumo.estornos)}</div>
          </div>
        </div>

        <div class="card" style="margin-bottom:18px;">
          <div class="card-header">
            <h3 class="card-title">Movimentações do Caixa (${reg.movements.length})</h3>
          </div>
          <div class="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Data / Hora</th>
                  <th>Tipo</th>
                  <th>Forma Pagto</th>
                  <th>Descrição</th>
                  <th>Operador</th>
                  <th style="text-align:right;">Valor</th>
                </tr>
              </thead>
              <tbody>
                ${reg.movements
                  .map(
                    (m) => `
                  <tr>
                    <td class="mono" style="font-size:12px;">${escapeHtml(m.created_at)}</td>
                    <td><span class="badge ${MOV_BADGE[m.movement_type] || "badge-neutral"}">${escapeHtml(m.movement_type)}</span></td>
                    <td>${escapeHtml(m.payment_method)}</td>
                    <td style="font-weight:600;">${escapeHtml(m.description)}</td>
                    <td>${escapeHtml(m.user_name)}</td>
                    <td class="mono" style="text-align:right;font-weight:700;color:${m.amount < 0 ? "var(--danger)" : "var(--emerald)"};">
                      ${m.amount >= 0 ? "+" : ""}${brl(m.amount)}
                    </td>
                  </tr>`
                  )
                  .join("")}
              </tbody>
            </table>
          </div>
        </div>
        `
          : `
        <div class="card" style="margin-bottom:18px;text-align:center;padding:34px;">
          <h2 style="margin:0 0 8px;">Nenhum Caixa Aberto no Momento</h2>
          <p class="form-hint" style="margin-bottom:18px;">Abra o caixa com o fundo de troco inicial para registrar e acompanhar as movimentações.</p>
          <button id="cash-open-btn" type="button" class="btn btn-emerald" style="padding:11px 22px;font-size:14px;">+ Abrir Novo Caixa</button>
        </div>
        `
      }

      <div class="card">
        <div class="card-header">
          <h3 class="card-title">Histórico de Caixas Fechados (${history.length})</h3>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Caixa</th>
                <th>Abertura</th>
                <th>Fechamento</th>
                <th>Observações</th>
                <th class="num">Saldo Inicial</th>
                <th class="num">Esperado Gaveta</th>
                <th class="num">Contado</th>
                <th class="num">Diferença</th>
              </tr>
            </thead>
            <tbody>
              ${
                history.length
                  ? history
                      .map((h) => {
                        const diff = Number(h.closing_balance_counted || 0) - Number(h.closing_balance_expected || 0);
                        return `
                        <tr>
                          <td><strong>#${h.id}</strong></td>
                          <td>${escapeHtml(h.opened_at)}<div class="form-hint">${escapeHtml(h.opened_by_name)}</div></td>
                          <td>${escapeHtml(h.closed_at)}<div class="form-hint">${escapeHtml(h.closed_by_name)}</div></td>
                          <td style="min-width:170px;">${h.notes ? `<div><strong>Abertura:</strong> ${escapeHtml(h.notes)}</div>` : ""}${h.closing_notes ? `<div><strong>Fechamento:</strong> ${escapeHtml(h.closing_notes)}</div>` : ""}${!h.notes && !h.closing_notes ? "—" : ""}</td>
                          <td class="num">${brl(h.opening_balance)}</td>
                          <td class="num">${brl(h.closing_balance_expected)}</td>
                          <td class="num" style="font-weight:700;">${brl(h.closing_balance_counted)}</td>
                          <td class="num" style="font-weight:700;color:${Math.abs(diff) < 0.01 ? "var(--emerald)" : "var(--danger)"};">${brl(diff)}</td>
                        </tr>`;
                      })
                      .join("")
                  : `<tr class="grid-empty-row"><td colspan="8">Nenhum fechamento registrado ainda.</td></tr>`
              }
            </tbody>
          </table>
        </div>
      </div>
    `;

    container.querySelector("#cash-open-btn")?.addEventListener("click", () => openCashRegisterModal(async () => { await loadCash(); draw(); }));
    container.querySelector("#cash-sup-btn")?.addEventListener("click", () => openMovementModal("SUPRIMENTO"));
    container.querySelector("#cash-san-btn")?.addEventListener("click", () => openMovementModal("SANGRIA"));
    container.querySelector("#cash-close-btn")?.addEventListener("click", () => openCloseRegisterModal(reg));
  }

  try {
    await loadCash();
    draw();
  } catch (err) {
    container.innerHTML = `<div class="alert alert-danger">Erro ao carregar caixa: ${escapeHtml(err.message)}</div>`;
  }
}
