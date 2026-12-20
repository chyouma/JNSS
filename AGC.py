""""General idea:
This code watches the agcCnt value from the GPS module, to find gain drops that can be caused by jamming.
agcCnt is the AGC Monitor (Automatic Gain Control) from agc_mon_hw.py, and is a number between 0 and 8191.
When a strong signal (like a jammer) is received, the AGC turns the gain down, so agcCnt drops.
First a baseline is made from a number of samples, and a threshold is calculated from it.
After that, every new agcCnt value is compared with two thresholds:
    current: the threshold from the newest calibration
    long: the threshold from the last HISTORY_COUNT calibrations (mean of all samples, average std of each
            calibration), so a slow drop over several calibrations is also found
If CONFIRM_SAMPLES values in a row are below a threshold, one warning is sent out,
and when they are above it again, one "cleared" message is sent out.
The baseline is made again every RECALIBRATE_MS, while the monitoring goes on.
check(value) is called with one value at a time and returns at once, so it can be called from main's loop.
"""
#Imports
import time

#Constants
"""All constants that will be used during this code, will be written here."""

TDROP = 146*3 # Allowed natural drop in the baseline (value is about 4.5 dB, check Claude/AGC_dB_cal.py for further details)
TRISE = 146*5 # Allowed natural rise in the baseline. Above it the gain is turned up because the signal is weak
              # (dead zone / bad connection, for example indoors), which also lowers C/N0 without any jamming
SIGMA_K = 3 # Number of standard deviations below the mean
SAMPLE_COUNT = 30 # Number of samples per calibration
CONFIRM_SAMPLES = 2 # Number of values in a row below a threshold before a warning is sent out
RECALIBRATE_MS = 15 * 60 * 1000 # New baseline every 15 minutes
HISTORY_COUNT = 4 # Number of calibrations used in the long baseline (4 x 15 min = 1 hour)

#Functions

#Calculate the mean of the samples
def mean(samples):
    return sum(samples) / len(samples)


#Calculate the sample standard deviation of the samples
def std(samples):
    m = mean(samples)
    return (sum((x - m) ** 2 for x in samples) / (len(samples) - 1)) ** 0.5


#Calculate the threshold for a gain drop
def gain_drop_threshold(samples):
    return mean(samples) - SIGMA_K * std(samples) - TDROP


#Calculate the long threshold from the history
def long_threshold(history):
    """It uses the mean of all samples, but the average std of each calibration. If all samples were pooled,
    a slow drift between calibrations would make the std grow, so the threshold would drop exactly
    when a slow drop should be found."""
    all_samples = [x for samples in history for x in samples]
    avg_std = mean([std(samples) for samples in history])
    return mean(all_samples) - SIGMA_K * avg_std - TDROP


#Everything the checks have to remember between two values
state = {}

#Start over
def reset():
    """Forget the baseline, so the next SAMPLE_COUNT values make a new first calibration."""
    state.update({
        "history": [], # The samples from the last HISTORY_COUNT calibrations, newest last
        "samples": [], # Samples for the first calibration
        "calibrated": False, # True when the first calibration is done
        "current": None, # The current threshold
        "long": None, # The long threshold
        "last_calibration": 0, # Time of the newest calibration
        "low_current": 0, # Number of values in a row below the current threshold
        "low_long": 0, # Number of values in a row below the long threshold
        "alarm_current": False, # True while a warning from the current check is active
        "alarm_long": False, # True while a warning from the long check is active
        "pending": [], # Samples for the next calibration
        "high": None, # The dead zone threshold (gain turned up)
        "high_count": 0, # Number of values in a row above the dead zone threshold
        "dead_zone": False, # True while CONFIRM_SAMPLES values in a row are above the dead zone threshold
    })

reset()


def recalibrate(samples):
    """Add a new baseline, and keep only the last HISTORY_COUNT calibrations.
    It sets the current threshold, the long threshold and the time of the calibration."""
    history = state["history"]
    history.append(samples)
    if len(history) > HISTORY_COUNT:
        history.pop(0) # Remove the oldest calibration
    state["current"] = gain_drop_threshold(history[-1])
    state["long"] = long_threshold(history)
    state["high"] = mean(history[-1]) + SIGMA_K * std(history[-1]) + TRISE
    state["last_calibration"] = time.ticks_ms()
    print("Calibrated (%d/%d), threshold current %.1f, long %.1f"
          % (len(history), HISTORY_COUNT, state["current"], state["long"]))


#Check one agcCnt value and warn about gain drops
def check(value, on_alarm, on_clear, on_ok=None, on_calibrated=None):
    """Called with every new agcCnt value (once a second). It returns at once, so it does not block main.
    The first SAMPLE_COUNT values make the first baseline. After that every value is compared with two thresholds:
        current -> the threshold from the newest calibration
        long -> the threshold from the last HISTORY_COUNT calibrations (see long_threshold)
    If CONFIRM_SAMPLES values in a row are below a threshold, on_alarm is called once with the name of the check,
    the value and the threshold, so a single outlier does not cause a warning.
    When the value is above the threshold again, on_clear is called once with the same information.
    on_ok is called with the value when it is above both thresholds (optional, for testing).
    on_calibrated is called once, when the first calibration is done (optional, used by jamming_det.py).
    The baseline is calibrated again every RECALIBRATE_MS."""
    if value is None: # The GPS didn't answer
        return

    #Only the first calibration comes before the checks, because there is nothing to compare with before it is done
    if not state["calibrated"]:
        state["samples"].append(value)
        if len(state["samples"]) == SAMPLE_COUNT:
            recalibrate(state["samples"])
            state["samples"] = []
            state["calibrated"] = True
            if on_calibrated:
                on_calibrated()
        return

    """When RECALIBRATE_MS has passed, the next SAMPLE_COUNT values are collected in pending and used as the
    new baseline. They are also checked as normal values below, so the monitoring does not stop.
    A value below a threshold (a possible jammer) starts the collection over, so a jammer that stays on
    is never learned as the new baseline, and the warning stays active until the jammer is gone."""
    current, long = state["current"], state["long"]
    if time.ticks_diff(time.ticks_ms(), state["last_calibration"]) >= RECALIBRATE_MS:
        if value < current or value < long or value > state["high"]: # A dead zone is not learned as the baseline either
            state["pending"] = []
        else:
            state["pending"].append(value)
        if len(state["pending"]) == SAMPLE_COUNT:
            recalibrate(state["pending"])
            state["pending"] = []

    state["low_current"] = state["low_current"] + 1 if value < current else 0
    state["low_long"] = state["low_long"] + 1 if value < long else 0
    state["high_count"] = state["high_count"] + 1 if value > state["high"] else 0
    state["dead_zone"] = state["high_count"] >= CONFIRM_SAMPLES # Gain turned up: weak signal, not a jammer

    """A warning is only sent once when it starts, and not again every second while the value is low.
    It is cleared once when the value is above the threshold again."""
    if state["low_current"] >= CONFIRM_SAMPLES and not state["alarm_current"]:
        state["alarm_current"] = True
        on_alarm("current", value, current)
    elif state["low_current"] == 0 and state["alarm_current"]:
        state["alarm_current"] = False
        on_clear("current", value, current)
    if state["low_long"] >= CONFIRM_SAMPLES and not state["alarm_long"]:
        state["alarm_long"] = True
        on_alarm("long", value, long)
    elif state["low_long"] == 0 and state["alarm_long"]:
        state["alarm_long"] = False
        on_clear("long", value, long)
    if state["low_current"] == 0 and state["low_long"] == 0 and on_ok:
        on_ok(value)


#Watch the agcCnt values in a loop (only for the device test, it never returns)
def monitor(read_sample, on_alarm, on_clear, on_ok=None, on_calibrated=None):
    while True:
        value = read_sample()
        if value is None:
            print("No reply from GPS")
        check(value, on_alarm, on_clear, on_ok, on_calibrated)


#Print a warning
def print_alarm(check, value, threshold):
    """A line to print a warning, saying which check found the gain drop, the agcCnt value and the threshold."""
    print("AGC warning (%s): gain drop (agcCnt %d < threshold %.1f)" % (check, value, threshold))


#Print that a warning is over
def print_clear(check, value, threshold):
    """A line to print that a warning is over, saying which check, the agcCnt value and the threshold."""
    print("AGC cleared (%s): agcCnt %d is above threshold %.1f again" % (check, value, threshold))


#Device test
if __name__ == "__main__":
    #The GPS is only imported here, so the rest of the file can also be imported and tested without a GPS.
    from agc_mon_hw import poll_agc
    monitor(poll_agc, print_alarm, print_clear, on_ok=lambda value: print("ok", value))
