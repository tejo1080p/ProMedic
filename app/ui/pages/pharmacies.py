"""Pharmacies: map and list of nearby pharmacies from OpenStreetMap."""

from nicegui import run, ui

from app.services import pharmacy
from app.ui import theme


@ui.page("/pharmacies")
def pharmacies_page() -> None:
    with theme.page_shell("/pharmacies", "Pharmacies", "Find pharmacies near you on OpenStreetMap"):
        with ui.card().classes("card w-full gap-3"):
            with ui.row().classes("w-full items-end gap-3").style("flex-wrap: wrap"):
                place = (
                    ui.input("Area or city", placeholder="e.g. Koramangala, Bengaluru")
                    .props("outlined dense clearable")
                    .classes("grow")
                    .style("min-width: 220px")
                )
                radius = (
                    ui.select({1: "1 km", 3: "3 km", 5: "5 km", 10: "10 km"}, value=3, label="Distance")
                    .props("outlined dense")
                    .classes("w-28")
                )
                go = ui.button("Find pharmacies", icon="search").props("unelevated color=primary no-caps")
                loc = ui.button("Use my location", icon="my_location").props("outline color=primary no-caps")
            ui.label(
                "Map data from OpenStreetMap contributors. Opening hours and phone numbers are shown only when listed there."
            ).classes("t12 text2")
        result = ui.column().classes("w-full gap-4")

        async def search(lat: float, lon: float, label: str) -> None:
            result.clear()
            with result:
                theme.skeleton(320)
            try:
                items = await run.io_bound(pharmacy.nearby, lat, lon, float(radius.value))
            except Exception:
                result.clear()
                with result:
                    theme.error_state("The map service is busy right now.", on_retry=lambda: search(lat, lon, label))
                return
            result.clear()
            with result:
                if not items:
                    theme.empty_state(
                        "No pharmacies are listed within this distance. Try a larger distance.", icon="location_off"
                    )
                    return
                with ui.row().classes("w-full gap-4 items-start").style("flex-wrap: wrap"):
                    with ui.card().classes("card p-0").style("flex: 1 1 420px; min-width: 280px; overflow: hidden"):
                        m = ui.leaflet(center=(lat, lon), zoom=14).classes("w-full").style("height: 440px")
                        m.marker(latlng=(lat, lon))
                        for it in items[:40]:
                            m.marker(latlng=(it["lat"], it["lon"]))
                    with ui.column().classes("gap-2").style("flex: 1 1 360px; min-width: 280px"):
                        ui.label(f"{len(items)} pharmacies near {label}").classes("t14 w600")
                        for it in items[:20]:
                            with ui.card().classes("card w-full gap-1 py-3"):
                                with ui.row().classes("w-full items-center justify-between no-wrap gap-2"):
                                    ui.label(it["name"]).classes("t14 w600 ellipsis")
                                    ui.label(f"{it['distance_km']} km").classes("t14 num text2")
                                ui.label(it["address"]).classes("t12 text2")
                                extra = " · ".join(x for x in [it.get("hours"), it.get("phone")] if x)
                                if extra:
                                    ui.label(extra).classes("t12 text2")
                                ui.link(
                                    "Directions",
                                    f"https://www.openstreetmap.org/directions?to={it['lat']},{it['lon']}",
                                    new_tab=True,
                                ).classes("t12 accent")

        async def by_place() -> None:
            text = (place.value or "").strip()
            if len(text) < 3:
                ui.notify("Please type an area or city.", type="warning")
                return
            go.props("loading")
            try:
                g = await run.io_bound(pharmacy.geocode, text)
            except Exception:
                ui.notify("We could not look up that place right now.", type="negative")
                return
            finally:
                go.props(remove="loading")
            if not g:
                ui.notify("We could not find that place in India. Try a nearby city.", type="warning")
                return
            await search(g[0], g[1], text)

        async def by_gps() -> None:
            try:
                pos = await ui.run_javascript(
                    "new Promise((res, rej) => navigator.geolocation.getCurrentPosition("
                    "p => res([p.coords.latitude, p.coords.longitude]), e => res(null), {timeout: 8000}))",
                    timeout=12,
                )
            except Exception:
                pos = None
            if not pos:
                ui.notify("Location is blocked or unavailable. Type an area instead.", type="warning")
                return
            await search(pos[0], pos[1], "you")

        go.on_click(by_place)
        place.on("keydown.enter", by_place)
        loc.on_click(by_gps)
        with result:
            theme.empty_state("Type an area or use your location to see pharmacies on the map.", icon="local_pharmacy")
