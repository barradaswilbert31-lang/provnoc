# Rede de Altamira neste computador (etapa 1)

O núcleo da rede fictícia de Altamira rodando **num contêiner Docker deste computador**: três roteadores MikroTik CHR 7.16.2 de verdade (BORDA-01, POP-CENTRO e POP-BRASILIA, com OSPF e SNMP), a LAN de gerência com o coletor do ProvNOC e duas OLTs provisórias que só respondem ping (as OLTs simuladas com SNMP chegam na etapa 2).

```
 coletor do ProvNOC ─ LAN de gerência ─ ether1 [BORDA-01] ether2 ─ ether1 [POP-CENTRO]   ether2 ─ OLT-CEN-01 172.30.1.2
     10.255.0.10        10.255.0.0/24   10.255.0.1        ether3 ─ ether1 [POP-BRASILIA] ether2 ─ OLT-BRA-01 172.30.2.2
                                                   loopbacks: BORDA-01 10.0.0.1, POP-CENTRO 10.0.0.11, POP-BRASILIA 10.0.0.12
```

O coletor fica **dentro** da rede, como num provedor de verdade: mede os roteadores por ping e SNMP pelas rotas do OSPF e manda as medições ao ProvNOC. Derrubar uma interface num roteador faz o ProvNOC abrir o chamado sozinho.

O guia do GNS3 em outro computador ([`lab/gns3/LEIA-ME.md`](../gns3/LEIA-ME.md)) usa os mesmos arquivos de configuração; este laboratório é a versão de uma máquina só, para a apresentação.

## Primeira vez

Na raiz do repositório:

1. **Senha dos roteadores.** Copie `lab/altamira/.env.example` para `lab/altamira/.env` e troque a senha. Ela vale para o admin dos três (WebFig e console) e não vai para o Git.
2. **Imagem** (baixa o CHR oficial do site da MikroTik, uns 300 MB):
   ```
   docker build -t provnoc-altamira:7.16.2 lab/altamira
   ```
3. **Ligar o contêiner** (no Git Bash; no PowerShell, troque `$PWD` por `${PWD}` e tire o `MSYS_NO_PATHCONV=1`):
   ```
   MSYS_NO_PATHCONV=1 docker run -d --name provnoc-altamira --cap-add NET_ADMIN --cap-add SYS_ADMIN --device /dev/net/tun \
     -v provnoc-altamira-discos:/discos -v "$PWD/lab/altamira:/lab:ro" -v "$PWD/backend/app:/provnoc/app:ro" \
     -p 127.0.0.1:5101-5103:5101-5103 -p 127.0.0.1:8091-8093:8091-8093 \
     provnoc-altamira:7.16.2 sh /lab/iniciar.sh
   ```
4. **Configurar os roteadores** (espera o boot, que leva alguns minutos sem aceleração de hardware):
   ```
   python lab/altamira/configurar.py
   ```
   A configuração fica gravada no volume `provnoc-altamira-discos`: nas próximas vezes os roteadores já ligam configurados.
5. **Provedor e coletor no ProvNOC** (em `backend/`):
   ```
   python -m app.cli seed-altamira --dados ../dados/altamira/exemplo
   python ../lab/altamira/preparar.py
   ```
   Anote as senhas dos usuários que o primeiro comando mostra. O segundo registra o coletor e grava o token em `lab/altamira/agente.env` (fora do Git); o contêiner liga o coletor sozinho.
6. **ProvNOC** com a coleta vindo só do coletor, a cada 15 s (em `backend/`):
   ```
   SCHEDULER_ENABLED=false BACKUP_ENABLED=false SCHEDULER_INTERVAL=15 python -m uvicorn app.main:app --port 8000
   ```

Entre como `noc.altamira`. Em *Coleta e coletores*, o `altamira-gerencia` aparece com sinal; na topologia, tudo verde.

## Derrubar e ver o chamado

| Falha | Como fazer | O que o ProvNOC mostra |
|---|---|---|
| Enlace do Centro | WebFig da BORDA-01, http://127.0.0.1:8091 → *Interfaces* → `ether2` → *Disable* | em cerca de 45 s, chamado com causa raiz **POP-CENTRO**; OLT, PONs e CTOs dele suprimidas; clientes afetados contados |
| Enlace do Brasília | mesma tela, `ether3` | causa raiz **POP-BRASILIA** |
| OLT isolada | WebFig do POP-CENTRO, http://127.0.0.1:8092 → `ether2` → *Disable* | causa raiz **OLT-CEN-01** (o POP continua no ar) |

Para voltar, *Enable* na mesma interface: o chamado se resolve depois de 2 ciclos bons. Usuário da WebFig: `admin`, com a senha do `.env`. WebFig do POP-BRASILIA: http://127.0.0.1:8093.

Também dá para derrubar pelo console do roteador, na raiz do repositório (escreva o comando **sem a barra inicial**: o Git Bash troca `/...` por um caminho do Windows):

```
python lab/altamira/comando.py BORDA-01 "interface disable ether2"
python lab/altamira/comando.py BORDA-01 "interface enable ether2"
python lab/altamira/comando.py POP-CENTRO "routing ospf neighbor print"
```

Medido neste computador: o chamado abre cerca de 35 s depois da queda e se resolve cerca de 40 s depois do reparo (ciclos de 15 s, 3 ciclos ruins para cair e 2 bons para voltar).

## Dia a dia

- Desligar: `docker stop provnoc-altamira`. Ligar de novo: `docker start provnoc-altamira` (a configuração continua; o boot leva alguns minutos).
- Ver o coletor: `docker logs -f provnoc-altamira`.
- Conferir de dentro da gerência: `docker exec provnoc-altamira ping -c1 10.0.0.11`.
- Começar do zero: `docker rm -f provnoc-altamira && docker volume rm provnoc-altamira-discos`.

## Por que assim

- **Sem `--privileged`.** O contêiner só ganha as permissões de rede de que precisa (`NET_ADMIN`, `SYS_ADMIN` para os namespaces das OLTs e o `/dev/net/tun`). As portas publicadas ficam em `127.0.0.1`.
- **O coletor fala com o ProvNOC por `http://127.0.0.1:8000`** dentro do contêiner, um túnel local até o ProvNOC no Windows. O coletor continua recusando `http://` para qualquer endereço que não seja o da própria máquina; entre computadores diferentes, só HTTPS.
- **Senha e token fora do Git** (`lab/altamira/.env` e `agente.env`, ignorados).
