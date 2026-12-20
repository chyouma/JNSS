"""General idea:
This code combines the two jamming detections, AGC (AGC.py) and C/N0 (CNDR_det.py), into one program.
Once a second the GPS is asked for a UBX-MON-HW message (agc_mon_hw.py). Everything read from the GPS in that second
holds both the MON-HW answer and the NMEA data, and is given to update(buf), so the same read is used for both detections:
    AGC: agcCnt is read from the MON-HW answer and checked by AGC.check (baseline, thresholds, warnings)
    C/N0: the C/N0 values are read from the $GPGSV lines (same way as sorted_data.py) and checked by CNDR_det.classify
Only one UART reader is used, because the GPS only has one UART.
When one of the detections changes, one line with the combined result is printed:
    JAMMING -> both AGC and C/N0 see it
    POSSIBLE JAMMING -> only one of them sees it
    OK -> none of them see it
How to use it from main, which reads the GPS UART itself:
    once a second: uart.write(jamming_det.POLL_MON_HW), wait 1 second, jamming_det.update(uart.read())
    the result is in jamming_det.state["result"] (None until the first calibration is done, ~50 s)
    jamming_det.reset() starts over, for example after the GPS has been off
update returns at once, and nothing is opened when this file is imported.
On the ESP32 all files are in the same folder: AGC.py, AGC_addresses.py, agc_mon_hw.py, CNDR_det.py and this file.
(In this repo AGC.py, AGC_addresses.py, agc_mon_hw.py and CNDR_det.py are kept in the Detection folder.)"""
#Imports (they give errors in IDEs, but work on ESP due it not being folder seperated)
import AGC
import CNDR_det
from agc_mon_hw import poll_mon_hw, get_agc, POLL_MON_HW # poll_mon_hw opens the UART, only used by the device test
import time

#Constants
"""All constants that will be used during this code, will be written here."""

CNDR_WARNINGS = ("BAD WARNING", "JAMMING") # CNDR_det.classify results that count as a sign of jamming (WARN alone is often one weak satellite)
MIN_ELEV = 15 # Satellites below this elevation [degrees] are left out, they are always weak
LOST_HOLD_MS = 30000 # A lost satellite only counts as C/N0 0 if it had a value within this time
CONFIRM_S = 5 # Number of samples in a row a new CNDR status must be seen before it is used
PRINT_EVERY_SAMPLE = False # True = print agcCnt (also while calibrating), C/N0 and CNDR status every second (for testing)
STARTUP_DELAY = 5 # Seconds to let the GPS run before the first calibration starts

#Variables
cno = {} # Satellite number -> C/N0 [dB-Hz], from the newest complete set of $GPGSV lines
gsv_set = {} # The $GPGSV set being read now, copied to cno when its last line arrives
state = {} # Filled by reset()

#Functions

#Start over
def reset():
    """A line to forget everything, so a new first calibration is made."""
    cno.clear()
    gsv_set.clear()
    state.update({"agc": [], # The active AGC checks
                  "cndr": "No data", # The CNDR status
                  "result": None, # The last printed result
                  "calibrated": False, # If the first calibration is done
                  "cal_started": False, # If "Calibrating..." has been printed
                  "tracked": {}, # Satellite -> time (ticks_ms) it last had a C/N0 value
                  "pending": None, # A new CNDR status that is waiting to be confirmed
                  "pending_count": 0, # Number of samples in a row the pending status has been seen
                  "cal": [], # Median C/N0 of each sample during the first calibration
                  "cal_strong": [], # C/N0 of the strongest satellites in each sample during the first calibration
                  "gsv_next": 0}) # The number of the next $GPGSV message in the set (0 = wait for a new set)
    AGC.reset()

reset()


#Read the C/N0 values out of the $GPGSV lines
def gsv_get_data(buf):
    """A line to find the $GPGSV lines in the data read from the GPS, and put their C/N0 values into cno.
    The parsing is the same as gsv_get_data in sorted_data.py, with two changes:
        - a set is collected in gsv_set and only replaces cno when its last line arrives, so a satellite that
          is lost (for example because of jamming) does not keep its old value forever, and a set that is split
          over two reads is not checked half way
        - a line without '*' (the checksum) is cut off at the end of the read, and is skipped, because its last
          C/N0 value could be cut off too (45 read as 4)
        - a satellite that has been tracked, but now has an empty C/N0 (lost, but still in view) is kept with C/N0 0,
          so it counts as below the baseline in CNDR_det. Before, a jammer that made the GPS lose the satellites
          made them disappear, so it looked like there were fewer low satellites, not more.
          A satellite that was never tracked (right after start-up) is still left out, so start-up isn't seen as jamming.
          A lost satellite only counts as 0 for LOST_HOLD_MS, so a satellite that is just blocked stops counting.
        - satellites below MIN_ELEV are left out, because they are always weak"""
    now = time.ticks_ms()
    for line in buf.split(b"\n"):
        start = line.find(b"$") # The binary MON-HW answer can be in front of an NMEA line
        if start < 0:
            continue
        try:
            sentence = line[start:].decode().strip()
        except Exception: # The MON-HW answer is binary, and can not be read as text
            continue
        if not sentence.startswith("$GPGSV") or "*" not in sentence:
            continue
        data = sentence.split(",")
        if data[2] == "1": # First message of a new set
            gsv_set.clear()
            state["gsv_next"] = 1
        if data[2] != str(state["gsv_next"]): # A message of the set was lost (cut off at the end of a read),
            state["gsv_next"] = 0              # so the rest of the set is thrown away
            continue
        state["gsv_next"] += 1
        for i in range(4, len(data) - 3, 4):
            sat_id = data[i]
            elev = data[i + 1]
            value = data[i + 3].split("*")[0]
            if not sat_id or (elev.isdigit() and int(elev) < MIN_ELEV): # Low satellites are always weak. An empty
                continue                                                  # elevation (no fix yet) is kept, else all are lost
            sat = int(sat_id)
            if value.isdigit():
                gsv_set[sat] = int(value)
                state["tracked"][sat] = now
            elif sat in state["tracked"] and time.ticks_diff(now, state["tracked"][sat]) < LOST_HOLD_MS:
                gsv_set[sat] = 0 # An empty C/N0 means the satellite is not tracked (anymore)
        if data[2] == data[1]: # Last message of the set: only a complete set is used, so a set split
            cno.clear()          # over two reads doesn't look like most satellites were lost
            cno.update(gsv_set)


#Print the combined result when it changes
def report():
    """A line to combine the AGC and C/N0 results into one, and print it, but only when it changes."""
    agc_jam = len(state["agc"]) > 0
    cndr_jam = state["cndr"] in CNDR_WARNINGS
    if agc_jam and cndr_jam:
        result = "JAMMING (AGC and C/N0)"
    elif agc_jam:
        result = "POSSIBLE JAMMING (AGC only)"
    elif cndr_jam and (AGC.state["dead_zone"] or (state["result"] or "").startswith("DEAD ZONE")):
        # Low C/N0 because the signal is weak (gain turned up), not a jammer. It stays a dead zone until C/N0 is OK
        # again, because C/N0 takes CONFIRM_S samples to clear, and would else look like jamming for a moment
        result = "DEAD ZONE (bad connection)"
    elif cndr_jam:
        result = "POSSIBLE JAMMING (C/N0 only)"
    else:
        result = "OK"
    if result != state["result"]:
        state["result"] = result
        print("Combined: %s, AGC checks %s, C/N0 %s" % (result, state["agc"], state["cndr"]))


#Check one second of data from the GPS
def update(buf):
    """Give one second of data from the GPS (the MON-HW answer and the NMEA data). It finds the C/N0 values and checks
    them with CNDR_det.classify, and gives agcCnt to AGC.check (nothing happens there if there was no MON-HW answer).
    During the first calibration only agcCnt is read (printed when PRINT_EVERY_SAMPLE is True), the C/N0 checks start after it."""
    if not state["calibrated"]:
        if not state["cal_started"]: # Printed once, when the first calibration starts
            print("Calibrating...")
            state["cal_started"] = True
        gsv_get_data(buf)
        if cno: # The median C/N0 of this sample, used for the C/N0 baseline
            state["cal"].append(sorted(cno.values())[len(cno) // 2])
            state["cal_strong"].append(CNDR_det.strong(cno))
        value = get_agc(buf)
        if PRINT_EVERY_SAMPLE:
            print("Calibrating, agcCnt %s" % value)
        AGC.check(value, on_alarm, on_clear, on_calibrated=on_calibrated)
        return
    gsv_get_data(buf)
    status, low = CNDR_det.classify(cno)
    if status == state["cndr"]:
        state["pending"] = None
    elif status != state["pending"]: # A new status, start counting
        state["pending"] = status
        state["pending_count"] = 1
    else:
        state["pending_count"] += 1
    if state["pending"] is not None and state["pending_count"] >= CONFIRM_S: # Seen CONFIRM_S times in a row
        print("C/N0: %s, low satellites %s" % (status, low))
        state["cndr"] = status
        state["pending"] = None
        report()
    value = get_agc(buf)
    if PRINT_EVERY_SAMPLE:
        print("agcCnt %s, C/N0 %s, %s" % (value, cno, status))
    AGC.check(value, on_alarm, on_clear, on_calibrated=on_calibrated)
    report() # The dead zone can start or end without the C/N0 status changing (only prints when the result changes)


#AGC warning
def on_alarm(check, value, threshold):
    """Called by AGC.check when a gain drop is found. It prints the AGC warning and the combined result."""
    AGC.print_alarm(check, value, threshold)
    state["agc"].append(check)
    report()


#AGC warning is over
def on_clear(check, value, threshold):
    """Called by AGC.check when a gain drop is over. It prints that the warning is over and the combined result."""
    AGC.print_clear(check, value, threshold)
    state["agc"].remove(check)
    report()


#First calibration is done
def on_calibrated():
    """Called by AGC.check when the first calibration is done. The C/N0 baseline is set from the median C/N0
    measured during the calibration (only once, so a jammer that turns on later can't pull it down).
    From now on the C/N0 checks are also run."""
    if state["calibrated"]: # Only the first calibration sets the C/N0 baseline
        return
    if state["cal"]:
        cal = sorted(state["cal"])[len(state["cal"]) // 2]
        strong_cal = sorted(state["cal_strong"])[len(state["cal_strong"]) // 2]
        print("C/N0 baseline %d dBHZ (calibrated C/N0 %d, strongest satellites %.1f)"
              % (CNDR_det.set_baseline(cal, strong_cal), cal, strong_cal))
    state["calibrated"] = True
    report() # The result goes from None to OK


#Device test
if __name__ == "__main__":
    print("Starting, calibration begins in %d seconds" % STARTUP_DELAY)
    time.sleep(STARTUP_DELAY)
    while True:
        update(poll_mon_hw())
