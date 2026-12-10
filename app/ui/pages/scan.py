"""Scan page: Capture -> Review -> Confirm -> Saved, one guided flow.

Review: the cleaned photo with a box over every detected line (left) and one card per medicine (right).
Hovering a card highlights its box. Green lines are accepted; amber and red lines must be confirmed or corrected by
a person before Save is enabled. The photo is held in memory for this visit only and never stored.
"""

import html
import io
import pathlib
import uuid
from dataclasses import asdict

from nicegui import app, events, run, ui
from PIL import Image

from app.repositories import records
from app.services import pipeline
from app.ui import theme

SAMPLES = pathlib.Path(__file__).resolve().parents[1] / "static" / "samples"
app.add_static_files("/samples", str(SAMPLES))
SAMPLE_DEFS = [
    ("clear", "Clear handwriting"),
    ("messy", "Messy, tilted photo"),
    ("blurry", "Blurry photo (retake demo)"),
]
KIND = {"green": "success", "amber": "warning", "red": "danger"}
LABEL = {"green": "Confident", "amber": "Check", "red": "Unreadable"}
STATUS_VAR = {"green": "var(--ok)", "amber": "var(--warn)", "red": "var(--bad)"}
QTY_STEPS = [0, 0.5, 1, 1.5, 2, 3, 4]
QTY_TEXT = {0: "0", 0.5: "½", 1: "1", 1.5: "1½", 2: "2", 3: "3", 4: "4"}
SLOTS = [("morning", "Morning", "wb_twilight"), ("afternoon", "Afternoon", "wb_sunny"), ("night", "Night", "bedtime")]
STEPS = ["Capture", "Review", "Confirm", "Saved"]
MAX_BYTES = 5 * 1024 * 1024
CHECK_SVG = '<svg class="draw-check" viewBox="0 0 24 24" aria-hidden="true"><path d="M5 13l4 4L19 7"/></svg>'


def _sid() -> str:
    return app.storage.browser.setdefault("sid", uuid.uuid4().hex)


def _qty_text(q: float | None) -> str:
    return QTY_TEXT.get(q or 0, str(q))


def _svg(lines: list[dict], w: int, h: int, active: int | None) -> str:
    out = []
    for ln in lines:
        x, y, bw, bh = ln["bbox"]
        if bw <= 0 or bh <= 0:
            continue
        on = ln["idx"] == active
        color = STATUS_VAR[ln["status"]]
        out.append(
            f'<rect x="{x * w:.0f}" y="{y * h:.0f}" width="{bw * w:.0f}" height="{bh * h:.0f}" rx="10" '
            f'style="fill:{color};fill-opacity:{0.26 if on else 0.07};stroke:{color};stroke-width:{5 if on else 2.5}"/>'
        )
        out.append(
            f'<text x="{x * w + 8:.0f}" y="{y * h - 8:.0f}" font-size="{max(18, h // 55)}" style="fill:{color}" '
            f'font-family="DM Sans,sans-serif" font-weight="700">{ln["idx"] + 1}</text>'
        )
    return "".join(out)


def _static_dose(ln: dict) -> None:
    """Morning / Afternoon / Night chips (read-only) plus the number of days."""
    with ui.row().classes("gap-2 items-stretch"):
        for slot, label, icon in SLOTS:
            q = ln.get(slot) or 0
            with ui.element("div").classes("dose dose-static" + (" on" if q else "")):
                ui.icon(icon, size="22px")
                ui.label(_qty_text(q)).classes("q")
                ui.label(label).classes("l")
        if ln.get("duration_days"):
            with ui.element("div").classes("dose dose-static"):
                ui.icon("event", size="22px")
                ui.label(str(int(ln["duration_days"]))).classes("q")
                ui.label("Days").classes("l")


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
        with ui.element("div").classes("card").style("padding:16px 22px"):
            stepper = theme.Stepper(STEPS)
        body = ui.column().classes("w-full gap-5")

        def set_step(n: int) -> None:
            S["step"] = n
            stepper.set(n)
            render()

        # ------------------------------------------------------------ capture
        def show_capture() -> None:
            with body:
                with (
                    ui.element("div").classes("card rise w-full").style("display:flex; flex-direction:column; gap:16px")
                ):
                    ui.label("Add a prescription photo").classes("t22")
                    ui.label(
                        "Use a clear, well-lit photo of the whole page. JPG, PNG or WebP, up to 5 MB. "
                        "The photo is used only to read the text and is never saved."
                    ).classes("t16 text2")
                    up = (
                        ui.upload(
                            on_upload=on_upload,
                            auto_upload=True,
                            max_file_size=MAX_BYTES,
                            on_rejected=lambda: ui.notify(
                                "That file is too large or not an image (limit 5 MB).", type=None
                            ),
                        )
                        .props('accept="image/*"')
                        .classes("hidden")
                    )
                    pick = f"const i=document.querySelector('#c{up.id} input[type=file]');"
                    drop = (
                        ui.element("div")
                        .classes("drop")
                        .props('role="button" tabindex="0" aria-label="Choose a prescription photo"')
                    )
                    with drop:
                        ui.icon("photo_camera", size="52px").classes("big-icon")
                        ui.label("Drop a prescription photo here").classes("t18 w600")
                        ui.label("or choose one below").classes("t14 text2")
                    drop.on("click", js_handler=f"() => {{{pick}i.removeAttribute('capture');i.click();}}")
                    drop.on("keydown.enter", js_handler=f"() => {{{pick}i.removeAttribute('capture');i.click();}}")
                    drop.on("dragover.prevent", js_handler="() => {}")
                    drop.on(
                        "drop.prevent",
                        js_handler=f"(e) => {{{pick}i.files=e.dataTransfer.files;i.dispatchEvent(new Event('change',{{bubbles:true}}));}}",
                    )
                    with ui.row().classes("gap-3 items-center"):
                        cam_js = f"() => {{{pick}i.setAttribute('capture','environment');i.click();}}"
                        file_js = f"() => {{{pick}i.removeAttribute('capture');i.click();}}"
                        # Desktop: choose a file first. Phone: the camera is the main action.
                        b = theme.button("Choose photo", icon="upload", kind="primary").classes("gt-xs")
                        b.on("click", js_handler=file_js)
                        b = theme.button("Use camera", icon="photo_camera", kind="soft").classes("gt-xs")
                        b.on("click", js_handler=cam_js)
                        b = theme.button("Take photo", icon="photo_camera", kind="primary").classes("xs")
                        b.on("click", js_handler=cam_js)
                        b = theme.button("Choose from gallery", icon="photo_library", kind="soft").classes("xs")
                        b.on("click", js_handler=file_js)
                with (
                    ui.element("div").classes("card rise w-full").style("display:flex; flex-direction:column; gap:14px")
                ):
                    ui.label("Or try a sample").classes("t22")
                    ui.label("Synthetic prescriptions, no real patient data. One tap to see the whole flow.").classes(
                        "t14 text2"
                    )
                    with ui.element("div").style(
                        "display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:14px"
                    ):
                        for key, label in SAMPLE_DEFS:
                            with (
                                ui.element("button")
                                .classes("thumb")
                                .props(f'type="button" aria-label="{label}"')
                                .on("click", lambda k=key: use_sample(k))
                            ):
                                ui.html(f'<img src="/samples/{key}.jpg" alt="" loading="lazy">', sanitize=False)
                                ui.html(f'<div class="cap">{html.escape(label)}</div>', sanitize=False)
                show_history()

        def show_history() -> None:
            try:
                recs = records.list_for_session(_sid(), 5)
            except Exception:
                return
            if not recs:
                return
            with ui.element("div").classes("card w-full").style("display:flex; flex-direction:column; gap:10px"):
                ui.label("Your saved records in this browser").classes("t18 w600")
                for r in recs:
                    with ui.row().classes("w-full items-center justify-between gap-2"):
                        ui.label(
                            f"{r['doctor'] or 'Doctor not read'} · {r['date'] or 'no date'} · "
                            f"{len(r['lines'])} medicines"
                        ).classes("t14")
                        ui.label(", ".join(x["medicine"] for x in r["lines"])[:80]).classes("t13 text2 ellipsis")

        async def on_upload(e: events.UploadEventArguments) -> None:
            data = await e.file.read()
            if len(data) > MAX_BYTES:
                ui.notify("That photo is larger than 5 MB.", type=None)
                return
            await process(data, sample=False, source="upload")

        async def use_sample(key: str) -> None:
            await process((SAMPLES / f"{key}.jpg").read_bytes(), sample=key != "blurry", source="sample", sample_id=key)

        # ------------------------------------------------------------ processing
        async def process(
            data: bytes, sample: bool, force: bool = False, source: str | None = None, sample_id: str | None = None
        ) -> None:
            S["sample_id"] = sample_id if sample else None
            S["data"] = data
            if source:
                S["source"] = source
            body.clear()
            done: list[str] = []
            with body:
                with (
                    ui.element("div").classes("card rise w-full").style("display:flex; flex-direction:column; gap:10px")
                ):
                    ui.label("Reading your prescription").classes("t22")
                    rows = {}
                    for key, label in pipeline.STEPS:
                        with ui.row().classes("items-center gap-3 no-wrap"):
                            ic = ui.icon("radio_button_unchecked", size="24px").classes("text2")
                            lb = ui.label(label).classes("t16 text2")
                        rows[key] = (ic, lb)
                    ui.label("This usually takes 10 to 30 seconds.").classes("t14 text2")
                    timer = ui.timer(0.4, lambda: tick())

            def tick() -> None:
                keys = [k for k, _ in pipeline.STEPS]
                cur = done[-1] if done else None
                for k, (ic, lb) in rows.items():
                    if cur is None:
                        continue
                    if keys.index(k) < keys.index(cur):
                        ic.props("name=check_circle").style("color: var(--ok)")
                        lb.classes(remove="text2", add="text1")
                    elif k == cur:
                        ic.props("name=autorenew").style("color: var(--accent-text)").classes("animate-spin")
                        lb.classes(remove="text2", add="text1 w600")

            try:
                res = await run.io_bound(
                    pipeline.analyze, data, sample=sample, sample_id=S["sample_id"], force=force, on_step=done.append
                )
            except Exception as e:
                timer.cancel()
                body.clear()
                msg = (
                    str(e)
                    if isinstance(e, (ValueError, RuntimeError)) and len(str(e)) < 160
                    else "We could not read this photo right now. Please try again."
                )
                with body, ui.element("div").classes("card w-full"):
                    theme.error_state(msg, on_retry=lambda: process(data, sample, force, sample_id=sample_id))
                    with ui.row().classes("w-full justify-center"):
                        theme.button("Choose another photo", on_click=lambda: set_step(1), kind="ghost")
                return
            timer.cancel()
            if res.retake:
                show_retake(res)
                return
            if not res.lines:
                body.clear()
                with body, ui.element("div").classes("card w-full"):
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
            with (
                body,
                ui.element("div").classes("card rise w-full").style("display:flex; flex-direction:column; gap:14px"),
            ):
                with ui.row().classes("items-center gap-3"):
                    ui.icon("replay", size="28px").style("color: var(--warn-text)")
                    ui.label("Please retake this photo").classes("t22")
                for issue in q["issues"]:
                    with ui.row().classes("gap-2 no-wrap items-start"):
                        ui.icon("arrow_right", size="22px").classes("accent-text")
                        ui.label(issue).classes("t16 text1")
                ui.label(
                    f"Sharpness {q['blur_score']} (needs 60 or more) · brightness {q['brightness']} (needs 70 or more)"
                ).classes("t13 text2 num")
                with ui.row().classes("gap-3"):
                    theme.button("Retake or choose another photo", icon="photo_camera", on_click=lambda: set_step(1))
                    theme.button(
                        "Use this photo anyway", on_click=lambda: process(S["data"], False, force=True), kind="ghost"
                    )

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
                        .classes("gap-3")
                        .style("flex: 1 1 380px; min-width: 280px; max-width: 540px; position: sticky; top: 120px")
                    ):
                        with ui.element("div").classes("photo-wrap w-full"):
                            S["viewer"] = ui.interactive_image(
                                S["img"], content=_svg(lines, S["w"], S["h"], None), sanitize=False
                            ).classes("w-full")
                        ui.label(
                            "Boxes: green confident, amber check, red unreadable. Hover or tap a medicine to see its box."
                        ).classes("t13 text2")
                        meta = S["res"].meta
                        ui.label(
                            f"Read by {meta.get('model', '?')}{' (cached sample)' if meta.get('cached') else ''} in "
                            f"{meta.get('ms_total', 0) / 1000:.1f} s"
                        ).classes("t13 text2")
                    with ui.column().classes("gap-4").style("flex: 1 1 460px; min-width: 300px"):
                        with (
                            ui.element("div")
                            .classes("card rise w-full")
                            .style("display:flex; flex-direction:column; gap:12px")
                        ):
                            ui.label("From the printed header").classes("t18 w600")
                            with ui.row().classes("gap-3 w-full no-wrap"):
                                ui.input("Doctor").props("outlined").bind_value(S["header"], "doctor").classes("grow")
                                ui.input("Date").props("outlined").bind_value(S["header"], "date").classes("w-40")
                        cards_box = ui.column().classes("gap-4 w-full stagger")
                        action = ui.row().classes("w-full items-center justify-between gap-3")

                        def refresh_action() -> None:
                            action.clear()
                            todo = pending()
                            with action:
                                if todo:
                                    ui.label(
                                        f"{len(todo)} line{'s' if len(todo) != 1 else ''} still need a check"
                                    ).classes("t16 w600").style("color: var(--warn-text)")
                                else:
                                    ui.label("All lines checked").classes("t16 w600").style("color: var(--ok-text)")
                                btn = theme.button("Review and confirm", icon="task_alt", on_click=lambda: set_step(3))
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
                        theme.button("Start over", icon="restart_alt", on_click=lambda: set_step(1), kind="ghost")

        def dose_chip(ln: dict, slot: str, label: str, icon: str) -> None:
            def cur() -> float:
                return ln.get(slot) or 0

            with (
                ui.element("button")
                .classes("dose" + (" on" if cur() else ""))
                .props(f'type="button" aria-label="{label}: tap to change the amount"') as chip
            ):
                ui.icon(icon, size="22px")
                q = ui.label(_qty_text(cur())).classes("q")
                ui.label(label).classes("l")

            def bump() -> None:
                i = min(range(len(QTY_STEPS)), key=lambda k: abs(QTY_STEPS[k] - cur()))
                ln[slot] = QTY_STEPS[(i + 1) % len(QTY_STEPS)]
                q.set_text(_qty_text(ln[slot]))
                chip.classes(add="on") if ln[slot] else chip.classes(remove="on")

            chip.on("click", bump)

        def line_card(ln: dict, refresh_action, redraw) -> None:
            i = ln["idx"]
            confirmed = i in S["confirmed"] and ln["medicine"].strip()
            with ui.element("div").classes(f"med-card s-{ln['status']}") as card:
                card.on("mouseenter", lambda i=i: set_active(i))
                card.on("mouseleave", lambda: set_active(None))
                with ui.row().classes("w-full items-center justify-between gap-2 no-wrap"):
                    with ui.row().classes("items-center gap-3 no-wrap"):
                        ui.label(f"{i + 1}").classes("t18 w700 text2")
                        theme.pill(f"{LABEL[ln['status']]} {int(ln['confidence'] * 100)}%", KIND[ln["status"]]).tooltip(
                            "How sure the system is: model confidence, match to a real medicine, and margin "
                            "over the next candidate"
                        )
                        if confirmed:
                            ui.html(CHECK_SVG, sanitize=False).props('title="Confirmed"')
                    theme.button(
                        icon="delete", on_click=lambda i=i: remove(i, refresh_action, redraw), kind="ghost"
                    ).props('round aria-label="Remove this line"').classes("icon-btn").tooltip("Remove this line")
                ui.label(f"As written: {ln['raw_text']}").classes("t13 text2 mono").style("word-break: break-word")

                def on_med(e, ln=ln, i=i) -> None:
                    if e.value != ln["medicine"]:
                        ln["medicine"] = e.value
                        if e.value.strip():
                            S["confirmed"].add(i)
                        else:
                            S["confirmed"].discard(i)
                        refresh_action()

                med = ui.input("Medicine", value=ln["medicine"], on_change=on_med).props("outlined").classes("w-full")
                if ln["candidates"]:
                    ui.label("Did you mean").classes("label-sm")
                    with ui.row().classes("gap-2 items-center"):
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
                            ui.button(c["name"], on_click=pick, color=None).props("unelevated no-caps dense").classes(
                                "chip"
                            ).tooltip(tip)
                else:
                    ui.label("No close medicine found. Type the name you read.").classes("t14 text2")
                with ui.row().classes("gap-3 w-full no-wrap"):
                    ui.input("Strength").props("outlined").bind_value(ln, "strength").classes("w-32")
                    ui.input("Form").props("outlined").bind_value(ln, "form").classes("grow")
                ui.label("Dose (tap to change)").classes("label-sm")
                with ui.row().classes("gap-2 items-stretch w-full"):
                    for slot, label, icon in SLOTS:
                        dose_chip(ln, slot, label, icon)
                    days_lbl: dict = {}

                    def step_days(d: int, ln=ln, days_lbl=days_lbl) -> None:
                        v = max(0, min(365, int(ln.get("duration_days") or 0) + d))
                        ln["duration_days"] = v or None
                        days_lbl["v"].set_text(str(v))

                    with ui.element("div").classes("counter").props('role="group" aria-label="Days"'):
                        theme.button(icon="remove", on_click=lambda: step_days(-1), kind="ghost").props(
                            'round dense aria-label="Fewer days"'
                        ).classes("icon-btn")
                        days_lbl["v"] = ui.label(str(int(ln.get("duration_days") or 0))).classes("v")
                        theme.button(icon="add", on_click=lambda: step_days(1), kind="ghost").props(
                            'round dense aria-label="More days"'
                        ).classes("icon-btn")
                    ui.label("days").classes("t13 text2 self-center")
                if ln.get("frequency_code"):
                    ui.label(
                        f"Written as {ln['frequency_code']}"
                        + (f" · {ln['instructions']}" if ln.get("instructions") else "")
                    ).classes("t13 text2")
                for w in ln.get("warnings", []):
                    with ui.row().classes("gap-2 no-wrap items-start"):
                        ui.icon("warning", size="20px").style("color: var(--warn-text)")
                        ui.label(w).classes("t14 text1")
                if ln["status"] != "green" and i not in S["confirmed"] and ln["medicine"].strip():
                    theme.button(
                        "This is correct",
                        icon="check",
                        on_click=lambda i=i: (S["confirmed"].add(i), redraw()),
                        kind="soft",
                    )

        def remove(i: int, refresh_action, redraw) -> None:
            S["lines"] = [ln for ln in S["lines"] if ln["idx"] != i]
            S["confirmed"].discard(i)
            set_active(None)
            redraw()

        # ------------------------------------------------------------ confirm and saved
        def show_confirm() -> None:
            with (
                body,
                ui.element("div").classes("card rise w-full").style("display:flex; flex-direction:column; gap:14px"),
            ):
                ui.label("Check the final list").classes("t22")
                ui.label("This is what will be saved. Nothing is saved until you press Save record.").classes(
                    "t16 text2"
                )
                for ln in S["lines"]:
                    with ui.element("div").style("padding:14px 0; border-top:1px solid var(--border)"):
                        ui.label(f"{ln['medicine']} {ln.get('strength') or ''}".strip()).classes("t18 w600")
                        if ln.get("form") or ln.get("instructions"):
                            ui.label(" · ".join(x for x in [ln.get("form"), ln.get("instructions")] if x)).classes(
                                "t14 text2"
                            ).style("margin-bottom:8px")
                        _static_dose(ln)
                with ui.row().classes("gap-3 mt-2"):
                    theme.button("Back to review", icon="arrow_back", on_click=lambda: set_step(2), kind="ghost")
                    theme.button("Save record", icon="save", on_click=save)

        async def save() -> None:
            try:
                rid = await run.io_bound(records.save_confirmed, _sid(), S["header"], S["lines"], S["source"])
            except Exception:
                ui.notify("We could not save the record. Please try again.", type=None)
                return
            S["saved"] = rid
            set_step(4)

        def show_saved() -> None:
            with body:
                with ui.element("div").classes("rx-label print-area rise w-full"):
                    with ui.row().classes("w-full items-center justify-between gap-3"):
                        with ui.column().classes("gap-0"):
                            ui.label("Your medicines").classes("t32")
                            who = " · ".join(x for x in [S["header"].get("doctor"), S["header"].get("date")] if x)
                            ui.label(who or "Doctor and date not read").classes("t14 text2")
                        ui.icon("check_circle", size="40px").style("color: var(--ok)")
                    for ln in S["lines"]:
                        with ui.element("div").classes("row"):
                            with ui.column().classes("gap-0"):
                                ui.label(f"{ln['medicine']} {ln.get('strength') or ''}".strip()).classes("t18 w600")
                                sub = " · ".join(x for x in [ln.get("form"), ln.get("instructions")] if x)
                                if sub:
                                    ui.label(sub).classes("t13 text2")
                            _static_dose(ln)
                    ui.label(
                        "Not medical advice. Confirm medicines and doses with a pharmacist or your doctor. "
                        "Only the confirmed text was saved; the photo was not stored."
                    ).classes("t13 text2").style("margin-top:14px")
                with ui.row().classes("gap-3 no-print"):
                    theme.button("Print", icon="print", on_click=lambda: ui.run_javascript("window.print()"))
                    theme.button(
                        "Scan another prescription", icon="add_a_photo", on_click=lambda: set_step(1), kind="soft"
                    )

        def render() -> None:
            body.clear()
            S["viewer"] = None
            {1: show_capture, 2: show_review, 3: show_confirm, 4: show_saved}[S["step"]]()

        set_step(1)
