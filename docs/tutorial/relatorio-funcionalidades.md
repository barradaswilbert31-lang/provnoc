# Relatório de funcionalidades do ProvNOC

Levantamento feito para o tutorial em vídeo (novembro de 2026), a partir do código da `main` (commit `4e3f778`) e da execução da aplicação em um banco de demonstração.

Legenda da coluna **Como foi verificado**:
- **Vídeo**: usado na interface real durante a gravação do tutorial.
- **Código**: conferido no código-fonte (rotas, regras e telas), sem demonstração no vídeo.
- **Histórico**: validado em trabalho anterior do projeto (testes automáticos, laboratório ou uso real registrado nos PRs), não repetido aqui.

## 1. Implementado

| Área | Funcionalidade | Como foi verificado |
|---|---|---|
| Acesso | Login com usuário e senha; mensagem genérica "Usuário ou senha inválidos" | Vídeo |
| Acesso | Bloqueio da conta após 5 erros (15 min) e limite de 20 falhas por IP em 15 min | Código |
| Acesso | Sessão em cookie HttpOnly, proteção CSRF, logout que invalida a sessão no servidor | Código |
| Acesso | Validade da sessão configurável (`ACCESS_TOKEN_MINUTES`, 30 min por padrão) | Código |
| Acesso | Verificação em duas etapas (TOTP, QR code, 8 códigos de recuperação) | Código + Histórico (validada com celular real) |
| Acesso | Troca da própria senha em **Minha conta** | Vídeo (tela) + Código |
| Perfis | Três perfis (NOC, Técnico de campo, Gestor), com menus e permissões diferentes | Vídeo |
| Perfis | Técnico vê só os chamados atribuídos ao técnico; IP dos equipamentos oculto para ele | Vídeo |
| Perfis | Ações negadas vão para a auditoria (`acesso_negado`) | Código |
| Interface | Tema claro/escuro, atualização automática a cada 10 s, layout para celular (gaveta) | Vídeo (tema e atualização) + Histórico (celular) |
| Dashboard | Indicadores: equipamentos online, incidentes ativos, clientes afetados, dependentes suprimidos | Vídeo |
| Dashboard | Comparativo "com e sem correlação" (alertas × incidentes, % de redução) | Vídeo |
| Dashboard | Avisos de coletor sem sinal e de equipamento órfão | Código |
| Topologia | Árvore da rede com legenda de estados, clientes por ramo, tempo de resposta SNMP | Vídeo |
| Topologia | Marcas "em manutenção", "reserva: …" (pai reserva) e "sem pai (órfão)" | Vídeo (manutenção) + Código |
| Equipamento | Identificação, hierarquia, gráfico das últimas 60 medições, faixa da interface monitorada | Vídeo |
| Equipamento | Aviso de reinício (uptime diminuiu) | Código |
| Monitoramento | Coleta por ICMP e SNMP v2c/v3 (authNoPriv e authPriv), em ciclos | Vídeo (histórico de medições com o agente SNMP simulado do projeto) + Histórico (MikroTik CHR) |
| Monitoramento | Agendador de coleta (`SCHEDULER_ENABLED`, intervalo padrão de 60 s) e retenção das medições | Vídeo (tela, desligado no ambiente) + Código |
| Monitoramento | Histerese: 3 falhas para cair, 2 respostas para voltar; CTO sem IP herda o estado do pai | Vídeo |
| Monitoramento | Coletor remoto (agente dentro da rede do provedor, HTTPS, token por coletor) | Vídeo (registro e revogação) + Histórico (agente) |
| Monitoramento | Interface caída com o equipamento no ar gera chamado do tipo "interface" | Código + Histórico (CHR) |
| Correlação | Um chamado por causa raiz, dependentes suprimidos, impacto em clientes, prioridade (Crítica ≥ 200, Alta ≥ 50, Baixa < 50) | Vídeo |
| Correlação | Pai reserva (caminho redundante), equipamento órfão, união de chamados | Código |
| Correlação | Oscilação: reabre o mesmo chamado em até 30 min; na 3ª reabertura vira "oscilando" e silencia avisos | Código |
| Chamados | Abertura automática, atribuição inicial ao NOC, linha do tempo com autor e horário | Vídeo |
| Chamados | Status: Aberto → Em atendimento ⇄ Aguardando → Resolvido → Fechado (e Resolvido → Em atendimento) | Vídeo |
| Chamados | Atribuir ao NOC ou ao Técnico de campo (NOC e gestor) | Vídeo |
| Chamados | "Resolver" recusado enquanto a causa raiz está fora do ar | Vídeo |
| Chamados | Resolução automática quando o equipamento volta; fechamento pelo técnico | Vídeo |
| Chamados | Filtro Todos / Ativos / Resolvidos | Vídeo |
| Manutenções | Janela programada (até 72 h, até 90 dias de antecedência) que suspende chamados e avisos do ramo; encerrar/cancelar | Vídeo |
| Notificações | Fila de avisos no banco (chamado aberto/resolvido/reaberto, oscilando, coletor sem sinal/de volta, backup que falhou) | Vídeo (fila) |
| Notificações | Envio por Telegram e e-mail, destino por provedor, "Enviar teste" | Vídeo (tela) + Histórico (Telegram real) |
| Importação | CSV com análise prévia, gravação tudo ou nada, auditoria e desfazer a última importação | Vídeo |
| Importação | Zabbix (tags `provnoc:*`), sugestão por LLDP, clientes por CTO pelo relatório do ERP | Vídeo (painel do ERP) + Histórico (Zabbix 7.0 e CHR) |
| Administração | Usuários: criar, trocar perfil, ativar/desativar, redefinir senha, remover 2FA | Vídeo (criar) + Código |
| Administração | Log de auditoria (últimos 50 registros) | Vídeo |
| Administração | Backup lógico com teste de restauração; backup automático; restauração só pelo terminal | Vídeo (backup na hora) |
| Plataforma | Vários provedores na mesma instalação (multi-tenant), cada um vê só a própria rede | Código + Histórico |
| Plataforma | Implantação em produção com HTTPS (Docker + Caddy) | Histórico |
| Laboratório | Simulação de falhas (Injetar falha, Avançar ciclo, Reparar, Restaurar), só com `ENABLE_SIMULATION=true` | Vídeo |

## 2. Parcialmente implementado (com limitações)

| Área | O que existe | O que falta |
|---|---|---|
| Chamados | Abertura automática pela correlação | Abrir chamado manualmente; registrar a ligação de um cliente |
| Chamados | Linha do tempo com mudanças de status e de atribuição | Campo de observações, procedimentos executados, anexos |
| Chamados | Atribuição a perfil (NOC ou Técnico de campo) | Atribuir a uma pessoa específica; transferir entre técnicos |
| Chamados | Prioridade calculada pelos clientes | Categorias, prioridade manual, SLA/prazos |
| Relatórios | Comparativo de correlação, histórico de chamados, medições recentes, auditoria, histórico de avisos | Exportação (planilha/PDF), filtro por período, relatórios de disponibilidade |
| Busca | Filtro de chamados por situação e links entre telas | Busca por texto, filtro por data ou por equipamento |
| Gráficos | Últimas 60 medições por equipamento | Histórico por período, zoom no gráfico |
| Recuperação de acesso | Redefinição de senha pelo gestor | Recuperação pelo próprio usuário (e-mail) |
| Clientes | Número de clientes por CTO (inclusive pelo relatório do ERP) | Cadastro de clientes individuais (fora do escopo por decisão de LGPD) |
| Configuração | Telas de coletores, destino dos avisos, manutenções, usuários | Intervalo da coleta, credenciais SNMP, retenção, robô do Telegram e SMTP só pelo `.env` |

## 3. Não implementado

- Conector por API com ERPs (IXC, MK-Auth, SGP); hoje só o relatório exportado.
- Tela para cadastrar provedores (só pelo terminal: `python -m app.cli provedor-criar`).
- Restauração de backup pela interface (por decisão de segurança, só pelo terminal).
- Execução de comandos ou reparos nos equipamentos (o ProvNOC só lê).
- Integração dos chamados com sistemas de ordem de serviço ou helpdesk externos.

## 4. Não verificado nesta produção

- Coleta contra equipamentos reais de um provedor (o vídeo usa rede simulada; a validação com RouterOS foi feita em laboratório, no PR #49).
- Agente coletor remoto enviando medições de ponta a ponta (só o registro e a revogação aparecem no vídeo).
- Envio real de mensagens por Telegram e e-mail (os canais ficaram desligados no ambiente de gravação, de propósito).
- Importação ao vivo do Zabbix e sugestão por LLDP (os botões só aparecem com a integração configurada).
- Implantação de produção com HTTPS e o layout em celular.

## 5. Arquitetura identificada

- **Interface:** JavaScript puro, sem etapa de build (`backend/web/app.js`), servida pela própria API em `/app/`. Roteamento por `#/rota`; textos da API entram como texto, nunca como HTML.
- **API:** FastAPI (`backend/app/main.py`), autenticação por JWT em cookie HttpOnly (ou `Authorization: Bearer` para integrações), permissões por perfil (`exigir(...)`).
- **Banco:** PostgreSQL 16 com migrações Alembic; acesso por SQLAlchemy + pg8000 (Python puro).
- **Coleta:** `collector.py` (ICMP + SNMP), `snmp.py`/`snmpv3.py` (implementação própria), `agente.py` (coletor remoto), `scheduler.py` (ciclos e backup).
- **Regras:** `correlation.py` (causa raiz, impacto, prioridade), `incidents.py` (abertura, resolução, oscilação), `manutencao.py`.
- **Integrações:** Telegram e SMTP (`notificacoes.py`), Zabbix (`zabbix.py`), LLDP (`lldp.py`), relatório do ERP (`erp.py`).
- **Fluxo:** navegador → API (`/topology`, `/incidents`, `/devices/...`) → PostgreSQL; coleta (agendador, CLI ou coletor remoto via `/collectors/ingest`) → medições → estado → correlação → chamados → fila de avisos.
