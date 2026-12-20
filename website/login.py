"""Login page."""
import bcrypt
from nicegui import app, run, ui

import db


async def check_login(username, password):
    """Return the user's id if the login is correct, otherwise None."""
    # "user" needs quotes because user is a reserved word in SQL. %s is filled in safely by psycopg
    rows = await db.fetch(
        'SELECT id, password FROM "user" WHERE username = %s ORDER BY id LIMIT 1', (username,)
    )
    if not rows:
        return None
    try:
        # io_bound = run in a thread, because bcrypt is slow and would freeze the site.
        # encode() = text to bytes, which bcrypt needs
        ok = await run.io_bound(bcrypt.checkpw, password.encode(), rows[0]["password"].encode()) # Check the password against the stored hash
    except ValueError:  # Stored password is not a bcrypt hash, or input is over 72 bytes
        return None
    return rows[0]["id"] if ok else None


@ui.page("/login", dark=True)
def login_page():
    """Show the login form."""

    async def log_in():
        """Log the user in and send them to the map, or show an error."""
        user_id = await check_login(username.value, password.value)
        if user_id is None:
            ui.notify("Wrong username or password", type="negative")
            return
        # Remember who is logged in. It is saved on the server, per browser
        app.storage.user.update(user_id=user_id, username=username.value)
        ui.navigate.to("/")

    # absolute-center = middle of the page (Quasar), w-80 = 320 px wide,
    # items-stretch = fill the card's width (Tailwind). text-xl below = bigger text (Tailwind)
    with ui.card().classes("absolute-center w-80 items-stretch"):
        ui.label("GNSS jamming detection").classes("text-xl")
        # keydown.enter = pressing Enter also logs in
        username = ui.input("Username").on("keydown.enter", log_in)
        password = ui.input("Password", password=True).on("keydown.enter", log_in)
        ui.button("Log in", on_click=log_in)
        ui.link("No account? Register", "/register")
