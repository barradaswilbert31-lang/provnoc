# Rede fictícia de Altamira, núcleo (etapa 1): 3 MikroTik CHR em QEMU, LAN de gerência com o
# coletor do ProvNOC e duas OLTs provisórias (só respondem ping) atrás dos POPs.
FROM alpine:3.20
RUN apk add --no-cache qemu-system-x86_64 qemu-img curl unzip
ARG VERSAO=7.16.2
RUN curl -fsSL -o /tmp/chr.zip https://download.mikrotik.com/routeros/${VERSAO}/chr-${VERSAO}.img.zip \
 && unzip /tmp/chr.zip -d /chr && rm /tmp/chr.zip && ls -l /chr
RUN apk add --no-cache python3 iproute2 iputils socat
