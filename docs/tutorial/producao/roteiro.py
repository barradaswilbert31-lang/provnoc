"""Roteiro do tutorial do ProvNOC: narração + ações na interface real (banco provnoc_video).

Uso:  python roteiro.py seco            -> lista as falas (para gerar a voz)
      python roteiro.py gravar [caps]   -> grava os capítulos (todos, ou ex.: 1 2 3)
"""
import json
import sys
import time
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).parent))
from motor import Gravador  # noqa: E402

AQUI = Path(__file__).parent
API = "http://127.0.0.1:8790"
SENHA = json.loads((AQUI / "credenciais_video.json").read_text())["senha"]   # criado por preparar_video.py (fora do git)
SENHA_JOAO = SENHA[::-1] + "x"   # senha inicial do usuário criado no capítulo 7 (só neste banco de teste)
U = {"ana": "ana.noc", "tiago": "tiago.campo", "carla": "carla.gestora"}
CHIP = "[...document.querySelectorAll('#conteudo > .chips .chip')].some(c => c.textContent === '%s')"
LAYOUT = "!!document.querySelector('.layout') && !document.body.classList.contains('carregando')"


def no(nome):
    return f'.node:has(> strong > a[href="#/equipamento/{nome}"])'


def ramo(nome):
    return f'.branch:has(> .node > strong > a[href="#/equipamento/{nome}"])'


def linha_inc(n=1):
    return f"tbody tr.clicavel:nth-child({n})"


# ------------------------------------------------------------------ ajudas
def sair(g):
    g.clicar("btn:Sair")
    g.esperar_js("!!document.querySelector('#usuario')")
    g.esperar(0.6)


def entrar(g, quem):
    g.digitar("#usuario", U[quem], cps=12)
    g.digitar("#senha", SENHA, cps=16)
    g.clicar("btn:Entrar", depois=0.2)
    g.esperar_js(LAYOUT)
    g.esperar(0.8)


def api_noc(g, caminho):
    """Bastidores (fora da tela): a simulação pela API, com a sessão da Ana (NOC)."""
    if g.seco:
        return
    c = httpx.Client(base_url=API, headers={"X-ProvNOC": "1"}, timeout=60)
    c.post("/auth/login", data={"username": U["ana"], "password": SENHA}).raise_for_status()
    c.post(caminho).raise_for_status()


# ------------------------------------------------------------------ capítulos
def cap01(g):
    A = g.A
    g.cena("Login (painel de apresentação)", "Cartela de abertura do vídeo")
    g.abrir("/app/", "!!document.querySelector('#usuario')")
    g.cartela("Tutorial completo", "ProvNOC", "Monitoramento de rede e gerenciamento de chamados para provedores de internet.",
              ["Do primeiro acesso ao encerramento de um atendimento", "Interface real do sistema, em ambiente de demonstração"])
    g.fala("Olá! Este é o tutorial completo do ProvNOC, um sistema de monitoramento de rede e gerenciamento de chamados "
           "para provedores de internet.")
    g.fala("Ao longo do vídeo, você vai ver a interface real do sistema, do primeiro acesso até o encerramento de um atendimento.")
    g.cartela("Capítulo 1", "Apresentação do ProvNOC", "O que é, que problema resolve e para quem foi feito.")
    g.esperar(2.5)
    g.cartela(None)
    g.capitulo("1 · Apresentação do ProvNOC")
    g.cena("Login: painel da esquerda", "Apresentar a proposta do sistema", "Título “Da falha ao chamado em um único fluxo”")
    g.fala("O ProvNOC reúne, em um só lugar, três coisas que costumam ficar separadas na rotina de um provedor: "
           "o monitoramento dos equipamentos, o desenho da rede, que chamamos de topologia, e os chamados técnicos.",
           A("destacar", ".entrada-marca h2", None, foco=True))
    g.fala("A proposta está resumida aqui: da falha ao chamado em um único fluxo.")
    g.cena("Login: painel da esquerda", "Explicar o problema e a causa raiz", "Item “Causa raiz pela topologia”")
    g.fala("O problema que ele resolve é conhecido de quem trabalha em um centro de operações de rede, o NOC. "
           "Quando um equipamento importante cai, todos os equipamentos que dependem dele também param de responder, "
           "e o monitoramento tradicional dispara uma enxurrada de alertas ao mesmo tempo.",
           A("destacar", ".entrada-lista li:nth-child(1)", None, foco=True))
    g.fala("O ProvNOC usa a topologia para encontrar a causa raiz: em vez de dezenas de alertas, a equipe recebe um único "
           "chamado, apontando o equipamento que realmente falhou.")
    g.cena("Login: painel da esquerda", "Explicar impacto e prioridade", "Item “Impacto em clientes”")
    g.fala("Ele também calcula o impacto: quantos clientes estão atrás do ramo que caiu. A partir desse número, "
           "o sistema define a prioridade do chamado.", A("destacar", ".entrada-lista li:nth-child(2)", None, foco=True))
    g.cena("Login: painel da esquerda", "Explicar a coleta", "Item “Coleta por ICMP e SNMP”")
    g.fala("A coleta é feita por ICMP, o conhecido ping, e por SNMP, o protocolo usado para ler informações dos equipamentos. "
           "Ela pode rodar na própria plataforma ou em um coletor instalado dentro da rede do provedor.",
           A("destacar", ".entrada-lista li:nth-child(3)", None, foco=True))
    g.limpar()
    g.cena("Cartela", "Público-alvo: os três perfis")
    g.cartela("Para quem é", "Três perfis de usuário", None,
              ["NOC: acompanha a rede e coordena o atendimento", "Técnico de campo: vai até o equipamento e conclui o reparo",
               "Gestor: administra usuários, cadastros e configurações"])
    g.fala("O sistema foi pensado para três perfis de pessoas: o operador do NOC, que acompanha a rede e coordena o atendimento; "
           "o técnico de campo, que vai até o equipamento; e o gestor, que administra usuários, cadastros e configurações.")
    g.cena("Cartela", "Arquitetura do sistema")
    g.cartela("Como funciona por dentro", "Arquitetura", None,
              ["Interface web (JavaScript), aberta no navegador", "API em Python (FastAPI): regras de negócio e permissões",
               "Banco PostgreSQL: equipamentos, medições, chamados e auditoria",
               "Coleta por ICMP e SNMP, na plataforma ou em coletores remotos via HTTPS",
               "Avisos por Telegram e e-mail · Importação por CSV, Zabbix, LLDP e relatório do ERP"])
    g.fala("Por dentro, o ProvNOC tem uma interface web, que você abre no navegador; uma API em Python, que aplica as regras "
           "e as permissões de cada perfil; e um banco de dados PostgreSQL, onde ficam os equipamentos, as medições, "
           "os chamados e o registro de auditoria.")
    g.fala("Em volta disso há a coleta por ICMP e SNMP, os avisos por Telegram e e-mail, e a importação da topologia "
           "por planilha CSV, pelo Zabbix, pelo protocolo LLDP ou pelo relatório do sistema de gestão do provedor, o ERP.")
    g.cena("Cartela", "Sobre o ambiente de demonstração")
    g.cartela("Antes de começar", "Sobre este vídeo", None,
              ["Ambiente de demonstração, com dados fictícios",
               "Rede simulada: 1 Backbone, 2 POPs, 3 OLTs, 12 CTOs e 800 clientes",
               "Falhas provocadas pelos botões de simulação, que só existem em laboratório",
               "Usuários de teste: Carla (gestora), Ana (NOC) e Tiago (técnico de campo)"])
    g.fala("Uma observação importante: este vídeo foi gravado em um ambiente de demonstração, com dados fictícios.")
    g.fala("A rede de exemplo tem um roteador de borda, chamado Backbone; dois pontos de presença, os POPs; três OLTs, "
           "que são os concentradores da fibra óptica; e doze CTOs, as caixas de atendimento que chegam até os clientes. "
           "Ao todo, oitocentos clientes.")
    g.fala("As falhas que você vai ver foram provocadas pelos botões de simulação do sistema, que existem apenas em ambiente "
           "de laboratório. Em produção, esses botões ficam desligados, e quem detecta as falhas é a coleta real.")
    g.fala("Vamos começar pelo acesso ao sistema.")
    g.cartela(None)


def cap02(g):
    A = g.A
    g.abrir("/app/", "!!document.querySelector('#usuario')")
    g.cartela("Capítulo 2", "Acesso ao sistema", "Tela de login, autenticação e perfis de acesso.")
    g.esperar(2.8)
    g.cartela(None)
    g.capitulo("2 · Acesso ao sistema")
    g.cena("Login", "Apresentar o formulário de entrada", "Cartão de login")
    g.fala("Para acessar o ProvNOC, abra no navegador o endereço informado pelo administrador do sistema. "
           "Em produção, esse endereço usa HTTPS, a conexão segura.")
    g.fala("À direita fica o formulário de entrada. O ProvNOC não tem cadastro aberto: quem cria os usuários é o gestor, "
           "que repassa o nome de usuário e a senha para cada pessoa.", A("destacar", ".login-card", None, foco=True))
    g.limpar()
    g.cena("Login", "Digitar o usuário", "Campo Usuário")
    g.fala("No campo Usuário, digite o seu nome de usuário. Aqui, vamos entrar como Ana, operadora do NOC.",
           A("destacar", "#usuario", "Usuário", "cima"), A("digitar", "#usuario", U["ana"], 10))
    g.cena("Login", "Tentativa com senha errada (de propósito)", "Campo Senha e botão Entrar")
    g.fala("No campo Senha, digite a sua senha. Para mostrar o que acontece em caso de erro, vamos digitar uma senha errada "
           "de propósito e clicar em Entrar.",
           A("destacar", "#senha", "Senha", "cima"), A("digitar", "#senha", "senha-errada-123", 14),
           A("destacar", "btn:Entrar", None), A("clicar", "btn:Entrar"),
           A("esperar_js", "!document.querySelector('.login-card .notice.bad').hidden"))
    g.cena("Login", "Mensagem de erro", "Aviso “Usuário ou senha inválidos”")
    g.fala("O sistema responde com a mensagem: usuário ou senha inválidos. Ele não diz qual dos dois está errado, "
           "para não ajudar quem tenta adivinhar contas.", A("destacar", ".login-card .notice.bad", None, foco=True))
    g.fala("As tentativas ficam registradas. Depois de cinco erros seguidos, a conta é bloqueada por quinze minutos, "
           "e muitas falhas vindas do mesmo endereço de rede também são bloqueadas.",
           A("destacar", ".entrada-rodape", None))
    g.fala("Se você esquecer a senha ou tiver a conta bloqueada, não há recuperação por e-mail: peça ao gestor para "
           "redefinir a sua senha.", A("destacar", ".dica-login", None, foco=True))
    g.limpar()
    g.cena("Login", "Digitar a senha correta e entrar", "Botão Mostrar e botão Entrar")
    g.fala("Agora, a senha correta. O botão Mostrar, ao lado do campo, exibe o que foi digitado, para conferir antes de entrar.",
           A("digitar", "#senha", SENHA, 16), A("destacar", "btn:Mostrar", "Mostrar", "dir"))
    g.fala("Por fim, clique em Entrar.", A("limpar"), A("clicar", "btn:Entrar", depois=0.2), A("esperar_js", LAYOUT))
    g.cena("Dashboard (NOC)", "Primeira tela após o login")
    g.fala("Pronto: entramos no sistema. A primeira tela é sempre o Dashboard, a visão geral da rede.")
    g.nota("Verificação em duas etapas", "Quem ativou a verificação em duas etapas digita, depois da senha, o código de 6 dígitos "
           "do app autenticador. A ativação é mostrada no capítulo 7.", "", "")
    g.fala("Se a pessoa tiver ativado a verificação em duas etapas, existe um passo a mais antes desta tela: o sistema pede "
           "o código de seis dígitos gerado por um aplicativo autenticador no celular. Vamos ver como ativar isso no capítulo "
           "de administração.")
    g.nota(None)
    g.cena("Dashboard (NOC)", "Identificar quem está conectado e o perfil", "Cartão do usuário no menu")
    g.fala("No canto inferior esquerdo aparecem o nome de quem está conectado e o perfil de acesso. A Ana tem o perfil NOC.",
           A("destacar", ".me-id", "Usuário e perfil", "cima"))
    g.fala("O perfil define o que cada pessoa vê no menu e o que pode alterar.", A("destacar", ".side nav", None, foco=True))
    g.limpar()
    g.cena("Cartela", "Os três perfis e suas permissões")
    g.cartela("Perfis de acesso", "Quem pode fazer o quê", None,
              ["NOC: acompanha a rede, assume e atualiza chamados, delega ao técnico, agenda manutenções, importa a topologia",
               "Técnico de campo: vê só os chamados atribuídos ao técnico, atualiza e fecha; não vê administração nem IPs",
               "Gestor: usuários, auditoria, coletores, destino dos avisos e backup; delega chamados, mas não muda o status"])
    g.fala("São três perfis. O NOC acompanha a rede, assume e atualiza os chamados, pode delegá-los ao técnico de campo, "
           "agenda manutenções e importa a topologia.")
    g.fala("O técnico de campo vê apenas os chamados atribuídos ao técnico, atualiza o andamento e fecha o atendimento. "
           "Ele não vê os menus de administração nem o endereço IP dos equipamentos.")
    g.fala("O gestor cuida da administração: usuários, auditoria, coletores, destino dos avisos e backup. Ele pode delegar "
           "chamados, mas quem muda o andamento é o NOC ou o técnico.")
    g.cartela(None)
    g.cena("Dashboard (NOC)", "Encerrar a sessão", "Botão Sair")
    g.fala("Para sair do sistema, use o botão Sair, aqui embaixo. Ele encerra a sessão no servidor, em todos os navegadores, "
           "e não apenas nesta aba. Por segurança, a sessão também expira sozinha depois de um tempo, que por padrão é de "
           "trinta minutos.", A("destacar", "btn:Sair", "Sair", "cima"))
    g.limpar()


def cap03(g):
    A = g.A
    g.ir("#/dashboard")
    g.cartela("Capítulo 3", "Conhecendo a interface", "Menu, indicadores, topologia e lista de incidentes.")
    g.esperar(2.8)
    g.cartela(None)
    g.capitulo("3 · Conhecendo a interface")
    g.cena("Dashboard (NOC)", "Menu lateral", "Menu lateral inteiro")
    g.fala("Vamos conhecer a interface. À esquerda fica o menu lateral, que acompanha você em todas as telas.",
           A("destacar", ".side", None, foco=True, pad=0))
    g.fala("No topo do menu aparece o nome do provedor. Uma mesma instalação do ProvNOC pode atender vários provedores, "
           "e cada um enxerga apenas a própria rede.", A("destacar", ".side .marca", "Provedor", "baixo"))
    g.fala("O menu tem duas seções. Em Operação ficam as telas do dia a dia: Dashboard, Topologia, Incidentes e Manutenções.",
           A("destacar", '.side a.nav[href="#/dashboard"]', None, id_="a"),
           A("destacar", '.side a.nav[href="#/manutencoes"]', "Operação", "dir", id_="b"))
    g.limpar()
    g.fala("Em Administração ficam os cadastros e as configurações. O que aparece aqui depende do perfil: a Ana, do NOC, vê "
           "a importação de topologia, a coleta, as notificações e o backup. Só o gestor vê Usuários e perfis.",
           A("destacar", '.side a.nav[href="#/importar"]', None, id_="a"),
           A("destacar", '.side a.nav[href="#/backup"]', "Administração", "dir", id_="b"))
    g.limpar()
    g.cena("Dashboard (NOC)", "Trocar o tema claro/escuro", "Botão de tema")
    g.fala("Este botão alterna entre o tema claro e o tema escuro, útil em telões de NOC e no turno da noite. "
           "A escolha fica salva no navegador.",
           A("destacar", ".me-acoes .btn.icone", "Tema", "cima"), A("clicar", ".me-acoes .btn.icone"), A("esperar", 2.2),
           A("clicar", ".me-acoes .btn.icone"))
    g.limpar()
    g.cena("Dashboard (NOC)", "Cabeçalho e atualização automática", "Título e “Atualizado às…”")
    g.fala("No alto de cada tela ficam o título e uma linha com o horário da última atualização. As telas de operação se "
           "atualizam sozinhas a cada dez segundos, então não é preciso recarregar a página para ver mudanças.",
           A("destacar", ".top-texto", None), A("zoom", ".top-texto", 1.7))
    g.zoom(None)
    g.limpar()
    g.cena("Dashboard (NOC)", "Os quatro indicadores", "Cada cartão de indicador")
    g.fala("No Dashboard, a primeira linha mostra quatro indicadores. Equipamentos online: quantos equipamentos estão "
           "respondendo, do total cadastrado.", A("destacar", ".kpis .kpi:nth-child(1)", None, foco=True))
    g.fala("Incidentes ativos: quantos chamados estão abertos agora. Como o ProvNOC abre um chamado por causa raiz, "
           "este número representa problemas, e não alertas.", A("destacar", ".kpis .kpi:nth-child(2)", None, foco=True))
    g.fala("Clientes afetados: a soma dos clientes atrás dos equipamentos fora do ar, com a porcentagem da base.",
           A("destacar", ".kpis .kpi:nth-child(3)", None, foco=True))
    g.fala("E Dependentes suprimidos: equipamentos que estão fora do ar apenas porque algo acima deles caiu. "
           "Eles não geram chamados próprios.", A("destacar", ".kpis .kpi:nth-child(4)", None, foco=True))
    g.limpar()
    g.fala("As cores seguem um padrão em todo o sistema: verde é normal, âmbar pede atenção e vermelho indica problema.")
    g.cena("Dashboard (NOC)", "Comparativo com e sem correlação", "Cartão “Com e sem correlação”")
    g.fala("Este cartão compara o volume de trabalho com e sem a correlação. No histórico desta rede, sete alertas de "
           "equipamentos fora do ar viraram apenas dois incidentes: setenta e um vírgula quatro por cento a menos para tratar.",
           A("destacar", "card:Com e sem correlação", None, foco=True))
    g.cena("Dashboard (NOC)", "Incidentes recentes", "Cartão “Incidentes recentes”")
    g.fala("Logo abaixo, a lista de incidentes recentes mostra os oito últimos chamados. Pelo link Ver todos, ou pelo menu "
           "Incidentes, chegamos à lista completa.",
           A("rolar", "card:Incidentes recentes", "center"), A("destacar", "card:Incidentes recentes", None, foco=True))
    g.limpar()
    g.cena("Topologia (NOC)", "Árvore da rede e legenda", "Legenda de cores")
    g.fala("Agora a tela Topologia. Ela desenha a rede como uma árvore: cada equipamento aparece abaixo daquele do qual depende, "
           "que o sistema chama de pai.", A("clicar", 'a.nav[href="#/topologia"]', depois=0.2), A("esperar_js", LAYOUT + " && !!document.querySelector('.legenda')"))
    g.fala("A legenda explica as cores: verde, online; o símbolo de falha em confirmação, quando o equipamento deixou de "
           "responder mas o sistema ainda está confirmando; vermelho, fora do ar e causa raiz; e laranja, suprimido, "
           "quando o pai está fora do ar.", A("destacar", ".legenda", None, foco=True), A("zoom", ".legenda", 1.6))
    g.zoom(None)
    g.limpar()
    g.cena("Topologia (NOC)", "Ler uma caixa de equipamento", "Caixa do Backbone e ramo da OLT-02")
    g.fala("Cada caixa mostra o nome do equipamento, o tipo, o número de clientes atendidos por ele e por tudo o que está "
           "abaixo, e o tempo de resposta do SNMP, quando há leitura.", A("destacar", no("Backbone"), None, foco=True),
           A("zoom", no("Backbone"), 1.8))
    g.zoom(None)
    g.fala("Por exemplo: a OLT-02 atende duzentos e quarenta clientes, distribuídos nas quatro CTOs logo abaixo dela.",
           A("destacar", ramo("OLT-02"), None, foco=True))
    g.limpar()
    g.cena("Topologia (NOC)", "Grupo de simulação (laboratório)", "Grupo Simulação")
    g.fala("No alto, o perfil NOC tem o grupo de Simulação, que vamos usar no capítulo de monitoramento. "
           "Lembrando: ele só aparece em ambiente de laboratório.", A("destacar", ".simulacao", "Só em laboratório", "baixo"))
    g.limpar()
    g.cena("Topologia → Equipamento", "Abrir os detalhes de um equipamento", "Nome “OLT-02”")
    g.fala("Para ver os detalhes de um equipamento, clique no nome dele. Vamos abrir a OLT-02.",
           A("destacar", no("OLT-02") + " a", None), A("clicar", no("OLT-02") + " a", depois=0.2),
           A("esperar_js", LAYOUT + " && !!document.querySelector('.grafico')"))
    g.fala("Esta é a tela do equipamento. Vamos explorá-la em detalhes no próximo capítulo.")
    g.cena("Incidentes (NOC)", "Lista de chamados e filtro", "Filtro de situação")
    g.fala("Por fim, a tela Incidentes, que é a lista de chamados.",
           A("clicar", 'a.nav[href="#/incidentes"]', depois=0.2), A("esperar_js", LAYOUT + " && !!document.querySelector('select[aria-label=Filtro]')"))
    g.fala("No alto, à direita, fica o filtro. Ele mostra todos os chamados, só os ativos ou só os resolvidos.",
           A("destacar", "select[aria-label=Filtro]", "Filtro", "esq"))
    g.fala("Com o filtro em Ativos, a lista fica vazia: não há nenhum chamado aberto agora. Vamos voltar para Todos.",
           A("escolher", "select[aria-label=Filtro]", "ativos"), A("esperar", 2.5),
           A("escolher", "select[aria-label=Filtro]", "todos"))
    g.cena("Incidentes (NOC)", "Contadores e colunas da tabela", "Chips de contagem e cabeçalho")
    g.fala("Ao lado do título, os contadores mostram quantos chamados estão ativos e quantos já foram resolvidos.",
           A("destacar", ".card-cab .chips", None))
    g.fala("A tabela tem uma linha por chamado, com o código, a causa raiz, a prioridade, os clientes afetados, os dependentes "
           "suprimidos, o status e para quem o chamado está atribuído.", A("destacar", ".tabela thead", None, foco=True))
    g.limpar()
    g.nota("Limitação", "A lista não tem busca por texto nem filtro por data: a navegação usa o filtro de situação e os links "
           "entre as telas.", "lim")
    g.fala("Um detalhe importante: a lista não tem campo de busca por texto nem filtro por data. A navegação é feita pelo "
           "filtro de situação e pelos links entre as telas.")
    g.nota(None)
    g.fala("Clicando em qualquer linha, abrimos o chamado. Faremos isso no capítulo sobre chamados.")


def cap04(g):
    A = g.A
    g.ir("#/coletores")
    g.cartela("Capítulo 4", "Monitoramento de rede", "Coleta, estado dos equipamentos e um exemplo de falha.")
    g.esperar(2.8)
    g.cartela(None)
    g.capitulo("4 · Monitoramento de rede")
    g.cena("Coleta e coletores (NOC)", "Como a coleta funciona", "Cartão “Coleta automática”")
    g.fala("Vamos entender como o ProvNOC monitora a rede. O trabalho é feito em ciclos de coleta: a cada ciclo, o sistema "
           "testa cada equipamento por ping e lê informações por SNMP.", A("destacar", "card:Coleta automática", None, foco=True))
    g.fala("Esta tela, Coleta e coletores, mostra como a coleta está configurada. Em produção, a coleta automática fica ligada "
           "e roda um ciclo a cada sessenta segundos, por padrão. Neste ambiente de demonstração ela está desligada, e nós "
           "vamos avançar os ciclos manualmente.")
    g.cena("Coleta e coletores (NOC)", "Coletores remotos", "Cartão “Coletores remotos”")
    g.fala("Abaixo ficam os coletores remotos: pequenos agentes instalados dentro da rede do provedor, que medem os "
           "equipamentos de perto e enviam os resultados para a plataforma por HTTPS.",
           A("destacar", "card:Coletores remotos", None, foco=True))
    g.fala("Se um coletor fica três minutos sem enviar dados, ele aparece como sem sinal, e o Dashboard avisa. "
           "Isso é uma falha na coleta, e não na rede.")
    g.limpar()
    g.cena("Cartela", "Histerese: 3 falhas para cair, 2 respostas para voltar")
    g.cartela("Regra de confirmação", "Histerese", "Evita alarmes falsos por uma perda de pacote isolada.",
              ["Fora do ar: só depois de 3 falhas seguidas", "De volta ao ar: só depois de 2 respostas seguidas",
               "CTOs sem IP (passivas) seguem o estado do equipamento acima delas"])
    g.fala("Uma regra importante evita alarmes falsos: um equipamento só é declarado fora do ar depois de três falhas seguidas, "
           "e só volta a ficar online depois de duas respostas seguidas. Isso se chama histerese.")
    g.fala("As CTOs são passivas, sem endereço IP, então o estado delas acompanha o equipamento acima.")
    g.cartela(None)
    g.ir("#/equipamento/OLT-02", LAYOUT + " && !!document.querySelector('.grafico')")
    g.cena("Equipamento OLT-02", "Identificação do equipamento", "Cartão “Identificação”")
    g.fala("Vamos ver o que o sistema sabe sobre um equipamento. Na tela da OLT-02, o cartão Identificação mostra o tipo, "
           "o estado atual e desde quando, o endereço IP, os clientes, o tempo ligado, chamado de uptime, e a interface de rede "
           "monitorada.", A("destacar", "card:Identificação", None, foco=True))
    g.cena("Equipamento OLT-02", "Hierarquia: pai e filhos", "Cartão “Hierarquia”")
    g.fala("O cartão Hierarquia mostra o pai, o POP-A, e os filhos diretos: as quatro CTOs, com a quantidade de clientes de cada "
           "uma. Os nomes são links, então dá para navegar pela rede a partir daqui.",
           A("destacar", "card:Hierarquia", None, foco=True))
    g.limpar()
    g.cena("Equipamento OLT-02", "Gráfico de tempo de resposta e interface", "Gráfico, resumo e faixa da interface")
    g.fala("Mais abaixo, o gráfico mostra o tempo de resposta do SNMP nas últimas sessenta medições. As barras azuis são "
           "leituras completas; as cinzas indicam que o equipamento respondeu ao ping, mas sem leitura SNMP; e as vermelhas, "
           "que não houve resposta.", A("rolar", "card:Tempo de resposta do SNMP", "start", 20),
           A("destacar", ".grafico", None, foco=True))
    g.fala("Abaixo do gráfico aparecem a última leitura, a média e a máxima, em milissegundos.",
           A("destacar", "txt:média:", None))
    g.fala("E a faixa da interface monitorada mostra, em verde, as leituras em que a porta estava no ar. Se a interface cair "
           "com o equipamento ainda respondendo ao ping, o ProvNOC também abre um chamado, do tipo interface caída.",
           A("destacar", ".faixa", None, foco=True))
    g.limpar()
    g.cena("Cartela", "Exemplo prático: a OLT-02 para de responder")
    g.cartela("Exemplo prático", "A OLT-02 parou de responder", "Vamos simular uma falha e acompanhar o que o sistema mostra.")
    g.fala("Agora, um exemplo prático. Vamos simular que a OLT-02 parou de responder, por exemplo por um rompimento de fibra "
           "ou por uma queda de energia no POP.")
    g.cartela(None)
    g.ir("#/topologia", LAYOUT + " && !!document.querySelector('.simulacao')")
    g.cena("Topologia (NOC)", "Injetar a falha simulada", "Seleção OLT-02 e botão “Injetar falha”")
    g.fala("Na Topologia, no grupo Simulação, o equipamento escolhido é a OLT-02.",
           A("destacar", ".simulacao select", "Equipamento", "baixo"))
    g.fala("Clicamos em Injetar falha. A partir de agora, a OLT-02 e tudo o que depende dela deixam de responder aos testes.",
           A("destacar", "btn:Injetar falha", None), A("clicar", "btn:Injetar falha"))
    g.limpar()
    g.fala("Repare que nada mudou na árvore. O sistema só percebe a falha quando roda um ciclo de coleta.",
           A("destacar", ramo("OLT-02"), None, foco=True))
    g.cena("Topologia (NOC)", "Avançar ciclos: falha 1/3, 2/3 e confirmação", "Botão “Avançar ciclo” e ramo da OLT-02")
    g.fala("Vamos avançar um ciclo. As caixas da OLT-02 e das CTOs abaixo dela agora indicam falha 1/3: os equipamentos não "
           "responderam, mas o sistema ainda está confirmando. Ainda não há chamado.",
           A("limpar"), A("clicar", "btn:Avançar ciclo"), A("esperar", 0.8), A("destacar", ramo("OLT-02"), None, foco=True),
           A("zoom", ramo("OLT-02"), 1.45))
    g.zoom(None)
    g.limpar()
    g.fala("Segundo ciclo: falha 2/3.", A("clicar", "btn:Avançar ciclo"), A("esperar", 0.6),
           A("destacar", no("OLT-02"), None, "cima"))
    g.limpar()
    g.fala("Terceiro ciclo: a falha está confirmada. A OLT-02 fica vermelha, marcada como causa raiz, e as quatro CTOs ficam "
           "laranja, como suprimidas, porque o pai delas está fora do ar.",
           A("clicar", "btn:Avançar ciclo"), A("esperar", 0.8), A("destacar", ramo("OLT-02"), None, foco=True),
           A("zoom", ramo("OLT-02"), 1.45))
    g.fala("É aqui que entra a correlação: em vez de cinco alertas independentes, o ProvNOC abriu um único chamado, "
           "apontando a OLT-02.")
    g.zoom(None)
    g.limpar()
    g.ir("#/dashboard")
    g.cena("Dashboard (NOC)", "Indicadores depois da falha", "Indicadores e linha INC-0003")
    g.fala("No Dashboard, os indicadores mudaram: treze de dezoito equipamentos online, um incidente ativo, duzentos e quarenta "
           "clientes afetados, ou trinta por cento da base, e quatro dependentes suprimidos.",
           A("destacar", ".grid.kpis", None, foco=True))
    g.fala("E o novo chamado, INC-0003, aparece no topo da lista de incidentes recentes, com prioridade Crítica.",
           A("rolar", "card:Incidentes recentes", "center"), A("destacar", linha_inc(1), None, foco=True))
    g.limpar()
    g.ir("#/equipamento/OLT-02", LAYOUT + " && !!document.querySelector('.grafico')")
    g.cena("Equipamento OLT-02", "Estado fora do ar e incidente ativo", "Estado, aviso do incidente e barras vermelhas")
    g.fala("Na tela da OLT-02, o estado agora é Fora do ar, e há um aviso com o link do incidente ativo.",
           A("destacar", "card:Identificação", None, id_="a"), A("destacar", ".notice.bad", "Incidente ativo", "baixo", id_="b"))
    g.limpar()
    g.fala("No gráfico, as últimas barras estão vermelhas: sem resposta.",
           A("rolar", ".grafico", "center"), A("destacar", ".grafico", None, foco=True))
    g.limpar()
    g.cena("Cartela", "Detectar, alertar, investigar e resolver")
    g.cartela("Quatro etapas diferentes", "Detectar, alertar, investigar, resolver", None,
              ["Detectar (sistema): coleta a cada ciclo e confirma a falha após 3 tentativas",
               "Alertar (sistema): registra o alerta, abre um chamado por causa raiz e enfileira o aviso",
               "Investigar (equipe): usa a topologia, o estado do pai, as medições e a linha do tempo",
               "Resolver (equipe): reparo em campo; o ProvNOC confirma a volta e registra no chamado"])
    g.fala("Vale separar quatro etapas. Detectar a falha é trabalho do sistema: a coleta testa os equipamentos e confirma a "
           "falha depois de três tentativas.")
    g.fala("Alertar também é automático: o ProvNOC registra o alerta, abre o chamado pela causa raiz e coloca um aviso na fila "
           "de envio por Telegram e e-mail.")
    g.fala("Investigar a causa é trabalho da equipe, apoiada pelas informações do sistema: a topologia, o estado do equipamento "
           "pai, as medições e a linha do tempo.")
    g.fala("E resolver o problema depende de ação humana, em campo. O ProvNOC não executa reparos nem comandos nos "
           "equipamentos: ele confirma quando o equipamento volta e registra tudo no chamado.")
    g.cartela(None)


def cap05(g):
    A = g.A
    g.ir("#/incidentes")
    g.cartela("Capítulo 5", "Gerenciamento de chamados", "Do chamado aberto pela correlação ao trabalho do técnico de campo.")
    g.esperar(2.8)
    g.cartela(None)
    g.capitulo("5 · Gerenciamento de chamados")
    g.cena("Incidentes (NOC)", "Como os chamados são abertos")
    g.fala("Neste capítulo, vamos ver o módulo de chamados, que no ProvNOC se chamam incidentes.")
    g.nota("Como os chamados são abertos", "Automaticamente, pela correlação, quando uma falha de rede é confirmada. "
           "Não há botão de novo chamado, nem campos de categoria ou de descrição.", "lim")
    g.fala("Primeiro, uma característica importante: no ProvNOC, os chamados são abertos automaticamente pela correlação, "
           "sempre que uma falha de rede é confirmada. Não existe um botão para abrir um chamado manualmente, nem campos de "
           "categoria ou de descrição livre.")
    g.fala("Por isso, o sistema já preenche sozinho as informações do chamado: o código, o equipamento causador, o impacto "
           "e a prioridade.")
    g.nota(None)
    g.cena("Incidentes (NOC)", "Chamado da OLT-02 na lista", "Primeira linha (INC-0003)")
    g.fala("Na lista de incidentes, o chamado da OLT-02 está no topo, com status Aberto.",
           A("destacar", linha_inc(1), None, foco=True))
    g.nota("Prioridade", "Crítica: 200 clientes ou mais · Alta: de 50 a 199 · Baixa: menos de 50.", "")
    g.fala("A prioridade é calculada pelo número de clientes afetados: duzentos clientes ou mais, Crítica; de cinquenta a cento "
           "e noventa e nove, Alta; e abaixo de cinquenta, Baixa.")
    g.nota(None)
    g.fala("Vamos abrir o chamado clicando na linha.", A("clicar", linha_inc(1) + " td:nth-child(2)", depois=0.2),
           A("limpar"), A("esperar_js", LAYOUT + " && !!document.querySelector('ol.linha')"))
    g.cena("Chamado INC-0003", "Cabeçalho e etiquetas", "Título e chips")
    g.fala("No título aparecem o código, INC-0003, e o equipamento causador, a OLT-02, com a data e a hora de abertura.",
           A("destacar", ".top-texto", None))
    g.fala("Logo abaixo, as etiquetas resumem o chamado: o status, a prioridade, os clientes afetados e para quem ele está "
           "atribuído. Todo chamado novo é atribuído ao perfil NOC.", A("destacar", "#conteudo > .chips", None, foco=True))
    g.cena("Chamado INC-0003", "Causa raiz, impacto e suprimidos", "Cartões “Causa raiz”, “Impacto” e “Alertas suprimidos”")
    g.fala("O cartão Causa raiz mostra o equipamento, o tipo e o pai, com o estado do pai. Aqui o pai, POP-A, está online: "
           "sinal de que o problema está na própria OLT-02 ou no enlace entre ela e o POP.",
           A("destacar", "card:Causa raiz", None, foco=True))
    g.fala("O cartão Impacto repete o status e a prioridade e mostra os clientes, os equipamentos afetados e quando o chamado "
           "foi resolvido.", A("destacar", "card:Impacto", None, foco=True))
    g.fala("Em Alertas suprimidos estão as CTOs que caíram junto. Elas não abriram chamados próprios.",
           A("destacar", "card:Alertas suprimidos", None, foco=True))
    g.cena("Chamado INC-0003", "Linha do tempo e ações", "Cartões “Linha do tempo” e “Ações”")
    g.fala("No fim da página fica a Linha do tempo: o histórico do chamado, com data, hora e autor de cada registro. O sistema "
           "anotou a causa raiz, os dependentes suprimidos, a abertura com a prioridade e a atribuição ao NOC.",
           A("rolar", "card:Linha do tempo", "start", 20), A("destacar", "card:Linha do tempo", None, foco=True))
    g.fala("O cartão Ações mostra apenas as ações permitidas para o seu perfil e para o status atual do chamado.",
           A("destacar", "card:Ações", None, foco=True))
    g.limpar()
    g.cena("Cartela", "Fluxo de status do chamado")
    g.cartela("Andamento do chamado", "Aberto → Em atendimento → Resolvido → Fechado", None,
              ["Aberto: chamado novo, ainda sem ninguém atendendo", "Em atendimento: alguém assumiu o chamado",
               "Aguardando: parado à espera de peça, acesso ao local ou terceiros",
               "Resolvido: o equipamento voltou; aguarda a confirmação do técnico", "Fechado: atendimento encerrado"])
    g.fala("O andamento segue estes status. Aberto: chamado novo. Em atendimento: alguém assumiu. Aguardando: o trabalho está "
           "parado à espera de algo, como uma peça ou o acesso ao local. Resolvido: o equipamento voltou a funcionar. "
           "E Fechado: o atendimento foi encerrado.")
    g.fala("Um chamado resolvido ainda pode voltar para Em atendimento, se o problema não estiver de fato corrigido.")
    g.cartela(None)
    g.cena("Chamado INC-0003", "NOC assume o chamado", "Botão “Assumir / em atendimento”")
    g.fala("Como operadora do NOC, a Ana clica em Assumir, em atendimento.",
           A("destacar", "btn:Assumir / em atendimento", None), A("clicar", "btn:Assumir / em atendimento"),
           A("esperar_js", "document.body.innerText.includes('Em atendimento')"))
    g.limpar()
    g.fala("O status muda para Em atendimento, e a linha do tempo registra a alteração, com o nome de usuário de quem fez.",
           A("destacar", "ol.linha li:last-child", None, foco=True))
    g.cena("Chamado INC-0003", "Delegar ao técnico de campo", "Botão “Atribuir a Técnico de campo”")
    g.fala("Como o reparo exige ida a campo, a Ana usa o botão Atribuir a Técnico de campo.",
           A("limpar"), A("rolar", "card:Ações", "center"), A("destacar", "btn:Atribuir a Técnico de campo", None),
           A("clicar", "btn:Atribuir a Técnico de campo"), A("esperar_js", "document.body.innerText.includes('Atribuído a Técnico de campo')"))
    g.limpar()
    g.fala("O chamado passa a aparecer para o perfil Técnico de campo, e a atribuição também entra na linha do tempo.",
           A("rolar", "card:Linha do tempo", "start", 20), A("destacar", "ol.linha li:last-child", None, foco=True))
    g.limpar()
    g.nota("Limitação", "A atribuição é por perfil (NOC ou Técnico de campo), não para uma pessoa. Não há campo de observações: "
           "o histórico é formado pelas mudanças de status e de atribuição.", "lim")
    g.fala("A atribuição é feita por perfil, NOC ou técnico de campo, e não para uma pessoa específica. Também não há campo para "
           "escrever observações: o registro do chamado é formado pelas mudanças de status e de atribuição, que o sistema anota "
           "automaticamente.")
    g.nota(None)
    # cliente sem internet
    g.cena("Cartela", "Exemplo: cliente liga sem internet")
    g.cartela("Exemplo do dia a dia", "Um cliente ligou: está sem internet", "Como o ProvNOC ajuda o atendente a responder.")
    g.fala("Agora, um exemplo do dia a dia: um cliente liga dizendo que está sem internet. Como o ProvNOC ajuda o atendente?")
    g.cartela(None)
    g.ir("#/topologia", LAYOUT + " && !!document.querySelector('.legenda')")
    g.nota("Limitação", "O ProvNOC não cadastra clientes nem registra a ligação do cliente: guarda só quantos clientes há em cada "
           "CTO. O atendimento ao cliente fica no sistema de gestão do provedor.", "lim")
    g.fala("Primeiro, um esclarecimento: o ProvNOC não cadastra clientes individuais nem registra a ligação do cliente. Ele guarda "
           "apenas quantos clientes há em cada CTO. O registro do atendimento ao cliente continua no sistema de gestão do provedor.")
    g.nota(None)
    g.cena("Topologia (NOC)", "Localizar a CTO do cliente", "CTO-06 (suprimida) abaixo da OLT-02")
    g.fala("O que o atendente pode fazer é consultar a situação da rede. Pelo sistema de gestão, ele descobre em qual caixa "
           "o cliente está ligado: digamos, a CTO-06.", A("rolar", ramo("OLT-02"), "center"), A("destacar", no("CTO-06"), "CTO do cliente", "cima"))
    g.fala("Na Topologia, a CTO-06 está laranja, suprimida, logo abaixo da OLT-02, que está fora do ar.",
           A("destacar", no("OLT-02"), "Causa raiz", "dir", id_="b"), A("zoom", ramo("OLT-02"), 1.4))
    g.fala("Então o problema do cliente faz parte de uma falha já conhecida, o chamado INC-0003, que está em atendimento. "
           "O atendente pode informar que há uma falha na região e que a equipe já está trabalhando nela.")
    g.zoom(None)
    g.limpar()
    g.fala("Se a CTO do cliente estivesse verde, com toda a cadeia acima online, a falha provavelmente seria individual, "
           "na casa do cliente ou no cabo até ela. Esse tipo de problema fica fora do monitoramento do ProvNOC e deve ser "
           "registrado no sistema de atendimento do provedor.", A("rolar", None), A("destacar", no("CTO-01"), "Online", "dir"))
    g.limpar()
    # técnico
    g.cena("Login (técnico)", "Trocar de usuário: Ana sai, Tiago entra", "Botão Sair; campos de login")
    g.fala("Agora, o lado do técnico de campo. A Ana sai do sistema, e o Tiago, técnico, entra com o usuário dele.",
           A("clicar", "btn:Sair"), A("esperar_js", "!!document.querySelector('#usuario')"), A("esperar", 0.4))
    entrar(g, "tiago")
    g.cena("Dashboard (técnico)", "Menu reduzido do técnico", "Menu lateral")
    g.fala("Repare que o menu do técnico é menor: só a seção Operação. Não há telas de administração.",
           A("destacar", ".side nav", None, foco=True))
    g.limpar()
    g.ir("#/incidentes")
    g.cena("Incidentes (técnico)", "Chamados visíveis ao técnico", "Linha do INC-0003")
    g.fala("Na lista de incidentes, o Tiago vê o chamado da OLT-02, porque ele foi atribuído ao técnico de campo. Os chamados "
           "que continuam com o NOC não aparecem para ele.", A("destacar", linha_inc(1), None, foco=True))
    g.fala("No chamado, as ações do técnico são Marcar como aguardando e Resolver.",
           A("clicar", linha_inc(1) + " td:nth-child(2)", depois=0.2), A("limpar"),
           A("esperar_js", LAYOUT + " && !!document.querySelector('ol.linha')"),
           A("rolar", "card:Ações", "center"), A("destacar", "card:Ações", None, foco=True))
    g.limpar()
    g.cena("Chamado INC-0003 (técnico)", "Aguardando e de volta ao atendimento", "Botões de status")
    g.fala("Suponha que o Tiago chegou ao POP e precisa esperar a liberação do acesso ao local. Ele marca o chamado como "
           "Aguardando.", A("destacar", "btn:Marcar como aguardando", None), A("clicar", "btn:Marcar como aguardando"),
           A("esperar_js", "!!document.querySelector('.chips .chip.warn') && document.body.innerText.includes('Aguardando')"))
    g.limpar()
    g.fala("Com o acesso liberado, ele volta o chamado para Em atendimento.",
           A("rolar", "card:Ações", "center"), A("destacar", "btn:Assumir / em atendimento", None),
           A("clicar", "btn:Assumir / em atendimento"), A("esperar", 1.0))
    g.limpar()
    g.cena("Chamado INC-0003 (técnico)", "Tentar resolver com o equipamento fora do ar", "Botão “Resolver” e aviso de erro")
    g.fala("E se o técnico tentar resolver o chamado antes de o equipamento voltar?",
           A("rolar", "card:Ações", "center"), A("destacar", "btn:Resolver", None))
    # o aviso de erro some em 6 s: o clique e o destaque ficam na mesma fala
    g.fala("Vamos clicar em Resolver. O sistema recusa: a OLT-02 ainda está fora do ar.",
           A("clicar", "btn:Resolver", depois=0.1), A("esperar_js", "!!document.querySelector('.toast.bad')"),
           A("destacar", ".toast.bad", None, foco=True))
    g.fala("Um chamado só pode ser resolvido quando a causa raiz volta a responder. Isso evita encerrar um problema que "
           "ainda não foi corrigido.")
    g.limpar()
    g.cena("Equipamento OLT-02 (técnico)", "IP restrito ao NOC e ao gestor", "Linha “Endereço IP”")
    g.fala("Na tela do equipamento, o técnico vê o estado e as medições, mas o endereço IP aparece como restrito ao NOC e "
           "ao gestor.", A("ir", "#/equipamento/OLT-02", LAYOUT + " && !!document.querySelector('.grafico')"),
           A("destacar", "txt:restrito ao NOC", None, foco=True))
    g.limpar()
    g.fala("No próximo capítulo, vamos acompanhar a investigação e a resolução dessa falha até o encerramento do chamado.")


def cap06(g):
    A = g.A
    g.cartela("Capítulo 6", "Investigação e resolução de problemas", "Um roteiro em sete passos, do alerta ao encerramento.")
    g.fala("Este capítulo junta as peças em um roteiro de investigação, passo a passo, sempre separando o que o sistema faz "
           "do que depende da equipe.")
    g.cartela(None)
    g.capitulo("6 · Investigação e resolução")
    g.cena("Login (NOC)", "Tiago sai; Ana volta a entrar")
    g.fala("Como quem coordena a investigação é o NOC, o Tiago sai e a Ana volta a entrar.",
           A("clicar", "btn:Sair"), A("esperar_js", "!!document.querySelector('#usuario')"), A("esperar", 0.4))
    entrar(g, "ana")
    g.cena("Dashboard (NOC)", "Passo 1: tomar conhecimento", "Indicadores")
    g.fala("Passo um: tomar conhecimento. O sistema percebe a falha sozinho e mostra no Dashboard e nas listas, que se "
           "atualizam a cada dez segundos.", A("destacar", ".grid.kpis", None, foco=True))
    g.limpar()
    g.ir("#/notificacoes")
    g.cena("Notificações (NOC)", "Passo 1: o aviso de chamado aberto", "Linha do aviso em “Avisos recentes”")
    g.fala("Ao mesmo tempo, o sistema coloca um aviso na fila de notificações. Com o Telegram ou o e-mail configurados, a equipe "
           "recebe a mensagem de chamado aberto, com a causa raiz, a prioridade e os clientes afetados.",
           A("rolar", "card:Avisos recentes", "start", 20), A("destacar", "card:Avisos recentes >> tbody tr:first-child", None, foco=True))
    g.fala("Neste ambiente de teste não há canal configurado nem envio automático, então o aviso aparece aqui, na fila.")
    g.limpar()
    g.ir("#/incidentes")
    g.cena("Chamado INC-0003 (NOC)", "Passos 2 e 3: consultar e identificar", "Cartão “Causa raiz” (pai online)")
    g.fala("Passo dois: consultar as informações. No chamado, a equipe vê o equipamento causador, o impacto e os equipamentos "
           "que caíram junto.", A("clicar", linha_inc(1) + " td:nth-child(2)", depois=0.2),
           A("esperar_js", LAYOUT + " && !!document.querySelector('ol.linha')"), A("destacar", ".grid.cols", None, foco=True))
    g.fala("Passo três: identificar o ponto da falha. O pai da OLT-02, o POP-A, está online. Então a falha está na OLT-02 "
           "ou no enlace entre ela e o POP. Esse raciocínio é da equipe; o sistema fornece os dados.",
           A("destacar", "txt:POP-A (online)", "Pai online", "dir"))
    g.limpar()
    g.cena("Equipamento OLT-02 (NOC)", "Passo 3: desde quando está fora do ar", "Estado, gráfico")
    g.fala("Na tela do equipamento, o horário ao lado do estado mostra desde quando a OLT-02 está fora do ar, e o gráfico mostra "
           "o momento em que as respostas pararam.",
           A("ir", "#/equipamento/OLT-02", LAYOUT + " && !!document.querySelector('.grafico')"),
           A("destacar", "txt:desde", None, "cima"))
    g.fala("Quando um equipamento volta, o sistema também avisa nesta tela se o uptime diminuiu, o que indica que ele reiniciou.")
    g.limpar()
    g.ir("#/incidentes")
    g.cena("Chamado INC-0003 (NOC)", "Passos 4 e 5: consultar e acompanhar", "Linha do tempo")
    g.fala("Passo quatro: registrar ou consultar o chamado. Ele já foi aberto pelo sistema; não é preciso cadastrar nada. "
           "A equipe consulta o chamado existente e atua sobre ele.",
           A("clicar", linha_inc(1) + " td:nth-child(2)", depois=0.2), A("esperar_js", LAYOUT + " && !!document.querySelector('ol.linha')"))
    g.fala("Passo cinco: acompanhar o atendimento. A linha do tempo mostra cada passo: quem assumiu, quando foi atribuído ao "
           "técnico, quando ficou aguardando e quando voltou ao atendimento.",
           A("rolar", "card:Linha do tempo", "start", 20), A("destacar", "card:Linha do tempo", None, foco=True))
    g.limpar()
    g.cena("Chamado INC-0003 (NOC)", "Passo 6: registrar as ações (limitação)")
    g.nota("Limitação", "Não há campo de observações ou procedimentos. Detalhes do reparo (fibra emendada, placa trocada) "
           "ficam em outro sistema, como as ordens de serviço do provedor.", "lim")
    g.fala("Passo seis: registrar as ações executadas. Aqui há uma limitação: o ProvNOC não tem campo de observações nem de "
           "procedimentos. O que fica registrado são as mudanças de status e de atribuição, com autor e horário.")
    g.fala("Os detalhes técnicos do reparo, como a fibra emendada ou a placa trocada, precisam ser anotados em outro lugar, "
           "como o sistema de ordens de serviço do provedor.")
    g.nota(None)
    g.ir("#/topologia", LAYOUT + " && !!document.querySelector('.simulacao')")
    g.cena("Topologia (NOC)", "O reparo (simulado) e a volta do equipamento", "Botões “Reparar falha” e “Avançar ciclo”")
    g.fala("Agora, o reparo. Em campo, o técnico emendou a fibra. Na simulação, representamos isso com o botão Reparar falha, "
           "que só o perfil NOC tem.", A("destacar", "btn:Reparar falha", None), A("clicar", "btn:Reparar falha"))
    g.limpar()
    g.fala("No próximo ciclo, a OLT-02 responde de novo, mas ainda não volta a ficar online: a histerese exige duas respostas "
           "seguidas.", A("clicar", "btn:Avançar ciclo"), A("esperar", 0.6), A("destacar", ramo("OLT-02"), None, foco=True))
    g.limpar()
    g.fala("No segundo ciclo, a OLT-02 e as CTOs voltam a ficar verdes.",
           A("clicar", "btn:Avançar ciclo"), A("esperar", 0.8), A("destacar", ramo("OLT-02"), None, foco=True))
    g.limpar()
    g.ir("#/incidentes")
    g.cena("Chamado INC-0003 (NOC)", "Resolução automática", "Status Resolvido e linha do tempo")
    g.fala("No chamado, o sistema mudou o status para Resolvido sozinho e anotou na linha do tempo que a OLT-02 voltou a "
           "responder, e que o incidente aguarda a confirmação do técnico. Um aviso de chamado resolvido também vai para a fila.",
           A("clicar", linha_inc(1) + " td:nth-child(2)", depois=0.2), A("esperar_js", LAYOUT + " && !!document.querySelector('ol.linha')"),
           A("destacar", "#conteudo > .chips", None), A("esperar", 2.5),
           A("rolar", "card:Linha do tempo", "start", 20), A("destacar", "ol.linha li:last-child", None, foco=True))
    g.limpar()
    g.nota("Equipamento oscilando", "Se a mesma causa raiz cair de novo em até 30 minutos, antes do fechamento, o mesmo chamado "
           "é reaberto. Na 3ª reabertura ele vira “oscilando” e os avisos de cada queda param.", "")
    g.fala("Se o mesmo equipamento cair de novo em até trinta minutos, antes de o técnico fechar o chamado, o sistema reabre o "
           "mesmo chamado em vez de abrir outro. Na terceira reabertura, ele marca o chamado como oscilando e para de enviar "
           "avisos a cada queda.")
    g.nota(None)
    g.cena("Chamado INC-0003 (técnico)", "Passo 7: o técnico fecha o chamado", "Botão “Fechar”")
    g.fala("Passo sete: documentar a conclusão. Quem confirma o encerramento é o técnico. O Tiago entra no sistema...",
           A("clicar", "btn:Sair"), A("esperar_js", "!!document.querySelector('#usuario')"), A("esperar", 0.4))
    entrar(g, "tiago")
    g.ir("#/incidentes")
    g.fala("... abre o chamado e clica em Fechar.",
           A("clicar", linha_inc(1) + " td:nth-child(2)", depois=0.2), A("esperar_js", LAYOUT + " && !!document.querySelector('ol.linha')"),
           A("rolar", "card:Ações", "center"), A("destacar", "btn:Fechar", None), A("clicar", "btn:Fechar"),
           A("esperar_js", CHIP % "Fechado"))
    g.limpar()
    g.fala("O chamado fica com o status Fechado, e a linha do tempo guarda o histórico completo, do primeiro alerta ao "
           "encerramento.", A("rolar", None), A("destacar", "#conteudo > .chips", None), A("esperar", 2),
           A("rolar", "card:Linha do tempo", "start", 20), A("destacar", "card:Linha do tempo", None, foco=True))
    g.limpar()
    g.cena("Cartela", "O que é do sistema e o que é da equipe")
    g.cartela("Resumo", "Sistema × equipe", None,
              ["Sistema: coleta, confirma a falha, acha a causa raiz, calcula o impacto, abre e resolve o chamado, enfileira avisos",
               "Equipe: investiga a causa, vai a campo, faz o reparo, atualiza o andamento e fecha o chamado",
               "Fora do ProvNOC: atendimento ao cliente, ordens de serviço e anotações técnicas do reparo"])
    g.fala("Resumindo: o sistema coleta, confirma a falha, encontra a causa raiz, calcula o impacto, abre e resolve o chamado "
           "e enfileira os avisos.")
    g.fala("A equipe investiga, vai a campo, faz o reparo, atualiza o andamento e fecha o chamado. E o atendimento ao cliente "
           "e as anotações técnicas do reparo ficam em outros sistemas do provedor.")
    g.cartela(None)


def cap07(g):
    A = g.A
    g.cartela("Capítulo 7", "Painel administrativo", "Usuários, topologia, coletores, avisos, manutenções, backup e conta.")
    g.fala("O painel administrativo é usado principalmente pelo gestor. Vamos sair e entrar como Carla, gestora do provedor.")
    g.cartela(None)
    g.capitulo("7 · Painel administrativo")
    g.cena("Login (gestor)", "Tiago sai; Carla entra")
    g.fala("O Tiago sai do sistema e a Carla entra.", A("clicar", "btn:Sair"),
           A("esperar_js", "!!document.querySelector('#usuario')"), A("esperar", 0.4))
    entrar(g, "carla")
    g.cena("Dashboard (gestor)", "Menu completo de administração", "Seção Administração")
    g.fala("O menu da gestora tem a seção Administração completa: Importar topologia, Coleta e coletores, Notificações, Backup "
           "e Usuários e perfis.", A("destacar", '.side a.nav[href="#/importar"]', None, id_="a"),
           A("destacar", '.side a.nav[href="#/usuarios"]', "Administração", "dir", id_="b"))
    g.limpar()
    # usuários
    g.ir("#/usuarios", LAYOUT + " && !!document.querySelector('#n-usuario')")
    g.cena("Usuários e perfis", "Cadastrar um novo usuário", "Formulário “Novo usuário”")
    g.fala("Em Usuários e perfis, o gestor cadastra as pessoas que vão usar o sistema.",
           A("destacar", "form.card.form", None, foco=True))
    g.limpar()
    g.fala("No campo Usuário, digite o nome de acesso: de três a trinta caracteres, com letras minúsculas, números, ponto, "
           "sublinhado ou hífen.", A("destacar", "#n-usuario", None), A("digitar", "#n-usuario", "joao.noc", 10))
    g.fala("Em Nome, o nome como deve aparecer no sistema.", A("destacar", "#n-nome", None),
           A("digitar", "#n-nome", "João Pereira", 12))
    g.fala("Em Senha, uma senha inicial com pelo menos doze caracteres. Ela não é mostrada depois: repasse à pessoa por um canal "
           "seguro e peça que ela troque no primeiro acesso.", A("destacar", "#n-senha", None),
           A("digitar", "#n-senha", SENHA_JOAO, 16))
    g.fala("Em Perfil, escolha NOC, Técnico de campo ou Gestor.", A("destacar", "#n-perfil", None),
           A("escolher", "#n-perfil", "noc"))
    g.limpar()
    g.fala("Clicando em Criar usuário, a pessoa aparece na tabela de usuários.",
           A("clicar", "btn:Criar usuário"), A("esperar_js", "document.body.innerText.includes('joao.noc')"),
           A("rolar", "card:Usuários", "start", 20), A("destacar", 'tr:has(select[aria-label="Perfil de joao.noc"])', None, foco=True))
    g.cena("Usuários e perfis", "Tabela de usuários e ações", "Colunas, seletor de perfil, Redefinir senha, Desativar")
    g.fala("A tabela mostra o usuário, o nome, o perfil, se a conta está ativa, se a verificação em duas etapas está ligada e o "
           "último acesso.", A("destacar", "card:Usuários >> thead", None))
    g.fala("O perfil pode ser trocado direto na tabela, por esta lista. A mudança vale na hora.",
           A("destacar", 'select[aria-label="Perfil de joao.noc"]', "Perfil", "esq"))
    g.fala("Nos botões da linha, o gestor pode redefinir a senha de quem esqueceu, o que também desbloqueia a conta e encerra "
           "as sessões abertas da pessoa; e pode desativar a conta, que deixa de entrar no sistema sem perder o histórico.",
           A("destacar", "tr:has(select[aria-label=\"Perfil de joao.noc\"]) .actions", None, foco=True))
    g.fala("Para quem ativou a verificação em duas etapas e perdeu o celular, aparece também o botão Remover 2FA.")
    g.limpar()
    g.cena("Usuários e perfis", "Log de auditoria", "Cartão “Log de auditoria”")
    g.fala("Mais abaixo fica o Log de auditoria, com os últimos cinquenta registros: quem fez o quê, quando e de qual endereço.",
           A("rolar", "card:Log de auditoria", "start", 20), A("destacar", "card:Log de auditoria", None, foco=True))
    g.fala("Ali estão, por exemplo, a criação do usuário que acabamos de fazer, as mudanças de status e de atribuição dos "
           "chamados, as ações de simulação e a tentativa de login com senha errada do início do vídeo.")
    g.limpar()
    # importação
    g.ir("#/importar", LAYOUT + " && !!document.querySelector('textarea.csv')")
    g.cena("Importar topologia", "Formato do CSV e origens", "Texto de ajuda, botões e painel do ERP")
    g.fala("Em Importar topologia, o gestor ou o NOC cadastram os equipamentos em massa. O formato principal é uma planilha CSV, "
           "com as colunas nome, tipo e pai, e, se quiser, IP, clientes e pai reserva, que é o segundo caminho em uma rede em anel.",
           A("destacar", "card:Arquivo >> p.muted", None, foco=True))
    g.fala("Você pode escolher um arquivo, colar o conteúdo na caixa de texto ou usar o exemplo. Este painel atualiza o número de "
           "clientes por CTO a partir do relatório exportado pelo ERP, sem guardar nomes, CPF ou endereços.",
           A("destacar", "card:Arquivo >> .actions.secao", None, id_="a"), A("destacar", ".erp", None, id_="b"))
    g.fala("Os botões Buscar do Zabbix e Sugerir pelo LLDP aparecem quando essas integrações estão configuradas. "
           "Neste ambiente elas não estão.")
    g.limpar()
    g.cena("Importar topologia", "Exemplo → Analisar → Confirmar", "Botões “Usar exemplo”, “Analisar”, “Confirmar importação”")
    g.fala("Vamos usar o exemplo: uma OLT-04 ligada ao POP-B, com duas CTOs.",
           A("clicar", "btn:Usar exemplo"), A("esperar", 0.6), A("destacar", "textarea.csv", None, foco=True))
    g.limpar()
    g.fala("Clicando em Analisar, o sistema confere o arquivo antes de gravar qualquer coisa. A análise mostra o que será criado, "
           "atualizado ou mantido, e aponta erros linha por linha. Se houver erro, nada é gravado.",
           A("clicar", "btn:Analisar"), A("esperar_js", "!!TUT.q('card:Análise')"),
           A("rolar", "card:Análise", "start", 20), A("destacar", "card:Análise", None, foco=True))
    g.limpar()
    g.fala("Está tudo certo, então clicamos em Confirmar importação. O sistema grava tudo de uma vez e nos leva para a topologia.",
           A("rolar", "#confirmar", "center"), A("destacar", "#confirmar", None), A("clicar", "#confirmar", depois=0.2),
           A("esperar_js", LAYOUT + " && !!document.querySelector('.legenda')"))
    g.cena("Topologia (gestor)", "Equipamentos importados na árvore", "Ramo da OLT-04")
    g.fala("A OLT-04 e as duas CTOs já aparecem na árvore, abaixo do POP-B.",
           A("rolar", ramo("OLT-04"), "center"), A("destacar", ramo("OLT-04"), None, foco=True))
    g.limpar()
    g.ir("#/importar", LAYOUT + " && !!document.querySelector('textarea.csv')")
    g.cena("Importar topologia", "Desfazer a importação", "Cartão “Importações recentes”, botão “Desfazer”")
    g.fala("Se algo saiu errado, a importação mais recente pode ser desfeita. Em Importações recentes, clicamos em Desfazer "
           "e confirmamos. Os equipamentos criados são apagados e os valores anteriores voltam.",
           A("rolar", "card:Importações recentes", "start", 20), A("destacar", "btn:Desfazer", None),
           A("clicar", "btn:Desfazer"), A("esperar", 0.6), A("destacar", "btn:Confirmar: desfazer", None),
           A("clicar", "btn:Confirmar: desfazer"), A("esperar_js", "!!document.querySelector('.toast.ok')"))
    g.limpar()
    # coletores
    g.ir("#/coletores", LAYOUT + " && !!document.querySelector('#c-nome')")
    g.sigilo(True)
    g.cena("Coleta e coletores (gestor)", "Registrar um coletor remoto", "Campo nome e botão “Registrar coletor”")
    g.fala("Em Coleta e coletores, o gestor registra os coletores remotos. Basta dar um nome, como o do POP onde o agente vai "
           "ficar, e clicar em Registrar coletor.", A("rolar", "#c-nome", "center"), A("digitar", "#c-nome", "pop-centro", 10),
           A("clicar", "btn:Registrar coletor"), A("esperar_js", "!!document.querySelector('.destaque-card')"), A("rolar", None))
    g.cena("Coleta e coletores (gestor)", "Token mostrado uma única vez (borrado no vídeo)", "Cartão do token")
    g.fala("O sistema mostra o token de acesso do coletor e as linhas prontas para o arquivo de configuração do agente. "
           "Por segurança, o token está borrado neste vídeo.", A("destacar", ".destaque-card", None, foco=True))
    g.fala("Ele aparece uma única vez: o banco guarda apenas o hash, uma espécie de impressão digital do token. Quem perder o token "
           "revoga o coletor e registra outro.")
    g.limpar()
    g.fala("Na tabela, cada coletor aparece com a situação, o último sinal e o último IP. Se um coletor for perdido ou "
           "comprometido, o botão Revogar invalida o token na hora.",
           A("clicar", "btn:Já guardei o token"), A("esperar", 0.8), A("rolar", "card:Coletores remotos", "start", 20),
           A("destacar", "card:Coletores remotos >> .tabela", None, foco=True), A("clicar", "btn:Revogar"), A("esperar", 0.5),
           A("clicar", "btn:Confirmar: revogar"), A("esperar_js", "document.body.innerText.includes('Revogado')"))
    g.limpar()
    g.sigilo(False)
    # notificações
    g.ir("#/notificacoes")
    g.cena("Notificações (gestor)", "Canais e destino dos avisos", "Cartões “Canais” e “Destino dos avisos”")
    g.fala("Em Notificações ficam os avisos por Telegram e e-mail: chamado aberto, resolvido e reaberto, equipamento oscilando, "
           "coletor sem sinal e de volta, e backup que falhou.", A("destacar", "card:Canais", None, foco=True))
    g.fala("O robô do Telegram e o servidor de e-mail são configurados no servidor da plataforma, pelo administrador. "
           "Neste ambiente de demonstração eles não estão configurados, por isso aparecem como indisponíveis.",
           A("destacar", "card:Canais >> dl", None))
    g.limpar()
    g.fala("Cada provedor define para onde vão os seus avisos: em Alterar destino, informe o número do chat do grupo do NOC no "
           "Telegram e até cinco e-mails da equipe. Depois, o botão Enviar teste confere se a mensagem chega.",
           A("clicar", "btn:Alterar destino"), A("esperar_js", "!!document.querySelector('#d-chat')"),
           A("destacar", "form.card.form", None, foco=True), A("esperar", 3), A("clicar", "btn:Cancelar"))
    g.limpar()
    g.fala("Abaixo, o histórico mostra cada aviso e o resultado do envio.",
           A("rolar", "card:Avisos recentes", "start", 20), A("destacar", "card:Avisos recentes", None, foco=True))
    g.limpar()
    # manutenções
    g.ir("#/manutencoes", LAYOUT + " && !!document.querySelector('#m-equip')")
    g.cena("Manutenções (gestor)", "Agendar uma janela de manutenção", "Formulário “Agendar manutenção”")
    g.fala("No menu Operação, a tela Manutenções serve para agendar trabalhos planejados. Durante a janela, o equipamento e tudo "
           "o que está abaixo dele não abrem chamado nem mandam aviso, mas a coleta continua registrando tudo.",
           A("destacar", "form.card.form", None, foco=True))
    g.limpar()
    g.fala("Escolhemos o equipamento, a OLT-03. Deixamos o início vazio, o que significa agora, mantemos a duração de duas horas "
           "e informamos o motivo: troca da placa PON.",
           A("escolher", "#m-equip", "OLT-03"), A("destacar", "#m-inicio", "Vazio = agora", "cima"), A("esperar", 1.2),
           A("destacar", "#m-duracao", None), A("esperar", 1), A("digitar", "#m-motivo", "Troca da placa PON", 12))
    g.limpar()
    g.fala("Clicando em Agendar, a janela aparece como Em andamento. Uma janela pode durar até setenta e duas horas e ser "
           "agendada com até noventa dias de antecedência.",
           A("clicar", "btn:Agendar"), A("esperar_js", "document.body.innerText.includes('Em andamento')"),
           A("rolar", "card:Janelas", "start", 20), A("destacar", "card:Janelas >> tbody tr:first-child", None, foco=True))
    g.limpar()
    g.cena("Topologia (gestor)", "Marca “em manutenção”", "Caixa da OLT-03")
    g.fala("Na Topologia, a OLT-03 mostra a marca em manutenção.",
           A("ir", "#/topologia", LAYOUT + " && !!document.querySelector('.legenda')"), A("rolar", no("OLT-03"), "center"),
           A("destacar", no("OLT-03"), "em manutenção", "dir"))
    g.limpar()
    g.ir("#/manutencoes", LAYOUT + " && !!document.querySelector('#m-equip')")
    g.fala("Terminado o trabalho, o botão Encerrar agora finaliza a janela. Se ela ainda não tivesse começado, o botão seria "
           "Cancelar. As duas ações ficam na auditoria.",
           A("rolar", "card:Janelas", "start", 20), A("destacar", "btn:Encerrar agora", None), A("clicar", "btn:Encerrar agora"),
           A("esperar_js", "document.body.innerText.includes('Encerrada')"))
    g.limpar()
    # backup
    g.ir("#/backup")
    g.cena("Backup (gestor)", "Último backup e backup na hora", "Cartão “Último backup”, botão “Fazer backup agora”")
    g.fala("Em Backup, a gestão da plataforma acompanha as cópias do banco de dados. O cartão mostra o último backup, quem fez "
           "e o conteúdo.", A("destacar", "card:Último backup", None, foco=True))
    g.fala("O botão Fazer backup agora gera uma cópia na hora. Neste ambiente, cada backup também é restaurado em um banco "
           "temporário e conferido tabela por tabela, para garantir que a cópia funciona.",
           A("limpar"), A("destacar", "btn:Fazer backup agora", None), A("clicar", "btn:Fazer backup agora"),
           A("esperar_js", "!!document.querySelector('.toast.ok')", 60))
    g.limpar()
    g.fala("O backup automático e a quantidade de cópias guardadas são definidos no servidor. A restauração só é feita pelo "
           "terminal, em um banco novo e vazio, para ninguém sobrescrever o banco em uso com um clique.",
           A("destacar", "card:Backup automático", None, id_="a"), A("destacar", "card:Como funciona", None, id_="b"))
    g.limpar()
    g.cena("Backup (gestor)", "Telas só da plataforma")
    g.fala("O Backup aparece apenas para quem pertence ao provedor que hospeda a plataforma. Os outros provedores atendidos pela "
           "mesma instalação não veem esta tela.")
    # minha conta
    g.cena("Minha conta", "Trocar senha e verificação em duas etapas", "Cartões “Trocar senha” e “Verificação em duas etapas”")
    g.fala("Por fim, a tela Minha conta, que qualquer usuário abre clicando no próprio nome, no canto inferior esquerdo.",
           A("destacar", ".me-id", None), A("clicar", ".me-id", depois=0.2),
           A("esperar_js", LAYOUT + " && !!document.querySelector('#s-atual')"))
    g.limpar()
    g.fala("Aqui cada pessoa troca a própria senha: informa a atual, a nova, com pelo menos doze caracteres, e repete a nova. "
           "Ao trocar, as outras sessões abertas com a conta são encerradas.",
           A("destacar", "card:Trocar senha", None, foco=True))
    g.fala("E aqui se ativa a verificação em duas etapas. Depois de confirmar a senha, o sistema mostra um QR code para ler com "
           "um aplicativo autenticador, como o Google Authenticator ou o Microsoft Authenticator, e pede um código para confirmar.",
           A("rolar", "card:Verificação em duas etapas", "start", 20), A("destacar", "card:Verificação em duas etapas", None, foco=True))
    g.fala("Na ativação, aparecem oito códigos de recuperação, para usar se o celular for perdido.")
    g.limpar()
    g.nota("Sem tela na interface", "Intervalo da coleta, credenciais SNMP, retenção das medições, robô do Telegram, servidor de "
           "e-mail e cadastro de novos provedores ficam no servidor (arquivo .env e terminal).", "lim")
    g.fala("Algumas configurações não têm tela e ficam no servidor: o intervalo da coleta, as credenciais SNMP, a retenção das "
           "medições, o robô do Telegram e o servidor de e-mail. O cadastro de novos provedores também é feito pelo terminal.")
    g.nota(None)


def cap08(g):
    A = g.A
    g.ir("#/dashboard")
    g.cartela("Capítulo 8", "Relatórios, indicadores e histórico", "O que dá para acompanhar pelas telas do sistema.")
    g.esperar(2.8)
    g.cartela(None)
    g.capitulo("8 · Relatórios, indicadores e histórico")
    g.cena("Dashboard (gestor)", "O que existe (e o que não existe) de relatórios")
    g.nota("Limitação", "Não há módulo de relatórios com exportação (planilha ou PDF) nem filtro por período. Os indicadores e o "
           "histórico ficam nas próprias telas.", "lim")
    g.fala("O ProvNOC não tem um módulo de relatórios com exportação para planilha ou PDF, nem filtros por período. "
           "Os indicadores e o histórico ficam nas próprias telas, e é isso que vamos ver.")
    g.nota(None)
    g.cena("Dashboard (gestor)", "Comparativo com e sem correlação", "Cartão “Com e sem correlação”")
    g.fala("O principal indicador está no Dashboard: a comparação com e sem correlação. Agora, o histórico tem doze alertas de "
           "equipamentos fora do ar, tratados em apenas três incidentes.",
           A("destacar", "card:Com e sem correlação", None, foco=True), A("zoom", "card:Com e sem correlação", 1.35))
    g.fala("A barra vermelha representa os alertas que o NOC teria de tratar um a um sem correlação; a verde, os incidentes que "
           "de fato precisaram ser tratados. A redução foi de setenta e cinco por cento.")
    g.zoom(None)
    g.limpar()
    g.ir("#/incidentes")
    g.cena("Incidentes (gestor)", "Consultar chamados anteriores", "Filtro “Resolvidos”")
    g.fala("Para consultar chamados anteriores, use a tela Incidentes com o filtro Resolvidos. Ele mostra os chamados resolvidos, "
           "fechados e unidos a outros.", A("escolher", "select[aria-label=Filtro]", "resolvidos"),
           A("destacar", ".tabela", None, foco=True))
    g.limpar()
    g.cena("Chamado INC-0002", "Histórico de um chamado antigo", "Suprimidos e linha do tempo")
    g.fala("Vamos abrir o INC-0002, uma queda do POP-B.",
           A("clicar", 'tr:has(a[href="#/incidente/2"]) td:nth-child(2)', depois=0.2),
           A("esperar_js", LAYOUT + " && !!document.querySelector('ol.linha')"))
    g.fala("Esse chamado afetou trezentos e dez clientes, com cinco equipamentos suprimidos.",
           A("destacar", "card:Alertas suprimidos", None, foco=True))
    g.fala("A linha do tempo mostra o horário de cada etapa, da abertura ao fechamento pelo técnico, o que permite calcular "
           "quanto tempo a rede ficou fora e quanto tempo levou o atendimento.",
           A("rolar", "card:Linha do tempo", "start", 20), A("destacar", "card:Linha do tempo", None, foco=True))
    g.limpar()
    g.ir("#/equipamento/OLT-02", LAYOUT + " && !!document.querySelector('.grafico')")
    g.cena("Equipamento OLT-02 (gestor)", "Qualidade do equipamento", "Gráfico e resumo")
    g.fala("Para acompanhar a qualidade de um equipamento, a tela do equipamento mostra as últimas sessenta medições, com a "
           "última, a média e a máxima do tempo de resposta, e a quantidade de medições sem resposta.",
           A("rolar", "card:Tempo de resposta do SNMP", "start", 20), A("destacar", "card:Tempo de resposta do SNMP", None, foco=True))
    g.limpar()
    g.ir("#/usuarios", LAYOUT + " && !!document.querySelector('#n-usuario')")
    g.cena("Usuários e perfis (gestor)", "Auditoria como histórico de ações", "Log de auditoria")
    g.fala("O Log de auditoria, em Usuários e perfis, funciona como o histórico das ações das pessoas no sistema.",
           A("rolar", "card:Log de auditoria", "start", 20), A("destacar", "card:Log de auditoria", None, foco=True))
    g.limpar()
    g.ir("#/notificacoes")
    g.cena("Notificações (gestor)", "Histórico de avisos", "Avisos recentes")
    g.fala("E o histórico de Notificações mostra os últimos trinta avisos e o resultado de cada envio.",
           A("rolar", "card:Avisos recentes", "start", 20), A("destacar", "card:Avisos recentes", None, foco=True))
    g.limpar()
    g.fala("Para relatórios mais elaborados, os dados estão no banco PostgreSQL e na API do sistema, e podem ser consultados por "
           "ferramentas externas. Essa integração, porém, não faz parte da interface.")


def cap09(g):
    A = g.A
    g.cartela("Capítulo 9", "Demonstração prática completa",
              "Cenário: o POP-A, que atende 490 clientes, perde a energia no meio do expediente.")
    g.fala("Agora, uma demonstração completa, do início ao fim, juntando os módulos. O cenário: no meio do expediente, o POP-A, "
           "que atende quatrocentos e noventa clientes, perde a alimentação de energia.")
    g.cartela(None)
    g.capitulo("9 · Demonstração prática completa")
    g.cena("Login (NOC)", "Carla sai; Ana entra")
    g.fala("A gestora sai, e a operadora Ana entra no sistema.", A("clicar", "btn:Sair"),
           A("esperar_js", "!!document.querySelector('#usuario')"), A("esperar", 0.4))
    entrar(g, "ana")
    g.ir("#/topologia", LAYOUT + " && !!document.querySelector('.simulacao')")
    g.cena("Topologia (NOC)", "Falha no POP-A (simulada) e confirmação em 3 ciclos", "Seleção POP-A, Injetar falha, Avançar ciclo")
    g.fala("Na simulação, escolhemos o POP-A e injetamos a falha.", A("escolher", ".simulacao select", "POP-A"),
           A("clicar", "btn:Injetar falha"))
    g.fala("Os ciclos de coleta rodam: primeira falha...", A("clicar", "btn:Avançar ciclo"), A("esperar", 0.5),
           A("destacar", no("POP-A"), None, "cima"))
    g.fala("segunda...", A("clicar", "btn:Avançar ciclo"))
    g.fala("e terceira. Falha confirmada.", A("clicar", "btn:Avançar ciclo"), A("esperar", 0.8))
    g.fala("A árvore mostra o POP-A em vermelho, como causa raiz, e todo o ramo abaixo dele em laranja: duas OLTs e oito CTOs "
           "suprimidas.", A("destacar", ramo("POP-A"), None, foco=True, pad=4))
    g.limpar()
    g.ir("#/dashboard")
    g.cena("Dashboard (NOC)", "Impacto: 11 equipamentos, 1 chamado", "Indicadores")
    g.fala("No Dashboard: sete de dezoito equipamentos online, um incidente ativo e quatrocentos e noventa clientes afetados, "
           "sessenta e um por cento da base. Onze equipamentos caíram, mas há um único chamado.",
           A("destacar", ".grid.kpis", None, foco=True))
    g.limpar()
    g.cena("Chamado INC-0004 (NOC)", "Abrir, assumir e delegar", "Causa raiz, suprimidos, botões de ação")
    g.fala("A Ana abre o chamado, INC-0004, prioridade Crítica.",
           A("rolar", "card:Incidentes recentes", "center"), A("clicar", linha_inc(1) + " td:nth-child(2)", depois=0.2),
           A("esperar_js", LAYOUT + " && !!document.querySelector('ol.linha')"), A("destacar", "#conteudo > .chips", None))
    g.fala("A causa raiz é o POP-A, e o pai dele, o Backbone, está online. Os dez equipamentos suprimidos estão listados.",
           A("destacar", "card:Causa raiz", None, id_="a"), A("destacar", "card:Alertas suprimidos", None, id_="b"))
    g.limpar()
    g.fala("Ela assume o chamado e o atribui ao técnico de campo, que vai até o POP.",
           A("rolar", "card:Ações", "center"), A("clicar", "btn:Assumir / em atendimento"),
           A("esperar_js", "document.body.innerText.includes('Em atendimento')"), A("rolar", "card:Ações", "center"),
           A("clicar", "btn:Atribuir a Técnico de campo"),
           A("esperar_js", "document.body.innerText.includes('Atribuído a Técnico de campo')"))
    g.cena("Chamado INC-0004 (técnico)", "Técnico assume o trabalho em campo", "Lista e botões de status")
    g.fala("A Ana sai, e o Tiago, técnico, entra e encontra o chamado na lista.", A("clicar", "btn:Sair"),
           A("esperar_js", "!!document.querySelector('#usuario')"), A("esperar", 0.4))
    entrar(g, "tiago")
    g.ir("#/incidentes")
    g.fala("Ele abre o chamado do POP-A.", A("escolher", "select[aria-label=Filtro]", "todos"),
           A("destacar", linha_inc(1), None, foco=True), A("esperar", 1),
           A("clicar", linha_inc(1) + " td:nth-child(2)", depois=0.2), A("limpar"),
           A("esperar_js", LAYOUT + " && !!document.querySelector('ol.linha')"))
    g.fala("No POP, ele encontra o nobreak desligado e precisa esperar uma bateria de reposição: marca o chamado como Aguardando.",
           A("rolar", "card:Ações", "center"), A("clicar", "btn:Marcar como aguardando"), A("esperar", 1.0))
    g.fala("Com a bateria instalada, ele volta o chamado para Em atendimento e religa o equipamento.",
           A("rolar", "card:Ações", "center"), A("clicar", "btn:Assumir / em atendimento"), A("esperar", 1.0))
    g.rolar(None)
    g.cena("Chamado INC-0004 (técnico)", "O equipamento volta: o chamado se atualiza sozinho", "Etiqueta de status")
    g.nota("Bastidores da simulação", "O religamento é representado pela simulação (Reparar falha + 2 ciclos), feita pela API "
           "com o perfil NOC, como a coleta real faria.", "")
    g.fala("Enquanto isso, a coleta continua. Nos bastidores, a simulação representa o religamento do POP-A, como aconteceria de "
           "verdade. Em poucos segundos, sem recarregar a página, o chamado na tela do Tiago muda para Resolvido.",
           A("destacar", "#conteudo > .chips", None),
           lambda: api_noc(g, "/simulate/reparar/POP-A"), lambda: api_noc(g, "/simulate/ciclo"),
           A("esperar", 1.5), lambda: api_noc(g, "/simulate/ciclo"),
           A("esperar_js", CHIP % "Resolvido", 25))
    g.nota(None)
    g.limpar()
    g.cena("Chamado INC-0004 (técnico)", "Fechar o chamado", "Botão “Fechar” e linha do tempo")
    g.fala("O Tiago confere que o ramo voltou e fecha o chamado.",
           A("rolar", "card:Ações", "center"), A("destacar", "btn:Fechar", None), A("clicar", "btn:Fechar"),
           A("esperar_js", CHIP % "Fechado"))
    g.limpar()
    g.fala("A linha do tempo conta a história completa: a causa raiz, os dez dependentes suprimidos, a abertura com prioridade "
           "Crítica, a atribuição, as idas e vindas do status, a volta do equipamento e o fechamento.",
           A("rolar", "card:Linha do tempo", "start", 20), A("destacar", "card:Linha do tempo", None, foco=True))
    g.limpar()
    g.ir("#/topologia", LAYOUT + " && !!document.querySelector('.legenda')")
    g.cena("Topologia (técnico)", "Rede normalizada")
    g.fala("Na topologia, toda a rede está verde de novo.", A("destacar", ".topo-card", None))
    g.limpar()
    g.cartela("O que aconteceu", "Automático × humano", None,
              ["Sistema: detecção, confirmação, correlação, impacto, abertura e resolução do chamado",
               "Equipe: investigação, reparo em campo, atualização do andamento e fechamento"])
    g.fala("Repare no que foi automático e no que foi humano. A detecção, a correlação, o cálculo do impacto, a abertura e a "
           "resolução do chamado foram feitos pelo sistema. A investigação, o reparo e o fechamento foram feitos pela equipe.")
    g.cartela(None)


def cap10(g):
    g.cena("Cartela", "Recapitulação dos módulos")
    g.cartela("Capítulo 10", "Encerramento", None,
              ["Acesso e perfis", "Interface", "Monitoramento e topologia", "Chamados abertos pela correlação",
               "Investigação e resolução", "Administração", "Indicadores e histórico", "Demonstração completa"])
    g.capitulo("10 · Encerramento")
    g.fala("Neste tutorial, você viu o acesso e os perfis, a interface, o monitoramento com a topologia, os chamados abertos pela "
           "correlação, a investigação e a resolução de falhas, a administração, os indicadores e uma demonstração completa.")
    g.fala("Os módulos se complementam: a topologia dá sentido ao monitoramento, o monitoramento abre os chamados, e os chamados "
           "registram o atendimento até o fim.")
    g.cena("Cartela", "Benefícios operacionais")
    g.cartela("Benefícios", "Para a operação do provedor", None,
              ["Menos ruído: um chamado por causa raiz, não uma enxurrada de alertas",
               "Prioridade pelo impacto real em clientes", "Histórico e auditoria de cada ação",
               "Avisos automáticos por Telegram e e-mail"])
    g.fala("Os benefícios para a operação são: menos ruído, com um chamado por causa raiz; prioridade definida pelo impacto real "
           "nos clientes; histórico e auditoria de cada ação; e avisos automáticos para a equipe.")
    g.cena("Cartela", "Limitações atuais")
    g.cartela("Para ter em mente", "O que o ProvNOC não faz hoje", None,
              ["Abrir chamados manualmente ou registrar a ligação do cliente", "Guardar observações escritas no chamado",
               "Atribuir chamados a uma pessoa específica (só por perfil)",
               "Gerar relatórios exportáveis ou filtrar por período"])
    g.fala("E lembre-se das limitações atuais: o ProvNOC não abre chamados manualmente, não guarda observações escritas, "
           "atribui chamados por perfil e não gera relatórios exportáveis.")
    g.cena("Cartela", "Como praticar")
    g.cartela("Para praticar", "Repita os procedimentos", None,
              ["Peça ao administrador um ambiente de laboratório com a simulação ligada",
               "Como NOC: injete uma falha, avance 3 ciclos e acompanhe o chamado",
               "Como técnico: atualize o status e feche o atendimento",
               "Consulte o guia rápido que acompanha este vídeo"])
    g.fala("Para praticar, peça ao administrador um ambiente de laboratório com a simulação ligada. Como NOC, injete uma falha, "
           "avance três ciclos e acompanhe o chamado. Como técnico, atualize o status e feche o atendimento. E use o guia rápido "
           "que acompanha este vídeo.")
    g.cartela("Obrigado", "ProvNOC", "Monitoramento de rede e gerenciamento de chamados para provedores de internet.")
    g.fala("Obrigado por assistir. Bom trabalho com o ProvNOC!")
    g.esperar(2)


CAPS = [cap01, cap02, cap03, cap04, cap05, cap06, cap07, cap08, cap09, cap10]
TITULOS = ["Apresentação do ProvNOC", "Acesso ao sistema", "Conhecendo a interface", "Monitoramento de rede",
           "Gerenciamento de chamados", "Investigação e resolução de problemas", "Painel administrativo",
           "Relatórios, indicadores e histórico", "Demonstração prática completa", "Encerramento"]

if __name__ == "__main__":
    modo = sys.argv[1]
    if modo == "seco":
        g = Gravador(API, AQUI / "saida", seco=True)
        roteiro = []
        for i, cap in enumerate(CAPS, 1):
            g.falas_coletadas, g.cenas = [], []
            g.iniciar(f"cap{i:02d}")
            cap(g)
            roteiro.append({"cap": i, "titulo": TITULOS[i - 1], "falas": g.falas_coletadas, "cenas": g.cenas})
        (AQUI / "roteiro_seco.json").write_text(json.dumps(roteiro, ensure_ascii=False, indent=1), encoding="utf-8")
        n = sum(len(r["falas"]) for r in roteiro)
        palavras = sum(len(f[0].split()) for r in roteiro for f in r["falas"])
        print(f"{n} frases, {palavras} palavras")
    elif modo in ("gravar", "ensaio"):
        caps = [int(x) for x in sys.argv[2:]] or list(range(1, 11))
        g = Gravador(API, AQUI / ("saida" if modo == "gravar" else "saida_ensaio"))
        g.rapido = modo == "ensaio"
        quem = {3: "ana", 4: "ana", 5: "ana", 6: "tiago", 7: "tiago", 8: "carla", 9: "carla", 10: "carla"}
        if caps[0] in quem:   # gravação parcial: entra (fora da gravação) com quem estaria logado
            if caps[0] > 2:   # a tentativa com senha errada do capítulo 2 aparece na auditoria do capítulo 7
                httpx.post(API + "/auth/login", data={"username": U["ana"], "password": "senha-errada-123"})
            if caps[0] > 4:   # o estado deixado pelo capítulo 4: OLT-02 fora do ar e o INC-0003 aberto
                api_noc(g, "/simulate/falha/OLT-02")
                for _ in range(3):
                    api_noc(g, "/simulate/ciclo")
            g.js(f"document.querySelector('#usuario').value={json.dumps(U[quem[caps[0]]])}; "
                 f"document.querySelector('#senha').value={json.dumps(SENHA)}; document.querySelector('form').requestSubmit()")
            g.esperar_js(LAYOUT)
        try:
            for i in caps:
                g.iniciar(f"cap{i:02d}")
                CAPS[i - 1](g)
                g.terminar()
        finally:
            g.fechar()
