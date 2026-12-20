# ---------- Imports ----------
# Test that checks if the UART wires between the ESP and the GPS module are connected correctly.
# Each wire carries data one way only, so the two directions are tested separately:
#   1) GPS TX -> ESP Pin 20 (RX): the GPS sends NMEA by itself, so we just listen.
#   2) ESP Pin 21 (TX) -> GPS RX: we poll UBX-MON-VER, and the GPS only answers if it hears us.
from machine import UART, Pin
import time


# ---------- Settings ----------
LISTEN_MS = 2000
# Poll request for MON-VER (class 0x0A, id 0x04): header with empty payload + checksum
POLL_MON_VER = bytes([0xB5, 0x62, 0x0A, 0x04, 0x00, 0x00, 0x0E, 0x34])
MON_VER_HEADER = b"\xb5\x62\x0a\x04"


# ---------- GPS ----------
gps = UART(
    1,
    baudrate=9600,
    tx=Pin(21),
    rx=Pin(20),
    rxbuf=4096
)


def listen(ms):
    buf = b""
    t0 = time.ticks_ms()
    while time.ticks_diff(time.ticks_ms(), t0) < ms:
        if gps.any():
            chunk = gps.read()
            if chunk:
                buf += chunk
        time.sleep_ms(10)
    return buf


# ---------- Tests ----------
def main():
    print("Starting wire test...")
    gps.read()   # throw away old data

    # 1) GPS -> ESP
    data = listen(LISTEN_MS)
    rx_ok = b"$GP" in data
    rx_bytes = len(data)
    print(f"1) GPS TX -> Pin 20: {'OK' if rx_ok else 'FAIL'} ({len(data)} bytes)")
    print("   sample:", data[:80])

    # 2) ESP -> GPS
    gps.write(POLL_MON_VER)
    data = listen(LISTEN_MS)
    i = data.find(MON_VER_HEADER)
    tx_ok = i >= 0
    print(f"2) Pin 21 -> GPS RX: {'OK' if tx_ok else 'FAIL'}")
    if tx_ok:
        print("   GPS version:", data[i + 6:i + 36])

    # Verdict
    print()
    if rx_ok and tx_ok:
        print("Both directions work - wiring is fine.")
    elif rx_ok:
        print("Check the wire from Pin 21 to the GPS RX pin.")
    elif rx_bytes == 0:
        print("Nothing received - check GPS power, GND, and that TX/RX are not swapped.")
    else:
        print("Bytes arrive but no NMEA - probably wrong baud rate (try 4800 or 38400).")


if __name__ == "__main__":
    main()
