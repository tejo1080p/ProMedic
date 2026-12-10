from nicegui import ui

from app.ui import theme
from app.ui.config import eval_summary

STEPS = [
    (
        "photo_camera",
        "Capture",
        "Upload or photograph the prescription. A quick check asks for a retake if it is blurry or dark.",
    ),
    (
        "rate_review",
        "Review",
        "Each line is read, matched to a real medicine and scored green, amber or red, next to the photo.",
    ),
    ("task_alt", "Confirm", "Amber and red lines must be confirmed or corrected by a person before saving."),
    ("save", "Saved", "Only the confirmed text is stored. The photo is never saved."),
]


@ui.page("/")
def home_page() -> None:
    with theme.page_shell("/", "Home", "Handwritten prescription reader with human confirmation"):
        with ui.row().classes("w-full items-center gap-8").style("flex-wrap: wrap; padding-top: 12px"):
            with ui.column().classes("gap-4").style("flex: 1 1 380px; min-width: 280px"):
                ui.label("Read a handwritten prescription. Check every medicine before you rely on it.").classes("t44")
                ui.label(
                    "Upload a photo, get the medicines, strengths and timings, and see exactly which lines the "
                    "system is unsure about."
                ).classes("hero-lead")
                with ui.row().classes("gap-3 mt-2"):
                    theme.button("Try the demo", icon="arrow_forward", on_click=lambda: ui.navigate.to("/scan"))
                    theme.button("See the accuracy numbers", on_click=lambda: ui.navigate.to("/accuracy"), kind="soft")
            with ui.element("div").classes("photo-wrap").style("flex: 1 1 320px; max-width: 460px"):
                ui.html(
                    '<img src="/samples/clear.jpg" alt="A synthetic sample prescription" style="width:100%;display:block">',
                    sanitize=False,
                )
        ev = eval_summary()
        with ui.grid().classes("w-full gap-4 grid-cols-1 sm:grid-cols-3 stagger"):
            if ev:
                a = ev["accuracy_pct"]
                theme.stat_card(
                    "Tesseract alone",
                    a["a_tesseract"],
                    suffix="%",
                    decimals=1,
                    sub="Word accuracy on handwritten medicine names (the old approach)",
                    tooltip=f"Exact-match accuracy on {ev['n_images']} test images of {ev['n_classes']} medicine names",
                )
                theme.stat_card(
                    "Gemini + medicine matching",
                    a["c_gemini_plus_matching_78"],
                    suffix="%",
                    decimals=1,
                    sub=f"Gemini alone: {a['b_gemini_alone']}%",
                    tooltip="Vision model reading, then snapping the guess to the closest real medicine name",
                )
                theme.stat_card(
                    "Right answer in top 3",
                    a["d_top3_matching_78"],
                    suffix="%",
                    decimals=1,
                    sub="What the confirm screen shows as candidate chips",
                    tooltip="Share of words where the true name is among the three suggestions",
                )
            else:
                for label in ("Tesseract alone", "Gemini + medicine matching", "Right answer in top 3"):
                    theme.stat_card(label, None, sub="Run scripts/evaluate.py to measure")
        theme.section_title("How it works", "The system reads, then a person confirms")
        with ui.grid().classes("w-full gap-4 grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 stagger"):
            for i, (icon, title, text) in enumerate(STEPS, 1):
                with ui.element("div").classes("card").style("display:flex; flex-direction:column; gap:8px"):
                    with ui.row().classes("items-center gap-3 no-wrap"):
                        with ui.element("div").classes("logo-mark"):
                            ui.icon(icon, size="22px")
                        ui.label(f"{i}. {title}").classes("t18 w700")
                    ui.label(text).classes("t14 text2").style("line-height: 1.5")
