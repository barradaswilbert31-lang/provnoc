# Contratos da rede fictícia de Altamira

Este documento é o combinado entre as frentes do projeto. Quem gera dados, quem simula OLT, quem monta o GNS3 e quem cuida do mapa trabalha **contra este contrato**, e não contra o código de outra frente. Mudança no contrato só pelo Wilbert (integração), em PR próprio, avisando o grupo.

## 1. O que estamos montando

Uma rede de provedor **fictícia**, inspirada em Altamira (PA), com:

| Camada | Onde roda | Quantidade (meta) |
|---|---|---|
| Núcleo: BORDA-01 e POPs (MikroTik CHR 7.16, OSPF) | GNS3, em outro computador | 1 borda, 2 POPs (etapa 1), 6 POPs em anel (etapa 4) |
| OLTs | contêineres Docker com SNMP (frente C), atrás de cada POP | 12 |
| Portas PON, CTOs, ONUs e clientes | gerador (frente A) e simulador de OLT | cerca de 200 PONs, 1.600 CTOs, 9.000 clientes |

No dia da apresentação, alguém entra num roteador da rede virtual, derruba uma interface, e o ProvNOC detecta pela coleta real (ICMP e SNMP), aponta a causa raiz e abre o chamado.

**Tudo é inventado.** Nomes de bairro e coordenadas aproximadas de Altamira dão realismo, mas nenhum equipamento, cliente, código ou número pertence a um provedor real. O provedor no ProvNOC se chama "Altamira (rede fictícia de laboratório)", tem o identificador `altamira-lab`, fica marcado como fictício (`provedores.ficticio`) e mostra uma faixa de aviso em todas as telas. Ele não tem destino de avisos: nada sai para Telegram ou e-mail.

## 2. Como o contrato vira o ProvNOC

Não existem tabelas novas para POP, OLT, PON ou CTO. Tudo entra nas tabelas que a correlação, os chamados e o mapa já usam:

| Arquivo do contrato | Vira no banco | Observação |
|---|---|---|
| `nucleo.json` | `devices` tipo `router` | pai do pai até a raiz (BORDA-01) |
| `pops.json` | `devices` tipo `pop` | `pai` = roteador do núcleo; `pai_reserva` = outro POP (anel, etapa 4); `regiao` e `bairros` |
| `olts.json` | `devices` tipo `olt` | `ip_gerencia` é o endereço sondado; `adaptador` define como as ONUs são lidas |
| `portas_pon.json` | `devices` tipo `pon` | nome gerado: `OLT-CEN-01-P1-03` (slot 1, porta 3) |
| `ctos.json` | `devices` tipo `cto` | `capacidade` (portas), `bairro`, posição no mapa |
| `clientes.json` | `clientes` | só código, plano e situação (LGPD, seção 4) |
| `onus.json` | `onus` | `cto_id` + `porta_cto` (única por CTO), número de série, cliente |

Colunas acrescentadas pela migração `f7b9d1e3a5c6`: `provedores.ficticio`, `devices.regiao`, `devices.bairro`, `devices.capacidade` (só em CTO, 1 a 64) e `onus.porta_cto` (única dentro da CTO). Nada do que já existia mudou de comportamento.

## 3. Os arquivos JSON

Uma pasta por conjunto de dados (`dados/altamira/<conjunto>/`), com sete arquivos. Cada arquivo é uma **lista de objetos**, em UTF-8. Os `id` são inteiros, únicos dentro do arquivo, e só servem para ligar um arquivo ao outro (não vão para o banco). Campos marcados com `?` podem faltar ou ser `null`.

O exemplo mínimo está em [`dados/altamira/exemplo/`](../dados/altamira/exemplo/): 1 borda, 2 POPs, 2 OLTs, 4 portas PON, 8 CTOs, 32 clientes.

### nucleo.json

```json
{"id": 1, "nome": "BORDA-01", "ip_gerencia": "10.0.0.1", "pai": null, "lat": -3.2010, "lon": -52.2050}
```

| Campo | Regra |
|---|---|
| `nome` | `BORDA-01` ou `CONC-01` (dois dígitos) |
| `ip_gerencia` | loopback do roteador, em `10.0.0.0/24` |
| `pai` | `id` de outro roteador do núcleo, ou `null` na raiz. Sem ciclos |
| `lat`, `lon` ? | dentro da caixa de Altamira (seção 5) |

### pops.json

```json
{"id": 1, "nome": "POP-CENTRO", "sigla": "CEN", "regiao": "Centro", "bairros": ["Centro", "Catedral"],
 "ip_gerencia": "10.0.0.11", "pai": 1, "pai_reserva": null, "lat": -3.2035, "lon": -52.2085}
```

| Campo | Regra |
|---|---|
| `nome` | `POP-` + maiúsculas sem acento (`POP-BRASILIA`) |
| `sigla` | 3 letras maiúsculas, única. Aparece no nome das OLTs e CTOs |
| `regiao`, `bairros` | texto livre; os bairros são gravados juntos (até 80 caracteres) |
| `ip_gerencia` | loopback do POP, em `10.0.0.0/24` |
| `pai` | `id` de um roteador do `nucleo.json` |
| `pai_reserva` ? | `id` de outro POP (caminho reserva do anel, etapa 4) |

### olts.json

```json
{"id": 1, "pop_id": 1, "nome": "OLT-CEN-01", "ip_gerencia": "172.30.1.2", "portas_pon": 16,
 "modelo": "OLT simulada (provnoc-olt-sim)", "lat": -3.2036, "lon": -52.2087}
```

| Campo | Regra |
|---|---|
| `nome` | `OLT-` + sigla do POP + `-` + 2 dígitos |
| `ip_gerencia` | em `172.30.0.0/16`, na /24 do POP (seção 6) |
| `portas_pon` | quantas portas a OLT tem (1 a 64); as cadastradas não podem passar disso |
| `modelo` ? | texto livre |

### portas_pon.json

```json
{"id": 1, "olt_id": 1, "slot": 1, "porta": 1}
```

`slot` de 1 a 16, `porta` de 1 a 64, par `slot/porta` único na OLT. É o mesmo par usado no índice SNMP (seção 7).

### ctos.json

```json
{"id": 1, "porta_pon_id": 1, "nome": "CTO-CEN-0001", "capacidade": 8, "bairro": "Centro", "lat": -3.1981, "lon": -52.2117}
```

| Campo | Regra |
|---|---|
| `nome` | `CTO-` + sigla do POP + `-` + 4 dígitos |
| `capacidade` | portas da caixa, 1 a 64 (o padrão do projeto é 8) |
| porta PON | no máximo **8 CTOs por porta PON** (divisão 1:8) |

### clientes.json

```json
{"id": 1, "codigo": "ATM-00001", "plano": "500 Mega", "situacao": "ativo"}
```

`codigo` único (letras, números, `.`, `/`, `-`; até 40). `situacao`: `ativo`, `suspenso` ou `cancelado`. Só clientes ativos com ONU contam como "clientes afetados".

### onus.json

```json
{"id": 1, "cto_id": 1, "porta_cto": 1, "numero_serie": "ALTM000A0001", "modelo": "HG8145V5",
 "cliente_id": 1, "rx_base_dbm": -17.5}
```

| Campo | Regra |
|---|---|
| `porta_cto` | 1 até a capacidade da CTO; uma ONU por porta |
| `numero_serie` | 8 a 16 letras maiúsculas e números, único |
| `cliente_id` | um cliente tem no máximo uma ONU; `null` = ONU sem cliente |
| `rx_base_dbm` ? | sinal típico, de −35 a −5 dBm (usado pelo simulador de OLT) |

## 4. Dados pessoais (LGPD)

O contrato **não aceita** dado pessoal, nem inventado: `clientes.json` com `nome`, `cpf`, `cnpj`, `documento`, `telefone`, `email`, `endereco`, `lat` ou `lon` é recusado. O cliente aparece no mapa pela posição da CTO, nunca pela casa. É a mesma regra do cadastro de clientes do ProvNOC.

## 5. Validação e carga

```bash
cd backend
python -m app.cli altamira-validar ../dados/altamira/exemplo                  # confere, não grava
python -m app.cli seed-altamira --dados ../dados/altamira/exemplo            # cria o provedor altamira-lab
python -m app.cli seed-altamira --dados ../dados/altamira/exemplo --recriar  # apaga e carrega de novo
python -m app.cli seed-altamira --apagar                                     # só apaga
```

O `altamira-validar` lista **todos** os erros (arquivo, posição e motivo) e sai com código 1 se houver algum; a frente A deve rodá-lo no CI do gerador. Se o contrato tiver erro, o `seed-altamira` não grava nada. A carga cria os usuários `gestor.altamira`, `noc.altamira` e `tecnico.altamira` com senhas sorteadas, mostradas uma única vez.

`--adaptador` define como o ProvNOC lê as ONUs das OLTs: `simulado` (padrão, sem rede) ou, a partir da etapa 2, o perfil SNMP do simulador de OLT.

Coordenadas: latitude de −3,40 a −3,05 e longitude de −52,40 a −52,05 (Altamira com folga). Fora disso é erro de digitação, provavelmente sinal trocado.

## 6. Nomes e plano de IPs

| Equipamento | Padrão | Exemplo |
|---|---|---|
| Borda / concentrador | `BORDA-NN`, `CONC-NN` | `BORDA-01` |
| POP | `POP-NOME` | `POP-CENTRO` (sigla `CEN`) |
| OLT | `OLT-SIG-NN` | `OLT-CEN-01` |
| Porta PON | `OLT-SIG-NN-P<slot>-<porta 2 dígitos>` (gerado) | `OLT-CEN-01-P1-03` |
| CTO | `CTO-SIG-NNNN` | `CTO-CEN-0001` |

| Faixa | Uso |
|---|---|
| `10.255.0.0/24` | LAN de gerência do NOC, atrás da BORDA-01. Gateway `.1`; coletor do ProvNOC `.10` |
| `10.0.0.0/24` | loopbacks /32 dos roteadores: BORDA-01 `.1`, POPs a partir de `.11`. **É o endereço monitorado** (chega por OSPF, sobrevive à queda de um enlace no anel) |
| `10.1.0.0/16` | enlaces ponto a ponto /30: BORDA–CEN `10.1.0.0/30`, BORDA–BRA `10.1.0.4/30`, anel CEN–BRA `10.1.0.8/30` (etapa 4) |
| `172.30.0.0/16` | OLTs simuladas: uma /24 atrás de cada POP (`172.30.1.0/24` no POP-CENTRO, `172.30.2.0/24` no POP-BRASILIA). Gateway `.1` no POP, OLTs a partir de `.2` |
| `100.64.0.0/16` | PPPoE dos clientes (extra, se der tempo) |

## 7. SNMP

- Versão 2c, comunidade **`provnoc-lab-ro`**, só leitura, aceita apenas de `10.255.0.0/24`. (O ProvNOC recusa `public`, `private` e comunidades com menos de 12 caracteres.)
- A comunidade `public` vem desligada em todos os equipamentos.
- A comunidade de laboratório pode aparecer nos arquivos `.rsc` e no `.env.example`: ela só vale dentro da rede virtual. Senhas de administrador **nunca** vão para o Git.

### MIB da OLT simulada (frente C)

Arco fictício de laboratório `1.3.6.1.4.1.99999.1`. Não é de nenhum fabricante.

| OID | Nome | Índice | Valor |
|---|---|---|---|
| `1.3.6.1.2.1.1.5.0` | sysName | | nome da OLT (`OLT-CEN-01`) |
| `1.3.6.1.2.1.1.3.0` | sysUpTime | | centésimos de segundo desde que o contêiner subiu |
| `…99999.1.1.1` | onuSerial | `slot.porta.onu` | número de série (texto) |
| `…99999.1.1.2` | onuStatus | `slot.porta.onu` | 1 online, 2 offline, 3 dying gasp (falta de energia), 4 LOS (fibra) |
| `…99999.1.1.3` | onuRxPower | `slot.porta.onu` | décimos de dBm (−175 = −17,5 dBm); 2147483647 se não houver leitura |
| `…99999.1.2.1` | ponStatus | `slot.porta` | 1 up, 2 down |

`onu` é a posição da ONU na porta PON (1 a 128), não a porta da CTO. O ProvNOC casa cada linha com o cadastro pelo **número de série**. Na etapa 2 entra no ProvNOC o perfil `snmp-altamira` para esta MIB; o perfil `snmp-lab` atual (arco `99999.10.1`) continua como está.

### Falhas na OLT simulada

```
POST /falha   {"tipo": "pon", "alvo": "1/3"}        porta PON 1/3 cai (todas as ONUs dela em LOS, ponStatus 2)
POST /falha   {"tipo": "onu", "alvo": "1/3/12"}     uma ONU em LOS
POST /falha   {"tipo": "olt", "alvo": ""}           a OLT para de responder (SNMP mudo)
POST /reparo  (mesmo corpo)                          desfaz
GET  /estado                                         o que está em falha agora
```

A API de falhas escuta **só em 127.0.0.1** dentro do contêiner (`docker exec`), nunca na rede de gerência: quem injeta falha é a pessoa na apresentação, não o ProvNOC.

## 8. Regras do repositório

- Uma branch por frente: `frente/gerador` (A), `frente/mapa` (B), `frente/olt-sim` (C), `frente/gns3` (D). PR para `main`, revisado pelo Wilbert.
- Cada frente mexe só na sua pasta: `tools/gerador/`, `backend/web/` (só o mapa), `lab/olt-sim/`, `lab/gns3/`. Este arquivo e `backend/app/altamira.py` são da integração.
- Nunca commitar `.env`, senhas ou chaves. Manter `.env.example` com valores falsos.
- Um único `docker-compose` com o perfil `lab` para tudo que roda em contêiner.
- Na última semana antes da apresentação: só correção de erro.

### Ordem das entregas e ordem de corte

1. Contratos (este documento) → 2. gerador → 3. OLT simulada + integração → 4. mapa → 5. GNS3 com 3 CHR → 6. anel de 6 POPs → 7. PPPoE/RADIUS → 8. BGP.

Se faltar tempo, corta-se nesta ordem: BGP → PPPoE → anel → rotas no mapa.

### Texto das issues

**A — Gerador (`tools/gerador/`).** Gerar `dados/altamira/completo/` com 12 OLTs, ~200 portas PON, ~1.600 CTOs (8 portas), ~9.000 clientes e ONUs, distribuídos por 6 POPs com bairros reais de Altamira e coordenadas plausíveis (CTO perto da sua OLT, longe do rio). Saída determinística (semente fixa). Pronto quando `python -m app.cli altamira-validar` sai sem erros.

**B — Mapa (`backend/web/`).** O mapa precisa aguentar 1.600 CTOs: agrupar por bairro em zoom baixo, colorir pelo estado, filtro por POP/região. Sem dado pessoal na tela. Pronto quando o mapa abre em menos de 2 s com o conjunto completo.

**C — OLT simulada (`lab/olt-sim/`).** Contêiner que lê o conjunto JSON, responde à MIB da seção 7 na porta 161/udp e aceita as falhas pela API local. Uma imagem, configurada por variável de ambiente (`OLT_NOME`). Pronto quando o `snmpwalk` mostra as ONUs e uma falha de PON muda o `onuStatus` de todas elas.

**D — GNS3 (`lab/gns3/`).** Topologia com os CHR configurados pelos `.rsc` deste repositório, OSPF fechado, SNMP respondendo só para a gerência. Pronto quando, da LAN de gerência, `snmpget` nas loopbacks responde e `public` não. Passo a passo em [`lab/gns3/LEIA-ME.md`](../lab/gns3/LEIA-ME.md).

## 9. Etapas

| Etapa | Entrega | Como saber que funcionou |
|---|---|---|
| 0 | este contrato, a carga (`seed-altamira`) e o exemplo | o provedor `altamira-lab` aparece com a faixa "rede fictícia" e a topologia do exemplo |
| 1 | núcleo com 3 CHR + coletor do ProvNOC na gerência, neste computador ([`lab/altamira/`](../lab/altamira/LEIA-ME.md)); no GNS3, os mesmos `.rsc` | desligar `ether2` na BORDA-01 abre chamado com causa raiz POP-CENTRO |
| 2 | OLTs simuladas atrás dos POPs, perfil `snmp-altamira`, estado da porta PON | `POST /falha` numa PON abre chamado com causa na porta, não na OLT |
| 3 | conjunto completo do gerador, desempenho com 9.000 clientes, mapa | ciclo de coleta abaixo de 10 s, mapa abre em menos de 2 s |
| 4 | anel entre POPs | cair um enlace do anel **não** abre chamado (o OSPF desvia) |
| extras | PPPoE/RADIUS, BGP | |
