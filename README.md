# ProvNOC

Plataforma web de monitoramento, topologia e chamados para provedores de internet.

## Links
- Protótipo no Figma: https://www.figma.com/design/bdWdVrkdfeRlxgaIA9QNUj/Plataforma-NOC-para-Provedores---Prot%C3%B3tipo?node-id=0-1&t=hPGgmwlHQbTNNEcP-1
- Documento técnico: docs/ProvNOC-Documento-Tecnico-Completo.docx

## Equipe
Wilbert Barradas, Ruberty Carlos, Daniel Mendes, Ana Keliny, João Freire

Disciplina: Experiência aplicada em infraestrutura e segurança
Professor: Rafael De Souza Alfaia
## Coletor remoto (laboratório)

O agente roda dentro da rede do provedor, mede por ICMP e SNMP e envia os lotes à plataforma por HTTPS (conexão de saída; a plataforma nunca entra na rede do provedor).

1. Gere um certificado de laboratório (Git Bash), dentro de `backend/`:
   `openssl req -x509 -newkey rsa:2048 -nodes -days 30 -keyout key.pem -out cert.pem -subj "//CN=localhost" -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"`
2. Suba a API com HTTPS: `uvicorn app.main:app --port 8443 --ssl-keyfile key.pem --ssl-certfile cert.pem`
3. Como gestor, registre o coletor em `POST /collectors/register` com `{"nome": "coletor-01"}`. O token aparece uma única vez.
4. Copie `agente.env.example` para `agente.env`, cole o token e rode: `python -m app.agente --env agente.env`

O agente não usa o banco nem o `.env` da plataforma e recusa `http://` fora do localhost. Lotes com mais de 120 s de diferença no relógio são recusados. `GET /collectors` mostra cada coletor como `ok`, `sem_sinal` (3 min sem lote), `nunca_enviou` ou `revogado`; `POST /collectors/{id}/revogar` derruba o token na hora.
