import network
import time

from time import sleep_ms

from wifi_secrets import NETWORKS # Git-ignored, see wifi_secrets_example.py


class WiFiManager:

    NETWORKS = NETWORKS

    SCAN_INTERVAL = 30

    HIDDEN_TIMEOUT = 5 # Shorter timeout for networks the scan didn't see (hidden, or out of range)

    def __init__(self, state):

        self.state = state

        self.wifi = network.WLAN(
            network.STA_IF
        )

        self.wifi.active(True)

        self.connected_ssid = None

        self.last_scan = 0

    # STATUS

    def is_connected(self):

        return self.wifi.isconnected()

    def ip(self):

        if self.wifi.isconnected():

            return self.wifi.ifconfig()[0]

        return None

    # CONNECT

    def scan_networks(self):

        try:

            results = self.wifi.scan()

        except Exception as e:

            print("Scan error:", e)

            return set()

        visible = set()

        # Decode each SSID by itself, so one SSID that isn't valid UTF-8 doesn't empty the whole scan

        for s in results:

            try:

                visible.add(s[0].decode())

            except Exception:

                pass

        return visible

    def connect(self, timeout=15):

        visible = self.scan_networks()

        print(
            "Visible:",
            visible
        )

        # Visible networks first, then the rest with a shorter timeout (hidden SSIDs are not in the scan)

        networks = (
            [(n, timeout) for n in self.NETWORKS if n[0] in visible]
            + [(n, self.HIDDEN_TIMEOUT) for n in self.NETWORKS if n[0] not in visible]
        )

        for (ssid, password), wait in networks:

            print(
                "Trying:",
                ssid
            )

            try:

                self.wifi.disconnect()

            except:
                pass

            self.wifi.connect(
                ssid,
                password
            )

            start = time.time()

            while (

                not self.wifi.isconnected()

                and

                time.time() - start
                < wait

            ):

                sleep_ms(200)

            if self.wifi.isconnected():

                self.connected_ssid = ssid

                self.state.wifi_ready = True

                print(
                    "Connected:",
                    ssid
                )

                print(
                    self.wifi.ifconfig()
                )

                return True

        self.state.wifi_ready = False

        return False

    # UPDATE

    def update(self):

        #
        # stadig forbundet
        #

        if self.wifi.isconnected():

            self.state.wifi_ready = True

            return

        #
        # disconnected
        #

        self.state.wifi_ready = False

        now = time.time()

        if (
            now - self.last_scan
            < self.SCAN_INTERVAL
        ):
            return

        self.last_scan = now

        self.connect()