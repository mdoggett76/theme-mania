using System.IO.Compression;
using System.Security.Cryptography;
using System.Text.Json.Nodes;
using ThemeMania.Builder.Library;

namespace ThemeMania.Tests;

/// <summary>Downloads, from a folder or a server on this PC.</summary>
public sealed class Downloading : IDisposable
{
    private readonly string _folder = Directory.CreateTempSubdirectory("tm_downloads_").FullName;
    private string Served => Path.Combine(_folder, "served");
    private string Library => Path.Combine(_folder, "library");

    public void Dispose() => Directory.Delete(_folder, recursive: true);

    private static string Hash(byte[] data) => Convert.ToHexStringLower(SHA256.HashData(data));

    /// <summary>A file cut into parts as installer\assets.py cuts them, and its description.</summary>
    public static JsonObject Publish(string served, byte[] data, string name, string kind, string dest, int part)
    {
        Directory.CreateDirectory(Path.Combine(served, "t"));
        var parts = new JsonArray();
        foreach (byte[] piece in data.Chunk(part))
        {
            string file = $"{name}.part{parts.Count + 1:00}";
            File.WriteAllBytes(Path.Combine(served, "t", file), piece);
            parts.Add(new JsonObject { ["name"] = file, ["size"] = piece.Length, ["sha256"] = Hash(piece) });
        }
        return JsonNode.Parse(new JsonObject { ["tag"] = "t", ["kind"] = kind, ["dest"] = dest, ["size"] = data.Length, ["sha256"] = Hash(data), ["parts"] = parts }.ToJsonString())!.AsObject();          // as it is read from theme_files.json
    }

    public static byte[] Zip(params (string Name, string Text)[] files)
    {
        using var to = new MemoryStream();
        using (var zip = new ZipArchive(to, ZipArchiveMode.Create, leaveOpen: true))
            foreach (var (name, text) in files)
            {
                using var entry = new StreamWriter(zip.CreateEntry(name).Open());
                entry.Write(text);
            }
        return to.ToArray();
    }

    private Downloads FromFolder() => new("nobody/nothing", new Uri(Served + "/").AbsoluteUri) { Waits = [0] };

    [Fact]
    public void A_file_is_put_together_from_its_parts()
    {
        byte[] data = RandomNumberGenerator.GetBytes(10000);
        var item = Publish(Served, data, "f", "file", @"backdrop\f.mp4", 4000);
        var seen = new List<(long, long)>();
        FromFolder().Install(Library, item, (done, total) => seen.Add((done, total)), default);
        Assert.Equal(data, File.ReadAllBytes(Path.Combine(Library, "backdrop", "f.mp4")));
        Assert.Equal((10000, 10000), seen[^1]);
        Assert.Single(Directory.GetFiles(Path.Combine(Library, "backdrop")));
    }

    [Fact]
    public void A_zip_takes_the_place_of_the_folder_and_says_which_it_is()
    {
        var item = Publish(Served, Zip(("scheme.json", "{}"), ("more/a.wav", "a")), "s", "zip", "sounds", 50);
        Directory.CreateDirectory(Path.Combine(Library, "sounds"));
        File.WriteAllText(Path.Combine(Library, "sounds", "old.wav"), "");
        FromFolder().Install(Library, item, (_, _) => { }, default);
        Assert.Equal([".package", "more", "scheme.json"], Directory.GetFileSystemEntries(Path.Combine(Library, "sounds")).Select(Path.GetFileName).Order(StringComparer.Ordinal));
        Assert.Equal(item["sha256"]!.GetValue<string>(), File.ReadAllText(Path.Combine(Library, "sounds", ".package")));
        Assert.Empty(Directory.GetFiles(Path.Combine(Library, ".downloads")));

        item = Publish(Served, Zip(("../outside.txt", "x")), "e", "zip", "sounds", 5000);
        Assert.Throws<InvalidDataException>(() => FromFolder().Install(Library, item, (_, _) => { }, default));
        Assert.False(File.Exists(Path.Combine(Library, "outside.txt")));
        Assert.True(File.Exists(Path.Combine(Library, "sounds", "scheme.json")));          // what was there stays
    }

    [Fact]
    public void A_damaged_or_cut_off_file_is_never_used()
    {
        string place = Path.Combine(Library, "f.bin");
        Directory.CreateDirectory(Library);
        foreach (string how in new[] { "damaged", "short", "long", "whole", "missing" })
        {
            File.WriteAllText(place, "the one before");
            var item = Publish(Served, new byte[3000], "f", "file", "f.bin", 1000);
            string second = Path.Combine(Served, "t", "f.part02");
            if (how == "damaged") File.WriteAllBytes(second, [.. Enumerable.Repeat((byte)1, 1000)]);
            else if (how == "short") File.WriteAllBytes(second, new byte[999]);
            else if (how == "long") File.WriteAllBytes(second, new byte[1001]);
            else if (how == "missing") File.Delete(second);
            else item["sha256"] = Hash([1]);
            Assert.ThrowsAny<Exception>(() => FromFolder().Install(Library, item, (_, _) => { }, default));
            Assert.Equal("the one before", File.ReadAllText(place));
            Assert.Single(Directory.GetFiles(Library));
        }
    }

    [Fact]
    public void A_short_fault_is_ridden_out_and_cancelling_ends_it()
    {
        byte[] data = RandomNumberGenerator.GetBytes(3000);
        var item = Publish(Served, data, "f", "file", "f.bin", 1000);
        int faults = 2;
        using var stop = new CancellationTokenSource();
        using var server = new FakeServer(r => Interlocked.Decrement(ref faults) >= 0 ? new(503, []) : new(200, File.ReadAllBytes(Path.Combine(Served, r.Path.TrimStart('/')))));
        new Downloads("x/y", server.Url) { Waits = [0, 0] }.Install(Library, item, (_, _) => { }, default);
        Assert.Equal(data, File.ReadAllBytes(Path.Combine(Library, "f.bin")));
        Assert.Equal(["/t/f.part01", "/t/f.part01", "/t/f.part01", "/t/f.part02", "/t/f.part03"], server.Requests.Select(r => r.Path));
        Assert.Equal("ThemeMania", server.Requests[0].Headers["user-agent"]);

        File.Delete(Path.Combine(Library, "f.bin"));
        faults = 1;
        stop.CancelAfter(200);
        Assert.ThrowsAny<OperationCanceledException>(() => new Downloads("x/y", server.Url) { Waits = [60] }.Install(Library, item, (_, _) => { }, stop.Token));
        Assert.Empty(Directory.GetFiles(Library));
    }
}
