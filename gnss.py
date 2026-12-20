from machine import UART, Pin
import sys
import time
import jamming_det as jamming_det

class GNSS:

    def __init__(
        self,
        state,
        tx_pin=20,
        rx_pin=6,
        verbose=False
    ):

        self.state = state
        self.verbose = verbose
        self.buffer = b""
        self._cno_cycle = {}
        self.gps_data = {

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

        self.uart = UART(
            1,
            baudrate=9600,
            tx=Pin(tx_pin),
            rx=Pin(rx_pin),
            rxbuf=4096
        )

        self.uart.read()

        
        # Jamming detection (AGC + C/N0)
        

        self.jam_buffer = b""

        self.last_jam_poll = time.ticks_ms()

        self.uart.write(
            jamming_det.POLL_MON_HW
        )



    
    # GPRMC
  

    def _gprmc(self, sentence):

        data = sentence.split(",")
        self.gps_data["time"] = data[1]
        self.gps_data["valid"] = data[2]
        self.gps_data["lat"] = (data[3] + " " + data[4])
        self.gps_data["lon"] = (data[5] + " " + data[6])
        self.gps_data["speed"] = (float(data[7]) if data[7] else 0.0)
        self.gps_data["date"] = data[9]

        # GPS Fix

        self.state.gnss_ready = (data[2] == "A")

    
    # GGA
    

    def _gga(self, sentence):
        data = sentence.split(",")
        self.gps_data["sats"] = (int(data[7])

            if data[7]

            else 0)

        self.gps_data["hdop"] = (
            float(data[8])

            if data[8]

            else 0.0
        )

    # GSA

    def _gsa(self, sentence):
        data = sentence.split(",")
        self.gps_data["active_sats"] = [
            int(sat)

            for sat in data[3:15]
            if sat]

        self.gps_data["pdop"] = (
            float(data[-3])
            if data[-3]
            else 0.0)

        self.gps_data["hdop"] = (
            float(data[-2])
            if data[-2]
            else 0.0)

        vdop = data[-1].split("*")[0]
        self.gps_data["vdop"] = (
            float(vdop)
            if vdop

            else 0.0)

    # GSV

    def _gsv(self, sentence):
        data = sentence.split(",")
        total_msgs = int(data[1])
        msg_num = int(data[2])

        if msg_num == 1:
            self._cno_cycle = {}

        for i in range(4, len(data) - 3, 4):
            sat_id = data[i]
            cno = data[i + 3]
            cno = cno.split("*")[0]

            if not sat_id:

                continue

            try:

                sat_id = int(sat_id)

            except:

                continue

            if cno.isdigit():

                self._cno_cycle[sat_id] = int(cno)

            else:

                self._cno_cycle[sat_id] = 0

        if msg_num == total_msgs:
            self.gps_data["cno"] = (self._cno_cycle.copy())

    # CHECKSUM

    def _checksum_ok(self, sentence): # Stops incomplete or corrupted sentences
        # NMEA: $<body>*<XOR of all body chars as 2 hex digits>
        star = sentence.find("*")

        if star < 0 or len(sentence) < star + 3:
            return False

        cs = 0

        for c in sentence[1:star]:
            cs ^= ord(c)

        try:
            return cs == int(sentence[star + 1:star + 3], 16)

        except ValueError:
            return False

    # PARSE

    def _parse(self, sentence):

        if sentence.startswith("$GPRMC"):
            self._gprmc(sentence)

            return True

        elif sentence.startswith("$GPGGA"):
            self._gga(sentence)

        elif sentence.startswith("$GPGSA"):
            self._gsa(sentence)

        elif sentence.startswith("$GPGSV"):
            self._gsv(sentence)

        return False

    # UPDATE

    def update(self):

        if not self.uart.any():

            return None

        chunk = self.uart.read()

        if not chunk:

            return None

        self.buffer += chunk

        # The same bytes go to jamming_det (MON-HW answer + NMEA)
        self.jam_buffer += chunk

        if len(self.jam_buffer) > 4096:
            self.jam_buffer = self.jam_buffer[-4096:] # Keep only the newest 4096 bytes, so memory can't run out if update_jamming isn't called

        while b"\n" in self.buffer:

            line, self.buffer = self.buffer.split(b"\n", 1)

            # The binary MON-HW answer (UBX) is also on this UART, and can be
            # in front of an NMEA line, so only the part from '$' is used
            start = line.find(b"$")

            if start < 0:
                continue

            try:
                sentence = line[start:].decode().strip()

            except UnicodeError:
                continue # Binary data, not an NMEA sentence

            if not self._checksum_ok(sentence):
                continue # Cut off or mixed with the MON-HW answer

            try:

                is_position = self._parse(sentence)

                # Returner payload ved GPRMC
                
                if is_position:

                    if self.verbose:
                        print(
                            "GPS:",
                            self.gps_data["lat"],
                            self.gps_data["lon"])

                    return (
                        self.gps_data
                        .copy()
                    )

            except Exception as e:

                print("\n===== GNSS ERROR =====")
                sys.print_exception(e)
                print("======================\n")




        
        # Beskyt buffer

        if len(self.buffer) > 4096:
            self.buffer = b""

        return None

    # Jamming

    def update_jamming(self):
        """Called often from main. Once a second the data from
        that second (MON-HW answer + NMEA) is given to jamming_det,
        and the GPS is asked for a new MON-HW answer.
        Returns True when jamming_det has been updated."""

        now = time.ticks_ms()

        if time.ticks_diff(now, self.last_jam_poll) < 1000:

            return False

        self.last_jam_poll = now

        try:

            jamming_det.update(self.jam_buffer)

        except Exception as e:

            print("Jamming detection error:", e)

        self.jam_buffer = b""

        self.uart.write(jamming_det.POLL_MON_HW)
        return True

    def jam_status(self):
        # Return the current jamming detection status, as a dict.
        s = jamming_det.state

        return {
            "result": s["result"],
            "agc": list(s["agc"]),
            "cndr": s["cndr"],
            "calibrated": s["calibrated"]
        }


    # STATUS

    def has_fix(self):

        return self.state.gnss_ready

    def data(self):

        return self.gps_data.copy()