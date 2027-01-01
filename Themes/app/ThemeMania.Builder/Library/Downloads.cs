using System.Diagnostics;
using System.IO.Compression;
using System.Security.Cryptography;
using System.Text.Json.Nodes;

namespace ThemeMania.Builder.Library;

/// <summary>
/// Fetches what theme_files.json describes: a theme's backdrop video and sounds, and ffmpeg. Each is a release file of the
/// repository cut into parts (installer\assets.py cuts them). The parts are put together in one file, every part and the whole
/// are checked, and only then is it put in place, so a cut-off or damaged download is never used.
/// </summary>
/// <param name="repository">"owner/name" on GitHub</param>
/// <param name="from">another address in GitHub's place, for tests; file:// too. THEME_MANIA_ASSET_BASE can also name it</param>
public sealed class Downloads(string repository, string? from = null)
{
    private static readonly TimeSpan Silence = TimeSpan.FromSeconds(30);                     // how long a server may send nothing
    private static readonly HttpClient Http = new() { Timeout = Timeout.InfiniteTimeSpan, DefaultRequestHeaders = { { "User-Agent", "ThemeMania" } } };

    private readonly string _from = ((from ?? Environment.GetEnvironmentVariable("THEME_MANIA_ASSET_BASE")) is { Length: > 0 } named ? named : $"https://github.com/{repository}/releases/download").TrimEnd('/');

    /// <summary>Seconds to wait after each try that failed: a short fault of the network or of GitHub passes within a minute.</summary>
    public int[] Waits { get; init; } = [3, 8, 15, 30];

    /// <summary>Installs one item into a folder: a file, or a zip that is unpacked into a folder of its own in place of what was there.</summary>
    /// <param name="progress">told how many bytes have arrived, of how many: about five times a second, and at the end</param>
    public void Install(string folder, JsonObject item, Action<long, long> progress, CancellationToken cancel)
    {
        string Text(string name) => item[name]!.GetValue<string>();
        string place = Path.Combine(folder, Text("dest").Replace('\\', Path.DirectorySeparatorChar));
        if (Text("kind") != "zip")
        {
            Fetch(item, place, progress, cancel);
            return;
        }
        string zip = Path.Combine(folder, ".downloads", Path.GetFileName(place) + ".zip"), unpacked = place + ".new";
        Fetch(item, zip, progress, cancel);
        if (Directory.Exists(unpacked)) Directory.Delete(unpacked, recursive: true);
        using (var archive = ZipFile.OpenRead(zip))
        {
            foreach (var entry in archive.Entries)                                          // only plain names inside the folder
                if (entry.FullName.Replace('\\', '/') is var name && (name.StartsWith('/') || name.Contains(':') || name.Split('/').Contains("..")))
                    throw new InvalidDataException($"unexpected file {entry.FullName} in the download");
            archive.ExtractToDirectory(unpacked);
        }
        File.WriteAllText(Path.Combine(unpacked, ".package"), Text("sha256"));              // says which download this is
        if (Directory.Exists(place)) Directory.Delete(place, recursive: true);
        Directory.Move(unpacked, place);
        File.Delete(zip);
    }

    private void Fetch(JsonObject item, string place, Action<long, long> progress, CancellationToken cancel)
    {
        string half = place + ".download", tag = item["tag"]!.GetValue<string>();
        long total = item["size"]!.GetValue<long>(), done = 0;
        var clock = Stopwatch.StartNew();
        void Tell(long now)
        {
            if (now < total && clock.ElapsedMilliseconds < 200) return;
            clock.Restart();
            progress(now, total);
        }
        Directory.CreateDirectory(Path.GetDirectoryName(place)!);
        try
        {
            using (var whole = IncrementalHash.CreateHash(HashAlgorithmName.SHA256))
            using (var file = File.Create(half))
            {
                foreach (var part in item["parts"]!.AsArray())
                {
                    string name = part!["name"]!.GetValue<string>();
                    byte[] data = Part($"{_from}/{tag}/{name}", name, part["size"]!.GetValue<int>(), part["sha256"]!.GetValue<string>(), now => Tell(done + now), cancel);
                    file.Write(data);
                    whole.AppendData(data);
                    done += data.Length;
                }
                if (!Same(whole.GetHashAndReset(), item["sha256"]!.GetValue<string>())) throw new InvalidDataException("the downloaded file didn't match");
            }
            File.Move(half, place, overwrite: true);
        }
        finally { File.Delete(half); }                                                      // nothing is left of one that failed
    }

    private static bool Same(byte[] hash, string expected) => Convert.ToHexString(hash).Equals(expected, StringComparison.OrdinalIgnoreCase);

    private byte[] Part(string address, string name, int size, string hash, Action<long> progress, CancellationToken cancel)
    {
        for (int tries = 0; ; tries++)
        {
            try
            {
                byte[] data = Get(address, name, size, progress, cancel);
                return Same(SHA256.HashData(data), hash) ? data : throw new InvalidDataException($"{name} didn't match");
            }
            catch (Exception) when (tries < Waits.Length && !cancel.IsCancellationRequested)
            {
                cancel.WaitHandle.WaitOne(TimeSpan.FromSeconds(Waits[tries]));
                cancel.ThrowIfCancellationRequested();
            }
        }
    }

    private static byte[] Get(string address, string name, int size, Action<long> progress, CancellationToken cancel)
    {
        using var limit = CancellationTokenSource.CreateLinkedTokenSource(cancel);
        limit.CancelAfter(Silence);
        try
        {
            using var reply = address.StartsWith("file:") ? null : Http.SendAsync(new(HttpMethod.Get, address), HttpCompletionOption.ResponseHeadersRead, limit.Token).GetAwaiter().GetResult();
            reply?.EnsureSuccessStatusCode();
            using var stream = reply == null ? File.OpenRead(new Uri(address).LocalPath) : reply.Content.ReadAsStreamAsync(limit.Token).GetAwaiter().GetResult();
            byte[] data = new byte[size];
            int got = 0;
            while (got < size)
            {
                int read = stream.ReadAsync(data.AsMemory(got, Math.Min(size - got, 1 << 20)), limit.Token).AsTask().GetAwaiter().GetResult();
                if (read == 0) break;
                limit.CancelAfter(Silence);
                progress(got += read);
            }
            if (got < size || stream.ReadAsync(new byte[1], limit.Token).AsTask().GetAwaiter().GetResult() > 0)
                throw new InvalidDataException($"{name} is not {size} bytes long");
            return data;
        }
        catch (OperationCanceledException) when (!cancel.IsCancellationRequested) { throw new TimeoutException($"{name} stopped arriving"); }
    }
}
