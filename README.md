# ModaFiscal ERP

Aplicação local de vendas e **simulação fiscal** para vestuário. Os XMLs, PDFs, chaves e QR Codes produzidos pelo sistema são prévias; o projeto não assina, transmite nem obtém autorização da SEFAZ. A API bloqueia emissões no ambiente de produção e não aceita o estado de documento autorizado.

## Executar

Instale as dependências de `requirements.txt` e execute `./run.ps1`. O servidor escuta em `127.0.0.1:8010` por padrão.

Na primeira inicialização, a senha do usuário `master` é gerada e exibida no terminal. Também é possível defini-la antes de iniciar o servidor com a variável de ambiente `MODAFISCAL_MASTER_PASSWORD` (mínimo de 12 caracteres). Uma instalação antiga com a senha pública `Master@0102` tem essa senha substituída na próxima inicialização e suas sessões são encerradas. A senha é exibida no terminal somente quando gerada automaticamente; guarde-a em um gerenciador de senhas.

Se não tiver acesso à senha gerada, execute `python -m app.reset_master` no computador do servidor. O comando gera outra senha, mostra-a no terminal e encerra as sessões antigas. Para escolher a senha, defina `MODAFISCAL_MASTER_PASSWORD` antes de executar o comando.

O cadastro do usuário `master` é exclusivo do administrador e desenvolvedor do sistema. Outros usuários, mesmo com acesso ao módulo Controle, não visualizam nem alteram esse cadastro e não podem criar outra conta com perfil master.

O banco SQLite fica em `data/lojafiscal.db`, ou no caminho definido por `LOJA_DB_PATH`. Faça backup desse arquivo antes de atualizar uma instalação com dados reais. O sistema inclui dados de demonstração quando inicia com um banco vazio.

## Testes

```powershell
python -m unittest discover -s tests -v
```

O teste de certificado gera um arquivo PFX de teste. A aplicação valida certificados com a biblioteca `cryptography`, inclusive em Linux.

## Demonstração online

### GitHub Pages (somente demonstração no navegador)

Acesse [Loja Online — teste no navegador](https://beyborges.github.io/BBDATI_Loja_Online/) e use `master` / `Demo@2026`. Esta versão usa dados de exemplo. Cada visitante tem seu próprio banco de demonstração no armazenamento do navegador; alterações feitas em um computador não aparecem em outro. A autenticação da demonstração é local e não protege dados compartilhados. Não informe dados reais nem carregue certificados digitais.

Após confirmar uma venda, abre-se a tela de envio do cupom. O PDF da demonstração é uma prévia sem valor fiscal. Em celulares compatíveis, o botão de compartilhar entrega o arquivo ao menu de compartilhamento do aparelho; escolha o WhatsApp, o contato e confirme o envio. No computador, o PDF é baixado e a conversa do WhatsApp é aberta com a mensagem pronta; anexe o arquivo manualmente.

Para reconstruir os arquivos publicados em `docs/` após alterar a interface, execute `python scripts/build_pages_demo.py` e envie as alterações ao GitHub. O site usa a pasta `docs/` da branch `main` como origem do GitHub Pages.

### Servidor de teste com backend

O arquivo `render.yaml` configura um serviço web de teste no Render. Ao criar o Blueprint, informe `MODAFISCAL_MASTER_PASSWORD` com uma senha de pelo menos 12 caracteres. O banco de dados fica em `/tmp` e é **temporário**: vendas, usuários e configurações de teste desaparecem quando o serviço reinicia ou é implantado novamente. Não use essa implantação para dados reais nem para emissão fiscal.

[Implantar este repositório no Render](https://render.com/deploy?repo=https://github.com/beyborges/BBDATI_Loja_Online)

Após entrar no Render, revise o serviço, defina `MODAFISCAL_MASTER_PASSWORD` e conclua **Deploy Blueprint**. O Render mostrará a URL pública com final `.onrender.com` quando o serviço estiver pronto.
