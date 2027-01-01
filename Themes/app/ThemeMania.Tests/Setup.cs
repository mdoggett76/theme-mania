using System.Text;
using System.Text.Json.Nodes;
using ThemeMania.Builder;
using ThemeMania.Builder.Setup;

namespace ThemeMania.Tests;

/// <summary>
/// Small pieces of putting a theme in place. The parts as a whole are tested against made-up folders by
/// engine\test_app_install.py and engine\test_win_install.py.
/// </summary>
public class Setup
{
    private const string Key = "workbench.colorTheme";

    [Fact]
    public void A_setting_is_replaced_and_everything_else_is_kept()
    {
        const string was = "{\r\n  // mine\r\n  \"editor.fontSize\": 14, /* \"workbench.colorTheme\": 1 */\r\n  \"workbench.colorTheme\": \"Default Dark+\",\r\n}\r\n";
        string now = JsonComments.Set(was, Key, "Theme Mania X");
        Assert.Equal(was.Replace("Default Dark+", "Theme Mania X"), now);
        Assert.Equal("Theme Mania X", JsonComments.Get(now, Key)!.GetValue<string>());
        Assert.Equal(14, JsonComments.Get(now, "editor.fontSize")!.GetValue<int>());
        Assert.Equal("{\"a\":true,\"b\":\"T\",\"c\":null,}", JsonComments.Set("{\"a\":true,\"b\":12,\"c\":null,}", "b", "T"));
    }

    [Theory]
    [InlineData("", "{\n    \"k\": \"v\"\n}\n")]
    [InlineData("{}", "{\n    \"k\": \"v\"\n}")]
    [InlineData("{\n}\n", "{\n    \"k\": \"v\"\n}\n")]
    [InlineData("{\r\n  // only this\r\n  \"a\": 1\r\n}\r\n", "{\r\n  \"k\": \"v\",\r\n  // only this\r\n  \"a\": 1\r\n}\r\n")]
    public void A_setting_that_is_not_there_is_added(string was, string now) => Assert.Equal(now, JsonComments.Set(was, "k", "v"));

    [Fact]
    public void A_nested_key_of_the_same_name_is_not_touched()
    {
        string now = JsonComments.Set("{ \"[python]\": { \"workbench.colorTheme\": \"inner\" }, \"x\": \"\\\"workbench.colorTheme\\\": 1\" }", Key, "T");
        Assert.Contains("\"inner\"", now);
        Assert.Equal("T", JsonComments.Get(now, Key)!.GetValue<string>());
        Assert.Equal(2, now.Split("\"T\"").Length);
    }

    [Theory]
    [InlineData("[1,2]")]
    [InlineData("hello")]
    [InlineData("{ \"a\" 1 }")]
    [InlineData("{ \"a\": 1")]
    public void Settings_that_cannot_be_read_are_refused(string bad) => Assert.Throws<FormatException>(() => JsonComments.Set(bad, "k", "v"));

    [Fact]
    public void A_settings_file_turns_back_into_the_same_bytes()
    {
        byte[] plain = [.. "{\"é\": \"😀"u8, 0xFF, 0xE9, 0xED, 0xA0, 0x80, 0xE2, 0x82, .. "\"}\r\n"u8];
        foreach (byte[] file in new[] { plain, [0xEF, 0xBB, 0xBF, .. plain], [] }) Assert.Equal(file, SettingsText.Decode(file).Encode());
    }

    [Theory]
    [InlineData(@"C:\Users\me\AppData\Local\ThemeMania\Screensaver\ThemeMania.scr", true)]
    [InlineData(@"C:\Users\ME\APPDAT~1\Local\THEMEM~1\SCREEN~1\THEMEM~1.SCR", true)]
    [InlineData(@"C:\Windows\system32\Mystify.scr", false)]
    [InlineData("", false)]
    [InlineData(null, false)]
    public void It_knows_its_own_screensaver(string? value, bool ours) => Assert.Equal(ours, DesktopParts.IsOurs(value));

    [Fact]
    public void The_lock_screen_picture_is_the_smallest_that_covers_the_screen()
    {
        DesktopParts.Picture[] two = [new("b", 3840, 2160), new("a", 2560, 1440)];
        Assert.Equal("a", DesktopParts.Pick(two, (2560, 1440))!.File);
        Assert.Equal("b", DesktopParts.Pick(two, (2561, 1440))!.File);
        Assert.Equal("b", DesktopParts.Pick(two, (7680, 4320))!.File);
        Assert.Null(DesktopParts.Pick([], (1, 1)));
    }

    [Fact]
    public void A_wait_is_said_in_minutes() =>
        Assert.Equal(["10 minutes", "1 minute", "1.5 minutes"], new[] { 600, 60, 90 }.Select(DesktopParts.Minutes));

    [Fact]
    public void The_screensaver_delay_is_changed_by_itself()
    {
        string folder = Directory.CreateTempSubdirectory("tm_delay_").FullName;
        try
        {
            var windows = new FileDesktop(Path.Combine(folder, "windows.json"));
            Assert.Equal(new ScreensaverDelay(false, null, false, false), DesktopParts.Delay(windows));
            windows.Set("SCRNSAVE.EXE", @"C:\x\ThemeMania.scr");
            DesktopParts.SetDelay(windows, 25);
            Assert.Equal("1500", windows.Get("ScreenSaveTimeOut"));
            Assert.Equal(new ScreensaverDelay(true, 25, false, false), DesktopParts.Delay(windows));
            DesktopParts.SetDelay(windows, 0);
            Assert.Equal(new ScreensaverDelay(true, 25, true, false), DesktopParts.Delay(windows));
            DesktopParts.SetDelay(windows, 3);
            Assert.Equal(new ScreensaverDelay(true, 3, false, false), DesktopParts.Delay(windows));
        }
        finally { Directory.Delete(folder, recursive: true); }
    }

    [Theory]
    [InlineData("Screensaver", 0, "-ScreensaverDelay never")]
    [InlineData("Screensaver", 30, "-ScreensaverDelay 30")]
    [InlineData("Screensaver", null, "")]
    [InlineData("Steam", 30, "")]
    public void The_screensaver_delay_goes_to_the_setup(string part, int? minutes, string expected) =>
        Assert.Equal($"-Theme aqua -NoElevate -Only {part} {expected}".Trim(), string.Join(' ', Pc.ApplyArguments("aqua", [part], false, minutes, false)));

    [Fact]
    public void Windows_terminal_gets_the_theme_and_keeps_the_rest()
    {
        string folder = Directory.CreateTempSubdirectory("tm_terminal_").FullName;
        try
        {
            var kept = JsonNode.Parse(File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "Python-output.json")))!;
            string from = Path.Combine(folder, "in.json"), to = Path.Combine(folder, "out.json");
            File.WriteAllText(Path.Combine(folder, "palette.json"), kept["aqua"]!["palette"]!.ToJsonString());
            File.WriteAllText(from, """{"profiles":{"list":[{"name":"Zoë"}],"defaults":{"historySize":5}},"schemes":[{"name":"Aqua","old":1},{"name":"Other"}],"copyOnSelect":true}""");
            Assert.Equal(0, Builder.Program.Run(["terminal", folder, from, to], _ => { }));
            var now = JsonNode.Parse(File.ReadAllText(to, Encoding.UTF8))!;
            Assert.Equal("Zoë", now["profiles"]!["list"]![0]!["name"]!.GetValue<string>());
            Assert.Equal(5, now["profiles"]!["defaults"]!["historySize"]!.GetValue<int>());
            Assert.Equal("Aqua", now["profiles"]!["defaults"]!["colorScheme"]!.GetValue<string>());
            Assert.True(now["copyOnSelect"]!.GetValue<bool>());
            Assert.Equal(["Other", "Aqua"], now["schemes"]!.AsArray().Select(s => s!["name"]!.GetValue<string>()));
            Assert.Null(now["schemes"]!.AsArray().Single(s => s!["name"]!.GetValue<string>() == "Aqua")!["old"]);
        }
        finally { Directory.Delete(folder, recursive: true); }
    }

    [Theory]
    [InlineData("install", "firefox")]                                                            // where from and where to are needed
    [InlineData("install", "steam", "--library", "x", "--theme", "aqua", "--backup", "x")]        // still Python
    [InlineData("install", "chrome", "--library", "x", "--theme", "aqua", "--backup")]
    [InlineData("install", "screensaver", "--library", "x", "--theme", "aqua", "--backup", "x", "--delay", "0")]
    [InlineData("restore", "lockscreen")]
    public void What_it_cannot_do_is_refused(params string[] args) => Assert.Equal(2, Builder.Program.Run(args, _ => { }));
}
