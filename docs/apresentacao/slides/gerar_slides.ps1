# Gera os slides da apresentação de 26/11 pelo próprio PowerPoint (COM), com a cara do ProvNOC:
# barra lateral escura (o menu é a agenda da apresentação), trilha, cartões com borda fina e chips.
# Uso, na raiz do repositório:  powershell -ExecutionPolicy Bypass -File docs/apresentacao/slides/gerar_slides.ps1
# Saída: docs/apresentacao/slides/ProvNOC-Apresentacao.pptx e uma prévia PNG de cada slide em previa/ (fora do Git).
# Pouco texto na tela; a fala de cada slide fica nas anotações do apresentador (roteiro-26-11.md).
# Cuidados do PowerShell 5.1: conta dentro de lista vai entre parênteses; índice duplo como argumento também;
# propriedade decimal do COM recebe [single]; "sem borda" é $SEM, e não -1 escrito na chamada.
$ErrorActionPreference = "Stop"
$AQUI = Split-Path -Parent $MyInvocation.MyCommand.Path
$SAIDA = Join-Path $AQUI "ProvNOC-Apresentacao.pptx"
$PREVIA = Join-Path $AQUI "previa"

function Cor([string]$hex) { $v = [Convert]::ToInt32($hex.TrimStart("#"), 16); return (($v -shr 16) -band 255) + 256 * (($v -shr 8) -band 255) + 65536 * ($v -band 255) }
# tokens do backend/web/style.css (tema claro)
$BG = Cor "#f3f5f7"; $SUP = Cor "#ffffff"; $SUP2 = Cor "#f7f9fa"; $LINHA = Cor "#e2e7ed"; $LINHA2 = Cor "#cdd5df"
$TX = Cor "#0f1b2a"; $TX2 = Cor "#334155"; $MU = Cor "#5f6c7d"
$AC = Cor "#0b6fa4"; $ACSOFT = Cor "#e4f1f8"; $ACTX = Cor "#0a5f8c"
$OK = Cor "#16803c"; $OKSOFT = Cor "#e3f6e9"; $OKLINHA = Cor "#a6dfb8"
$WARN = Cor "#b45309"; $WARNSOFT = Cor "#fdf2dc"; $WARNLINHA = Cor "#f0c983"
$BAD = Cor "#c42b2b"; $BADSOFT = Cor "#fdeaea"; $BADLINHA = Cor "#f2b1b1"
$MUTESOFT = Cor "#eef1f5"
$SIDE = Cor "#0c1625"; $SIDE2 = Cor "#15233a"; $SIDETX = Cor "#d2dbe7"; $SIDEMU = Cor "#8796ab"
$BRANCO = Cor "#ffffff"
$SEM = -1
$FONTE = "Segoe UI"
$FONTE_T = "Segoe UI Semibold"
$X0 = 212; $XF = 928                      # área de conteúdo, à direita da barra lateral

$app = New-Object -ComObject PowerPoint.Application
$pres = $app.Presentations.Add(0)
$pres.PageSetup.SlideWidth = 960
$pres.PageSetup.SlideHeight = 540

function Texto($sl, $x, $y, $w, $h, $t, $tam, $cor, [switch]$negrito, [int]$alinha = 1, [string]$fonte = $FONTE, [int]$vert = 1) {
  $s = $sl.Shapes.AddTextbox(1, $x, $y, $w, $h)
  $tf = $s.TextFrame
  $tf.WordWrap = -1; $tf.AutoSize = 0
  $tf.MarginLeft = 0; $tf.MarginRight = 0; $tf.MarginTop = 0; $tf.MarginBottom = 0
  $tf.VerticalAnchor = $vert
  $r = $tf.TextRange
  $r.Text = $t
  $r.Font.Name = $fonte; $r.Font.Size = [single]$tam; $r.Font.Color.RGB = $cor; $r.Font.Bold = [int][bool]$negrito
  $r.ParagraphFormat.Alignment = $alinha
  return $s
}

function Caixa($sl, $x, $y, $w, $h, $fundo, $borda, $t = "", $tam = 14, $cor = $TX, [switch]$negrito, [int]$forma = 5, [double]$raio = 0.06, [double]$peso = 1) {
  $s = $sl.Shapes.AddShape($forma, $x, $y, $w, $h)
  if ($forma -eq 5) { $s.Adjustments.Item(1) = [single]$raio }
  $s.Fill.ForeColor.RGB = $fundo
  if ($borda -eq $SEM) { $s.Line.Visible = 0 } else { $s.Line.ForeColor.RGB = $borda; $s.Line.Weight = [single]$peso }
  $s.Shadow.Visible = 0
  $tf = $s.TextFrame
  $tf.WordWrap = -1
  $tf.MarginLeft = 6; $tf.MarginRight = 6; $tf.MarginTop = 2; $tf.MarginBottom = 2
  $tf.VerticalAnchor = 3
  $r = $tf.TextRange
  $r.Text = $t
  $r.Font.Name = $FONTE; $r.Font.Size = [single]$tam; $r.Font.Color.RGB = $cor; $r.Font.Bold = [int][bool]$negrito
  $r.ParagraphFormat.Alignment = 2
  return $s
}

function Linha($sl, $x1, $y1, $x2, $y2, $cor = $LINHA2, [double]$peso = 1.5, [switch]$seta, [switch]$dupla) {
  $l = $sl.Shapes.AddLine($x1, $y1, $x2, $y2)
  $l.Line.ForeColor.RGB = $cor
  $l.Line.Weight = [single]$peso
  if ($seta -or $dupla) { $l.Line.EndArrowheadStyle = 2 }
  if ($dupla) { $l.Line.BeginArrowheadStyle = 2 }
  return $l
}

function Ponto($sl, $x, $y, $cor, $d = 7) { $p = $sl.Shapes.AddShape(9, $x, $y, $d, $d); $p.Fill.ForeColor.RGB = $cor; $p.Line.Visible = 0; return $p }

# chip como os da interface: fundo suave, texto da cor do estado e um ponto
function Chip($sl, $x, $y, $t, $tipo = "mute", $tam = 10) {
  $mapa = @{ "bad" = @($BADSOFT, $BAD); "ok" = @($OKSOFT, $OK); "warn" = @($WARNSOFT, $WARN); "info" = @($ACSOFT, $ACTX); "mute" = @($MUTESOFT, $MU) }
  $c = $mapa[$tipo]
  $w = 22 + 5.6 * $t.Length * ($tam / 10)
  $null = Caixa $sl $x $y $w ($tam + 8) ($c[0]) $SEM "" 10 -raio 0.18
  $null = Ponto $sl ($x + 6) ($y + ($tam + 8) / 2 - 2.5) ($c[1]) 5
  $null = Texto $sl ($x + 15) ($y + 3) ($w - 17) ($tam + 4) $t $tam ($c[1]) -negrito
  return $w
}

# cartão da interface: branco, borda fina, cantos de 8 px, título opcional
function Cartao($sl, $x, $y, $w, $h, $titulo = "") {
  $c = Caixa $sl $x $y $w $h $SUP $LINHA "" 12 -raio ([math]::Min(0.5, 8 / [math]::Min($w, $h)))
  if ($titulo) { $null = Texto $sl ($x + 16) ($y + 14) ($w - 32) 18 $titulo 12.5 $TX -negrito }
  return $c
}

# barra lateral: marca + menu, que aqui é a agenda da apresentação (a parte atual fica acesa)
$MENU = @(
  @("ABERTURA", ""), @("", "O problema"), @("", "A pergunta"),
  @("DESENVOLVIMENTO", ""), @("", "Fluxo do sistema"), @("", "Ferramentas"), @("", "Segurança"), @("", "Na prática"), @("", "Resultados"),
  @("FECHAMENTO", ""), @("", "Conclusão"))
function Marca($sl, $x, $y, $tam = 28) {
  $null = Caixa $sl $x $y $tam $tam $AC $SEM "" 10 -raio 0.22
  $u = $tam / 28
  $null = Linha $sl ($x + 14 * $u) ($y + 10 * $u) ($x + 9 * $u) ($y + 19 * $u) $BRANCO (1.2 * $u)
  $null = Linha $sl ($x + 14 * $u) ($y + 10 * $u) ($x + 19 * $u) ($y + 19 * $u) $BRANCO (1.2 * $u)
  $null = Caixa $sl ($x + 11 * $u) ($y + 6 * $u) (6 * $u) (6 * $u) $BRANCO $SEM "" 8 -raio 0.2
  $null = Caixa $sl ($x + 6 * $u) ($y + 17 * $u) (6 * $u) (6 * $u) $BRANCO $SEM "" 8 -raio 0.2
  $null = Caixa $sl ($x + 16 * $u) ($y + 17 * $u) (6 * $u) (6 * $u) $BRANCO $SEM "" 8 -raio 0.2
}
function Lateral($sl, $ativo) {
  $s = $sl.Shapes.AddShape(1, 0, 0, 180, 540); $s.Fill.ForeColor.RGB = $SIDE; $s.Line.Visible = 0
  Marca $sl 18 22
  $null = Texto $sl 56 22 120 18 "ProvNOC" 14 $BRANCO -negrito -fonte $FONTE_T
  $null = Texto $sl 56 40 120 14 "Apresentação · 26/11" 8.5 $SIDEMU
  $y = 82
  foreach ($m in $MENU) {
    if ($m[0]) {
      $y += 8
      $null = Texto $sl 22 $y 150 12 ($m[0]) 7.5 $SIDEMU -negrito
      $y += 16
    } else {
      if ($m[1] -eq $ativo) {
        $null = Caixa $sl 12 ($y - 5) 156 23 $SIDE2 $SEM "" 10 -raio 0.15
        $null = Caixa $sl 12 ($y - 1) 3 15 $AC $SEM "" 10 -forma 1
        $null = Texto $sl 26 $y 140 14 ($m[1]) 10.5 $BRANCO -negrito
      } else {
        $null = Texto $sl 26 $y 140 14 ($m[1]) 10.5 $SIDETX
      }
      $y += 24
    }
  }
  $null = Linha $sl 16 470 164 470 $SIDE2 1
  $av = $sl.Shapes.AddShape(9, 18, 484, 26, 26); $av.Fill.ForeColor.RGB = $SIDE2; $av.Line.Visible = 0
  $av.TextFrame.TextRange.Text = "PN"; $av.TextFrame.TextRange.Font.Size = 8; $av.TextFrame.TextRange.Font.Bold = 1
  $av.TextFrame.TextRange.Font.Color.RGB = $SIDETX; $av.TextFrame.MarginLeft = 0; $av.TextFrame.MarginRight = 0
  $null = Texto $sl 52 484 120 14 "Equipe ProvNOC" 9.5 $BRANCO -negrito
  $null = Texto $sl 52 498 120 14 "Faculdade Serra Dourada" 8 $SIDEMU
}

$script:n = 0
function NovoSlide($trilha, $titulo, $ativo, $notas) {
  $script:n++
  $sl = $pres.Slides.Add($script:n, 12)
  $sl.FollowMasterBackground = 0
  $sl.Background.Fill.ForeColor.RGB = $BG
  if ($ativo) {
    Lateral $sl $ativo
    $null = Texto $sl $X0 24 600 14 $trilha 10 $MU
    $null = Texto $sl $X0 40 ($XF - $X0) 40 $titulo 25 $TX -fonte $FONTE_T
    $null = Ponto $sl $X0 512 $OK 6
    $null = Texto $sl ($X0 + 11) 508 400 14 "ProvNOC · rede de laboratório no ar" 8.5 $MU
    $null = Texto $sl ($XF - 60) 508 60 14 ("" + $script:n) 8.5 $MU -alinha 3
  }
  $sl.NotesPage.Shapes.Placeholders(2).TextFrame.TextRange.Text = $notas
  return $sl
}

# árvore da rede dentro de um cartão: modo "tudo" (ramo inteiro vermelho) ou "causa" (só a causa)
function Arvore($sl, $x0, $y0, $modo) {
  $w = 78; $h = 28
  $pos = @{ "BORDA" = @(($x0 + 137), $y0); "POP-A" = @(($x0 + 42), ($y0 + 84)); "POP-B" = @(($x0 + 232), ($y0 + 84)) }
  $folhas = @(@("OLT 1", ($x0 - 5), "POP-A"), @("OLT 2", ($x0 + 89), "POP-A"), @("OLT 3", ($x0 + 185), "POP-B"), @("OLT 4", ($x0 + 279), "POP-B"))
  $yf = $y0 + 168
  $b = $pos["BORDA"]
  foreach ($k in @("POP-A", "POP-B")) { $p = $pos[$k]; $null = Linha $sl ($b[0] + $w / 2) ($b[1] + $h) ($p[0] + $w / 2) ($p[1]) $LINHA2 1.5 }
  foreach ($f in $folhas) { $p = $pos[$f[2]]; $null = Linha $sl ($p[0] + $w / 2) ($p[1] + $h) ($f[1] + $w / 2) $yf $LINHA2 1.5 }
  $cores = @{}
  $verde = @($OKSOFT, $OKLINHA, $OK); $verm = @($BADSOFT, $BADLINHA, $BAD); $cinza = @($MUTESOFT, $LINHA2, $MU); $causa = @($BAD, $BAD, $BRANCO)
  foreach ($k in @("BORDA", "POP-B", "OLT 3", "OLT 4")) { $cores[$k] = $verde }
  if ($modo -eq "tudo") { foreach ($k in @("POP-A", "OLT 1", "OLT 2")) { $cores[$k] = $verm } }
  else { $cores["POP-A"] = $causa; $cores["OLT 1"] = $cinza; $cores["OLT 2"] = $cinza }
  foreach ($k in @("BORDA", "POP-A", "POP-B")) { $c = $cores[$k]; $p = $pos[$k]; $null = Caixa $sl ($p[0]) ($p[1]) $w $h ($c[0]) ($c[1]) $k 10.5 ($c[2]) -negrito -raio 0.18 }
  foreach ($f in $folhas) { $c = $cores[$f[0]]; $null = Caixa $sl ($f[1]) $yf $w $h ($c[0]) ($c[1]) ($f[0]) 10.5 ($c[2]) -negrito -raio 0.18 }
  return @{ "popA" = $pos["POP-A"]; "w" = $w; "h" = $h; "yf" = $yf }
}

# ------------------------------------------------------------ 1. capa (como a tela de entrada do sistema)
$sl = NovoSlide "" "" "" "RUBERTY: Boa noite. Somos o grupo do ProvNOC. Eu sou o Ruberty, e comigo apresentam o Daniel, o João e o Wilbert."
$s = $sl.Shapes.AddShape(1, 0, 0, 440, 540); $s.Fill.ForeColor.RGB = $SIDE; $s.Line.Visible = 0
Marca $sl 48 64 40
$null = Texto $sl 100 68 300 34 "ProvNOC" 26 $BRANCO -fonte $FONTE_T
$null = Texto $sl 48 150 350 90 ("Da falha ao chamado" + [char]13 + "em um único fluxo") 28 $BRANCO -fonte $FONTE_T
$itens = @("Causa raiz pela topologia", "Impacto em clientes", "Coleta por ping e SNMP")
for ($i = 0; $i -lt 3; $i++) {
  $y = 270 + $i * 34
  $null = Caixa $sl 48 $y 20 20 $SIDE2 $SEM ([string][char]0x2713) 10 $AC -negrito -raio 0.25
  $null = Texto $sl 80 ($y + 2) 300 18 ($itens[$i]) 13 $SIDETX
}
$null = Texto $sl 48 480 350 16 "Monitoramento de rede e chamados para provedores de internet" 9.5 $SIDEMU
$null = Cartao $sl 500 96 400 340
$null = Texto $sl 528 120 340 14 "EQUIPE" 8.5 $MU -negrito
$nomes = @("Wilbert Barradas", "Ruberty Carlos", "Daniel Mendes", "Ana Keliny", "João Freire", "Luiz Matheus")
for ($i = 0; $i -lt 6; $i++) {
  $cx = 528 + 175 * ($i % 2); $cy = 144 + 30 * [math]::Floor($i / 2)
  $null = Texto $sl $cx $cy 170 18 ($nomes[$i]) 13 $TX
}
$null = Linha $sl 528 248 872 248 $LINHA 1
$null = Texto $sl 528 266 340 14 "DISCIPLINA" 8.5 $MU -negrito
$null = Texto $sl 528 284 344 36 "Experiência aplicada em infraestrutura e segurança" 13 $TX
$null = Texto $sl 528 330 340 14 "PROFESSOR" 8.5 $MU -negrito
$null = Texto $sl 528 348 340 18 "Rafael De Souza Alfaia" 13 $TX
$null = Texto $sl 528 392 340 16 "Faculdade Serra Dourada · 26 de novembro de 2026" 10 $MU

# ------------------------------------------------------------ 2. o problema
$sl = NovoSlide "Abertura  /  Contexto e problema" "Uma queda vira dezenas de alertas" "O problema" ("RUBERTY: Imaginem que vocês são donos de um provedor de internet, com milhares de clientes. A rede é uma árvore: " +
  "um roteador central, os POPs nos bairros, as OLTs que distribuem a fibra e as caixas que chegam em cada casa. " +
  "Às oito da noite, o POP do Centro cai. Tudo o que depende dele para junto, e o monitoramento dispara um alerta para cada equipamento: dezenas ao mesmo tempo. " +
  "A equipe perde tempo descobrindo qual é a causa. Enquanto isso, os clientes ligam, o técnico pode ir ao lugar errado e o cliente insatisfeito pensa em cancelar.")
$null = Cartao $sl $X0 100 430 300 "Rede do provedor"
$null = Arvore $sl ($X0 + 38) 150 "tudo"
$null = Cartao $sl ($X0 + 446) 100 270 300 "O que isso custa"
$custos = @("Dezenas de alertas ao mesmo tempo", "Clientes ligando para o suporte", "Técnico procurando a causa", "Risco de cancelamento")
for ($i = 0; $i -lt 4; $i++) {
  $y = 146 + $i * 58
  $null = Ponto $sl ($X0 + 464) ($y + 6) $BAD 7
  $null = Texto $sl ($X0 + 480) $y 220 40 ($custos[$i]) 13 $TX
  if ($i -lt 3) { $null = Linha $sl ($X0 + 462) ($y + 40) ($XF - 16) ($y + 40) $LINHA 1 }
}
$null = Chip $sl $X0 418 "3 alertas para 1 falha neste desenho; numa rede real, dezenas" "bad" 10

# ------------------------------------------------------------ 3. a pergunta
$sl = NovoSlide "Abertura  /  Objetivo" "Qual equipamento falhou, e quem foi afetado?" "A pergunta" ("RUBERTY: A pergunta é simples: qual equipamento falhou, e quem foi afetado? " +
  "O ProvNOC responde usando o desenho da rede. Se um equipamento caiu e o de cima também, é só consequência. " +
  "Em vez de dezenas de alertas, a equipe recebe um único chamado: a causa, os clientes afetados e a prioridade. O Daniel vai mostrar como isso funciona.")
$null = Cartao $sl $X0 100 430 300 "Topologia"
$a = Arvore $sl ($X0 + 38) 150 "causa"
$null = Texto $sl ($X0 + 22) ($a.yf + 34) 190 14 "consequência, sem chamado próprio" 9.5 $MU -alinha 2
# um chamado como a tela de incidente mostra
$cx = $X0 + 446
$null = Cartao $sl $cx 100 270 300
$null = Texto $sl ($cx + 16) 114 240 12 "Incidentes  /" 9 $MU
$null = Texto $sl ($cx + 16) 128 240 22 "INC-0012 · POP-A" 16 $TX -fonte $FONTE_T
$w1 = Chip $sl ($cx + 16) 158 "Aberto" "bad" 10
$null = Chip $sl ($cx + 22 + $w1) 158 "Crítica" "warn" 10
$linhas = @(@("Causa raiz", "POP-A"), @("Pai", "BORDA (no ar)"), @("Clientes", "afetados, contados"), @("Suprimidos", "OLT 1, OLT 2"))
for ($i = 0; $i -lt 4; $i++) {
  $y = 196 + $i * 44
  $null = Texto $sl ($cx + 16) $y 90 16 ($linhas[$i][0]) 11 $MU
  $null = Texto $sl ($cx + 110) $y 145 16 ($linhas[$i][1]) 11.5 $TX -negrito
  if ($i -lt 3) { $null = Linha $sl ($cx + 16) ($y + 28) ($cx + 254) ($y + 28) $LINHA 1 }
}
$null = Texto $sl $X0 418 600 16 "Um único chamado, com a causa, o impacto e a prioridade." 13 $TX2

# ------------------------------------------------------------ 4. fluxo do sistema
$sl = NovoSlide "Desenvolvimento  /  Ideia 1" "Como o sistema funciona, ponta a ponta" "Fluxo do sistema" ("DANIEL: O ProvNOC funciona em seis passos, que se repetem a cada minuto. " +
  "1, rede cadastrada: quem depende de quem, por planilha, Zabbix, sistema de gestão ou pelos próprios roteadores. " +
  "2, coleta: ping e SNMP, o protocolo de leitura dos equipamentos. " +
  "3, correlação, o coração do sistema: separa a causa das consequências e só confirma a queda depois de três ciclos sem resposta. " +
  "4, chamado: um só, com prioridade pelo número de clientes. 5, aviso no Telegram ou por e-mail. 6, resolução: quando a rede volta, o chamado se fecha sozinho.")
$passos = @(@("Rede cadastrada", "quem depende de quem"), @("Coleta", "ping e SNMP"), @("Correlação", "causa ou consequência"), @("Chamado", "prioridade pelo impacto"), @("Aviso", "Telegram e e-mail"), @("Resolução", "fecha sozinho"))
$larg = 108; $gap = 13.6
for ($i = 0; $i -lt 6; $i++) {
  $x = $X0 + $i * ($larg + $gap)
  $null = Cartao $sl $x 112 $larg 150
  $null = Caixa $sl ($x + 12) 126 24 24 $ACSOFT $SEM ("" + ($i + 1)) 11 $ACTX -negrito -raio 0.25
  $null = Texto $sl ($x + 12) 166 ($larg - 20) 36 ($passos[$i][0]) 12.5 $TX -negrito
  $null = Texto $sl ($x + 12) 206 ($larg - 20) 40 ($passos[$i][1]) 10.5 $MU
  if ($i -lt 5) { $null = Linha $sl ($x + $larg + 1) 187 ($x + $larg + $gap - 1) 187 $AC 1.5 -seta }
}
$null = Cartao $sl $X0 282 ($XF - $X0) 76
$ciclo = @(@("a cada", "1 minuto"), @("confirma a queda em", "3 ciclos"), @("fecha depois de", "2 ciclos bons"))
for ($i = 0; $i -lt 3; $i++) {
  $x = $X0 + 20 + $i * 236
  $null = Texto $sl $x 296 220 14 ($ciclo[$i][0]) 10.5 $MU
  $null = Texto $sl $x 312 220 28 ($ciclo[$i][1]) 19 $TX -fonte $FONTE_T
  if ($i -gt 0) { $null = Linha $sl ($x - 18) 296 ($x - 18) 342 $LINHA 1 }
}

# ------------------------------------------------------------ 5. ferramentas
$sl = NovoSlide "Desenvolvimento  /  Ideia 2" "As ferramentas e como se conectam" "Ferramentas" ("DANIEL: Por dentro, seguindo o caminho de uma medição. O coletor, em Python, roda dentro da rede do provedor, " +
  "faz ping e SNMP e manda o resultado por HTTPS, só com conexões de saída. A API, em FastAPI, grava no PostgreSQL, faz a correlação, abre o chamado e avisa por Telegram ou e-mail. " +
  "A equipe acompanha pelo navegador. Em volta: Zabbix, ERP e LLDP trazem o desenho da rede; o GenieACS lê o roteador do cliente; tudo em Docker, HTTPS pelo Caddy e 541 testes automáticos no GitHub. " +
  "Todas as ferramentas são livres: o provedor não paga licença, só o servidor.")
$null = Cartao $sl $X0 100 ($XF - $X0) 280 "Caminho de uma medição"
$null = Caixa $sl ($X0 + 18) 170 118 74 $SUP2 $LINHA ("Rede do provedor" + [char]13 + "roteadores e OLTs") 10.5 $TX2 -raio 0.1
$null = Caixa $sl ($X0 + 186) 170 112 74 $SUP2 $LINHA ("Coletor" + [char]13 + "Python") 12 $TX -negrito -raio 0.1
$null = Caixa $sl ($X0 + 356) 160 160 94 $SIDE $SEM ("API ProvNOC" + [char]13 + "Python + FastAPI") 13.5 $BRANCO -negrito -raio 0.1
$null = Caixa $sl ($X0 + 376) 300 120 54 $SUP2 $LINHA "PostgreSQL" 12 $TX -negrito -raio 0.12
$null = Caixa $sl ($X0 + 566) 150 132 52 $SUP2 $LINHA "Navegador do NOC" 11.5 $TX -negrito -raio 0.12
$null = Caixa $sl ($X0 + 566) 214 132 52 $SUP2 $LINHA "Telegram e e-mail" 11.5 $TX -negrito -raio 0.12
$null = Linha $sl ($X0 + 184) 207 ($X0 + 138) 207 $LINHA2 1.75 -seta
$null = Texto $sl ($X0 + 136) 186 50 12 "ping, SNMP" 8.5 $MU -alinha 2
$null = Linha $sl ($X0 + 300) 207 ($X0 + 354) 207 $AC 2.25 -seta
$null = Texto $sl ($X0 + 300) 186 54 12 "HTTPS" 9 $ACTX -negrito -alinha 2
$null = Linha $sl ($X0 + 436) 256 ($X0 + 436) 298 $LINHA2 1.75 -dupla
$null = Linha $sl ($X0 + 518) 190 ($X0 + 564) 176 $LINHA2 1.75 -dupla
$null = Linha $sl ($X0 + 518) 224 ($X0 + 564) 240 $LINHA2 1.75 -seta
$apoio = @(@("Docker", "info"), @("Caddy: HTTPS", "info"), @("GitHub: 541 testes", "ok"), @("Zabbix · ERP · LLDP", "mute"), @("GenieACS", "mute"))
$x = $X0
foreach ($c in $apoio) { $x += (Chip $sl $x 396 ($c[0]) ($c[1]) 10) + 8 }
$null = Texto $sl $X0 428 600 16 "Tudo com ferramentas livres: sem custo de licença." 13 $TX2

# ------------------------------------------------------------ 6. segurança e LGPD
$sl = NovoSlide "Desenvolvimento  /  Ideia 2" "Segurança desde o começo" "Segurança" ("DANIEL: Por ser um sistema de operação, a segurança veio desde o começo: verificação em duas etapas no login, " +
  "perfis de gestor, NOC e técnico, auditoria de tudo, e vários provedores na mesma instalação, cada um vendo só a própria rede. " +
  "Sobre a LGPD: o sistema não guarda nome, CPF nem endereço do cliente, só um código. Para provar que funciona, montamos uma rede de provedor. O João vai mostrar.")
$seg = @(@("2FA", "login em duas etapas", "ok"), @("Perfis", "gestor, NOC e técnico", "info"), @("Auditoria", "tudo fica registrado", "info"), @("LGPD", "sem nome, CPF ou endereço", "ok"))
$larg = 168; $gap = 14.6
for ($i = 0; $i -lt 4; $i++) {
  $x = $X0 + $i * ($larg + $gap)
  $null = Cartao $sl $x 112 $larg 150
  $null = Chip $sl ($x + 16) 128 "ativo" ($seg[$i][2]) 9
  $null = Texto $sl ($x + 16) 160 ($larg - 30) 34 ($seg[$i][0]) 22 $TX -fonte $FONTE_T
  $null = Texto $sl ($x + 16) 204 ($larg - 30) 40 ($seg[$i][1]) 11.5 $MU
}
$null = Texto $sl $X0 290 700 16 "Vários provedores na mesma instalação, cada um vendo só a própria rede." 13 $TX2

# ------------------------------------------------------------ 7. na prática: a rede de laboratório
$sl = NovoSlide "Desenvolvimento  /  Ideia 3: exemplo" "Uma rede de provedor para testar" "Na prática" ("JOÃO: Para testar sem um provedor de verdade, montamos um provedor fictício inspirado em Altamira, no Pará. " +
  "Os bairros dão realismo, mas equipamentos e clientes são inventados, e o sistema avisa isso em todas as telas. " +
  "O centro da rede usa roteadores MikroTik de verdade, conversando entre si como num provedor real. O coletor do ProvNOC fica dentro dessa rede. " +
  "Atrás dos POPs ficam as OLTs, as caixas e os clientes, simulados.")
$null = Caixa $sl $X0 96 ($XF - $X0) 28 $WARNSOFT $WARNLINHA "" 10 -raio 0.15
$null = Texto $sl ($X0 + 14) 103 690 16 "Rede fictícia de laboratório. Equipamentos e clientes deste provedor são inventados para demonstração." 10.5 $WARN
$null = Cartao $sl $X0 136 ($XF - $X0) 250 "Topologia: rede de Altamira"
$y1 = 178; $y2 = 262; $ym = 220
$null = Caixa $sl ($X0 + 16) ($ym - 22) 82 44 $SUP2 $LINHA "Coletor" 11 $TX -negrito -raio 0.12
$null = Caixa $sl ($X0 + 132) ($ym - 22) 104 44 $SIDE $SEM "BORDA-01" 11.5 $BRANCO -negrito -raio 0.12
$null = Caixa $sl ($X0 + 278) ($y1 - 4) 124 44 $SIDE $SEM "POP-CENTRO" 11.5 $BRANCO -negrito -raio 0.12
$null = Caixa $sl ($X0 + 278) ($y2 - 4) 124 44 $SIDE $SEM "POP-BRASILIA" 11.5 $BRANCO -negrito -raio 0.12
$null = Caixa $sl ($X0 + 440) ($y1 - 4) 104 44 $SUP2 $LINHA "OLT-CEN-01" 11 $TX2 -raio 0.12
$null = Caixa $sl ($X0 + 440) ($y2 - 4) 104 44 $SUP2 $LINHA "OLT-BRA-01" 11 $TX2 -raio 0.12
$null = Caixa $sl ($X0 + 580) ($y1 - 4) 120 44 $SUP2 $LINHA ("4 caixas" + [char]13 + "16 clientes") 10.5 $TX2 -raio 0.12
$null = Caixa $sl ($X0 + 580) ($y2 - 4) 120 44 $SUP2 $LINHA ("4 caixas" + [char]13 + "16 clientes") 10.5 $TX2 -raio 0.12
$null = Linha $sl ($X0 + 100) $ym ($X0 + 130) $ym $LINHA2 1.5 -seta
$null = Linha $sl ($X0 + 238) $ym ($X0 + 256) $ym $LINHA2 1.5
$null = Linha $sl ($X0 + 256) ($y1 + 18) ($X0 + 256) ($y2 + 18) $LINHA2 1.5
$null = Linha $sl ($X0 + 256) ($y1 + 18) ($X0 + 276) ($y1 + 18) $LINHA2 1.5 -seta
$null = Linha $sl ($X0 + 256) ($y2 + 18) ($X0 + 276) ($y2 + 18) $LINHA2 1.5 -seta
foreach ($yy in @($y1, $y2)) {
  $null = Linha $sl ($X0 + 404) ($yy + 18) ($X0 + 438) ($yy + 18) $LINHA2 1.5 -seta
  $null = Linha $sl ($X0 + 546) ($yy + 18) ($X0 + 578) ($yy + 18) $LINHA2 1.5 -seta
}
$null = Linha $sl ($X0 + 132) 330 ($X0 + 402) 330 $AC 2
$null = Texto $sl ($X0 + 132) 338 270 14 "MikroTik de verdade · RouterOS 7.16 · OSPF" 10 $ACTX -negrito -alinha 2
$null = Linha $sl ($X0 + 440) 330 ($X0 + 700) 330 $LINHA2 2
$null = Texto $sl ($X0 + 440) 338 260 14 "simulados" 10 $MU -negrito -alinha 2
$null = Texto $sl $X0 404 700 16 "O coletor fica dentro da rede, como num provedor de verdade." 13 $TX2

# ------------------------------------------------------------ 8. resultados (faixa de indicadores, como no painel)
$sl = NovoSlide "Desenvolvimento  /  Ideia 3: evidências" "O que os testes mostraram" "Resultados" ("JOÃO: Rodamos um piloto de laboratório: 24 horas simuladas, 85 falhas sorteadas, uma de cada vez, e conferimos cada chamado. " +
  "7.473 alertas viraram 48 chamados, 99% a menos para a equipe tratar. 48 de 48 causas certas. No máximo três ciclos até o chamado e zero falsos alarmes. " +
  "Com os roteadores reais, a queda virou chamado em 36 segundos. São números de laboratório: provam a lógica, não substituem um provedor real. " +
  "Agora vamos ver isso acontecer ao vivo. (Trocar para o navegador.)")
function Faixa($sl, $y, $titulo, $kpis) {
  $null = Cartao $sl $X0 $y ($XF - $X0) 118 $titulo
  $col = ($XF - $X0) / $kpis.Count
  for ($i = 0; $i -lt $kpis.Count; $i++) {
    $k = $kpis[$i]
    $x = $X0 + 18 + $i * $col
    $null = Texto $sl $x ($y + 40) ($col - 24) 14 ($k[0]) 10 $MU
    $null = Texto $sl $x ($y + 56) ($col - 24) 36 ($k[1]) 26 ($k[3]) -fonte $FONTE_T
    $null = Texto $sl $x ($y + 92) ($col - 24) 14 ($k[2]) 9.5 $MU
    if ($i -gt 0) { $null = Linha $sl ($x - 14) ($y + 42) ($x - 14) ($y + 104) $LINHA 1 }
  }
}
Faixa $sl 100 "Piloto de laboratório: 24 h simuladas, 85 falhas sorteadas" @(
  @("Volume a tratar", ([string][char]0x2212 + "99%"), ("7.473 alertas " + [char]0x2192 + " 48 chamados"), $TX), @("Causa raiz certa", "48 de 48", "conferido chamado a chamado", $OK),
  @("Até o chamado", ([string][char]0x2264 + " 3 ciclos"), "3 minutos com ciclo de 1 min", $TX), @("Falsos alarmes", "0", "com perda de pacote e manutenção", $OK))
Faixa $sl 234 "Com roteadores MikroTik de verdade" @(
  @("Da queda ao chamado", "36 s", "ciclos de 15 s no laboratório", $TX), @("Da volta ao fechamento", "38 s", "sem ninguém mexer no sistema", $TX),
  @("Clientes no chamado", "15", "contados pela topologia", $TX))
$null = Chip $sl $X0 372 "A seguir: ao vivo, num roteador de verdade" "info" 10.5

# ------------------------------------------------------------ 9. conclusão e próximo passo
$sl = NovoSlide "Fechamento  /  Conclusão e próximo passo" "O que o provedor ganha" "Conclusão" ("RUBERTY: O que o provedor ganha: a equipe recebe a causa pronta no chamado, sem procurar, sabe na hora quantos clientes foram afetados, " +
  "recebe o aviso no celular e não paga licença por nada disso. Sendo honestos, hoje tudo foi testado em laboratório: os roteadores são reais, " +
  "mas a rede e os clientes são simulados. O próximo passo é um piloto num provedor de verdade, primeiro só observando, junto com o que ele já usa.")
$null = Cartao $sl $X0 100 400 270 "Ganhos"
$ganhos = @("A causa pronta no chamado, sem procurar", "Os clientes afetados, contados na hora", "O aviso no celular da equipe", "Sem custo de licença")
for ($i = 0; $i -lt 4; $i++) {
  $y = 144 + $i * 54
  $null = Caixa $sl ($X0 + 16) $y 20 20 $OKSOFT $SEM ([string][char]0x2713) 10 $OK -negrito -raio 0.25
  $null = Texto $sl ($X0 + 46) ($y + 1) 330 36 ($ganhos[$i]) 13 $TX
}
$px = $X0 + 416
$null = Caixa $sl $px 100 ($XF - $px) 270 $SIDE $SEM "" 10 -raio 0.03
$null = Texto $sl ($px + 20) 116 260 14 "PRÓXIMO PASSO" 8.5 $SIDEMU -negrito
$null = Texto $sl ($px + 20) 136 260 64 ("Piloto num" + [char]13 + "provedor real") 22 $BRANCO -fonte $FONTE_T
$null = Texto $sl ($px + 20) 206 260 36 "em modo observação, junto com o que o provedor já usa" 11.5 $SIDETX
$null = Linha $sl ($px + 20) 262 ($XF - 20) 262 $SIDE2 1
$null = Texto $sl ($px + 20) 276 260 14 "DEPOIS" 8.5 $SIDEMU -negrito
$null = Texto $sl ($px + 20) 294 260 50 ("OLTs lidas por SNMP" + [char]13 + "Rede com 9.000 clientes") 12 $SIDETX
$null = Chip $sl $X0 388 "Hoje: testado em laboratório, com roteadores reais" "warn" 10.5

# ------------------------------------------------------------ 10. a ideia central
$sl = NovoSlide "Fechamento" "Se ficar uma coisa só" "Conclusão" ("RUBERTY: Então, se ficar uma coisa só: o ProvNOC transforma uma enxurrada de alertas em um único chamado, " +
  "com a causa e os clientes afetados. Obrigado. Estamos abertos a perguntas.")
$null = Cartao $sl $X0 104 ($XF - $X0) 220
$null = Caixa $sl $X0 104 5 220 $AC $SEM "" 10 -forma 1
$null = Texto $sl ($X0 + 36) 140 640 140 ("Uma enxurrada de alertas vira" + [char]13 + "um único chamado, com a causa" + [char]13 + "e os clientes afetados.") 28 $TX -fonte $FONTE_T
$null = Texto $sl $X0 352 600 34 "Obrigado. Perguntas?" 24 $AC -fonte $FONTE_T
$null = Texto $sl $X0 400 700 16 "Wilbert Barradas · Ruberty Carlos · Daniel Mendes · Ana Keliny · João Freire · Luiz Matheus" 10.5 $MU

$pres.SaveAs($SAIDA)
if (Test-Path $PREVIA) { Remove-Item "$PREVIA\*.png" -ErrorAction SilentlyContinue } else { New-Item -ItemType Directory $PREVIA | Out-Null }
for ($i = 1; $i -le $pres.Slides.Count; $i++) { $pres.Slides($i).Export((Join-Path $PREVIA ("slide{0:D2}.png" -f $i)), "PNG", 1600, 900) }
"$($pres.Slides.Count) slides: $SAIDA"
$pres.Close()
$app.Quit()
