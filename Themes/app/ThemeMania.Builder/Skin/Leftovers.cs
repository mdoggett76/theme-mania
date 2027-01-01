using ThemeMania.Builder.Drawing;

namespace ThemeMania.Builder.Skin;

/// <summary>
/// The template's pictures that the theme has no artwork for. They are light, but the skin's words are light too: text in address
/// and search boxes, in read-only lists, in web pages' text fields (browsers draw them with sunk_edge) and in the file dialog's
/// command bar came out white on white. So they are put in the theme's own colours (19 Dec 2026).
///
/// Left alone: the Start menu, the taskbar, Internet Explorer, Alt-Tab and the pictures of dragging, which Start11 and Windows 11
/// replace; the task dialog's buttons, because that panel stays white; and the toolbar's pictures (toolbar_back, toolbar_but,
/// toolbar_but_2, toolbar_vertical_line, rebar_grip), because WindowBlinds takes the colour of the taskbar's clock from them.
/// </summary>
internal static class Leftovers
{
    private static readonly string[] Names =
    [
        "search_address_box.tga", "ReadOnlyComboBox.bmp", "combo_box_but.tga", "combo_box_but_glyph.tga", "sunk_edge.bmp",
        "command_bar_win7.bmp", "command_bar_vista.bmp", "command_bar_vista_glass.tga", "command_bar_buttons_win7.tga",
        "NavigationArrowsBackground.tga", "NavigationArrowsBackgroundIE.tga", "NavigationArrowsNormal.tga",
        "NavigationArrowsMouseover.tga", "NavigationArrowsPressed.tga", "NavigationArrowsDisabled.tga",
        "list_view_header.bmp", "list_view_header_glass.tga", "list_view_header_drop_down.bmp",
        "list_view_header_drop_down_glyph.tga", "list_view_vert_line.bmp", "group_box.bmp",
        "spin_button_h.bmp", "spin_button_v.bmp", "spin_button_h_glyph.tga", "spin_button_v_glyph.tga",
        "file_dialog_back.bmp", "file_dialog_buttons.tga",
        "explorer_folder_bar_vst.bmp", "explorer_info_vst.bmp", "explorer_info_vst_glass.tga", "explorer_info_win7.bmp",
        "explorer_back_active.bmp", "explorer_back_active_glass.tga", "explorer_back_active_sorted.bmp",
        "explorer_back_active_sorted_glass.tga", "explorer_back_inactive.bmp", "explorer_back_inactive_glass.tga",
        "explorer_back_inactive_sorted.bmp", "explorer_back_inactive_sorted_glass.tga",
        "tabs_left.tga", "tabs_right.tga", "tool_panel_top.bmp", "tool_panel_bottom.bmp", "tool_panel_sides.bmp",
        "ExplorerGlassBackground.tga", "explorerlist.tga", "statusbar_back.bmp", "mdi_buttons.bmp",
        "min_window_caption.bmp", "Left Arrow.tga", "Right Arrow.tga", "down.tga",
        "track_bar_h.bmp", "track_bar_v.bmp", "track_button_center.tga", "track_button_down.tga",
        "track_button_left.tga", "track_button_middle.tga", "track_button_right.tga", "track_button_up.tga",
    ];

    /// <summary>Column headings: Explorer writes them in black whatever the skin says, so these stay light, in the theme's pale text colour.</summary>
    private static readonly string[] Pale = ["list_view_header.bmp", "list_view_header_glass.tga", "list_view_header_drop_down.bmp"];

    /// <summary>Puts those of the pictures that are still the template's in the theme's colours. Gives how many.</summary>
    public static int Recolour(Palette p, string skin, string template)
    {
        int count = 0;
        foreach (string name in Names)
        {
            string path = Path.Combine(skin, name), original = Path.Combine(template, name);
            if (!File.Exists(path) || !File.Exists(original) || !File.ReadAllBytes(path).AsSpan().SequenceEqual(File.ReadAllBytes(original))) continue;
            var picture = SkinPictures.Load(path);
            SkinPictures.Save(path, Layer.Make(picture.Width, picture.Height, (x, y) => Recoloured(p, picture[x, y], Pale.Contains(name))));
            count++;
        }
        return count;
    }

    /// <summary>
    /// Light becomes dark and dark becomes light, along the theme's own surfaces: a light fill is the dark panel, grey borders are
    /// the line colour, dark signs are light text. Shading stays, so that hovered and pressed looks can still be told apart.
    /// </summary>
    private static Rgba Recoloured(Palette p, Rgba c, bool pale)
    {
        if (c with { A = 255 } == SkinPictures.Magenta) return c;
        double light = (0.299 * c.R + 0.587 * c.G + 0.114 * c.B) / 255;
        static int Whole(double v) => (int)Math.Clamp(Math.Round(v), 0, 255);
        if (pale) return new(Whole(p.UiText.R * light), Whole(p.UiText.G * light), Whole(p.UiText.B * light), c.A);

        double high = Math.Max(c.R, Math.Max(c.G, c.B)), low = Math.Min(c.R, Math.Min(c.G, c.B));
        double accent = Math.Clamp((high > 0 ? (high - low) / Math.Max(high, 1) : 0) * 1.3, 0, 0.85) * 0.7;             // the template's blue for hover and focus
        (double At, Rgb Colour)[] stops = [(0.00, p.Bg1), (0.30, p.Bg3), (0.60, p.Line), (1.00, p.Text2)];
        double dark = 1 - light;
        int i = dark < 0.30 ? 0 : dark < 0.60 ? 1 : 2;
        int Part(Func<Rgb, int> part)
        {
            var (from, to) = (stops[i], stops[i + 1]);
            double v = part(from.Colour) + (part(to.Colour) - part(from.Colour)) / (to.At - from.At) * (dark - from.At);
            return Whole(v + (part(p.Accent) - v) * accent);
        }
        return new(Part(v => v.R), Part(v => v.G), Part(v => v.B), c.A);
    }
}
