using System.Globalization;
using Avalonia;
using Avalonia.Automation;
using Avalonia.Controls;
using Avalonia.Input;
using Avalonia.Layout;
using Avalonia.Media;

namespace ThemeMania;

/// <summary>
/// Choosing one of the theme's five colours by hand: a square of strengths and brightnesses, a bar of colours beside it, and the
/// colour's code to type. Closes with the colour, or with nothing.
/// </summary>
public sealed class ColourWindow : ManiaWindow
{
    private readonly ColourArea _square = new() { Width = 300, Height = 220, Focusable = true, Cursor = new Cursor(StandardCursorType.Cross) };
    private readonly ColourArea _bar = new() { Width = 26, Height = 220, Focusable = true, IsBar = true, Cursor = new Cursor(StandardCursorType.Hand) };
    private readonly Border _new = new() { Height = 32, CornerRadius = new CornerRadius(4) };
    private readonly TextBox _code = new() { Width = 110, MaxLength = 7 };
    private readonly Button _ok = new() { Classes = { "primary" }, Content = "OK", MinWidth = 84, IsDefault = true };
    private bool _setting;

    public ColourWindow(string title, Color colour)
    {
        Title = title;
        SizeToContent = SizeToContent.WidthAndHeight;
        (CanResize, ShowInTaskbar, WindowStartupLocation) = (false, false, WindowStartupLocation.CenterOwner);
        AutomationProperties.SetName(_square, "Strength and brightness: use the arrow keys");
        AutomationProperties.SetName(_bar, "Colour: use the up and down arrow keys");
        AutomationProperties.SetName(_code, "The colour's code, such as #3FB6E0");
        _square.Moved += () => Show(fromCode: false);
        _bar.Moved += () => Show(fromCode: false);
        _code.TextChanged += (_, _) =>
        {
            if (_setting) return;
            if (Read(_code.Text) is { } typed) Set(typed, fromCode: true);
            else _ok.IsEnabled = false;
        };
        _ok.Click += (_, _) => Close(Chosen);
        var cancel = new Button { Content = "Cancel", MinWidth = 84 };
        cancel.Click += (_, _) => Close();

        var before = new Border { Height = 32, CornerRadius = new CornerRadius(4), Background = new SolidColorBrush(colour) };
        var side = new StackPanel { Width = 110, Spacing = 6, Children = { Ui.Text("New", "hint"), _new, Ui.Text("Before", "hint"), before, Ui.Text("Code", "hint"), _code } };
        Content = new StackPanel
        {
            Margin = new Thickness(20), Spacing = 16,
            Children =
            {
                new StackPanel { Orientation = Orientation.Horizontal, Spacing = 14, Children = { _square, _bar, side } },
                new StackPanel { Orientation = Orientation.Horizontal, Spacing = 8, HorizontalAlignment = HorizontalAlignment.Right, Children = { _ok, cancel } },
            },
        };
        Set(colour, fromCode: false);
        Opened += (_, _) => _square.Focus();
    }

    public Color Chosen { get; private set; }

    /// <summary>"#3fb6e0" or "3fb6e0"; null when it is not a colour.</summary>
    public static Color? Read(string? code)
    {
        var digits = (code ?? "").Trim().TrimStart('#');
        return digits.Length == 6 && uint.TryParse(digits, NumberStyles.AllowHexSpecifier, CultureInfo.InvariantCulture, out uint rgb) ? Color.FromUInt32(0xFF000000 | rgb) : null;
    }

    private void Set(Color colour, bool fromCode)
    {
        var hsv = colour.ToHsv();
        if (hsv.S > 0 && hsv.V > 0) _bar.Y = _square.Hue = hsv.H / 360;       // a grey has no colour of its own: the bar stays put
        (_square.X, _square.Y) = (hsv.S, 1 - hsv.V);
        Show(fromCode, colour);
    }

    private void Show(bool fromCode, Color? exact = null)
    {
        _square.Hue = _bar.Y;
        Chosen = exact ?? new HsvColor(1, Math.Min(_bar.Y * 360, 359.9), _square.X, 1 - _square.Y).ToRgb();
        _new.Background = new SolidColorBrush(Chosen);
        _ok.IsEnabled = true;
        _square.InvalidateVisual();
        _bar.InvalidateVisual();
        if (fromCode) return;
        _setting = true;
        _code.Text = $"#{Chosen.R:X2}{Chosen.G:X2}{Chosen.B:X2}";
        _setting = false;
    }

    /// <summary>The square, or the bar: a picture of the colours with a mark that follows the mouse and the arrow keys.</summary>
    private sealed class ColourArea : Control
    {
        public bool IsBar;
        public double X, Y, Hue;                                             // 0 to 1, from the top left
        public event Action? Moved;

        private static LinearGradientBrush Fade(Color from, Color to, bool down) => new()
        {
            EndPoint = new RelativePoint(down ? 0 : 1, down ? 1 : 0, RelativeUnit.Relative), GradientStops = { new GradientStop(from, 0), new GradientStop(to, 1) },
        };

        public override void Render(DrawingContext on)
        {
            var area = new Rect(Bounds.Size);
            if (IsBar)
            {
                var rainbow = new LinearGradientBrush { EndPoint = new RelativePoint(0, 1, RelativeUnit.Relative) };
                for (int i = 0; i <= 6; i++) rainbow.GradientStops.Add(new GradientStop(new HsvColor(1, i % 6 * 60, 1, 1).ToRgb(), i / 6.0));
                on.FillRectangle(rainbow, area);
                var mark = new Rect(1, Math.Clamp(Y * area.Height - 3, 1, area.Height - 7), area.Width - 2, 6);
                on.DrawRectangle(null, new Pen(Brushes.Black, 3), mark);
                on.DrawRectangle(null, new Pen(Brushes.White, 1.5), mark);
            }
            else
            {
                on.FillRectangle(Fade(Colors.White, new HsvColor(1, Math.Min(Hue * 360, 359.9), 1, 1).ToRgb(), down: false), area);
                on.FillRectangle(Fade(Color.FromArgb(0, 0, 0, 0), Colors.Black, down: true), area);
                using var inside = on.PushClip(area);
                var middle = new Point(X * area.Width, Y * area.Height);
                on.DrawEllipse(null, new Pen(Brushes.Black, 3), middle, 7, 7);
                on.DrawEllipse(null, new Pen(Brushes.White, 1.5), middle, 7, 7);
            }
        }

        private void Move(double x, double y)
        {
            (X, Y) = (IsBar ? 0 : Math.Clamp(x, 0, 1), Math.Clamp(y, 0, 1));
            Moved?.Invoke();
        }

        protected override void OnPointerPressed(PointerPressedEventArgs e)
        {
            base.OnPointerPressed(e);
            Focus();
            e.Pointer.Capture(this);
            var at = e.GetPosition(this);
            Move(at.X / Bounds.Width, at.Y / Bounds.Height);
            e.Handled = true;
        }

        protected override void OnPointerMoved(PointerEventArgs e)
        {
            base.OnPointerMoved(e);
            if (!ReferenceEquals(e.Pointer.Captured, this)) return;
            var at = e.GetPosition(this);
            Move(at.X / Bounds.Width, at.Y / Bounds.Height);
        }

        protected override void OnKeyDown(KeyEventArgs e)
        {
            base.OnKeyDown(e);
            var (x, y) = e.Key switch { Key.Left => (-1, 0), Key.Right => (1, 0), Key.Up => (0, -1), Key.Down => (0, 1), _ => (0, 0) };
            if ((x, y) == (0, 0) || (IsBar && x != 0)) return;
            Move(X + x * 0.01, Y + y * 0.01);
            e.Handled = true;
        }
    }
}
