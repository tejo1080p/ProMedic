"""Ask documents: upload medical PDFs (kept in memory for this visit only) and ask questions with cited sources."""

import uuid

from nicegui import app, events, run, ui

from app.services import rag
from app.ui import theme

EXAMPLES = [
    "What are the main warning signs mentioned?",
    "What dose is recommended?",
    "Summarise the key advice in this document.",
]


def _sid() -> str:
    return app.storage.browser.setdefault("sid", uuid.uuid4().hex)


@ui.page("/documents")
def documents_page() -> None:
    with theme.page_shell(
        "/documents", "Ask documents", "Upload medical PDFs and ask questions. Answers cite the page."
    ):
        files_box = ui.column().classes("gap-2 w-full")
        convo = ui.column().classes("gap-4 w-full")
        busy = {"on": False}

        def render_files() -> None:
            files_box.clear()
            with files_box:
                names = rag.list_files(_sid())
                if names:
                    with ui.row().classes("gap-2 items-center"):
                        for n in names:
                            theme.pill(n, "accent")
                        theme.button("Clear documents", icon="delete", on_click=clear, kind="ghost")
                else:
                    theme.empty_state(
                        "No documents yet. Upload a PDF such as a leaflet or guideline to begin.", icon="description"
                    )

        def clear() -> None:
            rag.clear(_sid())
            convo.clear()
            render_files()
            ui.notify("Documents cleared", type=None)

        with ui.element("div").classes("card rise w-full").style("display:flex; flex-direction:column; gap:14px"):
            ui.label("Upload PDFs").classes("t22")
            ui.label(
                "Text PDFs up to 5 MB each. They are processed in memory for this visit and deleted after 2 hours or when you clear them."
            ).classes("t16 text2")

            async def on_upload(e: events.UploadEventArguments) -> None:
                data = await e.file.read()
                try:
                    info = await run.io_bound(rag.ingest_pdf, _sid(), e.file.name, data)
                    ui.notify(f"{info['file']}: {info['pages']} pages ready", type=None)
                except rag.PdfError as err:
                    ui.notify(str(err), type=None)
                except Exception:
                    ui.notify("We could not process that file. Please try another PDF.", type=None)
                render_files()

            up = (
                ui.upload(
                    on_upload=on_upload,
                    multiple=True,
                    auto_upload=True,
                    max_file_size=5 * 1024 * 1024,
                    on_rejected=lambda: ui.notify("Only PDF files up to 5 MB are accepted.", type=None),
                )
                .props('accept=".pdf,application/pdf"')
                .classes("hidden")
            )
            pick = f"const i=document.querySelector('#c{up.id} input[type=file]');"
            drop = ui.element("div").classes("drop").props('role="button" tabindex="0" aria-label="Choose PDF files"')
            with drop:
                ui.icon("upload_file", size="48px").classes("big-icon")
                ui.label("Drop PDF files here, or click to choose").classes("t18 w600")
                ui.label("Leaflets, guidelines or reports with selectable text").classes("t14 text2")
            drop.on("click", js_handler=f"() => {{{pick}i.click();}}")
            drop.on("keydown.enter", js_handler=f"() => {{{pick}i.click();}}")
            drop.on("dragover.prevent", js_handler="() => {}")
            drop.on(
                "drop.prevent",
                js_handler=f"(e) => {{{pick}i.files=e.dataTransfer.files;i.dispatchEvent(new Event('change',{{bubbles:true}}));}}",
            )
            render_files()

        with ui.element("div").classes("card rise w-full").style("display:flex; flex-direction:column; gap:14px"):
            q = (
                ui.input("Your question", placeholder="e.g. What are the side effects?")
                .props("outlined clearable")
                .classes("w-full")
            )
            with ui.row().classes("gap-2"):
                for ex in EXAMPLES:
                    ui.button(ex, on_click=lambda ex=ex: (q.set_value(ex), ask()), color=None).props(
                        "unelevated no-caps dense"
                    ).classes("chip")
            btn = theme.button("Ask question", icon="send")

        async def ask() -> None:
            text = (q.value or "").strip()
            if len(text) < 4:
                ui.notify("Please type a question of at least 4 characters.", type=None)
                return
            if busy["on"]:
                return
            busy["on"] = True
            btn.props("loading")
            with convo:
                card = (
                    ui.element("div").classes("card rise w-full").style("display:flex; flex-direction:column; gap:12px")
                )
            card.move(convo, target_index=0)
            with card:
                ui.label(text).classes("t18 w600")
                theme.skeleton(14, rows=3)
            try:
                r = await run.io_bound(rag.ask, _sid(), text)
            except Exception:
                card.clear()
                with card:
                    theme.error_state("We could not answer that right now.", on_retry=ask)
                return
            finally:
                busy["on"] = False
                btn.props(remove="loading")
            card.clear()
            with card:
                ui.label(text).classes("t18 w600")
                if r.get("error") == "no_documents":
                    theme.empty_state(r["answer"], icon="description")
                    return
                ui.label(r["answer"]).classes("t16 text1").style("line-height: 1.6; white-space: pre-wrap")
                if r.get("cached"):
                    theme.pill("Cached answer", "accent")
                if r["sources"]:
                    ui.label("Sources").classes("label-sm mt-2")
                    for s in r["sources"]:
                        with ui.expansion(f"{s['file']}, page {s['page']}").classes("w-full").props("dense"):
                            ui.label(s["text"]).classes("t13 text2").style("line-height: 1.5")

        btn.on_click(ask)
        q.on("keydown.enter", ask)
