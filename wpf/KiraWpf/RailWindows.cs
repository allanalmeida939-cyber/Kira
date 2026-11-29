using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Shapes;
using System.Windows.Threading;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// Janelas no menu (2026-11-22), sem painel separado: o item "+ Nova janela" do menu cria uma janela ao clicar. Quando
/// existe alguma janela, aparece uma setinha do lado; clicar nela abre a lista (abertas e fechadas) e o "+" vira o ícone
/// de duas janelas, com animação. Clique numa janela = abre/traz para a frente; botão direito = Abrir/Fechar, Renomear,
/// Excluir.
/// </summary>
public partial class MainWindow
{
    private Border? _winRow;
    private Path? _winGlyph;
    private TextBlock? _winArrow;
    private StackPanel? _winList;
    private bool _winExpanded;
    private bool _hasWindows;
    private TextBlock? _winLabel;

    /// <summary>2026-11-22: com janelas, a linha inteira vira "Janelas" (abre a lista); sem nenhuma, "Nova janela" cria.</summary>
    private void RailWindowsClick()
    {
        if (_hasWindows) ToggleWindowList();
        else CreateWindowFromRail();
    }
    private readonly DispatcherTimer _winTimer = new() { Interval = TimeSpan.FromSeconds(3) };
    private sealed record WinItem(string Name, string? WindowId, string? ProfileId, bool Open);

    private void BuildRailWindows()
    {
        _winRow = RailRow("Nova janela", "Nova janela", Ic.Plus, "#60A5FA", "");
        var (_, glyph, _, dock) = ((string, Path, string, DockPanel))_winRow.Tag;
        _winGlyph = glyph;
        _winGlyph.RenderTransformOrigin = new Point(0.5, 0.5);
        _winGlyph.RenderTransform = new RotateTransform(0);
        _winLabel = (TextBlock)dock.Children[1];
        _winArrow = (TextBlock)dock.Children[0];
        _winArrow.Text = "▾";
        _winArrow.FontSize = 15;
        _winArrow.Padding = new Thickness(10, 2, 2, 2);
        _winArrow.Background = Brushes.Transparent;
        _winArrow.Cursor = Cursors.Hand;
        _winArrow.Visibility = Visibility.Collapsed;
        _winArrow.ToolTip = "Ver as janelas";
        _winArrow.MouseLeftButtonUp += (_, e) => { e.Handled = true; ToggleWindowList(); };
        RailItems.Children.Add(_winRow);
        _winList = new StackPanel { Visibility = Visibility.Collapsed, Margin = new Thickness(18, -6, 12, 8) };
        RailItems.Children.Add(_winList);
        _winTimer.Tick += async (_, _) => await RefreshWindowList();
        _winTimer.Start();
        _ = RefreshWindowList();
    }

    /// <summary>Clique em "Nova janela": cria uma janela extra (sem painel no meio).</summary>
    private async void CreateWindowFromRail()
    {
        await Api.Send("/api/ui/windows", new { });
        await Task.Delay(700);
        await RefreshWindowList();
    }

    private void ToggleWindowList()
    {
        if (_winList is null || _winGlyph is null) return;
        _winExpanded = !_winExpanded;
        _winList.Visibility = _winExpanded && _railOpen ? Visibility.Visible : Visibility.Collapsed;
        if (_winExpanded) _winList.BeginAnimation(OpacityProperty, new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(260)));
        if (_winArrow is not null) _winArrow.Text = _winExpanded ? "▴" : "▾";
        // o "+" gira e vira o ícone de duas janelas (e volta ao fechar a lista)
        ((RotateTransform)_winGlyph.RenderTransform).BeginAnimation(RotateTransform.AngleProperty, new DoubleAnimation(_winExpanded ? -12 : 12, 0, TimeSpan.FromMilliseconds(260)) { EasingFunction = new BackEase { Amplitude = 0.4, EasingMode = EasingMode.EaseOut } });
    }

    /// <summary>A gaveta fechou: a lista some (ela só cabe com os nomes à mostra).</summary>
    private void RailWindowsDrawer(bool open)
    {
        if (_winList is null) return;
        _winList.Visibility = open && _winExpanded ? Visibility.Visible : Visibility.Collapsed;
    }

    private async Task RefreshWindowList()
    {
        if (_winList is null || _winArrow is null) return;
        var r = await Api.Get("/api/ui/windows");
        if (r is null) return;
        var items = new List<WinItem>();
        var openByProfile = new HashSet<string>();
        foreach (var w in r.At("windows").Items())
        {
            var x = (JsonElement?)w;
            var pid = x.At("profileId").Str();
            if (pid.Length > 0) openByProfile.Add(pid);
            items.Add(new WinItem(x.At("name").Str("Janela"), x.At("windowId").Str(), pid.Length > 0 ? pid : null, true));
        }
        foreach (var p in r.At("profiles").Items())
        {
            var x = (JsonElement?)p;
            var pid = x.At("id").Str();
            if (!openByProfile.Contains(pid)) items.Add(new WinItem(x.At("name").Str("Janela"), null, pid, false));
        }
        _winArrow.Visibility = items.Count > 0 ? Visibility.Visible : Visibility.Collapsed;
        if (items.Count == 0 && _winExpanded) ToggleWindowList();
        var had = _hasWindows;
        _hasWindows = items.Count > 0;
        if (had != _hasWindows || _winLabel!.Text.Length == 0)
        {
            _winLabel!.Text = _hasWindows ? "Janelas" : "Nova janela";
            _winGlyph!.Data = Geometry.Parse(_hasWindows ? Ic.Windows : Ic.Plus);
        }
        _winList.Children.Clear();
        var add = new Border { Padding = new Thickness(10, 6, 10, 6), CornerRadius = new CornerRadius(8), Background = Brushes.Transparent, Cursor = Cursors.Hand, Child = new TextBlock { Text = "+  Nova janela", FontSize = 12.5, Foreground = Hex("#60A5FA"), FontWeight = FontWeights.SemiBold } };
        add.MouseEnter += (_, _) => add.Background = BA("#60A5FA", 0x22);
        add.MouseLeave += (_, _) => add.Background = Brushes.Transparent;
        add.MouseLeftButtonUp += (_, e) => { e.Handled = true; CreateWindowFromRail(); };
        _winList.Children.Add(add);
        foreach (var it in items.OrderBy(i => i.Name)) _winList.Children.Add(WindowListRow(it));
    }

    private FrameworkElement WindowListRow(WinItem it)
    {
        var dot = new Ellipse { Width = 7, Height = 7, Fill = Hex(it.Open ? "#34D399" : "#6B6390"), Margin = new Thickness(0, 0, 9, 0), VerticalAlignment = VerticalAlignment.Center };
        var name = new TextBlock { Text = it.Name, FontSize = 12.5, Foreground = Hex(it.Open ? "#EFE7FF" : "#A597C4"), VerticalAlignment = VerticalAlignment.Center, TextTrimming = TextTrimming.CharacterEllipsis };
        var state = new TextBlock { Text = it.Open ? "aberta" : "fechada", FontSize = 10, Foreground = Hex("#7F75A8"), VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(8, 0, 0, 0) };
        var dock = new DockPanel();
        DockPanel.SetDock(state, System.Windows.Controls.Dock.Right);
        dock.Children.Add(state);
        dock.Children.Add(dot);
        dock.Children.Add(name);
        var row = new Border { Child = dock, Padding = new Thickness(10, 6, 10, 6), CornerRadius = new CornerRadius(8), Background = Brushes.Transparent, Cursor = Cursors.Hand, ToolTip = "Clique: abrir · botão direito: opções" };
        row.MouseEnter += (_, _) => row.Background = BA("#60A5FA", 0x22);
        row.MouseLeave += (_, _) => row.Background = Brushes.Transparent;
        row.MouseLeftButtonUp += async (_, e) => { e.Handled = true; await OpenOrFocus(it); };
        row.MouseRightButtonUp += (_, e) =>
        {
            e.Handled = true;
            var menu = new List<(string? Label, Action? Run)>
            {
                (null, null),
                (it.Open ? "Fechar" : "Abrir", async () => { if (it.Open) await Api.Send("/api/ui/windows/" + it.WindowId, new { }, "DELETE"); else await OpenOrFocus(it); await Task.Delay(700); await RefreshWindowList(); }),
                ("Renomear", () => AskWindowName(it)),
            };
            if (it.ProfileId is not null)
                menu.Add(("Excluir", async () => { await Api.Send("/api/ui/profiles/" + it.ProfileId, new { }, "DELETE"); await Task.Delay(500); await RefreshWindowList(); }));
            ShowMenu(menu, it.Name);
        };
        return row;
    }

    private async Task OpenOrFocus(WinItem it)
    {
        if (it.Open && it.WindowId is not null) await Api.Send("/api/ui/windows/" + it.WindowId + "/focus", new { });
        else if (it.ProfileId is not null) await Api.Send("/api/ui/windows", new { profileId = it.ProfileId });
        await Task.Delay(700);
        await RefreshWindowList();
    }

    private void AskWindowName(WinItem it)
    {
        var box = new TextBox { Text = it.Name, Width = 190, Style = (Style)FindResource("FieldBox"), Height = 34 };
        var ok = new Button { Content = "OK", Style = (Style)FindResource("RowButton"), Height = 34, Padding = new Thickness(12, 0, 12, 0), Margin = new Thickness(6, 0, 0, 0) };
        var row = new StackPanel { Orientation = Orientation.Horizontal, Children = { box, ok } };
        var pop = new Popup { Placement = PlacementMode.MousePoint, StaysOpen = false, AllowsTransparency = true, Child = new Border { Padding = new Thickness(10), CornerRadius = new CornerRadius(12), Background = BA("#120A26", 0xFA), BorderBrush = BA("#C084FC", 0x59), BorderThickness = new Thickness(1), Child = row } };
        async void Done()
        {
            pop.IsOpen = false;
            var n = box.Text.Trim();
            if (n.Length == 0 || n == it.Name) return;
            if (it.Open && it.WindowId is not null) await Api.Send("/api/ui/windows/" + it.WindowId, new { name = n }, "PATCH");
            else if (it.ProfileId is not null) await Api.Send("/api/ui/profiles/" + it.ProfileId, new { name = n }, "PATCH");
            await RefreshWindowList();
        }
        ok.Click += (_, _) => Done();
        box.KeyDown += (_, e) => { if (e.Key == Key.Enter) Done(); };
        pop.IsOpen = true;
        box.Focus();
        box.SelectAll();
    }
}
