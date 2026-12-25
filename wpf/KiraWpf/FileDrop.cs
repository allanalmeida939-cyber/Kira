using System.IO;
using System.Net.Http;
using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Effects;
using System.Windows.Threading;
using static KiraWpf.K;

namespace KiraWpf;

/// <summary>
/// 2026-11-29: soltar arquivo na janela da Kira (WPF), como o fileDrop.js da interface web: PDF, imagem, .txt, Word,
/// planilha ou ZIP vira conhecimento dela (/api/knowledge/drop: lê, identifica o assunto, guarda em
/// Documentos\Kira\Conhecimento e indexa). SKILL.md (ou ZIP com SKILL.md) vai para o instalador de skills.
/// </summary>
public partial class MainWindow
{
    static readonly string[] DropOk = { ".pdf", ".txt", ".md", ".docx", ".csv", ".xlsx", ".png", ".jpg", ".jpeg", ".webp", ".zip" };
    private Border? _dropVeil;

    private void StartFileDrop()
    {
        AllowDrop = true;
        var box = new Border
        {
            Padding = new Thickness(40, 26, 40, 26), CornerRadius = new CornerRadius(22), BorderThickness = new Thickness(2),
            BorderBrush = BA("#C084FC", 0xD8), Background = BA("#140C28", 0xE6), HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center,
            Effect = new DropShadowEffect { Color = C("#A855F7"), BlurRadius = 40, ShadowDepth = 0, Opacity = 0.6 },
        };
        var col = new StackPanel();
        var t1 = T("Solte aqui", 20, "#FFFFFF", FontWeights.Bold);
        t1.HorizontalAlignment = HorizontalAlignment.Center;
        var t2 = T("PDF, imagem, texto (.txt), Word, planilha ou ZIP — eu leio, aprendo e guardo", 13, "#C4B5FD");
        t2.HorizontalAlignment = HorizontalAlignment.Center;
        t2.Margin = new Thickness(0, 6, 0, 0);
        col.Children.Add(t1);
        col.Children.Add(t2);
        box.Child = col;
        _dropVeil = new Border { Background = BA("#080414", 0xB8), Child = box, Visibility = Visibility.Collapsed, IsHitTestVisible = false };
        Panel.SetZIndex(_dropVeil, 5000);
        Root.Children.Add(_dropVeil);

        static bool HasFiles(DragEventArgs e) => e.Data.GetDataPresent(DataFormats.FileDrop);
        PreviewDragEnter += (_, e) => { if (HasFiles(e)) { _dropVeil.Visibility = Visibility.Visible; e.Effects = DragDropEffects.Copy; e.Handled = true; } };
        PreviewDragOver += (_, e) => { if (HasFiles(e)) { e.Effects = DragDropEffects.Copy; e.Handled = true; } };
        PreviewDragLeave += (_, e) =>
        {
            var p = e.GetPosition(this);  // DragLeave também dispara ao passar por cima de um filho: só some fora da janela
            if (p.X <= 0 || p.Y <= 0 || p.X >= ActualWidth || p.Y >= ActualHeight) _dropVeil.Visibility = Visibility.Collapsed;
        };
        PreviewDrop += async (_, e) =>
        {
            _dropVeil.Visibility = Visibility.Collapsed;
            if (e.Data.GetData(DataFormats.FileDrop) is not string[] files) return;
            e.Handled = true;
            foreach (var f in files.Take(20)) await SendDropped(f);
        };
    }

    private async Task SendDropped(string path)
    {
        var name = Path.GetFileName(path);
        if (Directory.Exists(path)) { DropNote("📁", name, "Pasta não dá: solte os arquivos (ou um ZIP)."); return; }
        var ext = Path.GetExtension(path).ToLowerInvariant();
        var isSkill = name.Equals("SKILL.md", StringComparison.OrdinalIgnoreCase);
        if (!isSkill && !DropOk.Contains(ext)) { DropNote("⚠", name, "Esse tipo eu ainda não consigo ler. Mande PDF, imagem, .txt, Word, planilha ou ZIP."); return; }
        var note = DropNote("📄", name, "Lendo e aprendendo…");
        try
        {
            using var http = new HttpClient { BaseAddress = new Uri(KiraLink.BaseUrl), Timeout = TimeSpan.FromMinutes(5) };
            async Task<JsonElement> Post(string url)
            {
                using var form = new MultipartFormDataContent();
                await using var fs = File.OpenRead(path);
                form.Add(new StreamContent(fs), "file", name);
                var r = await http.PostAsync(url, form);
                var body = await r.Content.ReadAsStringAsync();
                if ((int)r.StatusCode == 413) throw new InvalidOperationException("arquivo grande demais (máx. 200 MB)");
                return JsonDocument.Parse(string.IsNullOrWhiteSpace(body) ? "{}" : body).RootElement.Clone();
            }
            var res = isSkill ? default : await Post("/api/knowledge/drop");
            if (isSkill || (res.ValueKind == JsonValueKind.Object && res.TryGetProperty("skill", out var sk) && sk.ValueKind == JsonValueKind.True))
            {
                var s = await Post("/api/skills/install");
                note.Text = s.TryGetProperty("ok", out var ok) && ok.ValueKind == JsonValueKind.True ? "Skill instalada." : "Não consegui instalar a skill.";
                return;
            }
            note.Text = "Recebi! Estou lendo — quando terminar eu falo o que aprendi.";
        }
        catch (Exception ex)
        {
            note.Text = "Não consegui enviar: " + ex.Message;
        }
    }

    /// <summary>Cartão no canto (mesmo lugar dos avisos). Devolve o texto para ir atualizando.</summary>
    private TextBlock DropNote(string icon, string name, string text)
    {
        var status = T(text, 12.5, "#DDD6FE");
        status.TextWrapping = TextWrapping.Wrap;
        status.Margin = new Thickness(0, 4, 0, 0);
        if (_toasts is null) return status;
        var col = new StackPanel();
        var title = T($"{icon}  {name}", 13, "#FFFFFF", FontWeights.SemiBold);
        title.TextTrimming = TextTrimming.CharacterEllipsis;
        col.Children.Add(T("ARQUIVO PARA A KIRA", 10.5, "#C084FC", FontWeights.Bold, Orbitron));
        col.Children.Add(title);
        col.Children.Add(status);
        var card = new Border
        {
            Child = col, Padding = new Thickness(14, 12, 14, 12), Margin = new Thickness(0, 0, 0, 10), CornerRadius = new CornerRadius(16),
            Background = new LinearGradientBrush(A("#1E1038", 0xF2), A("#0B0718", 0xF5), 90), BorderBrush = BA("#C084FC", 0xAA), BorderThickness = new Thickness(1.2),
        };
        _toasts.Children.Insert(0, card);
        var auto = new DispatcherTimer { Interval = TimeSpan.FromSeconds(25) };
        auto.Tick += (_, _) => { auto.Stop(); _toasts.Children.Remove(card); };
        auto.Start();
        return status;
    }
}
