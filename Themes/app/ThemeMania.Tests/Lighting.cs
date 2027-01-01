using System.Collections.Concurrent;
using System.Text.Json.Nodes;
using ThemeMania.Builder;
using ThemeMania.Builder.Lighting;

namespace ThemeMania.Tests;

/// <summary>The device lights. A server on this PC stands in for SteelSeries GG and an object for G HUB's DLL: no light changes.</summary>
public sealed class Lighting : IDisposable
{
    private static readonly LightColours Colours = new(new(255, 128, 0), new(0, 64, 255), new(16, 24, 40)), Others = new(new(0, 255, 0), new(255, 0, 0), new(32, 32, 32));

    private readonly string _folder = Directory.CreateTempSubdirectory("tm_lights_").FullName;
    private readonly List<string> _log = [];
    private FakeServer _gg;
    private bool _bound;
    private (string Endpoint, FakeServer.Reply Reply)? _refuse;
    private double _now = 1000;

    private string Properties => Path.Combine(_folder, "coreProps.json");

    public Lighting()
    {
        _gg = new(Gg);
        PointAt(_gg);
    }

    public void Dispose()
    {
        _gg.Dispose();
        Directory.Delete(_folder, recursive: true);
    }

    private void PointAt(FakeServer gg) => File.WriteAllText(Properties, $$"""{"encryptedAddress":"127.0.0.1:1","address":"127.0.0.1:{{gg.Port}}"}""");

    /// <summary>As GG does, it refuses events for a game it has not been told about.</summary>
    private FakeServer.Reply Gg(FakeServer.Request request)
    {
        string endpoint = request.Path.TrimStart('/');
        if (_refuse is { } refuse && refuse.Endpoint == endpoint) return refuse.Reply;
        if (endpoint == "bind_game_event") _bound = true;
        return endpoint == "game_event" && !_bound ? FakeServer.Json("""{"error":"That game is not registered"}""", 400) : FakeServer.Json("{}");
    }

    private string[] Sent() => [.. _gg.Requests.Select(r => r.Path.TrimStart('/'))];

    private SteelSeries Steel(LightColours? colours = null) => new(colours ?? Colours, _log.Add, Properties, () => _now);

    private static void Until(Func<bool> done) => Assert.True(SpinWait.SpinUntil(done, 10000), "it took too long");

    // ------------------------------------------------------------------ SteelSeries
    [Fact]
    public void Gg_is_found_only_on_this_pc()
    {
        Assert.Equal($"127.0.0.1:{_gg.Port}", SteelSeries.Address(Properties));
        Assert.True(SteelSeries.Answers(Properties));
        Assert.Empty(_gg.Requests);                                  // looking sends nothing
        foreach (string bad in new[] { """{"address":"example.com:80"}""", """{"address":5}""", "not json", """{"address":"127.0.0.1:x"}""", """{"address":"127.0.0.1:70000"}""", "[]" })
        {
            File.WriteAllText(Properties, bad);
            Assert.Null(SteelSeries.Address(Properties));
            Assert.False(SteelSeries.Answers(Properties));
        }
        Assert.Null(SteelSeries.Address(Path.Combine(_folder, "none.json")));
        PointAt(_gg);
        _gg.Dispose();
        Assert.False(SteelSeries.Answers(Properties));
        Assert.True(SteelSeries.Installed(Properties));              // closed, but there
    }

    [Fact]
    public void Zones_have_gamesenses_names() => Assert.Equal(["one", "twelve", "seventeen", "twenty", "twenty-four", "ninety-nine", "one-hundred", "one-hundred-three"],
        new[] { 1, 12, 17, 20, 24, 99, 100, 103 }.Select(SteelSeries.ZoneName));

    [Fact]
    public void Every_zone_is_lit_once_by_a_colour_the_event_carries()
    {
        var lit = Colours.Lit();
        var frame = SteelSeries.Colours(lit, 7)["data"]!["frame"]!.AsObject();
        var handlers = SteelSeries.Binding()["handlers"]!.AsArray().Select(h => h!.AsObject()).ToArray();
        Assert.Equal("""{"device-type":"rgb-per-key-zones","mode":"bitmap"}""", handlers[0].ToJsonString());
        var seen = new HashSet<string>();
        foreach (var h in handlers.Skip(1))
        {
            Assert.Equal("context-color", h["mode"]!.GetValue<string>());
            Assert.True(frame.ContainsKey(h["context-frame-key"]!.GetValue<string>()));
            Assert.True(seen.Add($"{h["device-type"]} {h["zone"]}"));
        }
        foreach (int n in new[] { 1, 2, 3, 5, 8, 12, 17, 24, 103 }) Assert.Equal(n, seen.Count(s => s.StartsWith($"rgb-{n}-zone ")));
        string Of(Rgb c) => $$"""{"red":{{c.R}},"green":{{c.G}},"blue":{{c.B}}}""";
        Assert.Equal((Of(lit.Primary), Of(lit.Secondary)), (frame["z12-1"]!.ToJsonString(), frame["z103-103"]!.ToJsonString()));
        var keys = frame["bitmap"]!.AsArray().Select(k => k!.ToJsonString()).ToArray();
        Assert.Equal(132, keys.Length);
        Assert.Equal(($"[{lit.Primary.R},{lit.Primary.G},{lit.Primary.B}]", $"[{lit.Secondary.R},{lit.Secondary.G},{lit.Secondary.B}]"), (keys[22], keys[43]));
        Assert.Equal(keys[22..44], keys[110..132]);                  // rows alike below the function row
        Assert.NotEqual(keys[..22], keys[22..44]);
    }

    [Fact]
    public void Lights_are_dimmed_and_a_dark_surface_glows()
    {
        Assert.Equal(new Rgb(230, 115, 0), Colours.Lit().Primary);
        Assert.Equal(new Rgb(22, 34, 56), Colours.Lit().Surface);
        Assert.Equal(new Rgb(18, 18, 18), default(LightColours).Lit().Surface);
    }

    [Fact]
    public void Gg_is_told_once_and_then_sent_the_colours_every_ten_seconds()
    {
        var keeper = Steel();
        Assert.Equal(10, keeper.Step());
        Assert.Equal(["game_metadata", "bind_game_event", "game_event"], Sent());
        Assert.All(_gg.Requests, r => Assert.Equal("application/json", r.Headers["content-type"]));
        Assert.True(JsonNode.DeepEquals(SteelSeries.Binding(), _gg.Body(1)));
        keeper.Change(Others);
        keeper.Step();
        Assert.Equal(["game_event"], Sent()[3..]);
        Assert.Equal((2, 0, 230), (_gg.Body(3)["data"]!["value"]!.GetValue<int>(), _gg.Body(3)["data"]!["frame"]!["primary"]!["red"]!.GetValue<int>(), _gg.Body(3)["data"]!["frame"]!["primary"]!["green"]!.GetValue<int>()));
        Assert.Equal("on", keeper.State);
    }

    [Fact]
    public void A_restarted_gg_is_told_again_at_its_new_address()
    {
        var keeper = Steel();
        keeper.Step();
        _gg.Dispose();
        Assert.Equal(10, keeper.Step());
        Assert.Equal("waiting", keeper.State);
        _bound = false;
        PointAt(_gg = new(Gg));
        keeper.Step();
        Assert.Equal(["game_metadata", "bind_game_event", "game_event"], Sent());
        _bound = false;                                              // taken out in GG's own window
        keeper.Step();
        Assert.Equal("refused", keeper.State);
        keeper.Step();
        Assert.Equal(["game_metadata", "bind_game_event", "game_event"], Sent()[^3..]);
        Assert.Equal("on", keeper.State);
    }

    [Fact]
    public void While_gg_is_away_it_asks_less_and_less_often_and_says_so_once()
    {
        File.Delete(Properties);
        var keeper = Steel();
        Assert.Equal([10, 20, 40, 60, 60, 60], Enumerable.Range(0, 6).Select(_ => keeper.Step()));
        Assert.Single(_log);
        PointAt(_gg);
        Assert.Equal(10, keeper.Step());
        Assert.Equal(("on", ""), (keeper.State, keeper.LastError));
    }

    [Fact]
    public void What_gg_refuses_is_said_in_its_words()
    {
        _refuse = ("bind_game_event", FakeServer.Json("""{"error":"Too many games registered recently"}""", 400));
        var keeper = Steel();
        Assert.Equal(10, keeper.Step());
        Assert.Equal("refused", keeper.State);
        Assert.Contains("Too many games", keeper.LastError);
        Assert.DoesNotContain("game_event", Sent());
    }

    [Fact]
    public void Stopping_gives_the_lights_back()
    {
        var keeper = Steel();
        keeper.Start();
        Until(() => keeper.State == "on");
        keeper.Change(Others);                                       // sent at once, not ten seconds later
        Until(() => Sent().Count(s => s == "game_event") == 2);
        Assert.True(keeper.Stop());
        Assert.Equal(("stop_game", """{"game":"THEME_MANIA"}"""), (Sent()[^1], _gg.Requests[^1].Body!.ToJsonString()));
        Assert.Equal(("stopped", false), (keeper.State, keeper.Running));
        SteelSeries.Remove(Properties);
        Assert.Equal(["stop_game", "remove_game"], Sent()[^2..]);
        File.Delete(Properties);
        SteelSeries.Remove(Properties);                              // no GG: no complaint
    }

    [Fact]
    public void Stopping_does_not_wait_for_a_gg_that_says_nothing()
    {
        _refuse = ("game_metadata", FakeServer.Json("{}") with { Delay = 3000 });
        var keeper = Steel();
        keeper.Start();
        Until(() => Sent().Length == 1);
        var clock = System.Diagnostics.Stopwatch.StartNew();
        Assert.True(keeper.Stop());
        Assert.True(clock.ElapsedMilliseconds < 1800, $"it took {clock.ElapsedMilliseconds} ms");
    }

    // ------------------------------------------------------------------ Logitech
    private sealed class FakeHub : ILogitechSdk
    {
        public ConcurrentQueue<string> Calls { get; } = new();
        public HashSet<int> Threads { get; } = [];
        public bool Accepts { get; set; } = true;
        public bool Lights { get; set; } = true;
        public ManualResetEventSlim? Hangs { get; set; }

        private bool Note(string call, bool answer = true)
        {
            Calls.Enqueue(call);
            lock (Threads) Threads.Add(Environment.CurrentManagedThreadId);
            return answer;
        }

        public bool Take(string name) => Note("take " + name, Accepts);
        public void Target(int devices) => Note("target " + devices);
        public void SaveCurrent() => Note("save");
        public bool Light(int red, int green, int blue)
        {
            Hangs?.Wait();
            return Note($"light {red} {green} {blue}", Lights);
        }
        public void LightKeys(byte[] picture) => Note($"keys {picture.Length}");
        public bool LightZone(int device, int zone, int red, int green, int blue) => Note($"zone {device}.{zone} {red} {green} {blue}", zone < 2);
        public void Restore() => Note("restore");
        public void Shutdown() => Note("shutdown");
    }

    private readonly FakeHub _hub = new();
    private bool _hubRuns = true;
    private static readonly string[] Taken = ["take Theme Mania", "target 7", "save"],
        Send = ["target 7", "light 90 45 0", "target 4", "keys 504", "target 7", "zone 3.1 90 45 0", "zone 3.0 0 23 90", "zone 3.2 0 23 90"];

    private Logitech Hub() => new(Colours, _log.Add, () => _hub, () => _hubRuns, settle: 0, () => _now);

    [Fact]
    public void G_hubs_dll_is_taken_only_from_a_full_path()
    {
        string registered = Path.Combine(_folder, "registered.dll"), usual = Path.Combine(_folder, "usual.dll"), text = Path.Combine(_folder, "x.txt");
        foreach (string file in new[] { registered, usual, text }) File.WriteAllText(file, "");
        Assert.Equal(registered, Logitech.Find(registered, [usual]));
        Assert.Equal(usual, Logitech.Find(null, [usual]));
        Assert.Equal(usual, Logitech.Find(Path.Combine(_folder, "gone.dll"), [usual]));
        Assert.Null(Logitech.Find("registered.dll", []));
        Assert.Null(Logitech.Find(text, []));
    }

    [Fact]
    public void Keys_are_four_bytes_with_blue_first()
    {
        var lit = Colours.Lit();
        byte[] keys = Logitech.Keys(lit);
        Assert.Equal(21 * 6 * 4, keys.Length);
        Assert.Equal([(byte)lit.Primary.B, (byte)lit.Primary.G, (byte)lit.Primary.R, 255], keys[(21 * 4)..(21 * 4 + 4)]);
        Assert.Equal([(byte)lit.Secondary.B, (byte)lit.Secondary.G, (byte)lit.Secondary.R, 255], keys[^4..]);
        Assert.Equal([0, 0, 50, 100, 100], new[] { 0, 1, 128, 254, 255 }.Select(Logitech.Percent));
    }

    [Fact]
    public void G_hub_is_taken_once_and_afresh_when_it_stops_answering()
    {
        var keeper = Hub();
        Assert.Equal(10, keeper.Step());
        keeper.Step();
        Assert.Equal([.. Taken, .. Send, .. Send], _hub.Calls);
        _hub.Lights = false;
        Assert.Equal(10, keeper.Step());
        Assert.Equal(("refused", "shutdown"), (keeper.State, _hub.Calls.Last()));
        Assert.DoesNotContain("restore", _hub.Calls);
        _hub.Lights = true;
        _hub.Calls.Clear();
        keeper.Step();
        Assert.Equal([.. Taken, .. Send], _hub.Calls);
        Assert.Equal("on", keeper.State);
    }

    [Fact]
    public void While_g_hub_is_closed_it_waits_quietly()
    {
        (_hub.Accepts, _hubRuns) = (false, false);
        var keeper = Hub();
        Assert.Equal([10, 20, 40, 60], Enumerable.Range(0, 4).Select(_ => keeper.Step()));
        Assert.Equal(("waiting", 1), (keeper.State, _log.Count));
        Assert.Equal(Enumerable.Repeat(Taken[0], 4), _hub.Calls);    // nothing else is asked of it, no shutdown either
    }

    [Fact]
    public void Every_call_to_g_hub_is_made_on_one_thread_and_one_that_hangs_is_left()
    {
        var keeper = Hub();
        keeper.Start();
        Until(() => keeper.State == "on");
        Assert.True(keeper.Stop());
        Assert.Equal(["restore", "shutdown"], _hub.Calls.TakeLast(2));
        Assert.Single(_hub.Threads);

        using var hang = new ManualResetEventSlim();
        _hub.Hangs = hang;
        keeper = Hub();
        keeper.Start();
        Until(() => _hub.Calls.Last() == "target 7");
        Assert.False(keeper.Stop(0.2));
        hang.Set();
        Until(() => !keeper.Running);
    }

    // ------------------------------------------------------------------ both
    private sealed class FakeKeeper(LightColours colours, ConcurrentQueue<string> said) : Keeper("fake", colours, _ => { }, null)
    {
        protected override void Send(LightColours lit, CancellationToken stop) => said.Enqueue("send " + lit.Primary.Hex());
        protected override bool Failed(Exception problem) => false;
        protected override void Release() => said.Enqueue("release");
    }

    [Fact]
    public void One_make_failing_does_not_stop_the_next()
    {
        var said = new ConcurrentQueue<string>();
        using var lights = new Lights(_log.Add,
            new("Away", () => false, () => false, _ => throw new InvalidOperationException()),
            new("Broken", () => true, () => throw new IOException("no"), _ => throw new InvalidOperationException("broken")),
            new("Works", () => true, () => true, c => new FakeKeeper(c, said), () => said.Enqueue("remove")));
        Assert.Equal("""{"state":"stopped","makes":{"Away":null,"Broken":null,"Works":null}}""", lights.Report().ToJsonString());
        Assert.True(lights.There());
        lights.Apply(Colours);
        Until(() => lights.Report()["makes"]!["Works"]!.GetValue<string>() == "on");
        Assert.Equal("""{"state":"on","makes":{"Away":"absent","Broken":"error","Works":"on"}}""", lights.Report().ToJsonString());
        lights.Apply(Others);                                        // the same Keeper goes on
        Until(() => said.Count == 2);
        lights.Stop(remove: true);
        Assert.Equal(["send #E67300", "send #00E600", "release", "remove"], said);
        Assert.Equal("""{"state":"stopped","makes":{"Away":"stopped","Broken":"stopped","Works":"stopped"}}""", lights.Report().ToJsonString());
        lights.Apply(Colours);                                       // and they can be lit again
        Until(() => said.Count == 5);
    }
}
