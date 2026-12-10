"""ProMedic+ design: clinical calm.

Soft teal on near-white, DM Sans, large rounded cards and 48 px touch targets. Phone-first: a bottom tab bar under 600 px,
a horizontal stepper on the Scan flow. Nothing is alarming unless it has to be (green, amber and red are used for
confidence only).
"""

from __future__ import annotations

import html as _html
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from nicegui import app, context, ui

TOKENS = {
    "light": {
        "bg": "#F4FBF9",
        "surface": "#FFFFFF",
        "text": "#12312B",
        "text2": "#5B7470",
        "accent": "#0F9F8A",
        "accent_strong": "#0B7F6D",
        "ok": "#1F9D55",
        "warn": "#E0A100",
        "bad": "#D64545",
        "ok_text": "#176B3B",
        "warn_text": "#7A5A00",
        "bad_text": "#A52A2A",
        "border": "#D7EEE8",
        "soft": "#E3F5F1",
        "on_accent": "#FFFFFF",
    },
    "dark": {
        "bg": "#0E1A18",
        "surface": "#152623",
        "text": "#E3F2EE",
        "text2": "#97B3AD",
        "accent": "#2DC4AC",
        "accent_strong": "#2DC4AC",
        "ok": "#3CCB7F",
        "warn": "#F2B92E",
        "bad": "#F06B6B",
        "ok_text": "#3CCB7F",
        "warn_text": "#F2B92E",
        "bad_text": "#F06B6B",
        "border": "#27403B",
        "soft": "#1C3530",
        "on_accent": "#0E1A18",
    },
}
FONT_URL = (
    "https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=DM+Mono:wght@400;500&display=swap"
)


@dataclass
class NavItem:
    path: str
    label: str
    icon: str


@dataclass
class ProductConfig:
    name: str
    nav: list[NavItem]
    github_url: str
    guide_url: str
    about_problem: str
    about_mermaid: str
    about_stack: list[str]
    banner: str | None = None
    about_results: list[tuple[str, str]] = field(default_factory=list)  # (label, value)


_CFG: ProductConfig | None = None


def configure(cfg: ProductConfig) -> None:
    global _CFG
    _CFG = cfg


def cfg() -> ProductConfig:
    assert _CFG is not None, "call theme.configure() at startup"
    return _CFG


CSS = """
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="__FONT_URL__" rel="stylesheet">
<style>
:root { __LIGHT__ --sans:'DM Sans',system-ui,-apple-system,'Segoe UI',Roboto,sans-serif; --mono:'DM Mono',ui-monospace,Consolas,monospace;
  --status:var(--border); --lift:0 6px 24px rgba(18,49,43,.07); }
body.body--dark { __DARK__ --lift:0 6px 24px rgba(0,0,0,.35); }
html, body { background:var(--bg) !important; color:var(--text); font-family:var(--sans); font-size:16px; -webkit-font-smoothing:antialiased; }
.q-page, .q-layout, .nicegui-content { background:var(--bg); }
.nicegui-content { max-width:1180px; margin:0 auto; width:100%; padding:20px 24px 48px; gap:20px; align-items:stretch; }
@media (max-width:599px) { .nicegui-content { padding:14px 14px 104px; gap:16px; } }
.mono, code { font-family:var(--mono) !important; }
.num { font-variant-numeric:tabular-nums; }
.text2 { color:var(--text2); } .text1 { color:var(--text); } .accent-text { color:var(--accent-text); }
.t12 { font-size:12px; } .t13 { font-size:13px; } .t14 { font-size:14px; } .t16 { font-size:16px; } .t18 { font-size:18px; }
.t22 { font-size:22px; line-height:1.25; } .t32 { font-size:32px; line-height:1.15; } .t44 { font-size:44px; line-height:1.08; }
.w500 { font-weight:500; } .w600 { font-weight:600; } .w700 { font-weight:700; }
.t22, .t32, .t44 { font-weight:700; letter-spacing:-0.01em; }
@media (max-width:599px) { .t44 { font-size:32px; } .t32 { font-size:26px; } }

/* top bar */
.q-header { background:var(--surface) !important; color:var(--text); border-bottom:1px solid var(--border); box-shadow:none !important; }
.q-header { display:flex; flex-direction:column; align-items:stretch; }
.banner { width:100%; }
.topbar { max-width:1180px; margin:0 auto; width:100%; padding:8px 24px; display:flex; align-items:center; gap:14px; min-height:60px; }
@media (max-width:599px) { .topbar { padding:6px 14px; } }
.logo { display:flex; align-items:center; gap:10px; text-decoration:none; color:var(--text); font-weight:700; font-size:19px; letter-spacing:-0.01em; }
.logo-mark { width:34px; height:34px; border-radius:11px; background:var(--accent); color:var(--on-accent); display:flex; align-items:center; justify-content:center; }
.page-title { color:var(--text2); font-weight:500; font-size:15px; padding-left:14px; border-left:1px solid var(--border); white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
.top-nav { display:flex; gap:4px; margin-left:auto; }
.top-link { color:var(--text2); text-decoration:none; font-weight:600; font-size:15px; padding:10px 16px; border-radius:14px; }
.top-link:hover { background:var(--soft); color:var(--text); }
.top-link.active { background:var(--soft); color:var(--accent-text); }
.tools { display:flex; gap:4px; margin-left:8px; }
.icon-btn { width:48px; height:48px; border-radius:14px; color:var(--text) !important; }
.icon-btn:hover { background:var(--soft); }
@media (max-width:599px) { .top-nav { display:none; } .page-title { display:none; } .tools { margin-left:auto; } }
.banner { background:var(--soft); border-top:1px solid var(--border); }
.banner-in { max-width:1180px; margin:0 auto; padding:6px 24px; display:flex; gap:8px; align-items:center; font-size:13px; color:var(--text); }
@media (max-width:599px) { .banner-in { padding:6px 14px; font-size:12px; } }
.bottom-tabs { display:none; }
@media (max-width:599px) {
  .bottom-tabs { display:flex; position:fixed; left:0; right:0; bottom:0; z-index:2000; background:var(--surface); border-top:1px solid var(--border);
    padding:6px 6px calc(6px + env(safe-area-inset-bottom)); justify-content:space-around; }
  .tab { display:flex; flex-direction:column; align-items:center; gap:2px; min-width:72px; min-height:48px; padding:6px 8px; border-radius:14px; color:var(--text2); text-decoration:none; font-size:12px; font-weight:600; }
  .tab.active { color:var(--accent-text); background:var(--soft); }
}

/* cards and buttons */
.card { background:var(--surface); border:1px solid var(--border); border-radius:20px; padding:22px; box-shadow:none; color:var(--text); min-width:0; }
.q-card.card { box-shadow:none; }
.card.lift { box-shadow:var(--lift); }
.rise { animation:rise 220ms ease-out both; }
.stagger > * { animation:rise 220ms ease-out both; }
.stagger > *:nth-child(2) { animation-delay:40ms; } .stagger > *:nth-child(3) { animation-delay:80ms; } .stagger > *:nth-child(4) { animation-delay:120ms; }
.stagger > *:nth-child(5) { animation-delay:160ms; } .stagger > *:nth-child(6) { animation-delay:200ms; } .stagger > *:nth-child(n+7) { animation-delay:240ms; }
@keyframes rise { from { opacity:0; transform:translateY(10px); } to { opacity:1; transform:none; } }
.q-btn { border-radius:14px; text-transform:none; font-weight:600; letter-spacing:0; min-height:48px; padding:0 22px; font-size:16px; }
.q-btn .q-icon { font-size:20px; }
.q-btn.btn-primary { background:var(--accent-strong) !important; color:var(--on-accent) !important; }
.q-btn.btn-primary:hover { filter:brightness(1.06); }
.q-btn.btn-soft { background:var(--soft) !important; color:var(--accent-text) !important; }
.q-btn.btn-ghost { color:var(--accent-text) !important; }
.q-btn.btn-ghost:hover { background:var(--soft) !important; }
.q-btn.is-disabled, .q-btn[disabled] { opacity:.45 !important; }
.q-field--outlined .q-field__control { border-radius:14px; min-height:48px; }
.q-field--outlined .q-field__control:before { border-color:var(--border); }
.q-field__control, .q-field__native, .q-field__label, .q-field__marginal, .q-select__dropdown-icon { color:var(--text) !important; }
.q-field__label { color:var(--text2) !important; }
.q-field--outlined.q-field--focused .q-field__control:after { border-color:var(--accent); border-width:2px; }
.q-field__bottom { color:var(--bad-text) !important; }
:focus-visible { outline:3px solid var(--accent) !important; outline-offset:2px; }
.q-menu, .q-dialog__inner > .q-card { background:var(--surface); color:var(--text); border:1px solid var(--border); border-radius:20px; box-shadow:var(--lift); }
.q-tooltip { background:var(--text); color:var(--bg); border-radius:10px; font-size:12px; max-width:320px; }
.q-notification { border-radius:14px; }
.q-uploader { background:transparent; box-shadow:none; color:var(--text); border:0; width:100%; max-height:none; }
.q-uploader__header { display:none; }
.q-uploader__list { min-height:0; padding:0; }

/* drop zone */
.drop { border:2px dashed var(--accent); border-radius:20px; background:var(--soft); padding:34px 20px; text-align:center; width:100%; cursor:pointer; transition:background 150ms; }
.drop:hover { background:color-mix(in srgb, var(--accent) 14%, var(--surface)); }
.drop .big-icon { color:var(--accent-text); font-size:48px; }
.thumb { border:1px solid var(--border); border-radius:16px; overflow:hidden; background:var(--surface); cursor:pointer; text-align:left; padding:0; width:100%; transition:box-shadow 150ms, transform 150ms; }
.thumb:hover { box-shadow:var(--lift); transform:translateY(-2px); }
.thumb img { width:100%; height:120px; object-fit:cover; display:block; background:var(--soft); }
.thumb .cap { padding:10px 12px; font-size:14px; font-weight:600; color:var(--text); }

/* stepper */
.stepper { display:flex; align-items:center; width:100%; gap:0; }
.st-item { display:flex; align-items:center; gap:10px; flex:0 0 auto; }
.st-dot { width:34px; height:34px; border-radius:50%; border:2px solid var(--border); color:var(--text2); background:var(--surface); display:flex; align-items:center; justify-content:center;
  font-weight:700; font-size:15px; transition:background 250ms, border-color 250ms, color 250ms; }
.st-dot .chk { display:none; font-size:20px; }
.st-item.cur .st-dot, .st-item.done .st-dot { background:var(--accent); border-color:var(--accent); color:var(--on-accent); }
.st-item.done .st-dot .num { display:none; } .st-item.done .st-dot .chk { display:block; }
.st-name { font-weight:600; font-size:15px; color:var(--text2); }
.st-item.cur .st-name, .st-item.done .st-name { color:var(--text); }
.st-line { flex:1 1 20px; min-width:20px; height:3px; border-radius:3px; background:var(--border); margin:0 12px; overflow:hidden; }
.st-fill { height:100%; width:0; background:var(--accent); transition:width 350ms ease-out; }
.st-line.full .st-fill { width:100%; }
@media (max-width:599px) { .st-item:not(.cur) .st-name { display:none; } .st-line { margin:0 8px; } }

/* confidence, status and dose */
.pill { display:inline-flex; align-items:center; gap:6px; padding:4px 12px; border-radius:999px; font-size:13px; font-weight:600; line-height:20px; white-space:nowrap; }
.pill-success { background:color-mix(in srgb, var(--ok) 16%, transparent); color:var(--ok-text); }
.pill-warning { background:color-mix(in srgb, var(--warn) 20%, transparent); color:var(--warn-text); }
.pill-danger { background:color-mix(in srgb, var(--bad) 16%, transparent); color:var(--bad-text); }
.pill-neutral { background:color-mix(in srgb, var(--text2) 14%, transparent); color:var(--text2); }
.pill-accent { background:var(--soft); color:var(--accent-text); }
.med-card { width:100%; background:var(--surface); border:1px solid var(--border); border-radius:20px; padding:20px 20px 20px 24px; box-shadow:inset 4px 0 0 var(--status); min-width:0; transition:box-shadow 150ms; }
.med-card.active { box-shadow:inset 4px 0 0 var(--status), var(--lift); }
.s-green { --status:var(--ok); } .s-amber { --status:var(--warn); } .s-red { --status:var(--bad); }
.chip { border:1px solid var(--border); background:var(--surface); color:var(--text); border-radius:999px; padding:0 16px; min-height:40px; font-size:14px; font-weight:500; cursor:pointer; transition:all 150ms; text-align:left; }
.chip:hover { border-color:var(--accent); background:var(--soft); }
.dose { display:flex; flex-direction:column; align-items:center; gap:2px; min-width:92px; padding:10px 12px; border-radius:16px; border:1px solid var(--border);
  background:var(--surface); color:var(--text2); cursor:pointer; font-weight:600; transition:background 150ms, border-color 150ms; }
.dose:hover { border-color:var(--accent); }
.dose.on { background:var(--soft); border-color:var(--accent); color:var(--accent-text); }
.dose .q { font-size:20px; font-weight:700; font-variant-numeric:tabular-nums; line-height:1.1; color:var(--text); }
.dose.on .q { color:var(--accent-text); }
.dose .l { font-size:12px; }
.dose-static { cursor:default; }
.counter { display:inline-flex; align-items:center; gap:4px; border:1px solid var(--border); border-radius:16px; padding:4px; }
.counter .v { min-width:44px; text-align:center; font-weight:700; font-size:18px; font-variant-numeric:tabular-nums; }
.draw-check { width:26px; height:26px; fill:none; stroke:var(--ok); stroke-width:3; stroke-linecap:round; stroke-linejoin:round; }
.draw-check path { stroke-dasharray:26; stroke-dashoffset:26; animation:draw 250ms ease-out 60ms forwards; }
@keyframes draw { to { stroke-dashoffset:0; } }
.label-sm { font-size:13px; font-weight:600; color:var(--text2); }
.photo-wrap { border:1px solid var(--border); border-radius:20px; overflow:hidden; background:var(--surface); }
.rx-label { background:var(--surface); border:2px solid var(--text); border-radius:18px; padding:24px; }
.rx-label .row { display:flex; justify-content:space-between; align-items:center; gap:12px; padding:12px 0; border-top:1px dashed var(--border); flex-wrap:wrap; }
.rx-label .row:first-of-type { border-top:0; }
.shimmer { border-radius:12px; background:linear-gradient(90deg, var(--border) 25%, var(--soft) 37%, var(--border) 63%); background-size:400% 100%; animation:shimmer 1.4s ease-in-out infinite; }
@keyframes shimmer { 0% { background-position:100% 50%; } 100% { background-position:0 50%; } }
.bar-track { background:var(--soft); border-radius:999px; height:14px; overflow:hidden; }
.bar-fill { height:100%; background:var(--accent); border-radius:999px; }

.nicegui-markdown { color:var(--text); }
.step-row { display:flex; gap:12px; align-items:center; padding:6px 0; }
.leaflet-container { border-radius:20px; }
.hero-lead { font-size:19px; line-height:1.5; color:var(--text2); max-width:560px; }
@media print {
  body * { visibility:hidden !important; }
  .print-area, .print-area * { visibility:visible !important; }
  .print-area { position:absolute; left:0; top:0; width:100%; border-color:#000 !important; color:#000 !important; }
  .no-print { display:none !important; }
}
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { animation-duration:0.01ms !important; animation-iteration-count:1 !important; transition-duration:0.01ms !important; }
  .draw-check path { stroke-dashoffset:0; }
}
</style>
"""


def _css() -> str:
    def block(mode: str) -> str:
        t = TOKENS[mode]
        extra = {"accent-text": t["accent_strong"] if mode == "light" else t["accent"]}
        pairs = {k.replace("_", "-"): v for k, v in t.items()} | extra
        return " ".join(f"--{k}:{v};" for k, v in pairs.items())

    return CSS.replace("__FONT_URL__", FONT_URL).replace("__LIGHT__", block("light")).replace("__DARK__", block("dark"))


def is_dark() -> bool:
    try:
        return bool(app.storage.user.get("dark", False))
    except RuntimeError:
        return False


# ---------- themed charts: rebuilt when the theme toggles
def _charts() -> list[tuple[Any, Callable[[], dict]]]:
    return context.client.__dict__.setdefault("_themed_charts", [])


def chart_colors() -> dict[str, str]:
    return dict(TOKENS["dark" if is_dark() else "light"])


def base_chart(x_name: str = "", y_name: str = "") -> dict:
    c = chart_colors()
    axis = {
        "axisLine": {"lineStyle": {"color": c["border"]}},
        "axisTick": {"show": False},
        "axisLabel": {"color": c["text2"], "fontSize": 13},
        "splitLine": {"lineStyle": {"color": c["border"], "type": "dashed"}},
        "nameTextStyle": {"color": c["text2"]},
    }
    return {
        "backgroundColor": "transparent",
        "textStyle": {"fontFamily": "DM Sans, system-ui, sans-serif", "color": c["text"]},
        "color": [c["accent"]],
        "grid": {"left": 12, "right": 16, "top": 32, "bottom": 40, "containLabel": True},
        "tooltip": {
            "trigger": "axis",
            "backgroundColor": c["surface"],
            "borderColor": c["border"],
            "textStyle": {"color": c["text"], "fontSize": 13},
            "extraCssText": "border-radius:12px;",
        },
        "legend": {"textStyle": {"color": c["text2"]}, "top": 0, "right": 0},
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
def button(label: str = "", *args: Any, kind: str = "primary", **kwargs: Any) -> ui.button:
    """Buttons without Quasar brand colours; `kind` is primary, soft or ghost."""
    kwargs.setdefault("color", None)
    b = ui.button(label, *args, **kwargs).props("unelevated no-caps").classes(f"btn-{kind}")
    return b


def marker_html(text: str, kind: str = "neutral") -> str:
    return f'<span class="pill pill-{kind}">{_html.escape(str(text))}</span>'


def pill(text: str, kind: str = "neutral") -> ui.html:
    return ui.html(marker_html(text, kind), sanitize=False)


pill_html = marker_html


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
    with ui.card().classes("card gap-1 w-full rise") as card:
        with ui.row().classes("items-center gap-2 no-wrap"):
            ui.label(label).classes("label-sm")
            if tooltip:
                ui.icon("info", size="18px").classes("text2").tooltip(tooltip).props(f'aria-label="{tooltip}"')
        shown = "n/a" if value is None else f"{prefix}{value:,.{decimals}f}{suffix}"
        ui.label(shown).classes("t44 num")
        if sub:
            ui.label(sub).classes("t14 text2")
    return card


def skeleton(height: int = 120, rows: int = 1) -> ui.column:
    with ui.column().classes("w-full gap-2") as col:
        for _ in range(rows):
            ui.element("div").classes("shimmer w-full").style(f"height: {height}px")
    return col


def empty_state(
    message: str, action_label: str | None = None, on_action: Callable | None = None, icon: str = "inbox"
) -> ui.column:
    with ui.column().classes("w-full items-center gap-3 py-8 text-center") as col:
        ui.icon(icon, size="44px").classes("text2")
        ui.label(message).classes("t16 text2").style("max-width:460px")
        if action_label and on_action:
            button(action_label, on_click=on_action, kind="soft")
    return col


def error_state(message: str, on_retry: Callable | None = None) -> ui.column:
    with ui.column().classes("w-full items-center gap-3 py-8 text-center") as col:
        ui.icon("cloud_off", size="44px").classes("text2")
        ui.label(message).classes("t16 text2").style("max-width:460px")
        if on_retry:
            button("Try again", on_click=on_retry, kind="soft")
    return col


def section_title(title: str, subtitle: str = "") -> None:
    with ui.column().classes("gap-0"):
        ui.label(title).classes("t22")
        if subtitle:
            ui.label(subtitle).classes("t14 text2")


class Stepper:
    """Capture, Review, Confirm, Saved. The circles and connectors fill in as the visitor progresses."""

    def __init__(self, names: list[str]) -> None:
        self.items: list[ui.element] = []
        self.lines: list[ui.element] = []
        with ui.element("div").classes("stepper").props('role="list" aria-label="Progress"'):
            for i, name in enumerate(names, 1):
                with ui.element("div").classes("st-item").props('role="listitem"') as item:
                    with ui.element("div").classes("st-dot"):
                        ui.label(str(i)).classes("num")
                        ui.icon("check").classes("chk")
                    ui.label(name).classes("st-name")
                self.items.append(item)
                if i < len(names):
                    with ui.element("div").classes("st-line") as line:
                        ui.element("div").classes("st-fill")
                    self.lines.append(line)

    def set(self, step: int) -> None:
        for i, item in enumerate(self.items, 1):
            item.classes(remove="cur done")
            if i < step:
                item.classes("done")
            elif i == step:
                item.classes("cur")
                item.props('aria-current="step"')
        for i, line in enumerate(self.lines, 1):
            line.classes(add="full") if i < step else line.classes(remove="full")


def side_panel() -> tuple[ui.dialog, ui.column]:
    dialog = ui.dialog().props('position="right"')
    with (
        dialog,
        ui.card()
        .classes("card gap-4")
        .style("width:min(480px,100vw); height:100vh; border-radius:20px 0 0 20px; overflow:auto"),
    ):
        body = ui.column().classes("w-full gap-4")
    return dialog, body


# ---------- app shell
def _about_dialog() -> ui.dialog:
    c = cfg()
    with ui.dialog() as dialog, ui.card().classes("card p-6 gap-4").style("width: min(760px, 96vw); max-width: 96vw"):
        with ui.row().classes("w-full items-center justify-between no-wrap"):
            ui.label(f"About {c.name}").classes("t22")
            button(icon="close", on_click=dialog.close, kind="ghost").props("round aria-label=Close").classes(
                "icon-btn"
            )
        ui.label(c.about_problem).classes("t16 text1").style("line-height: 1.6")
        ui.label("Architecture").classes("label-sm")
        ui.mermaid(c.about_mermaid).classes("w-full")
        ui.label("Tech stack").classes("label-sm")
        with ui.row().classes("gap-2"):
            for s in c.about_stack:
                pill(s, "accent")
        if c.about_results:
            ui.label("Measured results").classes("label-sm")
            with ui.row().classes("gap-8 w-full"):
                for label, value in c.about_results:
                    with ui.column().classes("gap-0"):
                        ui.label(value).classes("t32 num")
                        ui.label(label).classes("t13 text2")
        with ui.row().classes("gap-3"):
            button(
                "View on GitHub", icon="code", on_click=lambda: ui.navigate.to(c.github_url, new_tab=True), kind="soft"
            )
            button(
                "Read the guide",
                icon="menu_book",
                on_click=lambda: ui.navigate.to(c.guide_url, new_tab=True),
                kind="ghost",
            )
    return dialog


@contextmanager
def page_shell(active: str, title: str, description: str) -> Iterator[None]:
    c = cfg()
    ui.add_head_html(_css())
    ui.colors(primary="var(--accent-strong)", positive="var(--ok)", negative="var(--bad)", warning="var(--warn)")
    dark = is_dark()
    context.client.__dict__["_dark_mode"] = ui.dark_mode(dark)
    ui.page_title(f"{title} · {c.name}")
    about = _about_dialog()

    with ui.header(fixed=True).classes("q-pa-none"):
        with ui.element("div").classes("topbar"):
            with ui.link(target="/").classes("logo").props('aria-label="ProMedic+ home"'):
                with ui.element("div").classes("logo-mark"):
                    ui.icon("medication", size="22px")
                ui.label(c.name)
            ui.label(title).classes("page-title")
            with ui.element("nav").classes("top-nav").props('aria-label="Main"'):
                for item in c.nav:
                    link = ui.link(item.label, item.path).classes(
                        "top-link" + (" active" if item.path == active else "")
                    )
                    if item.path == active:
                        link.props('aria-current="page"')
            with ui.element("div").classes("tools"):
                toggle = (
                    button(icon="light_mode" if dark else "dark_mode", kind="ghost")
                    .props('round aria-label="Switch between light and dark theme"')
                    .classes("icon-btn")
                )

                def flip() -> None:
                    new = not is_dark()
                    _apply_dark(new)
                    toggle.props(f"icon={'light_mode' if new else 'dark_mode'}")

                toggle.on_click(flip)
                button(icon="info", on_click=about.open, kind="ghost").props(
                    'round aria-label="About this project"'
                ).classes("icon-btn").tooltip("About this project")
        if c.banner:
            with ui.element("div").classes("banner"), ui.element("div").classes("banner-in"):
                ui.icon("health_and_safety", size="18px").style("color: var(--accent-text)")
                ui.label(c.banner)

    with ui.element("nav").classes("bottom-tabs no-print").props('aria-label="Sections"'):
        for item in c.nav:
            with ui.link(target=item.path).classes("tab" + (" active" if item.path == active else "")):
                ui.icon(item.icon, size="24px")
                ui.label(item.label)
    yield
