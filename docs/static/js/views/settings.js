import { apiFetch, escapeHtml, showToast } from "../api.js";
import { WinMsg } from "../ui_patterns.js?v=20261212padroes3";

function readFileAsBase64(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error("Falha ao ler arquivo do certificado."));
    reader.readAsDataURL(file);
  });
}

function localIsoDate(offsetDays = 0) {
  const dt = new Date();
  dt.setDate(dt.getDate() + offsetDays);
  const y = dt.getFullYear();
  const m = String(dt.getMonth() + 1).padStart(2, "0");
  const d = String(dt.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

export async function renderSettings(container) {
  container.innerHTML = `<div class="card">Carregando configurações do emitente...</div>`;

  let cfg = null;
  let catalogs = null;
  let logStart = localIsoDate(-6);
  let logEnd = localIsoDate(0);
  let logStatus = "all";
  let logsData = { items: [], total_count: 0, pending_count: 0 };

  async function loadData() {
    const [c, cat] = await Promise.all([
      apiFetch("/api/fiscal/config"),
      apiFetch("/api/fiscal/catalogs"),
    ]);
    cfg = c;
    catalogs = cat;
  }

  function renderCertSection() {
    const box = container.querySelector("#cert-card-box");
    if (!box) return;

    if (window.__MODAFISCAL_DEMO__) {
      box.innerHTML = `<div class="alert alert-info">Demonstração no navegador: certificado A1 e transmissão SEFAZ ficam disponíveis somente no servidor local. Não informe dados reais nesta página.</div>`;
      return;
    }

    const hasCert = Boolean(cfg.has_certificate);
    const sefazEnvironment = Number(cfg.ambiente) === 1 ? "Produção" : "Homologação";

    box.innerHTML = `
      <div class="card" style="margin-bottom:18px;">
        <div class="card-header">
          <div>
            <h3 class="card-title">Certificado Digital A1 (.pfx / .p12) para Emissão do Cupom</h3>
            <div class="form-hint">Necessário para assinatura e transmissão de NFC-e (65) / NF-e (55) à SEFAZ em ${sefazEnvironment.toLowerCase()}.</div>
          </div>
          <span class="badge ${hasCert ? "badge-success" : "badge-warn"}">
            ${hasCert ? "Certificado A1 Ativo" : "Sem Certificado"}
          </span>
        </div>

        ${
          hasCert
            ? `
          <div class="alert alert-success" style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;">
            <div>
              <strong>Arquivo:</strong> <span class="mono">${escapeHtml(cfg.cert_filename)}</span><br/>
              <strong>Titular:</strong> ${escapeHtml(cfg.cert_subject || "Não identificado")}<br/>
              <span class="form-hint">
                Série: <span class="mono">${escapeHtml(cfg.cert_serial || "-")}</span> •
                Válido até: <strong>${escapeHtml(cfg.cert_valid_until || "-")}</strong> •
                Enviado em: ${escapeHtml(cfg.cert_uploaded_at || "-")}
              </span>
            </div>
            <div style="display:flex;gap:8px;flex-wrap:wrap;">
              <button type="button" id="cert-test-sefaz-btn" class="btn btn-outline btn-sm">Testar Status SEFAZ</button>
              <button type="button" id="cert-remove-btn" class="btn btn-danger btn-sm">Remover Certificado</button>
            </div>
          </div>
          <div id="sefaz-test-result" style="margin-bottom:10px;"></div>
          `
            : `
          <div class="alert alert-info">
            Nenhum certificado digital instalado. Em <strong>Homologação / Previsão Fiscal</strong> os cupons rodam normalmente; para mudar para <strong>Produção</strong> adicione o arquivo <code>.pfx</code> ou <code>.p12</code> com a senha abaixo.
          </div>
          `
        }

        <form id="cert-upload-form" style="border-top:1px solid var(--border);padding-top:14px;margin-top:10px;">
          <div class="grid-3" style="align-items:end;">
            <div class="form-group" style="margin-bottom:0;">
              <label for="cert-file">${hasCert ? "Substituir Certificado (.pfx / .p12)" : "Arquivo do Certificado (.pfx / .p12) *"}</label>
              <input id="cert-file" type="file" accept=".pfx,.p12" required style="padding:6px;" />
            </div>
            <div class="form-group" style="margin-bottom:0;">
              <label for="cert-pass">Senha do Certificado *</label>
              <div style="display:flex;gap:6px;">
                <input id="cert-pass" type="password" placeholder="Digite a senha do .pfx/.p12" required />
                <button type="button" id="cert-toggle-pass" class="btn btn-outline btn-sm" style="white-space:nowrap;">Exibir</button>
              </div>
            </div>
            <div>
              <button type="submit" id="cert-upload-btn" class="btn btn-primary btn-block">
                ${hasCert ? "Atualizar Certificado" : "+ Adicionar Certificado"}
              </button>
            </div>
          </div>
        </form>
      </div>
    `;

    const passInp = box.querySelector("#cert-pass");
    const toggleBtn = box.querySelector("#cert-toggle-pass");
    toggleBtn.addEventListener("click", () => {
      const show = passInp.type === "password";
      passInp.type = show ? "text" : "password";
      toggleBtn.textContent = show ? "Ocultar" : "Exibir";
    });

    box.querySelector("#cert-test-sefaz-btn")?.addEventListener("click", async () => {
      const btn = box.querySelector("#cert-test-sefaz-btn");
      const out = box.querySelector("#sefaz-test-result");
      let certPass = "";
      if (!cfg.has_cert_password) {
        certPass =
          (await WinMsg.prompt("Informe a senha do Certificado A1 para autenticar na SEFAZ (será protegida neste servidor):", {
            title: "Certificado Digital A1",
            inputType: "password",
          })) || "";
        if (!certPass) return;
      }
      btn.disabled = true;
      btn.textContent = "Consultando SEFAZ...";
      try {
        const res = await apiFetch("/api/fiscal/sefaz-status", {
          method: "POST",
          body: JSON.stringify({ modelo: "65", cert_password: certPass }),
        });
        cfg.has_cert_password = true;
        out.innerHTML = `
          <div class="alert ${res.ok ? "alert-success" : "alert-warn"}" style="margin-bottom:0;">
            <strong>SEFAZ-${escapeHtml(cfg.uf)} (NFC-e ${escapeHtml(sefazEnvironment)}):</strong>
            cStat <span class="mono">${escapeHtml(res.cStat || "-")}</span> — ${escapeHtml(res.xMotivo || "Sem motivo")}<br/>
            <span class="form-hint">Endpoint: ${escapeHtml(res.endpoint)} • HTTP ${res.http_status}</span>
          </div>`;
        showToast(res.ok ? "SEFAZ em Operação (cStat 107)!" : `SEFAZ respondeu: ${res.cStat}`, res.ok ? "success" : "info");
      } catch (err) {
        try {
          cfg = await apiFetch("/api/fiscal/config");
        } catch (_) {
          // Keep the original SEFAZ error visible if refreshing the config fails.
        }
        out.innerHTML = `<div class="alert alert-danger" style="margin-bottom:0;">${escapeHtml(err.message)}</div>`;
        showToast(err.message, "error");
      } finally {
        btn.disabled = false;
        btn.textContent = "Testar Status SEFAZ";
      }
    });

    box.querySelector("#cert-remove-btn")?.addEventListener("click", async () => {
      if (!(await WinMsg.confirm("Deseja remover o certificado digital A1 instalado?", { title: "Remover Certificado" }))) return;
      try {
        cfg = await apiFetch("/api/fiscal/certificate", { method: "DELETE" });
        showToast("Certificado digital removido.", "success");
        renderCertSection();
      } catch (err) {
        showToast(err.message, "error");
      }
    });

    box.querySelector("#cert-upload-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const fileInput = box.querySelector("#cert-file");
      const file = fileInput.files?.[0];
      const password = passInp.value;
      if (!file) {
        showToast("Selecione um arquivo .pfx ou .p12.", "error");
        return;
      }
      if (!password) {
        showToast("Informe a senha do certificado.", "error");
        return;
      }

      const btn = box.querySelector("#cert-upload-btn");
      btn.disabled = true;
      btn.textContent = "Validando certificado...";

      try {
        const contentBase64 = await readFileAsBase64(file);
        cfg = await apiFetch("/api/fiscal/certificate", {
          method: "POST",
          body: JSON.stringify({
            filename: file.name,
            content_base64: contentBase64,
            password,
          }),
        });
        showToast("Certificado digital validado e adicionado com sucesso!", "success");
        renderCertSection();
      } catch (err) {
        showToast(err.message, "error");
        btn.disabled = false;
        btn.textContent = hasCert ? "Atualizar Certificado" : "+ Adicionar Certificado";
      }
    });
  }

  async function loadSaleErrorLogs() {
    if (window.__MODAFISCAL_DEMO__) return;
    const qs = new URLSearchParams({
      start_date: logStart,
      end_date: logEnd,
      status: logStatus,
    });
    logsData = await apiFetch(`/api/fiscal/error-logs?${qs.toString()}`);
  }

  function renderSaleErrorLogsSection() {
    const box = container.querySelector("#sale-logs-box");
    if (!box) return;
    if (window.__MODAFISCAL_DEMO__) {
      box.innerHTML = "";
      return;
    }

    const items = logsData.items || [];
    const pendingCount = Number(logsData.pending_count || 0);

    box.innerHTML = `
      <div class="card" style="margin-top:18px;">
        <div class="card-header" style="flex-wrap:wrap;gap:10px;">
          <div>
            <h3 class="card-title">Logs de Erros Durante a Venda</h3>
            <div class="form-hint">Registra automaticamente falhas de emissão no PDV, transmissão SEFAZ e cancelamento.</div>
          </div>
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <span class="badge ${pendingCount > 0 ? "badge-danger" : "badge-success"}">
              ${pendingCount > 0 ? `${pendingCount} pendente(s) no período` : "Sem pendências no período"}
            </span>
            ${
              pendingCount > 0
                ? `<button type="button" id="log-resolve-all-btn" class="btn btn-outline btn-sm">Marcar pendentes como resolvidos</button>`
                : ""
            }
          </div>
        </div>

        <div class="grid-3" style="align-items:end;margin-bottom:14px;">
          <div class="form-group" style="margin-bottom:0;">
            <label for="log-start">De</label>
            <input id="log-start" type="date" value="${escapeHtml(logStart)}" />
          </div>
          <div class="form-group" style="margin-bottom:0;">
            <label for="log-end">Até</label>
            <input id="log-end" type="date" value="${escapeHtml(logEnd)}" />
          </div>
          <div class="form-group" style="margin-bottom:0;">
            <label for="log-status">Status</label>
            <div style="display:flex;gap:6px;">
              <select id="log-status">
                <option value="all" ${logStatus === "all" ? "selected" : ""}>Todos</option>
                <option value="pending" ${logStatus === "pending" ? "selected" : ""}>Somente Pendentes</option>
                <option value="resolved" ${logStatus === "resolved" ? "selected" : ""}>Resolvidos</option>
              </select>
              <button type="button" id="log-search-btn" class="btn btn-primary btn-sm" style="white-space:nowrap;">Buscar</button>
              <button type="button" id="log-today-btn" class="btn btn-outline btn-sm" style="white-space:nowrap;">Hoje</button>
            </div>
          </div>
        </div>

        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Data / Hora</th>
                <th>Etapa / Código</th>
                <th>Cupom</th>
                <th>Descrição do Erro</th>
                <th>Status</th>
                <th>Ação</th>
              </tr>
            </thead>
            <tbody>
              ${
                items.length
                  ? items
                      .map((item) => {
                        const isResolved = Boolean(item.resolved);
                        const cupomLabel = item.sale_numero
                          ? `${item.sale_modelo === "55" ? "NF-e" : "NFC-e"} #${String(item.sale_numero).padStart(6, "0")}`
                          : item.sale_id
                          ? `Venda ID ${item.sale_id}`
                          : "-";
                        const ambLabel = Number(item.ambiente) === 1 ? "Prod" : Number(item.ambiente) === 2 ? "Homolog" : "-";
                        return `
                          <tr>
                            <td class="mono" style="font-size:12px;white-space:nowrap;">
                              ${escapeHtml(item.created_at || "-")}
                              ${item.user_name ? `<div class="form-hint">${escapeHtml(item.user_name)}</div>` : ""}
                            </td>
                            <td style="font-size:12px;">
                              <strong>${escapeHtml(item.stage || "-")}</strong>
                              <div class="mono form-hint">${escapeHtml(item.error_code || `HTTP ${item.http_status}`)} • HTTP ${item.http_status}</div>
                            </td>
                            <td style="font-size:12px;white-space:nowrap;">
                              ${escapeHtml(cupomLabel)}
                              <div class="form-hint">${escapeHtml(ambLabel)}</div>
                            </td>
                            <td style="font-size:12.5px;max-width:360px;">
                              <div>${escapeHtml(item.message)}</div>
                              ${
                                item.details
                                  ? `<details style="margin-top:4px;"><summary class="form-hint" style="cursor:pointer;">Detalhes técnicos</summary><pre class="mono" style="white-space:pre-wrap;font-size:11px;margin:4px 0 0;background:var(--surface-alt);padding:6px;border-radius:6px;max-height:140px;overflow:auto;">${escapeHtml(item.details)}</pre></details>`
                                  : ""
                              }
                            </td>
                            <td>
                              ${
                                isResolved
                                  ? `<span class="badge badge-success">Resolvido</span><div class="form-hint">${escapeHtml(item.resolved_by || "")} ${escapeHtml(item.resolved_at || "")}</div>`
                                  : `<span class="badge badge-danger">Pendente</span>`
                              }
                            </td>
                            <td>
                              <button type="button" class="btn btn-outline btn-sm log-toggle-btn" data-id="${item.id}" data-resolved="${isResolved ? "1" : "0"}">
                                ${isResolved ? "Reabrir" : "Marcar como resolvido"}
                              </button>
                            </td>
                          </tr>`;
                      })
                      .join("")
                  : `<tr class="grid-empty-row"><td colspan="6">Nenhum erro registrado no período selecionado.</td></tr>`
              }
            </tbody>
          </table>
        </div>
      </div>
    `;

    const refreshLogs = async () => {
      try {
        await loadSaleErrorLogs();
        renderSaleErrorLogsSection();
      } catch (err) {
        showToast(err.message, "error");
      }
    };

    box.querySelector("#log-search-btn")?.addEventListener("click", async () => {
      logStart = box.querySelector("#log-start").value || logStart;
      logEnd = box.querySelector("#log-end").value || logEnd;
      logStatus = box.querySelector("#log-status").value || "all";
      await refreshLogs();
    });

    box.querySelector("#log-today-btn")?.addEventListener("click", async () => {
      const today = localIsoDate(0);
      logStart = today;
      logEnd = today;
      logStatus = box.querySelector("#log-status").value || "all";
      await refreshLogs();
    });

    box.querySelector("#log-status")?.addEventListener("change", async (e) => {
      logStart = box.querySelector("#log-start").value || logStart;
      logEnd = box.querySelector("#log-end").value || logEnd;
      logStatus = e.target.value || "all";
      await refreshLogs();
    });

    box.querySelector("#log-resolve-all-btn")?.addEventListener("click", async () => {
      try {
        const qs = new URLSearchParams({ start_date: logStart, end_date: logEnd });
        const res = await apiFetch(`/api/fiscal/error-logs/resolve-pending?${qs.toString()}`, { method: "POST" });
        showToast(`${res.resolved_count || 0} log(s) marcado(s) como resolvido(s).`, "success");
        await refreshLogs();
      } catch (err) {
        showToast(err.message, "error");
      }
    });

    box.querySelectorAll(".log-toggle-btn").forEach((btn) =>
      btn.addEventListener("click", async () => {
        const currentlyResolved = btn.dataset.resolved === "1";
        try {
          await apiFetch(`/api/fiscal/error-logs/${btn.dataset.id}/resolve`, {
            method: "POST",
            body: JSON.stringify({ resolved: !currentlyResolved }),
          });
          showToast(currentlyResolved ? "Log reaberto." : "Erro marcado como resolvido.", "success");
          await refreshLogs();
        } catch (err) {
          showToast(err.message, "error");
        }
      })
    );
  }

  function draw() {
    container.innerHTML = `
      <div id="cert-card-box"></div>

      <form id="cfg-form" class="card">
        <div class="card-header">
          <div>
            <h3 class="card-title">Configurações do Emitente &amp; Regime Fiscal SEFAZ</h3>
            <div class="form-hint">Em São Paulo, a NFC-e (modelo 65) substituiu o CF-e-SAT no varejo a partir de 01/01/2026.</div>
          </div>
          <button type="submit" class="btn btn-primary">Salvar Configurações</button>
        </div>

        <div class="grid-2">
          <div class="form-group">
            <label>Razão Social *</label>
            <input id="c-razao" type="text" value="${escapeHtml(cfg.razao_social)}" required />
          </div>
          <div class="form-group">
            <label>Nome Fantasia *</label>
            <input id="c-fantasia" type="text" value="${escapeHtml(cfg.nome_fantasia)}" required />
          </div>
        </div>

        <div class="grid-3">
          <div class="form-group">
            <label>CNPJ (14 dígitos) *</label>
            <input id="c-cnpj" class="mono" type="text" value="${escapeHtml(cfg.cnpj)}" required />
          </div>
          <div class="form-group">
            <label>Inscrição Estadual (IE) *</label>
            <input id="c-ie" class="mono" type="text" value="${escapeHtml(cfg.ie)}" required />
          </div>
          <div class="form-group">
            <label>Regime Tributário (CRT) *</label>
            <select id="c-crt">
              <option value="1" ${cfg.crt === 1 ? "selected" : ""}>1 - Simples Nacional (usa CSOSN)</option>
              <option value="2" ${cfg.crt === 2 ? "selected" : ""}>2 - Simples Nacional (Excesso Sublimite)</option>
              <option value="3" ${cfg.crt === 3 ? "selected" : ""}>3 - Regime Normal (Lucro Presumido/Real - usa CST)</option>
            </select>
          </div>
        </div>

        <div class="grid-3">
          <div class="form-group">
            <label>Logradouro *</label>
            <input id="c-log" type="text" value="${escapeHtml(cfg.logradouro)}" required />
          </div>
          <div class="form-group">
            <label>Número *</label>
            <input id="c-num" type="text" value="${escapeHtml(cfg.numero)}" required />
          </div>
          <div class="form-group">
            <label>Bairro *</label>
            <input id="c-bairro" type="text" value="${escapeHtml(cfg.bairro)}" required />
          </div>
        </div>

        <div class="grid-3">
          <div class="form-group">
            <label>Município *</label>
            <input id="c-mun" type="text" value="${escapeHtml(cfg.municipio)}" required />
          </div>
          <div class="form-group">
            <label>Código IBGE Município (7 dígitos) *</label>
            <input id="c-cmun" class="mono" type="text" maxlength="7" value="${escapeHtml(cfg.cmun || "3509700")}" required />
          </div>
          <div class="form-group">
            <label>UF *</label>
            <select id="c-uf">
              ${catalogs.ufs.map((u) => `<option value="${u}" ${u === cfg.uf ? "selected" : ""}>${u}</option>`).join("")}
            </select>
          </div>
        </div>
        <div class="grid-2">
          <div class="form-group">
            <label>CEP *</label>
            <input id="c-cep" class="mono" type="text" value="${escapeHtml(cfg.cep)}" required />
          </div>
          <div class="form-group">
            <label>Telefone</label>
            <input id="c-tel" type="text" value="${escapeHtml(cfg.telefone || "")}" />
          </div>
        </div>

        <div style="border-top:1px solid var(--border);padding-top:14px;margin-top:8px;">
          <h4 class="card-title" style="margin-bottom:10px;">Parâmetros de Emissão NFC-e (65), NF-e (55) &amp; NT 2025.002</h4>
          <div class="grid-3">
            <div class="form-group">
              <label>Ambiente SEFAZ</label>
              <select id="c-amb">
                <option value="2" ${cfg.ambiente === 2 ? "selected" : ""}>2 - Homologação / Previsão Fiscal</option>
                <option value="1" ${cfg.ambiente === 1 ? "selected" : ""}>1 - Produção</option>
              </select>
            </div>
            <div class="form-group">
              <label>Série / Próx. Nº NFC-e (65)</label>
              <div style="display:flex;gap:6px;">
                <input id="c-snfce" type="number" min="1" value="${cfg.serie_nfce}" style="width:80px;" />
                <input id="c-nnfce" type="number" min="1" value="${cfg.prox_num_nfce}" />
              </div>
            </div>
            <div class="form-group">
              <label>Série / Próx. Nº NF-e (55)</label>
              <div style="display:flex;gap:6px;">
                <input id="c-snfe" type="number" min="1" value="${cfg.serie_nfe}" style="width:80px;" />
                <input id="c-nnfe" type="number" min="1" value="${cfg.prox_num_nfe}" />
              </div>
            </div>
          </div>

          <div class="form-group" style="margin-top:10px;">
            <label><input id="c-prod-confirm" type="checkbox" ${cfg.production_numbering_confirmed ? "checked" : ""} /> Confirmei a série e o próximo número da NFC-e em produção com a sequência fiscal da empresa</label>
            <div class="form-hint">Os números de homologação são independentes. A emissão em produção só será liberada após esta confirmação, com certificado A1 e CSC válidos.</div>
          </div>

          ${window.__MODAFISCAL_DEMO__ ? "" : `<div class="grid-2">
            <div class="form-group">
              <label>ID numérico do CSC (NFC-e QR Code)</label>
              <input id="c-cscid" class="mono" type="text" value="${escapeHtml(cfg.csc_id)}" />
            </div>
            <div class="form-group">
              <label>Código CSC do ambiente selecionado (Segurança do Contribuinte)</label>
              <input id="c-csctok" class="mono" type="text" value="${escapeHtml(cfg.csc_token)}" />
            </div>
          </div>`}

          ${[1, 2].includes(Number(cfg.crt)) ? `<div class="grid-3">
            <div class="form-group">
              <label>CST PIS padrão</label>
              <select id="c-cst-pis"><option value="49" ${cfg.cst_pis_padrao !== '07' ? 'selected' : ''}>49 - Outras saídas</option><option value="07" ${cfg.cst_pis_padrao === '07' ? 'selected' : ''}>07 - Operação isenta</option></select>
            </div>
            <div class="form-group">
              <label>CST COFINS padrão</label>
              <select id="c-cst-cofins"><option value="49" ${cfg.cst_cofins_padrao !== '07' ? 'selected' : ''}>49 - Outras saídas</option><option value="07" ${cfg.cst_cofins_padrao === '07' ? 'selected' : ''}>07 - Operação isenta</option></select>
            </div>
            <div class="form-group">
              <label>IPI padrão</label>
              <select id="c-ipi"><option value="" ${cfg.cst_ipi_padrao !== '53' ? 'selected' : ''}>Sem grupo IPI</option><option value="53" ${cfg.cst_ipi_padrao === '53' ? 'selected' : ''}>CST 53 / Enquadramento 999</option></select>
            </div>
          </div>
          <div class="form-hint">Para novos produtos. Revise os produtos já cadastrados; CST 07 usa alíquota zero.</div>` : ''}

          ${([1, 2].includes(Number(cfg.crt)) && new Date().getFullYear() < 2027) ? '' : `<div class="grid-3">
            <div class="form-group">
              <label>Alíq. Padrão IBS Estadual (%)</label>
              <input id="c-ibs-uf" type="number" step="0.01" min="0" value="${cfg.aliq_ibs_uf_padrao}" />
            </div>
            <div class="form-group">
              <label>Alíq. Padrão IBS Municipal (%)</label>
              <input id="c-ibs-mun" type="number" step="0.01" min="0" value="${cfg.aliq_ibs_mun_padrao}" />
            </div>
            <div class="form-group">
              <label>Alíq. Padrão CBS Federal (%)</label>
              <input id="c-cbs" type="number" step="0.01" min="0" value="${cfg.aliq_cbs_padrao}" />
            </div>
          </div>`}
        </div>
      </form>

      <div id="sale-logs-box"></div>
    `;

    for (const selector of ["#c-amb", "#c-snfce", "#c-nnfce"]) {
      container.querySelector(selector)?.addEventListener("change", () => {
        const confirmation = container.querySelector("#c-prod-confirm");
        if (confirmation) confirmation.checked = false;
      });
    }
    container.querySelector("#cfg-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        cfg = await apiFetch("/api/fiscal/config", {
          method: "PUT",
          body: JSON.stringify({
            ...cfg,
            razao_social: container.querySelector("#c-razao").value.trim(),
            nome_fantasia: container.querySelector("#c-fantasia").value.trim(),
            cnpj: container.querySelector("#c-cnpj").value.trim(),
            ie: container.querySelector("#c-ie").value.trim(),
            crt: Number(container.querySelector("#c-crt").value),
            logradouro: container.querySelector("#c-log").value.trim(),
            numero: container.querySelector("#c-num").value.trim(),
            bairro: container.querySelector("#c-bairro").value.trim(),
            municipio: container.querySelector("#c-mun").value.trim(),
            cmun: container.querySelector("#c-cmun").value.trim(),
            uf: container.querySelector("#c-uf").value,
            cep: container.querySelector("#c-cep").value.trim(),
            telefone: container.querySelector("#c-tel").value.trim(),
            ambiente: Number(container.querySelector("#c-amb").value),
            serie_nfce: Number(container.querySelector("#c-snfce").value),
            prox_num_nfce: Number(container.querySelector("#c-nnfce").value),
            production_numbering_confirmed: container.querySelector("#c-prod-confirm").checked,
            serie_nfe: Number(container.querySelector("#c-snfe").value),
            prox_num_nfe: Number(container.querySelector("#c-nnfe").value),
            csc_id: container.querySelector("#c-cscid")?.value.trim() ?? cfg.csc_id,
            csc_token: container.querySelector("#c-csctok")?.value.trim() ?? cfg.csc_token,
            cst_pis_padrao: container.querySelector("#c-cst-pis")?.value ?? cfg.cst_pis_padrao,
            cst_cofins_padrao: container.querySelector("#c-cst-cofins")?.value ?? cfg.cst_cofins_padrao,
            cst_ipi_padrao: container.querySelector("#c-ipi")?.value ?? cfg.cst_ipi_padrao,
            c_enq_ipi_padrao: (container.querySelector("#c-ipi")?.value ?? cfg.cst_ipi_padrao) === "53" ? "999" : "",
            aliq_ibs_uf_padrao: Number(container.querySelector("#c-ibs-uf")?.value ?? cfg.aliq_ibs_uf_padrao),
            aliq_ibs_mun_padrao: Number(container.querySelector("#c-ibs-mun")?.value ?? cfg.aliq_ibs_mun_padrao),
            aliq_cbs_padrao: Number(container.querySelector("#c-cbs")?.value ?? cfg.aliq_cbs_padrao),
          }),
        });
        draw();
        showToast("Configurações fiscais atualizadas! Confira a série e o próximo número do ambiente selecionado.", "success");
      } catch (err) {
        showToast(err.message, "error");
      }
    });

    renderCertSection();
    renderSaleErrorLogsSection();
    loadSaleErrorLogs().then(() => renderSaleErrorLogsSection()).catch(() => {});
  }

  try {
    await loadData();
    draw();
  } catch (err) {
    container.innerHTML = `<div class="alert alert-danger">Erro ao carregar configurações: ${escapeHtml(err.message)}</div>`;
  }
}
