# Download do RustDesk no site BBDATI

`site/index.html`, `site/script.js` e `site/style.css` são as versões publicadas na raiz do site BBDATI. `rustdesk_download.php` fica em `api_remote/`.

O endpoint lê `/etc/bbdati-rustdesk-download.json`, fora do diretório público, com acesso apenas a `root:daemon` (modo `0640`):

```json
{
  "password_hash": "<hash gerado por password_hash()>",
  "file": "/opt/bbdati/downloads/rustdesk-<versao>-x86_64.exe",
  "sha256": "<sha256 publicado no release oficial>",
  "filename": "RustDesk-<versao>-Windows.exe"
}
```

Guarde o executável fora do DocumentRoot. Use o instalador Windows x86-64 da [página oficial de releases](https://github.com/rustdesk/rustdesk/releases) e compare o SHA-256 antes de servir. Ao atualizar a versão, troque o arquivo, o hash e o nome no JSON. Não renomeie o executável com parâmetros `host`/`key`: isso configuraria um servidor RustDesk personalizado.

A senha libera somente um link de download válido por dois minutos e uso único. O endpoint limita tentativas por IP. O ID e a autenticação da sessão remota continuam a cargo do RustDesk.
