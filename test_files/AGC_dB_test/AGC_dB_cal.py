"""agcCnt (0-8191) is only a count, and says nothing about how many dB the gain changes.
This file is used to find that: it prints agcCnt once a second, while the B210 (chamber-tx) sends
the sky at known levels in dB, with the interferer at its lowest (no jamming).
Each line is "AGC <ms since start> <agcCnt>", so it can be lined up with the levels in the chamber log.
From the agcCnt at each level, the number of counts per dB is found (see AGC_DB_PER_COUNT below).
"""
#Imports
import time
from agc_mon_hw import poll_agc # Importing agc_mon_hw opens the UART

#Constants
"""All constants that will be used during this code, will be written here."""

AGC_DB_PER_COUNT = 0.0104 # dB of gain per agcCnt count (about 96 counts per dB), measured 2026-12-01 with B210 TX gain 40-80 dB
AGC_STEP = 146 # agcCnt only changes in steps of 146 counts (about 1.5 dB)
AGC_MIN_INPUT_DB = 20 # agcCnt does not react below about sky +20 dB (B210 TX gain 40 dB): the receiver's own noise is stronger

#Functions

#Turn a drop in agcCnt into dB
def agc_drop_db(baseline, value):
    """A line to turn a drop in agcCnt (baseline - value) into a drop in gain in dB, using AGC_DB_PER_COUNT."""
    return (baseline - value) * AGC_DB_PER_COUNT


#Device test
if __name__ == "__main__":
    start = time.ticks_ms()
    while True:
        print("AGC %d %s" % (time.ticks_diff(time.ticks_ms(), start), poll_agc()))
