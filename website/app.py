"""GNSS jamming detection website. Run with: python app.py"""
import os

from nicegui import app, ui

import db
import login  # Adds the /login page
import register  # Adds the /register page
import map_page  # Adds the main page (/)
import settings  # Adds the /settings page
import info      # adds the/ imfo page 
# No () after open/close: NiceGUI calls them itself
app.on_startup(db.pool.open)
app.on_shutdown(db.pool.close)


# NiceGUI's auto-reload runs this file again under the name __mp_main__
if __name__ in {"__main__", "__mp_main__"}:
    # storage_secret signs the login cookie, show=False = don't open a browser
    ui.run(title="GNSS jamming detection", storage_secret=os.environ["STORAGE_SECRET"], show=False)
