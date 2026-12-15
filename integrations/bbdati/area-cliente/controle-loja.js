// Controle de lojas e licenças, exclusivo do painel de administração BBDATI.
let lojas = [];

async function carregarControleLoja() {
  const tbody = document.getElementById('tbody-controle-loja');
  tbody.innerHTML = '<tr><td colspan="7">Carregando lojas...</td></tr>';
  try {
    if (!clientes.length) await carregarClientes();
    lojas = await api('GET', '/api_remote/controle_loja.php') || [];
    renderControleLoja();
  } catch (error) {
    tbody.innerHTML = `<tr><td colspan="7">${esc(error.message)}</td></tr>`;
  }
}

function renderControleLoja() {
  const tbody = document.getElementById('tbody-controle-loja');
  if (!lojas.length) {
    tbody.innerHTML = '<tr><td colspan="7">Nenhuma loja licenciada.</td></tr>';
    return;
  }
  tbody.innerHTML = lojas.map(loja => {
    const url = `https://www.bbdati.com.br/${encodeURIComponent(loja.slug)}/`;
    const installUrl = `${url}instalar/`;
    const status = loja.situacao;
    const badge = status === 'ativa' ? 'badge-green' : status === 'vencida' ? 'badge-red' : 'badge-gray';
    return `<tr>
      <td><strong>${esc(loja.empresa || loja.cliente_nome)}</strong><br><small>${esc(loja.cliente_nome)} · ${esc(loja.email)}</small></td>
      <td>${status === 'ativa' ? `<a href="${url}" target="_blank" rel="noopener">${esc(url)}</a>` : esc(url)}</td>
      <td>${dataBr(loja.inicio)} a ${dataBr(loja.vencimento)}<br><small>${esc(loja.periodicidade)}</small></td>
      <td>${brl(loja.valor_mensal)}</td>
      <td><span class="badge ${badge}">${esc(status)}</span></td>
      <td>${loja.activated_at ? `Ativada em ${dataBr(loja.activated_at)}` : '<span class="badge badge-blue">Aguardando cliente</span>'}</td>
      <td><button class="btn-edit" onclick="abrirFormularioLoja(${Number(loja.id)})">✏️ Editar</button> ${status === 'ativa' && loja.activated_at ? `<a class="btn-edit" href="${installUrl}" target="_blank" rel="noopener" title="Instalar o atalho desta loja no celular">📱 AppCelular</a>` : ''} ${!loja.activated_at ? `<button class="btn-edit" onclick="novoCodigoLoja(${Number(loja.id)})">Novo código</button>` : ''}</td>
    </tr>`;
  }).join('');
}

function sugerirSlugLoja() {
  if (document.getElementById('loja-id').value) return;
  const selected = clientes.find(x => String(x.id) === document.getElementById('loja-cliente').value);
  if (!selected) return;
  const source = selected.empresa || selected.nome;
  document.getElementById('loja-slug').value = String(source).normalize('NFD').replace(/[\u0300-\u036f]/g, '')
    .toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 40);
  atualizarUrlLoja();
}

function atualizarUrlLoja() {
  const slug = document.getElementById('loja-slug').value;
  document.getElementById('loja-url-previa').textContent = `https://www.bbdati.com.br/${slug || 'nome-da-empresa'}/`;
}

function sugerirVencimentoLoja() {
  const start = document.getElementById('loja-inicio').value;
  if (!start || document.getElementById('loja-id').value) return;
  const [year, month, day] = start.split('-').map(Number);
  const months = document.getElementById('loja-periodicidade').value === 'anual' ? 12 : 1;
  const maxDay = new Date(year, month - 1 + months + 1, 0).getDate();
  const end = new Date(year, month - 1 + months, Math.min(day, maxDay));
  end.setDate(end.getDate() - 1);
  document.getElementById('loja-vencimento').value = [end.getFullYear(), String(end.getMonth() + 1).padStart(2, '0'), String(end.getDate()).padStart(2, '0')].join('-');
}

function abrirFormularioLoja(id = null) {
  const item = id ? lojas.find(x => Number(x.id) === Number(id)) : null;
  const form = document.getElementById('loja-form');
  form.reset();
  document.getElementById('loja-id').value = item?.id || '';
  document.getElementById('loja-form-title').textContent = item ? 'Editar licença da loja' : 'Nova venda / licença';
  const select = document.getElementById('loja-cliente');
  select.innerHTML = '<option value="">Selecione o cliente</option>';
  clientes.filter(x => x.ativo || Number(x.id) === Number(item?.cliente_id)).forEach(cliente => {
    const option = document.createElement('option');
    option.value = cliente.id;
    option.textContent = `${cliente.empresa || cliente.nome} — ${cliente.email}`;
    select.appendChild(option);
  });
  select.value = item?.cliente_id || '';
  select.disabled = !!item;
  document.getElementById('loja-slug').value = item?.slug || '';
  document.getElementById('loja-slug').readOnly = !!item;
  document.getElementById('loja-inicio').value = item?.inicio?.slice(0, 10) || hojeLocal();
  document.getElementById('loja-periodicidade').value = item?.periodicidade || 'mensal';
  document.getElementById('loja-vencimento').value = item?.vencimento?.slice(0, 10) || '';
  document.getElementById('loja-valor').value = item?.valor_mensal || '0';
  document.getElementById('loja-status').value = item?.status || 'ativa';
  if (!item) sugerirVencimentoLoja();
  atualizarUrlLoja();
  document.getElementById('loja-form-card').hidden = false;
  document.getElementById('loja-form-card').scrollIntoView({behavior: 'smooth', block: 'start'});
}

async function salvarControleLoja(event) {
  event.preventDefault();
  const id = document.getElementById('loja-id').value;
  const button = document.getElementById('loja-save');
  const value = name => document.getElementById('loja-' + name).value.trim();
  const body = {
    inicio: value('inicio'), vencimento: value('vencimento'), periodicidade: value('periodicidade'),
    valor_mensal: Number(value('valor')), status: value('status'),
  };
  if (!id) { body.cliente_id = Number(value('cliente')); body.slug = value('slug'); }
  button.disabled = true;
  try {
    const result = await api(id ? 'PUT' : 'POST', '/api_remote/controle_loja.php' + (id ? '?id=' + encodeURIComponent(id) : ''), body);
    document.getElementById('loja-form-card').hidden = true;
    if (result.activation_code) mostrarCodigoLoja(result.activation_code);
    showToast('Licença da loja salva.');
    await carregarControleLoja();
  } catch (error) { showToast(error.message, 'error'); }
  finally { button.disabled = false; }
}

function mostrarCodigoLoja(code) {
  document.getElementById('loja-codigo').textContent = code;
  document.getElementById('loja-ativacao').hidden = false;
  document.getElementById('loja-ativacao').scrollIntoView({behavior: 'smooth', block: 'start'});
}

async function copiarCodigoLoja() {
  try { await navigator.clipboard.writeText(document.getElementById('loja-codigo').textContent); showToast('Código copiado.'); }
  catch { showToast('Selecione e copie o código exibido.', 'error'); }
}

async function novoCodigoLoja(id) {
  if (!confirm('Gerar outro código? O anterior deixará de funcionar.')) return;
  try {
    const result = await api('POST', '/api_remote/controle_loja.php?action=new-code&id=' + encodeURIComponent(id));
    mostrarCodigoLoja(result.activation_code);
    showToast('Novo código gerado.');
  } catch (error) { showToast(error.message, 'error'); }
}

document.getElementById('loja-cliente').addEventListener('change', sugerirSlugLoja);
document.getElementById('loja-slug').addEventListener('input', atualizarUrlLoja);
document.getElementById('loja-inicio').addEventListener('change', sugerirVencimentoLoja);
document.getElementById('loja-periodicidade').addEventListener('change', sugerirVencimentoLoja);
