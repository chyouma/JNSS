"""
storage.py

Offline buffer til MQTT.

Hvis MQTT er offline gemmes payloads som JSON-lines:

{"lat":57.0}
{"lat":57.1}
{"lat":57.2}

Når forbindelsen kommer tilbage kan MQTT sende
alle linjer og derefter slette filen.
"""

import os

BACKUP_FILE = "gps_backup.jsonl"

MAX_BACKUP_LINES = 250


def save_data(payload):
    """
    Gemmer én payload som tekstlinje.
    """

    try:

        with open(BACKUP_FILE, "a") as f:

            f.write(payload.strip())
            f.write("\n")

            # Sikrer at data faktisk skrives
            try:
                f.flush()
            except:
                pass

        _trim_file()

    except Exception as e:

        print("Storage save error:", e)


def read_data():
    """
    Returnerer alle gemte payloads.
    """

    try:

        with open(BACKUP_FILE, "r") as f:

            return [

                line.strip()

                for line in f

                if line.strip()

            ]

    except OSError:

        return []

    except Exception as e:

        print("Storage read error:", e)

        return []


def clear_data():
    """
    Sletter hele backup-filen.
    """

    try:

        os.remove(BACKUP_FILE)

    except OSError:

        pass

    except Exception as e:

        print("Storage clear error:", e)


def get_count():
    """
    Returnerer antal ventende beskeder.
    """

    return len(read_data())


def has_data():
    """
    True hvis der ligger data i kø.
    """

    return get_count() > 0


def _trim_file():
    """
    Forhindrer flashen i at blive fyldt op.

    Beholder kun de nyeste
    MAX_BACKUP_LINES poster.
    """

    try:

        lines = read_data()

        if len(lines) <= MAX_BACKUP_LINES:
            return

        lines = lines[-MAX_BACKUP_LINES:]

        with open(BACKUP_FILE, "w") as f:

            for line in lines:

                f.write(line)
                f.write("\n")

    except Exception as e:

        print("Storage trim error:", e)


def storage_stats():
    """
    Debug information.
    """

    try:

        lines = read_data()

        size = os.stat(
            BACKUP_FILE
        )[6]

        return {

            "messages": len(lines),

            "bytes": size

        }

    except:

        return {

            "messages": 0,

            "bytes": 0

        }