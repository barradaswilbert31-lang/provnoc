#!/bin/sh
# Monta a rede dentro do contêiner e liga os 3 roteadores. Topologia (docs/contratos.md):
#
#   coletor 10.255.0.10 ── tap-ger ── ether1 [BORDA-01] ether2 ══ ether1 [POP-CENTRO]   ether2 ── OLT-CEN-01 172.30.1.2
#                                              ether3 ══ ether1 [POP-BRASILIA] ether2 ── OLT-BRA-01 172.30.2.2
#                                              ether4: NAT do QEMU (saída)
set -e
IMG=$(ls /chr/*.img)
for r in borda cen bra; do [ -f /discos/$r.img ] || cp "$IMG" /discos/$r.img; done

# ao religar o contêiner (docker start), sobram do boot anterior os arquivos dos namespaces das OLTs:
# limpa tudo antes de montar de novo
for n in cen bra; do ip netns del olt-$n 2>/dev/null || rm -f /run/netns/olt-$n /var/run/netns/olt-$n; done
for l in tap-ger tap-cen tap-bra br-cen br-bra v-cen v-bra; do ip link del $l 2>/dev/null || true; done

# LAN de gerência: o contêiner é o "computador do NOC"
ip tuntap add dev tap-ger mode tap
ip addr add 10.255.0.10/24 dev tap-ger
ip link set tap-ger up

# OLTs provisórias: um namespace de rede por OLT, ligado à ether2 do POP por uma ponte
mkdir -p /run/netns
for x in cen:1 bra:2; do
  n=${x%%:*}; i=${x##*:}
  ip tuntap add dev tap-$n mode tap
  ip link add br-$n type bridge
  ip link set tap-$n master br-$n
  ip link add v-$n type veth peer name olt-$n-eth0
  ip link set v-$n master br-$n
  ip netns add olt-$n
  ip link set olt-$n-eth0 netns olt-$n
  ip netns exec olt-$n ip addr add 172.30.$i.2/24 dev olt-$n-eth0
  ip netns exec olt-$n ip link set lo up
  ip netns exec olt-$n ip link set olt-$n-eth0 up
  ip netns exec olt-$n ip route add default via 172.30.$i.1
  for l in tap-$n br-$n v-$n; do ip link set $l up; done
done

ACC="-accel tcg"
[ -e /dev/kvm ] && ACC="-accel kvm"
chr() {  # nome, porta do console, placas...
  nome=$1; porta=$2; shift 2
  qemu-system-x86_64 $ACC -m 256 -smp 1 -drive file=/discos/$nome.img,format=raw "$@" \
    -serial tcp:0.0.0.0:$porta,server=on,wait=off -display none -monitor none &
}
chr borda 5101 \
  -netdev tap,id=b1,ifname=tap-ger,script=no,downscript=no -device e1000,netdev=b1,mac=52:54:00:a1:00:01 \
  -netdev socket,id=b2,listen=127.0.0.1:4401 -device e1000,netdev=b2,mac=52:54:00:a1:00:02 \
  -netdev socket,id=b3,listen=127.0.0.1:4402 -device e1000,netdev=b3,mac=52:54:00:a1:00:03 \
  -netdev user,id=b4 -device e1000,netdev=b4,mac=52:54:00:a1:00:04
sleep 2
chr cen 5102 \
  -netdev socket,id=c1,connect=127.0.0.1:4401 -device e1000,netdev=c1,mac=52:54:00:c1:00:01 \
  -netdev tap,id=c2,ifname=tap-cen,script=no,downscript=no -device e1000,netdev=c2,mac=52:54:00:c1:00:02
chr bra 5103 \
  -netdev socket,id=r1,connect=127.0.0.1:4402 -device e1000,netdev=r1,mac=52:54:00:b1:00:01 \
  -netdev tap,id=r2,ifname=tap-bra,script=no,downscript=no -device e1000,netdev=r2,mac=52:54:00:b1:00:02
echo "roteadores ligando ($ACC)"

# rotas da rede do provedor pela BORDA-01 (o tap só fica "up" depois que o QEMU o abre)
sleep 3
for r in 10.0.0.0/24 10.1.0.0/16 172.30.0.0/16; do ip route replace $r via 10.255.0.1 dev tap-ger; done

# WebFig dos roteadores, vista a partir da gerência (o RouterOS só aceita a WebFig da 10.255.0.0/24)
socat TCP-LISTEN:8091,fork,reuseaddr TCP:10.0.0.1:80 &
socat TCP-LISTEN:8092,fork,reuseaddr TCP:10.0.0.11:80 &
socat TCP-LISTEN:8093,fork,reuseaddr TCP:10.0.0.12:80 &
# o ProvNOC roda no Windows: o coletor fala com ele por um túnel local (127.0.0.1:8000 -> host)
socat TCP-LISTEN:8000,bind=127.0.0.1,fork,reuseaddr TCP4:host.docker.internal:8000 &

# coletor do ProvNOC: começa quando o preparar.py gravar o agente.env, e volta se cair
(
  set +e   # o coletor sai com erro quando o token é revogado: o laço precisa continuar e reler o agente.env
  while [ ! -f /lab/agente.env ]; do sleep 5; done
  cd /provnoc
  while true; do
    python3 -u -m app.agente --env /lab/agente.env 2>&1
    sleep 10
  done
) &
wait
