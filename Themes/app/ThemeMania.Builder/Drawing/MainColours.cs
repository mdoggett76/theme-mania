namespace ThemeMania.Builder.Drawing;

/// <summary>The few colours a picture is made of, found by cutting its colours into ever smaller groups (the median cut), as Pillow does it.</summary>
internal static class MainColours
{
    private sealed record Group(List<(Rgb Colour, int Count)> Colours, int Count);

    private static int Part(Rgb c, int axis) => axis switch { 0 => c.R, 1 => c.G, _ => c.B };

    private static int Range(Group g, int axis) => g.Colours.Max(c => Part(c.Colour, axis)) - g.Colours.Min(c => Part(c.Colour, axis));

    private static int Away(Rgb a, Rgb b) => (a.R - b.R) * (a.R - b.R) + (a.G - b.G) * (a.G - b.G) + (a.B - b.B) * (a.B - b.B);

    /// <summary>Up to this many colours, each with the share of the picture that is nearest to it.</summary>
    public static List<(double Share, Rgb Colour)> Of(Picture picture, int most)
    {
        var counts = new Dictionary<Rgb, int>();
        int total = picture.Width * picture.Height;
        for (int y = 0; y < picture.Height; y++)
            for (int x = 0; x < picture.Width; x++) counts[picture[x, y]] = counts.GetValueOrDefault(picture[x, y]) + 1;

        var groups = new List<Group> { new([.. counts.Select(c => (c.Key, c.Value))], total) };
        while (groups.Count < most && groups.Where(g => g.Colours.Count > 1).MaxBy(g => g.Count) is { } largest)
        {
            int at = groups.IndexOf(largest);
            var (first, second) = Cut(largest);
            groups[at] = first;
            groups.Insert(at + 1, second);
        }

        var means = groups.Select(Mean).ToArray();
        var shares = new int[means.Length];
        for (int own = 0; own < means.Length; own++)
        {
            int[] order = [.. Enumerable.Range(0, means.Length).OrderBy(i => Away(means[own], means[i])).ThenBy(i => i)];
            foreach (var (colour, count) in groups[own].Colours)
            {
                int best = own;
                foreach (int i in order)
                    if (Away(means[i], colour) < Away(means[best], colour)) best = i;
                shares[best] += count;
            }
        }
        return [.. means.Select((mean, i) => ((double)shares[i] / total, mean)).Where(c => c.Item1 > 0)];
    }

    /// <summary>In two along the colour part that varies the most to the eye, with about half of the pixels on each side.</summary>
    private static (Group, Group) Cut(Group group)
    {
        int axis = Enumerable.Range(0, 3).MaxBy(a => Range(group, a) * (a == 0 ? 77 : a == 1 ? 150 : 29));
        var steps = group.Colours.GroupBy(c => Part(c.Colour, axis)).OrderByDescending(g => g.Key).ToList();
        int taken = 0, count = 0;
        while (count * 2 <= group.Count) count += steps[taken++].Sum(c => c.Count);
        taken = Math.Min(taken, steps.Count - 1);
        Group Of(IEnumerable<IGrouping<int, (Rgb, int Count)>> part) => part.SelectMany(p => p).ToList() is var all ? new(all, all.Sum(c => c.Count)) : null!;
        return (Of(steps.Take(taken)), Of(steps.Skip(taken)));
    }

    private static Rgb Mean(Group g)
    {
        int Of(int axis) => (int)(0.5 + (double)g.Colours.Sum(c => (long)Part(c.Colour, axis) * c.Count) / g.Count);
        return new(Of(0), Of(1), Of(2));
    }
}
