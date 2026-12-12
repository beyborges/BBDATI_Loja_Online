// Shared UI patterns aligned with D:\LojaOnline\padroes\componentes

const ACTION_ICONS = {
  save: `<svg class="modal-action-icon icon-blue" viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/><polyline points="17 21 17 13 7 13 7 21"/><polyline points="7 3 7 8 15 8"/></svg>`,
  cancel: `<svg class="modal-action-icon icon-red" viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.3" stroke-linecap="round" stroke-linejoin="round"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>`,
  confirm: `<svg class="modal-action-icon icon-green" viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>`,
  add: `<svg class="modal-action-icon icon-green" viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/></svg>`,
  history: `<svg class="modal-action-icon icon-blue" viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><polyline points="3 3 3 8 8 8"/><polyline points="12 7 12 12 15 14"/></svg>`,
  folder: `<svg class="modal-action-icon icon-amber" viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/></svg>`,
  print: `<svg class="modal-action-icon icon-blue" viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="6 9 6 2 18 2 18 9"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="8"/></svg>`,
  download: `<svg class="modal-action-icon icon-blue" viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>`,
  send: `<svg class="modal-action-icon icon-green" viewBox="0 0 24 24" width="18" height="18" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><line x1="22" y1="2" x2="11" y2="13"/><polygon points="22 2 15 22 11 13 2 9 22 2"/></svg>`,
};

const WF_ICONS = {
  error: `<svg viewBox="0 0 48 48" width="48" height="48" aria-hidden="true"><circle cx="24" cy="24" r="21" fill="#dc2626"/><line x1="16" y1="16" x2="32" y2="32" stroke="#fff" stroke-width="4.2" stroke-linecap="round"/><line x1="32" y1="16" x2="16" y2="32" stroke="#fff" stroke-width="4.2" stroke-linecap="round"/></svg>`,
  warning: `<svg viewBox="0 0 48 48" width="48" height="48" aria-hidden="true"><path d="M24 4 45 41H3Z" fill="#f59e0b" stroke="#b45309" stroke-width="2" stroke-linejoin="round"/><rect x="22" y="16" width="4" height="13" rx="2" fill="#1f2937"/><circle cx="24" cy="34.5" r="2.3" fill="#1f2937"/></svg>`,
  info: `<svg viewBox="0 0 48 48" width="48" height="48" aria-hidden="true"><circle cx="24" cy="24" r="21" fill="#2563eb"/><circle cx="24" cy="14" r="2.6" fill="#fff"/><rect x="21.8" y="20" width="4.4" height="16" rx="2" fill="#fff"/></svg>`,
  success: `<svg viewBox="0 0 48 48" width="48" height="48" aria-hidden="true"><circle cx="24" cy="24" r="21" fill="#16a34a"/><polyline points="14 25 21 32 34 17" fill="none" stroke="#fff" stroke-width="4.2" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
  question: `<svg viewBox="0 0 48 48" width="48" height="48" aria-hidden="true"><circle cx="24" cy="24" r="21" fill="#0284c7"/><path d="M18.5 18a5.8 5.8 0 0 1 11.4 1.3c0 3.7-4.9 4.5-4.9 8.2" fill="none" stroke="#fff" stroke-width="3.6" stroke-linecap="round"/><circle cx="25" cy="34" r="2.3" fill="#fff"/></svg>`,
};

const WF_TITLES = {
  error: "Erro",
  warning: "Atenção",
  info: "Informação",
  success: "Concluído",
  confirm: "Confirmação",
  prompt: "Informar Dados",
};

function resolveActionIcon(btn) {
  if (!btn || btn.querySelector("svg")) return null;
  const text = (btn.textContent || "").trim().toLowerCase();
  if (!text) return null;
  if (/^(salvar|gravar|atualizar|emitir)/.test(text) || /salvar|gravar/.test(text)) return ACTION_ICONS.save;
  if (/^(cancelar|fechar|não|nao|sair|voltar)/.test(text) || /excluir|remover|desativar|inativar/.test(text)) return ACTION_ICONS.cancel;
  if (/^(aplicar|sim|ok|confirmar|finalizar|concluir)/.test(text)) return ACTION_ICONS.confirm;
  if (/^(novo|incluir|adicionar|\+ adicionar)/.test(text) || /^\+\s/.test(text)) return ACTION_ICONS.add;
  if (/hist[oó]rico/.test(text)) return ACTION_ICONS.history;
  if (/selecionar arquivo|escolher arquivo/.test(text)) return ACTION_ICONS.folder;
  if (/imprimir/.test(text)) return ACTION_ICONS.print;
  if (/baixar|xml|pdf|download/.test(text)) return ACTION_ICONS.download;
  if (/whatsapp|enviar|compartilhar/.test(text)) return ACTION_ICONS.send;
  return null;
}

export function injectModalButtonIcons(root = document) {
  root.querySelectorAll(".modal-box .modal-foot button, .modal-box .modal-foot a.btn, .modal-box button.btn-primary, .modal-box button.btn-emerald, .modal-box button.btn-danger").forEach((btn) => {
    if (btn.classList.contains("modal-close-x") || btn.closest(".modal-head")) return;
    const svg = resolveActionIcon(btn);
    if (!svg) return;
    btn.insertAdjacentHTML("afterbegin", svg);
  });
}

function centerModalBox(box) {
  if (!box) return;
  box.style.position = "";
  box.style.left = "";
  box.style.top = "";
  box.style.margin = "";
}

function clampPosition(left, top, width, height, margin = 8) {
  const maxLeft = Math.max(margin, window.innerWidth - width - margin);
  const maxTop = Math.max(margin, window.innerHeight - height - margin);
  return {
    left: Math.min(Math.max(margin, left), maxLeft),
    top: Math.min(Math.max(margin, top), maxTop),
  };
}

export function makeDraggableDialog(dialog, handle) {
  if (!dialog || !handle || handle.dataset.dragBound === "1") return;
  handle.dataset.dragBound = "1";

  let dragState = null;

  handle.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    if (e.target.closest("button, a, input, select, textarea, [role='button']")) return;
    const rect = dialog.getBoundingClientRect();
    dragState = {
      pointerId: e.pointerId,
      offsetX: e.clientX - rect.left,
      offsetY: e.clientY - rect.top,
      width: rect.width,
      height: rect.height,
    };
    dialog.style.position = "fixed";
    dialog.style.margin = "0";
    dialog.style.left = `${rect.left}px`;
    dialog.style.top = `${rect.top}px`;
    dialog.style.width = `${rect.width}px`;
    try {
      handle.setPointerCapture(e.pointerId);
    } catch (_) {}
    e.preventDefault();
  });

  handle.addEventListener("pointermove", (e) => {
    if (!dragState || e.pointerId !== dragState.pointerId) return;
    const pos = clampPosition(
      e.clientX - dragState.offsetX,
      e.clientY - dragState.offsetY,
      dragState.width,
      dragState.height
    );
    dialog.style.left = `${pos.left}px`;
    dialog.style.top = `${pos.top}px`;
  });

  const endDrag = (e) => {
    if (!dragState || e.pointerId !== dragState.pointerId) return;
    try {
      handle.releasePointerCapture(e.pointerId);
    } catch (_) {}
    dragState = null;
  };
  handle.addEventListener("pointerup", endDrag);
  handle.addEventListener("pointercancel", endDrag);
}

function upgradeModalElement(backdrop) {
  if (!backdrop) return;
  const box = backdrop.querySelector(".modal-box");
  if (!box) return;

  box.setAttribute("role", "dialog");
  box.setAttribute("aria-modal", "true");

  const head = box.querySelector(".modal-head");
  if (head) {
    const titleEl = head.querySelector("h1, h2, h3, h4, strong");
    if (titleEl && !titleEl.id) {
      titleEl.id = `modal-title-${Math.random().toString(36).slice(2, 8)}`;
    }
    if (titleEl?.id) box.setAttribute("aria-labelledby", titleEl.id);

    const headCloseBtn = head.querySelector("button[id$='-close'], button.modal-close-x");
    if (headCloseBtn) {
      headCloseBtn.className = "modal-close-x";
      headCloseBtn.textContent = "×";
      if (!headCloseBtn.getAttribute("aria-label")) {
        headCloseBtn.setAttribute("aria-label", "Fechar janela");
      }
      headCloseBtn.setAttribute("title", "Fechar");
    }

    makeDraggableDialog(box, head);
  }

  injectModalButtonIcons(box);
  centerModalBox(box);
}

function closeTopmostLayer() {
  const wf = document.getElementById("wf-overlay");
  if (wf) {
    const cancelBtn = wf.querySelector(".wf-btn-cancel") || wf.querySelector(".wf-close") || wf.querySelector(".wf-btn-ok");
    if (cancelBtn) {
      cancelBtn.click();
      return true;
    }
  }

  const installBackdrop = document.getElementById("install-backdrop");
  if (installBackdrop && !installBackdrop.hidden) {
    const closeBtn = installBackdrop.querySelector("#install-close");
    if (closeBtn) {
      closeBtn.click();
      return true;
    }
  }

  const modalRoot = document.getElementById("modal-root");
  if (modalRoot) {
    const backdrops = Array.from(modalRoot.querySelectorAll(".modal-backdrop")).filter((el) => {
      if (el.hidden) return false;
      const cs = window.getComputedStyle(el);
      return cs.display !== "none" && cs.visibility !== "hidden";
    });
    const top = backdrops[backdrops.length - 1];
    if (top) {
      const closeBtn =
        top.querySelector(".modal-head .modal-close-x") ||
        top.querySelector(".modal-foot button[id$='-cancel']") ||
        top.querySelector(".modal-foot button[id$='-close']") ||
        top.querySelector("button[id$='-close']");
      if (closeBtn) {
        closeBtn.click();
        return true;
      }
      top.remove();
      return true;
    }
  }
  return false;
}

let modalObserverBound = false;

export function enhanceModals() {
  if (modalObserverBound) return;
  modalObserverBound = true;

  const modalRoot = document.getElementById("modal-root");
  if (modalRoot) {
    const observer = new MutationObserver(() => {
      modalRoot.querySelectorAll(".modal-backdrop").forEach(upgradeModalElement);
    });
    observer.observe(modalRoot, { childList: true, subtree: false });
    modalRoot.querySelectorAll(".modal-backdrop").forEach(upgradeModalElement);
  }

  const installBackdrop = document.getElementById("install-backdrop");
  if (installBackdrop) {
    upgradeModalElement(installBackdrop);
  }

  window.addEventListener(
    "keydown",
    (e) => {
      if (e.key !== "Escape") return;
      if (closeTopmostLayer()) {
        e.preventDefault();
        e.stopImmediatePropagation();
      }
    },
    true
  );
}

export function bindGridSelection(root = document) {
  const tables = root.querySelectorAll(".table-wrap table");
  tables.forEach((table) => {
    if (table.dataset.gridBound === "1") return;
    table.dataset.gridBound = "1";
    table.classList.add("datagrid-table");

    const selectRow = (tr) => {
      if (!tr || tr.classList.contains("grid-empty-row")) return;
      const tbody = tr.closest("tbody");
      if (!tbody) return;
      tbody.querySelectorAll("tr.is-selected").forEach((old) => {
        old.classList.remove("is-selected");
        old.removeAttribute("aria-selected");
      });
      tr.classList.add("is-selected");
      tr.setAttribute("aria-selected", "true");
    };

    table.addEventListener("click", (e) => {
      if (e.target.closest("button, a, input, select, textarea, [role='button']")) return;
      const tr = e.target.closest("tbody tr");
      if (!tr || tr.classList.contains("grid-empty-row")) return;
      selectRow(tr);
    });

    table.setAttribute("tabindex", "0");
    table.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
      if (e.target && e.target.closest("button, a, input, select, textarea, [role='button']")) return;
      const tbody = table.querySelector("tbody");
      if (!tbody) return;
      const rows = Array.from(tbody.querySelectorAll("tr:not(.grid-empty-row)"));
      if (!rows.length) return;
      e.preventDefault();
      const idx = rows.findIndex((r) => r.classList.contains("is-selected"));
      let nextIdx = idx;
      if (e.key === "ArrowDown") {
        nextIdx = idx < rows.length - 1 ? idx + 1 : 0;
      } else {
        nextIdx = idx > 0 ? idx - 1 : rows.length - 1;
      }
      selectRow(rows[nextIdx]);
      rows[nextIdx].scrollIntoView({ block: "nearest" });
    });
  });
}

function createWfDialog({ type = "info", title, message, buttons, inputOptions }) {
  const prev = document.getElementById("wf-overlay");
  if (prev) prev.remove();

  const overlay = document.createElement("div");
  overlay.id = "wf-overlay";
  overlay.className = "wf-overlay";

  const dialog = document.createElement("div");
  dialog.className = "wf-dialog";
  dialog.setAttribute("role", "alertdialog");
  dialog.setAttribute("aria-modal", "true");

  const titlebar = document.createElement("div");
  titlebar.className = "wf-titlebar";

  const titleSpan = document.createElement("span");
  titleSpan.className = "wf-title";
  titleSpan.textContent = title || WF_TITLES[type] || "Informação";

  const closeBtn = document.createElement("button");
  closeBtn.type = "button";
  closeBtn.className = "wf-close";
  closeBtn.setAttribute("aria-label", "Fechar");
  closeBtn.textContent = "×";

  titlebar.append(titleSpan, closeBtn);

  const body = document.createElement("div");
  body.className = "wf-body";

  const iconEl = document.createElement("div");
  iconEl.className = "wf-icon";
  const iconKey = type === "confirm" || type === "prompt" ? "question" : type;
  iconEl.innerHTML = WF_ICONS[iconKey] || WF_ICONS.info;

  const contentWrap = document.createElement("div");
  contentWrap.className = "wf-content";

  const msgEl = document.createElement("div");
  msgEl.className = "wf-message";
  msgEl.textContent = message || "";
  contentWrap.appendChild(msgEl);

  let inputEl = null;
  if (inputOptions) {
    inputEl = document.createElement("input");
    inputEl.type = inputOptions.inputType || "text";
    inputEl.className = "wf-input";
    inputEl.placeholder = inputOptions.placeholder || "";
    inputEl.value = inputOptions.defaultValue || "";
    if (inputOptions.autocomplete) inputEl.autocomplete = inputOptions.autocomplete;
    contentWrap.appendChild(inputEl);
  }

  body.append(iconEl, contentWrap);

  const footer = document.createElement("div");
  footer.className = "wf-footer";

  dialog.append(titlebar, body, footer);
  overlay.appendChild(dialog);
  document.body.appendChild(overlay);

  makeDraggableDialog(dialog, titlebar);

  return { overlay, dialog, footer, closeBtn, inputEl };
}

function showSimpleDialog(type, message, titleOrCallback, maybeCallback) {
  const title = typeof titleOrCallback === "string" ? titleOrCallback : undefined;
  const callback = typeof titleOrCallback === "function" ? titleOrCallback : maybeCallback;

  return new Promise((resolve) => {
    const prevFocus = document.activeElement;
    const { overlay, footer, closeBtn } = createWfDialog({ type, title, message });

    const okBtn = document.createElement("button");
    okBtn.type = "button";
    okBtn.className = "wf-btn wf-btn-ok";
    okBtn.innerHTML = `${ACTION_ICONS.confirm}<span>OK</span>`;

    const cleanup = () => {
      overlay.remove();
      if (prevFocus && typeof prevFocus.focus === "function") {
        try {
          prevFocus.focus();
        } catch (_) {}
      }
      if (typeof callback === "function") callback();
      resolve();
    };

    okBtn.addEventListener("click", cleanup);
    closeBtn.addEventListener("click", cleanup);
    overlay.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === "Escape") {
        e.preventDefault();
        cleanup();
      }
    });

    footer.appendChild(okBtn);
    okBtn.focus();
  });
}

export const WinMsg = {
  error: (msg, titleOrCb, cb) => showSimpleDialog("error", msg, titleOrCb, cb),
  warning: (msg, titleOrCb, cb) => showSimpleDialog("warning", msg, titleOrCb, cb),
  info: (msg, titleOrCb, cb) => showSimpleDialog("info", msg, titleOrCb, cb),
  success: (msg, titleOrCb, cb) => showSimpleDialog("success", msg, titleOrCb, cb),
  confirm: (msg, options = {}) =>
    new Promise((resolve) => {
      const prevFocus = document.activeElement;
      const { overlay, footer, closeBtn } = createWfDialog({
        type: options.type || "confirm",
        title: options.title || "Confirmação",
        message: msg,
      });

      const cancelBtn = document.createElement("button");
      cancelBtn.type = "button";
      cancelBtn.className = "wf-btn wf-btn-cancel";
      cancelBtn.innerHTML = `${ACTION_ICONS.cancel}<span>${options.cancelLabel || "Não"}</span>`;

      const confirmBtn = document.createElement("button");
      confirmBtn.type = "button";
      confirmBtn.className = "wf-btn wf-btn-ok";
      confirmBtn.innerHTML = `${ACTION_ICONS.confirm}<span>${options.confirmLabel || "Sim"}</span>`;

      const finish = (accepted) => {
        overlay.remove();
        if (prevFocus && typeof prevFocus.focus === "function") {
          try {
            prevFocus.focus();
          } catch (_) {}
        }
        resolve(accepted);
      };

      cancelBtn.addEventListener("click", () => finish(false));
      closeBtn.addEventListener("click", () => finish(false));
      confirmBtn.addEventListener("click", () => finish(true));
      overlay.addEventListener("keydown", (e) => {
        if (e.key === "Escape") {
          e.preventDefault();
          finish(false);
        }
      });

      footer.append(cancelBtn, confirmBtn);
      confirmBtn.focus();
    }),
  prompt: (msg, options = {}) =>
    new Promise((resolve) => {
      const prevFocus = document.activeElement;
      const { overlay, footer, closeBtn, inputEl } = createWfDialog({
        type: "prompt",
        title: options.title || "Informar Dados",
        message: msg,
        inputOptions: options,
      });

      const cancelBtn = document.createElement("button");
      cancelBtn.type = "button";
      cancelBtn.className = "wf-btn wf-btn-cancel";
      cancelBtn.innerHTML = `${ACTION_ICONS.cancel}<span>${options.cancelLabel || "Cancelar"}</span>`;

      const confirmBtn = document.createElement("button");
      confirmBtn.type = "button";
      confirmBtn.className = "wf-btn wf-btn-ok";
      confirmBtn.innerHTML = `${ACTION_ICONS.confirm}<span>${options.confirmLabel || "Confirmar"}</span>`;

      const finish = (val) => {
        overlay.remove();
        if (prevFocus && typeof prevFocus.focus === "function") {
          try {
            prevFocus.focus();
          } catch (_) {}
        }
        resolve(val);
      };

      cancelBtn.addEventListener("click", () => finish(null));
      closeBtn.addEventListener("click", () => finish(null));
      confirmBtn.addEventListener("click", () => finish(inputEl ? inputEl.value : ""));
      overlay.addEventListener("keydown", (e) => {
        if (e.key === "Escape") {
          e.preventDefault();
          finish(null);
        } else if (e.key === "Enter") {
          e.preventDefault();
          finish(inputEl ? inputEl.value : "");
        }
      });

      footer.append(cancelBtn, confirmBtn);
      if (inputEl) inputEl.focus();
      else confirmBtn.focus();
    }),
};

export function printElementInIframe(element, { title = "Impressão", pageCss = "@page { size: A4; margin: 12mm; }", extraCss = "" } = {}) {
  if (!element) return;

  const existing = document.getElementById("hidden-print-iframe");
  if (existing) existing.remove();

  const iframe = document.createElement("iframe");
  iframe.id = "hidden-print-iframe";
  iframe.setAttribute("aria-hidden", "true");
  iframe.style.cssText =
    "position:fixed;left:-10000px;top:0;width:1px;height:1px;border:0;opacity:0;pointer-events:none;";
  document.body.appendChild(iframe);

  const doc = iframe.contentDocument || iframe.contentWindow?.document;
  if (!doc) {
    iframe.remove();
    return;
  }

  const headLinks = Array.from(document.querySelectorAll('link[rel="stylesheet"], style'))
    .map((node) => node.outerHTML)
    .join("\n");

  const safeTitle = String(title)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");

  doc.open();
  doc.write(`<!DOCTYPE html>
<html lang="pt-BR">
<head>
  <meta charset="UTF-8" />
  <title>${safeTitle}</title>
  ${headLinks}
  <style>
    ${pageCss}
    html, body { background: #fff !important; margin: 0; padding: 8px; }
    .print-hide, .btn, button { display: none !important; }
    ${extraCss}
  </style>
</head>
<body>
  ${element.outerHTML}
</body>
</html>`);
  doc.close();

  const cleanup = () => {
    setTimeout(() => {
      if (iframe.parentNode) iframe.remove();
    }, 250);
  };

  const triggerPrint = async () => {
    const win = iframe.contentWindow;
    if (!win) {
      cleanup();
      return;
    }
    try {
      if (doc.fonts?.ready) await doc.fonts.ready;
    } catch (_) {}

    let cleaned = false;
    const onAfterPrint = () => {
      if (cleaned) return;
      cleaned = true;
      win.removeEventListener("afterprint", onAfterPrint);
      cleanup();
    };
    win.addEventListener("afterprint", onAfterPrint);
    setTimeout(onAfterPrint, 60000);

    win.focus();
    win.print();
  };

  if (doc.readyState === "complete") {
    setTimeout(triggerPrint, 80);
  } else {
    iframe.addEventListener("load", () => setTimeout(triggerPrint, 80), { once: true });
  }
}
