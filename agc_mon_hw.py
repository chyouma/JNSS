""""General idea:
This test checks that agcCnt can be read from the GPS module, using the import from AGC_addresses.py.
Once a second the GPS is asked for a UBX-MON-HW message, and the agcCnt value is found in the answer and printed.
agcCnt is the AGC Monitor (Automatic Gain Control), and is printed both as a number (0 to 8191) and as a percentage.
Our GPS module is a u-blox 6 however when running tests results matching that of u-blox 7 displayed, 
so all byte values are taken from the u-blox 7 Receiver Description
(u-blox7-V14_ReceiverDescriptionProtocolSpec_(GPS.G7-SW-12001)_Public.pdf, in this folder).
The UART is first opened the first time poll_mon_hw is called, not when this file is imported, so other code
(main) can import get_agc and POLL_MON_HW without the UART and its pins being taken."""
#Imports
import time
from AGC_addresses import AGC_MAX, read_agc

#Constants
"""All constants that will be used during this code, will be written here."""

gps = None # The UART, opened by poll_mon_hw the first time it is called
MON_HW_HEADER = b"\xb5\x62\x0a\x09" # Start of every MON-HW message
"""How the 4 bytes are built (UBX Packet Structure, section 27, page 73):
    b5 62 -> the 2 sync chars every UBX message starts with 
    0a -> class MON, monitoring messages (UBX Class IDs, section 31, page 75)
    09 -> id HW, so class + id = MON-HW (section 38.2, page 148)"""

POLL_MON_HW = MON_HW_HEADER + b"\x00\x00\x13\x43" # Request for a MON-HW message
"""A MON-HW message with no payload makes the GPS answer with a MON-HW message (Polling Mechanism, section 30.2, page 75).
    00 00 -> payload length 0. The length is 2 bytes, little endian (section 27, page 73)
    13 43 -> checksum CK_A, CK_B (UBX Checksum, section 29, page 74). Calculated over class, id and length:
             CK_A = 0x0a + 0x09 + 0x00 + 0x00 = 0x13, CK_B = 0x0a + 0x13 + 0x13 + 0x13 = 0x43
"""

#Functions

#Find agcCnt in the data from the GPS
def get_agc(buf):
    """A line to find the MON-HW answer in the data read from the GPS, and read the agcCnt value out of it.
    It will return agcCnt as a number between 0 and 8191, or None if no full answer was found.
    The answer starts with 6 header bytes: sync chars, class, id and 2 length bytes (section 27, page 73).
    agcCnt is a U2 (2 bytes, unsigned) at byte 18-19 of the payload (MON-HW payload table, page 148),
    so the answer must be at least 6 + 20 = 26 bytes long before agcCnt can be read."""
    i = buf.find(MON_HW_HEADER) # Start of the MON-HW answer
    if i < 0 or len(buf) < i + 26: # 6 header bytes + agcCnt at payload byte 18-19
        return None
    return read_agc(buf[i + 6:]) # Only the payload is sent in, without the header


#Ask the GPS for a MON-HW message
def poll_mon_hw():
    """A line to ask the GPS for a MON-HW message, and return everything read from the GPS in the next second.
    Besides the MON-HW answer, this holds the NMEA data from that second, so other code (jamming_det.py) can use it too."""
    global gps
    if gps is None:
        from machine import UART, Pin
        gps = UART(1, baudrate=9600, tx=Pin(21), rx=Pin(20), rxbuf=4096) # Same UART as sorted_data_nomqtt.py
    gps.read() # Throw away old data
    gps.write(POLL_MON_HW)
    time.sleep_ms(1000)
    return gps.read() or b""


#Ask the GPS for one agcCnt value
def poll_agc():
    """A line to ask the GPS for a MON-HW message, and read the agcCnt value out of the answer.
    It will return agcCnt as a number between 0 and 8191, or None if no valid answer was received."""
    return get_agc(poll_mon_hw())


#Test
if __name__ == "__main__":
    """Test case 1 uses the start of a real MON-HW answer that was recorded from our GPS module.
    The bytes are split up like this:
        b5 62 0a 09 3c 00 -> header: sync1, sync2, class (MON), id (HW), payload length (section 27, page 73).
                             The length is little endian, so 3c 00 = 0x003c = 60, the MON-HW length on page 148
        3ff401000c00...7300 -> payload byte 0-17: pinSel, pinBank, pinDir, pinVal, noisePerMS (page 148), not used here
        d3 10 -> payload byte 18-19, agcCnt (page 148). All multi-byte values are little endian, meaning the
                 lowest byte comes first (Number Formats, section 28.3, page 74), so d3 10 = 0x10d3 = 4307 (52.6 % of 8191)
    An NMEA line is put in front of it, because the GPS sends NMEA all the time, so get_agc has to skip it.
    If get_agc finds the answer and reads the right bytes, it will return 4307."""
    print("Test case 1: real MON-HW answer after NMEA data, agcCnt should be 4307")
    nmea = b"$GPRMC,junk\r\n" # Normal GPS data that comes before the answer
    mon_hw = bytes.fromhex("b5620a093c00" + "3ff401000c00000000000100c9ff00007300" + "d310") # header + payload byte 0-17 + agcCnt
    assert get_agc(nmea + mon_hw) == 4307
    print("Test case 1 passed")

    print("Test case 2: answer cut off before agcCnt, should return None")
    assert get_agc(nmea + mon_hw[:-2]) is None # The last 2 bytes (agcCnt) have not arrived yet
    print("Test case 2 passed")

    print("Test case 3: no answer at all, should return None")
    assert get_agc(nmea) is None
    print("Test case 3 passed")
    while True:
        agc = poll_agc()
        print("No reply" if agc is None else f"agcCnt={agc} ({agc * 100 / AGC_MAX:.1f} %)")
