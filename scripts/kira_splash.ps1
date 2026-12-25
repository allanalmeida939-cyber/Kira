# Telinha de abertura da Kira (2026-12-18). Substitui a janela do CMD com arte ASCII.
# Roda escondida (sem console). Le o progresso de runtime\kira_launch_progress.txt, escrito pelo "Kira WPF.bat"
# e pelo kira_boot_anim.ps1 (-ProgressFile). Linha do arquivo: "pct|texto", "done" ou "error|mensagem".
# Modelos: wpf\splash\splash_1..4.xaml (estilo escolhido em wpf\splash\estilo.txt). -Preview grava um PNG do modelo.
param([string]$ProgressFile, [int]$Style = 0, [string]$Preview, [int]$PreviewPct = 62)

$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$logDir = Join-Path $root 'logs\launcher'
New-Item -ItemType Directory -Force $logDir | Out-Null
$log = Join-Path $logDir 'kira_splash.log'
function Write-Log([string]$m) { try { Add-Content -Path $log -Value ("{0:yyyy-MM-dd HH:mm:ss.fff} {1}" -f (Get-Date), $m) -Encoding UTF8 } catch { } }

try {
    Add-Type -AssemblyName PresentationFramework, PresentationCore, WindowsBase
    if (-not $ProgressFile) { $ProgressFile = Join-Path $root 'runtime\kira_launch_progress.txt' }
    $splashDir = Join-Path $root 'wpf\splash'
    if ($Style -lt 1) {
        $Style = 1
        try { $Style = [int]((Get-Content (Join-Path $splashDir 'estilo.txt') -Raw).Trim()) } catch { }
    }
    $xamlPath = Join-Path $splashDir "splash_$Style.xaml"
    if (-not (Test-Path $xamlPath)) { $xamlPath = Join-Path $splashDir 'splash_1.xaml' }
    Write-Log "start style=$Style preview=$Preview file=$ProgressFile"

    $reader = New-Object System.Xml.XmlNodeReader ([xml](Get-Content $xamlPath -Raw -Encoding UTF8))
    $win = [Windows.Markup.XamlReader]::Load($reader)
    $logo = $win.FindName('Logo'); $bar = $win.FindName('Bar'); $track = $win.FindName('BarTrack')
    $step = $win.FindName('StepText'); $pctText = $win.FindName('PctText')
    $png = Join-Path $root 'wpf\KiraWpf\Assets\raposa.png'
    if ($logo -and (Test-Path $png)) {
        $bmp = New-Object Windows.Media.Imaging.BitmapImage
        $bmp.BeginInit(); $bmp.CacheOption = 'OnLoad'; $bmp.UriSource = [Uri]$png; $bmp.EndInit()
        $logo.Source = $bmp
    }
    $ico = Join-Path $root 'wpf\KiraWpf\kira.ico'
    if (Test-Path $ico) { try { $win.Icon = [Windows.Media.Imaging.BitmapFrame]::Create([Uri]$ico) } catch { } }

    $state = @{ shown = 0.0; target = 2.0; text = 'Preparando...'; done = $false; doneAt = $null; error = $false; last = Get-Date; raw = '' }
    function Set-Bar([double]$p) {
        $w = $track.ActualWidth
        if ($w -gt 0) { $bar.Width = [Math]::Max(0, [Math]::Min($w, $w * $p / 100)) }
        $pctText.Text = ('{0}%' -f [int]$p)
    }

    if ($Preview) {
        $win.Left = -10000; $win.Top = -10000; $win.WindowStartupLocation = 'Manual'; $win.ShowActivated = $false
        $win.Show()
        $win.UpdateLayout()
        Set-Bar $PreviewPct; $step.Text = 'Carregando a memoria...'
        $win.UpdateLayout()
        $content = $win.Content
        $rtb = New-Object Windows.Media.Imaging.RenderTargetBitmap ([int]$win.Width * 2), ([int]$win.Height * 2), 192, 192, ([Windows.Media.PixelFormats]::Pbgra32)
        $rtb.Render($content)
        $enc = New-Object Windows.Media.Imaging.PngBitmapEncoder
        $enc.Frames.Add([Windows.Media.Imaging.BitmapFrame]::Create($rtb))
        $fs = [IO.File]::Create($Preview); $enc.Save($fs); $fs.Close()
        $win.Close()
        Write-Log "preview saved $Preview"
        exit 0
    }

    $win.Add_MouseLeftButtonDown({ try { $win.DragMove() } catch { } })
    # erro: clique fecha a telinha
    $win.Add_MouseRightButtonUp({ if ($state.error) { $win.Close() } })

    $timer = New-Object Windows.Threading.DispatcherTimer
    $timer.Interval = [TimeSpan]::FromMilliseconds(120)
    $timer.Add_Tick({
        try {
            $line = ''
            if (Test-Path $ProgressFile) {
                $fs = [IO.File]::Open($ProgressFile, 'Open', 'Read', 'ReadWrite,Delete')
                $sr = New-Object IO.StreamReader($fs); $line = $sr.ReadToEnd().Trim(); $sr.Close()
            }
            if ($line -and $line -ne $state.raw) {
                $state.raw = $line; $state.last = Get-Date
                Write-Log "progress $line"
                if ($line -eq 'done') { $state.done = $true; $state.doneAt = Get-Date; $state.target = 100; $state.text = 'Pronta!' }
                elseif ($line.StartsWith('error|')) {
                    $state.error = $true; $state.text = $line.Substring(6) + '  (clique com o botao direito para fechar)'
                    $step.Foreground = [Windows.Media.Brushes]::Salmon
                }
                else {
                    $parts = $line.Split('|', 2)
                    $p = 0.0
                    if ([double]::TryParse($parts[0], [Globalization.NumberStyles]::Float, [Globalization.CultureInfo]::InvariantCulture, [ref]$p)) {
                        $state.target = [Math]::Max($state.target, [Math]::Min(100, $p))
                        if ($parts.Count -gt 1) { $state.text = $parts[1] + '...' }
                    }
                }
            }
        } catch { }
        # anda suave ate o alvo; parado num passo, avanca bem devagar para nunca parecer travada
        if ($state.shown -lt $state.target) { $state.shown = [Math]::Min($state.target, $state.shown + [Math]::Max(0.4, ($state.target - $state.shown) / 6)) }
        elseif (-not $state.error -and $state.shown -lt 97 -and $state.target -lt 100) { $state.shown = [Math]::Min($state.target + 8, $state.shown + 0.04) }
        Set-Bar $state.shown
        $step.Text = $state.text
        if ($state.done) {
            $wpfUp = Get-Process KiraWpf -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 }
            $age = ((Get-Date) - $state.doneAt).TotalSeconds
            if (($wpfUp -and $age -gt 0.6) -or $age -gt 12) { Write-Log "close wpf_visible=$([bool]$wpfUp) age=$age"; $timer.Stop(); $win.Close() }
        }
        # nada mudou em 20 min (e sem erro na tela): fecha para nao ficar pendurada
        if (-not $state.error -and ((Get-Date) - $state.last).TotalMinutes -gt 20) { Write-Log 'close stale'; $timer.Stop(); $win.Close() }
    })
    $win.Add_ContentRendered({ $timer.Start() })
    $app = New-Object Windows.Application
    $app.ShutdownMode = 'OnMainWindowClose'
    [void]$app.Run($win)
    Write-Log 'exit'
} catch {
    Write-Log ("FATAL " + $_.Exception.ToString())
    exit 1
}
