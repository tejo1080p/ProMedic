"""Scan page: Capture -> Review -> Confirm -> Saved.

Review: the cleaned photo with a box over every detected line (left) and one card per medicine (right).
Hovering a card highlights its box. Green lines are accepted; amber and red lines must be confirmed or corrected by
a person before Save is enabled. The photo is held in memory for this visit only and never stored.
"""

import asyncio
import html
import io
import pathlib
import uuid
from dataclasses import asdict

from nicegui import app, events, run, ui
from PIL import Image

from app.repositories import records
from app.services import pipeline
from app.services.imaging import decode_image  # noqa: F401  (validates early errors in one place)
from app.ui import theme

SAMPLES = pathlib.Path(__file__).resolve().parents[1] / "static" / "samples"
SAMPLE_DEFS = [
    ("clear", "Clear handwriting", "check_circle"),
    ("messy", "Messy, tilted photo", "gesture"),
    ("blurry", "Blurry photo (retake demo)", "blur_on"),
]
KIND = {"green": "success", "amber": "warning", "red": "danger"}
LABEL = {"green": "Confident", "amber": "Check", "red": "Unreadable"}
STROKE = {"green": "#16A34A", "amber": "#D97706", "red": "#DC2626"}
QTY = {0: "0", 0.5: "½", 1: "1", 1.5: "1½", 2: "2", 3: "3", 4: "4"}
STEPS = ["Capture", "Review", "Confirm", "Saved"]
MAX_BYTES = 5 * 1024 * 1024


def _sid() -> str:
    return app.storage.browser.setdefault("sid", uuid.uuid4().hex)


def _svg(lines: list[dict], w: int, h: int, active: int | None) -> str:
    out = []
    for ln in lines:
        x, y, bw, bh = ln["bbox"]
        if bw <= 0 or bh <= 0:
            continue
        on = ln["idx"] == active
        color = STROKE[ln["status"]]
        out.append(
            f'<rect x="{x * w:.0f}" y="{y * h:.0f}" width="{bw * w:.0f}" height="{bh * h:.0f}" rx="6" '
            f'fill="{color}" fill-opacity="{0.28 if on else 0.08}" stroke="{color}" '
            f'stroke-width="{5 if on else 2.5}"/>'
        )
        out.append(
            f'<text x="{x * w + 6:.0f}" y="{y * h - 6:.0f}" font-size="{max(18, h // 55)}" fill="{color}" '
            f'font-family="Inter,sans-serif" font-weight="600">{ln["idx"] + 1}</text>'
        )
    return "".join(out)


def _stepper(step: int) -> None:
    with ui.row().classes("w-full items-center gap-2 no-wrap").style("overflow-x: auto"):
        for i, name in enumerate(STEPS, 1):
            done, cur = i < step, i == step
            with ui.row().classes("items-center gap-2 no-wrap"):
                bg = "var(--accent)" if (done or cur) else "transparent"
                fg = "#fff" if (done or cur) else "var(--text2)"
                ui.html(
                    f'<div style="width:28px;height:28px;border-radius:999px;display:flex;align-items:center;'
                    f"justify-content:center;font-size:13px;font-weight:600;background:{bg};color:{fg};"
                    f'border:1px solid {"var(--accent)" if (done or cur) else "var(--border)"}">'
                    f"{'&#10003;' if done else i}</div>",
                    sanitize=False,
                )
                ui.label(name).classes("t14 " + ("w600 text1" if cur else "text2"))
            if i < len(STEPS):
                ui.element("div").style("flex: 1 1 24px; min-width: 24px; height: 1px; background: var(--border)")


@ui.page("/scan")
def scan_page() -> None:
    with theme.page_shell("/scan", "Scan a prescription", "Capture, review each line, confirm, then save"):
        S: dict = {
            "step": 1,
            "res": None,
            "lines": [],
            "header": {},
            "confirmed": set(),
            "active": None,
            "w": 1,
            "h": 1,
            "source": "upload",
            "img": None,
            "saved": None,
            "data": None,
        }
        stepper_box = ui.column().classes("w-full")
        body = ui.column().classes("w-full gap-4")

        def set_step(n: int) -> None:
            S["step"] = n
            stepper_box.clear()
            with stepper_box:
                _stepper(n)
            render()

        # ------------------------------------------------------------ capture
        def show_capture() -> None:
            with body:
                with ui.card().classes("card w-full gap-3"):
                    ui.label("Add a prescription photo").classes("t16 w600")
                    ui.label(
                        "Use a clear, well-lit photo of the whole page. JPG, PNG or WebP, up to 5 MB. "
                        "The photo is used only to read the text and is never saved."
                    ).classes("t14 text2")
                    up = (
                        ui.upload(
                            on_upload=on_upload,
                            auto_upload=True,
                            max_file_size=MAX_BYTES,
                            on_rejected=lambda: ui.notify(
                                "That file is too large or not an image (limit 5 MB).", type="warning"
                            ),
                            label="Drop a prescription photo here, or click to choose a file",
                        )
                        .props('accept="image/*" flat bordered')
                        .classes("w-full")
                    )
                    with ui.row().classes("gap-3 items-center"):
                        cam = ui.button("Use camera", icon="photo_camera").props("outline color=primary no-caps")
                        cam.on_click(
                            lambda: ui.run_javascript(
                                f"const i=document.querySelector('#c{up.id} input[type=file]');"
                                "i.setAttribute('capture','environment');i.click();"
                            )
                        )
                        ui.label("On a phone this opens the rear camera.").classes("t12 text2")
                with ui.card().classes("card w-full gap-3"):
                    ui.label("Or try a sample (synthetic, no real patient data)").classes("t16 w600")
                    with ui.row().classes("gap-2"):
                        for key, label, icon in SAMPLE_DEFS:
                            ui.button(label, icon=icon, on_click=lambda k=key: use_sample(k)).props(
                                "flat no-caps"
                            ).classes("chip")
                show_history()

        def show_history() -> None:
            try:
                recs = records.list_for_session(_sid(), 5)
            except Exception:
                return
            if not recs:
                return
            with ui.card().classes("card w-full gap-2"):
                ui.label("Your saved records in this browser").classes("t16 w600")
                for r in recs:
                    with ui.row().classes("w-full items-center justify-between gap-2"):
                        ui.label(
                            f"{r['doctor'] or 'Doctor not read'} · {r['date'] or 'no date'} · "
                            f"{len(r['lines'])} medicines"
                        ).classes("t14")
                        ui.label(", ".join(x["medicine"] for x in r["lines"])[:80]).classes("t12 text2 ellipsis")

        async def on_upload(e: events.UploadEventArguments) -> None:
            data = await e.file.read()
            if len(data) > MAX_BYTES:
                ui.notify("That photo is larger than 5 MB.", type="warning")
                return
            await process(data, sample=False, source="upload")

        async def use_sample(key: str) -> None:
            await process((SAMPLES / f"{key}.jpg").read_bytes(), sample=key != "blurry", source="sample")

        # ------------------------------------------------------------ processing
        async def process(data: bytes, sample: bool, force: bool = False, source: str | None = None) -> None:
            S["data"] = data
            if source:
                S["source"] = source
            body.clear()
            done: list[str] = []
            with body:
                with ui.card().classes("card w-full gap-2"):
                    ui.label("Reading your prescription").classes("t16 w600")
                    rows = {}
                    for key, label in pipeline.STEPS:
                        with ui.row().classes("items-center gap-3 no-wrap"):
                            ic = ui.icon("radio_button_unchecked", size="20px").classes("text2")
                            lb = ui.label(label).classes("t14 text2")
                        rows[key] = (ic, lb)
                    ui.label("This usually takes 10 to 30 seconds.").classes("t12 text2")
                    timer = ui.timer(0.4, lambda: tick())

            def tick() -> None:
                keys = [k for k, _ in pipeline.STEPS]
                cur = done[-1] if done else None
                for k, (ic, lb) in rows.items():
                    if cur is None:
                        continue
                    if keys.index(k) < keys.index(cur):
                        ic.props("name=check_circle").style("color: var(--success)")
                        lb.classes(remove="text2", add="text1")
                    elif k == cur:
                        ic.props("name=autorenew").style("color: var(--accent-text)").classes("animate-spin")
                        lb.classes(remove="text2", add="text1 w500")

            try:
                res = await run.io_bound(pipeline.analyze, data, sample=sample, force=force, on_step=done.append)
            except Exception as e:
                timer.cancel()
                body.clear()
                msg = (
                    str(e)
                    if isinstance(e, (ValueError, RuntimeError)) and len(str(e)) < 160
                    else "We could not read this photo right now. Please try again."
                )
                with body:
                    theme.error_state(msg, on_retry=lambda: process(data, sample, force))
                    ui.button("Choose another photo", on_click=lambda: set_step(1)).props("flat no-caps color=primary")
                return
            timer.cancel()
            if res.retake:
                show_retake(res)
                return
            if not res.lines:
                body.clear()
                with body:
                    theme.empty_state(
                        "No medicine lines were found on this page. Try a clearer photo of the prescription.",
                        "Choose another photo",
                        lambda: set_step(1),
                        icon="search_off",
                    )
                return
            S["res"], S["header"] = res, dict(res.header)
            S["lines"] = [asdict(ln) for ln in res.lines]
            S["confirmed"] = {ln["idx"] for ln in S["lines"] if ln["status"] == "green"}
            im = Image.open(io.BytesIO(res.image_jpeg))
            S["img"], (S["w"], S["h"]) = im, im.size
            set_step(2)

        def show_retake(res) -> None:
            body.clear()
            q = res.quality
            with body:
                with ui.card().classes("card w-full gap-3"):
                    with ui.row().classes("items-center gap-2"):
                        ui.icon("replay", size="22px").style("color: var(--warning)")
                        ui.label("Please retake this photo").classes("t16 w600")
                    for issue in q["issues"]:
                        with ui.row().classes("gap-2 no-wrap items-start"):
                            ui.icon("arrow_right", size="20px").classes("accent")
                            ui.label(issue).classes("t14 text1")
                    ui.label(
                        f"Sharpness {q['blur_score']} (needs 60 or more) · brightness {q['brightness']} (needs 70 or more)"
                    ).classes("t12 text2 num")
                    with ui.row().classes("gap-3"):
                        ui.button(
                            "Retake or choose another photo", icon="photo_camera", on_click=lambda: set_step(1)
                        ).props("unelevated color=primary no-caps")
                        ui.button(
                            "Use this photo anyway", on_click=lambda: process(S["data"], False, force=True)
                        ).props("flat no-caps color=primary")

        # ------------------------------------------------------------ review
        def pending() -> list[dict]:
            return [ln for ln in S["lines"] if ln["idx"] not in S["confirmed"] or not ln["medicine"].strip()]

        def set_active(i: int | None) -> None:
            S["active"] = i
            if S.get("viewer") is not None:
                S["viewer"].set_content(_svg(S["lines"], S["w"], S["h"], i))

        def show_review() -> None:
            lines = S["lines"]
            with body:
                with ui.row().classes("w-full gap-6 items-start").style("flex-wrap: wrap"):
                    with (
                        ui.column()
                        .classes("gap-2")
                        .style("flex: 1 1 380px; min-width: 280px; max-width: 560px; position: sticky; top: 72px")
                    ):
                        S["viewer"] = (
                            ui.interactive_image(S["img"], content=_svg(lines, S["w"], S["h"], None), sanitize=False)
                            .classes("w-full")
                            .style("border: 1px solid var(--border); border-radius: 12px")
                        )
                        ui.label(
                            "Boxes: green confident, amber check, red unreadable. Hover a medicine to see its box."
                        ).classes("t12 text2")
                        meta = S["res"].meta
                        ui.label(
                            f"Read by {meta.get('model', '?')}{' (cached sample)' if meta.get('cached') else ''} in "
                            f"{meta.get('ms_total', 0) / 1000:.1f} s"
                        ).classes("t12 text2")
                    with ui.column().classes("gap-3").style("flex: 1 1 460px; min-width: 300px"):
                        with ui.card().classes("card w-full gap-2"):
                            ui.label("From the printed header").classes("t14 w600")
                            with ui.row().classes("gap-3 w-full"):
                                ui.input("Doctor").props("outlined dense").bind_value(S["header"], "doctor").classes(
                                    "grow"
                                )
                                ui.input("Date").props("outlined dense").bind_value(S["header"], "date").classes("w-40")
                        cards_box = ui.column().classes("gap-3 w-full")
                        action = ui.row().classes("w-full items-center justify-between gap-3")

                        def refresh_action() -> None:
                            action.clear()
                            todo = pending()
                            with action:
                                if todo:
                                    ui.label(
                                        f"{len(todo)} line{'s' if len(todo) != 1 else ''} still need a check"
                                    ).classes("t14 w500").style("color: var(--warning)")
                                else:
                                    ui.label("All lines checked").classes("t14 w500").style("color: var(--success)")
                                btn = ui.button(
                                    "Review and confirm", icon="task_alt", on_click=lambda: set_step(3)
                                ).props("unelevated color=primary no-caps")
                                if todo or not S["lines"]:
                                    btn.props("disable")
                                    btn.tooltip("Confirm or correct every amber and red line first")

                        def draw_cards() -> None:
                            cards_box.clear()
                            with cards_box:
                                for ln in S["lines"]:
                                    line_card(ln, refresh_action, draw_cards)
                            refresh_action()

                        draw_cards()
                with ui.row().classes("gap-2"):
                    ui.button("Start over", icon="restart_alt", on_click=lambda: set_step(1)).props(
                        "flat no-caps color=primary"
                    )

        def line_card(ln: dict, refresh_action, redraw) -> None:
            i = ln["idx"]
            confirmed = i in S["confirmed"] and ln["medicine"].strip()
            with ui.card().classes("card w-full gap-3").style(f"border-left: 4px solid {STROKE[ln['status']]}") as card:
                card.on("mouseenter", lambda i=i: set_active(i))
                card.on("mouseleave", lambda: set_active(None))
                with ui.row().classes("w-full items-center justify-between gap-2 no-wrap"):
                    with ui.row().classes("items-center gap-2 no-wrap"):
                        ui.label(f"{i + 1}").classes("t14 w600 text2")
                        theme.pill(f"{LABEL[ln['status']]} {int(ln['confidence'] * 100)}%", KIND[ln["status"]]).tooltip(
                            "How sure the system is: model confidence, match to a real medicine, and margin "
                            "over the next candidate"
                        )
                        if confirmed and ln["status"] != "green":
                            theme.pill("Confirmed", "accent")
                    ui.button(icon="delete", on_click=lambda i=i: remove(i, refresh_action, redraw)).props(
                        'flat round dense aria-label="Remove this line"'
                    ).tooltip("Remove this line")
                ui.label(f"As written: {ln['raw_text']}").classes("t12 text2 mono").style("word-break: break-word")

                def on_med(e, ln=ln, i=i) -> None:
                    if e.value != ln["medicine"]:
                        ln["medicine"] = e.value
                        if e.value.strip():
                            S["confirmed"].add(i)
                        else:
                            S["confirmed"].discard(i)
                        refresh_action()

                med = (
                    ui.input("Medicine", value=ln["medicine"], on_change=on_med)
                    .props("outlined dense")
                    .classes("w-full")
                )
                if ln["candidates"]:
                    with ui.row().classes("gap-2 items-center"):
                        ui.label("Did you mean").classes("t12 text2")
                        for c in ln["candidates"]:

                            def pick(c=c, ln=ln, i=i, med=med) -> None:
                                med.value = c["name"]
                                ln["medicine"] = c["name"]
                                if c.get("form") and not ln["form"]:
                                    ln["form"] = c["form"]
                                S["confirmed"].add(i)
                                redraw()

                            tip = f"{int(c['score'] * 100)}% match" + (
                                ""
                                if c.get("strength_ok") is not False
                                else "; written strength not found for this brand"
                            )
                            ui.button(c["name"], on_click=pick).props("flat no-caps dense").classes("chip").tooltip(tip)
                else:
                    ui.label("No close medicine found. Type the name you read.").classes("t12 text2")
                with ui.row().classes("gap-3 w-full"):
                    ui.input("Strength").props("outlined dense").bind_value(ln, "strength").classes("w-28")
                    ui.input("Form").props("outlined dense").bind_value(ln, "form").classes("w-32")
                    ui.number("Days", min=0, max=365, precision=0).props("outlined dense").bind_value(
                        ln, "duration_days"
                    ).classes("w-24")
                with ui.row().classes("gap-3 w-full"):
                    for slot, label in (("morning", "Morning"), ("afternoon", "Afternoon"), ("night", "Night")):
                        ui.select(
                            QTY,
                            label=label,
                            value=ln[slot],
                            on_change=lambda e, s=slot, ln=ln: ln.__setitem__(s, e.value),
                        ).props("outlined dense").classes("w-28")
                if ln.get("frequency_code"):
                    ui.label(
                        f"Written as {ln['frequency_code']}"
                        + (f" · {ln['instructions']}" if ln.get("instructions") else "")
                    ).classes("t12 text2")
                for w in ln.get("warnings", []):
                    with ui.row().classes("gap-2 no-wrap items-start"):
                        ui.icon("warning", size="18px").style("color: var(--warning)")
                        ui.label(w).classes("t12 text1")
                if ln["status"] != "green" and i not in S["confirmed"] and ln["medicine"].strip():
                    ui.button(
                        "This is correct", icon="check", on_click=lambda i=i: (S["confirmed"].add(i), redraw())
                    ).props("outline color=primary no-caps dense")

        def remove(i: int, refresh_action, redraw) -> None:
            S["lines"] = [ln for ln in S["lines"] if ln["idx"] != i]
            S["confirmed"].discard(i)
            set_active(None)
            redraw()

        # ------------------------------------------------------------ confirm and saved
        def schedule_chips(ln: dict) -> None:
            with ui.row().classes("gap-1 items-center"):
                for slot, label in (("morning", "Morning"), ("afternoon", "Afternoon"), ("night", "Night")):
                    q = ln[slot]
                    ui.html(
                        f'<span class="pill {"pill-accent" if q else "pill-neutral"}">{label} {html.escape(QTY.get(q, str(q)))}</span>',
                        sanitize=False,
                    )
                if ln.get("duration_days"):
                    ui.html(f'<span class="pill pill-neutral">{int(ln["duration_days"])} days</span>', sanitize=False)

        def show_confirm() -> None:
            with body:
                with ui.card().classes("card w-full gap-3"):
                    ui.label("Check the final list").classes("t16 w600")
                    ui.label("This is what will be saved. Nothing is saved until you press Save record.").classes(
                        "t14 text2"
                    )
                    for ln in S["lines"]:
                        with (
                            ui.row()
                            .classes("w-full items-center justify-between gap-2")
                            .style("padding: 8px 0; border-bottom: 1px solid var(--border)")
                        ):
                            with ui.column().classes("gap-0"):
                                ui.label(f"{ln['medicine']} {ln.get('strength') or ''}".strip()).classes("t14 w600")
                                if ln.get("form") or ln.get("instructions"):
                                    ui.label(
                                        " · ".join(x for x in [ln.get("form"), ln.get("instructions")] if x)
                                    ).classes("t12 text2")
                            schedule_chips(ln)
                    with ui.row().classes("gap-3 mt-2"):
                        ui.button("Back to review", icon="arrow_back", on_click=lambda: set_step(2)).props(
                            "flat no-caps color=primary"
                        )
                        ui.button("Save record", icon="save", on_click=save).props("unelevated color=primary no-caps")

        async def save() -> None:
            try:
                rid = await run.io_bound(records.save_confirmed, _sid(), S["header"], S["lines"], S["source"])
            except Exception:
                ui.notify("We could not save the record. Please try again.", type="negative")
                return
            S["saved"] = rid
            ui.notify("Record saved", type="positive")
            set_step(4)

        def show_saved() -> None:
            with body:
                with ui.card().classes("card w-full gap-3"):
                    with ui.row().classes("items-center gap-2"):
                        ui.icon("check_circle", size="24px").style("color: var(--success)")
                        ui.label("Record saved").classes("t16 w600")
                    ui.label(
                        "Only the confirmed text was saved. The photo was not stored. Any corrections you made are kept "
                        "as anonymous test data to improve the system."
                    ).classes("t14 text2")
                    for ln in S["lines"]:
                        with ui.row().classes("w-full items-center justify-between gap-2"):
                            ui.label(f"{ln['medicine']} {ln.get('strength') or ''}".strip()).classes("t14 w500")
                            schedule_chips(ln)
                    ui.button("Scan another prescription", icon="add_a_photo", on_click=lambda: set_step(1)).props(
                        "unelevated color=primary no-caps"
                    ).classes("mt-2")

        def render() -> None:
            body.clear()
            S["viewer"] = None
            {1: show_capture, 2: show_review, 3: show_confirm, 4: show_saved}[S["step"]]()

        set_step(1)
        _ = asyncio  # kept for clarity: handlers above are coroutines scheduled by NiceGUI
