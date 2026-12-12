// ============================================================
// BBDATI - Scripts do site
// ============================================================

// Menu mobile
function toggleMenu() {
  const menu = document.getElementById('mobileMenu');
  menu.classList.toggle('open');
}

async function baixarAcessoRemoto(event) {
  event.preventDefault();
  const input = document.getElementById('remote-password');
  const button = document.getElementById('remote-submit');
  const status = document.getElementById('remote-status');
  status.className = 'remote-status';
  status.textContent = '';
  button.disabled = true;
  button.textContent = 'Preparando download...';
  try {
    const response = await fetch('/api_remote/rustdesk_download.php?action=authorize', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ password: input.value })
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok || !data.downloadUrl) throw new Error(data.mensagem || 'Não foi possível liberar o download.');
    status.className = 'remote-status success';
    status.textContent = 'Download iniciado. Abra o RustDesk e informe ao técnico o ID mostrado no aplicativo.';
    input.value = '';
    const link = document.createElement('a');
    link.href = data.downloadUrl;
    link.download = 'RustDesk-Windows.exe';
    document.body.appendChild(link);
    link.click();
    link.remove();
  } catch (error) {
    status.className = 'remote-status error';
    status.textContent = error.message;
  } finally {
    button.disabled = false;
    button.textContent = 'Baixar RustDesk';
  }
}

// Fechar menu ao clicar fora
document.addEventListener('click', function (e) {
  const menu = document.getElementById('mobileMenu');
  const toggle = document.querySelector('.menu-toggle');
  if (!menu.contains(e.target) && !toggle.contains(e.target)) {
    menu.classList.remove('open');
  }
});

// Formulário de contato
async function enviarContato(e) {
  e.preventDefault();

  const status = document.getElementById('form-status');
  const btn = e.target.querySelector('button[type="submit"]');

  const dados = {
    nome:      document.getElementById('nome').value.trim(),
    email:     document.getElementById('email').value.trim(),
    telefone:  document.getElementById('telefone').value.trim(),
    mensagem:  document.getElementById('mensagem').value.trim(),
  };

  btn.disabled = true;
  btn.textContent = 'Enviando...';
  status.textContent = '';

  try {
    const resp = await fetch('/api/contato', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(dados),
    });

    if (resp.ok) {
      status.textContent = '✅ Mensagem enviada! Entraremos em contato em breve.';
      e.target.reset();
    } else {
      throw new Error('Erro no servidor');
    }
  } catch {
    // Fallback: abre WhatsApp com os dados
    const msg = encodeURIComponent(
      `Olá! Meu nome é ${dados.nome}.\n${dados.mensagem}\nContato: ${dados.email} / ${dados.telefone}`
    );
    window.open(`https://wa.me/5542999543974?text=${msg}`, '_blank');
    status.textContent = '💬 Redirecionando para o WhatsApp...';
  } finally {
    btn.disabled = false;
    btn.textContent = 'Enviar Mensagem';
  }
}

// Animação de entrada nos cards (Intersection Observer)
const observer = new IntersectionObserver(
  (entries) => {
    entries.forEach((entry) => {
      if (entry.isIntersecting) {
        entry.target.style.opacity = '1';
        entry.target.style.transform = 'translateY(0)';
      }
    });
  },
  { threshold: 0.1 }
);

document.querySelectorAll('.card, .diferencial').forEach((el) => {
  el.style.opacity = '0';
  el.style.transform = 'translateY(20px)';
  el.style.transition = 'opacity 0.5s ease, transform 0.5s ease';
  observer.observe(el);
});
