# ProvNOC: monitoramento de clientes, cadastro e atendimento

**Para quem é:** a equipe, o professor e a banca.
**Situação:** fases 1A a 1E e 2 implementadas e testadas (simulador de OLT; GenieACS em laboratório). A fase 3 continua planejada.
**Versão:** 2.2, novembro de 2026. Esta versão revisa o plano de evolução (v1) e registra o que foi feito.

## 1. Resumo

O ProvNOC passa a acompanhar a conexão de cada cliente: se a ONU está online e com que sinal óptico.

O acompanhamento individual é **informativo**: a queda de um cliente sozinho não abre chamado, porque só o cliente sabe se quer e pode ser atendido. Chamados automáticos ficam para falhas que atingem vários clientes de uma vez, numa CTO, numa porta PON ou numa OLT.

Quando o cliente pede atendimento, o NOC vê os dados da conexão, recebe uma sugestão de encaminhamento e decide entre:
- vincular o pedido a uma falha de rede já aberta;
- resolver à distância;
- orientar o cliente;
- mandar a equipe de campo.

Nada do que o cliente acessa é coletado.

## 2. O que mudou em relação ao plano v1

| Ponto do plano v1 | O que foi feito | Por quê |
|---|---|---|
| Cadastro com nome, CPF, telefone e endereço | Cadastro **pseudonimizado**: só o código do cliente no ERP, o plano, a situação e a ONU. A importação lê o relatório do ERP e **descarta** nome, CPF e endereço | O ProvNOC promete, no plano do piloto e no termo de participação, não guardar dados pessoais de clientes. O atendente já está com o ERP aberto quando o cliente liga |
| Tabela própria de OLTs e portas PON | A OLT continua sendo um equipamento da topologia. A porta PON virou um **novo tipo de equipamento** (passivo), entre a OLT e as CTOs. A ONU fica ligada numa CTO ou numa porta PON | Reaproveita tudo o que já existe: correlação, manutenção programada, histórico, importação |
| "O motor de correlação já existe" | O motor foi reaproveitado, mas ganhou uma **regra nova**: uma CTO ou porta PON conta como fora do ar quando metade ou mais das ONUs dela caem | Uma fibra rompida depois do splitter não derruba a porta no SNMP. A queda só aparece nas ONUs |
| "50% em 3 minutos" | Metade ou mais das ONUs lidas fora do ar, confirmada em 3 ciclos (a mesma regra dos outros equipamentos) | Mais simples de explicar e de testar; evita chamado por oscilação |
| Leitura do sinal a cada 5 minutos, guardada por 90 dias (576 mil linhas por dia) | O histórico do sinal só grava quando o sinal muda 1 dB ou mais, ou uma vez por hora | Com 2.000 clientes, cai de cerca de 576 mil para cerca de 48 mil linhas por dia no pior caso |
| Equipes, agendamento por turno, fila no celular e estados de ordem de serviço | Feito um **fluxo enxuto**: sugestão, decisão do NOC com justificativa, visita com data e turno, fila do técnico, escalar para a rede, fechar em lote e o indicador sugerido × encontrado. **Ficou de fora:** cadastro de equipes (usa os perfis NOC e técnico) e o envio de ordem de serviço ao ERP | Ordem de serviço completa é papel do ERP (IXC, SGP, MK-Auth). O próprio plano v1 cita o risco de o cadastro "virar ERP" |
| Limites de sinal por OLT | Limites por provedor, configuráveis pelo gestor | Suficiente para o laboratório; por OLT fica como melhoria |
| Multi-tenant (não citado no v1) | Todas as tabelas novas têm o provedor. Um provedor nunca vê os clientes de outro | O ProvNOC já é multi-tenant |

## 3. Como funciona

```
OLT (ou simulador) → adaptador do fabricante → estado de cada ONU → cor do cliente
                                            → CTO/porta PON com metade das ONUs fora → chamado de rede
Cliente pede atendimento → ficha → sugestão → vincular | remoto | orientar | visita → resolver → confere a cor
```

1. **Coleta.** A cada ciclo, cada OLT com adaptador é lida.
   - Se a OLT não respondeu no ciclo, as ONUs dela ficam **sem leitura** (cinza), sem conclusão.
   - Cada mudança de estado vira um evento (o histórico de quedas).
2. **Cor do cliente:**

| Cor | Quando |
|---|---|
| Verde | Online, com sinal entre −25 e −8 dBm |
| Amarelo | Sinal entre −25 e −27 dBm, ou 3 quedas ou mais em 24 h |
| Vermelho | Offline, ou sinal abaixo de −27 dBm ou acima de −8 dBm (receptor saturado) |
| Cinza | Sem leitura da OLT, ou cliente suspenso ou cancelado |

   Os limites são os do GPON classe B+ e o gestor pode mudar.
3. **Correlação.** Uma ONU caída sozinha só muda a cor do cliente. Uma CTO ou porta PON com metade ou mais das ONUs fora do ar entra na correlação como qualquer equipamento.
   - Ela gera **um** chamado, com os dependentes suprimidos.
   - O chamado traz a **causa provável**, lida das ONUs: dying gasp em massa indica falta de energia; LOS em massa indica fibra ou splitter.
4. **Alerta preventivo, sem chamado.** Aparece num ponto em que metade ou mais das ONUs estão com sinal fraco, ou em que o sinal médio caiu 2 dB em relação à semana anterior.
5. **Ficha do cliente.** Mostra:
   - a conexão em uma linha ("Online · sinal −19,4 dBm" ou "Offline desde 14:02, LOS");
   - o caminho até o backbone, o gráfico do sinal de 7 dias e as últimas quedas;
   - o aviso de falha coletiva, quando houver, e a sugestão de encaminhamento.

## 4. Sugestão de encaminhamento

| O que o monitoramento mostra | Sugestão |
|---|---|
| Falha coletiva ativa no caminho do cliente | Vincular ao chamado de rede, sem visita |
| Sem leitura da OLT | Verificar a OLT antes de concluir |
| ONU offline com dying gasp | Orientar o cliente (tomada, fonte, energia) |
| ONU offline com LOS | Visita da equipe de campo (drop, conector, ONU) |
| ONU online com sinal fora da faixa | Visita (limpeza ou troca de conector, drop) |
| Quedas repetidas com sinal bom | Visita (fonte, ONU, energia instável) |
| Tudo verde | Tentativa remota (roteador, Wi-Fi) |

Quem fecha o atendimento informa o que encontrou. O sistema compara três coisas:
- o que sugeriu;
- o que o NOC decidiu;
- o que o técnico encontrou.

Daí saem os indicadores "acerto da sugestão" e "visitas que não precisavam". Um atendimento só fecha com a conexão fora do verde se houver justificativa.

## 5. Adaptadores de OLT

Os OIDs das ONUs são proprietários e mudam por fabricante (Huawei, ZTE, Fiberhome, Parks, Intelbras). O coletor só conhece uma interface: `ler(olt)` devolve a lista de ONUs com estado, motivo e sinal.

- **simulado:** o simulador de OLT do laboratório, usado na demonstração.
- **snmp-lab:** SNMP de verdade (walk por GETNEXT), com um perfil de OIDs de exemplo. Ele é testado contra o agente SNMP simulado do próprio ProvNOC.

Um fabricante real é um novo perfil com os OIDs dele, validado no equipamento. **Ainda não foi testado com OLT real**, e isso é dito abertamente.

## 6. Segurança e LGPD

- **Minimização:** o cadastro não tem nome, CPF, telefone nem endereço; um teste automático garante isso. Os campos de texto livre avisam para não escrever dados pessoais.
- **Base legal:** os dados técnicos da conexão são necessários para executar o contrato (LGPD, art. 7º, V).
- **Somente leitura:** o coletor só lê a OLT.
- **Auditoria:** cadastro, importação, recontagem, limites, atendimentos e simulações vão para a auditoria.
- **Retenção:** sinal por 90 dias; quedas por 1 ano.
- **Isolamento:** cada provedor só vê os próprios clientes.

## 7. Perfis

| Perfil | Pode |
|---|---|
| NOC | Ver e cadastrar clientes, registrar e encaminhar atendimentos, vincular, escalar, resolver, cancelar, fechar em lote, simular |
| Técnico | Ver os clientes e a fila de campo (visitas e escalados); assumir, marcar cliente ausente, escalar para a rede e resolver |
| Gestor | Tudo do NOC (menos simular), mais os limites de sinal e o adaptador de cada OLT |

## 8. Demonstração

O comando `python -m app.cli ftth-demo` cria o provedor "Demonstração FTTH":
- 2 OLTs, com 4 portas PON em cada;
- 2 CTOs por porta e 15 ONUs por CTO, num total de 240 clientes;
- usuários `gestor.ftth`, `noc.ftth` e `tecnico.ftth`.

Esse provedor não tem destino de avisos, então nada vai para o Telegram ou o e-mail.

Roteiro:
1. **Painel com tudo verde:** o cartão "Rede de acesso" mostra os 240 clientes.
2. **ONU isolada:** na ficha de um cliente, em Simulação, clique em "Fibra rompida (LOS)" e avance o ciclo. A ficha fica vermelha, a sugestão é visita e nenhum chamado abre.
3. **Porta PON inteira:** na Topologia, injete a falha na PON-A1 e avance 3 ciclos.
   - Abre **um** chamado com 29 clientes, as duas CTOs suprimidas e a causa "LOS em massa: fibra ou splitter".
   - A ficha de cada cliente da porta mostra o aviso da falha.
4. **Falta de energia:** na página da PON-B2, clique em "Falta de energia" e avance 3 ciclos. O chamado vem marcado como provável falta de energia.
5. **Sinal degradado:** na PON-B3, clique em "Degradar sinal" e avance o ciclo. Os clientes ficam amarelos ou vermelhos e o painel mostra a manutenção preventiva, sem chamado.
6. **Cliente da porta caída liga:** o sistema sugere vincular ao chamado de rede, sem visita.
7. **Cliente com LOS isolado liga:** o sistema sugere visita.
   - O NOC agenda a visita; o técnico vê o pedido na fila de campo (no celular) e resolve.
   - A conexão precisa voltar ao verde, ou o fechamento pede justificativa.
8. **A porta volta:** no chamado, "Fechar os que voltaram ao verde" fecha os pedidos vinculados. Quem continua com problema fica aberto, porque o defeito era outro.

## 9. Fases

| Fase | Entrega | Situação |
|---|---|---|
| 1A | Cadastro de clientes e ONUs, porta PON na topologia, importação do ERP | Feito |
| 1B | Simulador de OLT, adaptadores, coletor, estado e eventos, cor | Feito |
| 1C | Queda de CTO/porta PON pelas ONUs, causa provável (energia × fibra) | Feito |
| 1D | Ficha "Conexão", resumo no painel, alerta preventivo | Feito |
| 1E | Atendimento: sugestão, decisão, visita, fila do técnico, escalar, fechar em lote, indicadores | Feito (enxuto) |
| 2a | Leitura das ONUs pelo coletor remoto, dentro da rede do provedor | Feito |
| 2b | GenieACS (TR-069): roteador, Wi-Fi, aparelhos conectados, reinício remoto (validado contra o GenieACS em Docker) | Feito |
| 3 | Perfis de OIDs de fabricantes reais validados em OLT; limites por OLT; disponibilidade mensal por cliente | Planejado |

## 10. Riscos

| Risco | Resposta |
|---|---|
| Nunca foi testado com OLT real | Dito abertamente. A camada de adaptador está pronta, e o SNMP de verdade já é testado contra o agente simulado |
| Leitura a cada ciclo perde quedas curtas | Complementar com SNMP traps da OLT (fase 3) |
| Carga na OLT | Walk por coluna e um ciclo por vez (trava do agendador); intervalo configurável |
| A OLT só é alcançável de dentro da rede do provedor | O coletor remoto lê as OLTs de adaptador SNMP lá dentro e manda as leituras no lote; se ele não consegue ler uma OLT, as ONUs dela ficam cinza |
| Sugestão errada manda técnico à toa | O indicador sugerido × encontrado mostra onde a regra erra, e o NOC pode mudar a sugestão justificando |
