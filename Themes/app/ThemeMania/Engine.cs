using System.Globalization;
using System.Text.Json;
using System.Text.Json.Nodes;
using Mania.Common.Ai;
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

/// <summary>What the app asks of the theme engine. The tests stand in for it.</summary>
public interface IEngine
{
    /// <summary>
    /// Asks the engine something and waits for the answer. Events raised meanwhile, and the answer, arrive where the call was
    /// made from (the interface's thread). Cancelling asks the engine to stop; the call then ends as cancelled.
    /// </summary>
    Task<JsonNode?> Ask(string call, object? args = null, Action<string, JsonObject>? happened = null, CancellationToken cancel = default);
}

/// <summary>
/// Theme Mania's engine (<see cref="Calls"/>), answering each call on a thread of its own, so that a slow answer never holds up
/// another. Only the sound scripts are Python, which the package carries as python\ThemeManiaEngine.exe.
/// </summary>
public sealed class Engine : IEngine, IDisposable
{
    private readonly Calls _calls;
    private readonly CancellationTokenSource _ending = new();
    private int _running;

    public Engine(string library) : this(new Calls(new ThemeLibrary(library), Packaged is { } exe ? new Python(exe, "--run-script") : new Python(OwnPython), Log.Write)) { }

    internal Engine(Calls calls) => _calls = calls;

    /// <summary>The packaged Python; null when the app runs from the repository, where the PC's own runs the scripts.</summary>
    public static string? Packaged => Path.Combine(Paths.Program, "python", "ThemeManiaEngine.exe") is var exe && File.Exists(exe) ? exe : null;

    private static string OwnPython => Environment.GetEnvironmentVariable("THEME_MANIA_PYTHON") is { Length: > 0 } named ? named : OperatingSystem.IsWindows() ? "python" : "python3";

    /// <summary>Arguments and answers are plain JSON. What a call says meanwhile, and its answer, arrive where the call was made from.</summary>
    public async Task<JsonNode?> Ask(string call, object? args = null, Action<string, JsonObject>? happened = null, CancellationToken cancel = default)
    {
        cancel.ThrowIfCancellationRequested();
        if (_ending.IsCancellationRequested) throw new EngineException("other", "Theme Mania is closing.");
        if (!_calls.Has(call)) throw new EngineException("other", $"the engine has no call named {call}");
        var given = JsonSerializer.SerializeToNode(args ?? new { })!.AsObject();
        var home = SynchronizationContext.Current;
        void Tell(string name, JsonObject data)
        {
            if (happened == null) return;
            var copy = JsonNode.Parse(data.ToJsonString())!.AsObject();
            if (home != null) home.Post(_ => happened(name, copy), null);
            else happened(name, copy);
        }
        using var stop = CancellationTokenSource.CreateLinkedTokenSource(cancel, _ending.Token);
        Interlocked.Increment(ref _running);
        try
        {
            return await Task.Factory.StartNew(() =>
            {
                try
                {
                    CultureInfo.CurrentCulture = CultureInfo.InvariantCulture;               // the engine writes numbers for programs to read, whatever this PC's language
                    return _calls.Answer(call, given, Tell, stop.Token) is { } answer ? JsonNode.Parse(answer.ToJsonString()) : null;
                }
                finally { Interlocked.Decrement(ref _running); }
            }, CancellationToken.None, TaskCreationOptions.LongRunning, TaskScheduler.Default);
        }
        catch (ThemeException e) { throw new EngineException("theme", e.Message); }
        catch (AiChatException e) { throw new EngineException("ai", e.Message); }
        catch (Exception e) when (e is not (OperationCanceledException or EngineException))
        {
            Log.Write($"{call}: {e}");
            throw new EngineException("other", e.Message);
        }
    }

    /// <summary>Keeps the Ollama the Mania programs share running while the app is open, when it is the chosen AI.</summary>
    public void KeepOllama() => _calls.KeepOllama();

    /// <summary>Stops what is still going on, such as a download, then gives the lights back and stops what was started. Waits a while for that.</summary>
    public void Dispose()
    {
        if (_ending.IsCancellationRequested) return;
        _ending.Cancel();
        SpinWait.SpinUntil(() => Volatile.Read(ref _running) == 0, TimeSpan.FromSeconds(5));
        Task.Run(_calls.Dispose).Wait(TimeSpan.FromSeconds(10));
    }
}
