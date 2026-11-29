using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// Cadastro do rosto (2026-11-24): pede a senha atual, mostra a webcam ao vivo com o quadro do rosto, barra de progresso
/// com as amostras e, ao salvar, mostra "Rosto salvo" e fecha. Fala com /api/lock/face_begin|face_sample|face_finish.
/// </summary>
public sealed class FacePanel : Window
{
    private readonly PasswordBox _pw;
    private readonly Image _view = new() { Stretch = Stretch.Uniform };
    private readonly ProgressBar _bar = new() { Height = 10, Minimum = 0, Maximum = 8, Foreground = new LinearGradientBrush(C("#22D3EE"), C("#A855F7"), 0), Background = BA("#FFFFFF", 0x14), BorderThickness = new Thickness(0) };
    private readonly TextBlock _msg = new() { FontSize = 13, Foreground = B("#C4B5FD"), TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 10, 0, 0), TextAlignment = TextAlignment.Center };
    private readonly StackPanel _ask, _cam;
    private bool _run;

    public static void Open(Window? owner)
    {
        var w = new FacePanel();
        if (owner is not null && owner.IsVisible) w.Owner = owner;
        w.ShowDialog();
    }

    private FacePanel()
    {
        Title = "Cadastrar rosto";
        Width = 540;
        SizeToContent = SizeToContent.Height;
        WindowStyle = WindowStyle.None;
        ResizeMode = ResizeMode.NoResize;
        AllowsTransparency = true;
        Background = Brushes.Transparent;
        WindowStartupLocation = WindowStartupLocation.CenterOwner;
        Topmost = true;

        _pw = new PasswordBox { Height = 38, FontSize = 14, Padding = new Thickness(12, 0, 10, 0), VerticalContentAlignment = VerticalAlignment.Center, Foreground = Brushes.White, Background = BA("#FFFFFF", 0x10), BorderBrush = BA("#C084FC", 0x66), CaretBrush = Brushes.White };
        _pw.KeyDown += async (_, e) => { if (e.Key == System.Windows.Input.Key.Enter) await Begin(); };
        var askMsg = new TextBlock { FontSize = 12, Foreground = B("#FDA4AF"), Margin = new Thickness(0, 8, 0, 0) };
        _ask = new StackPanel
        {
            Children =
            {
                new TextBlock { Text = "Digite a senha atual da tela de bloqueio para cadastrar seu rosto.", FontSize = 13, Foreground = B("#C4B5FD"), TextWrapping = TextWrapping.Wrap, Margin = new Thickness(0, 0, 0, 10) },
                _pw, askMsg,
            },
        };
        var row = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Right, Margin = new Thickness(0, 14, 0, 0) };
        row.Children.Add(Pill("Cancelar", "#F43F5E", false, () => { _run = false; Close(); }));
        row.Children.Add(Pill("Começar", "#22D3EE", true, async () => await Begin()));
        _ask.Children.Add(row);
        _ask.Tag = askMsg;

        var frame = new Border { Height = 300, CornerRadius = new CornerRadius(14), Background = BA("#000000", 0x66), ClipToBounds = true, Child = _view, Margin = new Thickness(0, 0, 0, 12) };
        _cam = new StackPanel { Visibility = Visibility.Collapsed, Children = { frame, _bar, _msg } };
        var cancel = Pill("Cancelar", "#F43F5E", false, () => { _run = false; Close(); });
        cancel.HorizontalAlignment = HorizontalAlignment.Right;
        cancel.Margin = new Thickness(0, 12, 0, 0);
        _cam.Children.Add(cancel);

        var title = new TextBlock { Text = "CADASTRAR ROSTO", FontSize = 15, FontWeight = FontWeights.Bold, Foreground = Brushes.White, FontFamily = Orbitron, Margin = new Thickness(0, 0, 0, 14) };
        Content = new Border
        {
            CornerRadius = new CornerRadius(20), Padding = new Thickness(24), BorderThickness = new Thickness(1), BorderBrush = BA("#C084FC", 0x77),
            Background = new LinearGradientBrush(C("#1E1035"), C("#0B0716"), 90),
            Child = new StackPanel { Children = { title, _ask, _cam } },
        };
        MouseLeftButtonDown += (_, e) => { if (e.OriginalSource is not PasswordBox) try { DragMove(); } catch { } };
        Loaded += (_, _) => _pw.Focus();
        Closed += (_, _) => _run = false;
    }

    private async Task Begin()
    {
        var askMsg = (TextBlock)_ask.Tag;
        askMsg.Text = "Conferindo…";
        var r = await Api.Send("/api/lock/face_begin", new { password = _pw.Password });
        if (!r.At("ok").Bool()) { askMsg.Text = r.At("error").Str("Não consegui começar."); _pw.Clear(); return; }
        var token = r.At("token").Str("");
        _bar.Maximum = r.At("need").Num(8);
        _ask.Visibility = Visibility.Collapsed;
        _cam.Visibility = Visibility.Visible;
        _msg.Text = "Preparando a câmera…";
        _run = true;
        while (_run)
        {
            var s = await Api.Send("/api/lock/face_sample", new { token });
            if (!_run) return;
            if (s is null) { _msg.Text = "Sem resposta da Kira… tentando de novo."; await Task.Delay(800); continue; }
            if (!s.At("ok").Bool()) { _msg.Foreground = B("#FDA4AF"); _msg.Text = s.At("error").Str("Erro."); return; }
            ShowJpg(s.At("jpg").Str(""));
            var n = s.At("n").Num(0);
            _bar.Value = n;
            _msg.Text = $"{s.At("msg").Str("")}   ({n:0}/{_bar.Maximum:0})";
            if (n >= _bar.Maximum)
            {
                var f = await Api.Send("/api/lock/face_finish", new { token });
                _msg.Foreground = f.At("ok").Bool() ? B("#4ADE80") : B("#FDA4AF");
                _msg.Text = f.At("ok").Bool() ? "✓ Concluído — rosto salvo!" : f.At("error").Str("Não consegui salvar.");
                await Task.Delay(1400);
                if (f.At("ok").Bool()) Close();
                return;
            }
            await Task.Delay(200);
        }
    }

    private void ShowJpg(string b64)
    {
        if (b64.Length == 0) return;
        try
        {
            var img = new BitmapImage();
            img.BeginInit();
            img.CacheOption = BitmapCacheOption.OnLoad;
            img.StreamSource = new MemoryStream(Convert.FromBase64String(b64));
            img.EndInit();
            img.Freeze();
            _view.Source = img;
        }
        catch { }
    }
}
