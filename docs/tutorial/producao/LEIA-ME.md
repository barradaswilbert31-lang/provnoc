# Produção do tutorial em vídeo

Ferramentas usadas para gravar o tutorial na interface real do ProvNOC. Elas permitem regravar o vídeo quando a interface mudar: basta ajustar o `roteiro.py` e rodar de novo.

## Como funciona

1. **Banco só da gravação** (`provnoc_video`), no mesmo PostgreSQL de desenvolvimento. O banco de desenvolvimento não é tocado.
2. **API de gravação** na porta 8790 (`servidor_video.sh`): simulação ligada; agendador, backup automático, Telegram, e-mail e Zabbix desligados. Assim nenhum aviso real sai durante a gravação.
3. **Narração**: cada frase do roteiro vira um WAV com a voz pt-BR do Windows (Microsoft Maria, `tts.ps1`). A legenda mostra o texto original; a voz lê a forma falada de siglas e nomes (`pron.py`, por exemplo "OLT-02" → "ó éle tê 2").
4. **Gravação** (`roteiro.py` + `motor.py`): o Chrome headless abre o ProvNOC, e o roteiro clica, digita e navega de verdade. O screencast do DevTools captura cada quadro com o horário real. Por cima, uma camada (`overlay.js`) desenha a legenda, o cursor, os destaques, o zoom e as cartelas. O token do coletor e outros segredos aparecem borrados.
5. **Montagem** (`montar.py`): o ffmpeg (num contêiner, `Dockerfile.ffmpeg`) junta os quadros no tempo real, põe cada frase da narração no instante em que foi dita, normaliza o volume (−16 LUFS) e gera um MP4 por capítulo, o vídeo completo com marcadores de capítulo e as legendas `.srt`.
6. **Documentos** (`gerar_docs.py`): o roteiro de narração, o roteiro visual e o tutorial por capítulos saem dos tempos reais da gravação.

## Passo a passo

Pré-requisitos: Docker com o contêiner do banco de desenvolvimento no ar, a venv do projeto e o Chrome instalado.

```bash
docker build -t provnoc-ffmpeg:1 -f docs/tutorial/producao/Dockerfile.ffmpeg docs/tutorial/producao
```

1. Criar e preparar o banco (uma vez):
   - `docker exec provnoc-db-1 psql -U provnoc -d postgres -c "CREATE DATABASE provnoc_video"`
   - com `DATABASE_URL` apontando para `provnoc_video`: `alembic upgrade head`, `python simulator/seed.py` e `python docs/tutorial/producao/preparar_video.py` (cria os usuários de teste com uma senha aleatória, guardada em `credenciais_video.json`, fora do git).
   - Opcional, para o gráfico do equipamento ter leituras SNMP: `python -m app.cli lab preparar`, o agente simulado (`python -m app.snmpsim`, com `SNMP_PORT=1161` e uma community de 12+ caracteres) e algumas dezenas de `python -m app.cli coletar`.
2. Subir a API de gravação: `sh docs/tutorial/producao/servidor_video.sh` e criar o histórico de demonstração: `python historico.py`.
3. Guardar o estado-base: pare a API e rode `CREATE DATABASE provnoc_video_base TEMPLATE provnoc_video`. Antes de cada gravação, `reset_db.ps1` volta o banco a esse estado (os códigos dos chamados, como INC-0003, dependem disso).
4. Narração: `python roteiro.py seco` lista as frases; gere os WAV com `tts.ps1` (veja o cabeçalho do arquivo).
5. Ensaio rápido, sem narração (confere os seletores): `python roteiro.py ensaio`.
6. Gravação: `reset_db.ps1`, subir a API e `python roteiro.py gravar` (cerca de 1 hora, em tempo real).
7. Montagem: `python montar.py saida ../video` e documentos: `python gerar_docs.py saida ..`.

## Cuidados

- O `roteiro.py` cita números que dependem do estado-base (por exemplo, "sete alertas viraram dois incidentes"). Se mudar o histórico, revise essas falas.
- A página é gravada com zoom de 125% (texto nítido em 1080p). O `overlay.js` compensa esse zoom nas alturas de tela inteira.
- O botão **Restaurar tudo** apaga as medições: não use no banco de gravação depois de gerar o histórico.
