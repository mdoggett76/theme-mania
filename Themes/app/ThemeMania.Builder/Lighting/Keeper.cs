namespace ThemeMania.Builder.Lighting;

/// <summary>The maker's program is not installed, not running, or did not answer.</summary>
public sealed class LightsAwayException(string message) : Exception(message);

/// <summary>
/// Keeps one make's devices in a theme's colours for as long as it runs. The lighting belongs to the program that sends it, so a
/// thread sends the colours every ten seconds. While the maker's program is away, or refuses, it tries again quietly at growing
/// intervals (10, 20, 40, then every 60 seconds). Stopping gives the devices back to the user's own lighting: nothing is ever
/// written to the devices or to the user's lighting profiles.
///
/// Everything a make is sent, the giving back included, is sent from this one thread.
/// </summary>
public abstract class Keeper
{
    private const double Interval = 10, LongestWait = 60;          // seconds

    private readonly Thread _thread;
    private readonly AutoResetEvent _changed = new(false);
    private readonly CancellationTokenSource _stop = new();
    private readonly Func<double> _clock;
    private readonly Lock _gate = new();
    private LightColours _colours;
    private int _failures;

    /// <param name="clock">the time in seconds; the tests have their own</param>
    protected Keeper(string name, LightColours colours, Action<string> log, Func<double>? clock)
    {
        (_colours, Log, _clock) = (colours.Lit(), text => log($"lighting ({name}): {text}"), clock ?? (() => Environment.TickCount64 / 1000.0));
        _thread = new(Run) { IsBackground = true, Name = "lights: " + name };
    }

    protected Action<string> Log { get; }

    /// <summary>"starting", "on", "waiting" (the maker's program is not running), "refused" or "stopped".</summary>
    public string State { get; private set; } = "starting";
    public string LastError { get; private set; } = "";
    public bool Running => _thread.IsAlive;

    /// <summary>Sends the colours once, first taking the lights if they are not yet held. Throws when that does not work.</summary>
    protected abstract void Send(LightColours lit, CancellationToken stop);

    /// <summary>Puts things right for the next try after one that failed.</summary>
    /// <returns>whether the maker's program is there, and so refused</returns>
    protected abstract bool Failed(Exception problem);

    /// <summary>Gives the lights back to the user's own lighting.</summary>
    protected abstract void Release();

    public void Start() => _thread.Start();

    /// <summary>Another theme: its colours are sent straight away.</summary>
    public void Change(LightColours colours)
    {
        lock (_gate) _colours = colours.Lit();
        _changed.Set();
    }

    /// <summary>One send. Returns how many seconds to wait before the next.</summary>
    public double Step()
    {
        double started = _clock();
        LightColours lit;
        lock (_gate) lit = _colours;
        try { Send(lit, _stop.Token); }
        catch (Exception e) when (!_stop.IsCancellationRequested)
        {
            _failures++;
            string state = Failed(e) ? "refused" : "waiting";
            if (state != State || e.Message != LastError) Log(e.Message);              // said once, not every time
            (State, LastError) = (state, e.Message);
            return Math.Min(Interval * Math.Pow(2, Math.Min(_failures - 1, 10)), LongestWait);
        }
        (_failures, State, LastError) = (0, "on", "");
        return Math.Max(0, started + Interval - _clock());
    }

    private void Run()
    {
        try
        {
            while (!_stop.IsCancellationRequested)
            {
                double wait = Step();
                if (!_stop.IsCancellationRequested) _changed.WaitOne(TimeSpan.FromSeconds(wait));
            }
        }
        catch (Exception) when (_stop.IsCancellationRequested) { }                     // a send cut short by the stop
        try { Release(); }
        catch (Exception e) { Log(e.Message); }
        State = "stopped";
    }

    /// <summary>
    /// Ends it and waits for the lights to be given back. False when the maker's program did not answer in time; the lights then
    /// come back when Theme Mania ends.
    /// </summary>
    public bool Stop(double seconds = 5)
    {
        _stop.Cancel();
        _changed.Set();
        if (_thread.ThreadState.HasFlag(ThreadState.Unstarted)) return true;
        return _thread.Join(TimeSpan.FromSeconds(seconds));
    }
}
