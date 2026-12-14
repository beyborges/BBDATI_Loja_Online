# ModaFiscal ERP

Aplicação de vendas e emissão fiscal para vestuário. As vendas começam como prévias; no Windows e no Linux, com certificado A1 e dados fiscais configurados, o servidor assina o XML e pode transmiti-lo à SEFAZ. A NFC-e de homologação de SP foi validada com retorno cStat 100 nas duas plataformas. A emissão em produção permanece bloqueada. A demonstração do GitHub Pages continua sendo apenas uma simulação no navegador.

## Executar

Instale as dependências de `requirements.txt` e execute `./run.ps1`. O servidor escuta em `127.0.0.1:8010` por padrão.

Na primeira inicialização, defina a senha do usuário `master` com a variável de ambiente `MODAFISCAL_MASTER_PASSWORD` (mínimo de 12 caracteres). Sem essa variável, o sistema gera uma senha aleatória e a mostra no terminal uma única vez. Um usuário `master` já cadastrado mantém sua senha ao reiniciar o servidor. Guarde-a em um gerenciador de senhas.

Se não tiver acesso à senha gerada, execute `python -m app.reset_master` no computador do servidor. O comando gera outra senha, mostra-a no terminal e encerra as sessões antigas. Para escolher a senha, defina `MODAFISCAL_MASTER_PASSWORD` antes de executar o comando.

O cadastro do usuário `master` é exclusivo do administrador e desenvolvedor do sistema. Outros usuários, mesmo com acesso ao módulo Controle, não visualizam nem alteram esse cadastro e não podem criar outra conta com perfil master.

O banco SQLite fica em `data/lojafiscal.db`, ou no caminho definido por `LOJA_DB_PATH`. Faça backup desse arquivo antes de atualizar uma instalação com dados reais. O sistema inclui dados de demonstração quando inicia com um banco vazio.

## Testes

```powershell
python -m unittest discover -s tests -v
```

O teste de certificado gera um arquivo PFX de teste. A aplicação valida certificados com a biblioteca `cryptography`, inclusive em Linux.

Para validar uma transmissão, configure o emitente em ambiente **2 (homologação)**, instale o A1 em **Emitente & Regime** e execute **Testar Status SEFAZ**. O retorno `107` confirma o serviço disponível. Em seguida, transmita uma venda de teste e confira `cStat 100` e o protocolo. A senha do A1 é protegida por DPAPI no Windows; no Linux, por uma chave Fernet privada e persistente em `data/certs/password.key` (ou junto ao caminho definido por `LOJA_DB_PATH`). Faça backup do banco, do PFX e dessa chave juntos. A autorização de homologação não tem valor fiscal.

### Instalação de teste em servidor Linux

A instalação de teste está disponível em [BBDATI Loja Online](https://www.bbdati.com.br/Loja_Online/), com API Python isolada atrás do Apache e banco persistente fora do diretório público. Para outra instalação, use um usuário de serviço dedicado, `LOJA_DB_PATH` em diretório privado com backup e senha inicial forte em `MODAFISCAL_MASTER_PASSWORD`. Inicie o Uvicorn em `127.0.0.1` e faça o proxy HTTPS de `/Loja_Online/` para a porta interna, removendo esse prefixo; `--root-path /Loja_Online` mantém os links da API corretos. Não exponha a porta do Uvicorn à internet.

Se o Linux não reconhecer a cadeia TLS da SEFAZ-SP, obtenha o certificado público da [AC Raiz ICP-Brasil v10 no repositório oficial do ITI](https://www.gov.br/iti/pt-br/assuntos/repositorio/repositorio-ac-raiz) e configure `MODAFISCAL_SEFAZ_CA_BUNDLE` com o caminho PEM no servidor. A aplicação adiciona essa raiz à validação TLS padrão; não desative a verificação. O PFX, sua senha, o CSC, o banco e a chave Fernet ficam somente no servidor privado e nunca devem ser adicionados ao GitHub.

### Lojas licenciadas por cliente

O painel BBDATI recebe a opção **Controle Loja** (arquivos em `integrations/bbdati`). O administrador escolhe um cliente existente, registra a licença e um endereço exclusivo `https://www.bbdati.com.br/<slug>/`. Um código de ativação de uso único é mostrado somente no cadastro ou quando regenerado antes da ativação. O cliente abre o endereço, informa o código e define a senha do usuário `master` da sua própria loja.

Cada slug usa um banco SQLite e uma pasta de certificado A1 privados em `LOJA_TENANT_ROOT/<slug>/`. A instância multiempresa consulta o monitor BBDATI em toda requisição, libera somente licenças ativas dentro do período e bloqueia o acesso quando vencidas ou suspensas. O ambiente fiscal de uma loja nova começa em homologação e com dados fiscais em branco; o cliente deve preenchê-los antes de emitir documentos.

No servidor, aplique `integrations/bbdati/controle_loja_schema.sql` ao banco BBDATI, instale os PHPs de `integrations/bbdati` no `api_remote/` do site e os arquivos `area-cliente/` no painel. O PHP de administração e o helper CLI leem credenciais MySQL de arquivos privados separados (`/etc/bbdati-loja-admin-db.json`, grupo do Apache, e `/etc/bbdati-loja-runtime-db.json`, grupo `modafiscal`, ambos modo `0640`). Inicie a unidade `modafiscal-tenants.service`, configure nela `MODAFISCAL_SEFAZ_CA_BUNDLE` com o caminho da cadeia pública ICP-Brasil e adicione a regra HTTPS de `tenant-proxy.conf` ao VirtualHost depois das rotas específicas existentes. A instância antiga em `/Loja_Online/` permanece separada. Faça backup dos bancos, PFXs e chaves de cada cliente junto com o banco do monitor.

## Demonstração online

### GitHub Pages (somente demonstração no navegador)

Acesse [Loja Online — teste no navegador](https://beyborges.github.io/BBDATI_Loja_Online/) e use `master` / `Demo@2026`. Esta versão usa dados de exemplo. Cada visitante tem seu próprio banco de demonstração no armazenamento do navegador; alterações feitas em um computador não aparecem em outro. A autenticação da demonstração é local e não protege dados compartilhados. Não informe dados reais nem carregue certificados digitais.

O GitHub Pages publica arquivos estáticos e não executa a API de assinatura e transmissão. Nunca adicione o arquivo A1, sua senha, o CSC real ou `data/lojafiscal.db` ao repositório. Para testar a SEFAZ pela internet, é necessário um servidor privado com armazenamento persistente e configuração de segredos; o exemplo de Render abaixo é temporário e não atende a esse uso.

Após confirmar uma venda, abre-se a tela de envio do cupom. O PDF da demonstração é uma prévia sem valor fiscal. Em celulares compatíveis, o botão de compartilhar entrega o arquivo ao menu de compartilhamento do aparelho; escolha o WhatsApp, o contato e confirme o envio. No computador, o PDF é baixado e a conversa do WhatsApp é aberta com a mensagem pronta; anexe o arquivo manualmente.

Para reconstruir os arquivos publicados em `docs/` após alterar a interface, execute `python scripts/build_pages_demo.py` e envie as alterações ao GitHub. O site usa a pasta `docs/` da branch `main` como origem do GitHub Pages.

### Servidor de teste com backend

O arquivo `render.yaml` configura um serviço web de teste no Render. Ao criar o Blueprint, informe `MODAFISCAL_MASTER_PASSWORD` com uma senha de pelo menos 12 caracteres. O banco de dados fica em `/tmp` e é **temporário**: vendas, usuários e configurações de teste desaparecem quando o serviço reinicia ou é implantado novamente. Não use essa implantação para dados reais nem para emissão fiscal.

[Implantar este repositório no Render](https://render.com/deploy?repo=https://github.com/beyborges/BBDATI_Loja_Online)

Após entrar no Render, revise o serviço, defina `MODAFISCAL_MASTER_PASSWORD` e conclua **Deploy Blueprint**. O Render mostrará a URL pública com final `.onrender.com` quando o serviço estiver pronto.
