""""General idea:
The u-blox 6 module sends out a UBX-MON-HW message, that holds the hardware status of the receiver.
Inside this message are the two values agcCnt and jamInd, that can be used to look for jamming.
agcCnt is the AGC Monitor (Automatic Gain Control), and jamInd is the CW (continuous wave / narrowband) jamming indicator.
This file only holds the addresses (byte offsets) and formats of these values, so they can be imported into other files.
All values are taken from the u-blox 6 Receiver Description (GPS.G6-SW-10018-F), section 34.2 MON-HW (0x0A 0x09).

Actually i lied values are taken from u-blox 7, because for some odd reason our NEO-6M module answers with NEO-7M payload...
"""
#Imports
import struct

#Constants
"""All constants (addresses) that will be used to find agcCnt and jamInd, will be written here."""

#UBX message header
SYNC_1 = 0xB5
SYNC_2 = 0x62
MON_CLASS = 0x0A # Message class for MON messages
HW_ID = 0x09 # Message ID for MON-HW
HW_LENGTH = 68 # Payload length in bytes (u-blox 6)
HW_LENGTH_7 = 60 # Payload length in bytes on u-blox 7 (NEO-7M). Our module answers with this one.
HEADER_LEN = 6 # sync1, sync2, class, id, length (2 bytes). The payload starts after this.

#agcCnt
AGC_OFFSET = 18 # Byte offset in the payload
AGC_FORMAT = "<H" # U2 = unsigned 2 bytes, little endian
AGC_SIZE = 2
AGC_MIN = 0
AGC_MAX = 8191 # range 0 to 8191

#jamInd
JAM_OFFSET = 53 # Byte offset in the payload (u-blox 6)
JAM_OFFSET_7 = 45 # Byte offset in the payload on u-blox 7 (shorter VP field). agcCnt is at 18 on both.
JAM_FORMAT = "<B" # U1 = unsigned 1 byte
JAM_SIZE = 1
JAM_MIN = 0 # 0 = no CW jamming
JAM_MAX = 255 # 255 = strong CW jamming

#Functions

#Read agcCnt from the payload
def read_agc(payload):
    """A line to read the agcCnt value out of a MON-HW payload (only the payload, not the header).
    It will return the value as a number between 0 and 8191."""
    return struct.unpack_from(AGC_FORMAT, payload, AGC_OFFSET)[0] #unpack_from reads the bytes from the given offset

#Read jamInd from the payload
def read_jam(payload):
    """A line to read the jamInd value out of a MON-HW payload (only the payload, not the header).
    It will return the value as a number between 0 and 255, where 0 is no jamming and 255 is strong jamming."""
    offset = JAM_OFFSET_7 if len(payload) == HW_LENGTH_7 else JAM_OFFSET #the payload length tells which module sent it
    return struct.unpack_from(JAM_FORMAT, payload, offset)[0]


#Test
if __name__ == "__main__":
    print("Test case 1: empty payload")
    payload = bytearray(HW_LENGTH)
    assert read_agc(payload) == 0 and read_jam(payload) == 0
    print("Test case 1 passed")
    print("Test case 2: max values")
    struct.pack_into(AGC_FORMAT, payload, AGC_OFFSET, AGC_MAX)
    struct.pack_into(JAM_FORMAT, payload, JAM_OFFSET, JAM_MAX)
    assert read_agc(payload) == 8191 and read_jam(payload) == 255
    print("Test case 2 passed")
