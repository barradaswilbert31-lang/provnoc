# Plano do piloto do ProvNOC

**Para quem é:** o provedor convidado a participar e o professor da disciplina.
**Duração:** 5 semanas: 1 de preparação e instalação, 3 de operação e 1 de relatório.
**Versão:** 1.0, outubro de 2026.

## 1. O que é o piloto

O ProvNOC é uma plataforma de NOC para provedores. Ele coleta o estado dos equipamentos (ICMP e SNMP), usa a hierarquia da rede para achar a **causa raiz** de uma queda e abre **um único chamado** com o impacto em clientes, em vez de dezenas de alertas soltos.

Até agora, tudo foi testado em laboratório:
- uma rede simulada;
- dois roteadores MikroTik RouterOS 7.16 de verdade em máquina virtual;
- o net-snmp;
- o Zabbix 7.0;
- 459 testes automáticos a cada mudança.

O piloto é o passo que falta: **usar o ProvNOC numa rede de provedor real**, por algumas semanas, e medir se ele faz o que promete.

O piloto roda em **modo sombra**: o ProvNOC funciona ao lado do monitoramento que o provedor já usa, sem substituí-lo e sem mudar nada na rede. Ninguém do provedor depende dele para operar.

## 2. Perguntas que o piloto responde

| # | Pergunta | Como medir | Meta para considerar sucesso |
|---|---|---|---|
| P1 | A correlação reduz o volume a tratar? | Alertas brutos (mudanças para fora do ar) contra chamados abertos, nas quedas de equipamentos de agregação (POP, OLT, switch) | Redução de **70% ou mais** nessas quedas |
| P2 | A causa raiz apontada está certa? | Para cada chamado, o NOC do provedor marca "causa raiz correta: sim/não" | **90% ou mais** corretas nas quedas de agregação |
| P3 | O chamado chega rápido? | Tempo entre o primeiro ciclo sem resposta e a abertura do chamado | **Até 3 ciclos de coleta** (3 min com ciclo de 60 s) |
| P4 | Há falso alarme demais? | Chamados que o NOC marca como "não era falha" | **No máximo 2 por semana** |
| P5 | O impacto em clientes bate com a realidade? | Clientes informados no chamado contra o que o NOC ou o ERP confirmam | Diferença de **até 10%** |
| P6 | O coletor pesa na rede ou nos equipamentos? | Consumo da VM e queixas de lentidão | Nenhum impacto percebido |

Uma pergunta respondida com "não" também é resultado: mostra o que corrigir antes de qualquer uso de verdade.

## 3. Escopo

- **Rede:** um POP ou uma região, de **10 a 100 equipamentos** com IP (roteadores, POPs, OLTs, switches, rádios). As CTOs entram pela planilha ou pelo ERP, sem coleta.
- **Somente leitura:** o ProvNOC não envia configuração a nenhum equipamento e não abre portas de entrada na rede do provedor.
- **Avisos:** só para 1 ou 2 pessoas do NOC que topem participar, por Telegram ou e-mail, e com o rótulo "piloto".
- **Fora do escopo:** substituir o monitoramento atual, abrir ordem de serviço no ERP, mexer em clientes.

## 4. O que o provedor fornece

| Item | Detalhe | Quando |
|---|---|---|
| Uma VM Linux na rede de gerência | 2 vCPU, 2 GB de RAM, 20 GB de disco, com Docker ou Python 3 | Semana 1 |
| Saída HTTPS (porta 443) da VM para a plataforma | Só saída; nenhuma porta de entrada | Semana 1 |
| Credencial SNMP **somente leitura** | De preferência SNMPv3 com SHA e AES, restrita ao IP da VM | Semana 1 |
| A topologia | Lista de equipamentos com o pai de cada um (planilha CSV), ou acesso de leitura ao Zabbix, ou LLDP habilitado nos equipamentos | Semana 1 |
| Clientes por CTO | O relatório de clientes que o ERP exporta (só a contagem é usada; ver a seção 7) | Semana 1 |
| Um contato do NOC | Para validar a topologia e marcar cada chamado como certo ou errado (cerca de 5 min por chamado) | Semanas 2 a 4 |
| Uma janela de 1 hora | Para a instalação, com alguém do provedor acompanhando | Semana 1 |

## 5. O que o projeto fornece

- A plataforma no ar, com HTTPS e acesso só para as pessoas indicadas pelo provedor, cada uma com usuário próprio e verificação em duas etapas, se quiser.
- A instalação do coletor na VM e a importação da topologia, junto com o provedor.
- Um treinamento de 1 hora para o NOC: telas, chamados e como marcar certo ou errado.
- Um resumo semanal e o relatório final com as respostas às perguntas da seção 2.
- O desligamento completo no fim (seção 8).

## 6. Cronograma

| Semana | O que acontece | Entregas |
|---|---|---|
| 0 | Conversa inicial, aceite deste plano, escolha da região | Plano assinado e lista do que será fornecido |
| 1 | Instalação do coletor, credenciais, importação da topologia e dos clientes, conferência da árvore com o NOC, teste de um aviso | Coletor enviando medições; topologia conferida |
| 2 a 4 | Operação em modo sombra. O NOC marca cada chamado. Ajustes de topologia quando necessário | Resumo semanal (P1 a P6) |
| 5 | Análise e relatório final, conversa de encerramento, desligamento | Relatório final; coletor removido; dados apagados |

**Critérios de pausa:** o piloto é pausado na hora se o provedor pedir, se o coletor causar qualquer problema na rede ou se a credencial vazar (nesse caso o token é revogado e a credencial é trocada).

## 7. Segurança e LGPD

- **Conexão:** o coletor abre a conexão para fora, por HTTPS, conferindo o certificado. A plataforma nunca entra na rede do provedor.
- **Token do coletor:** é exclusivo do coletor e revogável na hora. O banco guarda só o hash, e tentativas com token inválido vão para a auditoria.
- **SNMP:** somente leitura. Com SNMPv3, a senha não trafega e as respostas vão cifradas (AES); isso foi validado contra RouterOS de verdade. A credencial fica só na VM do provedor e nunca vai para log.
- **Clientes:** a plataforma usa **só o número de clientes por CTO**. O relatório do ERP é lido em memória; nomes, CPF e endereços não são gravados em lugar nenhum (há teste automático para isso).
- **Acesso:** login com senha forte, bloqueio por tentativas, verificação em duas etapas opcional e auditoria de cada ação.
- **Isolamento:** o provedor do piloto fica isolado de qualquer outro (multi-tenant).
- **Dados guardados:** o estado dos equipamentos, as medições, os alertas, os chamados e a auditoria, só durante o piloto.

## 8. Encerramento

1. O relatório final é entregue e apresentado ao provedor.
2. O token do coletor é revogado, e o provedor remove a VM ou o contêiner.
3. O provedor pode trocar a credencial SNMP, o que é recomendado.
4. Os dados do provedor são apagados da plataforma em até 7 dias, salvo pedido para guardar uma cópia, que é entregue ao provedor.
5. Para o trabalho acadêmico ficam **só números agregados e anônimos**, como "redução de 85% em 12 quedas". Nada identifica o provedor sem autorização por escrito.

## 9. Riscos

| Risco | O que fazer |
|---|---|
| Topologia desatualizada leva a uma causa raiz errada | Conferir a árvore com o NOC na semana 1; LLDP para sugerir correções; o ProvNOC avisa sobre equipamento sem pai (órfão) |
| Poucas quedas no período (rede estável) | Registrar manutenções programadas e quedas reais; se faltar volume, usar a janela de manutenção para testar com o NOC |
| Equipamentos que não respondem ao SNMP (MIB do fabricante, ACL) | Começar só com ICMP e SNMP padrão; validar um equipamento de cada modelo na semana 1 |
| Avisos demais incomodam o NOC | Avisos só para 1 ou 2 pessoas; o tratamento de oscilação já corta repetições |
| Falha no próprio coletor | O ProvNOC avisa "coletor sem sinal" e não confunde isso com queda da rede |

## 10. Termo de participação (resumo)

> O provedor **[nome]** aceita participar do piloto do ProvNOC descrito neste plano, de **[data]** a **[data]**, na região **[região]**, em modo sombra e somente leitura. O provedor fornece os itens da seção 4. O projeto se compromete com as seções 5, 7 e 8, em especial: não alterar a rede, não guardar dados pessoais de clientes, apagar os dados ao fim e não identificar o provedor sem autorização. Qualquer parte pode encerrar o piloto a qualquer momento, avisando a outra.
>
> Pelo provedor: ______________________  Pelo projeto: ______________________  Data: ___/___/______

## 11. Antes de chamar o provedor

O "piloto de laboratório" ensaia o relatório final antes de usar o tempo de um provedor real.

- **O que ele faz:** roda 24 horas de operação simulada numa rede FTTH, com ocorrências sorteadas, e responde às perguntas P1 a P6.
- **Onde está o resultado:** [relatório do piloto de laboratório](relatorio-piloto-laboratorio.md) ([PDF](relatorio-piloto-laboratorio.pdf)).
- **Como repetir:** `python -m app.cli piloto-lab`.
- **Equipamento real:** a leitura de equipamento real foi validada à parte, com os RouterOS do `lab/routeros`.
- **No piloto real:** o NOC avalia cada chamado na própria página do chamado, e a tela "Relatório do piloto" mostra P1 a P6. O mesmo relatório sai pelo comando `python -m app.cli piloto-relatorio --provedor <identificador>`.
