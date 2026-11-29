using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Effects;
using System.Windows.Threading;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// Instalador passo 17: aviso de versão nova da Kira (GitHub). Aparece no canto com o que mudou e os botões
/// "Atualizar agora" / "Depois". Depois de atualizar, mostra se deu certo (ou se voltou para a versão anterior).
/// </summary>
public partial class MainWindow
{
    private readonly DispatcherTimer _updTimer = new() { Interval = TimeSpan.FromMinutes(1) };  // 2026-11-29: era 10 min (achava a versão e o aviso demorava)
    private string _updShown = "";
    private Border? _updCard;

    private void StartUpdateBanner()
    {
        _updTimer.Tick += async (_, _) => await PollUpdate();
        _updTimer.Start();
        var first = new DispatcherTimer { Interval = TimeSpan.FromSeconds(20) };
        first.Tick += async (_, _) => { first.Stop(); await PollUpdate(); };
        first.Start();
    }

    private async Task PollUpdate()
    {
        var r = await Api.Get("/api/update/status");
        var d = r.At("data");
        if (r is null || _toasts is null) return;
        var last = d.At("ultimo_resultado");
        if (last.At("mensagem").Str() is { Length: > 0 } msg)
        {
            _ = Api.Send("/api/update/seen", new { });
            UpdateCard(last.At("ok").Bool() ? "#4ADE80" : "#FBBF24", last.At("ok").Bool() ? "KIRA ATUALIZADA" : "ATUALIZAÇÃO DESFEITA", msg, null);
            return;
        }
        if (!d.At("disponivel").Bool() || d.At("aplicando").Bool()) return;
        var nova = d.At("nova").Str();
        if (nova == _updShown) return;  // "Depois" = só volta a avisar quando sair outra versão ou reabrir a Kira
        _updShown = nova;
        var notas = d.At("notas").Str();
        if (notas.Length > 420) notas = notas[..420] + "…";
        UpdateCard("#38BDF8", $"VERSÃO NOVA {nova}", string.IsNullOrWhiteSpace(notas) ? "Tem uma versão nova da Kira." : notas, async (status, bar) =>
        {
            status.Text = "Baixando a atualização…"; bar.Visibility = Visibility.Visible;
            await Api.Send("/api/update/apply", new { });
            for (var i = 0; i < 600; i++)
            {
                await Task.Delay(1500);
                var s = (await Api.Get("/api/update/status")).At("data");
                if (s.At("erro").Str() is { Length: > 0 } err) { status.Text = "Não deu para atualizar agora: " + err + ". Tento de novo mais tarde."; return; }
                if (s.At("progresso").Str() is { Length: > 0 } p) status.Text = p; bar.Value = s.At("percent").Num();
            }
        });
    }

    /// <summary>Barra do download da versão nova (0 a 100).</summary>
    public static ProgressBar UpdateBar() => new()
    {
        Height = 8, Minimum = 0, Maximum = 100, Margin = new Thickness(0, 10, 0, 6), Visibility = Visibility.Collapsed,
        Foreground = new LinearGradientBrush(C("#38BDF8"), C("#A855F7"), 0), Background = BA("#FFFFFF", 0x18), BorderThickness = new Thickness(0),
    };

    private void UpdateCard(string accent, string title, string text, Func<TextBlock, ProgressBar, Task>? onUpdate)
    {
        if (_toasts is null) return;
        if (_updCard is not null) _toasts.Children.Remove(_updCard);
        var col = new StackPanel();
        col.Children.Add(T(title, 10.5, accent, FontWeights.Bold, Orbitron));
        var body = T(text, 13, "#FFFFFF", FontWeights.SemiBold);
        body.TextWrapping = TextWrapping.Wrap;
        body.Margin = new Thickness(0, 6, 0, 10);
        col.Children.Add(body);
        var status = T("", 12, "#A99BD6");
        status.TextWrapping = TextWrapping.Wrap;
        var bar = UpdateBar();
        var card = new Border
        {
            Child = col, Padding = new Thickness(14, 12, 14, 12), Margin = new Thickness(0, 0, 0, 10), CornerRadius = new CornerRadius(16),
            Background = new LinearGradientBrush(A("#0B2235", 0xF2), A("#0B0718", 0xF5), 90), BorderBrush = BA(accent, 0xAA), BorderThickness = new Thickness(1.2),
            Effect = new DropShadowEffect { Color = C(accent), BlurRadius = 26, ShadowDepth = 0, Opacity = 0.4 },
        };
        var buttons = new WrapPanel();
        if (onUpdate is not null)
        {
            buttons.Children.Add(K.Pill("Atualizar agora", accent, true, () => { buttons.Visibility = Visibility.Collapsed; _ = onUpdate(status, bar); }));
            buttons.Children.Add(K.Pill("Depois", accent, false, () => _toasts.Children.Remove(card)).Also2(p => p.Margin = new Thickness(8, 0, 0, 0)));
        }
        else buttons.Children.Add(K.Pill("Ok", accent, true, () => _toasts.Children.Remove(card)));
        col.Children.Add(buttons);
        col.Children.Add(bar);
        col.Children.Add(status);
        _updCard = card;
        _toasts.Children.Insert(0, card);
    }
}
