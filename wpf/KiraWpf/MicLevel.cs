using NAudio.Wave;

namespace KiraWpf;

/// <summary>
/// Volume do microfone ao vivo para o medidor das Configurações (2026-11-20). Só lê o nível (pico de cada pedaço de
/// 50 ms); nada é gravado. Liga quando o medidor aparece e desliga quando ele some.
/// </summary>
public sealed class MicLevel : IDisposable
{
    private WaveInEvent? _wave;

    /// <summary>Nível de 0 a 1 (já em escala de ouvido, não linear).</summary>
    public event Action<double>? Level;

    public bool Start()
    {
        try
        {
            if (WaveInEvent.DeviceCount == 0)
                return false;
            _wave = new WaveInEvent { WaveFormat = new WaveFormat(16000, 16, 1), BufferMilliseconds = 50 };
            _wave.DataAvailable += (_, e) =>
            {
                var peak = 0;
                for (var i = 0; i + 1 < e.BytesRecorded; i += 2)
                {
                    var v = Math.Abs((int)BitConverter.ToInt16(e.Buffer, i));
                    if (v > peak) peak = v;
                }
                // em decibéis: -60 dB (silêncio) a 0 dB (gritando) vira 0..1
                var db = 20 * Math.Log10(Math.Max(1, peak) / 32768.0);
                Level?.Invoke(Math.Clamp((db + 60) / 60, 0, 1));
            };
            _wave.StartRecording();
            return true;
        }
        catch (Exception)
        {
            return false;
        }
    }

    public void Dispose()
    {
        try
        {
            _wave?.StopRecording();
            _wave?.Dispose();
        }
        catch (Exception)
        {
        }
        _wave = null;
    }
}
