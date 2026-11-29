using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Threading;

namespace KiraWpf;

/// <summary>
/// Olho de Deus na interface WPF (2026-11-22): o MESMO motor da web (globo 3D, mapa de satélite até as ruas, aviões,
/// terremotos, satélites, chuva, raios, navios, eventos da NASA...) numa tela cheia por cima da WPF. Os comandos da Kira
/// ("mostra os aviões em Fortaleza", "fecha o Olho de Deus") chegam pela fila /api/wpf/godseye/pending.
/// </summary>
public partial class MainWindow
{
    private Grid? _eyeLayer;
    private Microsoft.Web.WebView2.Wpf.WebView2CompositionControl? _eyeView;
    private TaskCompletionSource<bool>? _eyeReady;
    private readonly DispatcherTimer _eyeTimer = new() { Interval = TimeSpan.FromMilliseconds(400) };
    private long _eyeSeq = -1;
    private bool _eyeBusy;

    private void StartGodsEye()
    {
        _eyeTimer.Tick += async (_, _) => await PollEye();
        _eyeTimer.Start();
    }

    private async Task PollEye()
    {
        if (_eyeBusy) return;
        _eyeBusy = true;
        try
        {
            var r = await Api.Get("/api/wpf/godseye/pending?after=" + Math.Max(0, _eyeSeq));
            if (r is null) return;
            var seq = (long)r.At("seq").Num();
            if (_eyeSeq < 0) { _eyeSeq = seq; return; }  // pedidos de antes de a WPF abrir não valem mais
            foreach (var it in r.At("items").Items().ToList())
            {
                var x = (JsonElement?)it;
                _eyeSeq = Math.Max(_eyeSeq, (long)x.At("seq").Num());
                var method = x.At("method").Str();
                var arg = x.At("arg") is JsonElement a ? a.GetRawText() : "{}";
                var result = await RunEye(method, arg);
                _ = Api.Send("/api/wpf/godseye/result", new { id = x.At("id").Str(), result = JsonSerializer.Deserialize<JsonElement>(result) });
            }
        }
        catch (Exception ex)
        {
            try { System.IO.File.AppendAllText(System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KiraWpf", "erros.log"), $"{DateTime.Now:yyyy-MM-dd HH:mm:ss} OLHO {ex}{Environment.NewLine}"); } catch (Exception) { }
        }
        finally
        {
            _eyeBusy = false;
        }
    }

    private static readonly HashSet<string> EyeMethods = new() { "open", "close", "command", "showPlace" };

    /// <summary>Executa um comando no globo (abre a tela cheia se for preciso) e devolve o resultado em JSON.</summary>
    private async Task<string> RunEye(string method, string argJson)
    {
        if (!EyeMethods.Contains(method)) return "{\"ok\":false,\"error\":\"metodo\"}";
        var closing = method == "close" || (method == "command" && argJson.Contains("\"fechar\""));
        if (closing && _eyeLayer is null) return "{\"ok\":true}";
        if (!closing) await ShowEye();
        if (_eyeView?.CoreWebView2 is null) return "{\"ok\":false,\"error\":\"globo_indisponivel\"}";
        var js = $"(function(){{try{{if(!window.KiraGodsEye)return JSON.stringify({{ok:false,error:'globo_indisponivel'}});var r=window.KiraGodsEye.{method}({argJson});return JSON.stringify(r&&typeof r==='object'?r:{{ok:!!r}});}}catch(e){{return JSON.stringify({{ok:false,error:String(e)}});}}}})()";
        var raw = await _eyeView.CoreWebView2.ExecuteScriptAsync(js);
        var text = JsonSerializer.Deserialize<string>(raw) ?? "{\"ok\":false}";
        if (closing) HideEye();
        return text;
    }

    /// <summary>Abre o Olho de Deus pela WPF (botão direito na tela, ou a Kira).</summary>
    public async void OpenGodsEyeFromUi()
    {
        await RunEye("open", "undefined");
    }

    private async Task ShowEye()
    {
        if (_eyeLayer is null)
        {
            _eyeLayer = new Grid { Background = new SolidColorBrush(Color.FromRgb(2, 1, 10)), Opacity = 0 };
            Panel.SetZIndex(_eyeLayer, 900);
            _eyeView = new Microsoft.Web.WebView2.Wpf.WebView2CompositionControl();
            _eyeLayer.Children.Add(_eyeView);
            Root.Children.Add(_eyeLayer);
            _eyeReady = new TaskCompletionSource<bool>();
            await _eyeView.EnsureCoreWebView2Async(_env);
            _eyeView.CoreWebView2.Settings.AreDefaultContextMenusEnabled = false;
            _eyeView.CoreWebView2.WebMessageReceived += (_, e) =>
            {
                var msg = e.TryGetWebMessageAsString() ?? "";
                if (msg.Contains("pronto")) _eyeReady.TrySetResult(true);
                else if (msg.Contains("fechou")) HideEye();
            };
            _eyeView.CoreWebView2.Navigate(KiraLink.BaseUrl + "/wpf-godseye");
            await Task.WhenAny(_eyeReady.Task, Task.Delay(15000));
        }
        if (_eyeLayer.Visibility != Visibility.Visible || _eyeLayer.Opacity < 1)
        {
            _eyeLayer.Visibility = Visibility.Visible;
            _eyeLayer.BeginAnimation(OpacityProperty, new DoubleAnimation(1, TimeSpan.FromMilliseconds(450)));
        }
        _eyeView?.Focus();
    }

    private void HideEye()
    {
        if (_eyeLayer is null) return;
        var fade = new DoubleAnimation(0, TimeSpan.FromMilliseconds(350));
        fade.Completed += (_, _) => { if (_eyeLayer is not null && _eyeLayer.Opacity < 0.05) _eyeLayer.Visibility = Visibility.Collapsed; };
        _eyeLayer.BeginAnimation(OpacityProperty, fade);
    }
}
