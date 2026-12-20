import nicegui as NG
import psycopg
from starlette.responses import RedirectResponse
import db 

def log_out():
    NG.app.storage.user.clear()
    NG.ui.navigate.to("/login")

    
async def execute(sql, params=()): #Just need to make sure we can insert, update and delete things
    """Just some delete and insert and update magic. The current fetch from db only works for select"""
    async with db.pool.connection() as conn:
        cur = await conn.execute(sql, params)
        return cur.rowcount


def check_pw(plain, stored):
    """checks a password against the stored one in db"""
    try:
        if stored.startswith("$2"):  #bcrypt
            import bcrypt
            return bcrypt.checkpw(plain.encode(), stored.encode())
    except Exception:
        return False
    return stored == plain  #plain text


def make_pw(plain, stored):
    """just hash the new pass man"""
    if stored.startswith("$2"):
        import bcrypt
        return bcrypt.hashpw(plain.encode(), bcrypt.gensalt()).decode()
    return plain


async def load_devices(uid):
    """makes row for table with devices and stuff"""
    return [{ "id": d["id"], "name": d["device_name"], "position": f"{d["latitude"]}, {d["longitude"]}" if d["latitude"] is not None else "No data", "status": d["status"] or "No data",} for d in await db.get_devices(uid)]


@NG.ui.page("/settings")
async def settings_page():
    NG.ui.dark_mode(True)
    uid = NG.app.storage.user.get("user_id")  # set by your login code
    if uid is None:
        RedirectResponse("\login")
        return
    columns = [{"name": "name", "label": "Device name", "field": "name", "align": "left"},{"name": "position", "label": "Position", "field": "position", "align": "left"}, {"name": "status", "label": "Status", "field": "status", "align": "left"},]

    async def refresh(): #The list of devices gets refreshed 🤯🤯🤯
        """We can refresh the list"""
        table.rows = await load_devices(uid)
        table.selected.clear()
        table.update()

    async def save_username(): #now who would guess this: Saves the username. Updates it, of course, in the db.
        """Saves yserbane abd yodates ub db"""
        await execute('UPDATE "user" SET username = %s WHERE id = %s', (username.value, uid))
        NG.ui.notify("Username updated") #Fun little notification

    async def change_password(): #You can change your password for the logged on account. 
        """Change account password"""
        rows = await db.fetch('SELECT password FROM "user" WHERE id = %s', (uid,)) #We find the password corresponding to the user logged on in the db
        stored = rows[0]["password"] if rows else "" #Quick call pass place
        if not check_pw(current_pw.value, stored):
            NG.ui.notify("Current password is wrong", type="negative") #Little notif to let them know passs is wrong.
        elif new_pw.value != confirm_pw.value:
            NG.ui.notify("New passwords do not match", type="negative") #New pass has to be the same twice
        else:
            await execute('UPDATE "user" SET password = %s WHERE id = %s', (make_pw(new_pw.value, stored), uid))#Else we update it in db
            NG.ui.notify("Password updated") #Fun notif
            password_dialog.close()

    async def add_device():
        """Add a device to this account using the keycode printed on it.

        Only works if no user has the device yet. The name is required.
        """
        keycode = add_id.value.strip().lower()  # The keycodes in the database are lowercase hex
        name = add_name.value.strip()
        if not name:
            NG.ui.notify("Give the device a name", type="warning")
            return
        try:
            # user_id IS NULL = only a device that nobody has yet
            changed = await execute(
                "UPDATE devices SET user_id = %s, device_name = %s "
                "WHERE keycode = %s AND user_id IS NULL",
                (uid, name, keycode))
        except psycopg.errors.UniqueViolation:  # device_name must be unique
            NG.ui.notify("That device name is already used, pick another", type="negative")
            return
        if not changed:
            # Nothing was changed: find out why, so the user gets the right message
            rows = await db.fetch("SELECT user_id FROM devices WHERE keycode = %s", (keycode,))
            if not rows:
                NG.ui.notify("No device with that keycode", type="negative")
            elif rows[0]["user_id"] == uid:
                NG.ui.notify("That device is already on your account", type="warning")
            else:
                NG.ui.notify("That device already belongs to another user", type="negative")
            return
        NG.ui.notify("Device added")
        add_id.value = add_name.value = ""  # Empty the form for next time
        add_dialog.close()
        await refresh()

    def open_with_selection(dialog):  #To make sure we have selected something in the list 😍😍😍😍
        if not table.selected:
            NG.ui.notify("Click a device in the list first", type="warning")
            return False
        dialog.open()
        return True

    def open_rename(): #So we can rename. We choose somethign in list, click rename and it happens. Wow.
        if open_with_selection(rename_dialog):
            rename_input.value = table.selected[0]["name"]

    def open_delete(): #Just confirmation 
        if open_with_selection(delete_dialog):
            delete_label.text = f"You are about to disconnect '{table.selected[0]["name"]}' from your account."
            delete_input.value = ""

    async def rename_device(): 
        """Updating name of the device in the db. Purely renaming"""
        name = rename_input.value.strip()
        if not name:  # device_name is required
            NG.ui.notify("Give the device a name", type="warning")
            return
        await execute("UPDATE devices SET device_name = %s WHERE id = %s AND user_id = %s", (name, table.selected[0]["id"], uid))
        rename_dialog.close()
        await refresh()

    async def delete_device():
        """Delete the device fully from everything. Not just account, fully."""
        if delete_input.value != "DELETE": #Confirmation
            NG.ui.notify("Type DELETE to confirm", type="warning") #Notify the user
            return
        params = (table.selected[0]["id"], uid)
        sql_measurements = "DELETE FROM measurement WHERE device_id IN (SELECT id FROM devices WHERE id = %s AND user_id = %s)" #Deletes from mesurements bro
        sql_device = "DELETE FROM devices WHERE id = %s AND user_id = %s" #Makes sure it's the correct one it deletes
        try: 
            async with db.pool.connection() as conn: #open database connection from conn pool
                await conn.execute(sql_measurements, params)  #Delete all mesurements with device
                await conn.execute(sql_device, params) #^^^
        except Exception as e: #Just in case it couldnt delete it.
            import traceback
            traceback.print_exc()
            NG.ui.notify(f"Could not delete device: {type(e).__name__}: {e!r}", type="negative")
            return
        delete_dialog.close()
        await refresh()

    #Dialogue boxes
    #Password dialogue box.
    with NG.ui.dialog() as password_dialog, NG.ui.card().classes("w-96"):
        NG.ui.label("Change password").classes("text-h6")
        current_pw = NG.ui.input("Current password", password=True).classes("w-full")
        new_pw = NG.ui.input("New password", password=True).classes("w-full")
        confirm_pw = NG.ui.input("Confirm new password", password=True).classes("w-full")
        with NG.ui.row().classes("w-full justify-end"):
            NG.ui.button("Cancel", on_click=password_dialog.close).props("flat")
            NG.ui.button("Confirm change", on_click=change_password)


    #Add new device dialogue box.
    with NG.ui.dialog() as add_dialog, NG.ui.card().classes("w-96"):
        NG.ui.label("Add device").classes("text-h6")
        add_id = NG.ui.input("Keycode (printed on the device)").classes("w-full")
        add_name = NG.ui.input("Device name", validation={"Required": lambda v: bool(v.strip())}).classes("w-full")
        with NG.ui.row().classes("w-full justify-end"):
            NG.ui.button("Cancel", on_click=add_dialog.close).props("flat")
            NG.ui.button("Add", on_click=add_device).props("color=positive")


    #Rename selected device dialogue box.
    with NG.ui.dialog() as rename_dialog, NG.ui.card().classes("w-96"):
        NG.ui.label("Rename device").classes("text-h6")
        rename_input = NG.ui.input("Device name", validation={"Required": lambda v: bool(v.strip())}).classes("w-full")
        with NG.ui.row().classes("w-full justify-end"):
            NG.ui.button("Cancel", on_click=rename_dialog.close).props("flat")
            NG.ui.button("Save", on_click=rename_device)

    #Delete the device dialogue box.
    with NG.ui.dialog() as delete_dialog, NG.ui.card().classes("w-96"):
        NG.ui.label("Disconnect device (This will fully delete the device from the database)").classes("text-h6 text-negative")
        delete_label = NG.ui.label("")
        delete_input = NG.ui.input("Type DELETE to confirm").classes("w-full")
        with NG.ui.row().classes("w-full justify-end"):
            NG.ui.button("Cancel", on_click=delete_dialog.close).props("flat")
            NG.ui.button("Disconnect device", on_click=delete_device).props("color=negative")




    #Layout
    #Finds the username from the database, where it matches with the user currently logged in. And doing so you can change it. 
    user_rows = await db.fetch('SELECT username FROM "user" WHERE id = %s', (uid,))
    if not user_rows:
        NG.ui.label(f"No user with id {uid} found.").classes("text-negative p-6")
        return

    #
    with NG.ui.column().classes("w-full max-w-6xl mx-auto p-6 gap-6"):
        NG.ui.label("Settings").classes("text-h3 font-bold")
        NG.ui.separator()

        with NG.ui.row().classes("w-full gap-8 items-start no-wrap"):
            with NG.ui.column().classes("w-1/3 gap-4"):
                NG.ui.label("Account").classes("text-h5")
                with NG.ui.card().classes("w-full"):
                    NG.ui.label("Username").classes("text-subtitle2 text-grey-7")
                    username = NG.ui.input(value=user_rows[0]["username"]).classes("w-full")
                    NG.ui.button("Save username", on_click=save_username)
                with NG.ui.card().classes("w-full"):
                    NG.ui.label("Password").classes("text-subtitle2 text-grey-7")
                    NG.ui.input(value="********").props("readonly").classes("w-full")
                    NG.ui.button("Change password", on_click=password_dialog.open)

            with NG.ui.column().classes("w-2/3 gap-2"):
                with NG.ui.row().classes("w-full items-center justify-between"):
                    NG.ui.label("Your devices").classes("text-h5")
                    NG.ui.button("ADD DEVICE", on_click=add_dialog.open).props("color=green text-color=white")
                table = NG.ui.table(columns=columns, rows=await load_devices(uid),
                                    row_key="id", selection="single").classes("w-full")
                with NG.ui.row().classes("w-full justify-end"):
                    NG.ui.button("RENAME SELECTED", icon="edit", on_click=open_rename)
                    NG.ui.button("DELETE SELECTED DEVICE", icon="delete", on_click=open_delete).props("color=negative")

    with NG.ui.left_drawer(value=True).props("behavior=desktop width=340").classes("p-0"):
            with NG.ui.row().classes("w-full h-full no-wrap gap-0"):
                # Icon bar: a tooltip shows the name when you hover over an icon
                with NG.ui.column().classes("w-18 h-full items-center gap-2 py-2 bg-slate-950"):
                    NG.ui.button(icon="map", on_click=lambda: NG.ui.navigate.to('/')).props("flat color=white").tooltip("Map")  # Not flat = blue, because it's the current page
                    NG.ui.button(icon="settings").tooltip("Settings") # Current page
                    NG.ui.button(icon="info", on_click=lambda: NG.ui.navigate.to("/info")).props("flat color=white").tooltip("Info") #
                    NG.ui.space()  # Pushes the rest to the bottom
                    NG.ui.button (icon="logout", on_click=log_out).props("flat color=white").tooltip("Log out")
