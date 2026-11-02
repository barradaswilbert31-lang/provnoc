# Tutorial do ProvNOC, por capítulo

Consulte direto o módulo que você quer aprender. Cada capítulo tem o seu episódio em vídeo (pasta `video/`) e começa no tempo indicado do vídeo completo (`ProvNOC - Tutorial completo.mp4`, com marcadores de capítulo).

| Capítulo | Episódio | Duração | No vídeo completo |
|---|---|---|---|
| [1. Apresentação do ProvNOC](#1-apresentação-do-provnoc) | `01 - Apresentação do ProvNOC.mp4` | 03:52 | 00:00 |
| [2. Acesso ao sistema](#2-acesso-ao-sistema) | `02 - Acesso ao sistema.mp4` | 03:45 | 03:52 |
| [3. Conhecendo a interface](#3-conhecendo-a-interface) | `03 - Conhecendo a interface.mp4` | 05:40 | 07:37 |
| [4. Monitoramento de rede](#4-monitoramento-de-rede) | `04 - Monitoramento de rede.mp4` | 06:22 | 13:17 |
| [5. Gerenciamento de chamados](#5-gerenciamento-de-chamados) | `05 - Gerenciamento de chamados.mp4` | 07:42 | 19:39 |
| [6. Investigação e resolução de problemas](#6-investigação-e-resolução-de-problemas) | `06 - Investigação e resolução de problemas.mp4` | 05:29 | 27:21 |
| [7. Painel administrativo](#7-painel-administrativo) | `07 - Painel administrativo.mp4` | 09:49 | 32:50 |
| [8. Relatórios, indicadores e histórico](#8-relatórios-indicadores-e-histórico) | `08 - Relatórios, indicadores e histórico.mp4` | 02:28 | 42:39 |
| [9. Demonstração prática completa](#9-demonstração-prática-completa) | `09 - Demonstração prática completa.mp4` | 03:31 | 45:07 |
| [10. Encerramento](#10-encerramento) | `10 - Encerramento.mp4` | 01:39 | 48:38 |

Duração total: 50:17.

## 1. Apresentação do ProvNOC

**O que você aprende:** O que é o ProvNOC, o problema que resolve (enxurrada de alertas), para quem foi feito, a arquitetura e o ambiente de demonstração usado no vídeo.

### Cartela de abertura do vídeo (00:00)

*Tela: Login (painel de apresentação).*

Olá! Este é o tutorial completo do ProvNOC, um sistema de monitoramento de rede e gerenciamento de chamados para provedores de internet. Ao longo do vídeo, você vai ver a interface real do sistema, do primeiro acesso até o encerramento de um atendimento.

### Apresentar a proposta do sistema (00:28)

*Tela: Login: painel da esquerda.*

O ProvNOC reúne, em um só lugar, três coisas que costumam ficar separadas na rotina de um provedor: o monitoramento dos equipamentos, o desenho da rede, que chamamos de topologia, e os chamados técnicos. A proposta está resumida aqui: da falha ao chamado em um único fluxo.

### Explicar o problema e a causa raiz (00:51)

*Tela: Login: painel da esquerda.*

O problema que ele resolve é conhecido de quem trabalha em um centro de operações de rede, o NOC. Quando um equipamento importante cai, todos os equipamentos que dependem dele também param de responder, e o monitoramento tradicional dispara uma enxurrada de alertas ao mesmo tempo. O ProvNOC usa a topologia para encontrar a causa raiz: em vez de dezenas de alertas, a equipe recebe um único chamado, apontando o equipamento que realmente falhou.

### Explicar impacto e prioridade (01:26)

*Tela: Login: painel da esquerda.*

Ele também calcula o impacto: quantos clientes estão atrás do ramo que caiu. A partir desse número, o sistema define a prioridade do chamado.

### Explicar a coleta (01:39)

*Tela: Login: painel da esquerda.*

A coleta é feita por ICMP, o conhecido ping, e por SNMP, o protocolo usado para ler informações dos equipamentos. Ela pode rodar na própria plataforma ou em um coletor instalado dentro da rede do provedor.

### Público-alvo: os três perfis (01:57)

*Tela: Cartela.*

O sistema foi pensado para três perfis de pessoas: o operador do NOC, que acompanha a rede e coordena o atendimento; o técnico de campo, que vai até o equipamento; e o gestor, que administra usuários, cadastros e configurações.

### Arquitetura do sistema (02:16)

*Tela: Cartela.*

Por dentro, o ProvNOC tem uma interface web, que você abre no navegador; uma API em Python, que aplica as regras e as permissões de cada perfil; e um banco de dados PostgreSQL, onde ficam os equipamentos, as medições, os chamados e o registro de auditoria. Em volta disso há a coleta por ICMP e SNMP, os avisos por Telegram e e-mail, e a importação da topologia por planilha CSV, pelo Zabbix, pelo protocolo LLDP ou pelo relatório do sistema de gestão do provedor, o ERP.

### Sobre o ambiente de demonstração (02:57)

*Tela: Cartela.*

Uma observação importante: este vídeo foi gravado em um ambiente de demonstração, com dados fictícios. A rede de exemplo tem um roteador de borda, chamado Backbone; dois pontos de presença, os POPs; três OLTs, que são os concentradores da fibra óptica; e doze CTOs, as caixas de atendimento que chegam até os clientes. Ao todo, oitocentos clientes. As falhas que você vai ver foram provocadas pelos botões de simulação do sistema, que existem apenas em ambiente de laboratório. Em produção, esses botões ficam desligados, e quem detecta as falhas é a coleta real. Vamos começar pelo acesso ao sistema.

## 2. Acesso ao sistema

**O que você aprende:** Tela de login, tentativa com senha errada, bloqueio de conta, recuperação de acesso pelo gestor, verificação em duas etapas, perfis de acesso e saída do sistema.

### Apresentar o formulário de entrada (00:00)

*Tela: Login.*

Para acessar o ProvNOC, abra no navegador o endereço informado pelo administrador do sistema. Em produção, esse endereço usa HTTPS, a conexão segura. À direita fica o formulário de entrada. O ProvNOC não tem cadastro aberto: quem cria os usuários é o gestor, que repassa o nome de usuário e a senha para cada pessoa.

### Digitar o usuário (00:35)

*Tela: Login.*

No campo Usuário, digite o seu nome de usuário. Aqui, vamos entrar como Ana, operadora do NOC.

### Tentativa com senha errada (de propósito) (00:45)

*Tela: Login.*

No campo Senha, digite a sua senha. Para mostrar o que acontece em caso de erro, vamos digitar uma senha errada de propósito e clicar em Entrar.

### Mensagem de erro (00:58)

*Tela: Login.*

O sistema responde com a mensagem: usuário ou senha inválidos. Ele não diz qual dos dois está errado, para não ajudar quem tenta adivinhar contas. As tentativas ficam registradas. Depois de cinco erros seguidos, a conta é bloqueada por quinze minutos, e muitas falhas vindas do mesmo endereço de rede também são bloqueadas. Se você esquecer a senha ou tiver a conta bloqueada, não há recuperação por e-mail: peça ao gestor para redefinir a sua senha.

### Digitar a senha correta e entrar (01:36)

*Tela: Login.*

Agora, a senha correta. O botão Mostrar, ao lado do campo, exibe o que foi digitado, para conferir antes de entrar. Por fim, clique em Entrar.

### Primeira tela após o login (01:52)

*Tela: Dashboard (NOC).*

Pronto: entramos no sistema. A primeira tela é sempre o Dashboard, a visão geral da rede. Se a pessoa tiver ativado a verificação em duas etapas, existe um passo a mais antes desta tela: o sistema pede o código de seis dígitos gerado por um aplicativo autenticador no celular. Vamos ver como ativar isso no capítulo de administração.

### Identificar quem está conectado e o perfil (02:21)

*Tela: Dashboard (NOC).*

No canto inferior esquerdo aparecem o nome de quem está conectado e o perfil de acesso. A Ana tem o perfil NOC. O perfil define o que cada pessoa vê no menu e o que pode alterar.

### Os três perfis e suas permissões (02:37)

*Tela: Cartela.*

São três perfis. O NOC acompanha a rede, assume e atualiza os chamados, pode delegá-los ao técnico de campo, agenda manutenções e importa a topologia. O técnico de campo vê apenas os chamados atribuídos ao técnico, atualiza o andamento e fecha o atendimento. Ele não vê os menus de administração nem o endereço IP dos equipamentos. O gestor cuida da administração: usuários, auditoria, coletores, destino dos avisos e backup. Ele pode delegar chamados, mas quem muda o andamento é o NOC ou o técnico.

### Encerrar a sessão (03:23)

*Tela: Dashboard (NOC).*

Para sair do sistema, use o botão Sair, aqui embaixo. Ele encerra a sessão no servidor, em todos os navegadores, e não apenas nesta aba. Por segurança, a sessão também expira sozinha depois de um tempo, que por padrão é de trinta minutos.

## 3. Conhecendo a interface

**O que você aprende:** Menu lateral, tema claro/escuro, atualização automática, indicadores do Dashboard, comparativo de correlação, Topologia (legenda e caixas), tela de equipamento e lista de Incidentes com filtro.

### Menu lateral (00:00)

*Tela: Dashboard (NOC).*

Vamos conhecer a interface. À esquerda fica o menu lateral, que acompanha você em todas as telas. No topo do menu aparece o nome do provedor. Uma mesma instalação do ProvNOC pode atender vários provedores, e cada um enxerga apenas a própria rede. O menu tem duas seções. Em Operação ficam as telas do dia a dia: Dashboard, Topologia, Incidentes e Manutenções. Em Administração ficam os cadastros e as configurações. O que aparece aqui depende do perfil: a Ana, do NOC, vê a importação de topologia, a coleta, as notificações e o backup. Só o gestor vê Usuários e perfis.

### Trocar o tema claro/escuro (00:59)

*Tela: Dashboard (NOC).*

Este botão alterna entre o tema claro e o tema escuro, útil em telões de NOC e no turno da noite. A escolha fica salva no navegador.

### Cabeçalho e atualização automática (01:11)

*Tela: Dashboard (NOC).*

No alto de cada tela ficam o título e uma linha com o horário da última atualização. As telas de operação se atualizam sozinhas a cada dez segundos, então não é preciso recarregar a página para ver mudanças.

### Os quatro indicadores (01:29)

*Tela: Dashboard (NOC).*

No Dashboard, a primeira linha mostra quatro indicadores. Equipamentos online: quantos equipamentos estão respondendo, do total cadastrado. Incidentes ativos: quantos chamados estão abertos agora. Como o ProvNOC abre um chamado por causa raiz, este número representa problemas, e não alertas. Clientes afetados: a soma dos clientes atrás dos equipamentos fora do ar, com a porcentagem da base. E Dependentes suprimidos: equipamentos que estão fora do ar apenas porque algo acima deles caiu. Eles não geram chamados próprios. As cores seguem um padrão em todo o sistema: verde é normal, âmbar pede atenção e vermelho indica problema.

### Comparativo com e sem correlação (02:26)

*Tela: Dashboard (NOC).*

Este cartão compara o volume de trabalho com e sem a correlação. No histórico desta rede, sete alertas de equipamentos fora do ar viraram apenas dois incidentes: setenta e um vírgula quatro por cento a menos para tratar.

### Incidentes recentes (02:44)

*Tela: Dashboard (NOC).*

Logo abaixo, a lista de incidentes recentes mostra os oito últimos chamados. Pelo link Ver todos, ou pelo menu Incidentes, chegamos à lista completa.

### Árvore da rede e legenda (02:58)

*Tela: Topologia (NOC).*

Agora a tela Topologia. Ela desenha a rede como uma árvore: cada equipamento aparece abaixo daquele do qual depende, que o sistema chama de pai. A legenda explica as cores: verde, online; o símbolo de falha em confirmação, quando o equipamento deixou de responder mas o sistema ainda está confirmando; vermelho, fora do ar e causa raiz; e laranja, suprimido, quando o pai está fora do ar.

### Ler uma caixa de equipamento (03:32)

*Tela: Topologia (NOC).*

Cada caixa mostra o nome do equipamento, o tipo, o número de clientes atendidos por ele e por tudo o que está abaixo, e o tempo de resposta do SNMP, quando há leitura. Por exemplo: a OLT-02 atende duzentos e quarenta clientes, distribuídos nas quatro CTOs logo abaixo dela.

### Grupo de simulação (laboratório) (03:57)

*Tela: Topologia (NOC).*

No alto, o perfil NOC tem o grupo de Simulação, que vamos usar no capítulo de monitoramento. Lembrando: ele só aparece em ambiente de laboratório.

### Abrir os detalhes de um equipamento (04:10)

*Tela: Topologia → Equipamento.*

Para ver os detalhes de um equipamento, clique no nome dele. Vamos abrir a OLT-02. Esta é a tela do equipamento. Vamos explorá-la em detalhes no próximo capítulo.

### Lista de chamados e filtro (04:26)

*Tela: Incidentes (NOC).*

Por fim, a tela Incidentes, que é a lista de chamados. No alto, à direita, fica o filtro. Ele mostra todos os chamados, só os ativos ou só os resolvidos. Com o filtro em Ativos, a lista fica vazia: não há nenhum chamado aberto agora. Vamos voltar para Todos.

### Contadores e colunas da tabela (04:53)

*Tela: Incidentes (NOC).*

Ao lado do título, os contadores mostram quantos chamados estão ativos e quantos já foram resolvidos. A tabela tem uma linha por chamado, com o código, a causa raiz, a prioridade, os clientes afetados, os dependentes suprimidos, o status e para quem o chamado está atribuído. Um detalhe importante: a lista não tem campo de busca por texto nem filtro por data. A navegação é feita pelo filtro de situação e pelos links entre as telas. Clicando em qualquer linha, abrimos o chamado. Faremos isso no capítulo sobre chamados.

## 4. Monitoramento de rede

**O que você aprende:** Ciclos de coleta, coletores remotos, histerese (3 falhas / 2 respostas), detalhes de um equipamento e o exemplo prático da OLT-02 fora do ar, com a diferença entre detectar, alertar, investigar e resolver.

### Como a coleta funciona (00:00)

*Tela: Coleta e coletores (NOC).*

Vamos entender como o ProvNOC monitora a rede. O trabalho é feito em ciclos de coleta: a cada ciclo, o sistema testa cada equipamento por ping e lê informações por SNMP. Esta tela, Coleta e coletores, mostra como a coleta está configurada. Em produção, a coleta automática fica ligada e roda um ciclo a cada sessenta segundos, por padrão. Neste ambiente de demonstração ela está desligada, e nós vamos avançar os ciclos manualmente.

### Coletores remotos (00:45)

*Tela: Coleta e coletores (NOC).*

Abaixo ficam os coletores remotos: pequenos agentes instalados dentro da rede do provedor, que medem os equipamentos de perto e enviam os resultados para a plataforma por HTTPS. Se um coletor fica três minutos sem enviar dados, ele aparece como sem sinal, e o Dashboard avisa. Isso é uma falha na coleta, e não na rede.

### Histerese: 3 falhas para cair, 2 respostas para voltar (01:13)

*Tela: Cartela.*

Uma regra importante evita alarmes falsos: um equipamento só é declarado fora do ar depois de três falhas seguidas, e só volta a ficar online depois de duas respostas seguidas. Isso se chama histerese. As CTOs são passivas, sem endereço IP, então o estado delas acompanha o equipamento acima.

### Identificação do equipamento (01:42)

*Tela: Equipamento OLT-02.*

Vamos ver o que o sistema sabe sobre um equipamento. Na tela da OLT-02, o cartão Identificação mostra o tipo, o estado atual e desde quando, o endereço IP, os clientes, o tempo ligado, chamado de uptime, e a interface de rede monitorada.

### Hierarquia: pai e filhos (02:03)

*Tela: Equipamento OLT-02.*

O cartão Hierarquia mostra o pai, o POP-A, e os filhos diretos: as quatro CTOs, com a quantidade de clientes de cada uma. Os nomes são links, então dá para navegar pela rede a partir daqui.

### Gráfico de tempo de resposta e interface (02:21)

*Tela: Equipamento OLT-02.*

Mais abaixo, o gráfico mostra o tempo de resposta do SNMP nas últimas sessenta medições. As barras azuis são leituras completas; as cinzas indicam que o equipamento respondeu ao ping, mas sem leitura SNMP; e as vermelhas, que não houve resposta. Abaixo do gráfico aparecem a última leitura, a média e a máxima, em milissegundos. E a faixa da interface monitorada mostra, em verde, as leituras em que a porta estava no ar. Se a interface cair com o equipamento ainda respondendo ao ping, o ProvNOC também abre um chamado, do tipo interface caída.

### Exemplo prático: a OLT-02 para de responder (03:09)

*Tela: Cartela.*

Agora, um exemplo prático. Vamos simular que a OLT-02 parou de responder, por exemplo por um rompimento de fibra ou por uma queda de energia no POP.

### Injetar a falha simulada (03:25)

*Tela: Topologia (NOC).*

Na Topologia, no grupo Simulação, o equipamento escolhido é a OLT-02. Clicamos em Injetar falha. A partir de agora, a OLT-02 e tudo o que depende dela deixam de responder aos testes. Repare que nada mudou na árvore. O sistema só percebe a falha quando roda um ciclo de coleta.

### Avançar ciclos: falha 1/3, 2/3 e confirmação (03:52)

*Tela: Topologia (NOC).*

Vamos avançar um ciclo. As caixas da OLT-02 e das CTOs abaixo dela agora indicam falha 1/3: os equipamentos não responderam, mas o sistema ainda está confirmando. Ainda não há chamado. Segundo ciclo: falha 2/3. Terceiro ciclo: a falha está confirmada. A OLT-02 fica vermelha, marcada como causa raiz, e as quatro CTOs ficam laranja, como suprimidas, porque o pai delas está fora do ar. É aqui que entra a correlação: em vez de cinco alertas independentes, o ProvNOC abriu um único chamado, apontando a OLT-02.

### Indicadores depois da falha (04:44)

*Tela: Dashboard (NOC).*

No Dashboard, os indicadores mudaram: treze de dezoito equipamentos online, um incidente ativo, duzentos e quarenta clientes afetados, ou trinta por cento da base, e quatro dependentes suprimidos. E o novo chamado, INC-0003, aparece no topo da lista de incidentes recentes, com prioridade Crítica.

### Estado fora do ar e incidente ativo (05:11)

*Tela: Equipamento OLT-02.*

Na tela da OLT-02, o estado agora é Fora do ar, e há um aviso com o link do incidente ativo. No gráfico, as últimas barras estão vermelhas: sem resposta.

### Detectar, alertar, investigar e resolver (05:26)

*Tela: Cartela.*

Vale separar quatro etapas. Detectar a falha é trabalho do sistema: a coleta testa os equipamentos e confirma a falha depois de três tentativas. Alertar também é automático: o ProvNOC registra o alerta, abre o chamado pela causa raiz e coloca um aviso na fila de envio por Telegram e e-mail. Investigar a causa é trabalho da equipe, apoiada pelas informações do sistema: a topologia, o estado do equipamento pai, as medições e a linha do tempo. E resolver o problema depende de ação humana, em campo. O ProvNOC não executa reparos nem comandos nos equipamentos: ele confirma quando o equipamento volta e registra tudo no chamado.

## 5. Gerenciamento de chamados

**O que você aprende:** Como os chamados são abertos, campos calculados, prioridade, tela do chamado, fluxo de status, assumir e delegar, o caso do cliente sem internet e o trabalho do técnico de campo.

### Como os chamados são abertos (00:00)

*Tela: Incidentes (NOC).*

Neste capítulo, vamos ver o módulo de chamados, que no ProvNOC se chamam incidentes. Primeiro, uma característica importante: no ProvNOC, os chamados são abertos automaticamente pela correlação, sempre que uma falha de rede é confirmada. Não existe um botão para abrir um chamado manualmente, nem campos de categoria ou de descrição livre. Por isso, o sistema já preenche sozinho as informações do chamado: o código, o equipamento causador, o impacto e a prioridade.

### Chamado da OLT-02 na lista (00:46)

*Tela: Incidentes (NOC).*

Na lista de incidentes, o chamado da OLT-02 está no topo, com status Aberto. A prioridade é calculada pelo número de clientes afetados: duzentos clientes ou mais, Crítica; de cinquenta a cento e noventa e nove, Alta; e abaixo de cinquenta, Baixa. Vamos abrir o chamado clicando na linha.

### Cabeçalho e etiquetas (01:13)

*Tela: Chamado INC-0003.*

No título aparecem o código, INC-0003, e o equipamento causador, a OLT-02, com a data e a hora de abertura. Logo abaixo, as etiquetas resumem o chamado: o status, a prioridade, os clientes afetados e para quem ele está atribuído. Todo chamado novo é atribuído ao perfil NOC.

### Causa raiz, impacto e suprimidos (01:39)

*Tela: Chamado INC-0003.*

O cartão Causa raiz mostra o equipamento, o tipo e o pai, com o estado do pai. Aqui o pai, POP-A, está online: sinal de que o problema está na própria OLT-02 ou no enlace entre ela e o POP. O cartão Impacto repete o status e a prioridade e mostra os clientes, os equipamentos afetados e quando o chamado foi resolvido. Em Alertas suprimidos estão as CTOs que caíram junto. Elas não abriram chamados próprios.

### Linha do tempo e ações (02:15)

*Tela: Chamado INC-0003.*

No fim da página fica a Linha do tempo: o histórico do chamado, com data, hora e autor de cada registro. O sistema anotou a causa raiz, os dependentes suprimidos, a abertura com a prioridade e a atribuição ao NOC. O cartão Ações mostra apenas as ações permitidas para o seu perfil e para o status atual do chamado.

### Fluxo de status do chamado (02:42)

*Tela: Cartela.*

O andamento segue estes status. Aberto: chamado novo. Em atendimento: alguém assumiu. Aguardando: o trabalho está parado à espera de algo, como uma peça ou o acesso ao local. Resolvido: o equipamento voltou a funcionar. E Fechado: o atendimento foi encerrado. Um chamado resolvido ainda pode voltar para Em atendimento, se o problema não estiver de fato corrigido.

### NOC assume o chamado (03:19)

*Tela: Chamado INC-0003.*

Como operadora do NOC, a Ana clica em Assumir, em atendimento. O status muda para Em atendimento, e a linha do tempo registra a alteração, com o nome de usuário de quem fez.

### Delegar ao técnico de campo (03:34)

*Tela: Chamado INC-0003.*

Como o reparo exige ida a campo, a Ana usa o botão Atribuir a Técnico de campo. O chamado passa a aparecer para o perfil Técnico de campo, e a atribuição também entra na linha do tempo. A atribuição é feita por perfil, NOC ou técnico de campo, e não para uma pessoa específica. Também não há campo para escrever observações: o registro do chamado é formado pelas mudanças de status e de atribuição, que o sistema anota automaticamente.

### Exemplo: cliente liga sem internet (04:10)

*Tela: Cartela.*

Agora, um exemplo do dia a dia: um cliente liga dizendo que está sem internet. Como o ProvNOC ajuda o atendente? Primeiro, um esclarecimento: o ProvNOC não cadastra clientes individuais nem registra a ligação do cliente. Ele guarda apenas quantos clientes há em cada CTO. O registro do atendimento ao cliente continua no sistema de gestão do provedor.

### Localizar a CTO do cliente (04:46)

*Tela: Topologia (NOC).*

O que o atendente pode fazer é consultar a situação da rede. Pelo sistema de gestão, ele descobre em qual caixa o cliente está ligado: digamos, a CTO-06. Na Topologia, a CTO-06 está laranja, suprimida, logo abaixo da OLT-02, que está fora do ar. Então o problema do cliente faz parte de uma falha já conhecida, o chamado INC-0003, que está em atendimento. O atendente pode informar que há uma falha na região e que a equipe já está trabalhando nela. Se a CTO do cliente estivesse verde, com toda a cadeia acima online, a falha provavelmente seria individual, na casa do cliente ou no cabo até ela. Esse tipo de problema fica fora do monitoramento do ProvNOC e deve ser registrado no sistema de atendimento do provedor.

### Trocar de usuário: Ana sai, Tiago entra (05:49)

*Tela: Login (técnico).*

Agora, o lado do técnico de campo. A Ana sai do sistema, e o Tiago, técnico, entra com o usuário dele.

### Menu reduzido do técnico (06:09)

*Tela: Dashboard (técnico).*

Repare que o menu do técnico é menor: só a seção Operação. Não há telas de administração.

### Chamados visíveis ao técnico (06:19)

*Tela: Incidentes (técnico).*

Na lista de incidentes, o Tiago vê o chamado da OLT-02, porque ele foi atribuído ao técnico de campo. Os chamados que continuam com o NOC não aparecem para ele. No chamado, as ações do técnico são Marcar como aguardando e Resolver.

### Aguardando e de volta ao atendimento (06:39)

*Tela: Chamado INC-0003 (técnico).*

Suponha que o Tiago chegou ao POP e precisa esperar a liberação do acesso ao local. Ele marca o chamado como Aguardando. Com o acesso liberado, ele volta o chamado para Em atendimento.

### Tentar resolver com o equipamento fora do ar (06:56)

*Tela: Chamado INC-0003 (técnico).*

E se o técnico tentar resolver o chamado antes de o equipamento voltar? Vamos clicar em Resolver. O sistema recusa: a OLT-02 ainda está fora do ar. Um chamado só pode ser resolvido quando a causa raiz volta a responder. Isso evita encerrar um problema que ainda não foi corrigido.

### IP restrito ao NOC e ao gestor (07:22)

*Tela: Equipamento OLT-02 (técnico).*

Na tela do equipamento, o técnico vê o estado e as medições, mas o endereço IP aparece como restrito ao NOC e ao gestor. No próximo capítulo, vamos acompanhar a investigação e a resolução dessa falha até o encerramento do chamado.

## 6. Investigação e resolução de problemas

**O que você aprende:** Roteiro de investigação em sete passos, do aviso ao fechamento: o que o sistema faz sozinho e o que depende da equipe, com o reparo e a resolução automática do chamado.

### Tiago sai; Ana volta a entrar (00:00)

*Tela: Login (NOC).*

Este capítulo junta as peças em um roteiro de investigação, passo a passo, sempre separando o que o sistema faz do que depende da equipe. Como quem coordena a investigação é o NOC, o Tiago sai e a Ana volta a entrar.

### Passo 1: tomar conhecimento (00:29)

*Tela: Dashboard (NOC).*

Passo um: tomar conhecimento. O sistema percebe a falha sozinho e mostra no Dashboard e nas listas, que se atualizam a cada dez segundos.

### Passo 1: o aviso de chamado aberto (00:42)

*Tela: Notificações (NOC).*

Ao mesmo tempo, o sistema coloca um aviso na fila de notificações. Com o Telegram ou o e-mail configurados, a equipe recebe a mensagem de chamado aberto, com a causa raiz, a prioridade e os clientes afetados. Neste ambiente de teste não há canal configurado nem envio automático, então o aviso aparece aqui, na fila.

### Passos 2 e 3: consultar e identificar (01:10)

*Tela: Chamado INC-0003 (NOC).*

Passo dois: consultar as informações. No chamado, a equipe vê o equipamento causador, o impacto e os equipamentos que caíram junto. Passo três: identificar o ponto da falha. O pai da OLT-02, o POP-A, está online. Então a falha está na OLT-02 ou no enlace entre ela e o POP. Esse raciocínio é da equipe; o sistema fornece os dados.

### Passo 3: desde quando está fora do ar (01:43)

*Tela: Equipamento OLT-02 (NOC).*

Na tela do equipamento, o horário ao lado do estado mostra desde quando a OLT-02 está fora do ar, e o gráfico mostra o momento em que as respostas pararam. Quando um equipamento volta, o sistema também avisa nesta tela se o uptime diminuiu, o que indica que ele reiniciou.

### Passos 4 e 5: consultar e acompanhar (02:06)

*Tela: Chamado INC-0003 (NOC).*

Passo quatro: registrar ou consultar o chamado. Ele já foi aberto pelo sistema; não é preciso cadastrar nada. A equipe consulta o chamado existente e atua sobre ele. Passo cinco: acompanhar o atendimento. A linha do tempo mostra cada passo: quem assumiu, quando foi atribuído ao técnico, quando ficou aguardando e quando voltou ao atendimento.

### Passo 6: registrar as ações (limitação) (02:37)

*Tela: Chamado INC-0003 (NOC).*

Passo seis: registrar as ações executadas. Aqui há uma limitação: o ProvNOC não tem campo de observações nem de procedimentos. O que fica registrado são as mudanças de status e de atribuição, com autor e horário. Os detalhes técnicos do reparo, como a fibra emendada ou a placa trocada, precisam ser anotados em outro lugar, como o sistema de ordens de serviço do provedor.

### O reparo (simulado) e a volta do equipamento (03:12)

*Tela: Topologia (NOC).*

Agora, o reparo. Em campo, o técnico emendou a fibra. Na simulação, representamos isso com o botão Reparar falha, que só o perfil NOC tem. No próximo ciclo, a OLT-02 responde de novo, mas ainda não volta a ficar online: a histerese exige duas respostas seguidas. No segundo ciclo, a OLT-02 e as CTOs voltam a ficar verdes.

### Resolução automática (03:45)

*Tela: Chamado INC-0003 (NOC).*

No chamado, o sistema mudou o status para Resolvido sozinho e anotou na linha do tempo que a OLT-02 voltou a responder, e que o incidente aguarda a confirmação do técnico. Um aviso de chamado resolvido também vai para a fila. Se o mesmo equipamento cair de novo em até trinta minutos, antes de o técnico fechar o chamado, o sistema reabre o mesmo chamado em vez de abrir outro. Na terceira reabertura, ele marca o chamado como oscilando e para de enviar avisos a cada queda.

### Passo 7: o técnico fecha o chamado (04:24)

*Tela: Chamado INC-0003 (técnico).*

Passo sete: documentar a conclusão. Quem confirma o encerramento é o técnico. O Tiago entra no sistema... ... abre o chamado e clica em Fechar. O chamado fica com o status Fechado, e a linha do tempo guarda o histórico completo, do primeiro alerta ao encerramento.

### O que é do sistema e o que é da equipe (04:59)

*Tela: Cartela.*

Resumindo: o sistema coleta, confirma a falha, encontra a causa raiz, calcula o impacto, abre e resolve o chamado e enfileira os avisos. A equipe investiga, vai a campo, faz o reparo, atualiza o andamento e fecha o chamado. E o atendimento ao cliente e as anotações técnicas do reparo ficam em outros sistemas do provedor.

## 7. Painel administrativo

**O que você aprende:** Usuários e perfis, auditoria, importação de topologia (analisar, confirmar, desfazer), coletores remotos, notificações, manutenções programadas, backup e Minha conta.

### Tiago sai; Carla entra (00:00)

*Tela: Login (gestor).*

O painel administrativo é usado principalmente pelo gestor. Vamos sair e entrar como Carla, gestora do provedor. O Tiago sai do sistema e a Carla entra.

### Menu completo de administração (00:27)

*Tela: Dashboard (gestor).*

O menu da gestora tem a seção Administração completa: Importar topologia, Coleta e coletores, Notificações, Backup e Usuários e perfis.

### Cadastrar um novo usuário (00:41)

*Tela: Usuários e perfis.*

Em Usuários e perfis, o gestor cadastra as pessoas que vão usar o sistema. No campo Usuário, digite o nome de acesso: de três a trinta caracteres, com letras minúsculas, números, ponto, sublinhado ou hífen. Em Nome, o nome como deve aparecer no sistema. Em Senha, uma senha inicial com pelo menos doze caracteres. Ela não é mostrada depois: repasse à pessoa por um canal seguro e peça que ela troque no primeiro acesso. Em Perfil, escolha NOC, Técnico de campo ou Gestor. Clicando em Criar usuário, a pessoa aparece na tabela de usuários.

### Tabela de usuários e ações (01:30)

*Tela: Usuários e perfis.*

A tabela mostra o usuário, o nome, o perfil, se a conta está ativa, se a verificação em duas etapas está ligada e o último acesso. O perfil pode ser trocado direto na tabela, por esta lista. A mudança vale na hora. Nos botões da linha, o gestor pode redefinir a senha de quem esqueceu, o que também desbloqueia a conta e encerra as sessões abertas da pessoa; e pode desativar a conta, que deixa de entrar no sistema sem perder o histórico. Para quem ativou a verificação em duas etapas e perdeu o celular, aparece também o botão Remover 2FA.

### Log de auditoria (02:18)

*Tela: Usuários e perfis.*

Mais abaixo fica o Log de auditoria, com os últimos cinquenta registros: quem fez o quê, quando e de qual endereço. Ali estão, por exemplo, a criação do usuário que acabamos de fazer, as mudanças de status e de atribuição dos chamados, as ações de simulação e a tentativa de login com senha errada do início do vídeo.

### Formato do CSV e origens (02:45)

*Tela: Importar topologia.*

Em Importar topologia, o gestor ou o NOC cadastram os equipamentos em massa. O formato principal é uma planilha CSV, com as colunas nome, tipo e pai, e, se quiser, IP, clientes e pai reserva, que é o segundo caminho em uma rede em anel. Você pode escolher um arquivo, colar o conteúdo na caixa de texto ou usar o exemplo. Este painel atualiza o número de clientes por CTO a partir do relatório exportado pelo ERP, sem guardar nomes, CPF ou endereços. Os botões Buscar do Zabbix e Sugerir pelo LLDP aparecem quando essas integrações estão configuradas. Neste ambiente elas não estão.

### Exemplo → Analisar → Confirmar (03:36)

*Tela: Importar topologia.*

Vamos usar o exemplo: uma OLT-04 ligada ao POP-B, com duas CTOs. Clicando em Analisar, o sistema confere o arquivo antes de gravar qualquer coisa. A análise mostra o que será criado, atualizado ou mantido, e aponta erros linha por linha. Se houver erro, nada é gravado. Está tudo certo, então clicamos em Confirmar importação. O sistema grava tudo de uma vez e nos leva para a topologia.

### Equipamentos importados na árvore (04:13)

*Tela: Topologia (gestor).*

A OLT-04 e as duas CTOs já aparecem na árvore, abaixo do POP-B.

### Desfazer a importação (04:20)

*Tela: Importar topologia.*

Se algo saiu errado, a importação mais recente pode ser desfeita. Em Importações recentes, clicamos em Desfazer e confirmamos. Os equipamentos criados são apagados e os valores anteriores voltam.

### Registrar um coletor remoto (04:39)

*Tela: Coleta e coletores (gestor).*

Em Coleta e coletores, o gestor registra os coletores remotos. Basta dar um nome, como o do POP onde o agente vai ficar, e clicar em Registrar coletor.

### Token mostrado uma única vez (borrado no vídeo) (04:53)

*Tela: Coleta e coletores (gestor).*

O sistema mostra o token de acesso do coletor e as linhas prontas para o arquivo de configuração do agente. Por segurança, o token está borrado neste vídeo. Ele aparece uma única vez: o banco guarda apenas o hash, uma espécie de impressão digital do token. Quem perder o token revoga o coletor e registra outro. Na tabela, cada coletor aparece com a situação, o último sinal e o último IP. Se um coletor for perdido ou comprometido, o botão Revogar invalida o token na hora.

### Canais e destino dos avisos (05:35)

*Tela: Notificações (gestor).*

Em Notificações ficam os avisos por Telegram e e-mail: chamado aberto, resolvido e reaberto, equipamento oscilando, coletor sem sinal e de volta, e backup que falhou. O robô do Telegram e o servidor de e-mail são configurados no servidor da plataforma, pelo administrador. Neste ambiente de demonstração eles não estão configurados, por isso aparecem como indisponíveis. Cada provedor define para onde vão os seus avisos: em Alterar destino, informe o número do chat do grupo do NOC no Telegram e até cinco e-mails da equipe. Depois, o botão Enviar teste confere se a mensagem chega. Abaixo, o histórico mostra cada aviso e o resultado do envio.

### Agendar uma janela de manutenção (06:30)

*Tela: Manutenções (gestor).*

No menu Operação, a tela Manutenções serve para agendar trabalhos planejados. Durante a janela, o equipamento e tudo o que está abaixo dele não abrem chamado nem mandam aviso, mas a coleta continua registrando tudo. Escolhemos o equipamento, a OLT-03. Deixamos o início vazio, o que significa agora, mantemos a duração de duas horas e informamos o motivo: troca da placa PON. Clicando em Agendar, a janela aparece como Em andamento. Uma janela pode durar até setenta e duas horas e ser agendada com até noventa dias de antecedência.

### Marca “em manutenção” (07:16)

*Tela: Topologia (gestor).*

Na Topologia, a OLT-03 mostra a marca em manutenção. Terminado o trabalho, o botão Encerrar agora finaliza a janela. Se ela ainda não tivesse começado, o botão seria Cancelar. As duas ações ficam na auditoria.

### Último backup e backup na hora (07:38)

*Tela: Backup (gestor).*

Em Backup, a gestão da plataforma acompanha as cópias do banco de dados. O cartão mostra o último backup, quem fez e o conteúdo. O botão Fazer backup agora gera uma cópia na hora. Neste ambiente, cada backup também é restaurado em um banco temporário e conferido tabela por tabela, para garantir que a cópia funciona. O backup automático e a quantidade de cópias guardadas são definidos no servidor. A restauração só é feita pelo terminal, em um banco novo e vazio, para ninguém sobrescrever o banco em uso com um clique.

### Telas só da plataforma (08:22)

*Tela: Backup (gestor).*

O Backup aparece apenas para quem pertence ao provedor que hospeda a plataforma. Os outros provedores atendidos pela mesma instalação não veem esta tela.

### Trocar senha e verificação em duas etapas (08:35)

*Tela: Minha conta.*

Por fim, a tela Minha conta, que qualquer usuário abre clicando no próprio nome, no canto inferior esquerdo. Aqui cada pessoa troca a própria senha: informa a atual, a nova, com pelo menos doze caracteres, e repete a nova. Ao trocar, as outras sessões abertas com a conta são encerradas. E aqui se ativa a verificação em duas etapas. Depois de confirmar a senha, o sistema mostra um QR code para ler com um aplicativo autenticador, como o Google Authenticator ou o Microsoft Authenticator, e pede um código para confirmar. Na ativação, aparecem oito códigos de recuperação, para usar se o celular for perdido. Algumas configurações não têm tela e ficam no servidor: o intervalo da coleta, as credenciais SNMP, a retenção das medições, o robô do Telegram e o servidor de e-mail. O cadastro de novos provedores também é feito pelo terminal.

## 8. Relatórios, indicadores e histórico

**O que você aprende:** Indicadores disponíveis, consulta de chamados anteriores, linha do tempo, qualidade do equipamento, auditoria e histórico de avisos, com as limitações de relatórios.

### O que existe (e o que não existe) de relatórios (00:00)

*Tela: Dashboard (gestor).*

O ProvNOC não tem um módulo de relatórios com exportação para planilha ou PDF, nem filtros por período. Os indicadores e o histórico ficam nas próprias telas, e é isso que vamos ver.

### Comparativo com e sem correlação (00:22)

*Tela: Dashboard (gestor).*

O principal indicador está no Dashboard: a comparação com e sem correlação. Agora, o histórico tem doze alertas de equipamentos fora do ar, tratados em apenas três incidentes. A barra vermelha representa os alertas que o NOC teria de tratar um a um sem correlação; a verde, os incidentes que de fato precisaram ser tratados. A redução foi de setenta e cinco por cento.

### Consultar chamados anteriores (00:55)

*Tela: Incidentes (gestor).*

Para consultar chamados anteriores, use a tela Incidentes com o filtro Resolvidos. Ele mostra os chamados resolvidos, fechados e unidos a outros.

### Histórico de um chamado antigo (01:09)

*Tela: Chamado INC-0002.*

Vamos abrir o INC-0002, uma queda do POP-B. Esse chamado afetou trezentos e dez clientes, com cinco equipamentos suprimidos. A linha do tempo mostra o horário de cada etapa, da abertura ao fechamento pelo técnico, o que permite calcular quanto tempo a rede ficou fora e quanto tempo levou o atendimento.

### Qualidade do equipamento (01:36)

*Tela: Equipamento OLT-02 (gestor).*

Para acompanhar a qualidade de um equipamento, a tela do equipamento mostra as últimas sessenta medições, com a última, a média e a máxima do tempo de resposta, e a quantidade de medições sem resposta.

### Auditoria como histórico de ações (01:52)

*Tela: Usuários e perfis (gestor).*

O Log de auditoria, em Usuários e perfis, funciona como o histórico das ações das pessoas no sistema.

### Histórico de avisos (02:02)

*Tela: Notificações (gestor).*

E o histórico de Notificações mostra os últimos trinta avisos e o resultado de cada envio. Para relatórios mais elaborados, os dados estão no banco PostgreSQL e na API do sistema, e podem ser consultados por ferramentas externas. Essa integração, porém, não faz parte da interface.

## 9. Demonstração prática completa

**O que você aprende:** Cenário completo com o POP-A sem energia: detecção, correlação, chamado, delegação, trabalho do técnico, volta do equipamento e fechamento.

### Carla sai; Ana entra (00:00)

*Tela: Login (NOC).*

Agora, uma demonstração completa, do início ao fim, juntando os módulos. O cenário: no meio do expediente, o POP-A, que atende quatrocentos e noventa clientes, perde a alimentação de energia. A gestora sai, e a operadora Ana entra no sistema.

### Falha no POP-A (simulada) e confirmação em 3 ciclos (00:33)

*Tela: Topologia (NOC).*

Na simulação, escolhemos o POP-A e injetamos a falha. Os ciclos de coleta rodam: primeira falha... segunda... e terceira. Falha confirmada. A árvore mostra o POP-A em vermelho, como causa raiz, e todo o ramo abaixo dele em laranja: duas OLTs e oito CTOs suprimidas.

### Impacto: 11 equipamentos, 1 chamado (01:02)

*Tela: Dashboard (NOC).*

No Dashboard: sete de dezoito equipamentos online, um incidente ativo e quatrocentos e noventa clientes afetados, sessenta e um por cento da base. Onze equipamentos caíram, mas há um único chamado.

### Abrir, assumir e delegar (01:19)

*Tela: Chamado INC-0004 (NOC).*

A Ana abre o chamado, INC-0004, prioridade Crítica. A causa raiz é o POP-A, e o pai dele, o Backbone, está online. Os dez equipamentos suprimidos estão listados. Ela assume o chamado e o atribui ao técnico de campo, que vai até o POP.

### Técnico assume o trabalho em campo (01:42)

*Tela: Chamado INC-0004 (técnico).*

A Ana sai, e o Tiago, técnico, entra e encontra o chamado na lista. Ele abre o chamado do POP-A. No POP, ele encontra o nobreak desligado e precisa esperar uma bateria de reposição: marca o chamado como Aguardando. Com a bateria instalada, ele volta o chamado para Em atendimento e religa o equipamento.

### O equipamento volta: o chamado se atualiza sozinho (02:21)

*Tela: Chamado INC-0004 (técnico).*

Enquanto isso, a coleta continua. Nos bastidores, a simulação representa o religamento do POP-A, como aconteceria de verdade. Em poucos segundos, sem recarregar a página, o chamado na tela do Tiago muda para Resolvido.

### Fechar o chamado (02:42)

*Tela: Chamado INC-0004 (técnico).*

O Tiago confere que o ramo voltou e fecha o chamado. A linha do tempo conta a história completa: a causa raiz, os dez dependentes suprimidos, a abertura com prioridade Crítica, a atribuição, as idas e vindas do status, a volta do equipamento e o fechamento.

### Rede normalizada (03:05)

*Tela: Topologia (técnico).*

Na topologia, toda a rede está verde de novo. Repare no que foi automático e no que foi humano. A detecção, a correlação, o cálculo do impacto, a abertura e a resolução do chamado foram feitos pelo sistema. A investigação, o reparo e o fechamento foram feitos pela equipe.

## 10. Encerramento

**O que você aprende:** Recapitulação, benefícios, limitações atuais e orientações para praticar.

### Recapitulação dos módulos (00:00)

*Tela: Cartela.*

Neste tutorial, você viu o acesso e os perfis, a interface, o monitoramento com a topologia, os chamados abertos pela correlação, a investigação e a resolução de falhas, a administração, os indicadores e uma demonstração completa. Os módulos se complementam: a topologia dá sentido ao monitoramento, o monitoramento abre os chamados, e os chamados registram o atendimento até o fim.

### Benefícios operacionais (00:32)

*Tela: Cartela.*

Os benefícios para a operação são: menos ruído, com um chamado por causa raiz; prioridade definida pelo impacto real nos clientes; histórico e auditoria de cada ação; e avisos automáticos para a equipe.

### Limitações atuais (00:49)

*Tela: Cartela.*

E lembre-se das limitações atuais: o ProvNOC não abre chamados manualmente, não guarda observações escritas, atribui chamados por perfil e não gera relatórios exportáveis.

### Como praticar (01:05)

*Tela: Cartela.*

Para praticar, peça ao administrador um ambiente de laboratório com a simulação ligada. Como NOC, injete uma falha, avance três ciclos e acompanhe o chamado. Como técnico, atualize o status e feche o atendimento. E use o guia rápido que acompanha este vídeo. Obrigado por assistir. Bom trabalho com o ProvNOC!
