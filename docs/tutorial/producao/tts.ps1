# Uso: tts.ps1 -Lista arquivo.json -Pasta saida -Voz Daniel|Maria
# arquivo.json: [{"id": "c01_01", "texto": "..."}]  -> saida/<id>.wav (vozes OneCore, WinRT)
param([string]$Lista, [string]$Pasta, [string]$Voz = "Daniel", [double]$Velocidade = 1.0)
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.DataReader, Windows.Storage.Streams, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | ? { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Esperar($op, [type]$tipo) { $t = $asTask.MakeGenericMethod($tipo).Invoke($null, @($op)); $t.Wait(-1) | Out-Null; $t.Result }
$s = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
$v = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | ? { $_.Language -eq "pt-BR" -and $_.DisplayName -like "*$Voz*" } | Select-Object -First 1
if (-not $v) { throw "voz $Voz nao encontrada" }
$s.Voice = $v
$s.Options.SpeakingRate = $Velocidade
$itens = Get-Content -Raw -Encoding UTF8 $Lista | ConvertFrom-Json
foreach ($it in $itens) {
  $stream = Esperar ($s.SynthesizeTextToStreamAsync($it.texto)) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
  $leitor = New-Object Windows.Storage.Streams.DataReader($stream.GetInputStreamAt(0))
  $n = [uint32]$stream.Size
  $null = Esperar ($leitor.LoadAsync($n)) ([uint32])
  $bytes = New-Object byte[] $n
  $leitor.ReadBytes($bytes)
  [IO.File]::WriteAllBytes((Join-Path $Pasta ($it.id + ".wav")), $bytes)
  Write-Output ($it.id + " " + $n)
}
