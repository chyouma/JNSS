""""General idea:
The Neo-M6 module we are using to gather this data, automatically gets the C/N0 values, without there needing to be made a 
formula to do so. 
As such, this code will be made by comparing this read value to a baseline value. 
The baseline value is being set at 9 dBHZ, where being at or below this baseline is cause for some concern. 
If two or more satelites are below this baseline, we can assume that something is potentially being jammed. As such a
warnning will be sent out."""
#Imports

#Constants
"""All constants that will be used during this code, will be written here."""

Table = "cn0_data"
TIME_NAME = "Epoch / utc / hour / so on"
Status_col = "status"
MIN_SAT = 4 # the minimum for valid data

Baseline = 15 #dBHZ, below normal indoor dips (measured 7-18 dBHZ without jamming). Raised by set_baseline at start-up
ABS_FLOOR = 15 #dBHZ, the baseline is never set lower than this
DROP_DB = 8 #dB below the calibrated C/N0 before a satellite counts as low
STRONG_DROP = 6 #dB the strongest satellites must drop before it can be jamming
Strong_base = None #Mean C/N0 of the 2 strongest satellites at start-up, set by set_baseline

#Functions

#Mean C/N0 of the strongest satellites
def strong(cn0):
    """A line to get the mean C/N0 of the 2 strongest satellites (lost satellites with 0 are left out).
    A jammer raises the noise for all satellites, so the strongest ones drop too. A wall or a building only
    blocks some of them, so the strongest ones stay strong."""
    top = sorted(v for v in cn0.values() if v > 0)[-2:]
    return sum(top) / len(top) if top else 0

#Set the baseline from the start-up calibration
def set_baseline(cal, strong_cal=None):
    """A line to set the baseline DROP_DB below the C/N0 measured during the start-up calibration, but never below ABS_FLOOR.
    strong_cal is the C/N0 of the strongest satellites (see strong) during the calibration.
    It is only set once at start-up, so a jammer that turns on later can not pull the baseline down."""
    global Baseline, Strong_base
    Baseline = max(ABS_FLOOR, cal - DROP_DB)
    Strong_base = strong_cal
    return Baseline

#Compare the values we have to the baseline
def baseline_compare(cn0):
    """A line to compare the values we get from the NEO_M6, with the baseline value that has been chosen (30 dbhz). 
    It will return how many of them, in numbers, are below the baseline."""
    return [Sat for Sat, CN0_val in cn0.items() if CN0_val <= Baseline] #cn0.items is thee dictionary you send in. 
    #CN0_val is the dbHZ value you put into the dictionary. Sat is the satellite number in the dictionary. 

#Classify whether it's a jamming attempt or not.
def classify(cn0):
    """It will put the given dictionary into the function baseline_compare. From here, it will get the number of the given values, that are
    above the baseline value. 
    With this information, the data is sanitized and a percentage is calculated according to how ever many satellites are below the given baseline.
    From here, it will return whether it's ok, or jamming with various middle steps between to prevent false-positives. 
    If the returned number is 0, that means none of them are below the baseline."""
    
    if not cn0:
        return "No data", []
    elif len(cn0) < MIN_SAT:
        return "Not enough satellites for useful data", list(cn0)
    
    low = baseline_compare(cn0)
    if Strong_base is not None and strong(cn0) >= Strong_base - STRONG_DROP:
        return "OK", low # The strongest satellites are still strong: something blocks some of them, not a jammer
    Num_Jam = len(low)/len(cn0) * 100 # Calculate the percentage of satellites below the baseline


    if Num_Jam >= 60:
        return "JAMMING", low
    if Num_Jam >= 40:
        return "BAD WARNING", low
    if Num_Jam >= 20:
        return "WARN", low
    return "OK", low


#Test
if __name__ == "__main__":
    """The tests use Baseline = 15, so values of 15 and below count as low."""

    print("Test case 1: All below baseline")
    assert classify({"1": 3, "5":3, "94":5, "39":2}) == ("JAMMING", ["1", "5", "94", "39"])
    print("Test case 1 passed")
    print("Test case 2: 2 satellites below baseline, 2 above")
    assert classify({"1": 3, "5":3, "94":40, "39":42}) == ("BAD WARNING", ["1", "5"])
    print("Test case 2 passed")
    print("Test case 3: 1 satellite below baseline, 3 above")
    assert classify({"1": 45, "5":3, "94":56, "39":40}) == ("WARN", ["5"])
    print("Test case 3 passed")
    print("Test case 4: no data")
    assert classify({}) == ("No data", [])
    print("Test case 4 passed")
    print("Test case 5: not enough satellites")
    assert classify({"1": 3, "5":3}) == ("Not enough satellites for useful data", ["1", "5"])
    print("Test case 5 passed")
    print("Test case 6: set_baseline never goes below ABS_FLOOR")
    assert set_baseline(40) == 32 and set_baseline(10) == ABS_FLOOR
    print("Test case 6 passed")
    print("Test case 7: strongest satellites still strong -> OK, all of them 10 dB lower -> jamming")
    set_baseline(31, 47)
    window = {24: 15, 17: 52, 10: 29, 19: 42, 12: 0, 13: 26, 32: 0} # Measured behind a window, no jammer
    assert classify(window)[0] == "OK"
    assert classify({sat: max(0, v - 10) for sat, v in window.items()})[0] == "JAMMING"
    print("Test case 7 passed")


    #device test
    