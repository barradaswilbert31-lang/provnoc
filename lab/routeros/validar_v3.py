"""SNMPv3 cifrado (SHA + AES) contra os dois CHR. Roda num contêiner Linux na rede do provnoc-chr (precisa da cryptography)."""
import os
os.environ.setdefault("DATABASE_URL", "postgresql+pg8000://x:y@127.0.0.1:1/x")
os.environ.setdefault("JWT_SECRET", "chave-qualquer-do-laboratorio-com-mais-de-32-caracteres")
from app import snmp, snmpv3, lldp
from app.snmpv3 import UsuarioV3
import socket
IP = socket.gethostbyname(socket.gethostname())   # o QEMU responde por este endereço, e não pelo loopback
print('alvo:', IP)
print("cryptography:", snmpv3.criptografia_disponivel())
for porta in (16101, 16102):
    snmpv3._motores.clear()
    certo = UsuarioV3("provnocv3", "senha-auth-chr-123", "SHA", "senha-aes-chr-123")
    v, rtt = snmp.get(IP, [snmp.SYS_NAME, snmp.SYS_UPTIME, snmp.IF_OPER_STATUS + ".3"], certo, porta, 5.0)
    print(porta, "authPriv SHA+AES:", v, f"{rtt:.0f} ms")
    print(porta, "walk cifrado ifDescr:", [x for _, x in snmp.walk(IP, "1.3.6.1.2.1.2.2.1.2", certo, porta, 5.0)])
    print(porta, "LLDP cifrado:", lldp.ler_vizinhos(IP, certo, porta, 5.0))
    for rotulo, u in (("senha AES errada", UsuarioV3("provnocv3", "senha-auth-chr-123", "SHA", "senha-aes-errada-99")),
                      ("sem criptografia", UsuarioV3("provnocv3", "senha-auth-chr-123", "SHA")),
                      ("senha auth errada", UsuarioV3("provnocv3", "senha-auth-errada-9", "SHA", "senha-aes-chr-123"))):
        snmpv3._motores.clear()
        try:
            snmp.get(IP, [snmp.SYS_NAME], u, porta, 2.0)
            print(porta, rotulo, ": ACEITO (inesperado)")
        except snmp.SnmpError as e:
            print(porta, rotulo, ": recusado ->", str(e)[:110])
