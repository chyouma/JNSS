"""Asks the GPS for a UBX-MON-HW message and prints the payload length."""
from machine import UART, Pin
import time

gps = UART(1, baudrate=9600, tx=Pin(21), rx=Pin(20), rxbuf=4096) # Same UART as agc_mon_hw.py
HEADER = b"\xb5\x62\x0a\x09" # MON-HW
POLL = HEADER + b"\x00\x00\x13\x43" # Poll request with checksum

while True:
    gps.read() # Throw away old data
    gps.write(POLL)
    time.sleep_ms(1000)
    buf = gps.read() or b""
    i = buf.find(HEADER)
    if i < 0 or len(buf) < i + 6:
        print("No reply")
    else:
        print("Payload length", buf[i + 4] + buf[i + 5] * 256) # Little endian
