#!/bin/sh
# Dois CHR ligados pela ether2 (cabo virtual por socket). ether1 de cada um usa a rede "user"
# do QEMU, com a porta SNMP encaminhada para o cont?iner; o console serial fica num TCP.
set -e
IMG=$(ls /chr/*.img)
cp "$IMG" /tmp/a.img
cp "$IMG" /tmp/b.img
ACC="-accel tcg"
[ -e /dev/kvm ] && ACC="-accel kvm"
qemu-system-x86_64 $ACC -m 256 -smp 1 -drive file=/tmp/a.img,format=raw \
  -netdev user,id=a1,hostfwd=udp::16101-:161,hostfwd=tcp::8081-:80 -device e1000,netdev=a1,mac=52:54:00:aa:00:01 \
  -netdev socket,id=a2,listen=127.0.0.1:4444 -device e1000,netdev=a2,mac=52:54:00:aa:00:02 \
  -serial tcp:0.0.0.0:5001,server=on,wait=off -display none -monitor none &
sleep 2
qemu-system-x86_64 $ACC -m 256 -smp 1 -drive file=/tmp/b.img,format=raw \
  -netdev user,id=b1,hostfwd=udp::16102-:161,hostfwd=tcp::8082-:80 -device e1000,netdev=b1,mac=52:54:00:bb:00:01 \
  -netdev socket,id=b2,connect=127.0.0.1:4444 -device e1000,netdev=b2,mac=52:54:00:bb:00:02 \
  -serial tcp:0.0.0.0:5002,server=on,wait=off -display none -monitor none &
echo "aceleracao: $ACC"
wait
