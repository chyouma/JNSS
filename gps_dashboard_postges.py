import json
import paho.mqtt.client as mqtt
import os
import psycopg
from datetime import datetime, timezone
import sys
sys.stdout.reconfigure(newline="\r\n")


db = psycopg.connect(
    host="localhost",
    port=5432,
    dbname="gnss",
    user=os.environ["PGUSER"],
    password=os.environ["PGPASSWORD"],
)

BROKER = os.environ["MQTT_BROKER"]
PORT = 8883
USERNAME = os.environ["MQTT_USERNAME"]
ACK_TOPIC_PREFIX = "gps/ack/"


def gps_coord_to_decimal(value):
    """Convert an NMEA GPS coordinate to signed decimal degrees.
    Latitude uses DDMM.MMMM and longitude uses DDDMM.MMMM, followed
    by a hemisphere letter. For example:
        "5700.89338 N" -> 57.01488967
        "00959.17612 E" -> 9.98626867
    South and west coordinates are returned as negative values.
    """
    text = str(value).strip().upper().replace(" ", "")
    hemisphere = text[-1]

    if hemisphere not in "NSEW":
        raise ValueError(f"Invalid GPS coordinate: {value!r}")

    degree_digits = 2 if hemisphere in "NS" else 3
    raw = text[:-1]
    degrees = int(raw[:degree_digits])
    minutes = float(raw[degree_digits:])

    if not 0 <= minutes < 60:
        raise ValueError(f"Invalid minutes in GPS coordinate: {value!r}")

    result = degrees + minutes / 60
    return -result if hemisphere in "SW" else result




def on_connect(client, userdata, flags, reason_code, properties=None):
    """Subscribe to GPS messages after connecting to the MQTT broker."""
    print("Forbundet til EMQX:", reason_code)
    client.subscribe("gps/data")



def on_message(client, userdata, msg):
    """Save the latest GPS status per minute, acknowledge it, and display new rows."""
    try:
        data = json.loads(msg.payload.decode())
        device_name = str(data["device"])

        latitude_raw = data.get("lat", data.get("latitude"))
        longitude_raw = data.get("lon", data.get("longitude"))

        if latitude_raw is None or longitude_raw is None:
            print("GPS coordinates are missing; received fields:",
                  sorted(data.keys()))
            return

        latitude = gps_coord_to_decimal(latitude_raw)
        longitude = gps_coord_to_decimal(longitude_raw)
        status = str(data.get("jam_status") or "CALIBRATING")

        device_timestamp = None
        gps_date = data.get("date")
        gps_time = data.get("time")

        if gps_date and gps_time:
            time_format = (
                "%d%m%y%H%M%S.%f" if "." in str(gps_time)
                else "%d%m%y%H%M%S"
            )
            device_timestamp = datetime.strptime(
                str(gps_date) + str(gps_time),
                time_format,
            ).replace(tzinfo=timezone.utc)

        ack_topic = f"{ACK_TOPIC_PREFIX}{device_name}"

        with db.cursor() as cur:
            cur.execute("""
                INSERT INTO public.devices (device_name)
                VALUES (%s)
                ON CONFLICT (device_name)
                DO UPDATE SET device_name = EXCLUDED.device_name
                RETURNING id
            """, (device_name,))
            device_id = cur.fetchone()[0]

            cur.execute("""
                SELECT id
                FROM public.measurement
                WHERE device_id = %s
                  AND "timestamp" >= date_trunc('minute', NOW())
                  AND "timestamp" < date_trunc('minute', NOW())
                                   + INTERVAL '1 minute'
                ORDER BY "timestamp" DESC
                LIMIT 1
            """, (device_id,))
            existing = cur.fetchone()

            if existing:
                cur.execute("""
                    UPDATE public.measurement
                    SET latitude = %s,
                        longitude = %s,
                        status = %s,
                        "timestamp" = NOW(),
                        device_timestamp = %s
                    WHERE id = %s
                """, (
                    latitude, longitude, status,
                    device_timestamp, existing[0],
                ))
                show_dashboard = False
            else:
                cur.execute("""
                    INSERT INTO public.measurement
                        (device_id, latitude, longitude, status,
                         "timestamp", device_timestamp)
                    VALUES (%s, %s, %s, %s, NOW(), %s)
                """, (
                    device_id, latitude, longitude,
                    status, device_timestamp,
                ))
                show_dashboard = True

        db.commit()

    except Exception as exc:
        db.rollback()
        print("Could not save to PostgreSQL:", exc)
        return

    client.publish(ack_topic, "ACK")

    if not show_dashboard:
        return

    os.system("clear")
    active_sats = data.get("active_sats") or []
    cno = data.get("cno") or {}

    print("=== GPS TRACKER ===\n")
    print("Device:", device_name)
    print("Time:", data.get("time", "N/A"))
    print("Date:", data.get("date", "N/A"))
    print("Latitude:", latitude_raw)
    print("Longitude:", longitude_raw)
    print("Status:", status)
    print("PDOP:", data.get("pdop", "N/A"))
    print("HDOP:", data.get("hdop", "N/A"))
    print("VDOP:", data.get("vdop", "N/A"))
    print("Active Satellites:", len(active_sats))
    print("Satellite IDs:", ", ".join(map(str, active_sats)))
    print("CNO (Active Satellites Only):")

    for sat in active_sats:
        sat_cno = cno.get(str(sat))
        if sat_cno is not None:
            print(f"Satellite ID {sat}: {sat_cno} dB-Hz")
    

client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="pi_tracker")
client.username_pw_set(USERNAME, os.environ["MQTT_PASSWORD"])
client.tls_set()
client.on_connect = on_connect
client.on_message = on_message

client.connect(BROKER, PORT)
client.loop_forever()