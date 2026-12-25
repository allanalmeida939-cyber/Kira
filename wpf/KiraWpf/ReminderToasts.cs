using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Effects;
using System.Windows.Threading;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// Avisos de lembrete e alarme na WPF (2026-11-22), como o reminderNotifications.js da web: quando um lembrete dispara,
/// aparece um cartão no canto (Dispensar / Adiar 10 min) e o sininho ganha um número vermelho. O som continua sendo o da
/// página da Kira.
/// </summary>
public partial class MainWindow
{
    private readonly DispatcherTimer _remTimer = new() { Interval = TimeSpan.FromSeconds(2) };
    private long _remSeq = -1;
    private readonly HashSet<string> _remSeen = new();
    private StackPanel? _toasts;
    private Border? _bellBadge;
    private int _unread;

    private void StartReminderToasts()
    {
        _toasts = new StackPanel { HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(0, 74, 22, 0), Width = 320 };
        Panel.SetZIndex(_toasts, 800);
        Root.Children.Add(_toasts);
        _bellBadge = new Border
        {
            MinWidth = 18, Height = 18, CornerRadius = new CornerRadius(9), Background = Hex("#F43F5E"), Padding = new Thickness(5, 0, 5, 0),
            HorizontalAlignment = HorizontalAlignment.Right, VerticalAlignment = VerticalAlignment.Top, Margin = new Thickness(0, 18, 16, 0),
            Visibility = Visibility.Collapsed, IsHitTestVisible = false, Child = new TextBlock { Foreground = Brushes.White, FontSize = 10.5, FontWeight = FontWeights.Bold, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center },
        };
        Panel.SetZIndex(_bellBadge, 801);
        HomeLayer.Children.Add(_bellBadge);
        BellButton.Click += (_, _) => { _unread = 0; PaintBadge(); };
        _remTimer.Tick += async (_, _) => { await PollReminders(); await PollNotices(); };
        _remTimer.Start();
    }

    private void PaintBadge()
    {
        if (_bellBadge is null) return;
        _bellBadge.Visibility = _unread > 0 ? Visibility.Visible : Visibility.Collapsed;
        ((TextBlock)_bellBadge.Child).Text = _unread > 9 ? "9+" : _unread.ToString();
    }

    private async Task PollReminders()
    {
        var r = await Api.Get($"/api/reminders/events?since={Math.Max(0, _remSeq)}");
        if (r is null) return;
        var seq = (long)r.At("seq").Num();
        if (_remSeq < 0) { _remSeq = seq; return; }  // avisos de antes de abrir não reaparecem
        foreach (var ev in r.At("events").Items())
        {
            var e = (JsonElement?)ev;
            _remSeq = Math.Max(_remSeq, (long)e.At("seq").Num());
            var type = e.At("type").Str();
            if (type is not ("reminder_fired" or "reminder_missed")) continue;
            var item = e.At("reminder");
            var key = $"{type}:{item.At("id").Str()}:{item.At("fired_at").Str()}";
            if (!_remSeen.Add(key)) continue;
            ShowToast(type, item);
        }
        _remSeq = Math.Max(_remSeq, seq);
    }

    private long _noticeSeq = -1;

    /// <summary>2026-11-22: avisos da Kira que não são lembrete (ex.: "Fulano mandou mensagem no WhatsApp").</summary>
    private async Task PollNotices()
    {
        var r = await Api.Get($"/api/ui/notices?since={Math.Max(0, _noticeSeq)}");
        if (r is null) return;
        var seq = (long)r.At("seq").Num();
        if (_noticeSeq < 0) { _noticeSeq = seq; return; }
        foreach (var n in r.At("items").Items().Reverse())
        {
            var x = (JsonElement?)n;
            if (_toasts is null) break;
            var col = new StackPanel();
            col.Children.Add(T(x.At("title").Str("Aviso").ToUpperInvariant(), 10.5, "#4ADE80", FontWeights.Bold, Orbitron));
            var text = T(x.At("text").Str(), 14, "#FFFFFF", FontWeights.SemiBold);
            text.TextWrapping = TextWrapping.Wrap;
            text.Margin = new Thickness(0, 6, 0, 10);
            col.Children.Add(text);
            var card = new Border
            {
                Child = col, Padding = new Thickness(14, 12, 14, 12), Margin = new Thickness(0, 0, 0, 10), CornerRadius = new CornerRadius(16),
                Background = new LinearGradientBrush(A("#0E2A1C", 0xF2), A("#0B0718", 0xF5), 90), BorderBrush = BA("#4ADE80", 0xAA), BorderThickness = new Thickness(1.2),
                Effect = new DropShadowEffect { Color = C("#4ADE80"), BlurRadius = 26, ShadowDepth = 0, Opacity = 0.4 },
            };
            col.Children.Add(K.Pill("Dispensar", "#4ADE80", true, () => { _toasts.Children.Remove(card); _unread = Math.Max(0, _unread - 1); PaintBadge(); }));
            _toasts.Children.Insert(0, card);
            _unread++;
            PaintBadge();
            var auto = new DispatcherTimer { Interval = TimeSpan.FromMinutes(2) };
            auto.Tick += (_, _) => { auto.Stop(); if (_toasts.Children.Contains(card)) { _toasts.Children.Remove(card); } };
            auto.Start();
        }
        _noticeSeq = Math.Max(_noticeSeq, seq);
    }

    /// <summary>2026-11-26: com a sessão ligada quem fala é a Kira (reminder_voice.py); desligada, a voz do Windows fala.</summary>
    private static async Task SpeakIfNoSession(bool alarm, string text)
    {
        try
        {
            await Task.Delay(1500);
            var st = await Api.Get("/api/kira-ui/state");
            if (st.At("data", "session_connected").Bool()) return;
            var phrase = (alarm ? "Alarme da Kira. " : "Lembrete da Kira. ") + text;
            await Task.Run(() =>
            {
                var t = Type.GetTypeFromProgID("SAPI.SpVoice");
                if (t is null) return;
                dynamic voice = Activator.CreateInstance(t)!;
                voice.Speak(phrase, 0);
            });
        }
        catch (Exception) { }
    }

    private void ShowToast(string type, JsonElement? item)
    {
        if (_toasts is null) return;
        var alarm = item.At("kind").Str() == "alarm";
        var accent = type == "reminder_missed" ? "#FBBF24" : alarm ? "#F43F5E" : "#A855F7";
        var title = type == "reminder_missed" ? "AVISO PERDIDO" : alarm ? "ALARME DA KIRA" : "LEMBRETE DA KIRA";
        var id = item.At("id").Str();
        // 2026-11-29: aviso de arquivo aprendido ("Guardei...") não usa a voz do Windows: sem sessão fica só o cartão
        var spoken = item.At("text").Str(item.At("title").Str());
        var fromDrop = spoken.StartsWith("Guardei ") || spoken.StartsWith("Não consegui guardar") || spoken.StartsWith("Não achei nada que eu consiga ler");
        if (type == "reminder_fired" && !fromDrop) _ = SpeakIfNoSession(alarm, spoken);
        var col = new StackPanel();
        var head = new DockPanel();
        var when = DateTime.TryParse(item.At("due_at").Str(), out var d) ? d.ToString("HH:mm") : "";
        var t = T(when, 11, "#A99BD6");
        DockPanel.SetDock(t, System.Windows.Controls.Dock.Right);
        head.Children.Add(t);
        head.Children.Add(T(title, 10.5, accent, FontWeights.Bold, Orbitron));
        col.Children.Add(head);
        var text = T(item.At("text").Str("Lembrete"), 14, "#FFFFFF", FontWeights.SemiBold);
        text.TextWrapping = TextWrapping.Wrap;
        text.Margin = new Thickness(0, 6, 0, 10);
        col.Children.Add(text);
        var card = new Border
        {
            Child = col, Padding = new Thickness(14, 12, 14, 12), Margin = new Thickness(0, 0, 0, 10), CornerRadius = new CornerRadius(16),
            Background = new LinearGradientBrush(A("#1E1038", 0xF2), A("#0B0718", 0xF5), 90), BorderBrush = BA(accent, 0xAA), BorderThickness = new Thickness(1.2),
            Effect = new DropShadowEffect { Color = C(accent), BlurRadius = 26, ShadowDepth = 0, Opacity = 0.45 }, RenderTransform = new TranslateTransform(360, 0),
        };
        void Remove()
        {
            _unread = Math.Max(0, _unread - 1);
            PaintBadge();
            var away = new DoubleAnimation(360, TimeSpan.FromMilliseconds(260));
            away.Completed += (_, _) => _toasts.Children.Remove(card);
            ((TranslateTransform)card.RenderTransform).BeginAnimation(TranslateTransform.XProperty, away);
        }
        var buttons = new WrapPanel();
        buttons.Children.Add(K.Pill("Dispensar", accent, true, () => { _ = Api.Send($"/api/reminders/{id}/dismiss", new { }); Remove(); }));
        // "Adiar 10 min" só no alarme; lembrete adia falando com a Kira ("me lembra daqui a 20 minutos")
        if (alarm) buttons.Children.Add(K.Pill("Adiar 10 min", accent, false, () => { _ = Api.Send($"/api/reminders/{id}/snooze", new { minutes = 10 }); Remove(); }).Also2(p => p.Margin = new Thickness(8, 0, 0, 0)));
        col.Children.Add(buttons);
        _toasts.Children.Insert(0, card);
        ((TranslateTransform)card.RenderTransform).BeginAnimation(TranslateTransform.XProperty, new DoubleAnimation(0, TimeSpan.FromMilliseconds(380)) { EasingFunction = new CubicEase { EasingMode = EasingMode.EaseOut } });
        _unread++;
        PaintBadge();
        if (!alarm)  // lembrete some sozinho depois de 1 minuto; alarme fica até dispensar
        {
            var auto = new DispatcherTimer { Interval = TimeSpan.FromMinutes(1) };
            auto.Tick += (_, _) => { auto.Stop(); if (_toasts.Children.Contains(card)) Remove(); };
            auto.Start();
        }
    }
}

internal static class ToastExt
{
    public static Border Also2(this Border b, Action<Border> a) { a(b); return b; }
}
