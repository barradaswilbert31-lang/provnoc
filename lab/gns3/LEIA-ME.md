# Rede de Altamira no GNS3: passo a passo

Guia para montar, **no computador do GNS3**, o núcleo da rede fictícia de Altamira: a BORDA-01 e dois POPs com MikroTik CHR, OSPF e SNMP. É a frente D. O contrato (nomes, IPs, comunidade SNMP) está em [`docs/contratos.md`](../../docs/contratos.md); se algo aqui divergir dele, vale o contrato.

Ao final, de dentro da rede virtual, o `snmpget` responde nas loopbacks dos três roteadores, e derrubar uma interface na BORDA-01 isola um POP. Na etapa 1 entra o coletor do ProvNOC nessa mesma rede, e essa queda vira chamado.

## O que você precisa

| Item | Detalhe |
|---|---|
| Computador | 16 GB de RAM (funciona com 8 GB, apertado), processador com virtualização, 30 GB livres |
| Virtualização | ligada na BIOS/UEFI (Intel VT-x ou AMD-V). Confira no Gerenciador de Tarefas → Desempenho → CPU → "Virtualização: Habilitado" |
| GNS3 | 2.2.x, instalador "all-in-one" de [gns3.com](https://www.gns3.com/software/download) (conta gratuita) |
| GNS3 VM | **mesma versão** do GNS3, para VMware Workstation Player (recomendado) ou VirtualBox |
| MikroTik CHR | 7.16.2, "Raw disk image" (`chr-7.16.2.img.zip`) em [mikrotik.com/download](https://mikrotik.com/download), seção Cloud Hosted Router. A licença gratuita limita a 1 Mbit/s por interface, o que basta para o laboratório |
| Este repositório | pasta `lab/gns3/rsc/` com as configurações de cada roteador |

Memória da topologia: cada CHR usa 256 MB; o nó de teste, 128 MB. A GNS3 VM com 4 GB sobra para a etapa 1.

## 1. Instalar o GNS3 e a GNS3 VM

1. Instale o VMware Workstation Player (ou o VirtualBox).
2. Instale o GNS3 all-in-one. Na tela de componentes, os padrões servem.
3. Baixe a GNS3 VM da mesma versão e importe no VMware (abrir o `.ova`). Dê **4 GB de RAM e 2 núcleos**.
4. Abra o GNS3. No assistente de configuração, escolha **"Run appliances in a virtual machine"**, selecione a VM e confirme a RAM.
5. A VM deve aparecer verde em *Servers Summary* (painel da direita). Se ficar vermelha, a causa costuma ser a virtualização desligada na BIOS ou o Hyper-V do Windows competindo com o VMware (desligue "Plataforma de Máquina Virtual" e "Hyper-V" em Recursos do Windows, reinicie).

## 2. Criar o modelo do MikroTik CHR

1. Descompacte o `chr-7.16.2.img.zip`. Fica o arquivo `chr-7.16.2.img`.
2. GNS3 → *Edit → Preferences → QEMU VMs → New*.
3. *Run this QEMU VM on the GNS3 VM* → Next.
4. Nome: `MikroTik CHR 7.16` → QEMU binary padrão (`qemu-system-x86_64`) → RAM **256 MB**.
5. Console type: **telnet**.
6. Disk image (hda): *New image* → escolha o `chr-7.16.2.img` → aceite copiar para a VM.
7. Finish. Depois, em *Edit* do modelo:
   - aba *Network*: **Adapters = 5**, tipo `virtio-net-pci`, *Name format* `ether{port1}` (numera a partir de 1);
   - aba *General*: categoria *Routers*, símbolo de roteador.

Com isso a primeira placa do GNS3 se chama `ether1`, como dentro do RouterOS.

## 3. Montar a topologia

Crie um projeto novo chamado `altamira-lab` e arraste:

- 3× `MikroTik CHR 7.16`, renomeados para `BORDA-01`, `POP-CENTRO` e `POP-BRASILIA`;
- 1× *Ethernet switch*, renomeado para `SW-GERENCIA`;
- 1× *NAT* (dá saída para a internet e para a rede da sala);
- 1× nó de teste: *File → New template → Install an appliance from the GNS3 server → Guests → "Alpine Linux"* (Docker). Renomeie para `TESTE-GERENCIA`.

Ligue os cabos **exatamente** nestas portas:

```
                         NAT
                          │
                        ether4
  TESTE-GERENCIA ── SW-GERENCIA ── ether1 [BORDA-01] ether2 ── ether1 [POP-CENTRO]
     10.255.0.20      (porta 1)  (porta 2)  10.255.0.1   ether3 ── ether1 [POP-BRASILIA]
```

| De | Para | Rede |
|---|---|---|
| BORDA-01 ether1 | SW-GERENCIA porta 2 | `10.255.0.0/24` (gerência) |
| TESTE-GERENCIA eth0 | SW-GERENCIA porta 1 | `10.255.0.20` |
| BORDA-01 ether2 | POP-CENTRO ether1 | `10.1.0.0/30` |
| BORDA-01 ether3 | POP-BRASILIA ether1 | `10.1.0.4/30` |
| BORDA-01 ether4 | NAT | DHCP (`192.168.122.x`) |

`ether2` dos POPs fica livre: é onde entram as OLTs simuladas na etapa 2.

## 4. Configurar os roteadores

Para cada roteador, nesta ordem: BORDA-01, POP-CENTRO, POP-BRASILIA.

1. Botão direito → *Start*. Espere uns 20 s e dê dois cliques para abrir o console.
2. Login `admin`, senha vazia (Enter). Recuse a licença (`n`) se perguntar.
3. O RouterOS pede uma senha nova. **Escolha uma e guarde fora do Git** (gerenciador de senhas ou papel). Use a mesma nos três para facilitar a apresentação.
4. Abra o arquivo do roteador em `lab/gns3/rsc/` (por exemplo `BORDA-01.rsc`) num editor de texto, copie tudo e cole no console. Se o console engolir linhas, cole um bloco por vez (cada bloco começa com `# ----`).
5. Confira que não apareceu `failure` nem `syntax error`. O prompt muda para `[admin@BORDA-01] >`.

Depois dos três, confira na BORDA-01:

```
/routing ospf neighbor print        # dois vizinhos, estado Full
/ip route print where dst-address~"10.0.0"   # 10.0.0.11/32 e 10.0.0.12/32 aprendidas por OSPF (DAo)
/ping 10.0.0.11 src-address=10.0.0.1 count=3
/ip dhcp-client print               # ether4 com status "bound"
```

Se o OSPF não sobe, quase sempre é cabo na porta errada: compare com a tabela da seção 3 (`/interface print` mostra quais estão com link, marcadas com `R`).

## 5. Testar o SNMP pela gerência

No `TESTE-GERENCIA` (botão direito → *Edit config*), troque o conteúdo por:

```
auto eth0
iface eth0 inet static
    address 10.255.0.20
    netmask 255.255.255.0
    gateway 10.255.0.1
    up echo nameserver 8.8.8.8 > /etc/resolv.conf
```

*Start*, abra o console e rode:

```sh
apk add net-snmp-tools                                       # precisa da saída NAT funcionando
snmpget -v2c -c provnoc-lab-ro 10.0.0.1  1.3.6.1.2.1.1.5.0   # SNMPv2-MIB::sysName.0 = STRING: BORDA-01
snmpget -v2c -c provnoc-lab-ro 10.0.0.11 1.3.6.1.2.1.1.5.0   # POP-CENTRO
snmpget -v2c -c provnoc-lab-ro 10.0.0.12 1.3.6.1.2.1.1.5.0   # POP-BRASILIA
snmpget -v2c -c public 10.0.0.11 1.3.6.1.2.1.1.5.0           # tem que dar Timeout: public desligada
snmpwalk -v2c -c provnoc-lab-ro 10.0.0.11 1.3.6.1.2.1.2.2.1.2 # nomes das interfaces e seus ifIndex
```

Anote o `ifIndex` da `ether1` de cada POP (normalmente 1): é a interface cujo estado o ProvNOC acompanha.

## 6. Injetar falhas

Todas se desfazem sem reiniciar nada.

| Falha | Como fazer | O que acontece na rede | O que o ProvNOC deve mostrar (etapa 1) |
|---|---|---|---|
| Queda do enlace para o Centro | console da BORDA-01: `/interface disable ether2` (volta com `enable`) | POP-CENTRO e tudo atrás dele somem | após 3 ciclos, chamado com causa raiz **POP-CENTRO**; OLT e CTOs dele suprimidas |
| Cabo cortado | no GNS3, botão direito no cabo BORDA-01–POP-BRASILIA → *Suspend* (volta com *Resume*) | POP-BRASILIA isolado | chamado com causa raiz **POP-BRASILIA** |
| Roteador desligado | botão direito em POP-CENTRO → *Stop* (volta com *Start* e uns 30 s) | igual à queda do enlace | igual |
| Interface caída sem perder o roteador | console do POP-CENTRO: `/interface disable ether2` | a LAN das OLTs cai, o POP continua respondendo | aviso de interface caída no POP (com o `ifIndex` da ether2 configurado) |

Na apresentação, use a primeira: dá para mostrar o comando no console e a tela do ProvNOC lado a lado.

## 7. Guardar e levar

- *File → Save project* sempre que mudar algo.
- Para levar a topologia para outro computador: *File → Export portable project*, marcando "include base images". O arquivo `.gns3project` fica grande (cerca de 200 MB); **não vai para o Git**.
- Backup da configuração de cada roteador: `/export file=altamira` e baixe o `.rsc` pelo WebFig, ou compare com os arquivos deste repositório.

## 8. Problemas comuns

| Sintoma | Causa provável |
|---|---|
| CHR não sai de "booting" | imagem errada (use a *Raw disk image*, não a `.vmdk`/`.vdi`) ou RAM < 256 MB |
| `ether1` do GNS3 não é a `ether1` do RouterOS | *Name format* do modelo diferente de `ether{port1}` (seção 2, passo 7) |
| `apk add` falha | NAT sem DHCP na BORDA-01 (`/ip dhcp-client print`) ou falta o gateway no TESTE-GERENCIA |
| `snmpget` dá Timeout com a comunidade certa | consulta saindo de fora de `10.255.0.0/24`, ou SNMP não habilitado (`/snmp print`) |
| WebFig não abre | só abre a partir da gerência (`10.255.0.0/24`), de propósito |

## 9. Próximas etapas

- **Etapa 1:** um segundo nó Docker na gerência (`10.255.0.10`) roda o coletor do ProvNOC e envia as medições ao ProvNOC por HTTPS. A imagem e o passo a passo entram neste diretório. O coletor só aceita `https://` fora do próprio computador, então o ProvNOC da apresentação roda com o proxy HTTPS (`deploy/`).
- **Etapa 2:** contêineres de OLT simulada (frente C) na `ether2` de cada POP (`172.30.1.0/24`, `172.30.2.0/24`).
- **Etapa 4:** enlace extra POP-CENTRO ether3 ↔ POP-BRASILIA ether3 (`10.1.0.8/30`) fechando o anel, e mais POPs.
