import { apiFetch, escapeHtml, showToast } from "./api.js?v=20261212tenant1";
import { enhanceModals, bindGridSelection, WinMsg } from "./ui_patterns.js?v=20261212padroes3";
import { renderLogin } from "./views/login.js?v=20261212brand1";
import { renderDashboard } from "./views/dashboard.js?v=20261215wa1";
import { renderProducts } from "./views/products.js?v=20261215replicar1";
import { renderPdv } from "./views/pdv.js?v=20261215wa1";
import { renderCash } from "./views/cash.js?v=20261212padroes3";
import { renderSales } from "./views/sales.js?v=20261215wa1";
import { renderReports } from "./views/reports.js?v=20261215env1";
import { renderAccounting } from "./views/accounting.js?v=20261215env1";
import { renderSettings } from "./views/settings.js?v=20261215logs1";
import { renderControl } from "./views/control.js?v=20261212padroes3";

window.WinMsg = WinMsg;

let storeName = "ModaFiscal ERP";

async function loadStoreIdentity() {
  if (window.__MODAFISCAL_DEMO__) return;
  try {
    const info = await apiFetch("/api/activation/status");
    const company = String(info.company || "").trim();
    if (!company) return;
    storeName = company;
    document.title = `${company} — Loja Online`;
    document.querySelector('meta[name="apple-mobile-web-app-title"]')?.setAttribute("content", company);
    const manifestLink = document.querySelector('link[rel="manifest"]');
    if (manifestLink && manifestLink.getAttribute("href") !== "manifest.webmanifest") {
      manifestLink.setAttribute("href", "manifest.webmanifest");
    }
  } catch {
    // A instalação local e a demonstração usam a identidade padrão.
  }
}

const ICONS = {
  dashboard: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="7" height="9" rx="1"/><rect x="14" y="3" width="7" height="5" rx="1"/><rect x="14" y="12" width="7" height="9" rx="1"/><rect x="3" y="16" width="7" height="5" rx="1"/></svg>`,
  pdv: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="9" cy="21" r="1"/><circle cx="20" cy="21" r="1"/><path d="M1 1h4l2.68 13.39a2 2 0 0 0 2 1.61h9.72a2 2 0 0 0 2-1.61L23 6H6"/></svg>`,
  caixa: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="5" width="20" height="14" rx="2"/><line x1="2" y1="10" x2="22" y2="10"/><line x1="6" y1="15" x2="10" y2="15"/></svg>`,
  products: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"/><line x1="7" y1="7" x2="7.01" y2="7"/></svg>`,
  sales: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 2H6a2 2 0 0 0-2 2v16l3-2 3 2 3-2 3 2 3-2V8z"/><line x1="8" y1="10" x2="16" y2="10"/><line x1="8" y1="14" x2="13" y2="14"/></svg>`,
  reports: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 2h12l4 4v16H4z"/><path d="M16 2v5h4M8 12h8M8 16h8"/></svg>`,
  accounting: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="2"/><path d="M8 8h8M8 12h8M8 16h4"/></svg>`,
  settings: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/><polyline points="9 22 9 12 15 12 15 22"/></svg>`,
  controle: `<svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>`,
};

const NAV_ITEMS = [
  { id: "dashboard", label: "Dashboard Master", title: "Dashboard Executiva & Previsão Fiscal" },
  { id: "pdv", label: "PDV / Vender Roupas", title: "Frente de Caixa — Vendas" },
  { id: "caixa", label: "Caixa", title: "Movimentações do Caixa & Fechamento" },
  { id: "products", label: "Cadastro de Produtos", title: "Cadastro de Roupas, Grade & Parâmetros SEFAZ" },
  { id: "sales", label: "Vendas & Prévias", title: "Histórico de Vendas e Prévias Fiscais" },
  { id: "reports", label: "Relatório", title: "Relatórios de Vendas e Caixa" },
  { id: "accounting", label: "Contábeis", title: "Consulta e Exportação Contábil" },
  { id: "settings", label: "Emitente & Regime", title: "Emitente Fiscal, CSC SP & NT 2025.002" },
  { id: "controle", label: "Controle", title: "Controle de Usuários, Senhas & Permissões" },
];

let currentUser = null;
let currentRoute = "dashboard";

const appEl = document.getElementById("app");
const mobileNav = window.matchMedia("(max-width: 768px)");
let installPromptEvent = window.__modafiscalInstallPrompt || null;

window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  installPromptEvent = event;
  window.__modafiscalInstallPrompt = event;
});
window.addEventListener("appinstalled", () => {
  installPromptEvent = null;
  window.__modafiscalInstallPrompt = null;
  showToast(`AppCelular instalado. Abra ${storeName} pelo novo ícone.`, "success");
});

function showInstallHelp() {
  const ios = /iPad|iPhone|iPod/.test(navigator.userAgent) ||
    (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  const android = /Android/.test(navigator.userAgent);
  const appUrl = new URL(".", document.baseURI).href;
  const tenantInstallUrl = document.querySelector('link[rel="manifest"]')?.getAttribute("href") === "manifest.webmanifest"
    ? new URL("instalar/", appUrl).href : "";
  const instructions = android
    ? "No Chrome do celular, toque no menu ⋮ (canto superior direito) e escolha <strong>Instalar app</strong> ou <strong>Adicionar à tela inicial</strong>. Se você abriu este link dentro do WhatsApp, toque nos 3 pontinhos e escolha <strong>Abrir no Chrome</strong> primeiro."
    : "No Chrome ou Edge, clique no ícone de instalação na barra de endereço ou abra o menu ⋮ → <strong>Transmitir, salvar e compartilhar → Instalar página como app</strong>. Se o app já foi instalado ou o aviso foi dispensado antes, abra pelo ícone instalado ou limpe a permissão do site.";
  const modalRoot = document.getElementById("modal-root");
  modalRoot.innerHTML = `
    <div class="modal-backdrop" id="install-backdrop">
      <div class="modal-box" style="max-width:460px;">
        <div class="modal-head"><strong>${ios ? "Instalar no iPhone" : "Instalar AppCelular"}</strong><button type="button" class="btn btn-outline btn-sm" id="install-close">Fechar</button></div>
        <div class="modal-body">
          ${ios ? `
            <div class="ios-install-preview">
              <img src="static/icons/icon-180.png" alt="Ícone ${escapeHtml(storeName)}" width="54" height="54" />
              <div><strong>${escapeHtml(storeName)} no iPhone</strong><div class="form-hint">Ícone na Tela de Início, abrindo como aplicativo.</div></div>
            </div>
            <ol class="ios-install-steps">
              <li>Abra <strong>${escapeHtml(appUrl)}</strong> no <strong>Safari</strong>.</li>
              <li>Toque em <strong>Compartilhar</strong> <span aria-label="ícone de compartilhar">□↑</span> na barra ou no menu da página.</li>
              <li>Escolha <strong>Adicionar à Tela de Início</strong>. Se não aparecer, procure em <strong>Editar Ações</strong>.</li>
              <li>Ative <strong>Abrir como App</strong>, se disponível, e toque em <strong>Adicionar</strong>.</li>
            </ol>
          ` : `<p>${instructions}</p>`}
          <p class="form-hint">O ícone abrirá este sistema (${escapeHtml(appUrl)}). É necessária conexão com a internet para usar a loja e os recursos fiscais.</p>
        </div>
        <div class="modal-foot">
          ${tenantInstallUrl ? `<a class="btn btn-outline" href="${escapeHtml(tenantInstallUrl)}">Guia de instalação</a>` : ""}
          <button type="button" class="btn btn-outline" id="install-copy">${ios ? "Copiar endereço para o Safari" : "Copiar endereço"}</button>
          <button type="button" class="btn btn-primary" id="install-done">Entendi</button>
        </div>
      </div>
    </div>`;
  const close = () => { modalRoot.innerHTML = ""; };
  modalRoot.querySelector("#install-close").addEventListener("click", close);
  modalRoot.querySelector("#install-done")?.addEventListener("click", close);
  modalRoot.querySelector("#install-copy")?.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(appUrl);
      showToast(ios ? "Endereço copiado. Cole no Safari do iPhone." : "Endereço copiado. Abra no Chrome para instalar.", "success");
    } catch {
      showToast(`Abra ${appUrl} no ${ios ? "Safari" : "Chrome"}.`, "info");
    }
  });
  modalRoot.querySelector("#install-backdrop").addEventListener("click", (event) => {
    if (event.target.id === "install-backdrop") close();
  });
}

async function installApp() {
  if (window.matchMedia("(display-mode: standalone)").matches || navigator.standalone) {
    showToast("O AppCelular já está instalado neste dispositivo.", "info");
    return;
  }
  if (typeof navigator.install === "function") {
    try {
      await navigator.install();
      return;
    } catch {
      // Continue with the browser's other installation options.
    }
  }
  if (installPromptEvent) {
    const promptEvent = installPromptEvent;
    installPromptEvent = null;
    window.__modafiscalInstallPrompt = null;
    try {
      await promptEvent.prompt();
      const choice = await promptEvent.userChoice;
      if (choice?.outcome === "accepted") return;
    } catch {
      // The browser may stop offering the prompt; show its manual install path.
    }
  }
  showInstallHelp();
}

if ("serviceWorker" in navigator && !window.__MODAFISCAL_DEMO__) {
  const registerSw = () => {
    navigator.serviceWorker.register(new URL("../../sw.js?v=20261215pwa3", import.meta.url).href).catch(() => {});
  };
  registerSw();
}

function setMenuOpen(open) {
  const shell = appEl.querySelector(".app-shell");
  if (!shell) return;
  const isOpen = mobileNav.matches && open;
  shell.classList.toggle("menu-open", isOpen);
  shell.querySelector("#menu-toggle").setAttribute("aria-expanded", String(isOpen));
  shell.querySelector("#sidebar").inert = mobileNav.matches && !isOpen;
}

mobileNav.addEventListener("change", () => setMenuOpen(false));
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") setMenuOpen(false);
});

function getAllowedNavItems() {
  if (!currentUser) return [];
  if (currentUser.username === "master" && currentUser.role === "master") return NAV_ITEMS;
  const allowed = new Set(currentUser.permissions || ["pdv"]);
  return NAV_ITEMS.filter((item) => allowed.has(item.id));
}

function ensureAllowedRoute() {
  const allowedItems = getAllowedNavItems();
  if (!allowedItems.some((i) => i.id === currentRoute)) {
    currentRoute = allowedItems[0]?.id || "pdv";
  }
}

async function bootstrap() {
  enhanceModals();
  await loadStoreIdentity();
  try {
    currentUser = await apiFetch("/api/auth/me");
    ensureAllowedRoute();
    renderShell();
  } catch {
    showLoginScreen();
  }
}

function showLoginScreen() {
  currentUser = null;
  renderLogin(appEl, (user) => {
    currentUser = user;
    currentRoute = "dashboard";
    ensureAllowedRoute();
    renderShell();
  }, storeName);
}

function navigate(route) {
  currentRoute = route;
  ensureAllowedRoute();
  renderShell();
}

let gridObserver = null;

function renderShell() {
  gridObserver?.disconnect();
  ensureAllowedRoute();
  const visibleNav = getAllowedNavItems();
  const activeMeta = visibleNav.find((n) => n.id === currentRoute) || visibleNav[0] || NAV_ITEMS[0];

  appEl.innerHTML = `
    <div class="app-shell">
      <div class="menu-backdrop" id="menu-backdrop" aria-hidden="true"></div>
      <aside class="sidebar" id="sidebar" aria-label="Menu principal">
        <div class="sidebar-brand">
          <div class="brand-mark">MF</div>
          <div>
            <div class="title">${escapeHtml(storeName)}</div>
            <div class="subtitle">Vestuário &amp; SEFAZ SP</div>
          </div>
          <button class="menu-close" id="menu-close" type="button" aria-label="Fechar menu">×</button>
        </div>

        <nav class="nav-list">
          ${visibleNav
            .map(
              (n) => `
            <button class="nav-item ${n.id === currentRoute ? "active" : ""}" data-route="${n.id}">
              <span style="display:inline-flex;align-items:center;opacity:0.9;">${ICONS[n.id] || ""}</span>
              <span>${escapeHtml(n.label)}</span>
            </button>`
            )
            .join("")}
        </nav>

        <div class="sidebar-footer">
          <div class="user-chip">
            <div class="user-avatar">${escapeHtml((currentUser?.username || "M")[0].toUpperCase())}</div>
            <div>
              <div style="font-weight:700;font-size:13px;color:#fff;">${escapeHtml(currentUser?.username || "master")}</div>
              <div style="font-size:11px;color:#94a3b8;">Perfil: ${escapeHtml(currentUser?.role || "master")}</div>
            </div>
          </div>
          <button id="logout-btn" class="btn btn-outline btn-sm sidebar-logout-btn" type="button">
            Sair do Sistema
          </button>
        </div>
      </aside>

      <div class="main-area">
        <header class="topbar">
          <button class="menu-toggle" id="menu-toggle" type="button" aria-controls="sidebar" aria-expanded="false">
            <span aria-hidden="true">☰</span> Menu
          </button>
          <h1>${escapeHtml(activeMeta.title)}</h1>
          ${window.__MODAFISCAL_DEMO__ ? "" : '<button id="app-install-btn" class="btn btn-outline app-install-btn" type="button">⬇ AppCelular</button>'}
          <div class="topbar-meta">
            <span class="badge badge-success">SEFAZ SP • NFC-e 65 / NF-e 55</span>
            <span class="badge badge-primary">NT 2025.002 IBS/CBS</span>
          </div>
        </header>
        <main id="view-content" class="content"></main>
      </div>
    </div>
  `;

  appEl.querySelectorAll(".nav-item").forEach((b) =>
    b.addEventListener("click", () => navigate(b.dataset.route))
  );
  appEl.querySelector("#menu-toggle").addEventListener("click", () => setMenuOpen(true));
  appEl.querySelector("#menu-close").addEventListener("click", () => {
    setMenuOpen(false);
    appEl.querySelector("#menu-toggle").focus();
  });
  appEl.querySelector("#menu-backdrop").addEventListener("click", () => setMenuOpen(false));
  appEl.querySelector("#app-install-btn")?.addEventListener("click", installApp);
  setMenuOpen(false);

  appEl.querySelector("#logout-btn").addEventListener("click", async () => {
    try {
      await apiFetch("/api/auth/logout", { method: "POST" });
    } catch {
      // ignore
    }
    showLoginScreen();
  });

  const viewEl = appEl.querySelector("#view-content");
  gridObserver = new MutationObserver(() => bindGridSelection(viewEl));
  gridObserver.observe(viewEl, { childList: true, subtree: true });

  if (currentRoute === "dashboard") renderDashboard(viewEl, navigate);
  else if (currentRoute === "pdv") renderPdv(viewEl);
  else if (currentRoute === "caixa") renderCash(viewEl);
  else if (currentRoute === "products") renderProducts(viewEl);
  else if (currentRoute === "sales") renderSales(viewEl);
  else if (currentRoute === "reports") renderReports(viewEl);
  else if (currentRoute === "accounting") renderAccounting(viewEl);
  else if (currentRoute === "settings") renderSettings(viewEl);
  else if (currentRoute === "controle") renderControl(viewEl, currentUser);

  bindGridSelection(viewEl);
}

window.addEventListener("modafiscal:unauthorized", () => {
  showLoginScreen();
});

bootstrap();
