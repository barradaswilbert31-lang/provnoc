# Laboratório com RouterOS de verdade (MikroTik CHR)

Dois roteadores MikroTik **CHR 7.16.2** rodando em QEMU dentro de um contêiner Linux. Nada é instalado no Windows: o contêiner baixa a imagem oficial do site da MikroTik. O CHR sem licença roda com velocidade limitada (1 Mbit/s), o que basta para SNMP e LLDP.

```
CHR-POP-A ether2 (10.99.0.1/30) ── cabo virtual ── ether2 (10.99.0.2/30) CHR-OLT-B
   ether1: SNMP na porta 16101                        ether1: SNMP na porta 16102
   WebFig: http://127.0.0.1:8081                      WebFig: http://127.0.0.1:8082
   console serial: TCP 5001                           console serial: TCP 5002
```

## Subir e configurar

Rode na raiz do repositório:

```
docker build -t provnoc-chr:7.16.2 lab/routeros
docker run -d --name provnoc-chr -v "$PWD/lab/routeros/iniciar.sh:/iniciar.sh:ro" \
  -p 127.0.0.1:16101:16101/udp -p 127.0.0.1:16102:16102/udp \
  -p 127.0.0.1:5001:5001 -p 127.0.0.1:5002:5002 -p 127.0.0.1:8081:8081 -p 127.0.0.1:8082:8082 \
  provnoc-chr:7.16.2 sh /iniciar.sh
python lab/routeros/configurar.py 5001 CHR-POP-A 10.99.0.1
python lab/routeros/configurar.py 5002 CHR-OLT-B 10.99.0.2
```

Sem aceleração de hardware (KVM), o boot leva alguns minutos. O `configurar.py` espera o console, entra como admin e configura cada roteador:

- senha do admin (`provnoc-chr-lab`, só de laboratório);
- identidade e IP no cabo entre os dois;
- descoberta de vizinhos com LLDP;
- SNMP com a comunidade `comunidade-do-chr-123` (a `public` é desligada);
- um usuário SNMPv3 `provnocv3` com SHA e AES (`security=private`).

Se ele falhar por demora no boot, rode de novo.

## Ver e testar na mão

1. **Ver os roteradores:** abra a **WebFig**, a tela web do próprio RouterOS: http://127.0.0.1:8081 (CHR-POP-A) e http://127.0.0.1:8082 (CHR-OLT-B). Entre com o usuário `admin` e a senha `provnoc-chr-lab` (definida pelo `configurar.py`; a WebFig não aceita a senha em branco). Em *IP → Neighbors*, cada um mostra o outro; em *IP → SNMP*, a configuração.
2. **Ver o que o ProvNOC lê:** em `backend/`, rode `python ../lab/routeros/observar.py`. A cada 3 segundos, ele mostra o estado da ether2, o uptime e o vizinho LLDP de cada roteador, lidos pelo cliente SNMP do ProvNOC.
3. **Derrubar uma porta:** na WebFig do CHR-OLT-B, vá em *Interfaces*, selecione a **ether2** e clique em *Disable*. Em poucos segundos o `observar.py` mostra "ether2 CAÍDA". Clique em *Enable* para voltar.

## Validar

- **SNMPv2c, walk, LLDP, sugestão de topologia e interface caída,** a partir de `backend/`:

  ```
  python ../lab/routeros/validar.py
  ```

- **SNMPv3 cifrado:** precisa da `cryptography`, então roda num contêiner Linux na rede dos roteadores:

  ```
  docker run --rm --network container:provnoc-chr -v "$PWD/backend:/app:ro" -v "$PWD/lab/routeros:/lab:ro" \
    -e PYTHONPATH=/app -w /app python:3.14-slim sh -c "pip install -q sqlalchemy pg8000 pydantic pydantic-settings \
    cryptography PyJWT && python /lab/validar_v3.py"
  ```

  Dentro do contêiner, use o IP dele, e não o 127.0.0.1. O encaminhamento de porta do QEMU responde por esse endereço, e o cliente do ProvNOC recusa respostas que venham de outro endereço.

Para desligar: `docker rm -f provnoc-chr`.

## O que o equipamento real mostrou

Validado em 31/10/2026.

| Item | Resultado |
|---|---|
| SNMPv2c GET e walk | OK, de 20 a 60 ms. A comunidade `public` desligada fica sem resposta. |
| `ifIndex` | **1 é a `lo`**: a ether1 é o índice 2 e a ether2, o 3. No cadastro, `snmp_if_index` da ether2 é 3. |
| Interface desligada (`/interface disable ether2`) | `ifOperStatus` 2, e 1 de novo ao religar. |
| LLDP-MIB | O RouterOS publica a tabela. Cada CHR viu o outro na ether2, e a sugestão deu "CHR-OLT-B → pai CHR-POP-A" com confiança alta. |
| SNMPv3 SHA (authNoPriv) | OK. |
| SNMPv3 SHA + AES (authPriv) | OK, depois de duas correções (abaixo). Também conferido com o `snmpget` do net-snmp como referência. |
| SNMPv3 com senha errada ou sem criptografia | O RouterOS não responde (não manda Report). A mensagem do ProvNOC lembra que a senha de privacidade pode estar errada. |

**Diferenças do RouterOS que exigiram ajuste no ProvNOC:**

1. **GETNEXT com duas variáveis.** No fim de uma tabela, ele devolve o OID pedido vazio e mais o próximo objeto da MIB. O walk passou a usar a primeira variável que avança.
2. **PortId local em forma de MAC.** `lldpLocPortId` vem com o subtipo MAC, e o nome ("ether2") fica em `lldpLocPortDesc`. A leitura LLDP passou a preferir a descrição.
3. **Enchimento no AES.** O RouterOS completa o último bloco do ScopedPDU cifrado (no teste, 7 bytes `0x05`), embora o AES-CFB não tenha enchimento pela RFC 3826. O net-snmp ignora essas sobras, e o ProvNOC também, até um bloco (a assinatura da mensagem é conferida antes).
4. **Descoberta SNMPv3 com tempo 0.** O Report da descoberta vem com `engineBoots` e `engineTime` zerados. O primeiro pedido assinado recebe um Report "fora da janela" (cifrado), com o tempo certo, e o cliente refaz o pedido.
5. **Endereço de gerência no LLDP.** O RouterOS anuncia só um IPv6 de enlace, então o vizinho é reconhecido pelo nome (lldpRemSysName), e não pelo IPv4.

Os itens 1, 2 e 3 têm teste de regressão em `backend/tests/test_lldp.py` e em `test_snmpv3_priv.py`.
