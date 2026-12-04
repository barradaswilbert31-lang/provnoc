# ProvNOC

[![Testes](https://github.com/barradaswilbert31-lang/provnoc/actions/workflows/testes.yml/badge.svg)](https://github.com/barradaswilbert31-lang/provnoc/actions/workflows/testes.yml)

Plataforma web de monitoramento, topologia e chamados para provedores de internet.

## Links
- Protótipo no Figma: https://www.figma.com/design/bdWdVrkdfeRlxgaIA9QNUj/Plataforma-NOC-para-Provedores---Prot%C3%B3tipo?node-id=0-1&t=hPGgmwlHQbTNNEcP-1
- Documento técnico (v5.6): [PDF](docs/ProvNOC-Documento-Tecnico-Completo.pdf) · [Word](docs/ProvNOC-Documento-Tecnico-Completo.docx)
- Plano do piloto num provedor real: [docs/piloto/plano-do-piloto.md](docs/piloto/plano-do-piloto.md)
- Relatório do piloto de laboratório (P1 a P6, 24 h simuladas): [PDF](docs/piloto/relatorio-piloto-laboratorio.pdf) · [texto](docs/piloto/relatorio-piloto-laboratorio.md)
- Monitoramento de clientes, cadastro e atendimento (plano v2 e o que foi feito): [PDF](docs/plano-clientes/plano-de-evolucao.pdf) · [texto](docs/plano-clientes/plano-de-evolucao.md)
- Tutorial em vídeo (10 capítulos, 50 min) e guias: [docs/tutorial/README.md](docs/tutorial/README.md) (os vídeos ficam fora do git)

## Equipe
Wilbert Barradas, Ruberty Carlos, Daniel Mendes, Ana Keliny, João Freire, Luiz Matheus

Disciplina: Experiência aplicada em infraestrutura e segurança
Professor: Rafael De Souza Alfaia
## Coletor remoto (laboratório)

O agente roda dentro da rede do provedor, mede por ICMP e SNMP e envia os lotes à plataforma por HTTPS (conexão de saída; a plataforma nunca entra na rede do provedor).

1. Gere um certificado de laboratório (Git Bash), dentro de `backend/`:
   `openssl req -x509 -newkey rsa:2048 -nodes -days 30 -keyout key.pem -out cert.pem -subj "//CN=localhost" -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"`
2. Suba a API com HTTPS: `uvicorn app.main:app --port 8443 --ssl-keyfile key.pem --ssl-certfile cert.pem`
3. Como gestor, registre o coletor na tela **Coleta e coletores** (ou em `POST /collectors/register` com `{"nome": "coletor-01"}`). O token aparece uma única vez, junto com as linhas prontas do `agente.env`.
4. Copie `agente.env.example` para `agente.env`, cole o token e rode: `python -m app.agente --env agente.env`

**ONUs pelo coletor:** as OLTs com adaptador SNMP vêm na configuração do coletor, com os números de série das ONUs cadastradas.
- O agente lê cada OLT dentro da rede do provedor, com a credencial SNMP dele, e manda as leituras no mesmo lote das medições.
- Uma OLT que ele não consegue ler deixa as ONUs dela cinza (sem leitura), sem abrir chamado.
- O simulador de OLT continua rodando na plataforma.

O agente não usa o banco nem o `.env` da plataforma e recusa `http://` fora do localhost. Lotes com mais de 120 s de diferença no relógio são recusados. A tela **Coleta e coletores** (NOC e gestor) mostra o agendador e a situação de cada coletor, e o dashboard avisa quando um coletor fica sem sinal. `GET /collectors` mostra cada coletor como `ok`, `sem_sinal` (3 min sem lote), `nunca_enviou` ou `revogado`; `POST /collectors/{id}/revogar` derruba o token na hora.

## SNMPv3

O coletor (local ou remoto) fala SNMPv3 em dois níveis. Nos dois, a senha nunca trafega.
- **authNoPriv:** cada mensagem é assinada com HMAC-SHA ou HMAC-SHA-256 (RFC 3414 e RFC 7860).
- **authPriv:** além da assinatura, o conteúdo vai cifrado com AES-128 em modo CFB (RFC 3826), e quem captura o tráfego não lê nem o OID pedido nem o valor devolvido. O AES vem da biblioteca `cryptography`, que é binária. Por isso ela só é exigida onde a criptografia é usada: o agente coletor em Linux e a imagem de `deploy/`. O resto do SNMP continua em Python puro, e o agente simulado faz só authNoPriv.

No `.env` (ou no `agente.env`):
- **authNoPriv:** `SNMP_VERSION=3`, `SNMP_USER`, `SNMP_AUTH_PROTOCOL` (`SHA` ou `SHA-256`) e `SNMP_AUTH_PASSWORD` (12 caracteres ou mais).
- **authPriv:** acrescente `SNMP_PRIV_PASSWORD` (12 ou mais) e `SNMP_PRIV_PROTOCOL=AES`, e rode `pip install cryptography` no computador do agente. Sem a biblioteca, o agente não sobe e explica o motivo.
- **No equipamento:** crie um usuário somente leitura com o nível `priv` (ou `auth`) e restrinja o acesso ao IP do coletor. No MikroTik, por exemplo, use authentication SHA256 e encryption AES.
- **Senha de privacidade errada:** o equipamento não avisa, só não responde. A mensagem de erro do ProvNOC lembra disso.

Para testar contra o net-snmp de verdade, suba um `snmpd` em contêiner. Ele tem os usuários de teste `provnoc256`/SHA-256 e `provnocsha`/SHA; os testes de `tests/test_snmpv3.py` que dependem dele são pulados se ele não estiver no ar:

```
docker run -d --name provnoc-snmpd -p 127.0.0.1:1161:161/udp alpine:3.20 sh -c 'apk add --no-cache net-snmp net-snmp-tools >/dev/null && mkdir -p /var/lib/net-snmp && { echo agentAddress udp:161; echo sysName OLT-DOCKER; echo createUser provnoc256 SHA-256 senha-de-teste-256; echo createUser provnocsha SHA senha-de-teste-sha1; echo rouser provnoc256 auth; echo rouser provnocsha auth; } > /etc/snmp/snmpd.conf && exec snmpd -f -Lo -C -c /etc/snmp/snmpd.conf'
```

Os testes cifrados (`tests/test_snmpv3_priv.py`) precisam da `cryptography` e, no Windows de desenvolvimento, são pulados. Para rodá-los, inclusive contra o net-snmp com um usuário `provnocpriv` (SHA-256 + AES), use um contêiner Linux na mesma rede do `snmpd`:

```
docker run -d --name provnoc-snmpd-priv alpine:3.20 sh -c 'apk add --no-cache net-snmp net-snmp-tools >/dev/null && mkdir -p /var/lib/net-snmp && { echo agentAddress udp:1161; echo sysName OLT-DOCKER; echo createUser provnoc256 SHA-256 senha-de-teste-256; echo createUser provnocsha SHA senha-de-teste-sha1; echo createUser provnocpriv SHA-256 senha-de-teste-256 AES senha-do-aes-teste; echo rouser provnoc256 auth; echo rouser provnocsha auth; echo rouser provnocpriv priv; } > /etc/snmp/snmpd.conf && exec snmpd -f -Lo -C -c /etc/snmp/snmpd.conf'
docker run --rm --network container:provnoc-snmpd-priv -v "$PWD/backend:/app:ro" -v "$PWD/deploy/requirements.txt:/req.txt:ro" -e PYTHONDONTWRITEBYTECODE=1 -e DATABASE_URL=postgresql+pg8000://x:y@127.0.0.1:1/x -e JWT_SECRET=uma-chave-qualquer-com-mais-de-32-caracteres -e PROVNOC_SNMPD_PRIV=127.0.0.1:1161 python:3.14-slim sh -c "pip install -q -r /req.txt pytest && cd /app && python -m pytest -q --noconftest -p no:cacheprovider tests/test_snmpv3_priv.py tests/test_snmpv3.py tests/test_snmp.py"
```

## Importação pelo Zabbix

A tela "Importar topologia" ganha o botão **Buscar do Zabbix** quando `ZABBIX_URL` e `ZABBIX_TOKEN` estão no `.env`. O ProvNOC só lê (`host.get`); a importação segue o mesmo caminho do CSV: análise antes de gravar, tudo ou nada, auditoria e desfazer.

O Zabbix não guarda a hierarquia da rede, então ela vem de tags em cada host:

| Tag | Valor |
|---|---|
| `provnoc:tipo` | `router`, `pop`, `olt`, `cto`, `switch` ou `radio` (obrigatória) |
| `provnoc:pai` | nome técnico (host) do pai; vazio = raiz |
| `provnoc:clientes` | número de clientes (só nas folhas) |

O IP vem da interface principal do host (SNMP de preferência). Tag ausente não apaga dado: para um equipamento que já existe, vale o pai, o IP e os clientes atuais. Ficam de fora, com o motivo na tela, hosts sem `provnoc:tipo`, hosts novos sem `provnoc:pai` e hosts desativados.

No Zabbix, crie um token de API (Usuários → Tokens de API) para um usuário com permissão só de leitura nos grupos que interessam. `ZABBIX_GROUP` limita a leitura a um grupo; `ZABBIX_CA_FILE` aceita um certificado próprio. `http://` só é aceito para localhost.

## Descoberta de topologia por LLDP

Os equipamentos contam pelo LLDP quem está ligado em cada porta (LLDP-MIB, lida por SNMP com walk). A plataforma junta o que todos contaram e, a partir da **raiz** (o roteador de borda), sugere o pai de cada equipamento: o vizinho mais perto da raiz. A sugestão passa pela mesma análise da importação, com prévia, tudo ou nada, auditoria e desfazer.

- **Leitura:**
  - o agente coletor lê os vizinhos no primeiro ciclo e depois a cada `PROVNOC_LLDP_HORAS` (6, padrão; 0 desliga);
  - na hora: `python -m app.agente --env agente.env --lldp`;
  - na plataforma, com o SNMP do `.env`: `python -m app.cli lldp` (mostra também a sugestão).
- **Tela:** em **Importar topologia**, o botão **Sugerir pelo LLDP** traz o CSV sugerido e a análise. Se houver mais de uma raiz possível, informe-a no campo ao lado.
- **Confiança das ligações:** "alta" quando os dois lados se enxergam e "média" quando só um lado contou.
- **Caminhos redundantes:** um anel ou dois uplinks aparecem para conferência, com o pai escolhido.
- **Vizinhos sem cadastro:** aparecem na lista, mas não são criados (o tipo não vem no LLDP); cadastre-os por CSV.
- **Reconhecimento:** o vizinho é reconhecido pelo nome (lldpRemSysName) ou pelo endereço de gerência.
- **CTOs e passivos:** não falam LLDP e mantêm o pai que já têm.
- **Laboratório:** o agente simulado (`python -m app.snmpsim`) responde à LLDP-MIB com os vizinhos da rede do `seed.py`. Depois de `python -m app.cli lab preparar`, rode `python -m app.cli lldp`.

## Equipamento sem pai (órfão)

Entre os equipamentos sem pai cadastrado, a **raiz** da rede é o que tem mais equipamentos abaixo; se houver empate, vale o roteador. Os outros sem pai são **órfãos**: provavelmente faltou cadastrar o pai, e uma queda neles abriria chamado como se fossem a raiz. Uma CTO sem pai é sempre órfã, porque é passiva.

- **Revisão:** o dashboard (NOC e gestor) lista os órfãos com o link para corrigir, e a topologia marca "sem pai (órfão)".
- **Na importação:** a prévia avisa, antes de gravar, quando uma linha sem pai vai virar órfã. É um aviso, não um erro.
- **No chamado:** a queda de um órfão abre chamado normalmente, porque não dá para saber o impacto real. A linha do tempo, a mensagem do aviso e a tela do chamado dizem que o equipamento não tem pai e que o impacto pode estar errado.

## Caminho redundante (pai reserva)

Num anel de fibra ou com dois uplinks, um equipamento tem um **pai reserva**: o segundo caminho até a raiz.

- **Correlação:** o equipamento só é dado como "suprimido" (efeito da queda de cima) quando o pai **e** o pai reserva estão fora. Se ele cai com o reserva no ar, ele mesmo é a causa raiz.
- **Impacto:** o chamado conta só os clientes do que caiu de fato. Quem segue no ar pelo outro caminho não entra, e nada é contado duas vezes.
- **Simulação:** derrubar um POP só derruba quem fica sem caminho nenhum. As falhas já injetadas contam.
- **Cadastro:** coluna opcional `pai_reserva` no CSV (vazia limpa o campo). Ela é validada: precisa existir, ser diferente do pai, não pode ficar abaixo do próprio equipamento e a raiz não tem reserva. A sugestão por **LLDP** preenche o reserva quando acha um anel.
- **Tela:** "reserva: POP-B" na topologia e "Pai reserva" no equipamento.

## Interface caída com o equipamento no ar

Quando o equipamento tem uma interface monitorada (`snmp_if_index`, lida por SNMP) e ela sai de "up" com o equipamento respondendo, os clientes atrás dela ficam sem serviço mesmo com o ping funcionando. O ProvNOC trata isso como falha, com a mesma histerese das quedas.

- **Confirmação:** 3 leituras seguidas fora de "up" declaram a interface caída, e 2 leituras em "up" a dão como de volta. Sem leitura SNMP, nada muda.
- **Chamado do tipo "interface":** tem a prioridade pelos clientes do ramo, um alerta `interface_caida` e o aviso por Telegram ou e-mail.
- **Equipamento que cai inteiro:** o mesmo chamado vira queda. Se o equipamento volta e a interface continua caída, o chamado volta a ser de interface.
- **Correlação e manutenção:** a queda de um equipamento acima absorve o chamado de interface. Valem também a janela de manutenção e o tratamento de oscilação.
- **Laboratório:** `python -m app.cli lab interface-cair OLT-02` com o agente simulado no ar e `python -m app.cli coletar -n 3`. Para voltar, `lab interface-subir OLT-02`.

## Manutenção programada

Na tela **Manutenções**, o NOC ou o gestor agenda uma janela: equipamento, início (vazio é agora), duração e motivo. Durante a janela, **o equipamento e tudo abaixo dele não abrem chamado nem mandam aviso**. A coleta continua e registra o estado, as medições e os alertas. Na topologia e no equipamento aparece "em manutenção".

- **Fim da janela:** se a falha continuar quando a janela acabar, o chamado abre no ciclo seguinte, como qualquer queda.
- **Chamado já aberto:** um chamado aberto antes da janela segue normalmente.
- **Encerrar ou cancelar:** "Encerrar agora" termina uma janela em andamento, e "Cancelar" desfaz uma agendada. As duas ações vão para a auditoria.
- **Limites:** até 72 horas por janela, agendada com até 90 dias de antecedência. O técnico vê a lista, mas não agenda.
- **API:** `GET /manutencoes`, `POST /manutencoes` e `POST /manutencoes/{id}/encerrar`.

## Equipamento oscilando

Quando a mesma causa raiz volta a cair até **30 minutos** depois de o chamado ir para "Resolvido" (e antes de o técnico fechá-lo), o **mesmo chamado é reaberto**, em vez de abrir outro. A linha do tempo registra cada reabertura e quanto tempo o equipamento ficou no ar.

- **Avisos:** a 1ª e a 2ª reabertura avisam ("chamado reaberto"). Na **3ª**, o chamado vira **oscilando**, com um único aviso. Daí em diante, as idas e vindas desse chamado não mandam mais mensagens; ele continua no painel, com o chip "Oscilando".
- **Novo chamado:** um chamado já fechado pelo técnico, ou resolvido há mais de 30 minutos, dá lugar a um chamado novo.
- **Métricas:** os alertas de todas as quedas ficam no mesmo chamado. Cinco quedas da OLT-02 dão 25 alertas e 1 chamado.

## Roteador do cliente (TR-069 / GenieACS)

A ficha do cliente mostra o roteador como a gerência TR-069 vê, e o NOC pode reiniciá-lo à distância. O painel mostra:
- se ele fala com o ACS e quando foi o último contato;
- há quanto tempo está ligado;
- o Wi-Fi ligado ou desligado em cada banda;
- quantos aparelhos estão conectados.

A sugestão de atendimento usa isso: com a conexão óptica verde e o Wi-Fi desligado, ela sugere religar à distância antes de uma visita.

**LGPD:** o ProvNOC não guarda o nome da rede, a senha, MACs nem nomes de aparelhos, só quantos estão conectados.

**Como configurar:**
- Gerência por provedor: "simulado" (demonstração) ou "GenieACS". O gestor escolhe em *Clientes → Limites de sinal, OLTs e roteadores*.
- O endereço do GenieACS fica no `.env` da plataforma ou no `agente.env` do coletor remoto (`ACS_URL`, `ACS_USUARIO`, `ACS_SENHA`), nunca numa tela.
- Com o coletor, os roteadores são lidos a cada ciclo e os pedidos de reinício seguem no ciclo seguinte.

**Validação:** foi feita contra o GenieACS de verdade em Docker, com a leitura e o reinício. Veja [lab/genieacs/LEIA-ME.md](lab/genieacs/LEIA-ME.md), inclusive a provision que o GenieACS do provedor precisa ter.

## Topologia em diagrama e mapa da rede

**Topologia:** a árvore é desenhada da esquerda para a direita, com linhas ligando cada pai aos filhos.
- A cor mostra o estado; a causa raiz fica em destaque, e o pai reserva aparece tracejado.
- Arraste para mover e use os botões (ou Ctrl + roda) para o zoom.
- Recolha um ramo pelo botão na ponta do equipamento, ou todas as CTOs de uma vez.
- "Localizar" abre e destaca qualquer equipamento.

**Mapa da rede:** cada equipamento aparece no lugar dele na cidade, sobre o mapa do OpenStreetMap, ligado ao pai e colorido pelo estado.
- O NOC ou o gestor posiciona um equipamento escolhendo o nome e clicando no mapa (`PUT /devices/{nome}/posicao`).
- A política de segurança da página libera só as imagens de `tile.openstreetmap.org`.
- Sem internet, o mapa fica sem fundo, mas os equipamentos continuam lá.
- A rede de demonstração já vem posicionada em Belém. Para repor as posições: `python -m app.cli ftth-demo --posicoes`.

## Clientes, ONUs e atendimento (rede de acesso FTTH)

Cada cliente tem um cadastro técnico **pseudonimizado** (código no ERP, plano, situação e a ONU, ligada numa CTO ou porta PON) e uma cor que resume a conexão:
- verde: online e com sinal bom;
- amarelo: sinal degradado ou quedas repetidas;
- vermelho: offline ou sinal fora da faixa;
- cinza: sem leitura.

As ONUs de cada OLT são lidas a cada ciclo pelo adaptador do fabricante (no laboratório, o simulador de OLT).

- **Correlação:** uma ONU caída sozinha não abre chamado. Uma CTO ou porta PON com metade ou mais das ONUs fora do ar abre **um** chamado de rede, com a causa provável: *dying gasp* em massa indica falta de energia; LOS em massa indica fibra ou splitter.
- **Atendimento:** a ficha do cliente sugere o encaminhamento (vincular à falha de rede, tentativa remota, orientar ou visita). O NOC decide, justificando se mudar. O técnico resolve pela fila de campo, e o sistema compara o sugerido com o encontrado.
- **Demonstração:** `python -m app.cli ftth-demo` cria o provedor "Demonstração FTTH" (2 OLTs, 8 portas PON, 16 CTOs, 240 clientes) com usuários `gestor.ftth`, `noc.ftth` e `tecnico.ftth`. As senhas aparecem uma vez. Esse provedor não envia avisos. Para recriar: `--recriar`; para apagar: `--apagar`.

O roteiro completo está no [plano](docs/plano-clientes/plano-de-evolucao.md).

## Clientes por CTO pelo relatório do ERP

O número de clientes de cada CTO vem do relatório que o ERP exporta: IXC Soft, MK-Auth, SGP ou uma planilha. Qualquer CSV com uma linha por cliente e a caixa (CTO) de cada um serve. Em **Importar topologia**, escolha o arquivo: o ProvNOC soma os clientes por CTO e monta um CSV só com `nome, tipo, pai, clientes`, que passa pela mesma análise, com prévia, tudo ou nada, auditoria e desfazer.

- **Colunas:** a da CTO (por exemplo "Caixa FTTH", "CTO" ou "Caixa") e a da situação ("Situação" ou "Status") são achadas sozinhas, sem diferenciar acento ou maiúscula. Também dá para escolhê-las na tela.
- **Situação:** só os clientes ativos contam ("Ativo", "Liberado", "S"...). Há a opção de contar todos.
- **Nomes de CTO:** "CTO 05", "cto-5" e "CTO_05" são a mesma caixa.
- **O que fica de fora:** CTOs do relatório que não existem no sistema são listadas e ficam de fora. Um nome que casa com dois equipamentos não é adivinhado. CTOs do sistema que não aparecem no relatório não mudam.
- **LGPD:** o relatório traz nomes, CPF e endereços, mas só as contagens são usadas. O arquivo é lido em memória e nada pessoal é gravado no banco, no histórico de importações ou na auditoria.
- **Arquivo:** até 5 MB e 200 mil linhas, com separador `;`, `,` ou tabulação. Arquivos salvos pelo Excel em ANSI (windows-1252) também são lidos.
- **Por que não pela API do ERP:** sem acesso a uma API real não dá para confirmar os campos de cada fornecedor. O relatório funciona com qualquer ERP hoje. O conector por API fica para quando um provedor liberar um acesso de teste.

## Notificações (Telegram e e-mail)

Avisos de **chamado aberto** e **resolvido**, **coletor sem sinal** e **de volta**, e **backup que falhou**. Cada aviso é gravado numa fila no banco, na mesma transação do evento, e o agendador envia a fila a cada ciclo: uma rede lenta não atrasa a coleta e nenhum aviso se perde se a API reiniciar ou a internet cair. Um canal que já entregou não recebe de novo na nova tentativa; depois de 5 tentativas o aviso fica como "falhou".

- **Telegram:** `TELEGRAM_BOT_TOKEN` (crie o bot com o @BotFather) e `TELEGRAM_CHAT_ID` (o chat id aparece em `https://api.telegram.org/bot<token>/getUpdates`).
- **E-mail:** `SMTP_HOST`, `SMTP_PORT` (587 com STARTTLS ou 465), `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` e `NOTIFY_EMAIL_TO` (vírgulas para vários).
- **Por provedor:** o bot e o servidor de e-mail são da plataforma; o destino é de cada provedor. O gestor informa o chat do Telegram e os e-mails da equipe em **Notificações → Destino dos avisos** (`PUT /notificacoes/destino`). `TELEGRAM_CHAT_ID` e `NOTIFY_EMAIL_TO` valem só para o provedor da plataforma, quando ele não tem destino próprio.
- **Links:** com `APP_URL`, cada aviso traz o link da tela (por exemplo, o chamado).
- **Tela Notificações** (NOC e gestor): canais, fila e histórico com o resultado de cada envio; o gestor tem **Enviar teste**. Pelo terminal: `python -m app.cli avisos` (envia a fila agora) e `avisos-teste`.
- Sem nenhum canal, os avisos ficam só no histórico. O token e a senha ficam no `.env` e nunca vão para o log, a tela ou o banco.

## Vários provedores (multi-tenant)

Uma instalação do ProvNOC atende vários provedores. Todos ficam no mesmo banco, separados pela coluna `provedor_id`, e cada rota filtra pelo provedor de quem está logado: equipamentos, chamados, alertas, medições, coletores, usuários, importações, avisos e auditoria. O banco garante que o pai de um equipamento e a causa raiz de um chamado sejam do mesmo provedor.

- **Provedor da plataforma:** quem hospeda o ProvNOC. A migração cria esse provedor ("Provedor principal") e põe nele tudo o que já existia. Só os usuários dele veem o **backup**, a **importação pelo Zabbix** do `.env`, o resultado detalhado do agendador e a lista de provedores (`GET /provedores`, gestor).
- **Cadastro (terminal):** `python -m app.cli provedor-criar fibra-norte --nome "Fibra Norte"` e depois `python -m app.cli criar-usuario ana --nome "Ana" --perfil gestor --provedor fibra-norte`. O gestor do provedor cria os outros usuários pela tela. `provedores` lista; `provedor-desativar` bloqueia o login, os coletores e a coleta de um provedor, e `provedor-ativar` reativa.
- **Nomes:** equipamentos e coletores têm nome único dentro do provedor (dois provedores podem ter uma `OLT-02`). O nome de usuário é único na plataforma, porque o login não pede o provedor.
- **Coletor remoto:** o token já identifica o provedor; o coletor só recebe e só atualiza os equipamentos do próprio provedor.
- **Simulação e laboratório:** pela tela, cada provedor simula a própria rede. Pelo terminal (`falha`, `queda`, `ciclo`, `coletar`, `restaurar`, `lab`, `snmp`), os comandos agem no provedor da plataforma; o agendador roda o ciclo de cada provedor ativo.
- **Limites:** o número do chamado (INC-0001) é único na plataforma, então um provedor vê saltos na numeração. Não há tela para criar provedores, só o terminal.

## Backup do banco

Backup lógico em Python puro, sem `pg_dump`: o pg8000 usa o `COPY` do PostgreSQL. Cada backup é um `.zip` com todas as tabelas no mesmo instante (transação `REPEATABLE READ`) e um manifesto com a versão do banco (Alembic), o número de linhas e o SHA-256 de cada tabela. O conteúdo inclui usuários e auditoria: guarde uma cópia fora do servidor, com acesso restrito.

- **Automático:** `BACKUP_ENABLED=true` (com `SCHEDULER_ENABLED=true`) faz um backup a cada `BACKUP_INTERVAL_HOURS` (24) e guarda os `BACKUP_KEEP` (7) mais recentes em `BACKUP_DIR` (padrão `backups/`, fora do git).
- **Teste de restauração:** com `BACKUP_TEST_RESTORE=true`, cada backup é restaurado num banco temporário, conferido tabela por tabela (SHA-256) e o banco é apagado. O usuário do banco precisa da permissão `CREATEDB`.
- **Tela Backup** (NOC e gestor): último backup e configuração; o gestor faz um backup na hora.
- **Terminal:** `python -m app.cli backup`, `backup-verificar ARQUIVO`, `backup-testar ARQUIVO` e `backup-restaurar ARQUIVO --destino URL`. A restauração só aceita um banco **novo e vazio**: cria o esquema da mesma versão pelas migrações e recoloca os dados. Não há restauração pela interface.

## Produção com HTTPS (Docker)

A pasta `deploy/` sobe a plataforma completa em três contêineres: **PostgreSQL**, **API** (com a interface) e **Caddy**, um proxy reverso com HTTPS automático. Só o Caddy publica portas (80 e 443); o banco e a API ficam na rede interna.

1. No servidor (Linux com Docker), aponte o DNS do domínio para ele e libere as portas 80 e 443.
2. `cp deploy/env.exemplo deploy/.env` e preencha `DOMINIO`, `POSTGRES_PASSWORD` e `JWT_SECRET`. Gere as senhas com `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
3. `docker compose -f deploy/docker-compose.yml up -d --build`. A API aplica as migrações sozinha, e o Caddy obtém e renova o certificado do Let's Encrypt.
4. Crie o primeiro gestor e dê o nome do seu provedor:
   - `docker compose -f deploy/docker-compose.yml exec api python -m app.cli criar-usuario admin --nome "Seu nome" --perfil gestor`
   - `docker compose -f deploy/docker-compose.yml exec api python -m app.cli provedor-renomear principal --nome "Seu Provedor"`

O que a implantação garante:
- **`AMBIENTE=producao`:** a API não sobe com `ENABLE_SIMULATION=true`, com `SCHEDULER_MODE=simulacao`, com a chave JWT de exemplo ou com `APP_URL` sem https. A mensagem diz o que corrigir.
- **Proxy:** atrás do Caddy, a API sabe que a conexão é HTTPS (cookie `Secure` e HSTS) e grava na auditoria o IP real do cliente. Um `X-Forwarded-For` forjado é descartado pelo Caddy.
- **Contêiner:** a API roda sem root. Os backups vão para o volume `backups` (copie-os para fora do servidor), e os certificados ficam no volume `caddy_dados`.
- **Coletores remotos:** apontam para `https://DOMINIO`, com certificado público, sem `PROVNOC_CA_FILE`.
- **Teste local:** com `DOMINIO=localhost` (e `HTTP_PORT`/`HTTPS_PORT`, se 80 e 443 estiverem ocupadas), o Caddy usa uma autoridade própria. O certificado dela fica em `/data/caddy/pki/authorities/local/root.crt`, no contêiner do Caddy.
- **Separação:** o projeto se chama `provnoc-producao`, separado do `docker-compose.yml` de desenvolvimento.

## Validação com RouterOS de verdade (MikroTik CHR)

Dois MikroTik CHR 7.16.2 em QEMU, num contêiner (ver [lab/routeros/LEIA-ME.md](lab/routeros/LEIA-ME.md)), foram usados para validar contra um sistema de roteador real:

- SNMPv2c;
- SNMPv3 com SHA e com SHA + AES;
- walk;
- leitura LLDP e sugestão de topologia;
- detecção de interface caída.

O teste mostrou três diferenças do RouterOS, agora tratadas e cobertas por testes de regressão:

1. no fim de uma tabela, o GETNEXT devolve duas variáveis;
2. o PortId local do LLDP vem em forma de MAC;
3. o AES vem com enchimento no último bloco.

Para o cadastro: no RouterOS, o `ifIndex` 1 é a `lo`, então a ether2 é o índice 3.

## Testes automáticos (GitHub Actions)

A cada push na `main` e a cada pull request, o GitHub roda a suíte inteira (`.github/workflows/testes.yml`) num Ubuntu com PostgreSQL 16:

1. instala as dependências (com a `cryptography`, que no Linux instala normalmente);
2. aplica as migrações e confere com `alembic check` que o modelo bate com o banco;
3. carrega a rede simulada;
4. sobe um `snmpd` do net-snmp com usuários SNMPv3 autenticados e um que exige criptografia;
5. roda o `pytest`.

Lá rodam também os testes que no Windows de desenvolvimento são pulados: o SNMPv3 cifrado, o net-snmp real e o certificado do coletor. Só o Zabbix real fica de fora. O selo no topo deste README mostra o resultado da `main`.

## Sessão e HTTPS

- **Cookie HttpOnly:** ao entrar, a interface recebe a sessão num cookie `HttpOnly`, `SameSite=Strict` (e `Secure` em HTTPS). O JavaScript da página não lê o token, então um script injetado não consegue roubá-lo. Scripts e integrações continuam usando o token do corpo da resposta no cabeçalho `Authorization: Bearer`.
- **CSRF:** com o cookie, todo pedido que altera dados precisa do cabeçalho `X-ProvNOC: 1`, que outro site não consegue enviar. Pedidos recusados vão para a auditoria (`csrf_recusado`).
- **Logout real:** `POST /auth/logout` invalida todos os tokens já emitidos para o usuário (em todos os navegadores), e não só apaga o cookie.
- **Troca de senha:** em **Minha conta** (clique no seu nome no menu) ou `POST /me/senha` com `senha_atual` e `senha_nova`. Exige a senha atual; erros contam para o bloqueio da conta, como no login. A troca encerra as outras sessões e mantém a atual. A senha nova precisa de 12 caracteres ou mais, ser diferente da atual e não conter o nome de usuário.
- **Recuperação de acesso:** não há envio de e-mail. O gestor redefine a senha em **Usuários e perfis** (`POST /users/{id}/senha`), o que desbloqueia a conta e encerra as sessões abertas da pessoa. A própria senha do gestor só se troca em Minha conta.
- **Verificação em duas etapas (TOTP, RFC 6238):** opcional, por usuário, em **Minha conta**. Funciona com Google Authenticator, Microsoft Authenticator, Authy e similares (QR code, chave digitada no app ou link `otpauth://` no celular; o QR usa o pacote `qrcode`, em Python puro). Com ela ligada, `POST /auth/login` devolve `precisa_2fa` e um `desafio` de 5 minutos, que não vale como sessão; a sessão só abre em `POST /auth/2fa` com o código. Cada código vale uma vez, códigos errados contam para o bloqueio da conta e para o limite por IP, e 8 códigos de recuperação de uso único são mostrados na ativação (o banco guarda só o hash). Quem perdeu o celular pede ao gestor: **Remover 2FA** em Usuários e perfis (`POST /users/{id}/2fa/desativar`).
- **Limite por IP:** 20 falhas de login de um mesmo endereço em 15 minutos bloqueiam novas tentativas desse endereço (HTTP 429), antes de verificar a senha. Continua valendo o bloqueio da conta após 5 erros. Atrás de um proxy reverso, rode o uvicorn com `--proxy-headers --forwarded-allow-ips <IP do proxy>` para o limite ver o IP real.
- **HTTPS:** rode a API com certificado (`--ssl-keyfile` e `--ssl-certfile`, como na seção do coletor remoto) ou atrás de um proxy com TLS. Em HTTPS a API envia `Strict-Transport-Security` e marca o cookie como `Secure`.
