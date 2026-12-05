import base64
import datetime
import os
from xml.sax.saxutils import escape

LOGO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logos")

SANS = "-apple-system, BlinkMacSystemFont, 'Segoe UI', 'Noto Sans', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, monospace"

THEMES = {
    "light": {
        "card": "#ffffff",
        "border": "#d1d9e0",
        "fg": "#1f2328",
        "muted": "#59636e",
        "subtle": "#818b98",
        "number": "#1a7f37",
        "bar": "#2da44e",
        "track": "#e6eaef",
        "pill_bg": "#dafbe1",
        "pill_fg": "#116329",
        "tag_bg": "#fff8c5",
        "tag_fg": "#9a6700",
        "tag_border": "#d4a72c",
    },
    "dark": {
        "card": "#0d1117",
        "border": "#3d444d",
        "fg": "#f0f6fc",
        "muted": "#9198a1",
        "subtle": "#656c76",
        "number": "#3fb950",
        "bar": "#2ea043",
        "track": "#212830",
        "pill_bg": "#0f2a1a",
        "pill_fg": "#3fb950",
        "tag_bg": "#2a2111",
        "tag_fg": "#d29922",
        "tag_border": "#9e6a03",
    },
}

LAYOUTS = {
    "wide": {"width": 840, "inset_left": 0, "inset_right": 0, "number_size": 64, "chart_left": 380, "axis": True},
    "left": {"width": 420, "inset_left": 0, "inset_right": 8, "number_size": 50, "chart_left": 222, "axis": False},
    "right": {"width": 420, "inset_left": 8, "inset_right": 0, "number_size": 50, "chart_left": 230, "axis": False},
}

HEIGHT = 220
PAD = 24
KICKER_SIZE = 10.5
KICKER_SPACING = 1
MONO_ADVANCE = 0.6

STYLE = """
@keyframes grow { 0% { transform: none; } 0.1% { transform: scaleY(0); } 100% { transform: none; } }
@keyframes rise { 0% { opacity: 1; } 0.1% { opacity: 0; transform: translateY(6px); } 100% { opacity: 1; transform: none; } }
@keyframes ping { 0% { transform: scale(1); opacity: .55; } 80%, 100% { transform: scale(2.8); opacity: 0; } }
.bar { transform-box: fill-box; transform-origin: 50% 100%; animation: grow .7s cubic-bezier(.2, .8, .2, 1); }
.rise { animation: rise .6s ease-out; }
.ping { transform-box: fill-box; transform-origin: center; animation: ping 2.2s cubic-bezier(0, 0, .2, 1) infinite; }
@media (prefers-reduced-motion: reduce) { .bar, .rise, .ping { animation: none; } }
"""


def format_number(value):
    if value < 100000:
        return "{:,}".format(value)
    if value < 1000000:
        return "%dk" % (value // 1000)
    text = "%.1fM" % (value / 1000000)
    return text.replace(".0M", "M")


def short_date(day):
    return str(day.day) + day.strftime(" %b")


def logo_data_uri(key):
    path = os.path.join(LOGO_DIR, key + ".svg")
    with open(path, "rb") as handle:
        encoded = base64.b64encode(handle.read()).decode()
    return "data:image/svg+xml;base64," + encoded


def daily_series(ledger, key, today, window_days, since_date):
    series = []
    for offset in range(window_days - 1, -1, -1):
        day = today - datetime.timedelta(days=offset)
        numbers = ledger.get(day.isoformat(), {}).get(key)
        visits = 0
        if numbers:
            visits = numbers["visits"]
        series.append({"day": day, "visits": visits, "counted": day >= since_date})
    return series


def chart(series, left, right, top, bottom, colors):
    parts = []
    slot = (right - left) / len(series)
    bar_width = max(3.0, slot * 0.62)
    peak = 0
    for point in series:
        if point["visits"] > peak:
            peak = point["visits"]
    parts.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="1"/>' % (left, bottom + 0.5, right, bottom + 0.5, colors["border"]))
    last = len(series) - 1
    for index, point in enumerate(series):
        x = left + index * slot + (slot - bar_width) / 2
        if point["visits"] > 0 and peak > 0:
            height = max(4.0, (bottom - top) * point["visits"] / peak)
            opacity = 0.45 + 0.55 * index / last
            if index == last:
                opacity = 1.0
            parts.append(
                '<rect class="bar" style="animation-duration:%dms" x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="%.1f" fill="%s" fill-opacity="%.2f"><title>%s: %d visits</title></rect>'
                % (500 + index * 25, x, bottom - height, bar_width, height, min(2.0, bar_width / 2), colors["bar"], opacity, short_date(point["day"]), point["visits"])
            )
        else:
            tick_opacity = 1.0 if point["counted"] else 0.5
            parts.append(
                '<rect x="%.1f" y="%.1f" width="%.1f" height="3" rx="1.5" fill="%s" fill-opacity="%.2f"/>'
                % (x, bottom - 3, bar_width, colors["track"], tick_opacity)
            )
    return "".join(parts)


def mono_width(text):
    return len(text) * (KICKER_SIZE * MONO_ADVANCE + KICKER_SPACING)


def tag_pill(text, x, y, colors):
    width = mono_width(text) + 12
    return (
        '<rect x="%.1f" y="%.1f" width="%.1f" height="17" rx="8.5" fill="%s" stroke="%s" stroke-width="1"/>'
        '<text x="%.1f" y="%.1f" font-family="%s" font-size="%.1f" font-weight="700" letter-spacing="%d" fill="%s">%s</text>'
        % (x, y, width, colors["tag_bg"], colors["tag_border"], x + 6.5, y + 12, MONO, KICKER_SIZE, KICKER_SPACING, colors["tag_fg"], escape(text))
    )


def render_card(site, totals, series, theme, now):
    colors = THEMES[theme]
    layout = LAYOUTS[site["layout"]]
    width = layout["width"]
    card_left = layout["inset_left"] + 0.5
    card_right = width - layout["inset_right"] - 0.5
    left = card_left + PAD
    right = card_right - PAD
    number_size = layout["number_size"]
    number_baseline = 72 + number_size
    visits = totals["visits"]
    today_visits = series[-1]["visits"]
    number_text = format_number(visits)

    out = []
    out.append(
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" role="img" aria-label="%s: %s visits in the last 30 days">'
        % (width, HEIGHT, width, HEIGHT, escape(site["domain"]), number_text)
    )
    out.append("<title>%s: %s visits in the last 30 days</title>" % (escape(site["domain"]), number_text))
    out.append("<style>%s</style>" % STYLE)
    out.append(
        '<rect x="%.1f" y="0.5" width="%.1f" height="%d" rx="12" fill="%s" stroke="%s"/>'
        % (card_left, card_right - card_left, HEIGHT - 1, colors["card"], colors["border"])
    )

    out.append('<image x="%.1f" y="%d" width="36" height="36" href="%s"/>' % (left, PAD, logo_data_uri(site["key"])))
    kicker = site["kicker"].upper()
    out.append(
        '<text x="%.1f" y="%d" font-family="%s" font-size="%.1f" font-weight="600" letter-spacing="%d" fill="%s">%s</text>'
        % (left + 48, PAD + 13, MONO, KICKER_SIZE, KICKER_SPACING, colors["muted"], escape(kicker))
    )
    if site.get("tag"):
        out.append(tag_pill(site["tag"].upper(), left + 48 + mono_width(kicker) + 8, PAD + 1, colors))
    out.append(
        '<text x="%.1f" y="%d" font-family="%s" font-size="17" font-weight="600" fill="%s">%s</text>'
        % (left + 48, PAD + 33, SANS, colors["fg"], escape(site["domain"]))
    )

    live_x = right
    out.append(
        '<text x="%.1f" y="%d" text-anchor="end" font-family="%s" font-size="10.5" font-weight="600" letter-spacing="1.2" fill="%s">LIVE</text>'
        % (live_x, PAD + 13, MONO, colors["number"])
    )
    dot_x = live_x - 40
    out.append('<circle class="ping" cx="%.1f" cy="%d" r="4" fill="%s"/>' % (dot_x, PAD + 9, colors["number"]))
    out.append('<circle cx="%.1f" cy="%d" r="4" fill="%s"/>' % (dot_x, PAD + 9, colors["number"]))

    out.append(
        '<text class="rise" x="%.1f" y="%d" font-family="%s" font-size="%d" font-weight="700" letter-spacing="-1.5" fill="%s" style="font-variant-numeric: tabular-nums">%s</text>'
        % (left - 2, number_baseline, SANS, number_size, colors["number"], number_text)
    )
    out.append(
        '<text x="%.1f" y="%d" font-family="%s" font-size="10.5" font-weight="600" letter-spacing="1" fill="%s">VISITS · LAST 30 DAYS</text>'
        % (left, number_baseline + 22, MONO, colors["muted"])
    )
    if today_visits > 0:
        pill_text = "+%s today" % format_number(today_visits)
        pill_width = 16 + 6.6 * len(pill_text)
        pill_y = number_baseline + 34
        out.append(
            '<rect x="%.1f" y="%d" width="%.1f" height="20" rx="10" fill="%s"/>'
            % (left, pill_y, pill_width, colors["pill_bg"])
        )
        out.append(
            '<text x="%.1f" y="%d" font-family="%s" font-size="11" font-weight="600" fill="%s">%s</text>'
            % (left + 8, pill_y + 14, MONO, colors["pill_fg"], escape(pill_text))
        )

    chart_left = card_left + layout["chart_left"]
    chart_top = 78
    chart_bottom = 176
    out.append(chart(series, chart_left, right, chart_top, chart_bottom, colors))
    if layout["axis"]:
        out.append(
            '<text x="%.1f" y="%d" font-family="%s" font-size="10.5" fill="%s">%s</text>'
            % (chart_left, chart_bottom + 17, MONO, colors["subtle"], short_date(series[0]["day"]))
        )
        out.append(
            '<text x="%.1f" y="%d" text-anchor="end" font-family="%s" font-size="10.5" fill="%s">today</text>'
            % (right, chart_bottom + 17, MONO, colors["subtle"])
        )

    footer_y = HEIGHT - 14
    if layout["axis"]:
        out.append(
            '<text x="%.1f" y="%d" font-family="%s" font-size="10.5" fill="%s">Cloudflare Web Analytics · updated %s, %s UTC</text>'
            % (left, footer_y, MONO, colors["subtle"], short_date(now.date()), now.strftime("%H:%M"))
        )
    else:
        out.append(
            '<text x="%.1f" y="%d" font-family="%s" font-size="10.5" fill="%s">Cloudflare Web Analytics</text>'
            % (left, footer_y, MONO, colors["subtle"])
        )
        out.append(
            '<text x="%.1f" y="%d" text-anchor="end" font-family="%s" font-size="10.5" fill="%s">updated %s UTC</text>'
            % (right, footer_y, MONO, colors["subtle"], now.strftime("%H:%M"))
        )
    out.append("</svg>\n")
    return "".join(out)
