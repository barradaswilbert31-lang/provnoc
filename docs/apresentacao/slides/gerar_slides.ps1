# Gera os slides da apresentação de 26/11 pelo próprio PowerPoint (COM).
# Uso, na raiz do repositório:  powershell -ExecutionPolicy Bypass -File docs/apresentacao/slides/gerar_slides.ps1
# Saída: docs/apresentacao/slides/ProvNOC-Apresentacao.pptx e uma prévia PNG de cada slide em previa/.
# Pouco texto na tela; a fala de cada slide fica nas anotações do apresentador.
$ErrorActionPreference = "Stop"
$AQUI = Split-Path -Parent $MyInvocation.MyCommand.Path
$SAIDA = Join-Path $AQUI "ProvNOC-Apresentacao.pptx"
$PREVIA = Join-Path $AQUI "previa"

function Cor([int]$r, [int]$g, [int]$b) { return $r + 256 * $g + 65536 * $b }
# paleta: a mesma linguagem de console do ProvNOC
$TINTA = Cor 15 23 42        # texto principal
$NAVY = Cor 30 58 95         # títulos e caixas fortes
$AZUL = Cor 37 99 235        # destaque
$MUDO = Cor 100 116 139      # texto secundário
$LINHA = Cor 203 213 225     # bordas
$FUNDO2 = Cor 241 245 249    # caixas claras
$BRANCO = Cor 255 255 255
$VERM = Cor 220 38 38
$VERM2 = Cor 254 226 226
$VERDE = Cor 22 163 74
$VERDE2 = Cor 220 252 231
$CINZA = Cor 148 163 184
$CINZA2 = Cor 226 232 240
$SEM = -1                    # caixa sem borda
$FONTE = "Segoe UI"
$FONTE_T = "Segoe UI Semibold"

$app = New-Object -ComObject PowerPoint.Application
$pres = $app.Presentations.Add(0)
$pres.PageSetup.SlideWidth = 960
$pres.PageSetup.SlideHeight = 540

function Texto($sl, $x, $y, $w, $h, $t, $tam, $cor, [switch]$negrito, [int]$alinha = 1, [string]$fonte = $FONTE, [int]$vert = 1) {
  $s = $sl.Shapes.AddTextbox(1, $x, $y, $w, $h)
  $tf = $s.TextFrame
  $tf.WordWrap = -1
  $tf.AutoSize = 0
  $tf.MarginLeft = 0; $tf.MarginRight = 0; $tf.MarginTop = 0; $tf.MarginBottom = 0
  $tf.VerticalAnchor = $vert
  $r = $tf.TextRange
  $r.Text = $t
  $r.Font.Name = $fonte
  $r.Font.Size = $tam
  $r.Font.Color.RGB = $cor
  $r.Font.Bold = [int][bool]$negrito
  $r.ParagraphFormat.Alignment = $alinha
  return $s
}

function Caixa($sl, $x, $y, $w, $h, $fundo, $borda, $t = "", $tam = 16, $cor = $TINTA, [switch]$negrito, [int]$forma = 5, [double]$raio = 0.12) {
  $s = $sl.Shapes.AddShape($forma, $x, $y, $w, $h)
  if ($forma -eq 5) { $s.Adjustments.Item(1) = [single]$raio }
  $s.Fill.ForeColor.RGB = $fundo
  if ($borda -lt 0) { $s.Line.Visible = 0 } else { $s.Line.ForeColor.RGB = $borda; $s.Line.Weight = [single]1.25 }
  $s.Shadow.Visible = 0
  $tf = $s.TextFrame
  $tf.WordWrap = -1
  $tf.MarginLeft = 8; $tf.MarginRight = 8; $tf.MarginTop = 4; $tf.MarginBottom = 4
  $tf.VerticalAnchor = 3
  $r = $tf.TextRange
  $r.Text = $t
  $r.Font.Name = $FONTE
  $r.Font.Size = $tam
  $r.Font.Color.RGB = $cor
  $r.Font.Bold = [int][bool]$negrito
  $r.ParagraphFormat.Alignment = 2
  return $s
}

function Seta($sl, $x1, $y1, $x2, $y2, $cor = $CINZA, $peso = 2, [switch]$dupla) {
  $l = $sl.Shapes.AddLine($x1, $y1, $x2, $y2)
  $l.Line.ForeColor.RGB = $cor
  $l.Line.Weight = [single]$peso
  $l.Line.EndArrowheadStyle = 2
  if ($dupla) { $l.Line.BeginArrowheadStyle = 2 }
  return $l
}

function Linha($sl, $x1, $y1, $x2, $y2, $cor = $LINHA, $peso = 1.5) {
  $l = $sl.Shapes.AddLine($x1, $y1, $x2, $y2)
  $l.Line.ForeColor.RGB = $cor
  $l.Line.Weight = [single]$peso
  return $l
}

$script:n = 0
function NovoSlide($bloco, $titulo, $notas) {
  $script:n++
  $sl = $pres.Slides.Add($script:n, 12)
  $sl.FollowMasterBackground = 0
  $sl.Background.Fill.ForeColor.RGB = $BRANCO
  # faixa fina no topo e rodapé discreto
  $f = $sl.Shapes.AddShape(1, 0, 0, 960, 6); $f.Fill.ForeColor.RGB = $NAVY; $f.Line.Visible = 0
  if ($bloco) { $null = Texto $sl 60 34 600 18 $bloco.ToUpper() 11 $AZUL -negrito }
  if ($titulo) { $null = Texto $sl 60 54 840 60 $titulo 32 $TINTA -fonte $FONTE_T }
  $null = Texto $sl 60 506 400 16 "ProvNOC" 10 $MUDO -negrito
  $null = Texto $sl 800 506 100 16 ("" + $script:n) 10 $MUDO -alinha 3
  $sl.NotesPage.Shapes.Placeholders(2).TextFrame.TextRange.Text = $notas
  return $sl
}

# árvore da rede: 1 borda, 2 POPs, 4 OLTs; modo "tudo" (tudo vermelho) ou "causa" (só a causa vermelha)
function Arvore($sl, $x0, $y0, $modo) {
  $w = 92; $h = 34
  $pos = @{ "BORDA" = @(($x0 + 150), $y0); "POP-A" = @(($x0 + 40), ($y0 + 90)); "POP-B" = @(($x0 + 260), ($y0 + 90)) }
  $folhas = @(@("OLT 1", ($x0 - 15), "POP-A"), @("OLT 2", ($x0 + 95), "POP-A"), @("OLT 3", ($x0 + 205), "POP-B"), @("OLT 4", ($x0 + 315), "POP-B"))
  $centro = { param($p) @(($p[0] + $w / 2), ($p[1] + $h / 2)) }
  foreach ($k in @("POP-A", "POP-B")) { $null = Linha $sl ($pos["BORDA"][0] + $w / 2) ($pos["BORDA"][1] + $h) ($pos[$k][0] + $w / 2) ($pos[$k][1]) $LINHA 1.75 }
  foreach ($f in $folhas) { $null = Linha $sl ($pos[$f[2]][0] + $w / 2) ($pos[$f[2]][1] + $h) ($f[1] + $w / 2) ($y0 + 180) $LINHA 1.75 }
  $cores = @{}
  if ($modo -eq "tudo") {
    foreach ($k in @("POP-A", "OLT 1", "OLT 2")) { $cores[$k] = @($VERM2, $VERM, $VERM) }
    foreach ($k in @("BORDA", "POP-B", "OLT 3", "OLT 4")) { $cores[$k] = @($VERDE2, $VERDE, $TINTA) }
  } else {
    $cores["POP-A"] = @($VERM, $VERM, $BRANCO)
    foreach ($k in @("OLT 1", "OLT 2")) { $cores[$k] = @($CINZA2, $CINZA, $MUDO) }
    foreach ($k in @("BORDA", "POP-B", "OLT 3", "OLT 4")) { $cores[$k] = @($VERDE2, $VERDE, $TINTA) }
  }
  foreach ($k in @("BORDA", "POP-A", "POP-B")) { $c = $cores[$k]; $null = Caixa $sl ($pos[$k][0]) ($pos[$k][1]) $w $h $c[0] $c[1] $k 12 $c[2] -negrito }
  foreach ($f in $folhas) { $c = $cores[$f[0]]; $null = Caixa $sl $f[1] ($y0 + 180) $w $h $c[0] $c[1] $f[0] 12 $c[2] -negrito }
  return @{ "popA" = $pos["POP-A"]; "w" = $w; "h" = $h; "folhaY" = ($y0 + 180) }
}

# ---------------------------------------------------------------- 1. capa
$sl = NovoSlide "" "" "RUBERTY. Boa noite. Nós somos o grupo do ProvNOC, um sistema de monitoramento de rede e de chamados para provedores de internet. (Apresentar os integrantes rapidamente.)"
$null = Texto $sl 60 120 840 90 "ProvNOC" 66 $NAVY -fonte $FONTE_T
$null = Texto $sl 60 205 840 40 "Da falha ao chamado, sem a enxurrada de alertas" 26 $AZUL
$null = Linha $sl 60 270 330 270 $AZUL 2
$null = Texto $sl 60 290 840 24 "Wilbert Barradas · Ruberty Carlos · Daniel Mendes · Ana Keliny · João Freire" 16 $TINTA
$null = Texto $sl 60 322 840 22 "Experiência aplicada em infraestrutura e segurança · Prof. Rafael De Souza Alfaia" 14 $MUDO
$null = Texto $sl 60 346 840 22 "Faculdade Serra Dourada · 26 de novembro de 2026" 14 $MUDO

# ---------------------------------------------------------------- 2. o problema
$sl = NovoSlide "Abertura · o problema" "Uma queda vira dezenas de alertas" ("RUBERTY. A rede de um provedor é uma árvore: borda, POPs nos bairros, OLTs e caixas de fibra até a casa do cliente. " +
  "Quando um equipamento do meio cai, tudo o que depende dele para de responder junto. O monitoramento comum mostra um alerta para cada um, " +
  "e a equipe perde tempo descobrindo qual é a causa enquanto os clientes ligam.")
$null = Arvore $sl 120 150 "tudo"
$null = Texto $sl 600 175 300 40 "3 alertas" 40 $VERM -fonte $FONTE_T
$null = Texto $sl 600 225 300 50 "para uma única falha. Numa rede real, são dezenas." 18 $TINTA
$null = Texto $sl 600 300 300 60 "Qual deles é a causa?" 22 $NAVY -fonte $FONTE_T

# ---------------------------------------------------------------- 3. a ideia
$sl = NovoSlide "Abertura · o objetivo" "A ideia: usar o desenho da rede" ("RUBERTY. O ProvNOC olha o desenho da rede para encontrar a causa raiz. Se um equipamento caiu e o de cima também, é só consequência. " +
  "Em vez de dezenas de alertas, a equipe recebe um único chamado, com a causa, os clientes afetados e a prioridade. O Daniel vai mostrar como funciona.")
$a = Arvore $sl 120 150 "causa"
$null = Texto $sl ($a.popA[0] - 110) ($a.popA[1] + 9) 100 20 "causa raiz" 13 $VERM -negrito -alinha 3
$null = Texto $sl 95 ($a.folhaY + 42) 220 20 "consequência" 13 $MUDO -alinha 2
$c = Caixa $sl 600 175 300 150 $FUNDO2 $LINHA "" 16
$null = Texto $sl 622 192 260 26 "1 chamado" 30 $NAVY -fonte $FONTE_T
$null = Texto $sl 622 240 260 80 ("Causa: POP-A" + [char]13 + "Clientes afetados: contados" + [char]13 + "Prioridade: pelo impacto") 16 $TINTA

# ---------------------------------------------------------------- 4. como funciona
$sl = NovoSlide "Desenvolvimento · como funciona" "Quatro passos, a cada ciclo" ("DANIEL. Primeiro a topologia: quem depende de quem, por planilha, Zabbix, relatório do ERP ou LLDP. " +
  "Depois a coleta: ping e SNMP em cada equipamento. Então a correlação: se o de cima caiu, é consequência; se está no ar, é a causa. " +
  "Por fim, um único chamado, com aviso por Telegram ou e-mail, que se resolve sozinho quando a rede volta. " +
  "Cuidados de NOC: só considera queda depois de 3 ciclos sem resposta, respeita manutenção programada e entende caminhos redundantes.")
$passos = @(@("1", "Topologia", "quem depende de quem"), @("2", "Coleta", "ping e SNMP"), @("3", "Correlação", "acha a causa raiz"), @("4", "Chamado", "um só, com o impacto"))
for ($i = 0; $i -lt 4; $i++) {
  $x = 60 + $i * 215
  $null = Caixa $sl $x 170 180 150 $FUNDO2 $LINHA "" 14
  $null = Texto $sl ($x + 18) 186 40 30 ($passos[$i][0]) 26 $AZUL -fonte $FONTE_T
  $null = Texto $sl ($x + 18) 230 150 30 ($passos[$i][1]) 22 $NAVY -fonte $FONTE_T
  $null = Texto $sl ($x + 18) 266 150 40 ($passos[$i][2]) 15 $MUDO
  if ($i -lt 3) { $null = Seta $sl ($x + 184) 245 ($x + 211) 245 $AZUL 2.5 }
}
$null = Texto $sl 60 360 840 24 "Confirma em 3 ciclos  ·  respeita manutenção  ·  entende caminhos redundantes" 16 $MUDO -alinha 2

# ---------------------------------------------------------------- 5. ferramentas
$sl = NovoSlide "Desenvolvimento · ferramentas" "Como as peças se conectam" ("DANIEL. Por dentro, tudo é Python. Seguindo uma medição: o coletor roda dentro da rede do provedor, faz ping e SNMP nos roteadores e OLTs " +
  "e manda o resultado por HTTPS, só com conexões de saída. A API, em FastAPI, grava no PostgreSQL, faz a correlação, abre o chamado e avisa por Telegram ou e-mail. " +
  "O NOC acompanha pelo navegador. A topologia vem de planilha, Zabbix, relatório do ERP ou LLDP; o roteador Wi-Fi do cliente, pelo GenieACS. " +
  "Tudo em contêineres Docker, HTTPS pelo Caddy e 541 testes automáticos a cada mudança no GitHub. Só ferramentas livres: o provedor não paga licença.")
$null = Caixa $sl 40 175 140 80 $FUNDO2 $LINHA ("Rede do provedor" + [char]13 + "MikroTik, OLTs") 14 $TINTA
$null = Caixa $sl 250 175 140 80 $FUNDO2 $LINHA ("Coletor" + [char]13 + "Python") 15 $TINTA -negrito
$null = Caixa $sl 450 165 210 100 $NAVY $SEM ("API ProvNOC" + [char]13 + "Python + FastAPI") 17 $BRANCO -negrito
$null = Caixa $sl 470 330 170 60 $FUNDO2 $LINHA "PostgreSQL" 15 $TINTA -negrito
$null = Caixa $sl 730 160 170 54 $FUNDO2 $LINHA "Navegador do NOC" 14 $TINTA -negrito
$null = Caixa $sl 730 228 170 54 $FUNDO2 $LINHA "Telegram e e-mail" 14 $TINTA -negrito
$null = Seta $sl 248 215 182 215 $CINZA 2
$null = Texto $sl 182 192 66 16 "ping, SNMP" 10 $MUDO -alinha 2
$null = Seta $sl 392 215 448 215 $AZUL 2.5
$null = Texto $sl 392 190 56 16 "HTTPS" 11 $AZUL -negrito -alinha 2
$null = Seta $sl 555 267 555 328 $CINZA 2 -dupla
$null = Seta $sl 662 200 728 187 $CINZA 2 -dupla
$null = Seta $sl 662 230 728 255 $CINZA 2
$chips = @("Docker", "Caddy (HTTPS)", "GitHub: 541 testes", "Zabbix · ERP · LLDP", "GenieACS")
$x = 60
foreach ($t in $chips) {
  $w = 40 + 7.2 * $t.Length
  $null = Caixa $sl $x 430 $w 30 $BRANCO $LINHA $t 12 $MUDO -raio 0.5
  $x += $w + 12
}

# ---------------------------------------------------------------- 6. segurança e LGPD
$sl = NovoSlide "Desenvolvimento · segurança" "Seguro por padrão" ("DANIEL. Login com verificação em duas etapas, perfis de gestor, NOC e técnico, registro de auditoria de tudo, " +
  "e vários provedores na mesma instalação, cada um vendo só a própria rede. Pela LGPD, o sistema não guarda nome, CPF nem endereço do cliente: só um código. " +
  "Para testar tudo isso sem um provedor de verdade, montamos uma rede de laboratório. O João vai mostrar.")
$itens = @(@("2FA", "login em duas etapas"), @("Perfis", "gestor, NOC e técnico"), @("Auditoria", "tudo fica registrado"), @("LGPD", "sem nome, CPF ou endereço"))
for ($i = 0; $i -lt 4; $i++) {
  $x = 60 + $i * 215
  $null = Caixa $sl $x 180 190 140 $FUNDO2 $LINHA "" 14
  $null = Texto $sl ($x + 18) 205 160 40 ($itens[$i][0]) 28 $NAVY -fonte $FONTE_T
  $null = Texto $sl ($x + 18) 255 160 50 ($itens[$i][1]) 16 $MUDO
}

# ---------------------------------------------------------------- 7. laboratório de Altamira
$sl = NovoSlide "Desenvolvimento · laboratório" "Uma rede de provedor para testar" ("JOÃO. Montamos um provedor fictício inspirado em Altamira, no Pará. Os bairros dão realismo, mas equipamentos e clientes são inventados. " +
  "O núcleo usa roteadores MikroTik de verdade, com RouterOS e OSPF, como num provedor. O coletor do ProvNOC fica dentro dessa rede, na rede de gerência. " +
  "Atrás dos POPs ficam as OLTs, as caixas e os clientes.")
$y1 = 175; $y2 = 285
$null = Caixa $sl 40 230 120 50 $FUNDO2 $LINHA "Coletor" 14 $TINTA -negrito
$null = Caixa $sl 205 230 130 50 $NAVY $SEM "BORDA-01" 15 $BRANCO -negrito
$null = Caixa $sl 390 $y1 150 50 $NAVY $SEM "POP-CENTRO" 15 $BRANCO -negrito
$null = Caixa $sl 390 $y2 150 50 $NAVY $SEM "POP-BRASILIA" 15 $BRANCO -negrito
$null = Caixa $sl 590 $y1 130 50 $FUNDO2 $LINHA "OLT-CEN-01" 14 $TINTA
$null = Caixa $sl 590 $y2 130 50 $FUNDO2 $LINHA "OLT-BRA-01" 14 $TINTA
$null = Caixa $sl 770 $y1 150 50 $FUNDO2 $LINHA "4 caixas · 16 clientes" 13 $TINTA
$null = Caixa $sl 770 $y2 150 50 $FUNDO2 $LINHA "4 caixas · 16 clientes" 13 $TINTA
$null = Seta $sl 162 255 203 255 $CINZA 2
$null = Linha $sl 337 255 362 255 $CINZA 2; $null = Linha $sl 362 200 362 310 $CINZA 2
$null = Seta $sl 362 200 388 200 $CINZA 2; $null = Seta $sl 362 310 388 310 $CINZA 2
$null = Seta $sl 542 200 588 200 $CINZA 2; $null = Seta $sl 542 310 588 310 $CINZA 2
$null = Seta $sl 722 200 768 200 $CINZA 2; $null = Seta $sl 722 310 768 310 $CINZA 2
$null = Linha $sl 205 375 540 375 $AZUL 2
$null = Texto $sl 205 383 335 40 "MikroTik reais · RouterOS 7.16 · OSPF" 14 $AZUL -negrito -alinha 2
$null = Linha $sl 590 375 920 375 $CINZA 2
$null = Texto $sl 590 383 330 40 "simulados" 14 $MUDO -negrito -alinha 2
$null = Texto $sl 60 445 840 24 "Rede fictícia: nomes e clientes inventados, com aviso em todas as telas" 14 $MUDO

# ---------------------------------------------------------------- 8. resultados
$sl = NovoSlide "Desenvolvimento · evidências" "O que o piloto de laboratório mostrou" ("JOÃO. Rodamos 24 horas de operação simulada, com 85 falhas sorteadas, e o próprio laboratório conferiu cada chamado. " +
  "7.473 alertas brutos viraram 48 chamados; 48 de 48 causas certas; no máximo 3 ciclos até o chamado; nenhum falso alarme. " +
  "E o piloto achou um erro de verdade, corrigido e transformado em teste automático. " +
  "São números favoráveis porque a rede é simulada: mostram que a lógica funciona, não substituem um provedor real. Agora o Wilbert vai derrubar um roteador ao vivo.")
$nums = @(@("−99%", ("volume a tratar" + [char]13 + "7.473 alertas → 48 chamados")), @("48/48", ("causas raiz" + [char]13 + "corretas")), @("≤ 3", ("ciclos até" + [char]13 + "o chamado")), @("0", ("falsos" + [char]13 + "alarmes")))
for ($i = 0; $i -lt 4; $i++) {
  $x = 60 + $i * 215
  $null = Texto $sl $x 185 200 70 ($nums[$i][0]) 54 $NAVY -fonte $FONTE_T
  $null = Texto $sl $x 265 195 60 ($nums[$i][1]) 15 $MUDO
}
$null = Texto $sl 60 400 840 24 "24 horas simuladas · 85 falhas sorteadas · laboratório, não provedor real" 14 $MUDO

# ---------------------------------------------------------------- 9. demonstração
$sl = NovoSlide "Desenvolvimento · ao vivo" "Derrubando um roteador de verdade" ("WILBERT. (Trocar para o navegador.) Painel verde; topologia. Na WebFig da BORDA-01: Interfaces, ether2, Disable. " +
  "Enquanto espera: o sistema não abre chamado por um ping perdido, espera 3 ciclos. Chamado: causa POP-CENTRO, 15 clientes, OLT e caixas como consequência. " +
  "Religar a ether2: o chamado se resolve sozinho. Plano B: vídeo ProvNOC-Demonstracao-Altamira.mp4.")
$etapas = @(@("Desligar", "a porta no roteador de borda"), @("≈ 35 s", "3 ciclos de confirmação"), @("1 chamado", ("causa POP-CENTRO" + [char]13 + "15 clientes")), @("Religar", "resolve sozinho"))
for ($i = 0; $i -lt 4; $i++) {
  $x = 60 + $i * 215
  $fundo = $FUNDO2; $cor = $NAVY
  if ($i -eq 2) { $fundo = $VERM2; $cor = $VERM }
  if ($i -eq 3) { $fundo = $VERDE2; $cor = $VERDE }
  $null = Caixa $sl $x 190 180 130 $fundo $SEM "" 14
  $null = Texto $sl ($x + 16) 210 150 34 ($etapas[$i][0]) 22 $cor -fonte $FONTE_T
  $null = Texto $sl ($x + 16) 255 150 50 ($etapas[$i][1]) 14 $TINTA
  if ($i -lt 3) { $null = Seta $sl ($x + 184) 255 ($x + 211) 255 $AZUL 2.5 }
}
$null = Texto $sl 60 380 840 24 "Sem ninguém mexer no ProvNOC: a falha é feita no roteador" 16 $MUDO -alinha 2

# ---------------------------------------------------------------- 10. limites e próximos passos
$sl = NovoSlide "Fechamento · próximos passos" "Onde estamos e para onde vamos" ("RUBERTY. Os limites: tudo foi testado em laboratório. Os roteadores são reais, mas a rede, as OLTs e os clientes são simulados, " +
  "e o sistema ainda não rodou num provedor. Próximos passos: OLTs simuladas respondendo por SNMP, uma rede com cerca de 9.000 clientes para medir desempenho " +
  "e um piloto num provedor real, primeiro só observando.")
$null = Caixa $sl 60 170 400 180 $FUNDO2 $LINHA "" 14
$null = Texto $sl 84 190 360 30 "Hoje" 22 $NAVY -fonte $FONTE_T
$null = Texto $sl 84 235 360 100 ("Testado em laboratório" + [char]13 + "Roteadores reais" + [char]13 + "OLTs e clientes simulados") 18 $TINTA
$null = Caixa $sl 500 170 400 180 $NAVY $SEM "" 14
$null = Texto $sl 524 190 360 30 "Próximos passos" 22 $BRANCO -fonte $FONTE_T
$null = Texto $sl 524 235 360 100 ("OLTs simuladas com SNMP" + [char]13 + "Rede com 9.000 clientes" + [char]13 + "Piloto num provedor real") 18 $BRANCO

# ---------------------------------------------------------------- 11. mensagem central
$sl = NovoSlide "Fechamento" "" ("RUBERTY. Retomar a ideia central em uma frase. Obrigado. Abrir para perguntas (quem responde cada tipo de pergunta está no roteiro).")
$null = Texto $sl 60 150 840 150 ("Uma enxurrada de alertas vira" + [char]13 + "um único chamado, com a causa" + [char]13 + "e os clientes afetados.") 36 $NAVY -fonte $FONTE_T
$null = Linha $sl 60 330 330 330 $AZUL 2
$null = Texto $sl 60 350 840 40 "Obrigado. Perguntas?" 28 $AZUL -fonte $FONTE_T

$pres.SaveAs($SAIDA)
if (Test-Path $PREVIA) { Remove-Item "$PREVIA\*.png" -ErrorAction SilentlyContinue } else { New-Item -ItemType Directory $PREVIA | Out-Null }
for ($i = 1; $i -le $pres.Slides.Count; $i++) { $pres.Slides($i).Export((Join-Path $PREVIA ("slide{0:D2}.png" -f $i)), "PNG", 1600, 900) }
"$($pres.Slides.Count) slides: $SAIDA"
$pres.Close()
$app.Quit()
