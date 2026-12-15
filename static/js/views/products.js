import { apiFetch, brl, escapeHtml, matchesProductQuery, showToast } from "../api.js";
import { WinMsg } from "../ui_patterns.js?v=20261212padroes3";

function computeEan13Client(seedNum) {
  const base = `789890${String(seedNum).padStart(6, "0")}`.slice(0, 12);
  let sum = 0;
  for (let i = 0; i < 12; i++) {
    const d = Number(base[11 - i]);
    sum += d * (i % 2 === 0 ? 3 : 1);
  }
  const dv = (10 - (sum % 10)) % 10;
  return base + String(dv);
}

export async function renderProducts(container) {
  container.innerHTML = `<div class="card">Carregando catálogo de roupas e parâmetros fiscais...</div>`;

  let catalogs = null;
  let config = null;
  let fiscalFields = []; // [{ key, label, group, visible, required }]
  let products = [];
  let search = "";
  let editingProduct = null; // null = list mode, object = form mode
  const ibsCbsActive = () => ![1, 2].includes(Number(config?.crt)) || new Date().getFullYear() >= 2027;

  async function loadAll() {
    const [cat, cfg, fcfg, prods] = await Promise.all([
      apiFetch("/api/fiscal/catalogs"),
      apiFetch("/api/fiscal/config"),
      apiFetch("/api/fiscal/fields-config"),
      apiFetch("/api/products"),
    ]);
    catalogs = cat;
    config = cfg;
    fiscalFields = fcfg.fields || [];
    products = prods;
  }

  function fieldCfg(key) {
    return fiscalFields.find((f) => f.key === key) || { visible: true, required: false };
  }

  function isVisible(key) {
    if (key === "ibs_cbs" && !ibsCbsActive()) return false;
    return Boolean(fieldCfg(key).visible);
  }

  function reqMark(key) {
    return fieldCfg(key).required ? " *" : "";
  }

  function newEmptyProduct() {
    return {
      id: null,
      codigo_interno: "",
      descricao: "",
      categoria: "Camisetas (Malha Cap. 61)",
      marca: "",
      composicao: "100% Algodão",
      ncm: "61091000",
      u_com: "UN",
      u_trib: "UN",
      sem_gtin: false,
      gtin: computeEan13Client(Math.floor(100000 + Math.random() * 899999)),
      preco_custo: 0,
      preco_venda: 99.9,
      usa_grade: true,
      estoque_unico: 0,
      estoque_minimo: 5,
      origem: 0,
      cest: "",
      csosn: "102",
      cst_icms: "00",
      aliq_icms: 18.0,
      red_bc_icms: 0.0,
      mva_st: 0.0,
      cfop_interno: "5102",
      cfop_interestadual: "6102",
      cst_pis: config?.crt === 3 ? "01" : (config?.cst_pis_padrao || "49"),
      aliq_pis: config?.crt === 3 ? 0.65 : 0.0,
      cst_cofins: config?.crt === 3 ? "01" : (config?.cst_cofins_padrao || "49"),
      aliq_cofins: config?.crt === 3 ? 3.0 : 0.0,
      cst_ibs_cbs: "000",
      c_class_trib: "000001",
      aliq_ibs_uf: config?.aliq_ibs_uf_padrao ?? 0.1,
      aliq_ibs_mun: config?.aliq_ibs_mun_padrao ?? 0.0,
      aliq_cbs: config?.aliq_cbs_padrao ?? 0.9,
      aliq_aprox_tributos: 26.4,
      ativo: true,
      variants: [
        { sku_variacao: "", tamanho: "P", cor: "Preto", gtin_variacao: "", estoque: 5, estoque_minimo: 2 },
        { sku_variacao: "", tamanho: "M", cor: "Preto", gtin_variacao: "", estoque: 8, estoque_minimo: 3 },
        { sku_variacao: "", tamanho: "G", cor: "Preto", gtin_variacao: "", estoque: 5, estoque_minimo: 2 },
      ],
    };
  }

  // ── Modal: Configuração Contábil de Campos Fiscais ─────────────────────────
  function openFiscalFieldsModal(onSaved) {
    const modalRoot = document.getElementById("modal-root");
    let draft = JSON.parse(JSON.stringify(fiscalFields));

    const applyPreset = (preset) => {
      const simplesKeys = new Set(["ncm", "u_com_utrib", "gtin", "origem", "csosn", "cest", "cfop_interno", "ibs_cbs"]);
      const simplesReq = new Set(["ncm", "u_com_utrib", "origem", "csosn", "cfop_interno", "ibs_cbs"]);
      const normalKeys = new Set([
        "ncm", "u_com_utrib", "gtin", "origem", "cst_icms", "cest",
        "aliq_icms_red_mva", "cfop_interno", "cfop_interestadual", "pis_cofins", "ibs_cbs",
      ]);
      const normalReq = new Set(["ncm", "u_com_utrib", "origem", "cst_icms", "cfop_interno", "pis_cofins", "ibs_cbs"]);

      draft = draft.map((f) => {
        if (preset === "all") {
          return { ...f, visible: true };
        }
        if (preset === "simples") {
          return { ...f, visible: simplesKeys.has(f.key), required: simplesReq.has(f.key) };
        }
        if (preset === "normal") {
          return { ...f, visible: normalKeys.has(f.key), required: normalReq.has(f.key) };
        }
        return f;
      });
      drawModal();
    };

    const drawModal = () => {
      const activeCount = draft.filter((f) => f.visible).length;
      const reqCount = draft.filter((f) => f.required).length;

      modalRoot.innerHTML = `
        <div class="modal-backdrop" id="ff-backdrop">
          <div class="modal-box" style="max-width:780px;">
            <div class="modal-head">
              <div>
                <strong>Configurar Campos Fiscais (Orientação Contábil)</strong>
                <div class="form-hint">${activeCount} exibido(s) no cadastro • ${reqCount} obrigatório(s)</div>
              </div>
              <button type="button" class="btn btn-outline btn-sm" id="ff-close">Fechar</button>
            </div>

            <div class="modal-body">
              <div class="alert alert-info">
                Selecione abaixo todos os campos fiscais necessários de acordo com o seu <strong>Contábil</strong>.
                Campos desmarcados ficam ocultos no cadastro de produtos (mantendo valores padrão seguros no banco para emissão).
              </div>

              <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:14px;">
                <button type="button" class="btn btn-outline btn-sm" id="ff-preset-simples">Padrão Simples Nacional (Enxuto)</button>
                <button type="button" class="btn btn-outline btn-sm" id="ff-preset-normal">Padrão Regime Normal (Presumido/Real)</button>
                <button type="button" class="btn btn-outline btn-sm" id="ff-preset-all">Exibir Todos os Campos</button>
              </div>

              <div class="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>Grupo</th>
                      <th>Campo Fiscal do Sistema</th>
                      <th style="text-align:center;width:130px;">Exibir no Cadastro</th>
                      <th style="text-align:center;width:140px;">Obrigatório (Contábil)</th>
                    </tr>
                  </thead>
                  <tbody>
                    ${draft
                      .map(
                        (f, idx) => `
                      <tr>
                        <td><span class="badge badge-neutral">${escapeHtml(f.group)}</span></td>
                        <td style="font-weight:600;">${escapeHtml(f.label)}</td>
                        <td style="text-align:center;">
                          <input type="checkbox" class="ff-vis" data-idx="${idx}" ${f.visible ? "checked" : ""} style="width:17px;height:17px;cursor:pointer;" />
                        </td>
                        <td style="text-align:center;">
                          <input type="checkbox" class="ff-req" data-idx="${idx}" ${f.required ? "checked" : ""} style="width:17px;height:17px;cursor:pointer;" />
                        </td>
                      </tr>`
                      )
                      .join("")}
                  </tbody>
                </table>
              </div>
            </div>

            <div class="modal-foot">
              <button type="button" class="btn btn-outline" id="ff-cancel">Cancelar</button>
              <button type="button" class="btn btn-primary" id="ff-save">Salvar Seleção Contábil</button>
            </div>
          </div>
        </div>
      `;

      const close = () => (modalRoot.innerHTML = "");
      modalRoot.querySelector("#ff-close").addEventListener("click", close);
      modalRoot.querySelector("#ff-cancel").addEventListener("click", close);
      modalRoot.querySelector("#ff-backdrop").addEventListener("click", (e) => {
        if (e.target.id === "ff-backdrop") close();
      });

      modalRoot.querySelector("#ff-preset-simples").addEventListener("click", () => applyPreset("simples"));
      modalRoot.querySelector("#ff-preset-normal").addEventListener("click", () => applyPreset("normal"));
      modalRoot.querySelector("#ff-preset-all").addEventListener("click", () => applyPreset("all"));

      modalRoot.querySelectorAll(".ff-vis").forEach((chk) =>
        chk.addEventListener("change", () => {
          const idx = Number(chk.dataset.idx);
          draft[idx].visible = chk.checked;
          if (!chk.checked) draft[idx].required = false;
          drawModal();
        })
      );

      modalRoot.querySelectorAll(".ff-req").forEach((chk) =>
        chk.addEventListener("change", () => {
          const idx = Number(chk.dataset.idx);
          draft[idx].required = chk.checked;
          if (chk.checked) draft[idx].visible = true;
          drawModal();
        })
      );

      modalRoot.querySelector("#ff-save").addEventListener("click", async () => {
        const btn = modalRoot.querySelector("#ff-save");
        btn.disabled = true;
        btn.textContent = "Salvando...";
        try {
          const res = await apiFetch("/api/fiscal/fields-config", {
            method: "PUT",
            body: JSON.stringify({
              fields: draft.map((f) => ({ key: f.key, visible: f.visible, required: f.required })),
            }),
          });
          fiscalFields = res.fields;
          close();
          showToast("Configuração de campos fiscais salva!", "success");
          if (onSaved) onSaved();
        } catch (err) {
          showToast(err.message, "error");
          btn.disabled = false;
          btn.textContent = "Salvar Seleção Contábil";
        }
      });
    };

    drawModal();
  }

  // ── Modal: Validador Sefaz sob demanda ─────────────────────────────────────
  function openSefazValidatorModal(validationResult) {
    const modalRoot = document.getElementById("modal-root");
    const errs = validationResult.errors || [];
    const warns = validationResult.warnings || [];
    const isSimples = config.crt in { 1: 1, 2: 1 };

    modalRoot.innerHTML = `
      <div class="modal-backdrop" id="sv-backdrop">
        <div class="modal-box" style="max-width:600px;">
          <div class="modal-head">
            <div style="display:flex;align-items:center;gap:10px;">
              <strong>Validador Sefaz Anti-Rejeição</strong>
              <span class="badge ${errs.length === 0 ? "badge-success" : "badge-danger"}">
                ${errs.length === 0 ? "Apto NF-e / NFC-e" : `${errs.length} Bloqueio(s)`}
              </span>
            </div>
            <button type="button" class="btn btn-outline btn-sm" id="sv-close">Fechar</button>
          </div>
          <div class="modal-body">
            <p class="form-hint" style="margin-top:0;">
              Validação preventiva contra regras da SEFAZ para vestuário (Regime: <strong>${isSimples ? "Simples Nacional" : "Regime Normal"}</strong>):
              NCM (Cap. 61/62), GTIN, CEST obrigatório para ST, CSOSN/CST, CFOP e PIS/COFINS${ibsCbsActive() ? ' e NT 2025.002 (IBS/CBS)' : ''}.
            </p>

            ${
              errs.length === 0
                ? `<div class="alert alert-success">Nenhum erro impeditivo detectado para emissão de NF-e (55) ou NFC-e (65).</div>`
                : errs
                    .map(
                      (e) => `<div class="alert alert-danger"><strong>${escapeHtml(e.rejeicao)}</strong> (${escapeHtml(e.campo)}): ${escapeHtml(e.mensagem)}</div>`
                    )
                    .join("")
            }
            ${warns
              .map(
                (w) => `<div class="alert alert-warn"><strong>${escapeHtml(w.rejeicao)}</strong>: ${escapeHtml(w.mensagem)}</div>`
              )
              .join("")}

            <div style="background:var(--surface-alt);border:1px solid var(--border);border-radius:8px;padding:12px;margin-top:12px;">
              <strong style="font-size:12.5px;">Resumo Fiscal Verificado da Peça</strong>
              <ul style="margin:8px 0 0;padding-left:18px;font-size:12px;color:var(--text-muted);display:flex;flex-direction:column;gap:4px;">
                <li><strong>NCM:</strong> <span class="mono">${escapeHtml(editingProduct.ncm)}</span> • <strong>Origem:</strong> ${editingProduct.origem}</li>
                <li><strong>${isSimples ? "CSOSN" : "CST ICMS"}:</strong> <span class="mono">${escapeHtml(isSimples ? editingProduct.csosn : editingProduct.cst_icms)}</span> • <strong>CEST:</strong> <span class="mono">${escapeHtml(editingProduct.cest || "Não informado")}</span></li>
                <li><strong>CFOP Interno / Ext:</strong> <span class="mono">${escapeHtml(editingProduct.cfop_interno)} / ${escapeHtml(editingProduct.cfop_interestadual)}</span></li>
                ${ibsCbsActive() ? `<li><strong>NT 2025.002 (IBS/CBS):</strong> CST <span class="mono">${escapeHtml(editingProduct.cst_ibs_cbs)}</span> • cClassTrib <span class="mono">${escapeHtml(editingProduct.c_class_trib)}</span></li>` : ''}
              </ul>
            </div>
          </div>
          <div class="modal-foot">
            <button type="button" class="btn btn-primary" id="sv-ok">Entendido</button>
          </div>
        </div>
      </div>
    `;

    const close = () => (modalRoot.innerHTML = "");
    modalRoot.querySelector("#sv-close").addEventListener("click", close);
    modalRoot.querySelector("#sv-ok").addEventListener("click", close);
    modalRoot.querySelector("#sv-backdrop").addEventListener("click", (e) => {
      if (e.target.id === "sv-backdrop") close();
    });
  }

  // ── Lista de Produtos ──────────────────────────────────────────────────────
  function renderList() {
    const isSimples = config.crt in { 1: 1, 2: 1 };
    const visCount = fiscalFields.filter((f) => f.visible).length;

    container.innerHTML = `
      <div class="card" style="margin-bottom:16px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:12px;">
        <div style="display:flex;gap:10px;flex:1;min-width:240px;">
          <input id="prod-search" type="text" value="${escapeHtml(search)}" placeholder="Buscar por código interno, descrição, NCM (61/62) ou GTIN..." />
          <button id="prod-clear-btn" class="btn btn-outline" style="display:${search ? "inline-flex" : "none"};">Limpar</button>
        </div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <button id="prod-fields-cfg-btn" class="btn btn-outline">
            Campos Fiscais (${visCount}/${fiscalFields.length})
          </button>
          <button id="prod-new-btn" class="btn btn-primary">+ Cadastrar Roupa (NF-e / NFC-e)</button>
        </div>
      </div>

      <div class="card">
        <div class="card-header">
          <h3 id="prod-count-title" class="card-title">Catálogo de Roupas &amp; Parâmetros Fiscais (${products.length})</h3>
          <span class="badge badge-info">Regime: ${isSimples ? "Simples Nacional (CSOSN)" : "Regime Normal (CST)"}</span>
        </div>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Código / Descrição da Peça</th>
                <th>NCM / CEST</th>
                <th>GTIN / UN</th>
                <th>Tributação (${isSimples ? "CSOSN" : "CST"})${ibsCbsActive() ? ' + NT 2025.002' : ''}</th>
                <th>Grade / Estoque</th>
                <th class="num">Preço Venda</th>
                <th>Status SEFAZ</th>
                <th>Ações</th>
              </tr>
            </thead>
            <tbody id="prod-tbody"></tbody>
          </table>
        </div>
      </div>
    `;

    const renderRows = () => {
      const filtered = products.filter((p) => matchesProductQuery(p, search));
      const countEl = container.querySelector("#prod-count-title");
      const clearBtn = container.querySelector("#prod-clear-btn");
      const tbody = container.querySelector("#prod-tbody");

      if (countEl) {
        countEl.textContent = `Catálogo de Roupas & Parâmetros Fiscais (${filtered.length}${
          search.trim() ? ` de ${products.length}` : ""
        })`;
      }
      if (clearBtn) {
        clearBtn.style.display = search ? "inline-flex" : "none";
      }

      tbody.innerHTML = filtered.length
        ? filtered
            .map((p) => {
              const sefazOk = p.validacao_sefaz?.valid;
              return `
                <tr>
                  <td>
                    <div class="mono" style="font-weight:700;font-size:12px;color:var(--primary);">${escapeHtml(p.codigo_interno)}</div>
                    <div style="font-weight:600;">${escapeHtml(p.descricao)}</div>
                    <div class="form-hint">${escapeHtml(p.categoria)}${p.composicao ? ` • ${escapeHtml(p.composicao)}` : ""}</div>
                  </td>
                  <td class="mono" style="font-size:12px;">
                    NCM: <strong>${escapeHtml(p.ncm)}</strong>
                    ${p.cest ? `<br/><span class="form-hint">CEST: ${escapeHtml(p.cest)}</span>` : ""}
                  </td>
                  <td class="mono" style="font-size:12px;">
                    ${p.sem_gtin ? `<span class="badge badge-neutral">SEM GTIN</span>` : escapeHtml(p.gtin)}
                    <div class="form-hint">UN: ${escapeHtml(p.u_com)} / ${escapeHtml(p.u_trib)}</div>
                  </td>
                  <td style="font-size:12px;">
                    <div>Orig ${p.origem} • ${isSimples ? `CSOSN ${escapeHtml(p.csosn)}` : `CST ${escapeHtml(p.cst_icms)}`} • CFOP ${escapeHtml(p.cfop_interno)}</div>
                    ${ibsCbsActive() ? `<div class="form-hint">IBS/CBS: CST ${escapeHtml(p.cst_ibs_cbs)} • cClass ${escapeHtml(p.c_class_trib)} (${(p.aliq_ibs_uf + p.aliq_ibs_mun + p.aliq_cbs).toFixed(2)}%)</div>` : ''}
                  </td>
                  <td>
                    <div style="font-weight:700;${p.estoque_baixo ? "color:var(--amber);" : ""}">${p.estoque_total} ${escapeHtml(p.u_com)}</div>
                    ${
                      p.usa_grade
                        ? `<div class="form-hint">${p.variants.map((v) => `${escapeHtml(v.tamanho)}/${escapeHtml(v.cor)}:${v.estoque}`).join(" · ")}</div>`
                        : `<div class="form-hint">Estoque único</div>`
                    }
                  </td>
                  <td class="num" style="font-weight:700;">${brl(p.preco_venda)}</td>
                  <td>
                    ${
                      sefazOk
                        ? `<span class="badge badge-success">Apto SEFAZ</span>`
                        : `<span class="badge badge-danger">Revisar</span>`
                    }
                    ${!p.ativo ? `<br/><span class="badge badge-neutral" style="margin-top:4px;">Inativo</span>` : ""}
                  </td>
                  <td>
                    <div style="display:flex;gap:6px;flex-wrap:wrap;">
                      <button class="btn btn-outline btn-sm prod-edit-btn" data-id="${p.id}">Editar</button>
                      <button class="btn btn-outline btn-sm prod-clone-btn" data-id="${p.id}">Replicar</button>
                      <button class="btn btn-outline btn-sm prod-del-btn" data-id="${p.id}" style="color:var(--danger);">Excluir</button>
                    </div>
                  </td>
                </tr>`;
            })
            .join("")
        : `<tr class="grid-empty-row"><td colspan="8">Nenhum produto encontrado para "<strong>${escapeHtml(search)}</strong>".</td></tr>`;

      tbody.querySelectorAll(".prod-edit-btn").forEach((b) =>
        b.addEventListener("click", () => {
          const found = products.find((x) => x.id === Number(b.dataset.id));
          if (found) {
            editingProduct = JSON.parse(JSON.stringify(found));
            renderForm();
          }
        })
      );
      tbody.querySelectorAll(".prod-clone-btn").forEach((b) =>
        b.addEventListener("click", () => {
          const found = products.find((x) => x.id === Number(b.dataset.id));
          if (found) openReplicateProductModal(found);
        })
      );
      tbody.querySelectorAll(".prod-del-btn").forEach((b) =>
        b.addEventListener("click", async () => {
          if (!(await WinMsg.confirm("Deseja remover/inativar este produto?", { title: "Excluir Produto" }))) return;
          try {
            const res = await apiFetch(`/api/products/${b.dataset.id}`, { method: "DELETE" });
            showToast(res.message, "success");
            await loadAll();
            renderList();
          } catch (err) {
            showToast(err.message, "error");
          }
        })
      );
    };

    const searchInput = container.querySelector("#prod-search");
    searchInput.addEventListener("input", (e) => {
      search = e.target.value;
      renderRows();
    });
    container.querySelector("#prod-clear-btn").addEventListener("click", () => {
      search = "";
      searchInput.value = "";
      renderRows();
      searchInput.focus();
    });
    container.querySelector("#prod-fields-cfg-btn").addEventListener("click", () => {
      openFiscalFieldsModal(() => renderList());
    });
    container.querySelector("#prod-new-btn").addEventListener("click", () => {
      editingProduct = newEmptyProduct();
      renderForm();
    });

    renderRows();
  }

  // ── Modal: Replicar Produto (mantém configurações fiscais) ────────────────
  function openReplicateProductModal(source) {
    const modalRoot = document.getElementById("modal-root");
    const isSimples = config.crt in { 1: 1, 2: 1 };
    const initialStock = source.usa_grade ? Number(source.estoque_total || 0) : Number(source.estoque_unico || 0);

    const buildReplicatedPayload = () => {
      const cloned = JSON.parse(JSON.stringify(source));
      delete cloned.id;
      delete cloned.validacao_sefaz;
      delete cloned.estoque_total;
      delete cloned.estoque_baixo;
      delete cloned.created_at;
      delete cloned.updated_at;
      return {
        ...cloned,
        id: null,
        codigo_interno: (modalRoot.querySelector("#rep-codigo")?.value ?? "").trim(),
        categoria: (modalRoot.querySelector("#rep-categoria")?.value ?? "").trim(),
        descricao: (modalRoot.querySelector("#rep-descricao")?.value ?? "").trim(),
        preco_custo: Number(modalRoot.querySelector("#rep-pcusto")?.value || 0),
        preco_venda: Number(modalRoot.querySelector("#rep-pvenda")?.value || 0),
        usa_grade: false,
        estoque_unico: parseInt(modalRoot.querySelector("#rep-est-unico")?.value || "0", 10),
        estoque_minimo: Number(source.estoque_minimo ?? 5),
        gtin: source.sem_gtin ? "" : computeEan13Client(Math.floor(100000 + Math.random() * 899999)),
        ativo: true,
        variants: [],
      };
    };

    modalRoot.innerHTML = `
      <div class="modal-backdrop" id="rep-backdrop">
        <div class="modal-box" style="max-width:620px;">
          <div class="modal-head">
            <div>
              <strong>Replicar Produto: ${escapeHtml(source.codigo_interno)}</strong>
              <div class="form-hint">Cria um novo produto mantendo as configurações fiscais atuais</div>
            </div>
            <button type="button" class="btn btn-outline btn-sm" id="rep-close">Fechar</button>
          </div>

          <div class="modal-body">
            <div class="alert alert-info" style="margin-bottom:14px;">
              <strong>Fiscal mantido:</strong>
              NCM <span class="mono">${escapeHtml(source.ncm)}</span> •
              Orig ${source.origem} •
              ${isSimples ? `CSOSN <span class="mono">${escapeHtml(source.csosn)}</span>` : `CST <span class="mono">${escapeHtml(source.cst_icms)}</span>`} •
              CFOP <span class="mono">${escapeHtml(source.cfop_interno)}</span> •
              PIS/COFINS <span class="mono">${escapeHtml(source.cst_pis)}/${escapeHtml(source.cst_cofins)}</span>
            </div>

            <div class="grid-2">
              <div class="form-group">
                <label for="rep-codigo">Código Interno (SKU) *</label>
                <input id="rep-codigo" type="text" value="" placeholder="Novo código (base: ${escapeHtml(source.codigo_interno)})" />
              </div>
              <div class="form-group">
                <label for="rep-categoria">Categoria / Tipo de Peça *</label>
                <input id="rep-categoria" type="text" value="${escapeHtml(source.categoria)}" />
              </div>
            </div>

            <div class="form-group">
              <label for="rep-descricao">Descrição Clara e Exata da Peça *</label>
              <input id="rep-descricao" type="text" value="${escapeHtml(source.descricao)}" />
            </div>

            <div class="grid-3">
              <div class="form-group" style="margin-bottom:0;">
                <label for="rep-pcusto">Preço de Custo (R$)</label>
                <input id="rep-pcusto" type="number" step="0.01" min="0" value="${Number(source.preco_custo || 0)}" />
              </div>
              <div class="form-group" style="margin-bottom:0;">
                <label for="rep-pvenda">Preço Unitário de Venda (R$) *</label>
                <input id="rep-pvenda" type="number" step="0.01" min="0.01" value="${Number(source.preco_venda || 0)}" />
              </div>
              <div class="form-group" style="margin-bottom:0;">
                <label for="rep-est-unico">Estoque Atual (Peça Única)</label>
                <input id="rep-est-unico" type="number" min="0" value="${initialStock}" />
              </div>
            </div>
          </div>

          <div class="modal-foot" style="justify-content:space-between;flex-wrap:wrap;gap:8px;">
            <button type="button" class="btn btn-outline" id="rep-full-edit">Edição Completa</button>
            <div style="display:flex;gap:8px;">
              <button type="button" class="btn btn-outline" id="rep-cancel">Cancelar</button>
              <button type="button" class="btn btn-primary" id="rep-save">Cadastrar Produto</button>
            </div>
          </div>
        </div>
      </div>
    `;

    const close = () => (modalRoot.innerHTML = "");
    modalRoot.querySelector("#rep-close").addEventListener("click", close);
    modalRoot.querySelector("#rep-cancel").addEventListener("click", close);
    modalRoot.querySelector("#rep-backdrop").addEventListener("click", (e) => {
      if (e.target.id === "rep-backdrop") close();
    });

    const skuInput = modalRoot.querySelector("#rep-codigo");
    skuInput.focus();

    modalRoot.querySelector("#rep-full-edit").addEventListener("click", () => {
      editingProduct = buildReplicatedPayload();
      close();
      renderForm();
    });

    modalRoot.querySelector("#rep-save").addEventListener("click", async () => {
      const payload = buildReplicatedPayload();
      if (!payload.codigo_interno) {
        showToast("Informe o novo Código Interno (SKU) para cadastrar o produto replicado.", "error");
        skuInput.focus();
        return;
      }
      if (!payload.categoria || !payload.descricao) {
        showToast("Preencha a Categoria / Tipo de Peça e a Descrição Clara e Exata da Peça.", "error");
        return;
      }
      if (!(payload.preco_venda > 0)) {
        showToast("Informe um Preço Unitário de Venda maior que zero.", "error");
        modalRoot.querySelector("#rep-pvenda")?.focus();
        return;
      }
      if (Number.isNaN(payload.estoque_unico) || payload.estoque_unico < 0) {
        showToast("Informe um Estoque Atual válido (maior ou igual a zero).", "error");
        modalRoot.querySelector("#rep-est-unico")?.focus();
        return;
      }

      const btn = modalRoot.querySelector("#rep-save");
      btn.disabled = true;
      btn.textContent = "Cadastrando...";
      try {
        await apiFetch("/api/products", {
          method: "POST",
          body: JSON.stringify(payload),
        });
        close();
        showToast("Produto replicado e cadastrado com validação SEFAZ aprovada!", "success");
        await loadAll();
        renderList();
      } catch (err) {
        if (err.detail?.errors) {
          close();
          editingProduct = payload;
          renderForm();
          openSefazValidatorModal({
            valid: false,
            errors: err.detail.errors,
            warnings: err.detail.warnings || [],
          });
        }
        showToast(err.message, "error");
        btn.disabled = false;
        btn.textContent = "Cadastrar Produto";
      }
    });
  }

  // ── Formulário Enxuto de Produto (conforme Campos Fiscais configurados) ────
  function renderForm() {
    let activeTab = "ident";
    const isSimples = config.crt in { 1: 1, 2: 1 };

    const tab2Keys = ["origem", "csosn", "cst_icms", "cest", "aliq_icms_red_mva", "cfop_interno", "cfop_interestadual", "pis_cofins", "ibs_cbs", "aliq_aprox_tributos"];
    const hasTab2Fields = () => tab2Keys.some((k) => isVisible(k));

    const collectPayloadFromDom = () => {
      const val = (id) => container.querySelector(`#${id}`)?.value;
      const num = (id, def = 0) => {
        const raw = container.querySelector(`#${id}`)?.value;
        return raw === undefined || raw === "" ? def : Number(raw);
      };
      const chk = (id) => container.querySelector(`#${id}`)?.checked;

      if (container.querySelector("#f-codigo")) {
        editingProduct.codigo_interno = (val("f-codigo") ?? "").trim();
        editingProduct.descricao = (val("f-descricao") ?? "").trim();
        editingProduct.categoria = (val("f-categoria") ?? "").trim();
        editingProduct.marca = (val("f-marca") ?? "").trim();
        editingProduct.composicao = (val("f-composicao") ?? "").trim();
        if (container.querySelector("#f-ncm")) editingProduct.ncm = (val("f-ncm") ?? "").trim();
        if (container.querySelector("#f-ucom")) editingProduct.u_com = (val("f-ucom") ?? "UN").trim().toUpperCase();
        if (container.querySelector("#f-utrib")) editingProduct.u_trib = (val("f-utrib") ?? "UN").trim().toUpperCase();
        if (container.querySelector("#f-sem-gtin")) {
          editingProduct.sem_gtin = Boolean(chk("f-sem-gtin"));
          editingProduct.gtin = editingProduct.sem_gtin ? "" : (val("f-gtin") ?? "").trim();
        }
        editingProduct.preco_custo = num("f-pcusto", editingProduct.preco_custo);
        editingProduct.preco_venda = num("f-pvenda", editingProduct.preco_venda);
        editingProduct.usa_grade = Boolean(chk("f-usa-grade"));
        if (container.querySelector("#f-est-unico")) {
          editingProduct.estoque_unico = parseInt(val("f-est-unico") || "0", 10);
          editingProduct.estoque_minimo = parseInt(val("f-est-min") || "5", 10);
        }
        editingProduct.ativo = Boolean(chk("f-ativo"));

        if (editingProduct.usa_grade) {
          const rows = container.querySelectorAll(".variant-row");
          editingProduct.variants = Array.from(rows).map((tr) => ({
            id: tr.dataset.vid ? Number(tr.dataset.vid) : null,
            sku_variacao: tr.querySelector(".v-sku").value.trim() || `${editingProduct.codigo_interno}-${tr.querySelector(".v-tam").value.trim()}`,
            tamanho: tr.querySelector(".v-tam").value.trim(),
            cor: tr.querySelector(".v-cor").value.trim(),
            gtin_variacao: tr.querySelector(".v-gtin").value.trim(),
            estoque: parseInt(tr.querySelector(".v-est").value || "0", 10),
            estoque_minimo: parseInt(tr.querySelector(".v-min").value || "3", 10),
          }));
        }
      }

      if (container.querySelector("#tab2-marker")) {
        if (container.querySelector("#f-origem")) editingProduct.origem = parseInt(val("f-origem") || "0", 10);
        if (container.querySelector("#f-cest")) editingProduct.cest = (val("f-cest") ?? "").trim();
        if (container.querySelector("#f-csosn")) editingProduct.csosn = val("f-csosn");
        if (container.querySelector("#f-cst-icms")) editingProduct.cst_icms = val("f-cst-icms");
        if (container.querySelector("#f-aliq-icms")) {
          editingProduct.aliq_icms = num("f-aliq-icms", 18);
          editingProduct.red_bc_icms = num("f-red-bc", 0);
          editingProduct.mva_st = num("f-mva-st", 0);
        }
        if (container.querySelector("#f-cfop-int")) editingProduct.cfop_interno = (val("f-cfop-int") ?? "").trim();
        if (container.querySelector("#f-cfop-ext")) editingProduct.cfop_interestadual = (val("f-cfop-ext") ?? "").trim();
        if (container.querySelector("#f-cst-pis")) {
          editingProduct.cst_pis = val("f-cst-pis");
          editingProduct.aliq_pis = [1, 2].includes(Number(config?.crt)) || editingProduct.cst_pis === "07" ? 0 : num("f-aliq-pis", 0);
          editingProduct.cst_cofins = val("f-cst-cofins");
          editingProduct.aliq_cofins = [1, 2].includes(Number(config?.crt)) || editingProduct.cst_cofins === "07" ? 0 : num("f-aliq-cofins", 0);
        }
        if (container.querySelector("#f-cst-ibscbs")) {
          editingProduct.cst_ibs_cbs = val("f-cst-ibscbs");
          editingProduct.c_class_trib = (val("f-cclasstrib") ?? "").trim();
          editingProduct.aliq_ibs_uf = num("f-aliq-ibs-uf", 0.1);
          editingProduct.aliq_ibs_mun = num("f-aliq-ibs-mun", 0);
          editingProduct.aliq_cbs = num("f-aliq-cbs", 0.9);
        }
        if (container.querySelector("#f-aliq-aprox")) {
          editingProduct.aliq_aprox_tributos = num("f-aliq-aprox", 26.4);
        }
      }
      return editingProduct;
    };

    const drawForm = () => {
      const p = editingProduct;
      const showTab2 = hasTab2Fields();
      if (activeTab === "fiscal" && !showTab2) activeTab = "ident";

      container.innerHTML = `
        <div class="card" style="margin-bottom:16px;display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;">
          <div>
            <h2 style="margin:0;font-size:17px;">${p.id ? `Editar Peça: ${escapeHtml(p.codigo_interno)}` : "Novo Cadastro de Roupa"}</h2>
            <div class="form-hint">Exibindo apenas os campos selecionados em <strong>Campos Fiscais</strong> pelo Contábil.</div>
          </div>
          <div style="display:flex;gap:8px;flex-wrap:wrap;">
            <button type="button" class="btn btn-outline" id="form-fields-cfg">Campos Fiscais</button>
            <button type="button" class="btn btn-outline" id="form-sefaz-btn">Validador Sefaz</button>
            <button type="button" class="btn btn-outline" id="form-cancel">Voltar à Lista</button>
            <button type="button" class="btn btn-primary" id="form-save">Salvar Cadastro</button>
          </div>
        </div>

        <div class="card">
          ${
            showTab2
              ? `<div class="tabs">
                  <button type="button" class="tab-btn ${activeTab === "ident" ? "active" : ""}" data-tab="ident">
                    1. Dados da Peça &amp; Grade
                  </button>
                  <button type="button" class="tab-btn ${activeTab === "fiscal" ? "active" : ""}" data-tab="fiscal">
                    2. Campos Fiscais Necessários
                  </button>
                </div>`
              : ""
          }

          ${
            activeTab === "ident"
              ? `
            <div class="grid-2">
              <div class="form-group">
                <label>Código Interno (SKU) *</label>
                <input id="f-codigo" type="text" value="${escapeHtml(p.codigo_interno)}" placeholder="Ex.: CAM-MAL-007" />
              </div>
              <div class="form-group">
                <label>Categoria / Tipo de Peça *</label>
                <input id="f-categoria" type="text" value="${escapeHtml(p.categoria)}" placeholder="Ex.: Camisetas (Malha Cap. 61)" />
              </div>
            </div>

            <div class="form-group">
              <label>Descrição Clara e Exata da Peça *</label>
              <input id="f-descricao" type="text" value="${escapeHtml(p.descricao)}" placeholder="Ex.: Camiseta Feminina Gola V Malha Viscolycra 96% Viscose 4% Elastano" />
            </div>

            <div class="grid-2">
              <div class="form-group">
                <label>Composição / Tecido</label>
                <input id="f-composicao" type="text" value="${escapeHtml(p.composicao)}" placeholder="Ex.: 100% Algodão" />
              </div>
              <div class="form-group">
                <label>Marca</label>
                <input id="f-marca" type="text" value="${escapeHtml(p.marca)}" placeholder="Ex.: Atelier Store" />
              </div>
            </div>

            ${
              isVisible("ncm")
                ? `<div class="grid-2">
                    <div class="form-group">
                      <label>NCM (8 dígitos — Cap. 61 Malha / 62 Plano)${reqMark("ncm")}</label>
                      <input id="f-ncm" class="mono" type="text" maxlength="8" value="${escapeHtml(p.ncm)}" placeholder="61091000" />
                    </div>
                    <div class="form-group">
                      <label>Assistente NCM Vestuário (Cap. 61 / 62)</label>
                      <select id="f-ncm-helper">
                        <option value="">-- Selecione para preencher NCM --</option>
                        ${catalogs.ncm_vestuario
                          .map(
                            (n) => `<option value="${n.ncm}" ${n.ncm === p.ncm ? "selected" : ""}>${n.ncm} [${n.capitulo}] - ${escapeHtml(n.descricao)}</option>`
                          )
                          .join("")}
                      </select>
                    </div>
                  </div>`
                : ""
            }

            <div class="grid-3">
              ${
                isVisible("u_com_utrib")
                  ? `<div class="form-group">
                      <label>Unidade Comercial${reqMark("u_com_utrib")}</label>
                      <select id="f-ucom">
                        ${["UN", "PC", "CJ", "KIT"].map((u) => `<option value="${u}" ${p.u_com === u ? "selected" : ""}>${u}</option>`).join("")}
                      </select>
                    </div>
                    <div class="form-group">
                      <label>Unidade Tributável${reqMark("u_com_utrib")}</label>
                      <select id="f-utrib">
                        ${["UN", "PC", "CJ", "KIT"].map((u) => `<option value="${u}" ${p.u_trib === u ? "selected" : ""}>${u}</option>`).join("")}
                      </select>
                    </div>`
                  : ""
              }
              <div class="form-group" style="justify-content:center;">
                <label style="display:flex;align-items:center;gap:8px;margin-top:18px;cursor:pointer;">
                  <input id="f-ativo" type="checkbox" ${p.ativo ? "checked" : ""} style="width:auto;" />
                  Produto Ativo para Venda
                </label>
              </div>
            </div>

            ${
              isVisible("gtin")
                ? `<div class="grid-2" style="align-items:end;">
                    <div class="form-group">
                      <label>Código de Barras (GTIN-8/12/13/14)${reqMark("gtin")}</label>
                      <div style="display:flex;gap:6px;">
                        <input id="f-gtin" class="mono" type="text" value="${escapeHtml(p.gtin)}" ${p.sem_gtin ? "disabled" : ""} placeholder="789..." />
                        <button type="button" class="btn btn-outline btn-sm" id="btn-gen-ean" ${p.sem_gtin ? "disabled" : ""}>Gerar EAN-13</button>
                      </div>
                    </div>
                    <div class="form-group">
                      <label style="display:flex;align-items:center;gap:8px;cursor:pointer;padding:8px 0;">
                        <input id="f-sem-gtin" type="checkbox" ${p.sem_gtin ? "checked" : ""} style="width:auto;" />
                        Peça sem código de barras (enviar <strong>SEM GTIN</strong>)
                      </label>
                    </div>
                  </div>`
                : ""
            }

            <div class="grid-2">
              <div class="form-group">
                <label>Preço de Custo (R$)</label>
                <input id="f-pcusto" type="number" step="0.01" min="0" value="${p.preco_custo}" />
              </div>
              <div class="form-group">
                <label>Preço Unitário de Venda (R$) *</label>
                <input id="f-pvenda" type="number" step="0.01" min="0.01" value="${p.preco_venda}" />
              </div>
            </div>

            <div style="border-top:1px solid var(--border);padding-top:14px;margin-top:6px;">
              <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:10px;flex-wrap:wrap;gap:8px;">
                <label style="display:flex;align-items:center;gap:8px;font-weight:700;cursor:pointer;">
                  <input id="f-usa-grade" type="checkbox" ${p.usa_grade ? "checked" : ""} style="width:auto;" />
                  Controle por Grade (Variações de Tamanho e Cor)
                </label>
                ${
                  p.usa_grade
                    ? `<button type="button" class="btn btn-outline btn-sm" id="btn-add-variant">+ Adicionar Variação</button>`
                    : ""
                }
              </div>

              ${
                p.usa_grade
                  ? `<div class="table-wrap">
                      <table>
                        <thead>
                          <tr>
                            <th>SKU Variação</th>
                            <th>Tamanho</th>
                            <th>Cor</th>
                            <th>EAN (opc.)</th>
                            <th>Estoque</th>
                            <th>Mín.</th>
                            <th></th>
                          </tr>
                        </thead>
                        <tbody id="variants-tbody">
                          ${p.variants
                            .map(
                              (v, idx) => `
                            <tr class="variant-row" data-vid="${v.id || ""}">
                              <td><input class="v-sku mono" type="text" value="${escapeHtml(v.sku_variacao)}" placeholder="SKU-P-PT" /></td>
                              <td><input class="v-tam" type="text" value="${escapeHtml(v.tamanho)}" placeholder="P/M/G/40" style="width:72px;" /></td>
                              <td><input class="v-cor" type="text" value="${escapeHtml(v.cor)}" placeholder="Preto" /></td>
                              <td><input class="v-gtin mono" type="text" value="${escapeHtml(v.gtin_variacao || "")}" placeholder="Opcional" /></td>
                              <td><input class="v-est" type="number" min="0" value="${v.estoque}" style="width:70px;" /></td>
                              <td><input class="v-min" type="number" min="0" value="${v.estoque_minimo}" style="width:62px;" /></td>
                              <td><button type="button" class="btn btn-outline btn-sm btn-rem-var" data-idx="${idx}" style="color:var(--danger);">×</button></td>
                            </tr>`
                            )
                            .join("")}
                        </tbody>
                      </table>
                    </div>`
                  : `<div class="grid-2">
                      <div class="form-group">
                        <label>Estoque Atual (Peça Única)</label>
                        <input id="f-est-unico" type="number" min="0" value="${p.estoque_unico}" />
                      </div>
                      <div class="form-group">
                        <label>Estoque Mínimo</label>
                        <input id="f-est-min" type="number" min="0" value="${p.estoque_minimo}" />
                      </div>
                    </div>`
              }
            </div>
            `
              : `
            <div id="tab2-marker"></div>
            <div class="alert alert-info">
              Regime da empresa: <strong>${isSimples ? "Simples Nacional" : "Regime Normal"}</strong>.
              Mostrando apenas os campos habilitados em <strong>Campos Fiscais</strong>.
            </div>

            <div class="grid-2">
              ${
                isVisible("origem")
                  ? `<div class="form-group">
                      <label>Origem da Mercadoria (0 a 8)${reqMark("origem")}</label>
                      <select id="f-origem">
                        ${catalogs.origens
                          .map((o) => `<option value="${o.codigo}" ${String(p.origem) === o.codigo ? "selected" : ""}>${escapeHtml(o.descricao)}</option>`)
                          .join("")}
                      </select>
                    </div>`
                  : ""
              }
              ${
                isVisible("cest")
                  ? `<div class="form-group">
                      <label>CEST (7 dígitos — Obrigatório se houver ST)${reqMark("cest")}</label>
                      <div style="display:flex;gap:6px;">
                        <input id="f-cest" class="mono" type="text" maxlength="7" value="${escapeHtml(p.cest)}" placeholder="Ex.: 2805900" />
                        <button type="button" class="btn btn-outline btn-sm" id="btn-cest-roupa">2805900</button>
                      </div>
                    </div>`
                  : ""
              }
            </div>

            <div class="grid-2">
              ${
                isVisible("csosn")
                  ? `<div class="form-group">
                      <label>CSOSN (Simples Nacional)${reqMark("csosn")}</label>
                      <select id="f-csosn">
                        ${catalogs.csosn
                          .map((c) => `<option value="${c.codigo}" ${p.csosn === c.codigo ? "selected" : ""}>${escapeHtml(c.descricao)}</option>`)
                          .join("")}
                      </select>
                    </div>`
                  : ""
              }
              ${
                isVisible("cst_icms")
                  ? `<div class="form-group">
                      <label>CST ICMS (Regime Normal)${reqMark("cst_icms")}</label>
                      <select id="f-cst-icms">
                        ${catalogs.cst_icms
                          .map((c) => `<option value="${c.codigo}" ${p.cst_icms === c.codigo ? "selected" : ""}>${escapeHtml(c.descricao)}</option>`)
                          .join("")}
                      </select>
                    </div>`
                  : ""
              }
            </div>

            ${
              isVisible("aliq_icms_red_mva")
                ? `<div class="grid-3">
                    <div class="form-group">
                      <label>Alíquota ICMS (%)${reqMark("aliq_icms_red_mva")}</label>
                      <input id="f-aliq-icms" type="number" step="0.01" min="0" value="${p.aliq_icms}" />
                    </div>
                    <div class="form-group">
                      <label>Redução Base ICMS (%)</label>
                      <input id="f-red-bc" type="number" step="0.01" min="0" value="${p.red_bc_icms}" />
                    </div>
                    <div class="form-group">
                      <label>MVA ST (%)</label>
                      <input id="f-mva-st" type="number" step="0.01" min="0" value="${p.mva_st}" />
                    </div>
                  </div>`
                : ""
            }

            <div class="grid-2">
              ${
                isVisible("cfop_interno")
                  ? `<div class="form-group">
                      <label>CFOP Venda Interna (NFC-e / NF-e)${reqMark("cfop_interno")}</label>
                      <input id="f-cfop-int" class="mono" type="text" maxlength="4" value="${escapeHtml(p.cfop_interno)}" placeholder="5102 ou 5405" />
                    </div>`
                  : ""
              }
              ${
                isVisible("cfop_interestadual")
                  ? `<div class="form-group">
                      <label>CFOP Venda Interestadual (NF-e 55)${reqMark("cfop_interestadual")}</label>
                      <input id="f-cfop-ext" class="mono" type="text" maxlength="4" value="${escapeHtml(p.cfop_interestadual)}" placeholder="6102 ou 6404" />
                    </div>`
                  : ""
              }
            </div>

            ${
              isVisible("pis_cofins")
                ? `<div class="alert alert-warn" style="margin-top:4px;">
                    <strong>PIS/COFINS Vestuário:</strong> Itens de vestuário <strong>não</strong> estão no regime monofásico (não utilize CST 04).
                  </div>
                  <div class="grid-2">
                    <div class="form-group">
                      <label>CST PIS Saída${reqMark("pis_cofins")}</label>
                      <select id="f-cst-pis">
                        ${catalogs.cst_pis_cofins
                          .map((c) => `<option value="${c.codigo}" ${p.cst_pis === c.codigo ? "selected" : ""}>${escapeHtml(c.descricao)}</option>`)
                          .join("")}
                      </select>
                    </div>
                    <div class="form-group">
                      <label>Alíquota PIS (%)</label>
                      <input id="f-aliq-pis" type="number" step="0.01" min="0" value="${[1, 2].includes(Number(config?.crt)) || p.cst_pis === '07' ? 0 : p.aliq_pis}" ${[1, 2].includes(Number(config?.crt)) || p.cst_pis === '07' ? 'disabled' : ''} />
                    </div>
                  </div>
                  <div class="grid-2">
                    <div class="form-group">
                      <label>CST COFINS Saída${reqMark("pis_cofins")}</label>
                      <select id="f-cst-cofins">
                        ${catalogs.cst_pis_cofins
                          .map((c) => `<option value="${c.codigo}" ${p.cst_cofins === c.codigo ? "selected" : ""}>${escapeHtml(c.descricao)}</option>`)
                          .join("")}
                      </select>
                    </div>
                    <div class="form-group">
                      <label>Alíquota COFINS (%)</label>
                      <input id="f-aliq-cofins" type="number" step="0.01" min="0" value="${[1, 2].includes(Number(config?.crt)) || p.cst_cofins === '07' ? 0 : p.aliq_cofins}" ${[1, 2].includes(Number(config?.crt)) || p.cst_cofins === '07' ? 'disabled' : ''} />
                    </div>
                  </div>`
                : ""
            }

            ${
              isVisible("ibs_cbs")
                ? `<div style="background:var(--primary-soft);border:1px solid #c7d2fe;border-radius:8px;padding:14px;margin-top:8px;">
                    <div style="font-weight:700;color:var(--primary);margin-bottom:10px;">
                      Reforma Tributária — NT 2025.002 / LC 214/2025 (IBS &amp; CBS + cClassTrib)${reqMark("ibs_cbs")}
                    </div>
                    <div class="grid-2">
                      <div class="form-group">
                        <label>CST IBS / CBS (3 dígitos)${reqMark("ibs_cbs")}</label>
                        <select id="f-cst-ibscbs">
                          ${catalogs.cst_ibs_cbs
                            .map((c) => `<option value="${c.codigo}" ${p.cst_ibs_cbs === c.codigo ? "selected" : ""}>${escapeHtml(c.descricao)}</option>`)
                            .join("")}
                        </select>
                      </div>
                      <div class="form-group">
                        <label>cClassTrib (6 dígitos)${reqMark("ibs_cbs")}</label>
                        <select id="f-cclasstrib-sel" style="margin-bottom:4px;">
                          ${catalogs.c_class_trib
                            .map((c) => `<option value="${c.codigo}" ${p.c_class_trib === c.codigo ? "selected" : ""}>${escapeHtml(c.descricao)}</option>`)
                            .join("")}
                        </select>
                        <input id="f-cclasstrib" class="mono" type="text" maxlength="6" value="${escapeHtml(p.c_class_trib)}" />
                      </div>
                    </div>
                    <div class="grid-3">
                      <div class="form-group">
                        <label>Alíq. IBS Estadual (%)</label>
                        <input id="f-aliq-ibs-uf" type="number" step="0.01" min="0" value="${p.aliq_ibs_uf}" />
                      </div>
                      <div class="form-group">
                        <label>Alíq. IBS Municipal (%)</label>
                        <input id="f-aliq-ibs-mun" type="number" step="0.01" min="0" value="${p.aliq_ibs_mun}" />
                      </div>
                      <div class="form-group">
                        <label>Alíq. CBS Federal (%)</label>
                        <input id="f-aliq-cbs" type="number" step="0.01" min="0" value="${p.aliq_cbs}" />
                      </div>
                    </div>
                  </div>`
                : ""
            }

            ${
              isVisible("aliq_aprox_tributos")
                ? `<div class="form-group" style="margin-top:12px;margin-bottom:0;">
                    <label>Carga Aprox. Tributos Lei 12.741/2012 (% IBPT para Cupom)${reqMark("aliq_aprox_tributos")}</label>
                    <input id="f-aliq-aprox" type="number" step="0.01" min="0" value="${p.aliq_aprox_tributos}" />
                  </div>`
                : ""
            }
            `
          }
        </div>
      `;

      container.querySelectorAll(".tab-btn").forEach((b) =>
        b.addEventListener("click", () => {
          collectPayloadFromDom();
          activeTab = b.dataset.tab;
          drawForm();
        })
      );

      container.querySelector("#form-fields-cfg").addEventListener("click", () => {
        collectPayloadFromDom();
        openFiscalFieldsModal(() => drawForm());
      });

      container.querySelector("#form-sefaz-btn").addEventListener("click", async () => {
        const payload = collectPayloadFromDom();
        const btn = container.querySelector("#form-sefaz-btn");
        btn.disabled = true;
        btn.textContent = "Validando...";
        try {
          const result = await apiFetch("/api/products/validate", {
            method: "POST",
            body: JSON.stringify(payload),
          });
          openSefazValidatorModal(result);
        } catch (err) {
          showToast(err.message, "error");
        } finally {
          btn.disabled = false;
          btn.textContent = "Validador Sefaz";
        }
      });

      container.querySelector("#form-cancel").addEventListener("click", async () => {
        editingProduct = null;
        await loadAll();
        renderList();
      });

      container.querySelector("#form-save").addEventListener("click", async () => {
        const payload = collectPayloadFromDom();
        try {
          if (payload.id) {
            await apiFetch(`/api/products/${payload.id}`, {
              method: "PUT",
              body: JSON.stringify(payload),
            });
            showToast("Produto e parâmetros fiscais atualizados!", "success");
          } else {
            await apiFetch("/api/products", {
              method: "POST",
              body: JSON.stringify(payload),
            });
            showToast("Roupa cadastrada com validação SEFAZ aprovada!", "success");
          }
          editingProduct = null;
          await loadAll();
          renderList();
        } catch (err) {
          if (err.detail?.errors) {
            openSefazValidatorModal({
              valid: false,
              errors: err.detail.errors,
              warnings: err.detail.warnings || [],
            });
          }
          showToast(err.message, "error");
        }
      });

      if (activeTab === "ident") {
        container.querySelector("#f-ncm-helper")?.addEventListener("change", (e) => {
          if (e.target.value) container.querySelector("#f-ncm").value = e.target.value;
        });
        container.querySelector("#btn-gen-ean")?.addEventListener("click", () => {
          container.querySelector("#f-gtin").value = computeEan13Client(Math.floor(100000 + Math.random() * 899999));
        });
        container.querySelector("#f-sem-gtin")?.addEventListener("change", () => {
          collectPayloadFromDom();
          drawForm();
        });
        container.querySelector("#f-usa-grade")?.addEventListener("change", () => {
          collectPayloadFromDom();
          drawForm();
        });
        container.querySelector("#btn-add-variant")?.addEventListener("click", () => {
          collectPayloadFromDom();
          editingProduct.variants.push({
            sku_variacao: `${editingProduct.codigo_interno || "SKU"}-VAR-${editingProduct.variants.length + 1}`,
            tamanho: "GG",
            cor: "Preto",
            gtin_variacao: "",
            estoque: 5,
            estoque_minimo: 2,
          });
          drawForm();
        });
        container.querySelectorAll(".btn-rem-var").forEach((b) =>
          b.addEventListener("click", () => {
            collectPayloadFromDom();
            editingProduct.variants.splice(Number(b.dataset.idx), 1);
            drawForm();
          })
        );
      } else {
        for (const [tax, rate] of [["pis", "pis"], ["cofins", "cofins"]]) {
          container.querySelector(`#f-cst-${tax}`)?.addEventListener("change", (event) => {
            const input = container.querySelector(`#f-aliq-${rate}`);
            input.disabled = [1, 2].includes(Number(config?.crt)) || event.target.value === "07";
            if (input.disabled) input.value = "0";
          });
        }
        container.querySelector("#btn-cest-roupa")?.addEventListener("click", () => {
          container.querySelector("#f-cest").value = "2805900";
        });
        container.querySelector("#f-cclasstrib-sel")?.addEventListener("change", (e) => {
          container.querySelector("#f-cclasstrib").value = e.target.value;
        });
      }
    };

    drawForm();
  }

  try {
    await loadAll();
    renderList();
  } catch (err) {
    container.innerHTML = `<div class="alert alert-danger">Erro ao carregar produtos: ${escapeHtml(err.message)}</div>`;
  }
}
