import { apiFetch, brl, escapeHtml, matchesProductQuery, showToast } from "../api.js";
import { openFiscalDocumentModal, openWhatsAppSendModal, transmitSaleToSefaz } from "./receipt_modal.js?v=20261215wa1";
import { openCashRegisterModal } from "./cash.js?v=20261212padroes3";

const PAYMENT_OPTIONS = [
  { code: "17", label: "PIX", desc: "Aprovação imediata" },
  { code: "03", label: "Crédito", desc: "Cartão de Crédito" },
  { code: "04", label: "Débito", desc: "Cartão de Débito" },
  { code: "01", label: "Dinheiro", desc: "Com cálculo de troco" },
];

function formatCpfCnpj(raw) {
  const d = String(raw || "").replace(/\D/g, "").slice(0, 14);
  if (d.length <= 11) {
    return d
      .replace(/(\d{3})(\d)/, "$1.$2")
      .replace(/(\d{3})(\d)/, "$1.$2")
      .replace(/(\d{3})(\d{1,2})$/, "$1-$2");
  }
  return d
    .replace(/^(\d{2})(\d)/, "$1.$2")
    .replace(/^(\d{2})\.(\d{3})(\d)/, "$1.$2.$3")
    .replace(/\.(\d{3})(\d)/, ".$1/$2")
    .replace(/(\d{4})(\d{1,2})$/, "$1-$2");
}

function isValidCpfCnpj(digits) {
  if (!/^\d+$/.test(digits) || /^(\d)\1+$/.test(digits)) return false;
  if (digits.length === 11) {
    const calc = (len) => {
      let sum = 0;
      for (let i = 0; i < len; i += 1) sum += Number(digits[i]) * (len + 1 - i);
      const mod = (sum * 10) % 11;
      return mod === 10 ? 0 : mod;
    };
    return calc(9) === Number(digits[9]) && calc(10) === Number(digits[10]);
  }
  if (digits.length === 14) {
    const calc = (len, weights) => {
      let sum = 0;
      for (let i = 0; i < len; i += 1) sum += Number(digits[i]) * weights[i];
      const rem = sum % 11;
      return rem < 2 ? 0 : 11 - rem;
    };
    return (
      calc(12, [5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]) === Number(digits[12]) &&
      calc(13, [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2]) === Number(digits[13])
    );
  }
  return false;
}

function cpfHintState(digits) {
  if (!digits) {
    return {
      text: "Opcional — se ficar em branco, emite como Consumidor Não Identificado.",
      color: "var(--text-muted)",
    };
  }
  if (isValidCpfCnpj(digits)) {
    return {
      text: digits.length === 11 ? "CPF válido — será impresso na NFC-e." : "CNPJ válido — será impresso na NFC-e.",
      color: "var(--emerald)",
    };
  }
  return {
    text: "Informe 11 dígitos (CPF) ou 14 dígitos (CNPJ) válidos.",
    color: "var(--danger)",
  };
}

export async function renderPdv(container) {
  container.innerHTML = `<div class="card">Carregando PDV...</div>`;

  let mode = "list"; // 'list' | 'new'
  let todaySales = [];
  let products = [];
  let config = null;

  // State for "Nova Venda"
  let search = "";
  let cart = []; // { product, variant, quantidade }
  let selectedVariants = {}; // { [productId]: variantId }
  let itemQuantities = {}; // { [productId]: qty }

  async function loadTodaySales() {
    todaySales = await apiFetch("/api/sales?today_only=true");
  }

  async function loadProductsAndConfig() {
    const [prods, cfg] = await Promise.all([
      apiFetch("/api/products?only_active=true"),
      apiFetch("/api/fiscal/config"),
    ]);
    products = prods;
    config = cfg;
  }

  function getCartTotal() {
    return cart.reduce((acc, item) => acc + item.product.preco_venda * item.quantidade, 0);
  }

  function addProductToOrder(product, variant, qty) {
    if (!product.validacao_sefaz?.valid) {
      showToast("Produto com pendência no cadastro fiscal. Ajuste antes de vender.", "error");
      return;
    }
    const maxStock = variant ? variant.estoque : product.estoque_unico;
    if (maxStock <= 0) {
      showToast("Produto sem estoque disponível.", "error");
      return;
    }
    const quantity = Math.max(1, parseInt(qty || "1", 10));
    const existing = cart.find(
      (c) => c.product.id === product.id && (c.variant?.id || null) === (variant?.id || null)
    );
    const nextQty = (existing ? existing.quantidade : 0) + quantity;
    if (nextQty > maxStock) {
      showToast(`Estoque disponível: ${maxStock} un.`, "error");
      return;
    }
    if (existing) {
      existing.quantidade = nextQty;
    } else {
      cart.push({ product, variant, quantidade: quantity });
    }
    itemQuantities[product.id] = 1;
    renderOrderPanel();
    const qInput = container.querySelector(`.pdv-qty-input[data-pid="${product.id}"]`);
    if (qInput) qInput.value = "1";
  }

  // ── Modal: Ver produtos vendidos de uma venda ──────────────────────────────
  async function openSaleItemsModal(saleId) {
    const modalRoot = document.getElementById("modal-root");
    modalRoot.innerHTML = `
      <div class="modal-backdrop">
        <div class="modal-box" style="max-width:620px;">
          <div class="modal-body" style="text-align:center;padding:30px;">Carregando itens da venda...</div>
        </div>
      </div>`;

    try {
      const sale = await apiFetch(`/api/sales/${saleId}`);
      const pagStr = (sale.payments || []).map((p) => p.descricao_pag).join(", ") || "Não informado";

      modalRoot.innerHTML = `
        <div class="modal-backdrop" id="pdv-view-backdrop">
          <div class="modal-box" style="max-width:660px;">
            <div class="modal-head">
              <div>
                <strong>Venda #${String(sale.numero).padStart(6, "0")}</strong>
                <span class="badge ${sale.status === "CANCELADA" ? "badge-danger" : "badge-success"}" style="margin-left:8px;">
                  ${sale.status === "CANCELADA" ? "Cancelada" : escapeHtml(pagStr)}
                </span>
              </div>
              <button class="btn btn-outline btn-sm" id="pv-close">Fechar</button>
            </div>
            <div class="modal-body">
              <div class="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Código</th>
                      <th>Produto</th>
                      <th>Qtd</th>
                      <th>Unitário</th>
                      <th>Total</th>
                    </tr>
                  </thead>
                  <tbody>
                    ${sale.items
                      .map(
                        (it) => `
                      <tr>
                        <td class="mono" style="font-weight:700;">${escapeHtml(it.codigo_interno)}</td>
                        <td>
                          <div style="font-weight:600;">${escapeHtml(it.descricao)}</div>
                          ${it.tamanho ? `<div class="form-hint">${escapeHtml(it.tamanho)} • ${escapeHtml(it.cor)}</div>` : ""}
                        </td>
                        <td>${it.quantidade}</td>
                        <td>${brl(it.valor_unitario)}</td>
                        <td style="font-weight:700;">${brl(it.valor_total)}</td>
                      </tr>`
                      )
                      .join("")}
                  </tbody>
                </table>
              </div>

              <div style="display:flex;justify-content:space-between;align-items:center;margin-top:16px;padding-top:12px;border-top:1px solid var(--border);">
                <div class="form-hint">Forma de pagamento: <strong>${escapeHtml(pagStr)}</strong></div>
                <div style="font-size:18px;font-weight:800;">Valor Final: ${brl(sale.total)}</div>
              </div>
            </div>
            <div class="modal-foot">
              ${
                sale.status === "PREVISAO_EMITIDA"
                  ? `<button type="button" class="btn btn-primary" id="pv-transmit">Transmitir SEFAZ</button>`
                  : ""
              }
              <button type="button" class="btn btn-outline" id="pv-cupom">Ver Cupom / XML</button>
              <button type="button" class="btn btn-emerald" id="pv-wa">Enviar WhatsApp (PDF)</button>
            </div>
          </div>
        </div>
      `;

      const close = () => (modalRoot.innerHTML = "");
      modalRoot.querySelector("#pv-close").addEventListener("click", close);
      modalRoot.querySelector("#pdv-view-backdrop").addEventListener("click", (e) => {
        if (e.target.id === "pdv-view-backdrop") close();
      });
      modalRoot.querySelector("#pv-transmit")?.addEventListener("click", () =>
        transmitSaleToSefaz(sale.id, async () => {
          await loadTodaySales();
          draw();
          openSaleItemsModal(sale.id);
        })
      );
      modalRoot.querySelector("#pv-cupom").addEventListener("click", () => openFiscalDocumentModal(sale.id));
      modalRoot.querySelector("#pv-wa").addEventListener("click", () => openWhatsAppSendModal(sale.id));
    } catch (err) {
      modalRoot.innerHTML = "";
      showToast(err.message, "error");
    }
  }

  // ── Modal: Finalizar Compra (Condição de Recebimento) ──────────────────────
  async function openPaymentModal() {
    const total = getCartTotal();
    if (total <= 0) return;
    try {
      const cash = await apiFetch("/api/cash/status");
      if (!cash.open_register) {
        showToast("O caixa está fechado. Abra o caixa para continuar a venda.", "error");
        openCashRegisterModal(openPaymentModal);
        return;
      }
    } catch (err) {
      showToast(err.message, "error");
      return;
    }

    let selectedPay = "17"; // PIX default
    let valorRecebido = total;
    let cpfNota = "";

    const modalRoot = document.getElementById("modal-root");

    const drawPayModal = () => {
      const troco = selectedPay === "01" ? Math.max(0, Number(valorRecebido || 0) - total) : 0;

      modalRoot.innerHTML = `
        <div class="modal-backdrop payment-modal-backdrop" id="pay-backdrop">
          <div class="modal-box payment-modal-box" style="max-width:520px;">
            <div class="modal-head">
              <strong>Finalizar Compra — Condição de Recebimento</strong>
              <button type="button" class="btn btn-outline btn-sm" id="pay-close">Fechar</button>
            </div>
            <div class="modal-body">
              <div style="background:var(--primary-soft);border:1px solid #c7d2fe;border-radius:10px;padding:16px;text-align:center;margin-bottom:16px;">
                <div style="font-size:12px;font-weight:700;color:var(--primary);text-transform:uppercase;">Valor Total da Compra</div>
                <div style="font-size:30px;font-weight:800;color:var(--text);margin-top:2px;">${brl(total)}</div>
              </div>

              <div class="form-group">
                <label>Escolha a forma de pagamento</label>
                <div class="grid-2" style="gap:10px;">
                  ${PAYMENT_OPTIONS.map(
                    (opt) => `
                    <button type="button" class="pay-opt-btn" data-code="${opt.code}"
                      style="padding:14px 12px;border-radius:10px;border:2px solid ${
                        selectedPay === opt.code ? "var(--primary)" : "var(--border)"
                      };background:${
                        selectedPay === opt.code ? "var(--primary-soft)" : "#fff"
                      };cursor:pointer;text-align:left;">
                      <div style="font-weight:700;font-size:15px;color:${
                        selectedPay === opt.code ? "var(--primary)" : "var(--text)"
                      };">${escapeHtml(opt.label)}</div>
                      <div class="form-hint">${escapeHtml(opt.desc)}</div>
                    </button>`
                  ).join("")}
                </div>
              </div>

              ${
                selectedPay === "01"
                  ? `<div class="grid-2" style="margin-top:10px;">
                      <div class="form-group">
                        <label for="pay-cash-received">Valor Recebido (R$)</label>
                        <input id="pay-cash-received" type="number" step="0.01" min="${total}" value="${valorRecebido.toFixed(2)}" />
                      </div>
                      <div class="form-group">
                        <label>Troco</label>
                        <div id="pay-troco-val" style="padding:8px 11px;border-radius:6px;background:var(--emerald-soft);color:var(--emerald);font-weight:800;font-size:16px;">
                          ${brl(troco)}
                        </div>
                      </div>
                    </div>`
                  : ""
              }

              <div class="form-group" style="margin-top:14px;margin-bottom:0;background:var(--amber-soft);border:2px solid var(--primary);border-radius:10px;padding:12px 14px;">
                <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:6px;flex-wrap:wrap;">
                  <label for="pay-cpf" style="margin:0;font-size:14px;font-weight:800;color:var(--text);">
                    CPF / CNPJ na Nota Fiscal
                  </label>
                  <span style="background:var(--primary);color:#fff;padding:2px 9px;border-radius:999px;font-size:11px;font-weight:800;letter-spacing:0.03em;text-transform:uppercase;">
                    Perguntar ao cliente
                  </span>
                </div>
                <input id="pay-cpf" class="mono" type="text" inputmode="numeric" maxlength="18"
                  value="${escapeHtml(formatCpfCnpj(cpfNota))}"
                  placeholder="000.000.000-00 (opcional, se o cliente solicitar)"
                  style="font-size:16px;font-weight:700;letter-spacing:0.04em;background:#fff;border:2px solid var(--border-strong);padding:10px 12px;" />
                <div id="pay-cpf-hint" class="form-hint" style="margin-top:6px;font-weight:600;color:${cpfHintState(cpfNota.replace(/\D/g, "")).color};">
                  ${escapeHtml(cpfHintState(cpfNota.replace(/\D/g, "")).text)}
                </div>
              </div>
            </div>
            <div class="modal-foot">
              <button type="button" class="btn btn-outline" id="pay-cancel">Voltar</button>
              <button type="button" class="btn btn-emerald" id="pay-confirm" style="padding:10px 20px;">
                Confirmar Recebimento
              </button>
            </div>
          </div>
        </div>
      `;

      const close = () => (modalRoot.innerHTML = "");
      modalRoot.querySelector("#pay-close").addEventListener("click", close);
      modalRoot.querySelector("#pay-cancel").addEventListener("click", close);
      modalRoot.querySelector("#pay-backdrop").addEventListener("click", (e) => {
        if (e.target.id === "pay-backdrop") close();
      });

      modalRoot.querySelectorAll(".pay-opt-btn").forEach((b) =>
        b.addEventListener("click", () => {
          selectedPay = b.dataset.code;
          if (selectedPay !== "01") valorRecebido = total;
          drawPayModal();
        })
      );

      modalRoot.querySelector("#pay-cash-received")?.addEventListener("input", (e) => {
        valorRecebido = Number(e.target.value || 0);
        const t = Math.max(0, valorRecebido - total);
        const trocoEl = modalRoot.querySelector("#pay-troco-val");
        if (trocoEl) trocoEl.textContent = brl(t);
      });

      const cpfInput = modalRoot.querySelector("#pay-cpf");
      const cpfHintEl = modalRoot.querySelector("#pay-cpf-hint");
      cpfInput.addEventListener("input", (e) => {
        const digits = String(e.target.value || "").replace(/\D/g, "").slice(0, 14);
        cpfNota = digits;
        e.target.value = formatCpfCnpj(digits);
        const st = cpfHintState(digits);
        cpfHintEl.textContent = st.text;
        cpfHintEl.style.color = st.color;
      });

      modalRoot.querySelector("#pay-confirm").addEventListener("click", async () => {
        const confirmBtn = modalRoot.querySelector("#pay-confirm");
        const cpfDigits = cpfNota.replace(/\D/g, "");
        if (cpfDigits && !isValidCpfCnpj(cpfDigits)) {
          showToast("CPF/CNPJ inválido. Corrija ou deixe em branco para consumidor não identificado.", "error");
          cpfInput.focus();
          return;
        }
        if (selectedPay === "01" && Number(valorRecebido) + 0.001 < total) {
          showToast("Valor recebido em dinheiro é menor que o total da compra.", "error");
          return;
        }
        confirmBtn.disabled = true;
        confirmBtn.textContent = "Finalizando...";
        try {
          const sale = await apiFetch("/api/sales/emit", {
            method: "POST",
            body: JSON.stringify({
              modelo: "65",
              dest_uf: config?.uf || "SP",
              dest_nome: cpfDigits ? "CONSUMIDOR IDENTIFICADO" : "CONSUMIDOR NÃO IDENTIFICADO",
              dest_doc: cpfDigits,
              desconto_global: 0,
              items: cart.map((c) => ({
                product_id: c.product.id,
                variant_id: c.variant ? c.variant.id : null,
                quantidade: c.quantidade,
                desconto: 0,
              })),
              payments: [
                {
                  t_pag: selectedPay,
                  valor: selectedPay === "01" ? Number(valorRecebido || total) : Number(total.toFixed(2)),
                },
              ],
              emitir_como: "PREVISAO_EMITIDA",
            }),
          });

          let fiscalNotice = null;
          if (config?.has_certificate && config?.has_cert_password) {
            try {
              const tx = await apiFetch(`/api/sales/${sale.id}/transmit`, {
                method: "POST",
                body: JSON.stringify({}),
              });
              fiscalNotice = {
                authorized: tx.authorized,
                message: tx.authorized
                  ? `Protocolo ${tx.nProt || "-"}.`
                  : `cStat ${tx.cStat || "-"}: ${tx.xMotivo || "Documento rejeitado."}`,
              };
            } catch (txErr) {
              fiscalNotice = { authorized: false, message: txErr.message };
            }
          } else {
            fiscalNotice = { authorized: false, message: "Certificado A1 ou senha indisponível para transmissão automática." };
          }

          close();
          cart = [];
          search = "";
          mode = "list";
          await Promise.all([loadTodaySales(), loadProductsAndConfig()]);
          draw();
          showToast(`Venda #${String(sale.numero).padStart(6, "0")} salva. ${fiscalNotice.authorized ? "Autorizada pela SEFAZ." : "Confira a pendência fiscal na janela aberta."}`, fiscalNotice.authorized ? "success" : "error");
          await openWhatsAppSendModal(sale.id, fiscalNotice);
        } catch (err) {
          showToast(err.message, "error");
          if (err.status === 409 && err.message.includes("caixa aberto")) {
            close();
            openCashRegisterModal(openPaymentModal);
          } else {
            confirmBtn.disabled = false;
            confirmBtn.textContent = "Confirmar Recebimento";
          }
        }
      });
    };

    drawPayModal();
  }

  // ── Estado 1: Lista limpa de últimas vendas do dia ─────────────────────────
  function drawSalesList() {
    const activeToday = todaySales.filter((s) => s.status !== "CANCELADA");
    const totalHoje = activeToday.reduce((acc, s) => acc + s.total, 0);

    container.innerHTML = `
      <div class="card" style="margin-bottom:18px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:14px;">
        <div>
          <h2 style="margin:0;font-size:20px;font-weight:800;">Últimas Vendas do Dia</h2>
          <div class="form-hint" style="margin-top:3px;">
            ${activeToday.length} venda(s) hoje • Total: <strong>${brl(totalHoje)}</strong>
          </div>
        </div>
        <button id="pdv-new-sale-btn" type="button" class="btn btn-primary"
          style="padding:12px 24px;font-size:15px;border-radius:10px;background:linear-gradient(135deg,#ff9800,#d9411e);box-shadow:0 6px 18px rgba(217,65,30,0.28);">
          + Nova Venda
        </button>
      </div>

      <div class="card">
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Nº da Venda</th>
                <th class="num">Valor Final</th>
                <th>Forma de Pagamento</th>
                <th style="width:110px;text-align:right;">Produtos</th>
              </tr>
            </thead>
            <tbody>
              ${
                todaySales.length
                  ? todaySales
                      .map(
                        (s) => `
                    <tr>
                      <td>
                        <strong class="mono" style="font-size:14px;">#${String(s.numero).padStart(6, "0")}</strong>
                        ${
                          s.status === "CANCELADA"
                            ? `<span class="badge badge-danger" style="margin-left:6px;">Cancelada</span>`
                            : s.status.startsWith("AUTORIZADA")
                            ? `<span class="badge badge-success" style="margin-left:6px;">${s.status === "AUTORIZADA_HOMOLOG" ? "Autorizada em homologação" : "Autorizada em produção"}</span>`
                            : `<span class="badge badge-warn" style="margin-left:6px;">Prévia</span>`
                        }
                        <div class="form-hint">${escapeHtml((s.created_at || "").slice(11, 16))}</div>
                      </td>
                      <td class="num" style="font-size:15px;font-weight:800;">${brl(s.total)}</td>
                      <td>
                        <span class="badge badge-neutral">${escapeHtml(s.forma_pagamento || "Não informado")}</span>
                      </td>
                      <td style="text-align:right;">
                        <button type="button" class="btn btn-outline btn-sm pdv-ver-venda" data-id="${s.id}">Ver</button>
                      </td>
                    </tr>`
                      )
                      .join("")
                  : `<tr><td colspan="4" style="text-align:center;padding:34px;color:var(--text-muted);">
                      Nenhuma venda feita hoje ainda. Clique em <strong>+ Nova Venda</strong> para iniciar.
                    </td></tr>`
              }
            </tbody>
          </table>
        </div>
      </div>
    `;

    container.querySelector("#pdv-new-sale-btn").addEventListener("click", async () => {
      const enterSale = async () => {
        mode = "new";
        search = "";
        if (!products.length) await loadProductsAndConfig();
        draw();
      };
      try {
        const cash = await apiFetch("/api/cash/status");
        if (!cash.open_register) {
          showToast("O caixa está fechado. Abra o caixa para iniciar uma venda.", "error");
          openCashRegisterModal(enterSale);
          return;
        }
        await enterSale();
      } catch (err) {
        showToast(err.message, "error");
      }
    });

    container.querySelectorAll(".pdv-ver-venda").forEach((b) =>
      b.addEventListener("click", () => openSaleItemsModal(Number(b.dataset.id)))
    );
  }

  // ── Estado 2: Nova Venda (Busca limpa + Pedido em tempo real) ──────────────
  function renderCatalogRows() {
    const tbody = container.querySelector("#pdv-search-tbody");
    if (!tbody) return;

    const filtered = products.filter((p) => matchesProductQuery(p, search));

    tbody.innerHTML = filtered.length
      ? filtered
          .map((p) => {
            const activeVars = (p.variants || []).filter((v) => v.ativo !== 0 && v.estoque > 0);
            if (!selectedVariants[p.id] && activeVars.length) {
              selectedVariants[p.id] = activeVars[0].id;
            }
            const selectedVar = activeVars.find((v) => v.id === Number(selectedVariants[p.id]));
            const maxStock = p.usa_grade ? selectedVar?.estoque || 0 : p.estoque_unico;
            const qtyVal = Math.min(maxStock || 1, itemQuantities[p.id] || 1);
            const outOfStock = p.usa_grade ? activeVars.length === 0 : p.estoque_unico <= 0;

            return `
              <tr>
                <td class="mono" style="font-weight:700;color:var(--primary);white-space:nowrap;">${escapeHtml(p.codigo_interno)}</td>
                <td>
                  <div style="font-weight:600;">${escapeHtml(p.descricao)}</div>
                  ${
                    p.usa_grade
                      ? `<div style="margin-top:4px;">
                          <select class="pdv-var-select" data-pid="${p.id}" style="padding:4px 8px;font-size:12px;max-width:240px;" ${outOfStock ? "disabled" : ""}>
                            ${
                              activeVars.length
                                ? activeVars
                                    .map(
                                      (v) =>
                                        `<option value="${v.id}" ${Number(selectedVariants[p.id]) === v.id ? "selected" : ""}>${escapeHtml(v.tamanho)} • ${escapeHtml(v.cor)} (${v.estoque} un)</option>`
                                    )
                                    .join("")
                                : `<option value="">Sem estoque</option>`
                            }
                          </select>
                        </div>`
                      : ""
                  }
                </td>
                <td class="num" style="font-weight:700;white-space:nowrap;">${brl(p.preco_venda)}</td>
                <td class="pdv-qty-cell">
                  <div class="pdv-qty-control">
                    <input type="number" min="1" max="${maxStock}" value="${qtyVal}" class="pdv-qty-input" data-pid="${p.id}" aria-label="Quantidade de ${escapeHtml(p.descricao)}" ${outOfStock ? "disabled" : ""} />
                    <div class="pdv-qty-steps">
                      <button type="button" class="pdv-qty-step" data-pid="${p.id}" data-step="1" aria-label="Aumentar quantidade de ${escapeHtml(p.descricao)}" ${outOfStock ? "disabled" : ""}>▲</button>
                      <button type="button" class="pdv-qty-step" data-pid="${p.id}" data-step="-1" aria-label="Diminuir quantidade de ${escapeHtml(p.descricao)}" ${outOfStock ? "disabled" : ""}>▼</button>
                    </div>
                  </div>
                </td>
                <td style="width:110px;text-align:right;">
                  <button type="button" class="btn btn-primary btn-sm pdv-add-btn" data-pid="${p.id}" ${outOfStock ? "disabled" : ""}>
                    + Adicionar
                  </button>
                </td>
              </tr>`;
          })
          .join("")
      : `<tr class="grid-empty-row"><td colspan="5">Nenhum produto encontrado.</td></tr>`;

    tbody.querySelectorAll(".pdv-var-select").forEach((sel) =>
      sel.addEventListener("change", (e) => {
        selectedVariants[Number(sel.dataset.pid)] = Number(e.target.value);
        const product = products.find((p) => p.id === Number(sel.dataset.pid));
        const maxStock = product?.variants.find((v) => v.id === Number(e.target.value))?.estoque || 1;
        const input = tbody.querySelector(`.pdv-qty-input[data-pid="${sel.dataset.pid}"]`);
        if (input) {
          input.max = String(maxStock);
          input.value = String(Math.min(maxStock, Number(input.value) || 1));
          itemQuantities[Number(sel.dataset.pid)] = Number(input.value);
        }
      })
    );
    tbody.querySelectorAll(".pdv-qty-input").forEach((inp) =>
      inp.addEventListener("input", (e) => {
        itemQuantities[Number(inp.dataset.pid)] = Math.max(1, parseInt(e.target.value || "1", 10));
      })
    );
    tbody.querySelectorAll(".pdv-qty-step").forEach((button) =>
      button.addEventListener("click", () => {
        const input = tbody.querySelector(`.pdv-qty-input[data-pid="${button.dataset.pid}"]`);
        const next = Math.max(1, Math.min(Number(input.max), (Number(input.value) || 1) + Number(button.dataset.step)));
        input.value = String(next);
        itemQuantities[Number(button.dataset.pid)] = next;
      })
    );
    tbody.querySelectorAll(".pdv-add-btn").forEach((btn) =>
      btn.addEventListener("click", () => {
        const pid = Number(btn.dataset.pid);
        const prod = products.find((x) => x.id === pid);
        if (!prod) return;
        const vid = selectedVariants[pid];
        const variant = prod.usa_grade ? prod.variants.find((v) => v.id === Number(vid)) : null;
        const qtyInp = tbody.querySelector(`.pdv-qty-input[data-pid="${pid}"]`);
        addProductToOrder(prod, variant, qtyInp ? qtyInp.value : 1);
      })
    );
  }

  function renderOrderPanel() {
    const orderBox = container.querySelector("#pdv-order-panel");
    if (!orderBox) return;
    const total = getCartTotal();
    const totalPecas = cart.reduce((acc, c) => acc + c.quantidade, 0);

    orderBox.innerHTML = `
      <div class="card-header">
        <h3 class="card-title">Pedido Atual</h3>
        <span class="badge badge-primary">${totalPecas} peça(s)</span>
      </div>

      ${
        cart.length
          ? `<div style="display:flex;flex-direction:column;gap:8px;max-height:380px;overflow-y:auto;margin-bottom:14px;">
              ${cart
                .map(
                  (c, idx) => `
                <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;padding:9px 10px;border:1px solid var(--border);border-radius:8px;background:var(--surface-alt);">
                  <div style="min-width:0;flex:1;">
                    <div class="mono" style="font-size:11px;color:var(--primary);font-weight:700;">${escapeHtml(c.product.codigo_interno)}</div>
                    <div style="font-weight:600;">${escapeHtml(c.product.descricao)}</div>
                    <div class="form-hint">
                      ${c.variant ? `${escapeHtml(c.variant.tamanho)} / ${escapeHtml(c.variant.cor)} • ` : ""}
                      ${brl(c.product.preco_venda)} un • <strong>${brl(c.product.preco_venda * c.quantidade)}</strong>
                    </div>
                  </div>
                  <div style="display:flex;align-items:center;gap:5px;">
                    <button type="button" class="btn btn-outline btn-sm cart-dec" data-idx="${idx}">-</button>
                    <strong style="min-width:22px;text-align:center;">${c.quantidade}</strong>
                    <button type="button" class="btn btn-outline btn-sm cart-inc" data-idx="${idx}">+</button>
                    <button type="button" class="btn btn-outline btn-sm cart-rem" data-idx="${idx}" style="color:var(--danger);">×</button>
                  </div>
                </div>`
                )
                .join("")}
            </div>`
          : `<div class="alert alert-info">Nenhum produto no pedido ainda. Pesquise ao lado e clique em <strong>+ Adicionar</strong>.</div>`
      }

      <div style="border-top:1px solid var(--border);padding-top:14px;margin-top:6px;">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
          <span style="font-size:14px;font-weight:700;color:var(--text-muted);">Soma da Compra</span>
          <span style="font-size:24px;font-weight:800;color:var(--text);">${brl(total)}</span>
        </div>
        <button type="button" id="pdv-finish-btn" class="btn btn-emerald btn-block" style="padding:13px;font-size:15px;" ${cart.length === 0 ? "disabled" : ""}>
          Finalizar Compra
        </button>
      </div>
    `;

    orderBox.querySelectorAll(".cart-inc").forEach((b) =>
      b.addEventListener("click", () => {
        const item = cart[Number(b.dataset.idx)];
        const maxStock = item.variant ? item.variant.estoque : item.product.estoque_unico;
        if (item.quantidade + 1 > maxStock) {
          showToast(`Estoque máximo: ${maxStock} un.`, "error");
          return;
        }
        item.quantidade += 1;
        renderOrderPanel();
      })
    );
    orderBox.querySelectorAll(".cart-dec").forEach((b) =>
      b.addEventListener("click", () => {
        const idx = Number(b.dataset.idx);
        if (cart[idx].quantidade > 1) cart[idx].quantidade -= 1;
        else cart.splice(idx, 1);
        renderOrderPanel();
      })
    );
    orderBox.querySelectorAll(".cart-rem").forEach((b) =>
      b.addEventListener("click", () => {
        cart.splice(Number(b.dataset.idx), 1);
        renderOrderPanel();
      })
    );
    orderBox.querySelector("#pdv-finish-btn")?.addEventListener("click", openPaymentModal);
  }

  function drawNewSale() {
    container.innerHTML = `
      <div class="card" style="margin-bottom:16px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;">
        <div style="display:flex;align-items:center;gap:12px;">
          <button id="pdv-back-btn" type="button" class="btn btn-outline">← Voltar</button>
          <h2 style="margin:0;font-size:18px;font-weight:800;">Nova Venda</h2>
        </div>
        <div class="form-hint">Adicione os produtos ao pedido e clique em Finalizar Compra</div>
      </div>

      <div class="grid-pdv">
        <div class="card">
          <div class="form-group">
            <input id="pdv-search" type="text" value="${escapeHtml(search)}" placeholder="Buscar produto por código ou descrição..." />
          </div>
          <div class="table-wrap pdv-catalog-wrap" style="max-height:540px;overflow-y:auto;">
            <table class="pdv-catalog-table">
              <thead>
                <tr>
                  <th>Código</th>
                  <th>Produto</th>
                  <th class="num">Preço</th>
                  <th>Qtd</th>
                  <th></th>
                </tr>
              </thead>
              <tbody id="pdv-search-tbody"></tbody>
            </table>
          </div>
        </div>

        <div id="pdv-order-panel" class="card"></div>
      </div>
    `;

    container.querySelector("#pdv-back-btn").addEventListener("click", async () => {
      mode = "list";
      await loadTodaySales();
      draw();
    });

    const searchInput = container.querySelector("#pdv-search");
    searchInput.addEventListener("input", (e) => {
      search = e.target.value;
      renderCatalogRows();
    });
    searchInput.focus();

    renderCatalogRows();
    renderOrderPanel();
  }

  function draw() {
    if (mode === "list") drawSalesList();
    else drawNewSale();
  }

  try {
    await Promise.all([loadTodaySales(), loadProductsAndConfig()]);
    draw();
  } catch (err) {
    container.innerHTML = `<div class="alert alert-danger">Erro ao carregar PDV: ${escapeHtml(err.message)}</div>`;
  }
}
