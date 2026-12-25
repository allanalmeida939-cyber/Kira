using System.Net.Http;
using System.Net.Http.Json;
using System.Net.WebSockets;
using System.Text;
using System.Text.Json;

namespace KiraWpf;

/// <summary>
/// Ligação da interface WPF com a Kira de verdade (2026-11-20). A sessão (LiveKit, voz, câmera, tela) continua rodando
/// na janela web da Kira, escondida (KIRA_UI=wpf); daqui só se comanda e se mostra, pelas mesmas rotas da barra rápida:
///   /api/boot/state, /api/kira-ui/state, /api/kira-ui/control, /api/quickbar/voz, /api/chat/send e /ws/transcription.
/// </summary>
public sealed class KiraLink : IDisposable
{
    public const string BaseUrl = "http://127.0.0.1:3000";
    private readonly HttpClient _http = new() { BaseAddress = new Uri(BaseUrl), Timeout = TimeSpan.FromSeconds(8) };
    private readonly CancellationTokenSource _stop = new();

    public record UiState(bool Connected, bool Mic, bool Camera, bool Screen);

    /// <summary>Servidor pronto / sessão / botões mudaram.</summary>
    public event Action<string>? BootChanged;
    public event Action<UiState>? StateChanged;
    /// <summary>"idle", "listening", "thinking", "speaking".</summary>
    public event Action<string>? VoiceChanged;
    /// <summary>2026-12-22: forma da Kira na tela ('orb' ou 'humanoide'), decidida por ela ou pedida pelo usuário.</summary>
    public event Action<string>? FormChanged;
    /// <summary>A Kira ligou a webcam por vontade própria para ver a sala.</summary>
    public event Action<bool>? LookingChanged;
    /// <summary>(papel, texto, por voz?): papel "user" ou "assistant".</summary>
    public event Action<string, string, bool>? Transcript;

    /// <summary>Ação de painel da Kira (open_panel / update_panel / close_panel), o JSON cru.</summary>
    public event Action<JsonElement>? PanelAction;

    public bool Ready { get; private set; }
    public UiState State { get; private set; } = new(false, false, false, false);

    public void Start()
    {
        _ = Task.Run(BootLoop);
        _ = Task.Run(StateLoop);
        _ = Task.Run(VoiceLoop);
        _ = Task.Run(TranscriptLoop);
        _ = Task.Run(MirrorLoop);
        _ = Task.Run(UiActionsLoop);
    }

    private async Task BootLoop()
    {
        var last = "";
        while (!_stop.IsCancellationRequested)
        {
            string text;
            try
            {
                using var doc = JsonDocument.Parse(await _http.GetStringAsync("/api/boot/state", _stop.Token));
                var root = doc.RootElement;
                var can = root.TryGetProperty("can_start_session", out var c) && c.ValueKind == JsonValueKind.True;
                Ready = can || Ready;
                text = can ? "pronta" : "ligando";
            }
            catch (Exception)
            {
                text = "aguardando o servidor";
            }
            if (text != last)
            {
                last = text;
                BootChanged?.Invoke(text);
            }
            await Delay(Ready ? 5000 : 1500);
        }
    }

    private async Task WaitReady()
    {
        while (!Ready && !_stop.IsCancellationRequested)
            await Delay(500);
        await Delay(4000);  // a janela escondida da Kira termina de abrir
    }

    private async Task StateLoop()
    {
        await WaitReady();
        while (!_stop.IsCancellationRequested)
        {
            try
            {
                using var doc = JsonDocument.Parse(await _http.GetStringAsync("/api/kira-ui/state", _stop.Token));
                if (doc.RootElement.TryGetProperty("data", out var d) && d.ValueKind == JsonValueKind.Object)
                {
                    bool B(string k) => d.TryGetProperty(k, out var v) && v.ValueKind == JsonValueKind.True;
                    var s = new UiState(B("session_connected"), B("mic_enabled"), B("camera_enabled"), B("screen_enabled"));
                    if (s != State)
                    {
                        State = s;
                        StateChanged?.Invoke(s);
                    }
                }
            }
            catch (Exception)
            {
                // servidor ainda subindo ou janela web carregando
            }
            await Delay(1200);
        }
    }

    private int _formSeq = -1;
    private bool _olhando;

    private async Task VoiceLoop()
    {
        await WaitReady();
        var last = "";
        while (!_stop.IsCancellationRequested)
        {
            try
            {
                using var doc = JsonDocument.Parse(await _http.GetStringAsync("/api/quickbar/voz", _stop.Token));
                var v = doc.RootElement.TryGetProperty("estado", out var e) ? e.GetString() ?? "idle" : "idle";
                if (doc.RootElement.TryGetProperty("forma_seq", out var fs) && fs.TryGetInt32(out var seq) && seq != _formSeq
                    && doc.RootElement.TryGetProperty("forma", out var fm))
                {
                    _formSeq = seq;
                    FormChanged?.Invoke(fm.GetString() ?? "orb");
                }
                var olha = doc.RootElement.TryGetProperty("olhando", out var ol) && ol.ValueKind == JsonValueKind.True;
                if (olha != _olhando)
                {
                    _olhando = olha;
                    LookingChanged?.Invoke(olha);
                }
                if (v != last)
                {
                    last = v;
                    VoiceChanged?.Invoke(v);
                }
            }
            catch (Exception)
            {
            }
            await Delay(350);
        }
    }

    private async Task TranscriptLoop()
    {
        await WaitReady();
        while (!_stop.IsCancellationRequested)
        {
            try
            {
                using var ws = new ClientWebSocket();
                await ws.ConnectAsync(new Uri("ws://127.0.0.1:3000/ws/transcription"), _stop.Token);
                var buffer = new byte[64 * 1024];
                var sb = new StringBuilder();
                while (ws.State == WebSocketState.Open && !_stop.IsCancellationRequested)
                {
                    var r = await ws.ReceiveAsync(buffer, _stop.Token);
                    if (r.MessageType == WebSocketMessageType.Close)
                        break;
                    sb.Append(Encoding.UTF8.GetString(buffer, 0, r.Count));
                    if (!r.EndOfMessage)
                        continue;
                    Handle(sb.ToString());
                    sb.Clear();
                }
            }
            catch (Exception)
            {
            }
            await Delay(3000);
        }
    }

    /// <summary>
    /// Painéis: a página web escondida espelha tudo o que abre/muda/destaca/fecha (/api/wpf/mirror). Assim o briefing,
    /// as histórias com imagens, vídeos e galerias aparecem aqui do mesmo jeito que na interface web.
    /// </summary>
    private async Task MirrorLoop()
    {
        await WaitReady();
        long since = -1;
        while (!_stop.IsCancellationRequested)
        {
            try
            {
                using var doc = JsonDocument.Parse(await _http.GetStringAsync($"/api/wpf/mirror?since={Math.Max(0, since)}", _stop.Token));
                var root = doc.RootElement;
                var seq = root.GetProperty("seq").GetInt64();
                if (since < 0) since = seq;  // o que já passou antes de a interface abrir não reabre
                else
                    foreach (var item in root.GetProperty("items").EnumerateArray())
                    {
                        since = Math.Max(since, item.GetProperty("seq").GetInt64());
                        var op = item.TryGetProperty("op", out var o) ? o.GetString() : "";
                        var type = op switch { "open" => "open_panel", "update" => "update_panel", "close" => "close_panel", "feature" => "feature", "spoken" => "spoken", _ => "" };
                        if (type.Length == 0) continue;
                        var dict = new Dictionary<string, object?> { ["type"] = type };
                        foreach (var key in new[] { "id", "kind", "title", "props", "text", "final" })
                            if (item.TryGetProperty(key, out var v)) dict[key] = v.Clone();
                        PanelAction?.Invoke(JsonSerializer.SerializeToElement(dict));
                    }
            }
            catch (Exception)
            {
            }
            await Delay(250);
        }
    }

    /// <summary>Painéis que a Kira cria: o mesmo canal que a interface web escuta (/ws/ui-actions).</summary>
    private async Task UiActionsLoop()
    {
        await WaitReady();
        while (!_stop.IsCancellationRequested)
        {
            try
            {
                using var ws = new ClientWebSocket();
                ws.Options.SetRequestHeader("Origin", BaseUrl);  // o canal só aceita a origem local da Kira
                await ws.ConnectAsync(new Uri("ws://127.0.0.1:3000/ws/ui-actions"), _stop.Token);
                var buffer = new byte[256 * 1024];
                var sb = new StringBuilder();
                while (ws.State == WebSocketState.Open && !_stop.IsCancellationRequested)
                {
                    var r = await ws.ReceiveAsync(buffer, _stop.Token);
                    if (r.MessageType == WebSocketMessageType.Close)
                        break;
                    sb.Append(Encoding.UTF8.GetString(buffer, 0, r.Count));
                    if (!r.EndOfMessage)
                        continue;
                    try
                    {
                        using var doc = JsonDocument.Parse(sb.ToString());
                        var root = doc.RootElement;
                        if (root.ValueKind == JsonValueKind.Object && root.TryGetProperty("type", out var t)
                            && t.GetString() is "open_panel" or "update_panel" or "close_panel" or "present" or "present_patch")
                            PanelAction?.Invoke(root.Clone());
                    }
                    catch (JsonException)
                    {
                    }
                    sb.Clear();
                }
            }
            catch (Exception)
            {
            }
            await Delay(3000);
        }
    }

    private static string? _deviceFile;
    /// <summary>runtime/kira_active_device (gravado pelo servidor): "pc", "celular" ou "tv".</summary>
    private static bool OutroAparelhoAtivo()
    {
        try
        {
            if (_deviceFile is null)
                for (var d = new System.IO.DirectoryInfo(AppContext.BaseDirectory); d is not null; d = d.Parent)
                    if (System.IO.Directory.Exists(System.IO.Path.Combine(d.FullName, "interface"))) { _deviceFile = System.IO.Path.Combine(d.FullName, "runtime", "kira_active_device"); break; }
            if (_deviceFile is null || !System.IO.File.Exists(_deviceFile)) return false;
            var dev = System.IO.File.ReadAllText(_deviceFile).Trim().ToLowerInvariant();
            return dev.Length > 0 && dev != "pc";
        }
        catch { return false; }
    }

    private void Handle(string json)
    {
        try
        {
            using var doc = JsonDocument.Parse(json);
            var r = doc.RootElement;
            if (!r.TryGetProperty("type", out var t))
                return;
            if (t.GetString() == "status")
            {
                // estado da Kira na hora (ouvindo / pensando / falando): o orb reage sem esperar a próxima pergunta
                if (r.TryGetProperty("agent_state", out var st) && st.ValueKind == JsonValueKind.String)
                    VoiceChanged?.Invoke(st.GetString() ?? "idle");
                return;
            }
            if (t.GetString() != "transcript_message")
                return;
            var final = (r.TryGetProperty("final", out var f) && f.ValueKind == JsonValueKind.True) || (r.TryGetProperty("is_final", out var f2) && f2.ValueKind == JsonValueKind.True);
            var role = r.TryGetProperty("role", out var ro) ? ro.GetString() ?? "" : "";
            var text = r.TryGetProperty("text", out var tx) ? tx.GetString() ?? "" : "";
            var source = r.TryGetProperty("source", out var so) ? so.GetString() ?? "" : "";
            // 2026-12-23: falando pelo celular/TV, a conversa fica lá; a transcrição do PC não mostra
            if (final && text.Length > 0 && (role == "user" || role == "assistant") && !OutroAparelhoAtivo())
                Transcript?.Invoke(role, text, source.Contains("voice", StringComparison.OrdinalIgnoreCase));
        }
        catch (Exception)
        {
        }
    }

    // ---------- comandos ----------

    public Task<bool> SetResource(string resource, bool on) => Control(new { action = "set_session_control", resource, enabled = on });

    public Task<bool> Session(bool on) => Control(new { action = "session", enabled = on });

    private async Task<bool> Control(object payload)
    {
        try
        {
            var resp = await _http.PostAsJsonAsync("/api/kira-ui/control", payload);
            using var doc = JsonDocument.Parse(await resp.Content.ReadAsStringAsync());
            if (doc.RootElement.TryGetProperty("data", out var d) && d.TryGetProperty("pending_choice", out var p) && p.ValueKind == JsonValueKind.True)
                return true;
            return doc.RootElement.TryGetProperty("success", out var s) && s.ValueKind == JsonValueKind.True;
        }
        catch (Exception)
        {
            return false;
        }
    }

    /// <summary>Texto digitado para a Kira; devolve a resposta (quando a rota responde na hora).</summary>
    public async Task<string?> SendText(string text)
    {
        try
        {
            var resp = await _http.PostAsJsonAsync("/api/chat/send", new { text });
            using var doc = JsonDocument.Parse(await resp.Content.ReadAsStringAsync());
            var r = doc.RootElement;
            foreach (var key in new[] { "reply", "text" })
                if (r.TryGetProperty(key, out var v) && v.ValueKind == JsonValueKind.String)
                    return v.GetString();
            if (r.TryGetProperty("data", out var d) && d.ValueKind == JsonValueKind.Object && d.TryGetProperty("reply", out var dr) && dr.ValueKind == JsonValueKind.String)
                return dr.GetString();
        }
        catch (Exception)
        {
        }
        return null;
    }

    /// <summary>Fechou a interface: encerra a Kira inteira.</summary>
    public async Task Quit()
    {
        try
        {
            await _http.PostAsync("/api/wpf/sair", null);
        }
        catch (Exception)
        {
        }
    }

    private async Task Delay(int ms)
    {
        try
        {
            await Task.Delay(ms, _stop.Token);
        }
        catch (TaskCanceledException)
        {
        }
    }

    public void Dispose()
    {
        _stop.Cancel();
        _http.Dispose();
    }
}
