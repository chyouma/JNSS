"""Coloured hexagons on the map, showing areas where vessels have reported jamming.

How to use it: jamming_zones.add_to(leaflet_map)
"""
from math import cos, hypot, radians, sin

from nicegui import ui

import db

# The limits for each colour. A share is a fraction, e.g. 0.40 = 40%
MIN_VESSELS = 8     # With fewer vessels than this, the result is uncertain
RED_SHARE = 0.40        # Enough vessels, and at least this share report jamming: red
YELLOW_SHARE = 0.20     # Enough vessels, and at least this share (but less than red): yellow
ORANGE_SHARE = 0.50     # Too few vessels, but at least this share report jamming: orange

HOURS = 24             # Only look at measurements from the last 24 hours
RADIUS_KM = 5          # Size of the hexagons, from the centre to a corner
INNER_KM = RADIUS_KM * cos(radians(30))  # From the centre to the middle of a side (the shortest way out)
KM_PER_DEGREE = 111.32 # One degree of latitude is this many km needed to convert km to degrees for the hexagon corners
REFRESH_SECONDS = 30  # How often the hexagons are updated

# How each colour looks on the map. fillOpacity = how see-through it is (0 = invisible, 1 = solid),
# weight = thickness of the outline in pixels
STYLES = {
    "red": {"color": "#dc2626", "fillOpacity": 0.45, "weight": 2},
    "yellow": {"color": "#facc15", "fillOpacity": 0.45, "weight": 2},
    # dashArray = dashed outline, because the accuracy is low
    "orange": {"color": "#f97316", "fillOpacity": 0.35, "weight": 2, "dashArray": "6 6"},
}
# The first line of the text shown when you hover over a hexagon
TITLES = {
    "red": "High level of jamming",
    "yellow": "Caution: some jamming",
    "orange": "Jamming warning (low accuracy)",
}


def zone_color(vessels, jammed):
    """Return "red", "yellow", "orange", or None if the area shouldn't be shown.

    vessels = how many vessels have been in the area, jammed = how many of them reported jamming.
    """
    if vessels == 0:  # Can't divide by 0 below
        return None
    share = jammed / vessels
    # Too few vessels: can only become orange
    if vessels < MIN_VESSELS:
        return "orange" if share >= ORANGE_SHARE else None
    # Enough vessels. Red is checked first, because a red area is also above the yellow limit
    if share >= RED_SHARE:
        return "red"
    if share >= YELLOW_SHARE:
        return "yellow"
    return None


async def get_reports():
    """Return the positions all vessels (not only the user's own) have been at, and if they reported jamming.

    POSSIBLE JAMMING also counts as jamming. DEAD ZONE and OK don't.
    CALIBRATING is left out, because the device can't detect jamming yet.
    """
    # LIKE '%%JAMMING%%' = the status contains the word JAMMING somewhere
    # %% = a normal % sign, because psycopg uses a single % for parameters
    return await db.fetch(
        """
        SELECT device_id, latitude, longitude, status LIKE '%%JAMMING%%' AS jammed
        FROM measurement
        WHERE device_timestamp > now() - make_interval(hours => %s)
          AND latitude IS NOT NULL AND longitude IS NOT NULL
          AND status <> 'CALIBRATING'
        ORDER BY device_timestamp
        """,
        (HOURS,),
    )


def distance_km(a, b):
    """Return the distance in km between two (latitude, longitude) positions that are close to each other."""
    # cos = a degree of longitude gets shorter the further you are from the equator
    return KM_PER_DEGREE * hypot(a[0] - b[0], (a[1] - b[1]) * cos(radians(a[0])))


def hexagon_corners(center):
    """Return the six corners of the hexagon around center, as (latitude, longitude)."""
    lat, lon = center
    size = RADIUS_KM / KM_PER_DEGREE  # The radius in degrees of latitude
    return [(lat + size * cos(radians(angle)), lon + size * sin(radians(angle)) / cos(radians(lat)))
            for angle in range(0, 360, 60)]


def find_zones(reports):
    """Return {center: (color, vessels, jammed)} for the hexagons that should be shown.

    A hexagon is placed around each position where jamming was reported, unless
    that position is already inside another hexagon.
    """
    centers = []
    for report in reports:
        position = (report["latitude"], report["longitude"])
        if report["jammed"] and all(distance_km(center, position) > INNER_KM for center in centers):
            centers.append(position)

    zones = {}
    for center in centers:
        inside = [report for report in reports
                  if distance_km(center, (report["latitude"], report["longitude"])) <= INNER_KM]
        # {...} = a set, so each vessel only counts once
        total = len({report["device_id"] for report in inside})
        bad = len({report["device_id"] for report in inside if report["jammed"]})
        color = zone_color(total, bad)
        if color is not None:
            zones[center] = (color, total, bad)
    return zones


def add_to(leaflet_map):
    """Show the jamming zones on the map, and keep them updated."""
    shown = {}  # center -> (its zone, its layer on the map)

    async def update():
        """Draw the newest jamming zones, and remove those that are out of date.

        Runs when the page loads, and then every REFRESH_SECONDS (ui.timer).
        """
        # Tooltips can't be added before the map has loaded in the browser
        await leaflet_map.initialized()
        zones = find_zones(await get_reports())

        # Only touch the hexagons that have changed, so the rest don't flash
        # First remove those that are gone, or have a new colour or new numbers.
        # list() makes a copy, because you can't delete from a dict while looping through it
        for center, (zone, layer) in list(shown.items()):
            if zones.get(center) != zone:
                leaflet_map.remove_layer(layer)
                del shown[center]

        # Then draw those that aren't on the map yet
        for center, zone in zones.items():
            if center in shown:  # Hasn't changed, so leave it
                continue
            color, total, bad = zone
            layer = leaflet_map.generic_layer(name="polygon", args=[hexagon_corners(center), STYLES[color]])
            # :.0% = show as a whole percentage (0.4 -> 40%), sticky = the text follows the mouse
            layer.run_method("bindTooltip", f"<b>{TITLES[color]}</b><br>{bad} of {total} vessels "
                                            f"report jamming ({bad / total:.0%})", {"sticky": True})
            shown[center] = (zone, layer)

    ui.timer(REFRESH_SECONDS, update)  # Also runs once right away
