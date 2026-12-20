"""Main page: the map and the list of the user's devices."""
from nicegui import app, ui
from starlette.responses import RedirectResponse

import db
import jamming_zones


@ui.page("/", dark=True)
async def map_page():
    """Show the main page (the map), or send the user to the login page."""
    # app.storage.user = this visitor's saved data. user_id is set when they log in
    if "user_id" not in app.storage.user:
        return RedirectResponse("/login")
    user_id = app.storage.user["user_id"]

    def log_out():
        """Log the user out, and send them to the login page."""
        app.storage.user.clear()
        ui.navigate.to("/login")

    labels = {}  # device id -> the label with its location and status
    markers = {}  # device id -> the marker that shows where it is on the map

    async def update_devices():
        """Show the user's devices in the sidebar and on the map, with their newest location and status.

        Runs when the page loads, and then every 2 seconds (ui.timer).
        A device that isn't in the sidebar yet gets a new card. For the rest, only
        the text in the card is changed, because rebuilding the cards makes them flash 😡😡😡.
        """
        for device in await db.get_devices(user_id):
            if device["id"] not in labels:
                with device_list, ui.card().props("flat").classes("w-full gap-1"): # i don't like glowies 😡
                    ui.label(device["device_name"]).classes("font-bold")
                    # whitespace-pre-line = show \n as a new line
                    labels[device["id"]] = ui.label().classes("whitespace-pre-line")
            if device["status"] is None:
                text = "No data yet"
            else:
                # .4f = show 4 decimals 😍
                text = (f"Location: {device['latitude']:.4f}, {device['longitude']:.4f}\n"
                        f"Status: {device['status']}")
                # The time the GPS measured it (in the database's time zone). %d-%m-%Y = day-month-year
                if device["device_timestamp"] is not None:
                    text += f"\nTime: {device['device_timestamp']:%d-%m-%Y %H:%M:%S}"
                position = (device["latitude"], device["longitude"])
                if device["id"] in markers:
                    markers[device["id"]].move(*position)  # * = give the two numbers as two arguments
                else:
                    # title = the text shown when you hover over the marker
                    markers[device["id"]] = leaflet_map.marker(latlng=position, options={"title": device["device_name"]})
            labels[device["id"]].set_text(text)

    dots = {}  # measurement id -> (its position and if it was jammed, its dot on the map)

    async def update_dots():
        """Show every position the user's devices have been at in the last 24 hours as small dots.

        Red = jamming was detected there, blue = no jamming.

        Runs when the page loads, and then every 10 seconds (ui.timer).
        """
        positions = {row["id"]: (row["latitude"], row["longitude"], row["jammed"])
                     for row in await db.get_positions(user_id)}

        # Remove dots that are too old, or have changed (the newest measurement is updated until the minute is over).
        # list() makes a copy, because you can't delete from a dict while looping through it
        for measurement_id, (position, dot) in list(dots.items()):
            if positions.get(measurement_id) != position:
                leaflet_map.remove_layer(dot)
                del dots[measurement_id]

        # Add the dots that aren't on the map yet
        for measurement_id, position in positions.items():
            if measurement_id not in dots:
                # interactive False = the mouse ignores the dot, so you can still hover over the hexagon under it
                # pane = which layer of the map to draw on. shadowPane is above the hexagons, but below the pins
                lat, lon, jammed = position
                dot = leaflet_map.generic_layer(name="circleMarker", args=[(lat, lon), {
                    "radius": 5, "weight": 1, "color": "white", "fillOpacity": 0.9,
                    "fillColor": "#dc2626" if jammed else "#2563eb",
                    "interactive": False, "pane": "shadowPane"}])
                dots[measurement_id] = (position, dot)

    # Colours and spacing are Tailwind classes, e.g. bg-slate-900 = very dark blue
    with ui.header().classes("items-center bg-slate-900"):
        ui.label("LOGO")
        ui.space()  # Pushes the rest to the right
        ui.label(f"Logged in as {app.storage.user['username']}")
    # behavior=desktop = keep the drawer visible on small screens too
    # p-0 and gap-0 = no empty space around and between the two parts
    with ui.left_drawer(value=True).props("behavior=desktop width=340").classes("p-0"):
        with ui.row().classes("w-full h-full no-wrap gap-0"):
            # Icon bar: a tooltip shows the name when you hover over an icon
            with ui.column().classes("w-18 h-full items-center gap-2 py-2 bg-slate-950"):
                ui.button(icon="map").tooltip("Map")  # Not flat = blue, because it's the current page
                ui.button(icon="settings", on_click=lambda: ui.navigate.to("/settings")).props("flat color=white").tooltip("Settings") # currently leads to nothing but Tera will add
                ui.button(icon="info", on_click=lambda: ui.navigate.to("/info")).props("flat color=white").tooltip("Info") # Add later im lazy
                ui.space()  # Pushes the rest to the bottom
                ui.button(icon="logout", on_click=log_out).props("flat color=white").tooltip("Log out")

            # Device list: grow = take the rest of the drawer's width 🫩
            with ui.column().classes("grow h-full p-4 bg-slate-800 overflow-auto no-wrap") as device_list:
                ui.label("Dev").classes("text-xl")

    # absolute-full = fill all the space that's left. h-full is needed too,
    # because NiceGUI makes maps 16rem tall by default
    leaflet_map = ui.leaflet(center=(57.015, 9.986), zoom=11).classes("absolute-full h-full")
    jamming_zones.add_to(leaflet_map)  # Coloured hexagons where jamming is reported

    # Must be after the map is made, because they put markers on it
    await update_devices()
    await update_dots()
    ui.timer(2, update_devices)  # Every 2 seconds (this is what was mentioned in docstring 😁😁😁😁😁😁😁😁)
    ui.timer(10, update_dots)
