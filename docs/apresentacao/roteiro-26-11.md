# Roteiro da apresentação do ProvNOC (26/11)

**Equipe:** Wilbert Barradas, Ruberty Carlos, Daniel Mendes, Ana Keliny, João Freire e Luiz Matheus.
**Apresentam:** Ruberty, Daniel, João e Wilbert.
**Tempo:** 15 minutos + perguntas. Se o tempo mudar, ajustem a parte de evidências e a demonstração, que são as mais elásticas.
**Slides:** [`slides/ProvNOC-Apresentacao.pptx`](slides/ProvNOC-Apresentacao.pptx). São 10 slides com a cara do ProvNOC, e o menu lateral é a agenda da apresentação. A fala de cada slide está nas anotações do apresentador.

---

## Antes de abrir o PowerPoint

### 1. Objetivo
**Apresentar um projeto e convencer** a banca de que ele resolve um problema real dos provedores de internet, e de que funciona.

### 2. Público
A banca tem **dois empresários (donos de empresa) e um desenvolvedor**. A apresentação precisa prender os três.

| | Empresários | Desenvolvedor |
|---|---|---|
| **O que já sabem** | Negócio: cliente, custo, equipe, prazo. Talvez não saibam o que é OLT, POP ou SNMP. | Software: API, banco, testes. Talvez não conheça a rede de um provedor. |
| **O que precisam entender** | Que a queda custa tempo e clientes, que o ProvNOC reduz esse tempo e que é viável e barato (ferramentas livres). | Como o sistema funciona por dentro, que ferramentas foram usadas, e que há segurança e testes. |
| **Linguagem que funciona** | Consequências e números simples. Toda sigla explicada na primeira vez. | Arquitetura em um desenho, nomes das ferramentas, o fluxo de uma medição. |
| **Onde ganhamos a atenção** | A abertura (o problema no bolso), o chamado com os clientes afetados e o fechamento (o que o provedor ganha). | O fluxo do sistema, as ferramentas, a demonstração com roteadores de verdade e as perguntas. |

**Regras para os quatro:**
- Toda sigla é explicada na primeira vez. *POP* é o ponto de presença no bairro. *OLT* é o equipamento que distribui a fibra para as casas. *SNMP* é o protocolo para ler o estado dos equipamentos.
- Um número por frase: "36 segundos", "99% menos alertas", "48 de 48".
- Falem com a banca, não com o slide. O slide só tem o essencial; o resto está nas anotações.

### 3. Mensagem central
> **Ao final, quero que entendam que** o ProvNOC transforma uma enxurrada de alertas em um único chamado, com a causa e os clientes afetados, e que isso já funciona com roteadores de verdade.

Os quatro repetem essa ideia com as mesmas palavras: o Ruberty na abertura e no fechamento, o Daniel ao explicar a correlação, o João nos resultados e o Wilbert na demonstração.

---

## Estrutura: abertura, desenvolvimento e fechamento

| Bloco | O que entra | Slides | Quem | Tempo |
|---|---|---|---|---|
| **Abertura** | Contexto, problema e a pergunta que vamos responder | 1, 2 e 3 | Ruberty | 2:30 |
| **Desenvolvimento**, ideia 1 | Como o sistema funciona, ponta a ponta | 4 | Daniel | 1:45 |
| **Desenvolvimento**, ideia 2 | As ferramentas, como se conectam, e a segurança | 5 e 6 | Daniel | 2:45 |
| **Desenvolvimento**, ideia 3 | Exemplo e evidências: a rede de laboratório e os resultados | 7 e 8 | João | 2:30 |
| | Demonstração ao vivo, no navegador (sem slide) | | Wilbert | 4:30 |
| **Fechamento** | Retomar a ideia central, conclusão e próximo passo | 9 e 10 | Ruberty | 1:00 |
| | Perguntas | | todos | |

---

## Abertura (Ruberty, 2:30)

### Slide 1: capa
> Boa noite. Somos o grupo do ProvNOC. Eu sou o Ruberty, e comigo apresentam o Daniel, o João e o Wilbert.

### Slide 2: contexto e problema
**Na tela:** a rede como uma árvore, com o ramo de um POP inteiro vermelho, e ao lado o que isso custa.

> Imagine que vocês são donos de um provedor de internet, com milhares de clientes. A rede é uma árvore: um roteador central, os POPs nos bairros, as OLTs que distribuem a fibra e as caixas que chegam em cada casa.
>
> Às oito da noite, o POP do Centro cai. Tudo o que depende dele para junto, e o sistema de monitoramento dispara um alerta para cada equipamento: dezenas ao mesmo tempo.
>
> A equipe perde tempo descobrindo qual alerta é a causa e quais são só consequência. Enquanto isso, os clientes ligam, o técnico pode ir ao lugar errado e o cliente insatisfeito pensa em cancelar.

### Slide 3: a pergunta que vamos responder
**Na tela:** a mesma árvore, agora só com a causa em vermelho, e ao lado um chamado como o ProvNOC mostra.

> A pergunta é simples: **qual equipamento falhou, e quem foi afetado?**
>
> O ProvNOC responde usando o desenho da rede. Se um equipamento caiu e o de cima também, é só consequência. Em vez de dezenas de alertas, a equipe recebe **um único chamado**: a causa, os clientes afetados e a prioridade. O Daniel vai mostrar como isso funciona.

---

## Desenvolvimento

### Ideia 1: como o sistema funciona (Daniel, 1:45)

#### Slide 4: o fluxo, ponta a ponta
**Na tela:** os seis passos em fila.

> O ProvNOC funciona em seis passos, que se repetem a cada minuto.
>
> 1. **Rede cadastrada:** o sistema aprende quem depende de quem. Pode vir de uma planilha, do Zabbix que o provedor já usa, do sistema de gestão ou dos próprios roteadores.
> 2. **Coleta:** a cada ciclo, ele testa cada equipamento por ping e por SNMP, que é o protocolo de leitura dos equipamentos de rede.
> 3. **Correlação:** é o coração do sistema. Para cada equipamento fora do ar, ele olha o de cima e separa a causa das consequências. Para não abrir chamado por um ping perdido, só confirma a queda depois de três ciclos sem resposta.
> 4. **Chamado:** um só, com a prioridade calculada pelo número de clientes afetados.
> 5. **Aviso:** a equipe recebe a mensagem no Telegram ou por e-mail, com a causa e o impacto.
> 6. **Resolução:** quando a rede volta, o chamado se fecha sozinho.

### Ideia 2: as ferramentas e como se conectam (Daniel, 2:45)

#### Slide 5: como as peças se conectam
**Na tela:** o desenho da arquitetura e uma faixa com as ferramentas de apoio.

> Agora por dentro, e esta parte é mais para quem é da área de software. Vou seguir o caminho de uma medição.
>
> O **coletor** é um programa em **Python** que roda dentro da rede do provedor. Ele faz ping e SNMP nos roteadores e nas OLTs e manda o resultado por **HTTPS**, só com conexões de saída: o provedor não precisa abrir nenhuma porta.
>
> No servidor, a **API**, feita com **FastAPI**, recebe as medições, grava no banco **PostgreSQL**, faz a correlação, abre o chamado e avisa por **Telegram** ou **e-mail**. A equipe acompanha pelo **navegador**.
>
> Em volta disso: o desenho da rede vem de planilha, **Zabbix**, relatório do sistema de gestão ou **LLDP**; o roteador Wi-Fi do cliente é lido pelo **GenieACS**. Tudo roda em contêineres **Docker**, com HTTPS pelo **Caddy**, e cada mudança no código passa por **541 testes automáticos** no **GitHub**.
>
> Para quem decide o investimento: todas essas ferramentas são livres. O provedor não paga licença; paga só o servidor.

#### Slide 6: segurança e LGPD
**Na tela:** quatro cartões.

> Por ser um sistema de operação, a segurança veio desde o começo. O login tem verificação em duas etapas. Há perfis diferentes para gestor, NOC e técnico. Tudo fica registrado numa auditoria. E vários provedores podem usar a mesma instalação, cada um vendo só a própria rede.
>
> Sobre a LGPD: o sistema não guarda nome, CPF nem endereço do cliente, só um código. Para provar que tudo isso funciona, montamos uma rede de provedor. O João vai mostrar.

**Tabela de apoio para as perguntas** (não vai inteira para o slide):

| Camada | Ferramenta | Para que serve |
|---|---|---|
| Coleta | Ping (ICMP) e SNMP v2c e v3 | Saber se o equipamento responde e ler o tempo ligado e o estado das interfaces. O cliente SNMP foi escrito no próprio projeto, em Python. |
| Coleta | Coletor remoto (agente em Python) | Roda dentro da rede do provedor e envia as medições em lotes por HTTPS, só com conexões de saída. |
| Topologia | Planilha CSV, Zabbix, relatório do ERP, LLDP | De onde vem o desenho da rede, com prévia antes de gravar e opção de desfazer. |
| Servidor | Python, FastAPI e Uvicorn | A API: recebe a coleta, faz a correlação, abre e resolve os chamados. |
| Dados | PostgreSQL 16, SQLAlchemy e Alembic | O banco; o Alembic versiona cada mudança na estrutura do banco. |
| Interface | HTML, CSS e JavaScript, sem framework | As telas do NOC, servidas pela própria API; topologia em diagrama e mapa com OpenStreetMap. |
| Avisos | Telegram e e-mail | Avisar a equipe quando um chamado abre e quando resolve. |
| Cliente final | GenieACS (TR-069) | Ler e reiniciar o roteador Wi-Fi da casa do cliente. |
| Segurança | Cookie HttpOnly com JWT, senhas com scrypt, 2FA (TOTP) | Login, sessão e verificação em duas etapas. |
| Implantação | Docker Compose e Caddy | Subir em produção com HTTPS automático. |
| Laboratório | Docker, QEMU, MikroTik CHR (RouterOS 7.16, OSPF), GNS3 | A rede de teste com roteadores reais. |
| Qualidade | pytest e GitHub Actions | 541 testes automáticos a cada mudança no código. |

### Ideia 3: exemplo e evidências (João, 2:30)

#### Slide 7: a rede de laboratório
**Na tela:** a rede de Altamira, com os roteadores reais e as partes simuladas.

> Para testar sem um provedor de verdade, montamos um provedor fictício inspirado em Altamira, no Pará. Os bairros dão realismo, mas equipamentos e clientes são inventados, e o sistema avisa isso em todas as telas.
>
> O centro da rede usa **roteadores MikroTik de verdade**, com o mesmo sistema que muitos provedores usam, conversando entre si como num provedor real. O coletor do ProvNOC fica dentro dessa rede. Atrás dos POPs ficam as OLTs, as caixas e os clientes, simulados.

#### Slide 8: o que os testes mostraram
**Na tela:** a faixa de indicadores, como no painel do ProvNOC.

> Rodamos um piloto de laboratório: 24 horas de operação simulada, com 85 falhas sorteadas, uma de cada vez, e conferimos cada chamado.
>
> **7.473 alertas viraram 48 chamados**, 99% a menos para a equipe tratar. **48 de 48 causas certas.** O chamado abriu em no máximo três ciclos, e houve **zero falsos alarmes**. Com os roteadores reais, a queda virou chamado em **36 segundos**.
>
> Esses números são de laboratório, com falhas limpas. Eles provam que a lógica funciona, mas não substituem um provedor real. Agora vamos ver isso acontecer ao vivo.

**Se apertar o tempo:** pulem o "36 segundos". Ele aparece de novo na demonstração.

### Demonstração ao vivo (Wilbert, 4:30)

Sem slide: trocar para o navegador. Abas já abertas e logadas: **aba 1**, ProvNOC (http://127.0.0.1:8000/app, usuário `noc.altamira`); **aba 2**, WebFig da BORDA-01 (http://127.0.0.1:8091, usuário `admin`).

| Tempo | O que fazer | O que falar |
|---|---|---|
| 0:00 | Aba 1, painel: tudo verde, faixa de rede fictícia | "Este é o ProvNOC monitorando a rede de Altamira. Tudo no ar." |
| 0:30 | Topologia: BORDA-01 → POPs → OLTs → caixas | "Este é o desenho que o sistema usa para achar a causa." |
| 1:10 | Aba 2, WebFig: Interfaces → `ether2` → **D** (Disable) | "Esta é a tela de um roteador MikroTik de verdade. Vou desligar a porta que liga o centro da rede ao POP do Centro, como se a fibra tivesse sido cortada." |
| 1:30 | Voltar à aba 1, Incidentes | Enquanto espera, uns 35 s: "Ele não abre chamado por um ping perdido; confirma em três ciclos. Aqui o ciclo é de 15 segundos; num provedor, de um minuto." |
| 2:10 | O chamado aparece: abrir | "Um único chamado. Causa: POP-CENTRO. Quinze clientes afetados. A OLT e as caixas atrás dele entram como consequência, não como chamados separados." Para os empresários: "É isso que o dono do provedor quer saber: onde quebrou e quantos clientes estão sem internet." |
| 3:20 | Linha do tempo do chamado | "Aqui fica o histórico: quando abriu e o que o sistema registrou." |
| 3:50 | Aba 2, WebFig: `ether2` → **E** (Enable) | "A fibra foi consertada. O sistema espera dois ciclos bons e fecha o chamado sozinho." |
| 4:10 | Voltar ao PowerPoint, slide 9 | "Ninguém mexeu no ProvNOC: a falha foi feita no roteador, e ele percebeu sozinho." |

O chamado se resolve uns 40 s depois do Enable, durante o fechamento. Se der tempo, mostrem "Resolvido" nas perguntas.

**Plano B** (decidir na hora, sem explicar demais):
- **O chamado não apareceu em 1 minuto:** conferir em *Coleta e coletores* se o `altamira-gerencia` está com sinal. Se não estiver, passar para o vídeo.
- **Roteador, coletor ou navegador com problema:** "Para não perdermos tempo, temos a mesma demonstração gravada" e tocar o vídeo `ProvNOC-Demonstracao-Altamira.mp4` (4 minutos, com narração e legendas; está na pasta "documentos tecnicos" do OneDrive e em `docs/apresentacao/video/`, fora do Git).
- **Sem o vídeo:** usar a falha simulada do próprio ProvNOC. Entrar como `noc.ftth` (provedor `demo-ftth`), em *Topologia* escolher a `OLT-A`, clicar **Injetar falha** e depois **Avançar ciclo** três vezes.

---

## Fechamento (Ruberty, 1:00)

### Slide 9: conclusão e próximo passo
**Na tela:** o que o provedor ganha e o que vem a seguir.

> O que o provedor ganha: a equipe recebe a causa pronta no chamado, sem procurar, sabe na hora quantos clientes foram afetados, recebe o aviso no celular e não paga licença por nada disso.
>
> Sendo honestos, hoje tudo foi testado em laboratório: os roteadores são reais, mas a rede e os clientes são simulados. O próximo passo é um **piloto num provedor de verdade**, primeiro só observando, junto com o que ele já usa.

### Slide 10: a ideia central
> Então, se ficar uma coisa só: **o ProvNOC transforma uma enxurrada de alertas em um único chamado, com a causa e os clientes afetados.** Obrigado. Estamos abertos a perguntas.

---

## Perguntas prováveis e quem responde

| Pergunta | Quem | Resposta curta |
|---|---|---|
| Quanto custa para o provedor? | Ruberty | Todas as ferramentas são livres, sem licença. O custo é o servidor e a implantação. Ainda não fizemos uma tabela de preço; isso sai do piloto. |
| Algum provedor já usa? | Ruberty | Ainda não. Está pronto para um piloto em modo observação, em que roda ao lado do que o provedor já usa, sem substituir nada. |
| Quanto tempo leva para começar a usar? | Wilbert | A rede entra por planilha, pelo Zabbix ou pelos roteadores, sem cadastrar equipamento por equipamento. O plano do piloto prevê 5 semanas, já com a avaliação. |
| Funciona com equipamento real? | Wilbert | Os roteadores da demonstração são MikroTik de verdade, lidos por SNMP padrão. As OLTs dependem do fabricante; o ProvNOC tem um perfil por fabricante, que precisa ser validado num piloto. |
| Por que não usar só o Zabbix? | Daniel | O Zabbix alerta por equipamento. O ProvNOC importa a rede do Zabbix e acrescenta a causa raiz, o impacto em clientes e o chamado. Os dois convivem. |
| Por que essas ferramentas? | Daniel | São livres e conhecidas: Python e FastAPI são simples de manter, o PostgreSQL é robusto e gratuito, e o Docker faz o sistema subir igual em qualquer servidor. |
| E se o desenho da rede estiver errado? | Daniel | É o ponto mais frágil. O sistema sugere ligações pelos roteadores, mostra a prévia antes de gravar, deixa desfazer e avisa equipamento sem pai. |
| Quanto tempo para detectar? | João | Três ciclos sem resposta: com ciclo de 1 minuto, cerca de 3 minutos; no laboratório, com 15 segundos, 36 segundos. |
| E se o próprio coletor cair? | Wilbert | O painel mostra "coletor sem sinal" e avisa a equipe, mas não abre chamado de rede, porque não sabe se a rede caiu. |
| E os dados dos clientes (LGPD)? | Daniel | Só um código, o plano e a situação. Nada de nome, CPF ou endereço. No mapa, o cliente aparece pela caixa de fibra, nunca pela casa. |
| Como sabem que funciona? | João | 541 testes automáticos a cada mudança, o piloto de laboratório de 24 horas e a demonstração com roteadores reais. |

Quem está na tabela responde; se não souber, passa para o Wilbert. Resposta curta e honesta vale mais que resposta longa.

---

## Checklist do Wilbert

**Na véspera**
- [ ] Ensaio completo cronometrado com os quatro, pelo menos uma vez com a demonstração ao vivo.
- [ ] Vídeo de reserva copiado para o computador da apresentação e testado (abre e tem som).
- [ ] Slides abertos no modo apresentador, conferindo as anotações.

**Uma hora antes** (no computador da apresentação, na raiz do repositório)
- [ ] Abrir o **Docker Desktop** e esperar ele dizer que está rodando (depois de reiniciar o computador ele não abre sozinho).
- [ ] `docker start provnoc-db-1 provnoc-altamira`: liga o banco e os roteadores (os roteadores levam alguns minutos).
- [ ] ProvNOC, em `backend/`: `SCHEDULER_ENABLED=false BACKUP_ENABLED=false SCHEDULER_INTERVAL=15 python -m uvicorn app.main:app --port 8000`
- [ ] Em *Coleta e coletores*, o `altamira-gerencia` com sinal; dashboard todo verde.
- [ ] Nenhum chamado de ensaio aberto ou só resolvido: abra cada um e clique **Fechar**. Um chamado resolvido há menos de 30 minutos é *reaberto* na próxima queda do mesmo equipamento, e a demonstração mostraria "reaberto" em vez de um chamado novo. Atalho: em `docs/apresentacao/video/`, `PROVNOC_DEMO_SENHA=<senha do noc.altamira> python gravar_demo.py preparar`.
- [ ] Aba 1: ProvNOC logado como `noc.altamira`. Aba 2: WebFig da BORDA-01 logada, em *Interfaces*.
- [ ] Zoom do navegador em 125% para o projetor; notificações do Windows desligadas; carregador na tomada.
- [ ] Teste rápido: `docker exec provnoc-altamira ping -c1 10.0.0.11` responde.

A demonstração não precisa de internet: roteadores, coletor e ProvNOC rodam no mesmo computador.
