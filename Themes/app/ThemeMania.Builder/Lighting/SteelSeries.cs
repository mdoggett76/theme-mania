using System.Net.Http.Headers;
using System.Net.Sockets;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace ThemeMania.Builder.Lighting;

/// <summary>SteelSeries GG answered, but refused the request.</summary>
public sealed class GameSenseException(string endpoint, int status, string said) : Exception($"GG refused {endpoint} ({status}): {said}");

/// <summary>
/// SteelSeries lighting, through GG's GameSense SDK. GG writes the address of its local web server, whose port changes every time
/// GG starts, to coreProps.json as "address": "127.0.0.1:&lt;port&gt;". Everything is a JSON POST to that address:
///   /game_metadata      registers the "game" THEME_MANIA
///   /bind_game_event    registers one event, THEME, with a lighting handler for each kind of device
///   /game_event         sends the event; its data carries the colours (this is also the keep-alive)
///   /stop_game          ends the game now: the devices return to the user's GG lighting
///   /remove_game        removes the game from GG altogether
/// The handlers are the same for every theme, as each takes its colour from the event's data, so another theme only changes what is sent.
///
/// GG shows a game's lighting only while the game keeps sending, and lets go 30 seconds after the last event. Tested on the owner's PC
/// (29 Dec 2026): nothing had to be switched on in GG; the lights failed to change only while GG could not see the keyboard (a KVM
/// switch in legacy mode hid it). When another GameSense program sends events at the same time, the lights may not follow the theme.
/// </summary>
public sealed class SteelSeries(LightColours colours, Action<string> log, string? properties = null, Func<double>? clock = null) : Keeper("SteelSeries", colours, log, clock)
{
    private const string Game = "THEME_MANIA", Event = "THEME";     // capitals, digits, hyphen and underscore only
    private const int LetGoAfter = 30000;                           // milliseconds after the last event (GG allows 1000 to 60000)
    private static readonly TimeSpan Wait = TimeSpan.FromSeconds(2), BindWait = TimeSpan.FromSeconds(20);       // binding is large: the real GG took 3 s
    private static readonly int[] Zones = [1, 2, 3, 5, 8, 12, 17, 24, 103];                                     // the rgb-N-zone devices there are

    private static readonly HttpClient Http = new(new SocketsHttpHandler { UseProxy = false, AllowAutoRedirect = false }) { Timeout = Timeout.InfiniteTimeSpan };

    private string? _registeredAt;
    private int _value;

    // ------------------------------------------------------------------ finding GG
    /// <summary>GG's address, read afresh, or null when GG is not there. Only an address on this PC is accepted.</summary>
    public static string? Address(string? properties = null)
    {
        string data = Environment.GetEnvironmentVariable("PROGRAMDATA") is { Length: > 0 } named ? named : @"C:\ProgramData";
        foreach (string file in properties != null ? [properties]
            : new[] { Path.Combine(data, "SteelSeries", "GG", "coreProps.json"), Path.Combine(data, "SteelSeries", "SteelSeries Engine 3", "coreProps.json") })
        {
            string? address;
            try { address = JsonNode.Parse(File.ReadAllText(file)) is JsonObject o && o["address"] is JsonValue v && v.TryGetValue(out string? text) ? text.Trim() : null; }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException or JsonException) { continue; }
            if (address != null && Split(address) is var (host, port) && host is "127.0.0.1" or "localhost" or "::1" && port is > 0 and < 65536) return address;
        }
        return null;
    }

    private static (string Host, int Port) Split(string address)
    {
        int colon = address.LastIndexOf(':');
        return colon > 0 && int.TryParse(address[(colon + 1)..], System.Globalization.NumberStyles.None, null, out int port) ? (address[..colon].Trim('[', ']'), port) : ("", 0);
    }

    /// <summary>GG has left its address on this PC, running now or not.</summary>
    public static bool Installed(string? properties = null) => Address(properties) != null;

    /// <summary>GG takes a connection. Nothing is sent to it.</summary>
    public static bool Answers(string? properties = null)
    {
        if (Address(properties) is not { } address) return false;
        var (host, port) = Split(address);
        try
        {
            using var client = new TcpClient();
            using var limit = new CancellationTokenSource(1000);
            client.ConnectAsync(host, port, limit.Token).AsTask().GetAwaiter().GetResult();
            return true;
        }
        catch (Exception e) when (e is SocketException or OperationCanceledException) { return false; }
    }

    private static void Post(string address, string endpoint, JsonObject payload, TimeSpan wait, CancellationToken stop)
    {
        var (host, port) = Split(address);
        using var limit = CancellationTokenSource.CreateLinkedTokenSource(stop);
        limit.CancelAfter(wait);
        int status;
        string said;
        try
        {
            using var request = new HttpRequestMessage(HttpMethod.Post, $"http://{(host.Contains(':') ? $"[{host}]" : host)}:{port}/{endpoint}") { Content = new ByteArrayContent(Encoding.UTF8.GetBytes(payload.ToJsonString())) };
            request.Content.Headers.ContentType = new MediaTypeHeaderValue("application/json");
            request.Headers.ConnectionClose = true;                                // GG may have restarted since the last one
            using var reply = Http.SendAsync(request, limit.Token).GetAwaiter().GetResult();
            status = (int)reply.StatusCode;
            said = reply.Content.ReadAsStringAsync(limit.Token).GetAwaiter().GetResult();
        }
        catch (Exception e) when (e is HttpRequestException or IOException || e is OperationCanceledException && !stop.IsCancellationRequested)
        {
            throw new LightsAwayException($"GG did not answer at {address}: {(e is OperationCanceledException ? "it took too long" : e.Message)}");
        }
        said = said.Trim();
        if (status != 200) throw new GameSenseException(endpoint, status, said.Length > 300 ? said[..300] : said);
    }

    // ------------------------------------------------------------------ what GG is sent
    private static readonly string[] Ones = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen",
        "fifteen", "sixteen", "seventeen", "eighteen", "nineteen"];
    private static readonly string[] Tens = ["twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"];

    /// <summary>GameSense's name for a zone: "one", "twenty-four", "one-hundred-three".</summary>
    public static string ZoneName(int n) => n switch
    {
        >= 100 => "one-hundred" + (n > 100 ? "-" + ZoneName(n - 100) : ""),
        < 20 => Ones[n - 1],
        _ => Tens[n / 10 - 2] + (n % 10 > 0 ? "-" + Ones[n % 10 - 1] : ""),
    };

    /// <summary>
    /// Every kind of device and zone the event lights, but for the keyboard lit key by key, with the name its colour has in the
    /// event's data. Devices with a number of zones run from the main accent to the gradient's end.
    /// </summary>
    private static IEnumerable<(string Device, string Zone, string Key, Rgb Colour)> Slots(LightColours lit)
    {
        yield return ("keyboard", "main-keyboard", "primary", lit.Primary);
        yield return ("keyboard", "function-keys", "middle", Rgb.Mix(lit.Primary, lit.Secondary, 0.5));
        yield return ("keyboard", "keypad", "secondary", lit.Secondary);
        yield return ("keyboard", "macro-keys", "surface", lit.Surface);
        yield return ("mouse", "wheel", "primary", lit.Primary);
        yield return ("mouse", "logo", "secondary", lit.Secondary);
        yield return ("mouse", "base", "surface", lit.Surface);
        yield return ("headset", "earcups", "primary", lit.Primary);
        yield return ("indicator", "one", "primary", lit.Primary);
        foreach (int n in Zones)
        {
            var colours = lit.Spread(n);
            for (int i = 0; i < n; i++) yield return ($"rgb-{n}-zone", ZoneName(i + 1), n == 1 ? "primary" : $"z{n}-{i + 1}", colours[i]);
        }
    }

    private static JsonObject ThisGame() => new() { ["game"] = Game };

    public static JsonObject Metadata() => new() { ["game"] = Game, ["game_display_name"] = "Theme Mania", ["developer"] = "Theme Mania", ["deinitialize_timer_length_ms"] = LetGoAfter };

    public static JsonObject Binding() => new()
    {
        ["game"] = Game, ["event"] = Event, ["min_value"] = 0, ["max_value"] = 100, ["icon_id"] = 0, ["value_optional"] = true,
        ["handlers"] = new JsonArray([new JsonObject { ["device-type"] = "rgb-per-key-zones", ["mode"] = "bitmap" },
            .. Slots(default).Select(s => new JsonObject { ["device-type"] = s.Device, ["zone"] = s.Zone, ["mode"] = "context-color", ["context-frame-key"] = s.Key })]),
    };

    public static JsonObject Colours(LightColours lit, int value)
    {
        var frame = new JsonObject();
        foreach (var (_, _, key, c) in Slots(lit)) frame[key] = new JsonObject { ["red"] = c.R, ["green"] = c.G, ["blue"] = c.B };
        frame["bitmap"] = new JsonArray([.. lit.Keys(22, 6).Select(c => new JsonArray(c.R, c.G, c.B))]);
        return new() { ["game"] = Game, ["event"] = Event, ["data"] = new JsonObject { ["value"] = value, ["frame"] = frame } };
    }

    // ------------------------------------------------------------------ keeping
    protected override void Send(LightColours lit, CancellationToken stop)
    {
        string address = Address(properties) ?? throw new LightsAwayException("GG's coreProps.json was not found");
        if (_registeredAt != address)
        {
            Post(address, "game_metadata", Metadata(), Wait, stop);
            Post(address, "bind_game_event", Binding(), BindWait, stop);
            _registeredAt = address;
            Log($"registered with GG at {address}");
        }
        _value = _value % 100 + 1;
        Post(address, "game_event", Colours(lit, _value), Wait, stop);
    }

    protected override bool Failed(Exception problem)
    {
        _registeredAt = null;                        // whatever went wrong, register again next time
        return problem is GameSenseException;
    }

    protected override void Release() => Tell("stop_game", properties);

    /// <summary>Takes Theme Mania out of GG's list of programs.</summary>
    public static void Remove(string? properties = null)
    {
        Tell("stop_game", properties);
        Tell("remove_game", properties);
    }

    private static void Tell(string endpoint, string? properties)
    {
        try { if (Address(properties) is { } address) Post(address, endpoint, ThisGame(), Wait, default); }
        catch (Exception e) when (e is LightsAwayException or GameSenseException) { }      // GG is not there, or does not know of us
    }
}
