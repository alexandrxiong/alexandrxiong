"""Draw cumulative GitHub contributions over the last two years as contributions*.svg.

Runs weekly in .github/workflows/contributions.yml. Needs the GitHub CLI (gh) with any token.
"""

import json
import subprocess
from datetime import date, timedelta
from pathlib import Path

QUERY = """
query($from: DateTime!, $to: DateTime!) {
  user(login: "alexandrxiong") {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar { weeks { contributionDays { date contributionCount } } }
    }
  }
}
"""

THEMES = {
    "light": {"text": "#1f2328", "muted": "#59636e", "grid": "#d1d9e0", "dim": "#4ac26b", "line": "#1a7f37", "surface": "#ffffff"},
    "dark": {"text": "#f0f6fc", "muted": "#9198a1", "grid": "#3d444d", "dim": "#196c2e", "line": "#56d364", "surface": "#0d1117"},
}
SIZES = {"": (840, 292), "-narrow": (360, 258)}
FONT = "-apple-system,BlinkMacSystemFont,'Segoe UI','Noto Sans',Helvetica,Arial,sans-serif"


def cumulative_contributions(start: date, end: date) -> list[tuple[date, int]]:
    points: list[tuple[date, int]] = []
    total = 0
    # The API covers at most one year per request.
    while start <= end:
        stop = min(start + timedelta(days=364), end)
        command = ["gh", "api", "graphql", "-f", f"query={QUERY}"]
        command += ["-F", f"from={start}T00:00:00Z", "-F", f"to={stop}T23:59:59Z"]
        response = json.loads(subprocess.check_output(command))
        weeks = response["data"]["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
        for day in (day for week in weeks for day in week["contributionDays"]):
            total += day["contributionCount"]
            points.append((date.fromisoformat(day["date"]), total))
        start = stop + timedelta(days=1)
    return points


def smooth_path(points: list[tuple[float, float]]) -> str:
    """Bezier path through every point that never dips between two points (monotone cubic)."""
    slopes = [(y1 - y0) / (x1 - x0) for (x0, y0), (x1, y1) in zip(points, points[1:])]
    inner = [2 * a * b / (a + b) if a and b else 0 for a, b in zip(slopes, slopes[1:])]
    tangents = [slopes[0], *inner, slopes[-1]]
    path = f"M{points[0][0]:.1f} {points[0][1]:.1f}"
    for (x0, y0), (x1, y1), t0, t1 in zip(points, points[1:], tangents, tangents[1:]):
        third = (x1 - x0) / 3
        path += f"C{x0 + third:.1f} {y0 + t0 * third:.1f} {x1 - third:.1f} {y1 - t1 * third:.1f} {x1:.1f} {y1:.1f}"
    return path


def render(points: list[tuple[date, int]], theme: dict[str, str], width: int, height: int) -> str:
    left, right, top, bottom = 40, width - 8, 64, height - 26
    first, last, total = points[0][0], points[-1][0], points[-1][1]
    step = next(step for step in (1000, 2000, 5000, 10_000, 20_000, 50_000) if total <= step * 5)
    ceiling = -(-total // step) * step

    def x(day: date) -> float:
        return left + (day - first).days / (last - first).days * (right - left)

    def y(value: int) -> float:
        return bottom - value / ceiling * (bottom - top)

    milestones = [next(p for p in points if p[1] >= value) for value in range(step, int(total * 0.95), step)]
    # One point every four weeks hides daily noise; the milestones stay exact so their dots sit on the line.
    monthly = [p for p in points[::-28] if all(abs((p[0] - m[0]).days) > 10 for m in milestones)]
    path = smooth_path([(x(day), y(value)) for day, value in sorted({points[0], *monthly, *milestones})])
    marks = "".join(
        f'<circle cx="{x(day):.1f}" cy="{y(value):.1f}" r="4" fill="{theme["surface"]}" stroke="{theme["line"]}" stroke-width="2"/>'
        f'<text x="{x(day) - 12:.1f}" y="{y(value) - 4:.1f}" text-anchor="end">'
        f'<tspan font-weight="600" fill="{theme["text"]}">{value // 1000}K</tspan> {day:%b %Y}</text>'
        for day, value in milestones
        if x(day) > left + 96
    )
    value_ticks = "".join(
        f'<path d="M{left} {y(value):.1f}h-5" stroke="{theme["grid"]}"/>'
        f'<text x="{left - 10}" y="{y(value) + 4:.1f}" text-anchor="end">{f"{value // 1000}K" if value else 0}</text>'
        for value in range(0, ceiling + 1, step)
    )
    # A month label is up to 52 px wide, so one centered closer than 26 px to the edge would be cut off.
    month_ticks = "".join(
        f'<path d="M{x(day):.1f} {bottom}v5" stroke="{theme["grid"]}"/>'
        f'<text x="{x(day):.1f}" y="{height - 6}" text-anchor="middle">{day:%b %Y}</text>'
        for day, _ in points
        if day.day == 1 and day.month in (1, 7) and x(day) < width - 26
    )
    caption = "contributions in the last two years"
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}"
 role="img" aria-label="{total:,} {caption}" font-family="{FONT}" font-size="12" fill="{theme["muted"]}">
<defs>
<linearGradient id="line" gradientUnits="userSpaceOnUse" x2="{width}"><stop stop-color="{theme["dim"]}"/><stop offset="1" stop-color="{theme["line"]}"/></linearGradient>
<linearGradient id="area" x2="0" y2="1"><stop stop-color="{theme["line"]}" stop-opacity=".3"/><stop offset="1" stop-color="{theme["line"]}" stop-opacity="0"/></linearGradient>
</defs>
<text y="30" font-size="14"><tspan font-size="32" font-weight="600" letter-spacing="-.5" fill="{theme["text"]}">{total:,}</tspan><tspan dx="8">{caption}</tspan></text>
<path d="{path}V{bottom}H{left}Z" fill="url(#area)"/>
<path d="M{left} {top}V{bottom}H{right}" fill="none" stroke="{theme["grid"]}"/>
{value_ticks}
{month_ticks}
<path d="{path}" fill="none" stroke="url(#line)" stroke-width="2.5" stroke-linecap="round"/>
{marks}
<circle cx="{right}" cy="{y(total):.1f}" r="8" fill="{theme["line"]}" fill-opacity=".25"/>
<circle cx="{right}" cy="{y(total):.1f}" r="4" fill="{theme["line"]}"/>
</svg>
"""


def main() -> None:
    today = date.today()
    points = cumulative_contributions(today - timedelta(days=730), today)
    for suffix, size in SIZES.items():
        for name, theme in THEMES.items():
            Path(f"contributions{suffix}-{name}.svg").write_text(render(points, theme, *size))
    print(f"{points[-1][1]:,} contributions, {points[0][0]} to {points[-1][0]}")


if __name__ == "__main__":
    main()
