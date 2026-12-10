"""Accuracy page: the honest evaluation numbers and what they mean."""

from nicegui import ui

from app.ui import theme
from app.ui.config import eval_summary

LABELS = [
    ("a_tesseract", "Tesseract alone"),
    ("b_gemini_alone", "Gemini alone"),
    ("e_gemini_plus_full_indian_index", "Gemini + full Indian list (190k)"),
    ("c_gemini_plus_matching_78", "Gemini + matching (78 names)"),
    ("d_top3_matching_78", "Same, correct in top 3"),
]


@ui.page("/accuracy")
def accuracy_page() -> None:
    with theme.page_shell("/accuracy", "Accuracy", "Measured on real handwriting, with the limits stated"):
        ev = eval_summary()
        if not ev:
            theme.empty_state("The evaluation has not been run yet.", icon="fact_check")
            return
        a = ev["accuracy_pct"]
        with ui.element("div").classes("card rise w-full").style("display:flex; flex-direction:column; gap:12px"):
            theme.section_title(
                "Word accuracy on handwritten medicine names",
                f"{ev['n_images']} test images (stratified sample of {ev['test_split_size']}), {ev['n_classes']} medicine names",
            )

            def build() -> dict:
                o = theme.base_chart("", "Accuracy (%)")
                o["xAxis"]["data"] = [lab for _, lab in LABELS]
                o["xAxis"]["axisLabel"] = {**o["xAxis"]["axisLabel"], "interval": 0, "width": 110, "overflow": "break"}
                vals = [a[k] for k, _ in LABELS]
                o["yAxis"]["max"] = 100
                c = theme.chart_colors()
                o["series"] = [
                    {
                        "type": "bar",
                        "barMaxWidth": 48,
                        "data": [
                            {"value": v, "itemStyle": {"color": c["accent"] if i >= 2 else c["text2"]}}
                            for i, v in enumerate(vals)
                        ],
                        "label": {
                            "show": True,
                            "position": "top",
                            "formatter": "{c}%",
                            "color": c["text"],
                            "fontWeight": 700,
                            "fontSize": 14,
                        },
                    }
                ]
                o["legend"]["show"] = False
                o["grid"]["bottom"] = 70
                return o

            theme.themed_chart(build, height="360px")
        with ui.element("div").classes("card rise w-full").style("display:flex; flex-direction:column; gap:12px"):
            theme.section_title("What these numbers mean")
            for text in [
                "Tesseract was built for printed text, so it fails on handwriting. This is why the original project could only handle clean printed prescriptions.",
                "Gemini reads handwriting much better. Matching its guess to a list of real medicine names fixes many remaining errors, because a wrong letter usually still lands close to the right name.",
                "The matching result uses the dataset's own 78 names, which is an easy setting. With the full Indian list (190k brands, last bar) the same step has far more look-alikes to confuse, and the dataset's Bangladeshi brands are often not in the Indian list at all.",
                "Real prescriptions are harder than single cropped words: full pages, mixed languages, abbreviations and poor photos. That is why every uncertain line must be confirmed by a person.",
                f"Models used in this run: {', '.join(f'{k} ({v} images)' for k, v in ev['models_used'].items())}. Run on {ev['ran_at']} IST.",
            ]:
                with ui.row().classes("gap-2 no-wrap items-start"):
                    ui.icon("arrow_right", size="22px").classes("accent-text")
                    ui.label(text).classes("t16 text2").style("line-height: 1.55")
