import json
import paho.mqtt.client as mqtt
import os


BROKER = os.environ["MQTT_BROKER"]
PORT = 8883
USERNAME = os.environ["MQTT_USERNAME"]
PASSWORD = os.environ["MQTT_PASSWORD"]



    
def on_connect(client, userdata, flags, reason_code, properties=None):
    """Subscribe to GPS messages after connecting to the MQTT broker."""
    print("Forbundet til EMQX:", reason_code)
    client.subscribe("gps/data")


def on_message(client, userdata, msg):
    """Save an incoming GPS measurement, then acknowledge it."""
    data = json.loads(msg.payload.decode())
    print("Received fields:", sorted(data.keys()))
    if "lat" not in data or "lon" not in data:
        print("GPS coordinates are missing; not saving or ACKing this message.")
        return

    
    os.system("clear")

    print("=== GPS TRACKER ===\n")

    print("Device:", data["device"])
    print("Time:", data.get("time", "N/A"))
    print("Date:", data.get("date", "N/A"))


    print()

    print("Latitude:", data["lat"])
    print("Longitude:", data["lon"])

    print()

    print("Valid:", data["valid"])

    print()

    print("PDOP:", data["pdop"])
    print("HDOP:", data["hdop"])
    print("VDOP:", data["vdop"])

    print()

    print("Active Satellites:", len(data["active_sats"]))

    print(
        "Satellite IDs:",
        ", ".join(map(str, data["active_sats"]))
    )

    print()

    print("CNO (Active Satellites Only):")

    for sat in data["active_sats"]:

        sat_str = str(sat)

        if sat_str in data["cno"]:

            print(
                f"  Satellite ID {sat}: "
                f"{data['cno'][sat_str]} dB-Hz"
            )
    client.publish(f"gps/ack/{data['device']}", "ACK")


client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="pi_tracker")
client.username_pw_set(USERNAME, PASSWORD)
client.tls_set()
client.on_connect = on_connect
client.on_message = on_message

client.connect(BROKER, PORT)
client.loop_forever()