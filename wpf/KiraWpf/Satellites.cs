using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Effects;
using System.Windows.Threading;
using Microsoft.Web.WebView2.Wpf;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// Janelas satélites na WPF (2026-11-21). A Kira continua criando e conhecendo as janelas (registro do servidor,
/// services/ui_windows.py); no modo WPF, quem desenha a janela é a WPF, com a moldura de vidro da Kira, e dentro dela
/// a página satélite original (widgets e painéis enviados para "a janela 2"). Tudo o que o usuário faz na janela
/// (fechar, mover, minimizar) volta para o servidor, então a Kira sabe o que está aberto.
/// </summary>
public sealed class Satellites
{
    private readonly Dictionary<string, SatelliteWindow> _open = new();
    private readonly DispatcherTimer _timer = new() { Interval = TimeSpan.FromMilliseconds(700) };
    private long _seq = -1;
    private bool _busy;

    public void Start()
    {
        _timer.Tick += async (_, _) => await Poll();
        _timer.Start();
    }

    private async Task Poll()
    {
        if (_busy) return;
        _busy = true;
        try
        {
            var r = await Api.Get("/api/wpf/satellites?after=" + Math.Max(0, _seq));
            if (r is null) return;
            if (_seq < 0)
            {
                // primeira leitura: abre só o que ainda está aberto (os pedidos antigos já foram atendidos)
                var alive = new Dictionary<string, JsonElement>();
                foreach (var i in r.At("items").Items())
                {
                    var it = (JsonElement?)i;
                    var id = it.At("id").Str();
                    if (it.At("op").Str() == "open") alive[id] = i;
                    else if (it.At("op").Str() == "close") alive.Remove(id);
                }
                foreach (var a in alive.Values) Apply(a);
            }
            else
            {
                foreach (var i in r.At("items").Items()) Apply(i);
            }
            _seq = (long)r.At("seq").Num();
        }
        finally
        {
            _busy = false;
        }
    }

    private void Apply(JsonElement item)
    {
        var it = (JsonElement?)item;
        var id = it.At("id").Str();
        _open.TryGetValue(id, out var w);
        switch (it.At("op").Str())
        {
            case "open":
                if (w is not null) { w.Activate(); return; }
                w = new SatelliteWindow(id, it.At("title").Str("Janela"), it.At("url").Str(), it.At("geometry"));
                w.Closed += (_, _) => _open.Remove(id);
                if (w.WindowStartupLocation == WindowStartupLocation.CenterScreen && _open.Count > 0)
                {
                    // sem lugar salvo: em cascata, para a nova não cobrir a que já está aberta
                    w.WindowStartupLocation = WindowStartupLocation.Manual;
                    w.Left = (SystemParameters.WorkArea.Width - w.Width) / 2 + 40 * _open.Count;
                    w.Top = (SystemParameters.WorkArea.Height - w.Height) / 2 + 34 * _open.Count;
                }
                _open[id] = w;
                w.Show();
                break;
            case "focus":
                if (w is null) return;
                if (w.WindowState == WindowState.Minimized) w.WindowState = WindowState.Normal;
                w.Activate();
                break;
            case "title":
                if (w is not null) w.SetTitle(it.At("title").Str());
                break;
            case "move":
                if (w is not null) { w.Left = it.At("x").Num(); w.Top = it.At("y").Num(); }
                break;
            case "resize":
                if (w is not null) { w.Width = it.At("width").Num(); w.Height = it.At("height").Num(); }
                break;
            case "fullscreen":
                if (w is not null) w.WindowState = w.WindowState == WindowState.Maximized ? WindowState.Normal : WindowState.Maximized;
                break;
            case "close":
                if (w is not null) { w.ClosedByKira = true; w.Close(); }
                break;
        }
    }
}

public sealed class SatelliteWindow : Window
{
    private readonly string _id;
    private readonly bool _float;
    private readonly TextBlock _title;
    private readonly DispatcherTimer _geoTimer = new() { Interval = TimeSpan.FromMilliseconds(500) };
    public bool ClosedByKira { get; set; }

    public SatelliteWindow(string id, string title, string url, JsonElement? geo)
    {
        _id = id;
        _float = geo.At("float").Bool();
        PreviewKeyDown += (_, e) => { if (e.Key == System.Windows.Input.Key.F11) { K.ToggleFullScreen(this); e.Handled = true; } };
        Title = title;
        if (_float)
        {
            WindowStyle = WindowStyle.None;
            AllowsTransparency = true;
            Background = Brushes.Transparent;
            ResizeMode = ResizeMode.NoResize;
        }
        else
        {
            // 2026-11-22: janela normal do Windows, no mesmo padrão da principal (mesmo céu de fundo)
            WindowStyle = WindowStyle.SingleBorderWindow;
            ResizeMode = ResizeMode.CanResize;
            Background = MainWindow.SkyImage is ImageSource sky ? new ImageBrush(sky) { Stretch = Stretch.UniformToFill } : new SolidColorBrush(Color.FromRgb(0x07, 0x05, 0x12));
            // o mesmo céu da principal, redesenhado no tamanho exato desta janela (esticar a cópia borrava)
            var skyTimer = new DispatcherTimer { Interval = TimeSpan.FromMilliseconds(400) };
            skyTimer.Tick += async (_, _) =>
            {
                skyTimer.Stop();
                if (Application.Current.MainWindow is MainWindow mw && await mw.SkyFor((int)ActualWidth, (int)ActualHeight) is ImageSource img)
                    Background = new ImageBrush(img) { Stretch = Stretch.UniformToFill };
            };
            SizeChanged += (_, _) => { skyTimer.Stop(); skyTimer.Start(); };
        }
        Topmost = geo.At("on_top").Bool();
        ShowInTaskbar = !_float;
        Width = geo.At("width").Num(520);
        Height = geo.At("height").Num(420);
        if (geo.At("x") is JsonElement && geo.At("y") is JsonElement)
        {
            WindowStartupLocation = WindowStartupLocation.Manual;
            Left = geo.At("x").Num();
            Top = geo.At("y").Num();
        }
        else
        {
            WindowStartupLocation = WindowStartupLocation.CenterScreen;
        }
        if (Application.Current.MainWindow is Window main && main != this && main.IsVisible) Icon = main.Icon;

        var web = new WebView2CompositionControl();
        web.Loaded += async (_, _) =>
        {
            if (web.CoreWebView2 is not null) return;
            web.DefaultBackgroundColor = System.Drawing.Color.Transparent;
            if (Views.WebEnv is not null) await web.EnsureCoreWebView2Async(Views.WebEnv);
            else await web.EnsureCoreWebView2Async();
            web.CoreWebView2.Settings.AreDefaultContextMenusEnabled = false;
            if (!_float)  // 2026-11-22: sem o fundo próprio da página: aparece o mesmo céu da janela principal (fundo da WPF)
                await web.CoreWebView2.AddScriptToExecuteOnDocumentCreatedAsync(
                    "document.addEventListener('DOMContentLoaded',function(){var s=document.createElement('style');" +
                    "s.textContent='html,body,.sat-body{background:transparent!important}';document.head.appendChild(s);});");
            web.CoreWebView2.Navigate(url);
        };

        _title = T(title, 11, "#E9D5FF");
        if (_float)
        {
            // flutuante: só os painéis aparecem; o que é transparente deixa o clique passar para o programa de trás
            Content = web;
        }
        else
        {
            Content = web;
        }

        LocationChanged += (_, _) => { _geoTimer.Stop(); _geoTimer.Start(); };
        SizeChanged += (_, _) => { _geoTimer.Stop(); _geoTimer.Start(); };
        _geoTimer.Tick += (_, _) =>
        {
            _geoTimer.Stop();
            if (WindowState == WindowState.Normal)
                _ = Api.Send("/api/wpf/satellites/event", new { id = _id, op = "geometry", x = (int)Left, y = (int)Top, width = (int)Width, height = (int)Height });
        };
        StateChanged += (_, _) => _ = Api.Send("/api/wpf/satellites/event", new
        {
            id = _id,
            op = WindowState switch { WindowState.Minimized => "minimizada", WindowState.Maximized => "maximizada", _ => "aberta" },
        });
        Closed += (_, _) =>
        {
            web.Dispose();
            if (!ClosedByKira) _ = Api.Send("/api/wpf/satellites/event", new { id = _id, op = "closed" });
        };
    }

    public void SetTitle(string title)
    {
        Title = title;
        _title.Text = title.ToUpperInvariant();
    }

    private static Border HeadButton(string path, string color, Action click)
    {
        var p = new System.Windows.Shapes.Path { Data = Geometry.Parse(path), Stroke = B(color), StrokeThickness = 1.8, Width = 11, Height = 11, Stretch = Stretch.Uniform, StrokeStartLineCap = PenLineCap.Round, StrokeEndLineCap = PenLineCap.Round };
        var b = new Border { Width = 34, Height = 26, CornerRadius = new CornerRadius(8), Background = Brushes.Transparent, Cursor = Cursors.Hand, Child = p, Margin = new Thickness(0, 0, 4, 0) };
        b.MouseEnter += (_, _) => b.Background = BA(color, 0x26);
        b.MouseLeave += (_, _) => b.Background = Brushes.Transparent;
        b.MouseLeftButtonDown += (_, e) => e.Handled = true;  // não arrasta a janela ao clicar no botão
        b.MouseLeftButtonUp += (_, _) => click();
        return b;
    }
}
