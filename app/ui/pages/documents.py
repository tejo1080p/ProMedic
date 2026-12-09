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
                        ui.button("Clear documents", icon="delete", on_click=clear).props(
                            "flat dense no-caps color=primary"
                        )
                else:
                    theme.empty_state(
                        "No documents yet. Upload a PDF such as a leaflet or guideline to begin.", icon="description"
                    )

        def clear() -> None:
            rag.clear(_sid())
            convo.clear()
            render_files()
            ui.notify("Documents cleared", type="positive")

        with ui.card().classes("card w-full gap-3"):
            ui.label("Upload PDFs").classes("t16 w600")
            ui.label(
                "Text PDFs up to 5 MB each. They are processed in memory for this visit and deleted after 2 hours or when you clear them."
            ).classes("t14 text2")

            async def on_upload(e: events.UploadEventArguments) -> None:
                data = await e.file.read()
                try:
                    info = await run.io_bound(rag.ingest_pdf, _sid(), e.file.name, data)
                    ui.notify(f"{info['file']}: {info['pages']} pages ready", type="positive")
                except rag.PdfError as err:
                    ui.notify(str(err), type="warning")
                except Exception:
                    ui.notify("We could not process that file. Please try another PDF.", type="negative")
                render_files()

            ui.upload(
                on_upload=on_upload,
                multiple=True,
                auto_upload=True,
                max_file_size=5 * 1024 * 1024,
                on_rejected=lambda: ui.notify("Only PDF files up to 5 MB are accepted.", type="warning"),
                label="Drop PDF files here, or click to choose",
            ).props('accept=".pdf,application/pdf" flat bordered').classes("w-full")
            render_files()

        with ui.card().classes("card w-full gap-3"):
            q = (
                ui.input("Your question", placeholder="e.g. What are the side effects?")
                .props("outlined dense clearable")
                .classes("w-full")
            )
            with ui.row().classes("gap-2"):
                for ex in EXAMPLES:
                    ui.button(ex, on_click=lambda ex=ex: (q.set_value(ex), ask())).props("flat no-caps dense").classes(
                        "chip"
                    )
            btn = ui.button("Ask question", icon="send").props("unelevated color=primary no-caps")

        async def ask() -> None:
            text = (q.value or "").strip()
            if len(text) < 4:
                ui.notify("Please type a question of at least 4 characters.", type="warning")
                return
            if busy["on"]:
                return
            busy["on"] = True
            btn.props("loading")
            with convo:
                card = ui.card().classes("card w-full gap-2")
            card.move(convo, target_index=0)
            with card:
                ui.label(text).classes("t16 w600")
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
                ui.label(text).classes("t16 w600")
                if r.get("error") == "no_documents":
                    theme.empty_state(r["answer"], icon="description")
                    return
                ui.label(r["answer"]).classes("t14 text1").style("line-height: 1.6; white-space: pre-wrap")
                if r.get("cached"):
                    theme.pill("Cached answer", "accent")
                if r["sources"]:
                    ui.label("Sources").classes("t12 text2 w500 mt-2")
                    for s in r["sources"]:
                        with ui.expansion(f"{s['file']}, page {s['page']}").classes("w-full").props("dense"):
                            ui.label(s["text"]).classes("t12 text2").style("line-height: 1.5")

        btn.on_click(ask)
        q.on("keydown.enter", ask)
