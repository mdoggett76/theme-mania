using System.Collections.Concurrent;
using System.Text.Json.Nodes;

namespace ThemeMania.Builder.Lighting;

/// <summary>A make of devices whose lights can follow the theme.</summary>
/// <param name="Installed">its program is on this PC; it may be closed, and the Keeper then waits for it</param>
/// <param name="Answers">its program can be asked now</param>
/// <param name="Remove">takes Theme Mania out of its program's list, where there is one</param>
public sealed record LightMake(string Name, Func<bool> Installed, Func<bool> Answers, Func<LightColours, Keeper> Keep, Action? Remove = null)
{
    public static LightMake[] All(Action<string> log) =>
    [
        new("SteelSeries", () => SteelSeries.Installed(), () => SteelSeries.Answers(), colours => new SteelSeries(colours, log), () => SteelSeries.Remove()),
        new("Logitech", () => Logitech.Find() != null, () => Logitech.Find() != null, colours => new Logitech(colours, log)),
    ];
}

/// <summary>
/// The lights of every make on this PC, which follow the theme only while the program runs: that is how both makers' programs work.
/// One make failing does not stop the next.
/// </summary>
public sealed class Lights(Action<string> log, params LightMake[] makes) : IDisposable
{
    private readonly Lock _one = new();                                                // one thing at a time
    private readonly ConcurrentDictionary<string, Keeper> _keepers = new();            // asked for their state while lights are being stopped
    private readonly ConcurrentDictionary<string, string> _states = new();             // of a make that has no Keeper
    private volatile string _state = "stopped";

    /// <summary>Is any lighting this program can match on this PC?</summary>
    public bool There() => makes.Any(make => Ask(make, make.Answers));

    private bool Ask(LightMake make, Func<bool> question)
    {
        try { return question(); }
        catch (Exception e)
        {
            log($"lighting ({make.Name}): {e}");
            return false;
        }
    }

    public void Apply(LightColours colours)
    {
        lock (_one)
        {
            _state = "on";
            foreach (var make in makes)
            {
                if (!_keepers.ContainsKey(make.Name) && !Ask(make, make.Installed))
                {
                    _states[make.Name] = "absent";
                    continue;
                }
                try
                {
                    if (_keepers.TryGetValue(make.Name, out var keeper) && keeper.Running) keeper.Change(colours);
                    else
                    {
                        _keepers[make.Name] = keeper = make.Keep(colours);
                        keeper.Start();
                    }
                }
                catch (Exception e)
                {
                    log($"lighting ({make.Name}): {e}");
                    _states[make.Name] = "error";
                }
            }
        }
    }

    /// <summary>Gives every make's lights back to the user's own lighting.</summary>
    /// <param name="remove">also leave the makers' lists of programs</param>
    public void Stop(bool remove = false)
    {
        lock (_one)
        {
            if (_state == "stopped" && !remove) return;
            _state = "stopped";
            var ending = _keepers.Values.ToArray();
            _keepers.Clear();
            foreach (var make in makes) _states[make.Name] = "stopped";
            Parallel.ForEach(ending, keeper => { if (!keeper.Stop()) log("lighting: a maker's program did not answer in time; the lights come back when Theme Mania ends"); });
            foreach (var make in makes.Where(m => remove && m.Remove != null))
                Ask(make, () => { make.Remove!(); return true; });
        }
    }

    /// <summary>"state": "on" or "stopped"; "makes": each make's own state, null for one never asked.</summary>
    public JsonObject Report()
    {
        var made = new JsonObject();
        foreach (var make in makes) made[make.Name] = _keepers.TryGetValue(make.Name, out var keeper) ? keeper.State : _states.GetValueOrDefault(make.Name);
        return new() { ["state"] = _state, ["makes"] = made };
    }

    public void Dispose() => Stop();
}
