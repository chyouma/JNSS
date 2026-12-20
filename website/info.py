"""Info page."""
from nicegui import app, ui
from starlette.responses import RedirectResponse

import jamming_zones

# The dot colours must match map_page.py
RED = "#dc2626"
BLUE = "#2563eb"
PIN = "#5898d4"

# (colour name, heading, when). The hexagon colours and limits come from jamming_zones.py
HEXAGONS = [
    ("red", "High level of jamming",
     f"{jamming_zones.MIN_VESSELS}+ vessels, and {jamming_zones.RED_SHARE:.0%} or more report jamming"),
    ("yellow", "Caution",
     f"{jamming_zones.MIN_VESSELS}+ vessels, and {jamming_zones.YELLOW_SHARE:.0%} to {jamming_zones.RED_SHARE:.0%} report jamming"),
    ("orange", "Warning, low accuracy",
     f"Under {jamming_zones.MIN_VESSELS} vessels, but {jamming_zones.ORANGE_SHARE:.0%} or more report jamming"),
]


def hexagon_icon(style):
    """Return an SVG hexagon drawn like the ones on the map (same colour, and dashed for orange)."""
    dash = f'stroke-dasharray="{style["dashArray"]}"' if "dashArray" in style else ""
    # points = the six corners, pointy at the top like on the map. 40 x 40 pixels
    return (f'<svg width="40" height="40" viewBox="0 0 40 40"><polygon '
            f'points="20,2 35.6,11 35.6,29 20,38 4.4,29 4.4,11" fill="{style["color"]}" '
            f'fill-opacity="{style["fillOpacity"]}" stroke="{style["color"]}" stroke-width="2" {dash}/></svg>')


def legend_item(icon, colour, heading, text):
    """Show an icon with a heading and a short explanation beside it."""
    with ui.row().classes("items-center no-wrap gap-3"):
        ui.icon(icon).classes("text-2xl").style(f"color: {colour}")
        with ui.column().classes("gap-0"):
            ui.label(heading).classes("font-bold")
            ui.label(text).classes("text-sm text-gray-400")


# question: answer
FAQ = {
    "What is jamming?": "Radio noise that drowns out satellite signals such as GPS, "
                        "so a device may show a wrong position or none at all.",
    "Why are there no dots in an area?": "None of your devices have sent a position "
                                         "from there in the past 24 hours. It does not mean there is no jamming there.",
    "Why does my device say \"No data yet\"?": "We have not received any measurements from it yet.",
    "How do I add a device?": "Go to Settings, press Add device and enter the code printed on the device.",
}


@ui.page("/info", dark=True)
def info_page():
    """Show information about the project, or send the user to the login page."""
    if "user_id" not in app.storage.user:
        return RedirectResponse("/login")

    def log_out():
        app.storage.user.clear()
        ui.navigate.to("/login")

    with ui.header().classes("items-center bg-slate-900"):
        ui.label("LOGO")
        ui.space()  # Pushes the rest to the right
        ui.label(f"Logged in as {app.storage.user['username']}")

    # width=72 = only the icon bar, the same width as w-18
    with ui.left_drawer(value=True).props("behavior=desktop width=72").classes("p-0"):
        with ui.column().classes("w-18 h-full items-center gap-2 py-2 bg-slate-950"):
            ui.button(icon="map", on_click=lambda: ui.navigate.to("/")).props("flat color=white").tooltip("Map")
            ui.button(icon="settings", on_click=lambda: ui.navigate.to("/settings")).props("flat color=white").tooltip("Settings")
            ui.button(icon="info").tooltip("Info")  # Not flat = blue, because it's the current page
            ui.space()  # Pushes the rest to the bottom
            ui.button(icon="logout", on_click=log_out).props("flat color=white").tooltip("Log out")

    # max-w-3xl mx-auto = a readable width in the middle of the page
    with ui.column().classes("w-full max-w-3xl mx-auto p-4 gap-4"):
        ui.label("GNSS jamming detection").classes("text-3xl font-bold")
        ui.label("See where your devices have measured satellite navigation interference.")

        ui.label("What the map shows").classes("text-xl")

        # Most important first: the hexagons get the biggest card
        with ui.card().props("flat bordered").classes("w-full gap-3"):
            ui.label("Hexagons: jamming areas").classes("text-lg font-bold")
            ui.label(f"Areas where vessels (from all users) have reported jamming in the last "
                     f"{jamming_zones.HOURS} hours. Hover over a hexagon to see how many.").classes("text-sm text-gray-400")
            # sm:grid-cols-3 = three side by side, but under each other on small screens
            with ui.grid().classes("w-full grid-cols-1 sm:grid-cols-3 gap-4"):
                for colour, heading, text in HEXAGONS:
                    with ui.row().classes("items-center no-wrap gap-3"):
                        ui.html(hexagon_icon(jamming_zones.STYLES[colour]))
                        with ui.column().classes("gap-0"):
                            ui.label(heading).classes("font-bold")
                            ui.label(text).classes("text-sm text-gray-400")

        with ui.card().props("flat bordered").classes("w-full gap-3"):
            ui.label("Dots: where your devices have been").classes("font-bold")
            with ui.grid().classes("w-full grid-cols-1 sm:grid-cols-2 gap-4"):
                legend_item("circle", RED, "Red dot", "Jamming detected, last 24 hours")
                legend_item("circle", BLUE, "Blue dot", "No jamming, last 24 hours")

        with ui.card().props("flat bordered").classes("w-full gap-3"):
            ui.label("Your devices").classes("font-bold")
            with ui.grid().classes("w-full grid-cols-1 sm:grid-cols-2 gap-4"):
                legend_item("location_on", PIN, "Pin", "Latest position. Hover to see the name")
                legend_item("sensors", PIN, "Device list", "Latest location, status and time, beside the map")

        ui.label("Questions").classes("text-xl")
        with ui.column().classes("w-full gap-1"):
            for question, answer in FAQ.items():
                with ui.expansion(question).classes("w-full"):
                    ui.label(answer)