// Browser-only API for the public GitHub Pages demonstration.
// Every visitor has an isolated localStorage database; this is not a fiscal service.

const DATA_KEY = "modafiscal-pages-demo-v1";
const SESSION_KEY = "modafiscal-pages-session-v1";
const MODULES = ["dashboard", "pdv", "caixa", "products", "sales", "reports", "accounting", "settings", "controle"];
const PAYMENT = { "01": "Dinheiro", "03": "Cartão de Crédito", "04": "Cartão de Débito", "17": "PIX", "99": "Outros" };
let databasePromise;

const clone = (value) => structuredClone(value);
const money = (value) => Math.round((Number(value) || 0) * 100) / 100;
const now = () => new Date().toLocaleString("sv-SE").replace("T", " ");
const fail = (status, detail) => { const error = new Error(detail); error.status = status; error.detail = detail; throw error; };
const save = (db) => localStorage.setItem(DATA_KEY, JSON.stringify(db));

async function database() {
  if (!databasePromise) databasePromise = (async () => {
    try {
      const saved = JSON.parse(localStorage.getItem(DATA_KEY));
      if (saved?.products && saved?.users && saved?.sales) {
        if (!saved.modules?.some((module) => module.id === "reports")) {
          saved.modules = [...(saved.modules || []), { id: "reports", label: "Relatório", description: "Vendas e caixa por período, com impressão" }];
          save(saved);
        }
        if (!saved.modules?.some((module) => module.id === "accounting")) {
          saved.modules = [...(saved.modules || []), { id: "accounting", label: "Contábeis", description: "Consulta e exportação de dados por período" }];
          save(saved);
        }
        const master = saved.users.find((user) => user.username === "master");
        if (master?.password) {
          delete master.password;
          save(saved);
        }
        return saved;
      }
    } catch { /* Seed the browser database. */ }
    const response = await fetch(new URL("../../demo-seed.json", import.meta.url));
    if (!response.ok) fail(503, "Não foi possível carregar os dados de demonstração.");
    const db = await response.json();
    save(db);
    return db;
  })();
  return databasePromise;
}

const safeUser = (user) => {
  const { password, ...visible } = user;
  return clone(visible);
};
const currentUser = (db) => db.users.find((user) => user.id === Number(sessionStorage.getItem(SESSION_KEY)) && user.active);
const permissions = (user) => user?.username === "master" ? MODULES : (user?.permissions || ["pdv"]);
function requireModule(user, ...allowed) {
  if (!user) fail(401, "Sessão não autenticada. Faça login para acessar.");
  if (allowed.length && !allowed.some((item) => permissions(user).includes(item))) fail(403, "Seu usuário não possui permissão para acessar este módulo.");
}

function productValidation(product) {
  const errors = [];
  if (!/^\d{8}$/.test(String(product.ncm || ""))) errors.push({ campo: "ncm", rejeicao: "NCM inválido", mensagem: "Informe um NCM com 8 dígitos." });
  if (!product.sem_gtin && !/^(\d{8}|\d{12,14})$/.test(String(product.gtin || ""))) errors.push({ campo: "gtin", rejeicao: "GTIN inválido", mensagem: "Informe um GTIN ou marque SEM GTIN." });
  if (!product.codigo_interno?.trim()) errors.push({ campo: "codigo_interno", rejeicao: "Obrigatório", mensagem: "Informe o código interno." });
  if (!product.descricao?.trim()) errors.push({ campo: "descricao", rejeicao: "Obrigatório", mensagem: "Informe a descrição." });
  return { valid: !errors.length, errors, warnings: [], sefaz_status: errors.length ? "BLOQUEIO_PREVENTIVO" : "APTO_EMISSAO" };
}

function refreshProduct(product) {
  product.variants ||= [];
  product.usa_grade = Boolean(product.usa_grade);
  product.sem_gtin = Boolean(product.sem_gtin);
  product.ativo = Boolean(product.ativo);
  product.estoque_total = product.usa_grade ? product.variants.reduce((sum, variant) => sum + Number(variant.estoque || 0), 0) : Number(product.estoque_unico || 0);
  product.estoque_baixo = product.usa_grade ? product.variants.some((variant) => variant.estoque <= variant.estoque_minimo) : product.estoque_unico <= product.estoque_minimo;
  product.validacao_sefaz = productValidation(product);
  return product;
}

function cashSummary(register) {
  if (!register) return null;
  const moves = register.movements || [];
  const sum = (type, method) => money(moves.filter((move) => move.movement_type === type && (!method || move.payment_method === method)).reduce((total, move) => total + Number(move.amount), 0));
  const cashSales = sum("VENDA", "Dinheiro");
  const reversals = sum("ESTORNO");
  register.resumo = {
    saldo_inicial: Number(register.opening_balance),
    entradas_dinheiro: cashSales,
    entradas_pix: sum("VENDA", "PIX"),
    entradas_credito: sum("VENDA", "Cartão de Crédito"),
    entradas_debito: sum("VENDA", "Cartão de Débito"),
    suprimentos: sum("SUPRIMENTO"),
    sangrias: Math.abs(sum("SANGRIA")),
    estornos: Math.abs(reversals),
    saldo_gaveta_dinheiro: money(Number(register.opening_balance) + cashSales + sum("SUPRIMENTO") + sum("SANGRIA") + sum("ESTORNO", "Dinheiro")),
    total_vendas: money(sum("VENDA") + reversals),
  };
  return register;
}

function dashboard(db, startDate, endDate) {
  const data = clone(db.dashboard);
  const active = db.sales.filter((sale) => sale.status !== "CANCELADA" && sale.created_at.slice(0, 10) >= startDate && sale.created_at.slice(0, 10) <= endDate);
  const today = now().slice(0, 10);
  const month = today.slice(0, 7);
  const total = (key) => money(active.reduce((sum, sale) => sum + Number(sale[key] || 0), 0));
  const alerts = db.products.filter((product) => product.ativo && refreshProduct(product).estoque_baixo);
  data.empresa = clone(db.config);
  data.kpis = {
    faturamento_hoje: money(active.filter((sale) => sale.created_at.startsWith(today)).reduce((sum, sale) => sum + sale.total, 0)),
    faturamento_mes: money(active.filter((sale) => sale.created_at.startsWith(month)).reduce((sum, sale) => sum + sale.total, 0)),
    faturamento_total: total("total"), qtd_vendas: active.length,
    ticket_medio: active.length ? money(total("total") / active.length) : 0,
    qtd_nfce: active.filter((sale) => sale.modelo === "65").length,
    qtd_nfe: active.filter((sale) => sale.modelo === "55").length,
    pecas_em_estoque: db.products.filter((product) => product.ativo).reduce((sum, product) => sum + refreshProduct(product).estoque_total, 0),
    total_produtos: db.products.filter((product) => product.ativo).length,
    produtos_aptos_sefaz: db.products.filter((product) => product.ativo && productValidation(product).valid).length,
    qtd_alertas_estoque: alerts.length,
  };
  data.previsao_tributaria = { total_icms: total("total_icms"), total_pis: total("total_pis"), total_cofins: total("total_cofins"), total_ibs: total("total_ibs"), total_cbs: total("total_cbs"), total_ibs_cbs: money(total("total_ibs") + total("total_cbs")), total_aprox_tributos: total("total_aprox_tributos") };
  const byDay = new Map(), byPayment = new Map(), byNcm = new Map();
  for (const sale of active) {
    const day = sale.created_at.slice(0, 10), dayRow = byDay.get(day) || { dia: day, qtd: 0, total: 0 };
    dayRow.qtd++; dayRow.total = money(dayRow.total + sale.total); byDay.set(day, dayRow);
    for (const payment of sale.payments || []) {
      const label = payment.descricao_pag, row = byPayment.get(label) || { metodo: label, qtd: 0, total: 0 };
      row.qtd++; row.total = money(row.total + payment.valor); byPayment.set(label, row);
    }
    for (const item of sale.items || []) {
      const group = String(item.ncm || "").startsWith("61") ? "Malha (61)" : "Tecido Plano (62)";
      const row = byNcm.get(group) || { grupo: group, pecas: 0, total: 0 };
      row.pecas += Number(item.quantidade); row.total = money(row.total + item.valor_total); byNcm.set(group, row);
    }
  }
  data.graficos = { vendas_por_dia: [...byDay.values()].sort((a, b) => b.dia.localeCompare(a.dia)).slice(0, 7), vendas_por_pagamento: [...byPayment.values()], vendas_por_capitulo_ncm: [...byNcm.values()] };
  data.alertas_estoque = alerts.map((product) => ({ codigo_interno: product.codigo_interno, descricao: product.descricao, estoque_total: product.estoque_total, variacoes_baixas: product.variants.filter((variant) => variant.estoque <= variant.estoque_minimo).map((variant) => `${variant.tamanho}/${variant.cor}`) }));
  data.ultimas_vendas = clone(db.sales.filter((sale) => sale.created_at.slice(0, 10) >= startDate && sale.created_at.slice(0, 10) <= endDate).sort((a, b) => b.id - a.id).slice(0, 12));
  data.periodo = { inicio: startDate, fim: endDate };
  return data;
}

function reportPeriod(query) {
  const today = now().slice(0, 10);
  const inicio = query.get("start_date") || `${today.slice(0, 7)}-01`;
  const fim = query.get("end_date") || today;
  if (!/^\d{4}-\d{2}-\d{2}$/.test(inicio) || !/^\d{4}-\d{2}-\d{2}$/.test(fim) || inicio > fim) fail(422, "O período informado é inválido.");
  return { inicio, fim };
}

function reports(db, query) {
  const periodo = reportPeriod(query);
  const inside = (value) => String(value || "").slice(0, 10) >= periodo.inicio && String(value || "").slice(0, 10) <= periodo.fim;
  const sales = db.sales.filter((sale) => inside(sale.created_at)).sort((a, b) => b.id - a.id);
  const active = sales.filter((sale) => sale.status !== "CANCELADA");
  const registers = [...(db.cash.history || []), db.cash.open_register].filter(Boolean);
  const relevantRegisters = registers.filter((reg) => inside(reg.opened_at) || inside(reg.closed_at));
  const movements = registers.flatMap((reg) => reg.movements || []).filter((m) => inside(m.created_at)).sort((a, b) => String(b.created_at).localeCompare(String(a.created_at)));
  const totals = Object.fromEntries(["ABERTURA", "VENDA", "SUPRIMENTO", "SANGRIA", "ESTORNO"].map((type) => [type, money(movements.filter((m) => m.movement_type === type).reduce((sum, m) => sum + Number(m.amount), 0))]));
  return { periodo, empresa: { nome_fantasia: db.config.nome_fantasia, razao_social: db.config.razao_social, cnpj: db.config.cnpj }, vendas: { resumo: { quantidade: active.length, canceladas: sales.length - active.length, total: money(active.reduce((sum, sale) => sum + Number(sale.total), 0)), nfce: active.filter((sale) => sale.modelo === "65").length, nfe: active.filter((sale) => sale.modelo === "55").length }, items: clone(sales) }, caixa: { resumo: totals, movimentacoes: clone(movements), caixas: clone(relevantRegisters) } };
}

function saleList(db, query) {
  return [...db.sales].filter((sale) => (!query.get("modelo") || sale.modelo === query.get("modelo")) && (!query.get("status") || sale.status === query.get("status")) && (query.get("today_only") !== "true" || sale.created_at.startsWith(now().slice(0, 10))) && (!query.get("start_date") || sale.created_at.slice(0, 10) >= query.get("start_date")) && (!query.get("end_date") || sale.created_at.slice(0, 10) <= query.get("end_date"))).sort((a, b) => b.id - a.id).map((sale) => {
    const { xml_conteudo, emitente, items, payments, ...row } = sale;
    return { ...row, qtd_itens: items.reduce((sum, item) => sum + Number(item.quantidade), 0), forma_pagamento: payments.map((payment) => payment.descricao_pag).join(", ") || "Não informado" };
  });
}

function makeSale(db, input, user) {
  if (!db.cash.open_register) fail(409, "Não há caixa aberto. Abra o caixa antes de realizar a venda.");
  if (db.config.ambiente === 1) fail(422, "Produção indisponível na demonstração.");
  if (input.emitir_como && input.emitir_como !== "PREVISAO_EMITIDA") fail(422, "A demonstração não autoriza documentos na SEFAZ.");
  if (!Array.isArray(input.items) || !input.items.length) fail(422, "Adicione produtos à venda.");
  const requested = new Map();
  const items = input.items.map((entry, index) => {
    const product = db.products.find((candidate) => candidate.id === Number(entry.product_id) && candidate.ativo);
    if (!product || !productValidation(product).valid) fail(422, "Produto indisponível ou inválido para a prévia.");
    const variant = product.usa_grade ? product.variants.find((candidate) => candidate.id === Number(entry.variant_id)) : null;
    if (product.usa_grade && !variant) fail(422, "Selecione tamanho e cor.");
    const quantity = Number(entry.quantidade);
    if (!Number.isInteger(quantity) || quantity <= 0) fail(422, "A quantidade deve ser inteira e positiva.");
    const stock = variant ? variant.estoque : product.estoque_unico;
    const key = variant ? `v${variant.id}` : `p${product.id}`;
    requested.set(key, (requested.get(key) || 0) + quantity);
    if (requested.get(key) > stock) fail(422, "Estoque insuficiente para a venda.");
    const unit = Number(entry.valor_unitario ?? product.preco_venda), discount = money(entry.desconto || 0);
    const gross = money(unit * quantity), net = money(gross - discount);
    if (net < 0) fail(422, "Desconto maior que o valor do item.");
    const ibs = money(net * (Number(product.aliq_ibs_uf || 0) + Number(product.aliq_ibs_mun || 0)) / 100);
    const cbs = money(net * Number(product.aliq_cbs || 0) / 100);
    return { id: index + 1, n_item: index + 1, product_id: product.id, variant_id: variant?.id || null, codigo_interno: product.codigo_interno, gtin: product.sem_gtin ? "SEM GTIN" : product.gtin, descricao: product.descricao, tamanho: variant?.tamanho || "", cor: variant?.cor || "", ncm: product.ncm, cest: product.cest, cfop: product.cfop_interno, u_com: product.u_com, quantidade: quantity, valor_unitario: unit, desconto: discount, valor_total: net, origem: product.origem, csosn_cst: product.csosn, base_icms: net, aliq_icms: product.aliq_icms, valor_icms: 0, cst_pis: product.cst_pis, aliq_pis: product.aliq_pis, valor_pis: 0, cst_cofins: product.cst_cofins, aliq_cofins: product.aliq_cofins, valor_cofins: 0, cst_ibs_cbs: product.cst_ibs_cbs, c_class_trib: product.c_class_trib, aliq_ibs_uf: product.aliq_ibs_uf, aliq_ibs_mun: product.aliq_ibs_mun, valor_ibs: ibs, aliq_cbs: product.aliq_cbs, valor_cbs: cbs, valor_aprox_tributos: money(net * Number(product.aliq_aprox_tributos || 0) / 100) };
  });
  const subtotal = money(items.reduce((sum, item) => sum + item.valor_unitario * item.quantidade, 0));
  const discount = money(items.reduce((sum, item) => sum + item.desconto, 0) + Number(input.desconto_global || 0));
  const total = money(subtotal - discount);
  if (total <= 0) fail(422, "O total deve ser positivo.");
  const received = money((input.payments || []).reduce((sum, payment) => sum + Number(payment.valor || 0), 0));
  if (received < total) fail(422, "Valor recebido menor que o total da venda.");
  const change = money(received - total);
  if (change > 0 && !(input.payments || []).some((payment) => payment.t_pag === "01" && Number(payment.valor) >= change)) fail(422, "Troco só é permitido em dinheiro.");
  const number = Number(db.config.prox_num_nfce || 1), id = Math.max(0, ...db.sales.map((sale) => sale.id)) + 1;
  const key = String(Date.now()).padStart(44, "0").slice(-44);
  const payments = (input.payments || []).map((payment) => ({ t_pag: payment.t_pag, descricao_pag: PAYMENT[payment.t_pag] || "Outros", valor: money(payment.valor) }));
  const sale = { id, modelo: input.modelo || "65", serie: db.config.serie_nfce, numero: number, chave_acesso: key, protocolo: "", status: "PREVISAO_EMITIDA", ambiente: 2, crt_emitente: db.config.crt, dest_nome: input.dest_nome || "CONSUMIDOR NÃO IDENTIFICADO", dest_doc: input.dest_doc || "", dest_ie: input.dest_ie || "", dest_uf: input.dest_uf || db.config.uf, dest_municipio: input.dest_municipio || "", dest_endereco: input.dest_endereco || "", dest_email: input.dest_email || "", subtotal, desconto: discount, total, total_icms: 0, total_pis: 0, total_cofins: 0, total_ibs: money(items.reduce((sum, item) => sum + item.valor_ibs, 0)), total_cbs: money(items.reduce((sum, item) => sum + item.valor_cbs, 0)), total_aprox_tributos: money(items.reduce((sum, item) => sum + item.valor_aprox_tributos, 0)), valor_recebido: received, troco: change, qrcode_url: "", xml_conteudo: `<NFe><infNFe><infCpl>SIMULAÇÃO FISCAL SEM VALOR FISCAL</infCpl><nNF>${number}</nNF><vNF>${total.toFixed(2)}</vNF></infNFe></NFe>`, justificativa_cancelamento: "", cancelado_em: "", user_id: user.id, created_at: now(), emitente: clone(db.config), items, payments };
  db.sales.push(sale);
  for (const item of items) {
    const product = db.products.find((candidate) => candidate.id === item.product_id);
    if (item.variant_id) product.variants.find((variant) => variant.id === item.variant_id).estoque -= item.quantidade;
    else product.estoque_unico -= item.quantidade;
    refreshProduct(product);
  }
  db.config.prox_num_nfce = number + 1;
  const register = db.cash.open_register;
  if (register) for (const payment of payments) register.movements.unshift({ id: Date.now() + Math.random(), register_id: register.id, sale_id: id, user_id: user.id, user_name: user.full_name, movement_type: "VENDA", payment_method: payment.descricao_pag, description: `Venda #${String(number).padStart(6, "0")}`, amount: money(payment.valor - (payment.t_pag === "01" ? change : 0)), created_at: now() });
  cashSummary(register);
  save(db);
  return clone(sale);
}

export async function demoApiFetch(path, options = {}) {
  const db = await database();
  const url = new URL(path, location.origin);
  const route = url.pathname;
  const method = (options.method || "GET").toUpperCase();
  const body = options.body ? JSON.parse(options.body) : {};
  if (route === "/api/auth/login" && method === "POST") {
    const user = db.users.find((candidate) => candidate.username === String(body.username || "").trim().toLowerCase() && candidate.active);
    const expectedPassword = user?.username === "master" ? "Demo@2026" : user?.password;
    if (!user || String(body.password || "") !== expectedPassword) {
      fail(401, user?.username === "master"
        ? "Senha da demonstração inválida. Use Demo@2026; a senha do sistema local não funciona neste site."
        : "Usuário ou senha inválidos.");
    }
    sessionStorage.setItem(SESSION_KEY, String(user.id));
    return { token: "demo-local-session", user: safeUser(user), expires_at: "" };
  }
  const user = currentUser(db);
  if (route === "/api/auth/me") { requireModule(user); return safeUser(user); }
  if (route === "/api/auth/logout") { requireModule(user); sessionStorage.removeItem(SESSION_KEY); return { ok: true }; }
  requireModule(user);
  if (route === "/api/fiscal/catalogs") return clone(db.catalogs);
  if (route === "/api/fiscal/config") {
    if (method === "PUT") { requireModule(user, "settings"); Object.assign(db.config, body, { ambiente: 2, has_certificate: false }); save(db); }
    const config = clone(db.config);
    if (!permissions(user).includes("settings")) delete config.csc_token;
    return config;
  }
  if (route === "/api/fiscal/fields-config") {
    if (method === "PUT") { requireModule(user, "products"); db.fields = body.fields || db.fields; save(db); }
    return { fields: clone(db.fields) };
  }
  if (route === "/api/fiscal/certificate") fail(422, "A demonstração online não aceita certificados digitais.");
  if (route === "/api/dashboard") { requireModule(user, "dashboard"); const period = reportPeriod(url.searchParams); return dashboard(db, period.inicio, period.fim); }
  if (route === "/api/reports") { requireModule(user, "reports"); return reports(db, url.searchParams); }
  if (route === "/api/accounting") {
    requireModule(user, "accounting");
    const period = reportPeriod(url.searchParams);
    const documents = db.sales.filter((sale) => sale.created_at.slice(0, 10) >= period.inicio && sale.created_at.slice(0, 10) <= period.fim).map(({ xml_conteudo, items, payments, emitente, ...sale }) => sale);
    const authorized = documents.filter((sale) => sale.status === "AUTORIZADA" || sale.status === "AUTORIZADA_HOMOLOG");
    return { periodo: period, resumo: { total_documentos: documents.length, autorizados_producao: authorized.filter((sale) => sale.status === "AUTORIZADA").length, autorizados_homologacao: authorized.filter((sale) => sale.status === "AUTORIZADA_HOMOLOG").length, previas: documents.filter((sale) => sale.status === "PREVISAO_EMITIDA").length, cancelados: documents.filter((sale) => sale.status === "CANCELADA").length, valor_autorizado_producao: 0, valor_autorizado_homologacao: 0 }, documentos: clone(documents) };
  }
  if (route === "/api/products/validate" && method === "POST") { requireModule(user, "products"); return productValidation(body); }
  if (route === "/api/products") {
    requireModule(user, "products", "pdv");
    if (method === "GET") return clone(db.products.filter((product) => (!url.searchParams.get("only_active") || product.ativo) && (!url.searchParams.get("search") || `${product.codigo_interno} ${product.descricao} ${product.ncm} ${product.gtin} ${product.categoria}`.toLowerCase().includes(url.searchParams.get("search").toLowerCase()))).map(refreshProduct));
    requireModule(user, "products");
    const validation = productValidation(body);
    if (!validation.valid) fail(422, validation.errors[0].mensagem);
    if (db.products.some((product) => product.codigo_interno === body.codigo_interno)) fail(409, "Código interno já cadastrado.");
    const product = refreshProduct({ ...body, id: Math.max(0, ...db.products.map((item) => item.id)) + 1, ativo: true, variants: (body.variants || []).map((variant, index) => ({ ...variant, id: Date.now() + index, ativo: true })) });
    db.products.push(product); save(db); return clone(product);
  }
  const productMatch = route.match(/^\/api\/products\/(\d+)$/);
  if (productMatch) {
    const product = db.products.find((item) => item.id === Number(productMatch[1]));
    if (!product) fail(404, "Produto não encontrado.");
    if (method === "GET") { requireModule(user, "products", "pdv"); return clone(refreshProduct(product)); }
    requireModule(user, "products");
    if (method === "DELETE") { product.ativo = false; save(db); return { ok: true, archived: true, message: "Produto inativado." }; }
    const validation = productValidation(body);
    if (!validation.valid) fail(422, validation.errors[0].mensagem);
    Object.assign(product, body, { id: product.id, variants: (body.variants || []).map((variant, index) => ({ ...variant, id: variant.id || Date.now() + index, ativo: true })) });
    refreshProduct(product); save(db); return clone(product);
  }
  if (route === "/api/sales") { requireModule(user, "sales", "pdv", "dashboard", "caixa"); return saleList(db, url.searchParams); }
  if (route === "/api/sales/emit" && method === "POST") { requireModule(user, "pdv"); return makeSale(db, body, user); }
  const saleMatch = route.match(/^\/api\/sales\/(\d+)(?:\/(cancel|xml))?$/);
  if (saleMatch) {
    const sale = db.sales.find((item) => item.id === Number(saleMatch[1]));
    if (!sale) fail(404, "Venda não encontrada.");
    if (!saleMatch[2]) { requireModule(user, "sales", "pdv", "dashboard", "caixa"); return clone(sale); }
    if (saleMatch[2] === "xml") { requireModule(user, "sales", "pdv", "dashboard", "caixa"); return sale.xml_conteudo; }
    requireModule(user, "sales");
    if (sale.status === "CANCELADA") fail(409, "Venda já cancelada.");
    sale.status = "CANCELADA"; sale.justificativa_cancelamento = body.justificativa || ""; sale.cancelado_em = now();
    for (const item of sale.items) {
      const product = db.products.find((candidate) => candidate.id === item.product_id);
      if (!product) continue;
      if (item.variant_id) product.variants.find((variant) => variant.id === item.variant_id).estoque += item.quantidade;
      else product.estoque_unico += item.quantidade;
      refreshProduct(product);
    }
    const register = db.cash.open_register;
    if (register) for (const payment of sale.payments) register.movements.unshift({ id: Date.now() + Math.random(), register_id: register.id, sale_id: sale.id, user_id: user.id, user_name: user.full_name, movement_type: "ESTORNO", payment_method: payment.descricao_pag, description: `Estorno venda #${sale.numero}`, amount: -money(payment.valor - (payment.t_pag === "01" ? sale.troco : 0)), created_at: now() });
    cashSummary(register); save(db); return clone(sale);
  }
  if (route === "/api/cash/status") { requireModule(user, "caixa", "pdv"); cashSummary(db.cash.open_register); return clone(db.cash); }
  if (route === "/api/cash/open" && method === "POST") {
    requireModule(user, "caixa", "pdv"); if (db.cash.open_register) fail(409, "Já existe um caixa aberto.");
    const register = { id: Math.max(0, ...db.cash.history.map((item) => item.id)) + 1, opened_by_user_id: user.id, opened_by_name: user.full_name, opened_at: now(), closed_by_user_id: null, closed_by_name: "", closed_at: "", opening_balance: money(body.opening_balance), closing_balance_expected: 0, closing_balance_counted: 0, notes: body.notes || "", closing_notes: "", status: "ABERTO", movements: [] };
    db.cash.open_register = cashSummary(register); save(db); return clone(register);
  }
  if (route === "/api/cash/movement" && method === "POST") {
    requireModule(user, "caixa"); const register = db.cash.open_register; if (!register) fail(422, "Não há caixa aberto.");
    const amount = money(body.amount); if (amount <= 0) fail(422, "Valor inválido.");
    if (!["SUPRIMENTO", "SANGRIA"].includes(body.movement_type)) fail(422, "Movimentação inválida.");
    register.movements.unshift({ id: Date.now(), register_id: register.id, sale_id: null, user_id: user.id, user_name: user.full_name, movement_type: body.movement_type, payment_method: "Dinheiro", description: body.description || body.movement_type, amount: body.movement_type === "SANGRIA" ? -amount : amount, created_at: now() });
    cashSummary(register); save(db); return clone(register);
  }
  if (route === "/api/cash/close" && method === "POST") {
    requireModule(user, "caixa"); const register = db.cash.open_register; if (!register) fail(404, "Não há caixa aberto.");
    cashSummary(register); Object.assign(register, { status: "FECHADO", closed_by_user_id: user.id, closed_by_name: user.full_name, closed_at: now(), closing_balance_expected: register.resumo.saldo_gaveta_dinheiro, closing_balance_counted: money(body.closing_balance_counted), closing_notes: body.notes || "" });
    db.cash.history.unshift(register); db.cash.open_register = null; save(db); return clone(register);
  }
  if (route === "/api/users") {
    requireModule(user, "controle");
    if (method === "GET") return { users: db.users.filter((item) => item.username !== "master" || user.username === "master").map(safeUser), modules: clone(db.modules) };
    if (body.username === "master" || body.role === "master") fail(422, "O cadastro master é exclusivo do administrador.");
    if (db.users.some((item) => item.username === body.username)) fail(409, "Usuário já existe.");
    if (!body.username || !body.full_name || String(body.password || "").length < 4) fail(422, "Informe usuário, nome e senha.");
    const created = { id: Math.max(0, ...db.users.map((item) => item.id)) + 1, username: body.username, full_name: body.full_name, role: body.role || "operador", active: body.active !== false, permissions: body.permissions || ["pdv"], password: body.password, created_at: now() };
    db.users.push(created); save(db); return safeUser(created);
  }
  const userMatch = route.match(/^\/api\/users\/(\d+)$/);
  if (userMatch) {
    requireModule(user, "controle"); const target = db.users.find((item) => item.id === Number(userMatch[1]));
    if (!target || (target.username === "master" && user.username !== "master")) fail(404, "Usuário não encontrado.");
    if (method === "DELETE") { if (target.username === "master" || target.id === user.id) fail(422, "Usuário protegido."); target.active = false; save(db); return { ok: true, message: "Usuário desativado." }; }
    if (body.role === "master" && target.username !== "master") fail(422, "Perfil master reservado.");
    Object.assign(target, { full_name: body.full_name || target.full_name, role: target.username === "master" ? "master" : body.role || target.role, active: target.username === "master" ? true : body.active ?? target.active, permissions: target.username === "master" ? MODULES : body.permissions || target.permissions });
    if (body.password && target.username !== "master") target.password = body.password;
    save(db); return safeUser(target);
  }
  fail(404, "Recurso indisponível na demonstração.");
}
