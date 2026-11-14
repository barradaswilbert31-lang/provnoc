# Roteiro da apresentação do ProvNOC (26/11)

**Quem apresenta:** Wilbert, Ruberty, Daniel e João.
**Tempo previsto:** 15 minutos de apresentação + perguntas. Se o professor der outro tempo, ajuste a parte 3 (resultados) e a parte 4 (demonstração), que são as mais elásticas.
**Ideia central, para todos repetirem do mesmo jeito:** *o ProvNOC transforma uma enxurrada de alertas em um único chamado, apontando o equipamento que realmente falhou e quantos clientes foram afetados.*

| # | Parte | Quem | Tempo | Acumulado |
|---|---|---|---|---|
| 1 | Abertura e o problema | Ruberty | 2:30 | 2:30 |
| 2 | Como o ProvNOC funciona e as ferramentas usadas | Daniel | 4:30 | 7:00 |
| 3 | A rede de laboratório e os resultados | João | 2:30 | 9:30 |
| 4 | Demonstração ao vivo | Wilbert | 4:30 | 14:00 |
| 5 | Limites, próximos passos e encerramento | Ruberty | 1:00 | 15:00 |
| | Perguntas | todos (tabela no fim) | | |

**Slides:** `docs/apresentacao/slides/ProvNOC-Apresentacao.pptx` (11 slides, pouco texto; a fala de cada slide está nas anotações do apresentador). Ruberty: 1 a 3 e 10 a 11 · Daniel: 4 a 6 · João: 7 e 8 · Wilbert: 9 (depois troca para o navegador).

As falas abaixo são sugestões. Não leiam: usem como guia e falem com as próprias palavras. Cada um ensaia a sua parte cronometrando.

---

## 1. Abertura e o problema (Ruberty, 2:30)

**Na tela:** slide de capa (nome do projeto, disciplina, equipe), depois um slide com o problema.

**Fala sugerida:**

> Boa noite. Nós somos o grupo do ProvNOC, um sistema de monitoramento de rede e gerenciamento de chamados para provedores de internet.
>
> Um provedor de internet tem uma rede em árvore: roteadores de borda, POPs nos bairros, OLTs, portas de fibra e caixas de atendimento, as CTOs, que chegam na casa dos clientes. Quando um equipamento do meio dessa árvore cai, tudo o que depende dele para de responder ao mesmo tempo.
>
> O monitoramento tradicional enxerga cada equipamento sozinho. Então uma única queda vira dezenas, às vezes centenas de alertas, e a equipe do NOC perde tempo descobrindo qual deles é a causa e quais são só consequência. Enquanto isso, os clientes começam a ligar.
>
> O ProvNOC resolve isso com uma ideia simples: usar o desenho da rede para encontrar a causa raiz. Em vez de dezenas de alertas, a equipe recebe um único chamado, que diz onde está a falha, quantos clientes foram afetados e qual é a prioridade. O Daniel vai mostrar como isso funciona.

**Passagem:** "O Daniel vai mostrar como isso funciona."

---

## 2. Como o ProvNOC funciona e as ferramentas usadas (Daniel, 4:30)

**Na tela:** um slide com o fluxo em quatro caixas: **Topologia → Coleta → Correlação → Chamado**. Depois um slide curto de segurança e LGPD.

**Fala sugerida:**

> O ProvNOC trabalha em quatro passos.
>
> **Primeiro, a topologia:** o sistema precisa saber quem depende de quem. Ela entra por planilha, pelo Zabbix que o provedor já usa, pelo relatório do sistema de gestão do provedor ou por sugestão automática, lendo os vizinhos de cada roteador pelo protocolo LLDP.
>
> **Segundo, a coleta:** a cada ciclo, o ProvNOC testa cada equipamento por ping e por SNMP, o protocolo de gerência que os equipamentos de rede já têm. Esse coletor pode rodar dentro da rede do provedor e mandar os resultados pela internet, sempre criptografado.
>
> **Terceiro, a correlação**, que é o coração do sistema. Para cada equipamento fora do ar, ele olha o equipamento de cima. Se o de cima também caiu, é só consequência. Se o de cima está no ar, achamos a causa raiz. E ele toma cuidados de quem trabalha num NOC de verdade: só considera queda depois de três ciclos sem resposta, para não abrir chamado por um ping perdido; respeita manutenção programada; percebe equipamento oscilando e entende caminhos redundantes.
>
> **Quarto, o chamado:** um único chamado, com a causa raiz, os clientes afetados e a prioridade, avisando a equipe por Telegram ou e-mail. Quando a rede volta, o chamado se resolve sozinho.
>
> Ele também acompanha o cliente na ponta: lê o estado de cada ONU, o aparelho de fibra da casa do cliente, e usa isso para confirmar quedas de caixa e ajudar o atendimento.
>
> Sobre segurança: login com verificação em duas etapas, perfis de gestor, NOC e técnico, registro de auditoria de tudo, e vários provedores na mesma instalação, cada um vendo só a própria rede. E pensando na LGPD, o sistema não guarda nome, CPF nem endereço de cliente: só um código.

### As ferramentas e como elas se conectam (cerca de 1 minuto)

**Na tela:** o desenho abaixo, refeito no slide com caixas e setas. A tabela fica de apoio para as perguntas; não precisa ir inteira para o slide.

```
   REDE DO PROVEDOR                 COLETOR                     SERVIDOR DO PROVNOC                   EQUIPE DO NOC
 ┌──────────────────────┐  ping   ┌────────────┐   HTTPS   ┌──────────────────────────┐  navegador ┌───────────────┐
 │ roteadores MikroTik, │ ◄────── │  agente    │ ────────► │ API: Python + FastAPI    │ ◄────────► │ interface web │
 │ OLTs e ONUs          │  SNMP   │  Python    │  medições │ correlação e chamados    │            │ (HTML/CSS/JS) │
 └──────────────────────┘         └────────────┘           │            │             │            └───────────────┘
                                                           │   banco PostgreSQL       │ ──► avisos: Telegram e e-mail
                                                           └──────────────────────────┘
   de onde vem o desenho da rede: planilha CSV, Zabbix, relatório do ERP, LLDP dos roteadores ──► API
   roteador Wi-Fi do cliente: GenieACS (TR-069) ◄──► API
   tudo em contêineres Docker; HTTPS pelo Caddy; mais de 500 testes automáticos no GitHub a cada mudança
```

**Fala sugerida:**

> Por dentro, o ProvNOC é feito em Python. Vou seguir o caminho de uma medição.
>
> O **coletor** é um programa em Python que roda dentro da rede do provedor. Ele faz ping e consulta SNMP nos roteadores e nas OLTs, e manda o resultado por **HTTPS** para o servidor. Ele só abre conexões de saída, então o provedor não precisa abrir nenhuma porta na rede dele.
>
> No servidor, a **API**, escrita com **FastAPI**, recebe as medições, grava no banco **PostgreSQL**, roda a correlação e, se for o caso, abre o chamado e manda o aviso por **Telegram** ou **e-mail**. A equipe do NOC acompanha tudo pelo **navegador**, numa interface que a própria API entrega.
>
> O desenho da rede vem de fora: de uma planilha, do **Zabbix**, do relatório do sistema de gestão do provedor ou dos próprios roteadores, pelo **LLDP**. E para o roteador Wi-Fi do cliente, o ProvNOC conversa com o **GenieACS**, pelo protocolo TR-069.
>
> Tudo roda em contêineres **Docker**, com HTTPS feito pelo **Caddy**, e cada mudança no código passa por mais de 500 testes automáticos no **GitHub**. Todas as ferramentas são livres: o provedor não paga licença para usar.
>
> Para testar tudo isso sem ter um provedor de verdade, montamos uma rede de laboratório. O João vai mostrar.

**Tabela de apoio** (para as perguntas):

| Camada | Ferramenta | Para que serve |
|---|---|---|
| Coleta | Ping (ICMP) e SNMP v2c e v3 | Saber se o equipamento responde e ler o tempo ligado e o estado das interfaces. O cliente SNMP foi escrito no próprio projeto, em Python |
| Coleta | Coletor remoto (agente em Python) | Roda dentro da rede do provedor e envia as medições em lotes por HTTPS, só com conexões de saída |
| Topologia | Planilha CSV, Zabbix, relatório do ERP, LLDP | De onde vem o desenho da rede, com prévia antes de gravar e opção de desfazer |
| Servidor | Python, FastAPI e Uvicorn | A API: recebe a coleta, faz a correlação, abre e resolve os chamados |
| Dados | PostgreSQL 16, SQLAlchemy e Alembic | O banco; o Alembic versiona cada mudança na estrutura do banco |
| Interface | HTML, CSS e JavaScript, sem framework | As telas do NOC, servidas pela própria API; a topologia em diagrama e o mapa com OpenStreetMap |
| Avisos | Telegram e e-mail | Avisar a equipe quando um chamado abre e quando resolve |
| Cliente final | GenieACS (TR-069) | Ler e reiniciar o roteador Wi-Fi da casa do cliente |
| Segurança | Sessão em cookie HttpOnly com JWT, senhas com scrypt, 2FA por aplicativo (TOTP) | Login, sessão e verificação em duas etapas |
| Implantação | Docker Compose e Caddy | Subir em produção com HTTPS automático |
| Laboratório | Docker, QEMU, MikroTik CHR (RouterOS 7.16, OSPF), GNS3 | A rede de teste com roteadores reais |
| Qualidade | pytest e GitHub Actions | Mais de 500 testes automáticos a cada mudança no código |

**Passagem:** "O João vai mostrar a rede que montamos para testar."

---

## 3. A rede de laboratório e os resultados (João, 2:30)

Se o tempo apertar, pule o parágrafo do erro que o piloto encontrou e deixe para as perguntas.

**Na tela:** slide com o desenho da rede de Altamira (abaixo); depois um slide com os quatro números do piloto.

```
 coletor do ProvNOC ── BORDA-01 ──┬── POP-CENTRO ──── OLT-CEN-01 ── portas PON ── CTOs ── 16 clientes
  (LAN de gerência)               └── POP-BRASILIA ── OLT-BRA-01 ── portas PON ── CTOs ── 16 clientes
```

**Fala sugerida:**

> Para testar, montamos um provedor fictício, inspirado na cidade de Altamira, no Pará. Os nomes dos bairros dão realismo, mas todos os equipamentos e clientes são inventados, e o sistema mostra um aviso de rede fictícia em todas as telas.
>
> O núcleo dessa rede usa roteadores MikroTik de verdade: o mesmo sistema, o RouterOS, que muitos provedores usam. São três roteadores, a borda e dois POPs, conversando entre si pelo protocolo de roteamento OSPF, como num provedor real. O coletor do ProvNOC fica dentro dessa rede, na rede de gerência, e enxerga os roteadores pelas rotas, do jeito que funcionaria num provedor. Atrás dos POPs ficam as OLTs, as caixas de fibra e os clientes.
>
> Antes disso, rodamos um piloto de laboratório: 24 horas de operação simulada, com 85 falhas sorteadas, uma de cada vez, e o próprio laboratório conferindo cada chamado. O resultado:
> - **7.473 alertas brutos viraram 48 chamados**, uma redução de 99%;
> - **48 de 48 causas raiz corretas**;
> - o chamado abriu em **no máximo 3 ciclos**;
> - e **nenhum falso alarme**, inclusive com perda de pacote e manutenção programada no meio.
>
> E o piloto achou um erro de verdade: quando só uma caixa de fibra era cortada, o sistema culpava a porta inteira da OLT. Corrigimos a regra e o caso virou um teste automático. Hoje são mais de 500 testes automáticos, rodando a cada mudança no código.
>
> Esses números são favoráveis porque a rede é simulada e as falhas são limpas. Eles mostram que a lógica funciona, mas não substituem um teste num provedor real. Agora o Wilbert vai derrubar um equipamento ao vivo.

**Passagem:** "Agora o Wilbert vai derrubar um equipamento dessa rede, ao vivo."

---

## 4. Demonstração ao vivo (Wilbert, 4:30)

**Na tela:** o navegador, com duas abas já abertas e logadas (veja o checklist): **aba 1** ProvNOC (http://127.0.0.1:8000/app, usuário `noc.altamira`) e **aba 2** WebFig da BORDA-01 (http://127.0.0.1:8091, usuário `admin`).

| Tempo | O que fazer | O que falar |
|---|---|---|
| 0:00 | Aba 1, **Dashboard**: tudo verde. Mostrar a faixa amarela de rede fictícia | "Este é o ProvNOC monitorando a rede de Altamira. Tudo no ar." |
| 0:30 | **Topologia**: mostrar o diagrama BORDA-01 → POPs → OLTs → portas → CTOs | "Aqui está o desenho da rede que o sistema usa para achar a causa." |
| 1:10 | Aba 2, WebFig: **Interfaces** → `ether2` → **Disable** | "Esta é a tela do roteador de borda, um MikroTik de verdade. Vou desligar a porta que liga a borda ao POP do Centro, como se a fibra tivesse sido cortada." |
| 1:30 | Voltar à aba 1, **Dashboard** | Enquanto espera (uns 35 s): "O sistema não abre chamado por um ping perdido. Ele espera três ciclos sem resposta. No laboratório o ciclo é de 15 segundos; num provedor seria de um minuto." |
| 2:10 | O chamado aparece. Abrir o chamado | "Um único chamado. Causa raiz: POP-CENTRO. Quinze clientes afetados. A OLT, as portas e as caixas atrás dele também pararam de responder, mas aparecem como consequência, não como chamados separados." |
| 3:20 | Mostrar a linha do tempo do chamado | "Aqui fica o histórico do chamado: quando abriu, o que o sistema registrou e o que a equipe fizer daqui para frente." |
| 3:50 | Aba 2, WebFig: `ether2` → **Enable** | "Agora a fibra foi consertada. O sistema espera dois ciclos bons e fecha o chamado sozinho." |
| 4:10 | Voltar à aba 1 e encerrar | "Isso tudo sem ninguém mexer no ProvNOC: a falha foi feita no roteador, e o sistema percebeu sozinho pela coleta." Passar para o Ruberty. |

O chamado se resolve uns 40 s depois do Enable, durante o encerramento. Se der tempo, mostrar "Resolvido" no fim ou nas perguntas.

**Plano B** (decidir na hora, sem explicar demais):
- **O chamado não apareceu em 1 minuto:** conferir em *Coleta e coletores* se o `altamira-gerencia` está com sinal. Se não estiver, passar para o vídeo.
- **Roteador, coletor ou navegador com problema:** "Para não perdermos tempo, temos a mesma demonstração gravada" e tocar o vídeo `ProvNOC-Demonstracao-Altamira.mp4` (4 minutos; está na pasta "documentos tecnicos" do OneDrive e em `docs/apresentacao/video/`, fora do Git).
- **Sem o vídeo:** usar a falha simulada do próprio ProvNOC: entrar como `noc.ftth` (provedor `demo-ftth`), em *Topologia* escolher a `OLT-A`, clicar **Injetar falha** e depois **Avançar ciclo** três vezes.

---

## 5. Limites, próximos passos e encerramento (Ruberty, 1:00)

**Na tela:** slide "Próximos passos" e depois "Obrigado / Perguntas".

**Fala sugerida:**

> Para fechar, os limites do que mostramos: tudo foi testado em laboratório. Os roteadores são reais, mas a rede, as OLTs e os clientes são simulados, e o sistema ainda não rodou num provedor de verdade.
>
> Os próximos passos são: OLTs simuladas respondendo por SNMP, uma rede maior, com milhares de clientes, para medir desempenho, e um piloto num provedor real, primeiro só observando, sem substituir o que eles já usam.
>
> Obrigado. Estamos abertos a perguntas.

---

## Perguntas prováveis e quem responde

| Pergunta | Quem | Resposta curta |
|---|---|---|
| Funciona com equipamento real? | Wilbert | Os roteadores da demonstração são RouterOS de verdade, lidos por SNMP padrão. As OLTs dependem do fabricante: o ProvNOC lê por um perfil de OIDs por fabricante, que precisa ser validado num piloto. |
| Por que não usar só o Zabbix? | Daniel | O Zabbix alerta por equipamento. O ProvNOC importa a rede do Zabbix e acrescenta a causa raiz pela topologia, o impacto em clientes e o chamado. Os dois podem conviver. |
| Por que essas ferramentas? | Daniel | São livres e conhecidas: Python e FastAPI são simples de manter, o PostgreSQL é um banco robusto e gratuito, e o Docker faz o sistema subir igual em qualquer servidor. O provedor não paga licença. |
| E se a topologia estiver errada? | Daniel | É o ponto mais frágil, e o sistema ajuda: sugere ligações lendo o LLDP dos roteadores, mostra a prévia antes de gravar, deixa desfazer importação e avisa equipamento sem pai (órfão). |
| Quanto tempo para detectar? | João | Três ciclos sem resposta. Com ciclo de 1 minuto, cerca de 3 minutos; no laboratório, com 15 segundos, cerca de 35 segundos. |
| E se o próprio coletor cair? | Wilbert | O sistema mostra "coletor sem sinal" no painel e avisa a equipe, mas não abre chamado de rede, porque não sabe se a rede caiu. |
| E os dados dos clientes (LGPD)? | Daniel | O sistema guarda só um código do cliente, o plano e a situação. Nada de nome, CPF ou endereço. No mapa, o cliente aparece pela caixa de fibra, nunca pela casa. |
| Como sabem que funciona? | João | Mais de 500 testes automáticos, rodando a cada mudança, o piloto de laboratório de 24 horas e a demonstração com roteadores reais. |
| O que falta para usar num provedor? | Ruberty | Validar com os equipamentos do provedor (principalmente OLTs), colocar num servidor com HTTPS (já está pronto, falta o servidor) e fazer o piloto em modo observação. |

Regra para perguntas: quem está na tabela responde; se não souber, passa para o Wilbert. Resposta curta e honesta é melhor que resposta longa.

---

## Checklist do Wilbert

**Na véspera**
- [ ] Ensaio completo cronometrado com os quatro, pelo menos uma vez com a demonstração ao vivo.
- [ ] Vídeo de reserva copiado para o computador da apresentação e testado (abre e tem som).
- [ ] Slides prontos, com o desenho da rede e os números do piloto.

**Uma hora antes** (no computador da apresentação, na raiz do repositório)
- [ ] `docker start provnoc-altamira` (os roteadores levam alguns minutos para ligar).
- [ ] ProvNOC, em `backend/`: `SCHEDULER_ENABLED=false BACKUP_ENABLED=false SCHEDULER_INTERVAL=15 python -m uvicorn app.main:app --port 8000`
- [ ] Em *Coleta e coletores*, o `altamira-gerencia` com sinal; dashboard todo verde.
- [ ] Nenhum chamado de ensaio aberto ou só resolvido: abra cada um e clique **Fechar**. Um chamado resolvido há menos de 30 minutos é *reaberto* na próxima queda do mesmo equipamento, e a demonstração mostraria "reaberto" em vez de um chamado novo. Atalho: em `docs/apresentacao/video/`, `PROVNOC_DEMO_SENHA=<senha do noc.altamira> python gravar_demo.py preparar`.
- [ ] Aba 1: ProvNOC logado como `noc.altamira`. Aba 2: WebFig da BORDA-01 logada, em *Interfaces*.
- [ ] Zoom do navegador em 125% para o projetor; notificações do Windows desligadas; carregador na tomada.
- [ ] Teste rápido: `docker exec provnoc-altamira ping -c1 10.0.0.11` responde.

A demonstração não precisa de internet: roteadores, coletor e ProvNOC rodam no mesmo computador.
