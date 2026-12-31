"""Build Reactor startup (game loading / game over) and pause themes for LaunchBox and Big Box.

  python -I tools/startup_pause_theme.py
      ->  D:\\LaunchBox\\StartupThemes\\Reactor   and   D:\\LaunchBox\\PauseThemes\\Reactor

Recoloured copies of the Default themes (which stay untouched): dark Reactor bands instead of plain black, green
"Now loading" heading and mint text, a green-to-red loading bar, and a dark green pause-menu selection.
"""
import os
import shutil

ROOT = os.environ.get("REACTOR_LAUNCHBOX", r"D:\LaunchBox")
BAND = 'Background="#D80B0D10"'                       # Reactor near-black, slightly more opaque than Default's
LOAD_BAR = ('<Grid Grid.Row="1"><Grid.Background><LinearGradientBrush StartPoint="0,0" EndPoint="1,0">'
            '<GradientStop Color="#00E676" Offset="0" /><GradientStop Color="#FFB800" Offset="0.55" />'
            '<GradientStop Color="#DA1636" Offset="1" /></LinearGradientBrush></Grid.Background></Grid>')
GLOW = ('<TextBlock.Effect><DropShadowEffect Color="#00E676" BlurRadius="24" ShadowDepth="0" Opacity="0.7" />'
        '</TextBlock.Effect></TextBlock>')


def startup(s):
    s = s.replace('Background="#AA000000"', BAND)
    s = s.replace('<Grid Grid.Row="1" Background="White" />', LOAD_BAR)
    # headline ("Now loading" / "Game Over"): Reactor title green with a soft glow
    for head in ('Text="{Binding NowLoadingText}" Foreground="White"', 'Text="Game Over" Foreground="White"'):
        if head in s:
            start = s.index(head)
            s = s.replace(head, head.replace('"White"', '"#40FFA0"'), 1)
            close = s.index("/>", start)                 # self-closing TextBlock -> add glow
            s = s[:close] + ">" + GLOW + s[close + 2:]
    return s.replace('Foreground="White"', 'Foreground="#C4FFDE"')


def pause(s):
    s = s.replace('Background="#AA000000"', BAND)
    s = s.replace("#5F3399FF", "#7000703C").replace("#FF3399FF", "#FF00703C")   # hover / selected: dark green
    return s.replace('Property="Foreground" Value="White"', 'Property="Foreground" Value="#C4FFDE"')


def build(kind, fn):
    src, out = os.path.join(ROOT, kind, "Default"), os.path.join(ROOT, kind, "Reactor")
    if os.path.exists(out):
        shutil.rmtree(out)
    shutil.copytree(src, out)
    for f in os.listdir(out):
        if f.endswith(".xaml"):
            p = os.path.join(out, f)
            s = open(p, encoding="utf-8-sig").read()
            open(p, "w", encoding="utf-8").write(fn(s))
    print(f"{kind}: {len(os.listdir(out))} files -> {out}")


if __name__ == "__main__":
    build("StartupThemes", startup)
    build("PauseThemes", pause)
