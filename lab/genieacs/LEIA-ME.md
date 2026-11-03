# Laboratório TR-069 com o GenieACS de verdade

O ProvNOC lê os roteadores dos clientes pela NBI do GenieACS (a API REST, porta 7557) e pede o reinício por ela. Este laboratório sobe o GenieACS e o MongoDB em Docker. O papel do roteador fica com o `validar.py`, um script do próprio ProvNOC que fala CWMP com o GenieACS.

## Rodar

Na raiz do repositório:

```
docker compose -f lab/genieacs/docker-compose.yml up -d
cd backend
python ../lab/genieacs/validar.py
cd ..
docker compose -f lab/genieacs/docker-compose.yml down -v
```

O `validar.py` faz o seguinte:

1. Instala a provision `provnoc` e o preset que a aplica a todos os roteadores.
2. Faz o papel de um roteador TR-098:
   - manda o Inform (BOOTSTRAP e BOOT);
   - responde às perguntas do GenieACS (GetParameterNames e GetParameterValues).
3. Lê o roteador pela NBI com o cliente do ProvNOC (`app/acs.py`) e confere a série, o modelo, o firmware, o último contato, o tempo ligado, o Wi-Fi por banda e o número de aparelhos.
4. Pede o reinício. O GenieACS chama o roteador pelo connection request, e o script confere que o Reboot chegou.

A interface web do GenieACS fica em http://127.0.0.1:3000.

## A provision `provnoc`

Sem ela, o GenieACS guarda só o que vem no Inform: série, modelo, firmware e último contato. O tempo ligado, o Wi-Fi e o número de aparelhos vêm da provision [provision-provnoc.js](provision-provnoc.js). Ela pede esses dados de tempos em tempos, nos modelos TR-098 e TR-181.

Num provedor real, instale a provision e o preset no GenieACS do provedor. O cabeçalho do arquivo mostra como, pela interface ou pela NBI.

## Configurar no ProvNOC

1. O gestor escolhe a gerência **GenieACS** em *Clientes → Limites de sinal, OLTs e roteadores*.
2. O endereço do GenieACS nunca é digitado na tela. Isso evita que um provedor faça a plataforma acessar um endereço qualquer.
   - Se a plataforma alcança o GenieACS, o endereço vai no `.env` dela: `ACS_URL=http://servidor:7557`, com `ACS_USUARIO` e `ACS_SENHA` opcionais.
   - Se não alcança (o caso comum: a NBI fica na rede do provedor), o endereço vai no `agente.env` do **coletor remoto**, com as mesmas três variáveis. O coletor lê os roteadores a cada ciclo e repassa os pedidos de reinício no ciclo seguinte.
3. O roteador é casado com a ONU pelo **número de série**: o `_SerialNumber` do GenieACS precisa ser igual ao nº de série da ONU no cadastro. É o caso das ONTs com roteador embutido, as mais comuns.

## Validado em 03/11/2026

| Item | Resultado |
|---|---|
| Inform e sessão CWMP com o GenieACS | OK |
| Leitura pela NBI (`GET /devices` com `query` e `projection`) | OK: série, fabricante, modelo, firmware e último contato |
| Tempo ligado, Wi-Fi por banda e aparelhos (com a provision) | OK: 93.784 s; 2,4 GHz ligado e 5 GHz desligado; 5 aparelhos |
| Reinício (`POST /devices/<id>/tasks?connection_request`) | OK: o GenieACS chamou o roteador, mandou o Reboot e a NBI respondeu 200 |

Não foi testado com um roteador físico de fabricante. O roteador é o script, com um modelo TR-098 mínimo. O simulador oficial do GenieACS (genieacs-sim) não foi usado porque ele baixa e roda código de fora do repositório.
