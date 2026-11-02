# Roteiro da narração

Texto completo falado no tutorial, por capítulo, com o tempo de cada frase. **Vídeo** é o tempo no vídeo completo; **Ep.** é o tempo dentro do episódio do capítulo.
Duração total: 50:17.

## 1. Apresentação do ProvNOC

Episódio: `01 - Apresentação do ProvNOC.mp4` · duração 03:52 · começa em 00:00 no vídeo completo.

| Vídeo | Ep. | Narração |
|---|---|---|
| 00:01 | 00:01 | Olá! |
| 00:03 | 00:03 | Este é o tutorial completo do ProvNOC, um sistema de monitoramento de rede e gerenciamento de chamados para provedores de internet. |
| 00:14 | 00:14 | Ao longo do vídeo, você vai ver a interface real do sistema, do primeiro acesso até o encerramento de um atendimento. |
| 00:28 | 00:28 | O ProvNOC reúne, em um só lugar, três coisas que costumam ficar separadas na rotina de um provedor: o monitoramento dos equipamentos, o desenho da rede, que chamamos de topologia, e os chamados técnicos. |
| 00:45 | 00:45 | A proposta está resumida aqui: da falha ao chamado em um único fluxo. |
| 00:51 | 00:51 | O problema que ele resolve é conhecido de quem trabalha em um centro de operações de rede, o NOC. |
| 00:59 | 00:59 | Quando um equipamento importante cai, todos os equipamentos que dependem dele também param de responder, e o monitoramento tradicional dispara uma enxurrada de alertas ao mesmo tempo. |
| 01:13 | 01:13 | O ProvNOC usa a topologia para encontrar a causa raiz: em vez de dezenas de alertas, a equipe recebe um único chamado, apontando o equipamento que realmente falhou. |
| 01:26 | 01:26 | Ele também calcula o impacto: quantos clientes estão atrás do ramo que caiu. |
| 01:33 | 01:33 | A partir desse número, o sistema define a prioridade do chamado. |
| 01:39 | 01:39 | A coleta é feita por ICMP, o conhecido ping, e por SNMP, o protocolo usado para ler informações dos equipamentos. |
| 01:50 | 01:50 | Ela pode rodar na própria plataforma ou em um coletor instalado dentro da rede do provedor. |
| 01:58 | 01:58 | O sistema foi pensado para três perfis de pessoas: o operador do NOC, que acompanha a rede e coordena o atendimento; o técnico de campo, que vai até o equipamento; e o gestor, que administra usuários, cadastros e configurações. |
| 02:17 | 02:17 | Por dentro, o ProvNOC tem uma interface web, que você abre no navegador; uma API em Python, que aplica as regras e as permissões de cada perfil; e um banco de dados PostgreSQL, onde ficam os equipamentos, as medições, os chamados e o registro de auditoria. |
| 02:38 | 02:38 | Em volta disso há a coleta por ICMP e SNMP, os avisos por Telegram e e-mail, e a importação da topologia por planilha CSV, pelo Zabbix, pelo protocolo LLDP ou pelo relatório do sistema de gestão do provedor, o ERP. |
| 02:58 | 02:58 | Uma observação importante: este vídeo foi gravado em um ambiente de demonstração, com dados fictícios. |
| 03:07 | 03:07 | A rede de exemplo tem um roteador de borda, chamado Backbone; dois pontos de presença, os POPs; três OLTs, que são os concentradores da fibra óptica; e doze CTOs, as caixas de atendimento que chegam até os clientes. |
| 03:25 | 03:25 | Ao todo, oitocentos clientes. |
| 03:29 | 03:29 | As falhas que você vai ver foram provocadas pelos botões de simulação do sistema, que existem apenas em ambiente de laboratório. |
| 03:39 | 03:39 | Em produção, esses botões ficam desligados, e quem detecta as falhas é a coleta real. |
| 03:47 | 03:47 | Vamos começar pelo acesso ao sistema. |

## 2. Acesso ao sistema

Episódio: `02 - Acesso ao sistema.mp4` · duração 03:45 · começa em 03:52 no vídeo completo.

| Vídeo | Ep. | Narração |
|---|---|---|
| 03:58 | 00:06 | Para acessar o ProvNOC, abra no navegador o endereço informado pelo administrador do sistema. |
| 04:06 | 00:14 | Em produção, esse endereço usa HTTPS, a conexão segura. |
| 04:13 | 00:21 | À direita fica o formulário de entrada. |
| 04:16 | 00:24 | O ProvNOC não tem cadastro aberto: quem cria os usuários é o gestor, que repassa o nome de usuário e a senha para cada pessoa. |
| 04:27 | 00:35 | No campo Usuário, digite o seu nome de usuário. |
| 04:32 | 00:40 | Aqui, vamos entrar como Ana, operadora do NOC. |
| 04:37 | 00:45 | No campo Senha, digite a sua senha. |
| 04:41 | 00:49 | Para mostrar o que acontece em caso de erro, vamos digitar uma senha errada de propósito e clicar em Entrar. |
| 04:50 | 00:58 | O sistema responde com a mensagem: usuário ou senha inválidos. |
| 04:56 | 01:04 | Ele não diz qual dos dois está errado, para não ajudar quem tenta adivinhar contas. |
| 05:03 | 01:11 | As tentativas ficam registradas. |
| 05:07 | 01:15 | Depois de cinco erros seguidos, a conta é bloqueada por quinze minutos, e muitas falhas vindas do mesmo endereço de rede também são bloqueadas. |
| 05:18 | 01:26 | Se você esquecer a senha ou tiver a conta bloqueada, não há recuperação por e-mail: peça ao gestor para redefinir a sua senha. |
| 05:28 | 01:36 | Agora, a senha correta. |
| 05:32 | 01:40 | O botão Mostrar, ao lado do campo, exibe o que foi digitado, para conferir antes de entrar. |
| 05:40 | 01:48 | Por fim, clique em Entrar. |
| 05:44 | 01:52 | Pronto: entramos no sistema. |
| 05:47 | 01:55 | A primeira tela é sempre o Dashboard, a visão geral da rede. |
| 05:53 | 02:01 | Se a pessoa tiver ativado a verificação em duas etapas, existe um passo a mais antes desta tela: o sistema pede o código de seis dígitos gerado por um aplicativo autenticador no celular. |
| 06:08 | 02:16 | Vamos ver como ativar isso no capítulo de administração. |
| 06:13 | 02:21 | No canto inferior esquerdo aparecem o nome de quem está conectado e o perfil de acesso. |
| 06:20 | 02:28 | A Ana tem o perfil NOC. |
| 06:23 | 02:31 | O perfil define o que cada pessoa vê no menu e o que pode alterar. |
| 06:30 | 02:38 | São três perfis. |
| 06:32 | 02:40 | O NOC acompanha a rede, assume e atualiza os chamados, pode delegá-los ao técnico de campo, agenda manutenções e importa a topologia. |
| 06:44 | 02:52 | O técnico de campo vê apenas os chamados atribuídos ao técnico, atualiza o andamento e fecha o atendimento. |
| 06:53 | 03:00 | Ele não vê os menus de administração nem o endereço IP dos equipamentos. |
| 06:59 | 03:07 | O gestor cuida da administração: usuários, auditoria, coletores, destino dos avisos e backup. |
| 07:08 | 03:16 | Ele pode delegar chamados, mas quem muda o andamento é o NOC ou o técnico. |
| 07:15 | 03:23 | Para sair do sistema, use o botão Sair, aqui embaixo. |
| 07:21 | 03:29 | Ele encerra a sessão no servidor, em todos os navegadores, e não apenas nesta aba. |
| 07:28 | 03:36 | Por segurança, a sessão também expira sozinha depois de um tempo, que por padrão é de trinta minutos. |

## 3. Conhecendo a interface

Episódio: `03 - Conhecendo a interface.mp4` · duração 05:40 · começa em 07:37 no vídeo completo.

| Vídeo | Ep. | Narração |
|---|---|---|
| 07:42 | 00:05 | Vamos conhecer a interface. À esquerda fica o menu lateral, que acompanha você em todas as telas. |
| 07:51 | 00:14 | No topo do menu aparece o nome do provedor. |
| 07:55 | 00:18 | Uma mesma instalação do ProvNOC pode atender vários provedores, e cada um enxerga apenas a própria rede. |
| 08:05 | 00:28 | O menu tem duas seções. |
| 08:07 | 00:31 | Em Operação ficam as telas do dia a dia: |
| 08:12 | 00:35 | Dashboard, Topologia, Incidentes e Manutenções. |
| 08:17 | 00:40 | Em Administração ficam os cadastros e as configurações. |
| 08:22 | 00:45 | O que aparece aqui depende do perfil: a Ana, do NOC, vê a importação de topologia, a coleta, as notificações e o backup. |
| 08:32 | 00:56 | Só o gestor vê Usuários e perfis. |
| 08:36 | 00:59 | Este botão alterna entre o tema claro e o tema escuro, útil em telões de NOC e no turno da noite. |
| 08:44 | 01:07 | A escolha fica salva no navegador. |
| 08:48 | 01:11 | No alto de cada tela ficam o título e uma linha com o horário da última atualização. |
| 08:55 | 01:18 | As telas de operação se atualizam sozinhas a cada dez segundos, então não é preciso recarregar a página para ver mudanças. |
| 09:06 | 01:29 | No Dashboard, a primeira linha mostra quatro indicadores. |
| 09:11 | 01:34 | Equipamentos online: quantos equipamentos estão respondendo, do total cadastrado. |
| 09:18 | 01:42 | Incidentes ativos: quantos chamados estão abertos agora. |
| 09:24 | 01:47 | Como o ProvNOC abre um chamado por causa raiz, este número representa problemas, e não alertas. |
| 09:33 | 01:56 | Clientes afetados: a soma dos clientes atrás dos equipamentos fora do ar, com a porcentagem da base. |
| 09:42 | 02:05 | E Dependentes suprimidos: equipamentos que estão fora do ar apenas porque algo acima deles caiu. |
| 09:50 | 02:13 | Eles não geram chamados próprios. |
| 09:54 | 02:17 | As cores seguem um padrão em todo o sistema: verde é normal, âmbar pede atenção e vermelho indica problema. |
| 10:03 | 02:26 | Este cartão compara o volume de trabalho com e sem a correlação. |
| 10:08 | 02:31 | No histórico desta rede, sete alertas de equipamentos fora do ar viraram apenas dois incidentes: setenta e um vírgula quatro por cento a menos para tratar. |
| 10:21 | 02:44 | Logo abaixo, a lista de incidentes recentes mostra os oito últimos chamados. |
| 10:28 | 02:51 | Pelo link Ver todos, ou pelo menu Incidentes, chegamos à lista completa. |
| 10:35 | 02:58 | Agora a tela Topologia. |
| 10:38 | 03:01 | Ela desenha a rede como uma árvore: cada equipamento aparece abaixo daquele do qual depende, que o sistema chama de pai. |
| 10:48 | 03:11 | A legenda explica as cores: verde, online; o símbolo de falha em confirmação, quando o equipamento deixou de responder mas o sistema ainda está confirmando; vermelho, fora do ar e causa raiz; e laranja, suprimido, quando o pai está fora do ar. |
| 11:09 | 03:32 | Cada caixa mostra o nome do equipamento, o tipo, o número de clientes atendidos por ele e por tudo o que está abaixo, e o tempo de resposta do SNMP, quando há leitura. |
| 11:24 | 03:47 | Por exemplo: a OLT-02 atende duzentos e quarenta clientes, distribuídos nas quatro CTOs logo abaixo dela. |
| 11:34 | 03:57 | No alto, o perfil NOC tem o grupo de Simulação, que vamos usar no capítulo de monitoramento. |
| 11:42 | 04:05 | Lembrando: ele só aparece em ambiente de laboratório. |
| 11:47 | 04:10 | Para ver os detalhes de um equipamento, clique no nome dele. |
| 11:52 | 04:15 | Vamos abrir a OLT-02. |
| 11:55 | 04:18 | Esta é a tela do equipamento. |
| 11:58 | 04:22 | Vamos explorá-la em detalhes no próximo capítulo. |
| 12:03 | 04:26 | Por fim, a tela Incidentes, que é a lista de chamados. |
| 12:09 | 04:32 | No alto, à direita, fica o filtro. |
| 12:13 | 04:36 | Ele mostra todos os chamados, só os ativos ou só os resolvidos. |
| 12:20 | 04:43 | Com o filtro em Ativos, a lista fica vazia: não há nenhum chamado aberto agora. |
| 12:27 | 04:50 | Vamos voltar para Todos. |
| 12:30 | 04:53 | Ao lado do título, os contadores mostram quantos chamados estão ativos e quantos já foram resolvidos. |
| 12:39 | 05:02 | A tabela tem uma linha por chamado, com o código, a causa raiz, a prioridade, os clientes afetados, os dependentes suprimidos, o status e para quem o chamado está atribuído. |
| 12:54 | 05:17 | Um detalhe importante: a lista não tem campo de busca por texto nem filtro por data. |
| 13:01 | 05:24 | A navegação é feita pelo filtro de situação e pelos links entre as telas. |
| 13:08 | 05:31 | Clicando em qualquer linha, abrimos o chamado. |
| 13:13 | 05:36 | Faremos isso no capítulo sobre chamados. |

## 4. Monitoramento de rede

Episódio: `04 - Monitoramento de rede.mp4` · duração 06:22 · começa em 13:17 no vídeo completo.

| Vídeo | Ep. | Narração |
|---|---|---|
| 13:23 | 00:06 | Vamos entender como o ProvNOC monitora a rede. |
| 13:27 | 00:10 | O trabalho é feito em ciclos de coleta: a cada ciclo, o sistema testa cada equipamento por ping e lê informações por SNMP. |
| 13:39 | 00:22 | Esta tela, Coleta e coletores, mostra como a coleta está configurada. |
| 13:46 | 00:29 | Em produção, a coleta automática fica ligada e roda um ciclo a cada sessenta segundos, por padrão. |
| 13:55 | 00:37 | Neste ambiente de demonstração ela está desligada, e nós vamos avançar os ciclos manualmente. |
| 14:03 | 00:46 | Abaixo ficam os coletores remotos: pequenos agentes instalados dentro da rede do provedor, que medem os equipamentos de perto e enviam os resultados para a plataforma por HTTPS. |
| 14:17 | 01:00 | Se um coletor fica três minutos sem enviar dados, ele aparece como sem sinal, e o Dashboard avisa. |
| 14:26 | 01:09 | Isso é uma falha na coleta, e não na rede. |
| 14:31 | 01:14 | Uma regra importante evita alarmes falsos: um equipamento só é declarado fora do ar depois de três falhas seguidas, e só volta a ficar online depois de duas respostas seguidas. |
| 14:45 | 01:28 | Isso se chama histerese. |
| 14:48 | 01:31 | As CTOs são passivas, sem endereço IP, então o estado delas acompanha o equipamento acima. |
| 15:00 | 01:42 | Vamos ver o que o sistema sabe sobre um equipamento. |
| 15:04 | 01:47 | Na tela da OLT-02, o cartão Identificação mostra o tipo, o estado atual e desde quando, o endereço IP, os clientes, o tempo ligado, chamado de uptime, e a interface de rede monitorada. |
| 15:21 | 02:04 | O cartão Hierarquia mostra o pai, o POP-A, e os filhos diretos: as quatro CTOs, com a quantidade de clientes de cada uma. |
| 15:31 | 02:14 | Os nomes são links, então dá para navegar pela rede a partir daqui. |
| 15:38 | 02:21 | Mais abaixo, o gráfico mostra o tempo de resposta do SNMP nas últimas sessenta medições. |
| 15:46 | 02:29 | As barras azuis são leituras completas; as cinzas indicam que o equipamento respondeu ao ping, mas sem leitura SNMP; e as vermelhas, que não houve resposta. |
| 16:00 | 02:43 | Abaixo do gráfico aparecem a última leitura, a média e a máxima, em milissegundos. |
| 16:08 | 02:50 | E a faixa da interface monitorada mostra, em verde, as leituras em que a porta estava no ar. |
| 16:16 | 02:58 | Se a interface cair com o equipamento ainda respondendo ao ping, o ProvNOC também abre um chamado, do tipo interface caída. |
| 16:27 | 03:10 | Agora, um exemplo prático. |
| 16:31 | 03:13 | Vamos simular que a OLT-02 parou de responder, por exemplo por um rompimento de fibra ou por uma queda de energia no POP. |
| 16:42 | 03:25 | Na Topologia, no grupo Simulação, o equipamento escolhido é a OLT-02. |
| 16:49 | 03:32 | Clicamos em Injetar falha. |
| 16:52 | 03:35 | A partir de agora, a OLT-02 e tudo o que depende dela deixam de responder aos testes. |
| 17:00 | 03:43 | Repare que nada mudou na árvore. |
| 17:03 | 03:46 | O sistema só percebe a falha quando roda um ciclo de coleta. |
| 17:09 | 03:52 | Vamos avançar um ciclo. |
| 17:12 | 03:55 | As caixas da OLT-02 e das CTOs abaixo dela agora indicam falha 1/3: os equipamentos não responderam, mas o sistema ainda está confirmando. |
| 17:24 | 04:07 | Ainda não há chamado. |
| 17:28 | 04:11 | Segundo ciclo: falha 2/3. |
| 17:32 | 04:15 | Terceiro ciclo: a falha está confirmada. |
| 17:37 | 04:19 | A OLT-02 fica vermelha, marcada como causa raiz, e as quatro CTOs ficam laranja, como suprimidas, porque o pai delas está fora do ar. |
| 17:49 | 04:32 | É aqui que entra a correlação: em vez de cinco alertas independentes, o ProvNOC abriu um único chamado, apontando a OLT-02. |
| 18:02 | 04:44 | No Dashboard, os indicadores mudaram: treze de dezoito equipamentos online, um incidente ativo, duzentos e quarenta clientes afetados, ou trinta por cento da base, e quatro dependentes suprimidos. |
| 18:18 | 05:01 | E o novo chamado, INC-0003, aparece no topo da lista de incidentes recentes, com prioridade Crítica. |
| 18:28 | 05:11 | Na tela da OLT-02, o estado agora é Fora do ar, e há um aviso com o link do incidente ativo. |
| 18:37 | 05:19 | No gráfico, as últimas barras estão vermelhas: sem resposta. |
| 18:44 | 05:26 | Vale separar quatro etapas. |
| 18:47 | 05:30 | Detectar a falha é trabalho do sistema: a coleta testa os equipamentos e confirma a falha depois de três tentativas. |
| 18:57 | 05:40 | Alertar também é automático: o ProvNOC registra o alerta, abre o chamado pela causa raiz e coloca um aviso na fila de envio por Telegram e e-mail. |
| 19:09 | 05:52 | Investigar a causa é trabalho da equipe, apoiada pelas informações do sistema: a topologia, o estado do equipamento pai, as medições e a linha do tempo. |
| 19:22 | 06:05 | E resolver o problema depende de ação humana, em campo. |
| 19:27 | 06:10 | O ProvNOC não executa reparos nem comandos nos equipamentos: ele confirma quando o equipamento volta e registra tudo no chamado. |

## 5. Gerenciamento de chamados

Episódio: `05 - Gerenciamento de chamados.mp4` · duração 07:42 · começa em 19:39 no vídeo completo.

| Vídeo | Ep. | Narração |
|---|---|---|
| 19:44 | 00:05 | Neste capítulo, vamos ver o módulo de chamados, que no ProvNOC se chamam incidentes. |
| 19:53 | 00:13 | Primeiro, uma característica importante: no ProvNOC, os chamados são abertos automaticamente pela correlação, sempre que uma falha de rede é confirmada. |
| 20:06 | 00:27 | Não existe um botão para abrir um chamado manualmente, nem campos de categoria ou de descrição livre. |
| 20:14 | 00:35 | Por isso, o sistema já preenche sozinho as informações do chamado: o código, o equipamento causador, o impacto e a prioridade. |
| 20:26 | 00:46 | Na lista de incidentes, o chamado da OLT-02 está no topo, com status Aberto. |
| 20:34 | 00:54 | A prioridade é calculada pelo número de clientes afetados: duzentos clientes ou mais, Crítica; de cinquenta a cento e noventa e nove, Alta; e abaixo de cinquenta, Baixa. |
| 20:49 | 01:09 | Vamos abrir o chamado clicando na linha. |
| 20:53 | 01:13 | No título aparecem o código, INC-0003, e o equipamento causador, a OLT-02, com a data e a hora de abertura. |
| 21:03 | 01:24 | Logo abaixo, as etiquetas resumem o chamado: o status, a prioridade, os clientes afetados e para quem ele está atribuído. |
| 21:14 | 01:34 | Todo chamado novo é atribuído ao perfil NOC. |
| 21:18 | 01:39 | O cartão Causa raiz mostra o equipamento, o tipo e o pai, com o estado do pai. |
| 21:25 | 01:46 | Aqui o pai, POP-A, está online: sinal de que o problema está na própria OLT-02 ou no enlace entre ela e o POP. |
| 21:35 | 01:56 | O cartão Impacto repete o status e a prioridade e mostra os clientes, os equipamentos afetados e quando o chamado foi resolvido. |
| 21:46 | 02:06 | Em Alertas suprimidos estão as CTOs que caíram junto. |
| 21:51 | 02:11 | Elas não abriram chamados próprios. |
| 21:55 | 02:15 | No fim da página fica a Linha do tempo: o histórico do chamado, com data, hora e autor de cada registro. |
| 22:03 | 02:24 | O sistema anotou a causa raiz, os dependentes suprimidos, a abertura com a prioridade e a atribuição ao NOC. |
| 22:13 | 02:33 | O cartão Ações mostra apenas as ações permitidas para o seu perfil e para o status atual do chamado. |
| 22:22 | 02:42 | O andamento segue estes status. |
| 22:25 | 02:46 | Aberto: chamado novo. |
| 22:28 | 02:49 | Em atendimento: alguém assumiu. |
| 22:32 | 02:52 | Aguardando: o trabalho está parado à espera de algo, como uma peça ou o acesso ao local. |
| 22:40 | 03:00 | Resolvido: o equipamento voltou a funcionar. |
| 22:44 | 03:05 | E Fechado: o atendimento foi encerrado. |
| 22:49 | 03:09 | Um chamado resolvido ainda pode voltar para Em atendimento, se o problema não estiver de fato corrigido. |
| 22:58 | 03:19 | Como operadora do NOC, a Ana clica em Assumir, em atendimento. |
| 23:04 | 03:25 | O status muda para Em atendimento, e a linha do tempo registra a alteração, com o nome de usuário de quem fez. |
| 23:13 | 03:34 | Como o reparo exige ida a campo, a Ana usa o botão Atribuir a Técnico de campo. |
| 23:20 | 03:41 | O chamado passa a aparecer para o perfil Técnico de campo, e a atribuição também entra na linha do tempo. |
| 23:29 | 03:50 | A atribuição é feita por perfil, NOC ou técnico de campo, e não para uma pessoa específica. |
| 23:37 | 03:57 | Também não há campo para escrever observações: o registro do chamado é formado pelas mudanças de status e de atribuição, que o sistema anota automaticamente. |
| 23:51 | 04:11 | Agora, um exemplo do dia a dia: um cliente liga dizendo que está sem internet. |
| 23:58 | 04:18 | Como o ProvNOC ajuda o atendente? |
| 24:04 | 04:25 | Primeiro, um esclarecimento: o ProvNOC não cadastra clientes individuais nem registra a ligação do cliente. |
| 24:13 | 04:34 | Ele guarda apenas quantos clientes há em cada CTO. |
| 24:18 | 04:39 | O registro do atendimento ao cliente continua no sistema de gestão do provedor. |
| 24:25 | 04:46 | O que o atendente pode fazer é consultar a situação da rede. |
| 24:30 | 04:51 | Pelo sistema de gestão, ele descobre em qual caixa o cliente está ligado: digamos, a CTO-06. |
| 24:39 | 05:00 | Na Topologia, a CTO-06 está laranja, suprimida, logo abaixo da OLT-02, que está fora do ar. |
| 24:49 | 05:10 | Então o problema do cliente faz parte de uma falha já conhecida, o chamado INC-0003, que está em atendimento. |
| 24:58 | 05:19 | O atendente pode informar que há uma falha na região e que a equipe já está trabalhando nela. |
| 25:06 | 05:27 | Se a CTO do cliente estivesse verde, com toda a cadeia acima online, a falha provavelmente seria individual, na casa do cliente ou no cabo até ela. |
| 25:19 | 05:39 | Esse tipo de problema fica fora do monitoramento do ProvNOC e deve ser registrado no sistema de atendimento do provedor. |
| 25:29 | 05:49 | Agora, o lado do técnico de campo. |
| 25:33 | 05:53 | A Ana sai do sistema, e o Tiago, técnico, entra com o usuário dele. |
| 25:49 | 06:09 | Repare que o menu do técnico é menor: só a seção Operação. |
| 25:54 | 06:15 | Não há telas de administração. |
| 25:58 | 06:19 | Na lista de incidentes, o Tiago vê o chamado da OLT-02, porque ele foi atribuído ao técnico de campo. |
| 26:07 | 06:27 | Os chamados que continuam com o NOC não aparecem para ele. |
| 26:12 | 06:33 | No chamado, as ações do técnico são Marcar como aguardando e Resolver. |
| 26:19 | 06:39 | Suponha que o Tiago chegou ao POP e precisa esperar a liberação do acesso ao local. |
| 26:25 | 06:46 | Ele marca o chamado como Aguardando. |
| 26:29 | 06:50 | Com o acesso liberado, ele volta o chamado para Em atendimento. |
| 26:35 | 06:56 | E se o técnico tentar resolver o chamado antes de o equipamento voltar? |
| 26:41 | 07:02 | Vamos clicar em Resolver. |
| 26:44 | 07:05 | O sistema recusa: a OLT-02 ainda está fora do ar. |
| 26:50 | 07:11 | Um chamado só pode ser resolvido quando a causa raiz volta a responder. |
| 26:56 | 07:17 | Isso evita encerrar um problema que ainda não foi corrigido. |
| 27:01 | 07:22 | Na tela do equipamento, o técnico vê o estado e as medições, mas o endereço IP aparece como restrito ao NOC e ao gestor. |
| 27:12 | 07:32 | No próximo capítulo, vamos acompanhar a investigação e a resolução dessa falha até o encerramento do chamado. |

## 6. Investigação e resolução de problemas

Episódio: `06 - Investigação e resolução de problemas.mp4` · duração 05:29 · começa em 27:21 no vídeo completo.

| Vídeo | Ep. | Narração |
|---|---|---|
| 27:22 | 00:01 | Este capítulo junta as peças em um roteiro de investigação, passo a passo, sempre separando o que o sistema faz do que depende da equipe. |
| 27:33 | 00:12 | Como quem coordena a investigação é o NOC, o Tiago sai e a Ana volta a entrar. |
| 27:50 | 00:29 | Passo um: tomar conhecimento. |
| 27:53 | 00:32 | O sistema percebe a falha sozinho e mostra no Dashboard e nas listas, que se atualizam a cada dez segundos. |
| 28:03 | 00:42 | Ao mesmo tempo, o sistema coloca um aviso na fila de notificações. |
| 28:09 | 00:49 | Com o Telegram ou o e-mail configurados, a equipe recebe a mensagem de chamado aberto, com a causa raiz, a prioridade e os clientes afetados. |
| 28:21 | 01:00 | Neste ambiente de teste não há canal configurado nem envio automático, então o aviso aparece aqui, na fila. |
| 28:31 | 01:10 | Passo dois: consultar as informações. |
| 28:36 | 01:15 | No chamado, a equipe vê o equipamento causador, o impacto e os equipamentos que caíram junto. |
| 28:44 | 01:23 | Passo três: identificar o ponto da falha. |
| 28:48 | 01:27 | O pai da OLT-02, o POP-A, está online. |
| 28:53 | 01:32 | Então a falha está na OLT-02 ou no enlace entre ela e o POP. |
| 28:58 | 01:37 | Esse raciocínio é da equipe; o sistema fornece os dados. |
| 29:04 | 01:43 | Na tela do equipamento, o horário ao lado do estado mostra desde quando a OLT-02 está fora do ar, e o gráfico mostra o momento em que as respostas pararam. |
| 29:17 | 01:56 | Quando um equipamento volta, o sistema também avisa nesta tela se o uptime diminuiu, o que indica que ele reiniciou. |
| 29:27 | 02:06 | Passo quatro: registrar ou consultar o chamado. |
| 29:32 | 02:11 | Ele já foi aberto pelo sistema; não é preciso cadastrar nada. |
| 29:37 | 02:16 | A equipe consulta o chamado existente e atua sobre ele. |
| 29:43 | 02:22 | Passo cinco: acompanhar o atendimento. |
| 29:47 | 02:26 | A linha do tempo mostra cada passo: quem assumiu, quando foi atribuído ao técnico, quando ficou aguardando e quando voltou ao atendimento. |
| 29:58 | 02:37 | Passo seis: registrar as ações executadas. |
| 30:03 | 02:42 | Aqui há uma limitação: o ProvNOC não tem campo de observações nem de procedimentos. |
| 30:11 | 02:50 | O que fica registrado são as mudanças de status e de atribuição, com autor e horário. |
| 30:18 | 02:57 | Os detalhes técnicos do reparo, como a fibra emendada ou a placa trocada, precisam ser anotados em outro lugar, como o sistema de ordens de serviço do provedor. |
| 30:33 | 03:12 | Agora, o reparo. |
| 30:36 | 03:15 | Em campo, o técnico emendou a fibra. |
| 30:40 | 03:19 | Na simulação, representamos isso com o botão Reparar falha, que só o perfil NOC tem. |
| 30:47 | 03:26 | No próximo ciclo, a OLT-02 responde de novo, mas ainda não volta a ficar online: a histerese exige duas respostas seguidas. |
| 30:58 | 03:37 | No segundo ciclo, a OLT-02 e as CTOs voltam a ficar verdes. |
| 31:06 | 03:45 | No chamado, o sistema mudou o status para Resolvido sozinho e anotou na linha do tempo que a OLT-02 voltou a responder, e que o incidente aguarda a confirmação do técnico. |
| 31:19 | 03:58 | Um aviso de chamado resolvido também vai para a fila. |
| 31:24 | 04:03 | Se o mesmo equipamento cair de novo em até trinta minutos, antes de o técnico fechar o chamado, o sistema reabre o mesmo chamado em vez de abrir outro. |
| 31:36 | 04:15 | Na terceira reabertura, ele marca o chamado como oscilando e para de enviar avisos a cada queda. |
| 31:45 | 04:24 | Passo sete: documentar a conclusão. |
| 31:49 | 04:28 | Quem confirma o encerramento é o técnico. |
| 31:53 | 04:32 | O Tiago entra no sistema... |
| 32:05 | 04:44 | ... abre o chamado e clica em Fechar. |
| 32:10 | 04:49 | O chamado fica com o status Fechado, e a linha do tempo guarda o histórico completo, do primeiro alerta ao encerramento. |
| 32:21 | 05:00 | Resumindo: o sistema coleta, confirma a falha, encontra a causa raiz, calcula o impacto, abre e resolve o chamado e enfileira os avisos. |
| 32:33 | 05:12 | A equipe investiga, vai a campo, faz o reparo, atualiza o andamento e fecha o chamado. |
| 32:41 | 05:20 | E o atendimento ao cliente e as anotações técnicas do reparo ficam em outros sistemas do provedor. |

## 7. Painel administrativo

Episódio: `07 - Painel administrativo.mp4` · duração 09:49 · começa em 32:50 no vídeo completo.

| Vídeo | Ep. | Narração |
|---|---|---|
| 32:51 | 00:01 | O painel administrativo é usado principalmente pelo gestor. |
| 32:57 | 00:06 | Vamos sair e entrar como Carla, gestora do provedor. |
| 33:03 | 00:12 | O Tiago sai do sistema e a Carla entra. |
| 33:17 | 00:27 | O menu da gestora tem a seção Administração completa: |
| 33:22 | 00:31 | Importar topologia, Coleta e coletores, Notificações, Backup e Usuários e perfis. |
| 33:31 | 00:41 | Em Usuários e perfis, o gestor cadastra as pessoas que vão usar o sistema. |
| 33:38 | 00:47 | No campo Usuário, digite o nome de acesso: de três a trinta caracteres, com letras minúsculas, números, ponto, sublinhado ou hífen. |
| 33:50 | 00:59 | Em Nome, o nome como deve aparecer no sistema. |
| 33:54 | 01:04 | Em Senha, uma senha inicial com pelo menos doze caracteres. |
| 34:00 | 01:10 | Ela não é mostrada depois: repasse à pessoa por um canal seguro e peça que ela troque no primeiro acesso. |
| 34:09 | 01:19 | Em Perfil, escolha NOC, Técnico de campo ou Gestor. |
| 34:15 | 01:24 | Clicando em Criar usuário, a pessoa aparece na tabela de usuários. |
| 34:21 | 01:30 | A tabela mostra o usuário, o nome, o perfil, se a conta está ativa, se a verificação em duas etapas está ligada e o último acesso. |
| 34:32 | 01:42 | O perfil pode ser trocado direto na tabela, por esta lista. |
| 34:38 | 01:48 | A mudança vale na hora. |
| 34:41 | 01:51 | Nos botões da linha, o gestor pode redefinir a senha de quem esqueceu, o que também desbloqueia a conta e encerra as sessões abertas da pessoa; e pode desativar a conta, que deixa de entrar no sistema sem perder o histórico. |
| 34:58 | 02:07 | Para quem ativou a verificação em duas etapas e perdeu o celular, aparece também o botão Remover 2FA. |
| 35:08 | 02:18 | Mais abaixo fica o Log de auditoria, com os últimos cinquenta registros: quem fez o quê, quando e de qual endereço. |
| 35:18 | 02:28 | Ali estão, por exemplo, a criação do usuário que acabamos de fazer, as mudanças de status e de atribuição dos chamados, as ações de simulação e a tentativa de login com senha errada do início do vídeo. |
| 35:35 | 02:45 | Em Importar topologia, o gestor ou o NOC cadastram os equipamentos em massa. |
| 35:41 | 02:51 | O formato principal é uma planilha CSV, com as colunas nome, tipo e pai, e, se quiser, IP, clientes e pai reserva, que é o segundo caminho em uma rede em anel. |
| 35:56 | 03:06 | Você pode escolher um arquivo, colar o conteúdo na caixa de texto ou usar o exemplo. |
| 36:03 | 03:13 | Este painel atualiza o número de clientes por CTO a partir do relatório exportado pelo ERP, sem guardar nomes, CPF ou endereços. |
| 36:15 | 03:24 | Os botões Buscar do Zabbix e Sugerir pelo LLDP aparecem quando essas integrações estão configuradas. |
| 36:23 | 03:33 | Neste ambiente elas não estão. |
| 36:27 | 03:36 | Vamos usar o exemplo: uma OLT-04 ligada ao POP-B, com duas CTOs. |
| 36:34 | 03:43 | Clicando em Analisar, o sistema confere o arquivo antes de gravar qualquer coisa. |
| 36:41 | 03:50 | A análise mostra o que será criado, atualizado ou mantido, e aponta erros linha por linha. |
| 36:48 | 03:58 | Se houver erro, nada é gravado. |
| 36:52 | 04:02 | Está tudo certo, então clicamos em Confirmar importação. |
| 36:58 | 04:07 | O sistema grava tudo de uma vez e nos leva para a topologia. |
| 37:03 | 04:13 | A OLT-04 e as duas CTOs já aparecem na árvore, abaixo do POP-B. |
| 37:11 | 04:20 | Se algo saiu errado, a importação mais recente pode ser desfeita. |
| 37:17 | 04:26 | Em Importações recentes, clicamos em Desfazer e confirmamos. |
| 37:22 | 04:32 | Os equipamentos criados são apagados e os valores anteriores voltam. |
| 37:29 | 04:39 | Em Coleta e coletores, o gestor registra os coletores remotos. |
| 37:35 | 04:45 | Basta dar um nome, como o do POP onde o agente vai ficar, e clicar em Registrar coletor. |
| 37:43 | 04:53 | O sistema mostra o token de acesso do coletor e as linhas prontas para o arquivo de configuração do agente. |
| 37:51 | 05:01 | Por segurança, o token está borrado neste vídeo. |
| 37:56 | 05:06 | Ele aparece uma única vez: o banco guarda apenas o hash, uma espécie de impressão digital do token. |
| 38:05 | 05:14 | Quem perder o token revoga o coletor e registra outro. |
| 38:10 | 05:19 | Na tabela, cada coletor aparece com a situação, o último sinal e o último IP. |
| 38:17 | 05:27 | Se um coletor for perdido ou comprometido, o botão Revogar invalida o token na hora. |
| 38:25 | 05:35 | Em Notificações ficam os avisos por Telegram e e-mail: chamado aberto, resolvido e reaberto, equipamento oscilando, coletor sem sinal e de volta, e backup que falhou. |
| 38:39 | 05:49 | O robô do Telegram e o servidor de e-mail são configurados no servidor da plataforma, pelo administrador. |
| 38:47 | 05:57 | Neste ambiente de demonstração eles não estão configurados, por isso aparecem como indisponíveis. |
| 38:56 | 06:05 | Cada provedor define para onde vão os seus avisos: em Alterar destino, informe o número do chat do grupo do NOC no Telegram e até cinco e-mails da equipe. |
| 39:07 | 06:17 | Depois, o botão Enviar teste confere se a mensagem chega. |
| 39:13 | 06:23 | Abaixo, o histórico mostra cada aviso e o resultado do envio. |
| 39:20 | 06:30 | No menu Operação, a tela Manutenções serve para agendar trabalhos planejados. |
| 39:27 | 06:37 | Durante a janela, o equipamento e tudo o que está abaixo dele não abrem chamado nem mandam aviso, mas a coleta continua registrando tudo. |
| 39:38 | 06:48 | Escolhemos o equipamento, a OLT-03. |
| 39:42 | 06:52 | Deixamos o início vazio, o que significa agora, mantemos a duração de duas horas e informamos o motivo: troca da placa PON. |
| 39:53 | 07:02 | Clicando em Agendar, a janela aparece como Em andamento. |
| 39:58 | 07:08 | Uma janela pode durar até setenta e duas horas e ser agendada com até noventa dias de antecedência. |
| 40:06 | 07:16 | Na Topologia, a OLT-03 mostra a marca em manutenção. |
| 40:13 | 07:22 | Terminado o trabalho, o botão Encerrar agora finaliza a janela. |
| 40:18 | 07:28 | Se ela ainda não tivesse começado, o botão seria Cancelar. |
| 40:24 | 07:33 | As duas ações ficam na auditoria. |
| 40:28 | 07:38 | Em Backup, a gestão da plataforma acompanha as cópias do banco de dados. |
| 40:34 | 07:44 | O cartão mostra o último backup, quem fez e o conteúdo. |
| 40:40 | 07:49 | O botão Fazer backup agora gera uma cópia na hora. |
| 40:44 | 07:54 | Neste ambiente, cada backup também é restaurado em um banco temporário e conferido tabela por tabela, para garantir que a cópia funciona. |
| 40:55 | 08:05 | O backup automático e a quantidade de cópias guardadas são definidos no servidor. |
| 41:02 | 08:12 | A restauração só é feita pelo terminal, em um banco novo e vazio, para ninguém sobrescrever o banco em uso com um clique. |
| 41:12 | 08:22 | O Backup aparece apenas para quem pertence ao provedor que hospeda a plataforma. |
| 41:19 | 08:29 | Os outros provedores atendidos pela mesma instalação não veem esta tela. |
| 41:25 | 08:35 | Por fim, a tela Minha conta, que qualquer usuário abre clicando no próprio nome, no canto inferior esquerdo. |
| 41:35 | 08:44 | Aqui cada pessoa troca a própria senha: informa a atual, a nova, com pelo menos doze caracteres, e repete a nova. |
| 41:45 | 08:54 | Ao trocar, as outras sessões abertas com a conta são encerradas. |
| 41:51 | 09:00 | E aqui se ativa a verificação em duas etapas. |
| 41:55 | 09:05 | Depois de confirmar a senha, o sistema mostra um QR code para ler com um aplicativo autenticador, como o Google Authenticator ou o Microsoft Authenticator, e pede um código para confirmar. |
| 42:10 | 09:20 | Na ativação, aparecem oito códigos de recuperação, para usar se o celular for perdido. |
| 42:19 | 09:28 | Algumas configurações não têm tela e ficam no servidor: o intervalo da coleta, as credenciais SNMP, a retenção das medições, o robô do Telegram e o servidor de e-mail. |
| 42:33 | 09:42 | O cadastro de novos provedores também é feito pelo terminal. |

## 8. Relatórios, indicadores e histórico

Episódio: `08 - Relatórios, indicadores e histórico.mp4` · duração 02:28 · começa em 42:39 no vídeo completo.

| Vídeo | Ep. | Narração |
|---|---|---|
| 42:45 | 00:06 | O ProvNOC não tem um módulo de relatórios com exportação para planilha ou PDF, nem filtros por período. |
| 42:54 | 00:15 | Os indicadores e o histórico ficam nas próprias telas, e é isso que vamos ver. |
| 43:01 | 00:22 | O principal indicador está no Dashboard: a comparação com e sem correlação. |
| 43:07 | 00:28 | Agora, o histórico tem doze alertas de equipamentos fora do ar, tratados em apenas três incidentes. |
| 43:16 | 00:37 | A barra vermelha representa os alertas que o NOC teria de tratar um a um sem correlação; a verde, os incidentes que de fato precisaram ser tratados. |
| 43:28 | 00:49 | A redução foi de setenta e cinco por cento. |
| 43:34 | 00:55 | Para consultar chamados anteriores, use a tela Incidentes com o filtro Resolvidos. |
| 43:42 | 01:03 | Ele mostra os chamados resolvidos, fechados e unidos a outros. |
| 43:48 | 01:09 | Vamos abrir o INC-0002, uma queda do POP-B. |
| 43:53 | 01:14 | Esse chamado afetou trezentos e dez clientes, com cinco equipamentos suprimidos. |
| 44:00 | 01:21 | A linha do tempo mostra o horário de cada etapa, da abertura ao fechamento pelo técnico, o que permite calcular quanto tempo a rede ficou fora e quanto tempo levou o atendimento. |
| 44:15 | 01:36 | Para acompanhar a qualidade de um equipamento, a tela do equipamento mostra as últimas sessenta medições, com a última, a média e a máxima do tempo de resposta, e a quantidade de medições sem resposta. |
| 44:31 | 01:52 | O Log de auditoria, em Usuários e perfis, funciona como o histórico das ações das pessoas no sistema. |
| 44:41 | 02:02 | E o histórico de Notificações mostra os últimos trinta avisos e o resultado de cada envio. |
| 44:49 | 02:10 | Para relatórios mais elaborados, os dados estão no banco PostgreSQL e na API do sistema, e podem ser consultados por ferramentas externas. |
| 45:01 | 02:22 | Essa integração, porém, não faz parte da interface. |

## 9. Demonstração prática completa

Episódio: `09 - Demonstração prática completa.mp4` · duração 03:31 · começa em 45:07 no vídeo completo.

| Vídeo | Ep. | Narração |
|---|---|---|
| 45:08 | 00:01 | Agora, uma demonstração completa, do início ao fim, juntando os módulos. |
| 45:15 | 00:08 | O cenário: no meio do expediente, o POP-A, que atende quatrocentos e noventa clientes, perde a alimentação de energia. |
| 45:26 | 00:19 | A gestora sai, e a operadora Ana entra no sistema. |
| 45:40 | 00:33 | Na simulação, escolhemos o POP-A e injetamos a falha. |
| 45:45 | 00:38 | Os ciclos de coleta rodam: primeira falha... |
| 45:49 | 00:43 | segunda... |
| 45:52 | 00:45 | e terceira. |
| 45:54 | 00:47 | Falha confirmada. |
| 45:56 | 00:50 | A árvore mostra o POP-A em vermelho, como causa raiz, e todo o ramo abaixo dele em laranja: duas OLTs e oito CTOs suprimidas. |
| 46:09 | 01:02 | No Dashboard: sete de dezoito equipamentos online, um incidente ativo e quatrocentos e noventa clientes afetados, sessenta e um por cento da base. |
| 46:21 | 01:14 | Onze equipamentos caíram, mas há um único chamado. |
| 46:26 | 01:19 | A Ana abre o chamado, INC-0004, prioridade Crítica. |
| 46:32 | 01:25 | A causa raiz é o POP-A, e o pai dele, o Backbone, está online. |
| 46:38 | 01:31 | Os dez equipamentos suprimidos estão listados. |
| 46:42 | 01:35 | Ela assume o chamado e o atribui ao técnico de campo, que vai até o POP. |
| 46:49 | 01:42 | A Ana sai, e o Tiago, técnico, entra e encontra o chamado na lista. |
| 47:05 | 01:58 | Ele abre o chamado do POP-A. |
| 47:10 | 02:03 | No POP, ele encontra o nobreak desligado e precisa esperar uma bateria de reposição: marca o chamado como Aguardando. |
| 47:19 | 02:13 | Com a bateria instalada, ele volta o chamado para Em atendimento e religa o equipamento. |
| 47:29 | 02:22 | Enquanto isso, a coleta continua. |
| 47:32 | 02:26 | Nos bastidores, a simulação representa o religamento do POP-A, como aconteceria de verdade. |
| 47:40 | 02:33 | Em poucos segundos, sem recarregar a página, o chamado na tela do Tiago muda para Resolvido. |
| 47:49 | 02:42 | O Tiago confere que o ramo voltou e fecha o chamado. |
| 47:54 | 02:47 | A linha do tempo conta a história completa: a causa raiz, os dez dependentes suprimidos, a abertura com prioridade Crítica, a atribuição, as idas e vindas do status, a volta do equipamento e o fechamento. |
| 48:11 | 03:05 | Na topologia, toda a rede está verde de novo. |
| 48:17 | 03:10 | Repare no que foi automático e no que foi humano. |
| 48:21 | 03:15 | A detecção, a correlação, o cálculo do impacto, a abertura e a resolução do chamado foram feitos pelo sistema. |
| 48:31 | 03:24 | A investigação, o reparo e o fechamento foram feitos pela equipe. |

## 10. Encerramento

Episódio: `10 - Encerramento.mp4` · duração 01:39 · começa em 48:38 no vídeo completo.

| Vídeo | Ep. | Narração |
|---|---|---|
| 48:39 | 00:01 | Neste tutorial, você viu o acesso e os perfis, a interface, o monitoramento com a topologia, os chamados abertos pela correlação, a investigação e a resolução de falhas, a administração, os indicadores e uma demonstração completa. |
| 48:58 | 00:20 | Os módulos se complementam: a topologia dá sentido ao monitoramento, o monitoramento abre os chamados, e os chamados registram o atendimento até o fim. |
| 49:11 | 00:33 | Os benefícios para a operação são: menos ruído, com um chamado por causa raiz; prioridade definida pelo impacto real nos clientes; histórico e auditoria de cada ação; e avisos automáticos para a equipe. |
| 49:28 | 00:50 | E lembre-se das limitações atuais: o ProvNOC não abre chamados manualmente, não guarda observações escritas, atribui chamados por perfil e não gera relatórios exportáveis. |
| 49:44 | 01:05 | Para praticar, peça ao administrador um ambiente de laboratório com a simulação ligada. |
| 49:51 | 01:13 | Como NOC, injete uma falha, avance três ciclos e acompanhe o chamado. |
| 49:57 | 01:19 | Como técnico, atualize o status e feche o atendimento. |
| 50:03 | 01:24 | E use o guia rápido que acompanha este vídeo. |
| 50:08 | 01:30 | Obrigado por assistir. |
| 50:11 | 01:32 | Bom trabalho com o ProvNOC! |
