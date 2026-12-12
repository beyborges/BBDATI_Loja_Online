// API client & shared formatting helpers

export function apiUrl(path) {
  const base = new URL(".", document.baseURI).pathname;
  return `${base}${String(path).replace(/^\//, "")}`;
}

export async function apiFetch(path, options = {}) {
  if (window.__MODAFISCAL_DEMO__) {
    const { demoApiFetch } = await import("./demo-api.js?v=20261212account1");
    return demoApiFetch(path, options);
  }
  const headers = {
    ...(options.body ? { "Content-Type": "application/json" } : {}),
    ...(options.headers || {}),
  };

  const res = await fetch(apiUrl(path), {
    ...options,
    headers,
    credentials: "same-origin",
  });

  if (res.status === 401 && path !== "/api/auth/login") {
    window.dispatchEvent(new CustomEvent("modafiscal:unauthorized"));
    throw new Error("Sessão expirada. Faça login novamente.");
  }

  const contentType = res.headers.get("content-type") || "";
  const data = contentType.includes("application/json")
    ? await res.json()
    : await res.text();

  if (!res.ok) {
    const err = new Error(
      typeof data === "object" && data?.detail
        ? typeof data.detail === "string"
          ? data.detail
          : data.detail.message || "Erro de validação"
        : `Erro HTTP ${res.status}`
    );
    err.detail = data?.detail;
    err.status = res.status;
    throw err;
  }
  return data;
}

export function brl(value) {
  return Number(value || 0).toLocaleString("pt-BR", {
    style: "currency",
    currency: "BRL",
  });
}

export function formatChave(chave) {
  return (chave || "").replace(/(\d{4})(?=\d)/g, "$1 ");
}

export function formatCnpj(doc) {
  const d = (doc || "").replace(/\D/g, "");
  if (d.length === 14) {
    return d.replace(/^(\d{2})(\d{3})(\d{3})(\d{4})(\d{2})$/, "$1.$2.$3/$4-$5");
  }
  if (d.length === 11) {
    return d.replace(/^(\d{3})(\d{3})(\d{3})(\d{2})$/, "$1.$2.$3-$4");
  }
  return doc || "";
}

export function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

export function showToast(message, type = "info") {
  const root = document.getElementById("toast-root");
  if (!root) return;
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = message;
  root.appendChild(el);
  setTimeout(() => el.remove(), 3800);
}

// Deterministic SVG matrix QR Code visual from NFC-e URL payload (validates visually on DANFE)
export function renderQrSvg(payload, size = 128) {
  const cells = 25;
  const cellSize = size / cells;
  let hash = 2166136261;
  for (let i = 0; i < payload.length; i++) {
    hash ^= payload.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  const isFinder = (r, c, sr, sc) => {
    const dr = r - sr;
    const dc = c - sc;
    if (dr < 0 || dr > 6 || dc < 0 || dc > 6) return null;
    if (dr === 0 || dr === 6 || dc === 0 || dc === 6) return true;
    if (dr >= 2 && dr <= 4 && dc >= 2 && dc <= 4) return true;
    return false;
  };
  let rects = "";
  for (let r = 0; r < cells; r++) {
    for (let c = 0; c < cells; c++) {
      let dark =
        isFinder(r, c, 0, 0) ??
        isFinder(r, c, 0, cells - 7) ??
        isFinder(r, c, cells - 7, 0);
      if (dark === null) {
        const idx = (r * cells + c) % payload.length;
        const mix = (payload.charCodeAt(idx) + r * 31 + c * 17 + (hash & 0xff)) % 7;
        dark = mix < 3 || (r === 6 && c % 2 === 0) || (c === 6 && r % 2 === 0);
      }
      if (dark) {
        rects += `<rect x="${(c * cellSize).toFixed(2)}" y="${(r * cellSize).toFixed(2)}" width="${cellSize.toFixed(2)}" height="${cellSize.toFixed(2)}" fill="#111827"/>`;
      }
    }
  }
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" style="background:#fff;padding:4px;border:1px solid #d1d5db">${rects}</svg>`;
}

export function normalizeSearchText(str) {
  return String(str ?? "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

function editDistanceAtMostOne(a, b) {
  if (Math.abs(a.length - b.length) > 1) return false;
  if (a.length === b.length) {
    let diffs = 0;
    for (let i = 0; i < a.length; i++) {
      if (a[i] !== b[i] && ++diffs > 1) return false;
    }
    return true;
  }
  const [shorter, longer] = a.length < b.length ? [a, b] : [b, a];
  let i = 0;
  let j = 0;
  let skipped = false;
  while (i < shorter.length && j < longer.length) {
    if (shorter[i] === longer[j]) {
      i++;
      j++;
    } else if (!skipped) {
      skipped = true;
      j++;
    } else {
      return false;
    }
  }
  return true;
}

export function matchesProductQuery(product, query) {
  const clean = normalizeSearchText(query).trim();
  if (!clean) return true;

  const variantsText = (product.variants || [])
    .map((v) => `${v.sku_variacao || ""} ${v.tamanho || ""} ${v.cor || ""} ${v.gtin_variacao || ""}`)
    .join(" ");

  const haystack = normalizeSearchText(
    `${product.codigo_interno || ""} ${product.descricao || ""} ${product.categoria || ""} ${product.marca || ""} ${product.composicao || ""} ${product.ncm || ""} ${product.cest || ""} ${product.gtin || ""} ${variantsText}`
  );
  const words = haystack.split(/[^a-z0-9]+/).filter(Boolean);
  const tokens = clean.split(/\s+/).filter(Boolean);

  return tokens.every((tok) => {
    if (haystack.includes(tok)) return true;
    if (tok.length >= 5) {
      return words.some((w) => w.length >= 4 && editDistanceAtMostOne(tok, w.slice(0, tok.length)));
    }
    return false;
  });
}
