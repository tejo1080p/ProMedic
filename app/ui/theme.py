"""Shared design system for the portfolio apps (NiceGUI).

Copy this file between projects; change only `ProductConfig` values (accent, default theme, nav, about).
Contains: colour tokens (CSS variables for dark and light), fonts, motion, app shell (sidebar, top bar,
About dialog), and components (stat card, pill, empty/error/loading states, step list, themed charts).
"""

from __future__ import annotations

import html as _html
import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from nicegui import app, context, ui

TOKENS = {
    "dark": {
        "bg": "#0B0F14",
        "surface": "#121821",
        "raised": "#1A2230",
        "border": "#263041",
        "text": "#E6EAF0",
        "text2": "#9AA4B2",
    },
    "light": {
        "bg": "#F7F8FA",
        "surface": "#FFFFFF",
        "raised": "#FFFFFF",
        "border": "#E3E7ED",
        "text": "#111827",
        "text2": "#4B5563",
    },
}
SUCCESS, WARNING, DANGER = "#22C55E", "#F59E0B", "#EF4444"
NEUTRAL_SERIES = ["#94A3B8", "#64748B", "#CBD5E1"]


@dataclass
class NavItem:
    path: str
    label: str
    icon: str


@dataclass
class ProductConfig:
    name: str
    tagline: str
    icon: str
    accent: str
    default_dark: bool
    nav: list[NavItem]
    github_url: str
    guide_url: str
    about_problem: str
    about_mermaid: str
    about_stack: list[str]
    about_results: list[tuple[str, str]] = field(default_factory=list)  # (label, value)
    accent_strong: str | None = None  # darker shade for text and filled buttons (AA contrast on light)
    banner: str | None = None  # persistent notice under the top bar


_CFG: ProductConfig | None = None


def configure(cfg: ProductConfig) -> None:
    global _CFG
    _CFG = cfg


def cfg() -> ProductConfig:
    assert _CFG is not None, "call theme.configure() at startup"
    return _CFG


def _css(accent: str, strong: str) -> str:
    d, lt = TOKENS["dark"], TOKENS["light"]
    return f"""
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>
:root {{
  --accent: {accent}; --accent-text: {strong}; --success: {SUCCESS}; --warning: {WARNING}; --danger: {DANGER};
  --bg: {lt["bg"]}; --surface: {lt["surface"]}; --raised: {lt["raised"]}; --border: {lt["border"]};
  --text: {lt["text"]}; --text2: {lt["text2"]}; --shadow: 0 8px 24px rgba(17,24,39,.10);
  --accent-soft: color-mix(in srgb, var(--accent) 12%, transparent);
}}
body.body--dark {{
  --bg: {d["bg"]}; --surface: {d["surface"]}; --raised: {d["raised"]}; --border: {d["border"]};
  --text: {d["text"]}; --text2: {d["text2"]}; --shadow: 0 8px 24px rgba(0,0,0,.45);
  --accent-soft: color-mix(in srgb, var(--accent) 18%, transparent);
}}
html, body {{ background: var(--bg) !important; color: var(--text); font-family: 'Inter', system-ui, sans-serif;
  font-size: 14px; -webkit-font-smoothing: antialiased; }}
.q-page, .nicegui-content {{ background: var(--bg); }}
.nicegui-content {{ padding: 24px; gap: 24px; max-width: 1280px; margin: 0 auto; width: 100%; }}
@media (max-width: 599px) {{ .nicegui-content {{ padding: 16px; gap: 16px; }} }}
.mono, code, pre {{ font-family: 'JetBrains Mono', ui-monospace, monospace !important; }}
.num {{ font-variant-numeric: tabular-nums; }}
.t12 {{ font-size: 12px; }} .t14 {{ font-size: 14px; }} .t16 {{ font-size: 16px; }}
.t20 {{ font-size: 20px; }} .t24 {{ font-size: 24px; }} .t32 {{ font-size: 32px; }}
.w500 {{ font-weight: 500; }} .w600 {{ font-weight: 600; }}
.text2 {{ color: var(--text2); }} .text1 {{ color: var(--text); }} .accent {{ color: var(--accent-text); }}
.card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 12px; padding: 20px;
  box-shadow: none; color: var(--text); animation: enter 200ms ease-out both; min-width: 0; }}
.q-card.card {{ box-shadow: none; }}
.raised {{ background: var(--raised) !important; color: var(--text); border: 1px solid var(--border); box-shadow: var(--shadow); }}
.q-menu, .q-dialog__inner > .q-card {{ background: var(--raised); color: var(--text); border: 1px solid var(--border);
  box-shadow: var(--shadow); border-radius: 12px; }}
.q-btn {{ border-radius: 8px; text-transform: none; font-weight: 500; letter-spacing: 0; transition: all 150ms ease-out; }}
.q-field--outlined .q-field__control {{ border-radius: 8px; }}
.q-field__control, .q-field__native, .q-field__label, .q-field__marginal {{ color: var(--text) !important; }}
.q-field--outlined .q-field__control:before {{ border-color: var(--border); }}
.q-field__bottom {{ color: var(--danger); }}
.q-header {{ background: var(--bg) !important; color: var(--text); border-bottom: 1px solid var(--border); }}
.q-drawer {{ background: var(--surface) !important; border-right: 1px solid var(--border) !important; }}
.nav-item {{ display: flex; align-items: center; gap: 12px; padding: 8px 12px; border-radius: 8px; color: var(--text2);
  text-decoration: none; font-weight: 500; transition: background 150ms ease-out, color 150ms ease-out; }}
.nav-item:hover {{ background: var(--accent-soft); color: var(--text); }}
.nav-item.active {{ background: var(--accent-soft); color: var(--accent-text); }}
.nav-item .material-symbols-outlined, .nav-item .q-icon {{ font-size: 20px; }}
.q-drawer--mini .nav-label, .q-drawer--mini .wordmark-text {{ display: none; }}
.q-drawer--mini .nav-item {{ justify-content: center; }}
.pill {{ display: inline-flex; align-items: center; gap: 4px; padding: 2px 10px; border-radius: 999px; font-size: 12px;
  font-weight: 500; line-height: 20px; white-space: nowrap; }}
.pill-success {{ background: color-mix(in srgb, var(--success) 16%, transparent); color: #15803D; }}
.pill-warning {{ background: color-mix(in srgb, var(--warning) 18%, transparent); color: #B45309; }}
.pill-danger {{ background: color-mix(in srgb, var(--danger) 16%, transparent); color: #B91C1C; }}
.pill-neutral {{ background: color-mix(in srgb, var(--text2) 16%, transparent); color: var(--text2); }}
.pill-accent {{ background: var(--accent-soft); color: var(--accent-text); }}
body.body--dark .pill-success {{ color: #4ADE80; }} body.body--dark .pill-warning {{ color: #FBBF24; }}
body.body--dark .pill-danger {{ color: #F87171; }}
.chip {{ border: 1px solid var(--border); background: var(--surface); color: var(--text); border-radius: 999px;
  padding: 6px 12px; font-size: 13px; cursor: pointer; transition: all 150ms ease-out; text-align: left; }}
.chip:hover, .chip:focus-visible {{ border-color: var(--accent); color: var(--accent-text); }}
.shimmer {{ border-radius: 8px; background: linear-gradient(90deg, var(--border) 25%, var(--raised) 37%, var(--border) 63%);
  background-size: 400% 100%; animation: shimmer 1.2s ease-in-out infinite; }}
@keyframes shimmer {{ 0% {{ background-position: 100% 50%; }} 100% {{ background-position: 0 50%; }} }}
@keyframes enter {{ from {{ opacity: 0; transform: translateY(8px); }} to {{ opacity: 1; transform: none; }} }}
.q-tab {{ text-transform: none; font-weight: 500; }}
.q-tabs {{ color: var(--text2); }} .q-tab--active {{ color: var(--accent-text); }}
.q-separator {{ background: var(--border); }}
:focus-visible {{ outline: 2px solid var(--accent) !important; outline-offset: 2px; }}
.code-block {{ background: var(--bg); border: 1px solid var(--border); border-radius: 8px; padding: 12px 16px;
  font-family: 'JetBrains Mono', monospace; font-size: 12.5px; white-space: pre-wrap; word-break: break-word; color: var(--text); }}
.ag-theme-quartz, .ag-theme-quartz-dark {{ --ag-font-family: 'Inter', sans-serif; --ag-font-size: 13px;
  --ag-background-color: var(--surface); --ag-foreground-color: var(--text); --ag-header-background-color: var(--surface);
  --ag-header-foreground-color: var(--text2); --ag-border-color: var(--border); --ag-row-border-color: var(--border);
  --ag-odd-row-background-color: var(--surface); --ag-row-hover-color: var(--accent-soft);
  --ag-wrapper-border-radius: 12px; --ag-secondary-foreground-color: var(--text2); --ag-input-focus-border-color: var(--accent); }}
.ag-root-wrapper {{ background: var(--surface) !important; border-color: var(--border) !important; color: var(--text); }}
.ag-header, .ag-paging-panel, .ag-row, .ag-cell {{ background: var(--surface); color: var(--text); border-color: var(--border) !important; }}
.ag-header-cell-text {{ color: var(--text2); font-weight: 500; }}
.ag-row-hover .ag-cell {{ background: var(--accent-soft); }}
.ag-right-aligned-cell, .ag-cell.num {{ font-variant-numeric: tabular-nums; }}
.ag-cell {{ cursor: default; }} .clickable-rows .ag-cell {{ cursor: pointer; }}
.markdown-body table {{ border-collapse: collapse; margin: 8px 0; font-variant-numeric: tabular-nums; }}
.markdown-body th, .markdown-body td {{ border: 1px solid var(--border); padding: 6px 10px; }}
.markdown-body h1 {{ font-size: 24px; font-weight: 600; margin: 0 0 12px; }}
.markdown-body h2 {{ font-size: 16px; font-weight: 600; margin: 20px 0 8px; }}
.nicegui-markdown {{ color: var(--text); }}
.nicegui-markdown h1 {{ font-size: 24px; font-weight: 600; line-height: 1.3; margin: 0 0 12px; }}
.nicegui-markdown h2 {{ font-size: 16px; font-weight: 600; margin: 20px 0 8px; }}
.nicegui-markdown table {{ border-collapse: collapse; font-variant-numeric: tabular-nums; }}
.nicegui-markdown th, .nicegui-markdown td {{ border: 1px solid var(--border); padding: 6px 10px; }}
.side-panel {{ width: min(480px, 100vw); height: 100vh; max-height: 100vh !important; border-radius: 0 !important;
  overflow-y: auto; }}
.pulse {{ animation: pulse 1.6s ease-in-out infinite; }}
@keyframes pulse {{ 0%,100% {{ box-shadow: 0 0 0 0 color-mix(in srgb, var(--danger) 35%, transparent); }}
  50% {{ box-shadow: 0 0 0 6px transparent; }} }}
.hero-title {{ font-size: 32px; font-weight: 600; line-height: 1.2; letter-spacing: -0.01em; }}
@media (max-width: 599px) {{ .hero-title {{ font-size: 24px; }} }}
.step-row {{ display: flex; gap: 10px; align-items: flex-start; padding: 6px 0; animation: enter 200ms ease-out both; }}
.q-tooltip {{ background: var(--raised); color: var(--text); border: 1px solid var(--border); font-size: 12px; max-width: 320px; }}
@media (prefers-reduced-motion: reduce) {{
  *, *::before, *::after {{ animation-duration: 0.01ms !important; animation-iteration-count: 1 !important;
    transition-duration: 0.01ms !important; }}
}}
</style>
<script>
(function () {{
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  function fmt(v, el) {{
    const dec = parseInt(el.dataset.decimals || '0');
    return (el.dataset.prefix || '') + v.toLocaleString('en-IN', {{minimumFractionDigits: dec, maximumFractionDigits: dec}}) + (el.dataset.suffix || '');
  }}
  function run(el) {{
    if (el.dataset.done) return; el.dataset.done = '1';
    const target = parseFloat(el.dataset.target);
    if (isNaN(target) || reduce) {{ el.textContent = fmt(target, el); return; }}
    const t0 = performance.now();
    function tick(t) {{ const p = Math.min(1, (t - t0) / 600); const e = 1 - Math.pow(1 - p, 3);
      el.textContent = fmt(target * e, el); if (p < 1) requestAnimationFrame(tick); }}
    requestAnimationFrame(tick);
  }}
  new MutationObserver(() => document.querySelectorAll('.count-up:not([data-done])').forEach(run))
    .observe(document.documentElement, {{childList: true, subtree: true}});
}})();
</script>
"""


def is_dark() -> bool:
    try:
        return bool(app.storage.user.get("dark", cfg().default_dark))
    except RuntimeError:
        return cfg().default_dark


# ---------- themed charts: rebuilt when the theme toggles
def _charts() -> list[tuple[Any, Callable[[], dict]]]:
    store = context.client.__dict__.setdefault("_themed_charts", [])
    return store


def chart_colors() -> dict[str, str]:
    t = TOKENS["dark" if is_dark() else "light"]
    return {
        "text": t["text"],
        "text2": t["text2"],
        "border": t["border"],
        "surface": t["surface"],
        "raised": t["raised"],
        "accent": cfg().accent,
    }


def base_chart(x_name: str = "", y_name: str = "") -> dict:
    c = chart_colors()
    axis = {
        "axisLine": {"lineStyle": {"color": c["border"]}},
        "axisLabel": {"color": c["text2"], "fontSize": 12},
        "splitLine": {"lineStyle": {"color": c["border"], "type": "dashed"}},
        "nameTextStyle": {"color": c["text2"]},
    }
    return {
        "backgroundColor": "transparent",
        "textStyle": {"fontFamily": "Inter", "color": c["text"]},
        "color": [c["accent"], *NEUTRAL_SERIES],
        "grid": {"left": 56, "right": 24, "top": 36, "bottom": 40, "containLabel": True},
        "tooltip": {
            "trigger": "axis",
            "backgroundColor": c["raised"],
            "borderColor": c["border"],
            "textStyle": {"color": c["text"], "fontSize": 12},
        },
        "legend": {"textStyle": {"color": c["text2"]}, "top": 0, "right": 0, "icon": "roundRect"},
        "xAxis": {
            "type": "category",
            "name": x_name,
            "nameLocation": "middle",
            "nameGap": 28,
            **axis,
            "splitLine": {"show": False},
        },
        "yAxis": {"type": "value", "name": y_name, **axis},
    }


def themed_chart(build: Callable[[], dict], height: str = "320px") -> Any:
    chart = ui.echart(build()).classes("w-full").style(f"height: {height}")
    _charts().append((chart, build))
    return chart


def _apply_dark(dark: bool) -> None:
    app.storage.user["dark"] = dark
    context.client.__dict__["_dark_mode"].set_value(dark)
    for chart, build in list(_charts()):
        try:
            chart.options.clear()
            chart.options.update(build())
            chart.update()
        except Exception:
            pass


# ---------- components
def pill(text: str, kind: str = "neutral") -> ui.html:
    return ui.html(pill_html(text, kind), sanitize=False)


def pill_html(text: str, kind: str = "neutral") -> str:
    return f'<span class="pill pill-{kind}">{_html.escape(str(text))}</span>'


def stat_card(
    label: str,
    value: float | None,
    *,
    prefix: str = "",
    suffix: str = "",
    decimals: int = 0,
    sub: str = "",
    tooltip: str = "",
) -> ui.card:
    with ui.card().classes("card gap-1 w-full") as card:
        with ui.row().classes("items-center gap-1 no-wrap"):
            ui.label(label).classes("t14 text2 w500")
            if tooltip:
                ui.icon("info", size="16px").classes("text2").tooltip(tooltip).props(f'aria-label="{tooltip}"')
        if value is None:
            ui.label("n/a").classes("t32 w600 num")
        else:
            ui.html(
                f'<span class="count-up" data-target="{value}" data-decimals="{decimals}" '
                f'data-prefix="{prefix}" data-suffix="{suffix}">{prefix}0{suffix}</span>',
                sanitize=False,
            ).classes("t32 w600 num")
        if sub:
            ui.label(sub).classes("t12 text2")
    return card


def skeleton(height: int = 120, rows: int = 1) -> ui.column:
    with ui.column().classes("w-full gap-2") as col:
        for _ in range(rows):
            ui.element("div").classes("shimmer w-full").style(f"height: {height}px")
    return col


def empty_state(
    message: str, action_label: str | None = None, on_action: Callable | None = None, icon: str = "inbox"
) -> ui.column:
    with ui.column().classes("w-full items-center gap-3 py-10") as col:
        ui.icon(icon, size="32px").classes("text2")
        ui.label(message).classes("t14 text2")
        if action_label and on_action:
            ui.button(action_label, on_click=on_action).props("outline color=primary no-caps")
    return col


def error_state(message: str, on_retry: Callable | None = None) -> ui.column:
    with ui.column().classes("w-full items-center gap-3 py-10") as col:
        ui.icon("cloud_off", size="32px").classes("text2")
        ui.label(message).classes("t14 text2")
        if on_retry:
            ui.button("Try again", on_click=on_retry).props("outline color=primary no-caps")
    return col


def section_title(title: str, subtitle: str = "") -> None:
    with ui.column().classes("gap-0"):
        ui.label(title).classes("t16 w600")
        if subtitle:
            ui.label(subtitle).classes("t12 text2")


def aggrid(
    rows: list[dict],
    columns: list[dict],
    *,
    height: str = "420px",
    html_cols: list[int] | None = None,
    on_row_click: Callable | None = None,
    page_size: int = 20,
) -> Any:
    for c in columns:
        c.setdefault("sortable", True)
        c.setdefault("filter", True)
        c.setdefault("resizable", True)
        if c.pop("numeric", False):
            c["headerClass"] = "ag-right-aligned-header"
            c["cellClass"] = ["ag-right-aligned-cell", "num"]
            c.setdefault("filter", "agNumberColumnFilter")
    grid = ui.aggrid(
        {
            "columnDefs": columns,
            "rowData": rows,
            "pagination": True,
            "paginationPageSize": page_size,
            "paginationPageSizeSelector": [10, 20, 50, 100],
            "animateRows": True,
            "defaultColDef": {"minWidth": 90, "flex": 1},
        },
        html_columns=html_cols or [],
        theme="quartz",
    ).classes("w-full" + (" clickable-rows" if on_row_click else ""))
    grid.style(f"height: {height}")
    if on_row_click:
        grid.on("cellClicked", lambda e: on_row_click(e.args.get("data", {})))
    return grid


def side_panel() -> tuple[ui.dialog, ui.column]:
    """A right-hand drawer (Quasar dialog anchored right)."""
    dialog = ui.dialog().props('position="right" transition-show="slide-left" transition-hide="slide-right"')
    with dialog, ui.card().classes("raised side-panel p-6 gap-4"):
        body = ui.column().classes("w-full gap-4")
    return dialog, body


# ---------- app shell
def _about_dialog() -> ui.dialog:
    c = cfg()
    with ui.dialog() as dialog, ui.card().classes("raised p-6 gap-4").style("width: min(760px, 96vw); max-width: 96vw"):
        with ui.row().classes("w-full items-center justify-between no-wrap"):
            ui.label(f"About {c.name}").classes("t20 w600")
            ui.button(icon="close", on_click=dialog.close).props('flat round dense aria-label="Close"').tooltip("Close")
        ui.label(c.about_problem).classes("t14 text1").style("line-height: 1.6")
        ui.label("Architecture").classes("t14 w600")
        ui.mermaid(c.about_mermaid).classes("w-full")
        ui.label("Tech stack").classes("t14 w600")
        with ui.row().classes("gap-2"):
            for s in c.about_stack:
                ui.html(pill_html(s, "accent"), sanitize=False)
        if c.about_results:
            ui.label("Measured results").classes("t14 w600")
            with ui.row().classes("gap-6 w-full"):
                for label, value in c.about_results:
                    with ui.column().classes("gap-0"):
                        ui.label(value).classes("t20 w600 num")
                        ui.label(label).classes("t12 text2")
        with ui.row().classes("gap-3"):
            ui.button("View on GitHub", icon="code", on_click=lambda: ui.navigate.to(c.github_url, new_tab=True)).props(
                "outline color=primary no-caps"
            )
            ui.button(
                "Read the guide", icon="menu_book", on_click=lambda: ui.navigate.to(c.guide_url, new_tab=True)
            ).props("flat color=primary no-caps")
    return dialog


@contextmanager
def page_shell(active: str, title: str, description: str) -> Iterator[None]:
    c = cfg()
    ui.add_head_html(_css(c.accent, c.accent_strong or c.accent))
    ui.colors(
        primary=c.accent_strong or c.accent,
        positive=SUCCESS,
        negative=DANGER,
        warning=WARNING,
        dark=TOKENS["dark"]["bg"],
    )
    dark = is_dark()
    context.client.__dict__["_dark_mode"] = ui.dark_mode(dark)
    ui.page_title(f"{title} · {c.name}")
    about = _about_dialog()

    with (
        ui.left_drawer(value=None, fixed=True, bordered=True)
        .props(
            'show-if-above :breakpoint="1023" :width="232" :mini-width="72" '
            ':mini="$q.screen.width >= 1024 && $q.screen.width < 1200"'
        )
        .classes("p-3") as drawer
    ):
        with ui.row().classes("items-center gap-2 px-2 py-3 no-wrap"):
            ui.icon(c.icon, size="24px").classes("accent")
            ui.label(c.name).classes("t16 w600 wordmark-text")
        with ui.column().classes("gap-1 w-full mt-2"):
            for item in c.nav:
                cls = "nav-item" + (" active" if item.path == active else "")
                with ui.link(target=item.path).classes(cls).props(f'aria-label="{item.label}"') as link:
                    ui.icon(item.icon)
                    ui.label(item.label).classes("nav-label")
                link.tooltip(item.label)

    with ui.header(fixed=True).classes("px-4 py-2 items-center no-wrap gap-3"):
        ui.button(icon="menu", on_click=drawer.toggle).props('flat round dense aria-label="Open menu"').classes("lt-md")
        with ui.column().classes("gap-0 min-w-0 grow"):
            ui.label(title).classes("t16 w600 text1 ellipsis")
            ui.label(description).classes("t12 text2 ellipsis gt-xs")
        toggle = (
            ui.button(icon="light_mode" if dark else "dark_mode")
            .props('flat round dense aria-label="Toggle dark or light theme"')
            .classes("text1")
            .tooltip("Toggle dark / light")
        )

        def flip() -> None:
            new = not is_dark()
            _apply_dark(new)
            toggle.props(f"icon={'light_mode' if new else 'dark_mode'}")

        toggle.on_click(flip)
        ui.button("About this project", icon="info", on_click=about.open).props("flat no-caps dense").classes(
            "text1 gt-xs"
        )
        ui.button(icon="info", on_click=about.open).props('flat round dense aria-label="About this project"').classes(
            "text1 xs"
        ).tooltip("About this project")
        ui.button(icon="code", on_click=lambda: ui.navigate.to(c.github_url, new_tab=True)).props(
            'flat round dense aria-label="Open GitHub repository"'
        ).classes("text1").tooltip("GitHub repository")

    if c.banner:
        with (
            ui.row()
            .classes("w-full items-center gap-2 no-wrap px-4 py-2")
            .style("background: var(--accent-soft); border: 1px solid var(--border); border-radius: 8px")
        ):
            ui.icon("health_and_safety", size="18px").classes("accent")
            ui.label(c.banner).classes("t12 text1 w500")

    yield


def json_attr(obj: Any) -> str:
    return json.dumps(obj).replace('"', "&quot;")
