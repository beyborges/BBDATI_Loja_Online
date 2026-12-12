import { apiFetch, showToast, escapeHtml } from "../api.js?v=20261212tenant1";

export function renderLogin(container, onSuccess, storeName = "ModaFiscal ERP") {
  container.innerHTML = `
    <div class="login-shell">
      <div class="login-hero">
        <div class="login-brand">
          <div class="brand-mark">MF</div>
          <div>${escapeHtml(storeName)}</div>
        </div>
        <div>
          <h1>Gestão de Venda de Roupas &amp; Prévia Fiscal</h1>
          <p>
            Controle completo de vestuário com grade de tamanhos e cores, validação
            anti-rejeição Sefaz (NCM Cap. 61/62, GTIN, CEST, CSOSN/CST), NFC-e Modelo 65
            (substituta do CF-e-SAT em SP) e adequação à Reforma Tributária (IBS/CBS NT 2025.002).
          </p>
          <div class="hero-pills">
            <span class="hero-pill">NFC-e Modelo 65</span>
            <span class="hero-pill">NF-e Modelo 55</span>
            <span class="hero-pill">NCM Cap. 61 &amp; 62</span>
            <span class="hero-pill">NT 2025.002 IBS / CBS</span>
            <span class="hero-pill">Grade Tamanho × Cor</span>
          </div>
        </div>
        <div style="font-size: 12px; color: #94a3b8;">
          ${window.__MODAFISCAL_DEMO__
            ? "Ambiente de simulação fiscal e controle de loja • Sem autorização SEFAZ"
            : "Emissão fiscal conforme o ambiente configurado para a loja"}
        </div>
      </div>

      <div class="login-card-wrap">
        <form id="login-form" class="login-card">
          <h2>Acesso Master do Sistema</h2>
          <p class="sub">Entre com as credenciais administrativas para acessar o painel.</p>

          <div id="login-error" class="alert alert-danger" style="display:none;"></div>

          <div class="form-group">
            <label for="login-username">Usuário</label>
            <input id="login-username" type="text" autocomplete="username" placeholder="master" required />
          </div>

          <div class="form-group">
            <label for="login-password">Senha</label>
            <input id="login-password" type="password" autocomplete="current-password" placeholder="••••••••" required />
          </div>

          <button id="login-submit" type="submit" class="btn btn-primary btn-block" style="margin-top: 8px; padding: 11px;">
            Entrar na Dashboard Master
          </button>

          <div class="alert alert-info" style="margin-top: 18px; margin-bottom: 0;">
            ${window.__MODAFISCAL_DEMO__
              ? "Demonstração online: usuário master, senha Demo@2026. Os dados ficam somente neste navegador."
              : "Acesso restrito. Entre com as credenciais de administrador da loja."}
          </div>
        </form>
      </div>
    </div>
  `;

  const form = container.querySelector("#login-form");
  const errBox = container.querySelector("#login-error");
  const btn = container.querySelector("#login-submit");

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    errBox.style.display = "none";
    btn.disabled = true;
    btn.textContent = "Autenticando...";

    const username = container.querySelector("#login-username").value.trim();
    const password = container.querySelector("#login-password").value;

    try {
      const data = await apiFetch("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ username, password }),
      });
      showToast(`Bem-vindo, ${escapeHtml(data.user.full_name)}!`, "success");
      onSuccess(data.user);
    } catch (err) {
      errBox.textContent = err.message || "Falha ao autenticar.";
      errBox.style.display = "block";
    } finally {
      btn.disabled = false;
      btn.textContent = "Entrar na Dashboard Master";
    }
  });
}
