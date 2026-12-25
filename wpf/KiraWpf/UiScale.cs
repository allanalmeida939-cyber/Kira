using System.IO;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// 2026-11-29: tamanho da interface (como o zoom do navegador): letras, botões, painéis e orbe, tudo junto.
/// Fica guardado em %LOCALAPPDATA%\KiraWpf\ui-scale.txt e vale na hora (Ajustes > Aparência > Tamanho).
/// </summary>
public static class UiScale
{
    static readonly string FileP = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "KiraWpf", "ui-scale.txt");
    public static readonly int[] Steps = { 80, 90, 100, 110, 125, 140, 160 };

    public static int Percent { get; private set; } = Load();

    static int Load()
    {
        try { return Math.Clamp(int.Parse(File.ReadAllText(FileP).Trim()), 70, 175); } catch (Exception) { return 100; }
    }

    /// <summary>Aplica na janela principal (chamado ao abrir e quando muda).</summary>
    public static void Apply(FrameworkElement root)
    {
        var s = Percent / 100.0;
        var normal = Math.Abs(s - 1) < 0.001;
        root.LayoutTransform = normal ? Transform.Identity : new ScaleTransform(s, s);
        // 2026-11-29: com zoom a interface ficava borrada: o texto "Display" (pixel a pixel) só é nítido em 100%.
        // Fora do 100% o texto é desenhado no tamanho final ("Ideal") e as imagens com escala de alta qualidade.
        TextOptions.SetTextFormattingMode(root, normal ? TextFormattingMode.Display : TextFormattingMode.Ideal);
        TextOptions.SetTextRenderingMode(root, normal ? TextRenderingMode.Auto : TextRenderingMode.ClearType);
        RenderOptions.SetBitmapScalingMode(root, BitmapScalingMode.HighQuality);
        root.UseLayoutRounding = normal;  // arredondar no tamanho antes da escala deixava bordas e letras tremidas
    }

    public static void Set(int percent)
    {
        Percent = Math.Clamp(percent, 70, 175);
        try { Directory.CreateDirectory(Path.GetDirectoryName(FileP)!); File.WriteAllText(FileP, Percent.ToString()); } catch (Exception) { }
        if (Application.Current.MainWindow is MainWindow mw) Apply(mw.Root);
    }

    /// <summary>Cartão do topo da aba Aparência.</summary>
    public static Border Card()
    {
        const string acc = "#38BDF8";
        var card = K.Card(acc, Ic.Target, "Tamanho da interface", "Letras, botões, painéis e orbe — tudo junto. Vale na hora.", out var body);
        card.Margin = new Thickness(10, 4, 18, 12);
        var value = T($"{Percent}%", 15, acc, FontWeights.Bold, Orbitron);
        var chips = new WrapPanel { Margin = new Thickness(0, 2, 0, 0) };
        void Paint()
        {
            value.Text = $"{Percent}%";
            foreach (Border b in chips.Children)
            {
                var on = (int)b.Tag == Percent;
                b.Background = on ? BA(acc, 0x55) : BA("#FFFFFF", 0x0A);
                b.BorderBrush = on ? B(acc) : BA(acc, 0x40);
            }
        }
        foreach (var p in Steps)
        {
            var label = p switch { 80 => "Bem pequeno", 90 => "Pequeno", 100 => "Normal", 110 => "Um pouco maior", 125 => "Grande", 140 => "Bem grande", _ => "Enorme" };
            var chip = new Border
            {
                Tag = p, Cursor = System.Windows.Input.Cursors.Hand, CornerRadius = new CornerRadius(14), BorderThickness = new Thickness(1),
                Padding = new Thickness(12, 6, 12, 6), Margin = new Thickness(0, 0, 8, 8),
                Child = T($"{label} · {p}%", 12, "#F3EFFF", FontWeights.SemiBold),
            };
            chip.MouseLeftButtonUp += (_, _) => { Set(p); Paint(); };
            chips.Children.Add(chip);
        }
        var head = new DockPanel();
        DockPanel.SetDock(value, System.Windows.Controls.Dock.Right);
        head.Children.Add(value);
        head.Children.Add(T("Escolha o tamanho", 12.5, "#F3EFFF", FontWeights.SemiBold));
        body.Children.Add(head);
        body.Children.Add(chips);
        var note = T("Dica: Ctrl + roda do mouse também muda o tamanho. Para voltar ao normal: Ctrl + 0.", 11.5, "#A99BD6");
        note.TextWrapping = TextWrapping.Wrap;
        body.Children.Add(note);
        Paint();
        return card;
    }
}
