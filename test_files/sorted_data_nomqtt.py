# ---------- Imports ----------
# Version of sorted_data.py WITHOUT MQTT / storage.
# Used for testing CNDR_det against real jamming: reads NMEA from the GPS
# module and prints the CNDR classification for every GPRMC sentence.
from machine import UART, Pin
from time import sleep_ms
import time
import CNDR_det as cndr


# ---------- Indstillinger ----------
DEVICE_ID = "esp32_1"
VERBOSE = True              # print full GPS block in addition to classification
EMPTY_CNO_AS_ZERO = True    # satellites in view with no C/N0 (lost lock) count as 0 dB-Hz

# ---------- Tilstand ----------
gps_data = {
    "time": "",
    "date": "",
    "valid": "",
    "lat": "",
    "lon": "",
    "speed": 0.0,
    "sats": 0,
    "pdop": 0.0,
    "hdop": 0.0,
    "vdop": 0.0,
    "active_sats": [],
    "cno": {}
}

# C/N0 values collected during the current GSV cycle. Copied into
# gps_data["cno"] when the cycle is complete, so satellites that disappear
# (e.g. because of jamming) don't keep their old, high C/N0 value forever.
_cno_cycle = {}

print("Starting GPS jamming test (no MQTT)...")

# ---------- GPS ----------
gps = UART(
    1,
    baudrate=9600,
    tx=Pin(20),
    rx=Pin(6),
    rxbuf=4096
)


# ---------- Parsers ----------
def gprmc_get_data(sentence):
    data = sentence.split(",")

    gps_data["time"] = data[1]
    gps_data["valid"] = data[2]
    gps_data["lat"] = data[3] + " " + data[4]
    gps_data["lon"] = data[5] + " " + data[6]
    gps_data["speed"] = float(data[7]) if data[7] else 0.0
    gps_data["date"] = data[9]


def gga_get_data(sentence):
    data = sentence.split(",")

    gps_data["sats"] = int(data[7]) if data[7] else 0
    gps_data["hdop"] = float(data[8]) if data[8] else 0.0


def gsa_get_data(sentence):
    data = sentence.split(",")

    gps_data["active_sats"] = [int(sat) for sat in data[3:15] if sat]

    gps_data["pdop"] = float(data[-3]) if data[-3] else 0.0
    gps_data["hdop"] = float(data[-2]) if data[-2] else 0.0
    vdop = data[-1].split("*")[0]
    gps_data["vdop"] = float(vdop) if vdop else 0.0


def gsv_get_data(sentence):
    global _cno_cycle
    data = sentence.split(",")

    total_msgs = int(data[1])
    msg_num = int(data[2])

    # First message of a new cycle -> start fresh
    if msg_num == 1:
        _cno_cycle = {}

    for i in range(4, len(data) - 3, 4):
        sat_id = data[i]
        cno = data[i + 3].split("*")[0]

        if not sat_id:
            continue
        if cno.isdigit():
            _cno_cycle[int(sat_id)] = int(cno)
        elif EMPTY_CNO_AS_ZERO:
            _cno_cycle[int(sat_id)] = 0

    # Last message of the cycle -> publish the complete set
    if msg_num == total_msgs:
        gps_data["cno"] = _cno_cycle


# ---------- C/N0 statistics ----------
def _mean(vals):
    return sum(vals) / len(vals) if vals else 0.0


def _std(vals):
    # Population standard deviation (no 'statistics' module in MicroPython)
    if len(vals) < 2:
        return 0.0
    m = _mean(vals)
    return (sum((v - m) ** 2 for v in vals) / len(vals)) ** 0.5


def _median(vals):
    if not vals:
        return 0.0
    v = sorted(vals)
    n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


# ---------- Output ----------
def print_gps():
    print("\n===== GPS DATA =====")
    print("Device:", DEVICE_ID)
    print("Time:", gps_data["time"])
    print("Date:", gps_data["date"])
    print("Valid Position:", gps_data["valid"])
    print("Latitude:", gps_data["lat"])
    print("Longitude:", gps_data["lon"])
    print("Speed (N):", gps_data["speed"])
    print("Satellites Used:", gps_data["sats"])
    print("PDOP:", gps_data["pdop"])
    print("HDOP:", gps_data["hdop"])
    print("VDOP:", gps_data["vdop"])

    print("\nSatellites in view (C/N0):")
    for sat, cno in sorted(gps_data["cno"].items()):
        mark = "*" if sat in gps_data["active_sats"] else " "
        print(f" {mark} Satellite {sat}: CNO = {cno} dB-Hz")


def print_classification():
    status, low = cndr.classify(gps_data["cno"])
    vals = list(gps_data["cno"].values())
    print(f"[{time.ticks_ms()} ms | UTC {gps_data['time']}] "
          f"{status}  low={low}  in_view={len(vals)}  used={gps_data['sats']}  "
          f"mean={_mean(vals):.1f}  median={_median(vals):.1f}  std={_std(vals):.1f}")


# ---------- Hovedløkke ----------
def main():
    gps.read()   # smid gammelt data væk
    buffer = b""

    while True:
        if gps.any():
            chunk = gps.read()

            if chunk:
                buffer += chunk

                while b"\n" in buffer:
                    line, buffer = buffer.split(b"\n", 1)

                    try:
                        sentence = line.decode().strip()

                        if sentence.startswith("$GPRMC"):
                            gprmc_get_data(sentence)
                            if VERBOSE:
                                print_gps()
                            print_classification()

                        elif sentence.startswith("$GPGGA"):
                            gga_get_data(sentence)

                        elif sentence.startswith("$GPGSA"):
                            gsa_get_data(sentence)

                        elif sentence.startswith("$GPGSV"):
                            gsv_get_data(sentence)

                    except Exception as e:
                        print("Parse error:", e)

                if len(buffer) > 4096:
                    buffer = b""

        sleep_ms(10)


if __name__ == "__main__":
    assert cndr.classify({"1": 3, "5": 3, "94": 5, "39": 2}) == ("JAMMING", ["1", "5", "94", "39"])
    print("Test case 1 passed")
    assert _mean([40, 42, 44]) == 42
    assert _median([44, 40, 42]) == 42
    assert _median([40, 42, 44, 46]) == 43
    assert _std([2, 4, 4, 4, 5, 5, 7, 9]) == 2
    print("Stats tests passed")
    main()
