# ProvNOC — Guia rápido

Instruções resumidas dos procedimentos mostrados no tutorial em vídeo. Os nomes de botões e campos são os da interface.

## Quem faz o quê

| Ação | NOC | Técnico de campo | Gestor |
|---|:-:|:-:|:-:|
| Ver Dashboard, Topologia, Incidentes, Manutenções | ✔ | ✔ (só chamados atribuídos ao técnico) | ✔ |
| Mudar o status de um chamado | ✔ | ✔ | — |
| Atribuir chamado ao NOC ou ao Técnico de campo | ✔ | — | ✔ |
| Agendar ou encerrar manutenção | ✔ | — | ✔ |
| Importar topologia | ✔ | — | ✔ |
| Ver coleta, notificações e backup | ✔ | — | ✔ |
| Registrar/revogar coletor, destino dos avisos, backup na hora | — | — | ✔ |
| Usuários, perfis e auditoria | — | — | ✔ |
| Simulação de falhas (só em laboratório) | ✔ | — | — |

## Entrar e sair

1. Abra o endereço do ProvNOC informado pelo administrador.
2. Preencha **Usuário** e **Senha** e clique em **Entrar**. O botão **Mostrar** exibe a senha digitada.
3. Se a verificação em duas etapas estiver ativa, digite o código de 6 dígitos do aplicativo autenticador.
4. Para sair, clique em **Sair** (canto inferior esquerdo). A sessão também expira sozinha (30 min, por padrão).

Esqueceu a senha ou a conta foi bloqueada (5 erros seguidos bloqueiam por 15 min)? Peça ao gestor para redefinir a senha.

## Ler o Dashboard

- **Equipamentos online**: respondendo / total.
- **Incidentes ativos**: chamados abertos (um por causa raiz).
- **Clientes afetados**: clientes atrás do que está fora do ar, com a % da base.
- **Dependentes suprimidos**: caíram só porque algo acima caiu; não abrem chamado.
- Cores: verde = normal · âmbar = atenção · vermelho = problema. As telas se atualizam a cada 10 s.

## Ler a Topologia

- Verde: online · símbolo de confirmação: falha em confirmação (n/3) · vermelho: fora do ar, causa raiz · laranja: suprimido.
- Clique no nome de um equipamento para ver estado, IP, uptime, hierarquia e o gráfico das últimas 60 medições.

## Entender a detecção de uma falha

1. A coleta testa os equipamentos a cada ciclo (ping e SNMP). Em produção, a cada 60 s.
2. Um equipamento só é dado como **fora do ar** após **3 falhas seguidas**; volta após **2 respostas seguidas**.
3. Confirmada a falha, o sistema abre **um chamado por causa raiz**, com a prioridade pelos clientes afetados (Crítica ≥ 200 · Alta ≥ 50 · Baixa < 50), e coloca um aviso na fila de Telegram/e-mail.

## Atender um chamado (NOC)

1. Em **Incidentes**, clique na linha do chamado.
2. Confira **Causa raiz** (equipamento e estado do pai), **Impacto** e **Alertas suprimidos**.
3. Clique em **Assumir / em atendimento**.
4. Se precisar de ida a campo, clique em **Atribuir a Técnico de campo**.
5. Acompanhe pela **Linha do tempo**.

## Atender um chamado (Técnico de campo)

1. Em **Incidentes**, abra o chamado atribuído ao técnico.
2. Parado à espera de peça, acesso ou terceiros? **Marcar como aguardando**. Voltou ao trabalho? **Assumir / em atendimento**.
3. **Resolver** só funciona quando a causa raiz voltou a responder. Normalmente o sistema já muda para **Resolvido** sozinho quando o equipamento volta.
4. Confirme o encerramento com **Fechar**.

> Não há campo de observações: anote os detalhes técnicos do reparo no sistema de ordens de serviço do provedor.

## Cliente ligou sem internet

1. No sistema de gestão do provedor, descubra a CTO do cliente.
2. Na **Topologia**, veja a cor da CTO:
   - **Laranja/vermelha**: faz parte de uma falha conhecida. Abra o chamado ativo e informe o cliente.
   - **Verde** com tudo acima verde: provável problema individual (casa do cliente ou cabo de descida). Registre no sistema de atendimento do provedor; o ProvNOC não registra chamados de clientes.

## Agendar manutenção (NOC ou gestor)

1. **Manutenções** → escolha o **Equipamento**, o **Início** (vazio = agora), a **Duração** e o **Motivo** → **Agendar**.
2. Durante a janela, o equipamento e tudo abaixo dele não abrem chamado nem mandam aviso (a coleta continua).
3. Para terminar antes: **Encerrar agora** (janela em andamento) ou **Cancelar** (janela agendada).

## Importar equipamentos (NOC ou gestor)

1. **Importar topologia** → escolha o arquivo CSV, cole o conteúdo ou use **Usar exemplo**.
   Colunas: `nome;tipo;pai` (obrigatórias) e `ip;clientes;pai_reserva` (opcionais). Tipos: router, pop, olt, cto, switch, radio.
2. **Analisar** → confira o que será criado/atualizado e os erros por linha (com erro, nada é gravado).
3. **Confirmar importação**.
4. Errou? Em **Importações recentes**, **Desfazer** → **Confirmar** (só a importação mais recente).

## Tarefas do gestor

- **Novo usuário**: Usuários e perfis → Usuário, Nome, Senha (12+ caracteres), Perfil → **Criar usuário**.
- **Trocar perfil**: lista de perfil na linha do usuário.
- **Esqueceu a senha / conta bloqueada**: **Redefinir senha** (desbloqueia e encerra as sessões da pessoa).
- **Perdeu o celular da verificação em duas etapas**: **Remover 2FA**.
- **Desligar alguém**: **Desativar** (o histórico é mantido).
- **Coletor remoto**: Coleta e coletores → nome → **Registrar coletor** → copie o token (aparece uma vez) → **Já guardei o token**. Perdeu ou vazou? **Revogar**.
- **Avisos**: Notificações → **Alterar destino** (chat do Telegram e até 5 e-mails) → **Enviar teste**.
- **Backup**: Backup → **Fazer backup agora**. Restaurar só pelo terminal, num banco novo e vazio.

## Minha conta (todos)

- Clique no seu nome (canto inferior esquerdo).
- **Trocar senha**: senha atual, nova (12+ caracteres, sem o nome de usuário) e repetição.
- **Verificação em duas etapas**: confirme a senha, leia o QR code no aplicativo autenticador, digite o código e guarde os 8 códigos de recuperação.

## Praticar em laboratório (perfil NOC, simulação ligada)

1. **Topologia** → escolha o equipamento → **Injetar falha**.
2. **Avançar ciclo** três vezes: falha 1/3, 2/3 e confirmação (chamado aberto).
3. Atenda o chamado como NOC e como técnico.
4. **Reparar falha** → **Avançar ciclo** duas vezes: o chamado vai para Resolvido.
5. **Restaurar tudo** volta todos os equipamentos ao normal. Atenção: ele também apaga as medições e os alertas do provedor (os chamados continuam no histórico).
