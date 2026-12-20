"""Registration page."""
import bcrypt
from nicegui import app, run, ui

import db


def is_email(text):
    """Return True if the text looks like an email."""
    # Split at the @. _ is the @ itself, which we don't need
    name, _, domain = text.partition("@")
    # strip(".") removes dots at the ends, so only a dot inside the domain counts
    return name != "" and "." in domain.strip(".")


async def create_user(username, email, password):
    """Create a user and return its id, or None if the username is taken."""
    # io_bound = run in a thread, because bcrypt is slow and would freeze the site.
    # gensalt = random data, so two equal passwords get different hashes
    hashed = await run.io_bound(bcrypt.hashpw, password.encode(), bcrypt.gensalt())
    # "user" needs quotes because user is a reserved word in SQL.
    # %(name)s is filled in safely by psycopg, ::varchar tells Postgres it is text.
    # WHERE NOT EXISTS = only insert if the username is free
    rows = await db.fetch(
        """
        INSERT INTO "user" (username, email, password)
        SELECT %(username)s::varchar, %(email)s::varchar, %(password)s::varchar
        WHERE NOT EXISTS (SELECT 1 FROM "user" WHERE username = %(username)s::varchar)
        RETURNING id
        """,
        {"username": username, "email": email, "password": hashed.decode()},
    )
    return rows[0]["id"] if rows else None


@ui.page("/register", dark=True)
def register_page():
    """Show the registration form."""

    async def sign_up():
        name = username.value.strip()
        mail = email.value.strip()
        error = None
        if not name:
            error = "Please enter a username"
        elif not is_email(mail):
            error = "Please enter a valid email"
        elif len(password.value) < 8:
            error = "Password must be at least 8 characters"
        elif len(password.value.encode()) > 72:  # bcrypt's own limit
            error = "Password is too long"
        elif password.value != repeat.value:
            error = "The passwords don't match"
        if error:
            ui.notify(error, type="negative")
            return

        button.disable()  # Stops a double click from submitting twice
        try:
            user_id = await create_user(name, mail, password.value)
        finally:
            button.enable()
        if user_id is None:
            ui.notify("That username is already taken", type="negative")
            return
        # Remember who is logged in. It is saved on the server, per browser
        app.storage.user.update(user_id=user_id, username=name)
        ui.navigate.to("/")

    # absolute-center = middle of the page, w-80 = 320 px wide,
    # items-stretch = fill the card's width. text-xl below = bigger text
    with ui.card().classes("absolute-center w-80 items-stretch"):
        ui.label("Create an account").classes("text-xl")
        username = ui.input("Username")
        # type=email = phones show a keyboard with @
        email = ui.input("Email").props("type=email")
        password = ui.input("Password", password=True)
        repeat = ui.input("Repeat password", password=True)
        button = ui.button("Register", on_click=sign_up)
        ui.link("Already have an account? Log in", "/login")
