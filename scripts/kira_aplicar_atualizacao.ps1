# Aplica uma atualizacao da Kira (chamado pelo services/kira_updater.py, roda escondido).
# 1) fecha a Kira desta pasta  2) guarda copia do que vai mudar  3) copia os arquivos novos e apaga os removidos
# 4) abre a Kira  5) se ela nao ficar pronta em 5 minutos, volta tudo como estava e abre a versao antiga.
param([string]$App, [string]$Preparo, [string]$Trabalho)
$ErrorActionPreference = 'Stop'
$log = Join-Path $Trabalho 'aplicar.log'
function Log($m) { Add-Content -Path $log -Value ("{0:yyyy-MM-dd HH:mm:ss} {1}" -f (Get-Date), $m) -Encoding UTF8 }
function Resultado($ok, $msg, $versao) {
    @{ ok = $ok; mensagem = $msg; versao = [string]$versao; quando = (Get-Date).ToString('s') } | ConvertTo-Json | Set-Content (Join-Path $Trabalho 'resultado.json') -Encoding UTF8
}
function Fechar-Kira {
    $appFull = [IO.Path]::GetFullPath($App).TrimEnd('\')
    Get-CimInstance Win32_Process | Where-Object {
        ($_.ExecutablePath -and $_.ExecutablePath.StartsWith($appFull, [StringComparison]::OrdinalIgnoreCase)) -or
        ($_.CommandLine -and $_.CommandLine.IndexOf($appFull, [StringComparison]::OrdinalIgnoreCase) -ge 0 -and $_.ProcessId -ne $PID -and $_.Name -ne 'powershell.exe')
    } | ForEach-Object { try { Stop-Process -Id $_.ProcessId -Force -ErrorAction Stop } catch { } }
    Start-Sleep -Seconds 3
}
function Esperar-Pronta {
    $fim = (Get-Date).AddMinutes(5)
    while ((Get-Date) -lt $fim) {
        try { $s = Invoke-RestMethod -Uri 'http://127.0.0.1:3000/api/boot/state' -TimeoutSec 3; if ($s.ready) { return $true } } catch { }
        Start-Sleep -Seconds 5
    }
    return $false
}

$antiga = (Get-Content (Join-Path $App 'VERSION') -ErrorAction SilentlyContinue | Select-Object -First 1)
$nova = (Get-Content (Join-Path $Preparo 'VERSION') | Select-Object -First 1)
$backup = Join-Path $Trabalho 'copia_anterior'
Log "inicio $antiga -> $nova"
Start-Sleep -Seconds 2   # deixa o servidor responder a WPF antes de fechar
try { schtasks /Delete /TN KiraAtualizar /F *> $null } catch { }
Fechar-Kira
Log 'Kira fechada'

$remover = @()
try { $remover = Get-Content (Join-Path $Trabalho 'remover.json') -Raw | ConvertFrom-Json } catch { }
$novos = Get-ChildItem $Preparo -Recurse -File | ForEach-Object { $_.FullName.Substring($Preparo.Length).TrimStart('\') }
$tocados = @($novos) + @($remover | ForEach-Object { $_ -replace '/', '\' })
$criados = @()
try {
    if (Test-Path $backup) { Remove-Item $backup -Recurse -Force }
    foreach ($rel in $tocados) {
        $orig = Join-Path $App $rel
        if (Test-Path $orig -PathType Leaf) {
            $dst = Join-Path $backup $rel
            New-Item -ItemType Directory -Force -Path (Split-Path $dst) | Out-Null
            Copy-Item $orig $dst -Force
        } else { $criados += $rel }
    }
    foreach ($rel in $novos) {
        $dst = Join-Path $App $rel
        New-Item -ItemType Directory -Force -Path (Split-Path $dst) | Out-Null
        Copy-Item (Join-Path $Preparo $rel) $dst -Force
    }
    foreach ($rel in $remover) { $p = Join-Path $App ($rel -replace '/', '\'); if (Test-Path $p -PathType Leaf) { Remove-Item $p -Force } }
    Log "arquivos aplicados: $($novos.Count) novos/trocados, $($remover.Count) removidos"
} catch {
    Log "erro ao copiar: $_"
}

try { Start-Process -FilePath (Join-Path $App 'Kira.exe') -WorkingDirectory $App; Log 'Kira.exe aberto' } catch { Log "erro ao abrir Kira.exe: $_" }
if (Esperar-Pronta) {
    Log "ok: versao $nova pronta"
    Resultado $true "A Kira foi atualizada para a versao $nova." $nova
    Remove-Item $Preparo -Recurse -Force -ErrorAction SilentlyContinue
    exit 0
}

Log "versao nova nao abriu: voltando para $antiga"
Fechar-Kira
foreach ($rel in $criados) { $p = Join-Path $App $rel; if (Test-Path $p -PathType Leaf) { Remove-Item $p -Force } }
if (Test-Path $backup) { Copy-Item (Join-Path $backup '*') $App -Recurse -Force }
Start-Process -FilePath (Join-Path $App 'Kira.exe') -WorkingDirectory $App
Resultado $false "A versao $nova nao abriu direito; a Kira voltou para a versao $antiga." $antiga
Log "voltou para $antiga"
