# BORDA-01: rede ficticia de laboratorio de Altamira (ProvNOC). Nenhum dado de provedor real.
# MikroTik CHR 7.16. Cole no console do roteador (ou /import). Contrato: docs/contratos.md
# A senha do admin NAO esta aqui: defina a sua no primeiro login.

/system identity set name=BORDA-01
/ip dhcp-client remove [find interface=ether1]
/interface bridge add name=loopback comment="loopback: endereco monitorado pelo ProvNOC"

/ip address
add address=10.0.0.1/32 interface=loopback
add address=10.255.0.1/24 interface=ether1 comment="LAN de gerencia do NOC (coletor 10.255.0.10)"
add address=10.1.0.1/30 interface=ether2 comment="enlace BORDA-01 - POP-CENTRO"
add address=10.1.0.5/30 interface=ether3 comment="enlace BORDA-01 - POP-BRASILIA"

# ---- saida para a internet ou a rede da sala pelo no NAT do GNS3 (o coletor fala com o ProvNOC por aqui)
/ip dhcp-client add interface=ether4 comment="no NAT do GNS3"
/ip firewall nat add chain=srcnat out-interface=ether4 action=masquerade comment="gerencia sai pela ether4"
/ip firewall filter
add chain=input connection-state=established,related action=accept
add chain=input in-interface=ether4 action=drop comment="nada entra pela saida NAT"

# ---- OSPF (area 0): as loopbacks 10.0.0.x se espalham pela rede
/routing ospf instance add name=altamira version=2 router-id=10.0.0.1
/routing ospf area add name=backbone area-id=0.0.0.0 instance=altamira
/routing ospf interface-template add area=backbone interfaces=loopback passive
/routing ospf interface-template add area=backbone interfaces=ether1 passive
/routing ospf interface-template add area=backbone interfaces=ether2,ether3 type=ptp
/routing ospf instance set altamira originate-default=if-installed

# ---- descoberta de vizinhos (LLDP), usada pelo ProvNOC para sugerir a topologia
/ip neighbor discovery-settings set discover-interface-list=all protocol=cdp,lldp,mndp

# ---- SNMP: so leitura, so para a LAN de gerencia; a comunidade public fica desligada
/snmp community set [find default=yes] disabled=yes
/snmp community add name=provnoc-lab-ro addresses=10.255.0.0/24 read-access=yes write-access=no
/snmp set enabled=yes contact="NOC Altamira (laboratorio)" location="Altamira-PA, borda (rede ficticia)"

# ---- servicos: sem telnet, ftp e api; WebFig, SSH e Winbox so a partir da gerencia
/ip service set telnet,ftp,api,api-ssl disabled=yes
/ip service set www,ssh,winbox address=10.255.0.0/24

/system clock set time-zone-name=America/Belem
