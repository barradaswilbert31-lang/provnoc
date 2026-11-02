# Tutorial em vídeo do ProvNOC

Treinamento completo do ProvNOC, gravado na interface real do sistema (ambiente de demonstração, dados fictícios), com narração em português, legendas e destaques nos botões e campos usados.

## Vídeos

Os vídeos ficam em `docs/tutorial/video/`, fora do git (são grandes). São 1920 × 1080, H.264 + AAC, com legendas `.srt` ao lado de cada arquivo.

| Arquivo | Conteúdo | Duração |
|---|---|---|
| `ProvNOC - Tutorial completo.mp4` | Os 10 capítulos, com marcadores de capítulo | 50:17 |
| `01 - Apresentação do ProvNOC.mp4` | Vídeo introdutório: o que é, para quem, arquitetura | 03:52 |
| `02 - Acesso ao sistema.mp4` | Login, erros, bloqueio, perfis, sair | 03:45 |
| `03 - Conhecendo a interface.mp4` | Menu, indicadores, topologia, incidentes | 05:40 |
| `04 - Monitoramento de rede.mp4` | Coleta, histerese, equipamento, exemplo da OLT-02 | 06:22 |
| `05 - Gerenciamento de chamados.mp4` | Chamado, status, delegação, técnico, cliente sem internet | 07:42 |
| `06 - Investigação e resolução de problemas.mp4` | Roteiro em 7 passos, sistema × equipe | 05:29 |
| `07 - Painel administrativo.mp4` | Usuários, auditoria, importação, coletores, avisos, manutenções, backup, conta | 09:49 |
| `08 - Relatórios, indicadores e histórico.mp4` | Indicadores, histórico de chamados, limitações | 02:28 |
| `09 - Demonstração prática completa.mp4` | Cenário do POP-A sem energia, do alerta ao fechamento | 03:31 |
| `10 - Encerramento.mp4` | Recapitulação, benefícios, limitações, como praticar | 01:39 |

## Documentos

- [Tutorial por capítulos](tutorial-por-capitulos.md): o conteúdo de cada módulo em texto, com os tempos no vídeo.
- [Guia rápido](guia-rapido.md): os procedimentos principais, resumidos.
- [Roteiro da narração](roteiro-narracao.md): todo o texto falado, frase a frase, com os tempos.
- [Roteiro visual das cenas](roteiro-visual.md): tela, ação, destaque, explicação e duração de cada cena.
- [Relatório de funcionalidades](relatorio-funcionalidades.md): o que está implementado, parcialmente implementado e o que não pôde ser verificado.
- [Produção](producao/LEIA-ME.md): como o vídeo foi gravado e como regravar quando a interface mudar.

## Sobre a gravação

- Os usuários (Carla, gestora; Ana, NOC; Tiago, técnico de campo) e o "Provedor Demonstração" são fictícios.
- As falhas foram provocadas pelos botões de simulação, que só existem com `ENABLE_SIMULATION=true` (laboratório). No capítulo 9, o religamento do POP-A foi feito pela mesma simulação, nos bastidores, com o perfil NOC.
- Telegram, e-mail e agendador ficaram desligados na gravação, de propósito: por isso os avisos aparecem "na fila".
- O token do coletor remoto aparece borrado.
- A narração é sintética (voz pt-BR "Maria" do Windows).
