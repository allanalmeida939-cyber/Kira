# Abertura da Kira com a interface WPF (2026-11-22).
# So esta janela do CMD aparece: a Kira (servidor, voz, memoria) sobe escondida e aqui fica uma animacao com o
# progresso real (lido de /api/boot/state). Quando ela fica pronta, a interface WPF abre, o icone fica na bandeja
# (perto do relogio) e esta janela fecha sozinha.
param([string]$Bat, [string]$WpfExe, [string]$ProgressFile)

# 2026-12-18: com -ProgressFile roda sem console: o progresso vai para o arquivo e a telinha (kira_splash.ps1) mostra.
$Quiet = [bool]$ProgressFile
function Send-Progress([string]$line) {
    if (-not $Quiet -or $line -eq $script:lastProgress) { return }
    $script:lastProgress = $line
    try { [IO.File]::WriteAllText($ProgressFile, $line, (New-Object Text.UTF8Encoding $false)) } catch { }
    try { Add-Content -Path (Join-Path (Split-Path $PSScriptRoot) 'logs\launcher\kira_wpf_launch.log') -Value ("{0:yyyy-MM-dd HH:mm:ss} boot {1}" -f (Get-Date), $line) } catch { }
}
if ($Quiet) {
    function Write-Host { }
    function Clear-Host { }
    function Read-Host { }
}

$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
if (-not $Quiet) { try { [Console]::CursorVisible = $false } catch { } }
if (-not $Quiet) { $Host.UI.RawUI.WindowTitle = 'Kira - iniciando' }
if (-not $Quiet) { try { $Host.UI.RawUI.BackgroundColor = 'Black'; Clear-Host } catch { } }

$full = [string][char]0x2588
$empty = [string][char]0x2591
$spin = @('|', '/', '-', '\')

Write-Host ''
Write-Host '          /\_/\        ' -ForegroundColor Magenta
Write-Host '         ( o.o )       K I R A   I . A' -ForegroundColor Magenta
Write-Host '          > ^ <        nucleo V8 // interface WPF' -ForegroundColor DarkMagenta
Write-Host ''

# a Kira de verdade (Kira.bat) sobe escondida; o log continua em logs\Backend
Start-Process -FilePath $env:ComSpec -ArgumentList "/c `"`"$Bat`" $env:KIRA_BAT_ARG`"" -WindowStyle Hidden -WorkingDirectory (Split-Path $Bat)

$steps = @(
    @{ key = 'http'; pct = 15; text = 'Ligando o servidor' },
    @{ key = 'backend_ready'; pct = 35; text = 'Preparando o nucleo' },
    @{ key = 'memory_ready'; pct = 55; text = 'Carregando a memoria' },
    @{ key = 'livekit_ready'; pct = 75; text = 'Conectando a voz' },
    @{ key = 'agent_ready'; pct = 90; text = 'Acordando o cerebro' },
    @{ key = 'ready'; pct = 100; text = 'Pronta' }
)

$start = Get-Date
$shown = 0.0
$i = 0
$top = 0; if (-not $Quiet) { $top = [Console]::CursorTop }
$lastAlive = Get-Date
while ($true) {
    $state = $null
    try { $state = Invoke-RestMethod -Uri 'http://127.0.0.1:3000/api/boot/state' -TimeoutSec 2 } catch { }
    $target = 5
    $label = 'Limpando e preparando'
    if ($state) {
        foreach ($s in $steps) {
            $ok = if ($s.key -eq 'http') { $true } else { [bool]$state.($s.key) }
            if ($ok) { $target = $s.pct; $label = $s.text }
        }
        $lastAlive = Get-Date
    }
    # anda devagar ate o proximo passo para a barra nunca parecer parada
    if ($shown -lt $target) { $shown = [Math]::Min($target, $shown + [Math]::Max(1, ($target - $shown) / 4)) }
    elseif ($shown -lt 98 -and $target -lt 100) { $shown = [Math]::Min($target + 9, $shown + 0.15) }
    $n = [int]([Math]::Round($shown / 100 * 36))
    $bar = ($full * $n) + ($empty * (36 - $n))
    $secs = [int]((Get-Date) - $start).TotalSeconds
    Send-Progress ('{0}|{1}' -f $target, $label)
    if (-not $Quiet) { [Console]::SetCursorPosition(0, $top) }
    Write-Host ('   ' + $spin[$i % 4] + ' ') -NoNewline -ForegroundColor Cyan
    Write-Host $bar -NoNewline -ForegroundColor Magenta
    Write-Host (' {0,3}%   ' -f [int]$shown) -ForegroundColor White
    Write-Host ('     {0,-34} {1,4}s      ' -f ($label + '...'), $secs) -ForegroundColor DarkGray
    $i++
    if ($state -and $state.ready) { break }
    # 2026-11-26: o medico da Kira pode reiniciar tudo no meio (abriu aos 6-7 min); enquanto o servidor responde, espera
    # ate 15 min e fecha sozinha quando ficar pronta (antes travava no "Enter para fechar" com a Kira ja aberta)
    if ($state -and ((Get-Date) - $start).TotalSeconds -gt 900) { Send-Progress 'error|A Kira demorou mais de 15 min. Veja logs\Backend.'; exit 0 }
    if (-not $state -and ((Get-Date) - $start).TotalSeconds -gt 600) {
        Write-Host ''
        Write-Host '   A Kira esta demorando demais para abrir.' -ForegroundColor Yellow
        Write-Host '   Veja o log mais novo em logs\Backend ou abra o Kira.bat para ver o erro.' -ForegroundColor Yellow
        Read-Host '   Enter para fechar'
        Send-Progress 'error|A Kira esta demorando demais. Veja logs\Backend.'
        exit 1
    }
    # servidor nunca respondeu e o python da Kira nao esta rodando: a abertura falhou
    if (-not $state -and ((Get-Date) - $lastAlive).TotalSeconds -gt 45 -and ($i % 10 -eq 0)) {
        $py = Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object { $_.CommandLine -like '*kira_app.py*' }
        if (-not $py) {
            Write-Host ''
            Write-Host '   A Kira nao conseguiu abrir.' -ForegroundColor Red
            Write-Host '   Abra o Kira.bat para ver o erro (ou veja logs\Backend).' -ForegroundColor Red
            Read-Host '   Enter para fechar'
            Send-Progress 'error|A Kira nao conseguiu abrir. Veja logs\Backend.'
            exit 1
        }
    }
    Start-Sleep -Milliseconds 350
}

if (-not $Quiet) { [Console]::SetCursorPosition(0, $top) }
Write-Host ('   * ' + ($full * 36) + ' 100%   ') -ForegroundColor Green
Write-Host '     Pronta! A Kira fica no icone perto do relogio.      ' -ForegroundColor Green
Start-Process -FilePath $WpfExe -ArgumentList '--kira' -WorkingDirectory (Split-Path $WpfExe)
Send-Progress 'done'
if (-not $Quiet) { Start-Sleep -Milliseconds 1500 }
exit 0
