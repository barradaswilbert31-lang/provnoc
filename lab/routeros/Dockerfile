FROM alpine:3.20
RUN apk add --no-cache qemu-system-x86_64 qemu-img curl unzip
ARG VERSAO=7.16.2
RUN curl -fsSL -o /tmp/chr.zip https://download.mikrotik.com/routeros/${VERSAO}/chr-${VERSAO}.img.zip \
 && unzip /tmp/chr.zip -d /chr && rm /tmp/chr.zip && ls -l /chr
