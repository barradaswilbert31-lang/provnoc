# Relatório do piloto de laboratório

**Gerado em:** 02/11/2026 22:40 UTC. **Período considerado:** 1,0 dia(s).
**Chamados:** 48, sendo 48 quedas com dependentes; 48 avaliados pelo NOC.
**Metas:** 5 de 5 atingidas (P6 é informativa).

**Como foi feito:** 1440 ciclos de coleta de 60 s (≈ 24 horas de operação, rodadas em tempo acelerado), semente 7, rede FTTH simulada com 2 OLTs, 8 portas PON, 16 CTOs e 240 clientes. Foram sorteadas 85 ocorrências, uma de cada vez. O próprio laboratório fez o papel do NOC: como ele sabe o que injetou, marcou cada chamado como correto, errado ou falso alarme e informou os clientes de verdade.

**O que isto mede e o que não mede:** mede a lógica do ProvNOC (correlação, histerese, regras das ONUs, manutenção, oscilação). Não mede equipamento real, MIB de fabricante nem o comportamento de um NOC de verdade: isso é o piloto num provedor (docs/piloto/plano-do-piloto.md). Para repetir: `python -m app.cli piloto-lab --ciclos 1440 --semente 7`.

## Respostas

| # | Pergunta | Resultado | Meta | Situação |
|---|---|---|---|---|
| P1 | A correlação reduz o volume a tratar? | 7473 alertas brutos viraram 48 chamado(s): redução de 99,4% | Redução de 70% ou mais | Atingida |
| P2 | A causa raiz apontada está certa? | 48 de 48 corretas (100,0%) | 90% ou mais corretas | Atingida |
| P3 | O chamado chega rápido? | mediana de 3 ciclo(s), máximo de 3 (≈ 3 min no pior caso) | Até 3 ciclos | Atingida |
| P4 | Há falso alarme demais? | 0 em 1,0 dia(s): 0,0 por semana | No máximo 2 por semana | Atingida |
| P5 | O impacto em clientes bate com a realidade? | diferença média de 0,0% em 48 chamado(s) conferido(s) | Diferença de até 10% | Atingida |
| P6 | O coletor pesa na rede ou nos equipamentos? | 40292 medições (sem leitura SNMP no período) | Nenhum impacto percebido | Informativo |

Como cada número foi medido:

- **P1:** Alertas brutos: equipamentos que caíram mais as ONUs que caíram no ramo de cada chamado.
- **P2:** Marcação do NOC em cada chamado de queda com dependentes.
- **P3:** Ciclos sem resposta da causa raiz até a abertura do chamado.
- **P4:** Chamados que o NOC marcou como "não era falha".
- **P5:** Clientes informados no chamado contra os confirmados pelo NOC ou pelo ERP.
- **P6:** O ProvNOC só lê (GET e GETNEXT). A percepção de lentidão é confirmada com o provedor.

## Como ler estes números

- **São favoráveis por construção.** A rede é simulada e as falhas são limpas: o equipamento cai e volta. Na vida real há perda parcial de pacotes, equipamento lento e topologia desatualizada. O laboratório mostra que a lógica funciona, mas não que a rede real se comporta assim.
- **P1 está inflado pelas ONUs.** Cada ONU que cai conta como um alarme bruto, como num sistema que alarma por cliente. Contando só os equipamentos, a redução é menor; o valor por chamado está na tabela de chamados.
- **P5 dá 0% porque o cadastro é a fonte dos dois lados:** a contagem por CTO vem do mesmo cadastro que o laboratório usou para conferir. Num provedor real, a conferência vem do ERP ou do NOC, e pode haver diferença.
- **P6 não é medido aqui:** não há equipamento real sendo lido. No laboratório com RouterOS (lab/routeros), as leituras SNMP levaram de 20 a 60 ms.

## O que o laboratório encontrou

A primeira rodada achou um erro de verdade, corrigido antes desta rodada final.

- **O erro:** numa porta PON com duas CTOs, o corte de uma CTO derruba metade das ONUs da porta. A regra antiga ("metade ou mais das ONUs") apontava a **porta PON** inteira como causa raiz, em vez da CTO.
- **A correção:** a regra passou a ser de baixo para cima. A CTO cai com metade ou mais das ONUs dela fora do ar. A porta PON só cai com **mais da metade das CTOs** fora do ar.
- **O teste:** o caso virou um teste automático (`test_cto_inteira_cortada_aponta_a_cto_e_nao_a_porta`).

## Ocorrências injetadas

| Ocorrência | Esperado | Vezes | Com chamado | Chamados | Causa raiz certa |
|---|---|---|---|---|---|
| Fibra rompida numa CTO | um chamado | 8 | 8 | 8 | 8 |
| Queda de OLT dentro de manutenção programada | nenhum chamado | 4 | 0 | 0 | — |
| OLT fora do ar | um chamado | 14 | 14 | 14 | 14 |
| Uma ONU caída sozinha | nenhum chamado | 10 | 0 | 0 | — |
| Porta PON oscilando (cai e volta 3 vezes) | um chamado | 2 | 2 | 2 | 2 |
| Perda de pacote: um ciclo sem resposta | nenhum chamado | 15 | 0 | 0 | — |
| Falta de energia no bairro de uma porta PON | um chamado | 10 | 10 | 10 | 10 |
| Fibra rompida numa porta PON | um chamado | 12 | 12 | 12 | 12 |
| POP fora do ar | um chamado | 2 | 2 | 2 | 2 |
| 2 de 15 ONUs de uma CTO caídas | nenhum chamado | 8 | 0 | 0 | — |

## Chamados

| Chamado | Causa raiz | Brutos | Ciclos | Clientes | Confirmados | Avaliação |
|---|---|---|---|---|---|---|
| INC-0027 | CTO-B3-1 (cto) | 16 | 3 | 15 | 15 | Causa raiz correta |
| INC-0028 | OLT-A (olt) | 13 | 3 | 118 | 118 | Causa raiz correta |
| INC-0029 | OLT-A (olt) | 14 | 3 | 118 | 118 | Causa raiz correta |
| INC-0030 | OLT-A (olt) | 14 | 3 | 118 | 118 | Causa raiz correta |
| INC-0031 | OLT-A (olt) | 14 | 3 | 118 | 118 | Causa raiz correta |
| INC-0032 | PON-A3 (pon) | 99 | — | 29 | 29 | Causa raiz correta |
| INC-0033 | PON-A1 (pon) | 99 | — | 29 | 29 | Causa raiz correta |
| INC-0034 | PON-B3 (pon) | 48 | 3 | 29 | 29 | Causa raiz correta |
| INC-0035 | PON-B2 (pon) | 34 | 3 | 30 | 30 | Causa raiz correta |
| INC-0036 | PON-A4 (pon) | 34 | 3 | 30 | 30 | Causa raiz correta |
| INC-0037 | PON-B2 (pon) | 64 | 3 | 30 | 30 | Causa raiz correta |
| INC-0038 | OLT-B (olt) | 122 | 3 | 118 | 118 | Causa raiz correta |
| INC-0039 | CTO-B4-2 (cto) | 17 | 3 | 15 | 15 | Causa raiz correta |
| INC-0040 | PON-A3 (pon) | 123 | 3 | 29 | 29 | Causa raiz correta |
| INC-0041 | CTO-A2-1 (cto) | 19 | 3 | 15 | 15 | Causa raiz correta |
| INC-0042 | PON-B1 (pon) | 33 | 3 | 29 | 29 | Causa raiz correta |
| INC-0043 | OLT-A (olt) | 287 | 3 | 118 | 118 | Causa raiz correta |
| INC-0044 | OLT-B (olt) | 167 | 3 | 118 | 118 | Causa raiz correta |
| INC-0045 | OLT-B (olt) | 167 | 3 | 118 | 118 | Causa raiz correta |
| INC-0046 | CTO-B4-2 (cto) | 32 | 3 | 15 | 15 | Causa raiz correta |
| INC-0047 | OLT-A (olt) | 287 | 3 | 118 | 118 | Causa raiz correta |
| INC-0048 | PON-A1 (pon) | 125 | 3 | 29 | 29 | Causa raiz correta |
| INC-0049 | OLT-A (olt) | 304 | 3 | 118 | 118 | Causa raiz correta |
| INC-0050 | PON-B2 (pon) | 96 | 3 | 30 | 30 | Causa raiz correta |
| INC-0051 | PON-B4 (pon) | 64 | 3 | 30 | 30 | Causa raiz correta |
| INC-0052 | PON-A2 (pon) | 51 | 3 | 30 | 30 | Causa raiz correta |
| INC-0053 | POP-Centro (pop) | 578 | 3 | 236 | 236 | Causa raiz correta |
| INC-0054 | PON-B2 (pon) | 126 | 3 | 30 | 30 | Causa raiz correta |
| INC-0055 | CTO-B2-1 (cto) | 78 | 3 | 15 | 15 | Causa raiz correta |
| INC-0056 | PON-A1 (pon) | 155 | 3 | 29 | 29 | Causa raiz correta |
| INC-0057 | PON-B2 (pon) | 172 | 3 | 30 | 30 | Causa raiz correta |
| INC-0058 | PON-B4 (pon) | 94 | 3 | 30 | 30 | Causa raiz correta |
| INC-0059 | CTO-A1-1 (cto) | 93 | 3 | 15 | 15 | Causa raiz correta |
| INC-0060 | PON-B3 (pon) | 78 | 3 | 29 | 29 | Causa raiz correta |
| INC-0061 | OLT-B (olt) | 381 | 3 | 118 | 118 | Causa raiz correta |
| INC-0062 | PON-A3 (pon) | 158 | 3 | 29 | 29 | Causa raiz correta |
| INC-0063 | OLT-A (olt) | 425 | 3 | 118 | 118 | Causa raiz correta |
| INC-0064 | PON-A4 (pon) | 71 | 3 | 30 | 30 | Causa raiz correta |
| INC-0065 | PON-A3 (pon) | 188 | 3 | 29 | 29 | Causa raiz correta |
| INC-0066 | CTO-A3-1 (cto) | 106 | 3 | 15 | 15 | Causa raiz correta |
| INC-0067 | PON-A1 (pon) | 203 | 3 | 29 | 29 | Causa raiz correta |
| INC-0068 | POP-Centro (pop) | 910 | 3 | 236 | 236 | Causa raiz correta |
| INC-0069 | PON-B4 (pon) | 127 | 3 | 30 | 30 | Causa raiz correta |
| INC-0070 | OLT-B (olt) | 414 | 3 | 118 | 118 | Causa raiz correta |
| INC-0071 | PON-B4 (pon) | 157 | 3 | 30 | 30 | Causa raiz correta |
| INC-0072 | CTO-B4-1 (cto) | 76 | 3 | 15 | 15 | Causa raiz correta |
| INC-0073 | OLT-B (olt) | 459 | 3 | 118 | 118 | Causa raiz correta |
| INC-0074 | PON-A2 (pon) | 81 | 3 | 30 | 30 | Causa raiz correta |
