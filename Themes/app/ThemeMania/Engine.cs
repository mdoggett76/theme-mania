using System.Collections.Concurrent;
using System.Diagnostics;
using System.Globalization;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using ThemeMania.Builder.Creator;
using ThemeMania.Builder.Library;

namespace ThemeMania;

/// <summary>The engine could not do what was asked.</summary>
/// <param name="kind">"theme" and "ai": the message is plain English for the user. "other": something unexpected.</param>
public sealed class EngineException(string kind, string message) : Exception(message)
{
    public string Kind { get; } = kind;

    /// <summary>The message is written for the user.</summary>
    public bool IsPlain => Kind is "theme" or "ai";

    /// <summary>What to show: the message itself, or the same with a few words before it when it is not plain English.</summary>
    public string Words => IsPlain ? Message : $"Something went wrong: {Message}";
}

/// <summary>What the app asks of the theme engine and of its Python side. The tests stand in for it.</summary>
public interface IEngine
{
    /// <summary>
    /// Asks the engine something and waits for the answer. Events raised meanwhile, and the answer, arrive where the call was
    /// made from (the interface's thread). Cancelling asks the engine to stop; the call then ends as cancelled.
    /// </summary>
    Task<JsonNode?> Ask(string call, object? args = null, Action<string, JsonObject>? happened = null, CancellationToken cancel = default);
}

/// <summary>
/// Theme Mania's engine. Themes, their previews and the catalogue are answered here, in this program (<see cref="Calls"/>), each
/// call on a thread of its own. The rest is Python (installer/engine_host.py): the AI, the device lighting and downloads. That
/// runs as a process of its own with no window, started when it is first needed, and is spoken to in lines of JSON. When the
/// app goes, however it goes, its input closes and it ends by itself.
/// </summary>
public sealed class Engine(string library) : IEngine, IDisposable
{
    private sealed record Waiting(TaskCompletionSource<JsonNode?> Answer, Action<string, JsonObject>? Happened, SynchronizationContext? Home);

    private readonly Lock _gate = new();
    private readonly ConcurrentDictionary<long, Waiting> _waiting = new();
    private Process? _process;
    private long _last;
    private bool _ended;
    private Calls? _calls;

    /// <summary>The packaged engine; null when the app runs from the repository, where Python itself runs the script.</summary>
    public static string? Packaged => Path.Combine(Paths.Program, "python", "ThemeManiaEngine.exe") is var exe && File.Exists(exe) ? exe : null;

    private static string OwnPython => Environment.GetEnvironmentVariable("THEME_MANIA_PYTHON") is { Length: > 0 } named ? named : OperatingSystem.IsWindows() ? "python" : "python3";

    private ProcessStartInfo StartInfo()
    {
        var start = new ProcessStartInfo
        {
            UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = library,
            RedirectStandardInput = true, RedirectStandardOutput = true, RedirectStandardError = true,
            StandardInputEncoding = new UTF8Encoding(false), StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8,
        };
        if (Packaged is { } exe) start.FileName = exe;
        else
        {
            start.FileName = OwnPython;
            start.ArgumentList.Add(Environment.GetEnvironmentVariable("THEME_MANIA_ENGINE") is { Length: > 0 } script ? script
                : Path.Combine(library, "installer", "engine_host.py"));
        }
        start.ArgumentList.Add("--serve");
        start.Environment["THEME_MANIA_LIBRARY"] = library;
        return start;
    }

    private Process Running()
    {
        lock (_gate)
        {
            if (_ended) throw new EngineException("other", "Theme Mania is closing.");
            if (_process is { HasExited: false } now) return now;
            Process process;
            try { process = Process.Start(StartInfo())!; }
            catch (Exception e) when (e is System.ComponentModel.Win32Exception or IOException)
            {
                throw new EngineException("other", $"Theme Mania's engine could not be started ({e.Message}).");
            }
            _process = process;
            process.ErrorDataReceived += (_, line) => { if (line.Data is { } text) Log.Write(text); };
            process.BeginErrorReadLine();
            new Thread(() => Listen(process)) { IsBackground = true, Name = "engine" }.Start();
            return process;
        }
    }

    private void Listen(Process process)
    {
        try
        {
            while (process.StandardOutput.ReadLine() is { } line)
            {
                JsonObject message;
                try { message = JsonNode.Parse(line)!.AsObject(); }
                catch (Exception e) when (e is JsonException or InvalidOperationException) { Log.Write("engine: " + line); continue; }
                long id = message["id"]!.GetValue<long>();
                if (message["event"] is { } name)
                {
                    if (_waiting.TryGetValue(id, out var asked) && asked.Happened is { } happened)
                    {
                        var data = message["data"] as JsonObject ?? new JsonObject();
                        if (asked.Home is { } home) home.Post(_ => happened(name.GetValue<string>(), data), null);
                        else happened(name.GetValue<string>(), data);
                    }
                    continue;
                }
                if (!_waiting.TryRemove(id, out var done)) continue;
                if (message["error"] is not JsonObject error) done.Answer.TrySetResult(message["result"]);
                else if (error["kind"]?.GetValue<string>() is "cancelled") done.Answer.TrySetCanceled();
                else done.Answer.TrySetException(new EngineException(error["kind"]!.GetValue<string>(), error["message"]!.GetValue<string>()));
            }
        }
        catch (Exception e) when (e is IOException or ObjectDisposedException or InvalidOperationException) { }
        lock (_gate)
        {
            if (_process != process) return;
            _process = null;
            foreach (long id in _waiting.Keys)
                if (_waiting.TryRemove(id, out var left))
                    left.Answer.TrySetException(new EngineException("other", "Theme Mania's engine stopped. The details are in ThemeMania.log."));
        }
    }

    public Task<JsonNode?> Ask(string call, object? args = null, Action<string, JsonObject>? happened = null, CancellationToken cancel = default)
    {
        var given = args as JsonObject ?? JsonSerializer.SerializeToNode(args ?? new { })!.AsObject();
        _calls ??= new(new ThemeLibrary(library), Packaged is { } exe ? new Python(exe, "--run-script") : new Python(OwnPython), AskPython);
        return _calls.Has(call) ? Answer(_calls, call, given, happened, cancel) : AskPython(call, given, happened, cancel);
    }

    /// <summary>Answers a call in this program. What it says meanwhile and its answer arrive as Python's do: plain JSON, where the call was made from.</summary>
    private static async Task<JsonNode?> Answer(Calls calls, string call, JsonObject args, Action<string, JsonObject>? happened, CancellationToken cancel)
    {
        cancel.ThrowIfCancellationRequested();
        var home = SynchronizationContext.Current;
        void Tell(string name, JsonObject data)
        {
            if (happened == null) return;
            var copy = JsonNode.Parse(data.ToJsonString())!.AsObject();
            if (home != null) home.Post(_ => happened(name, copy), null);
            else happened(name, copy);
        }
        try
        {
            return await Task.Factory.StartNew(() =>
            {
                CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;                   // the engine writes numbers for programs to read, whatever this PC's language
                return calls.Answer(call, args, Tell, cancel) is { } answer ? JsonNode.Parse(answer.ToJsonString()) : null;
            }, CancellationToken.None, TaskCreationOptions.LongRunning, TaskScheduler.Default);
        }
        catch (ThemeException e) { throw new EngineException("theme", e.Message); }
        catch (Exception e) when (e is not (OperationCanceledException or EngineException))
        {
            Log.Write($"{call}: {e}");
            throw new EngineException("other", e.Message);
        }
    }

    private async Task<JsonNode?> AskPython(string call, JsonObject args, Action<string, JsonObject>? happened, CancellationToken cancel)
    {
        cancel.ThrowIfCancellationRequested();
        long id = Interlocked.Increment(ref _last);
        var answer = new TaskCompletionSource<JsonNode?>(TaskCreationOptions.RunContinuationsAsynchronously);
        // Its answer is waited for on the thread that asked, after every event that came before it.
        var home = SynchronizationContext.Current;
        await Task.Run(() =>
        {
            var process = Running();
            _waiting[id] = new Waiting(answer, happened, home);
            Say(process, new JsonObject { ["id"] = id, ["call"] = call, ["args"] = args });
            if (process.HasExited && _waiting.TryRemove(id, out _))
                answer.TrySetException(new EngineException("other", "Theme Mania's engine stopped. The details are in ThemeMania.log."));
        }, CancellationToken.None);
        await using var stop = cancel.Register(() =>
        {
            if (_process is { } process) Say(process, new JsonObject { ["cancel"] = id });
        });
        return await answer.Task;
    }

    private void Say(Process process, JsonObject message)
    {
        lock (_gate)
        {
            try
            {
                process.StandardInput.WriteLine(message.ToJsonString());
                process.StandardInput.Flush();
            }
            catch (Exception e) when (e is IOException or ObjectDisposedException or InvalidOperationException) { Log.Write("engine: " + e.Message); }
        }
    }

    /// <summary>Lets the engine finish: it gives the lights back and stops what it started. Waits a while for that.</summary>
    public void Dispose()
    {
        Process? process;
        lock (_gate)
        {
            _ended = true;
            process = _process;
            try { process?.StandardInput.Close(); }
            catch (Exception e) when (e is IOException or InvalidOperationException) { }
        }
        try
        {
            if (process != null && !process.WaitForExit(15_000)) process.Kill(entireProcessTree: true);
        }
        catch (Exception e) when (e is InvalidOperationException or System.ComponentModel.Win32Exception) { }
    }
}
