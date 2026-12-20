import wifi
from machine import Pin, ADC, WDT, deepsleep, reset
import time
import gc
from gnss import GNSS
from mqtt import MQTT
import sys

# STATES

STATE_BOOT = 0
STATE_NORMAL = 1
STATE_LOW_POWER = 2
STATE_SLEEP = 3

WATCHDOG_TIMEOUT = 6000000  # 60 sekunder
NEED_START_PIN = False  # Hvis sandt, venter enheden på GPIO23 før opstart


# SHARED STATE

class SystemState:

    def __init__(self):
        self.mode = STATE_BOOT
        self.show_battery = False
        self.battery_voltage = 0.0
        self.battery_percent = 0
        self.gnss_ready = False
        self.wifi_ready = False
        self.jamming = False
        self.jam_status = None
        self.jam_level = 0 # 0 = no jamming, 1 = possible jamming (yellow), 2 = jamming (red)
        self.mqtt_flash = False
        self.last_alive_seen = time.time()
        self.zone_state = 0
        self.last_alive_seen = time.time()        

# RGB

class RGB:

    def __init__(self, state):
        self.state = state
        self.r = Pin(7, Pin.OUT)
        self.g = Pin(21, Pin.OUT) # Moved from 21, because GPIO 21 is the GPS UART TX
        self.b = Pin(22, Pin.OUT)
        self.flash_end = 0

        self.zone_pin = Pin(5, Pin.IN, Pin.PULL_UP)
        self.last_zone_pin = 1

    def set(self, r, g, b):

        self.r.value(r)
        self.g.value(g)
        self.b.value(b)

    def off(self):
        self.set(0, 0, 0)

    def update(self):

        #
        # Test af zoneskift på GPIO5
        #
        pin_state = self.zone_pin.value()

        if self.last_zone_pin and not pin_state:
            self.state.zone_state += 1

            if self.state.zone_state > 3:
                self.state.zone_state = 0

            print("Zone =", self.state.zone_state)

        self.last_zone_pin = pin_state

        now = time.ticks_ms()

        # MQTT Flash

        if self.state.mqtt_flash:
            self.state.mqtt_flash = False
            self.flash_end = now + 100
            self.set(0, 0, 1)
            return

        if self.flash_end:
            if time.ticks_diff(self.flash_end, now) > 0:
                
                return

            self.flash_end = 0

        # Boot

        if self.state.mode == STATE_BOOT:
            if int(time.time() * 2) % 2:
                self.set(0, 0, 1)

            else:
                self.off()

            return

        # Batteri visning

        if self.state.show_battery:
            p = self.state.battery_percent

            if p >= 75:
                self.set(0, 1, 0)

            elif p >= 50:
                self.set(1, 1, 0)

            elif p >= 25:
                self.set(1, 1, 0)

            else:
                self.set(1, 0, 0)

            return

        # LP mode

        if self.state.mode == STATE_LOW_POWER:
            self.off()

            return

        # Jamming (går forud for zone farven)

        if self.state.jam_level == 2:
            self.set(1, 0, 0)      # Rød: jamming

            return

        if self.state.jam_level == 1:
            self.set(1, 1, 0)      # Gul: mulig jamming

            return

        #
        # Zone visning
        #
        if self.state.zone_state == 2:
            self.set(1, 0, 0)      # Rød

        elif self.state.zone_state == 1:
            self.set(1, 1, 0)      # Gul

        else:
            self.set(0, 1, 0)      # Grøn

# BUZZER

class Buzzer:

    def __init__(self):
        self.pin = Pin(4, Pin.OUT)
        self.muted = False
        self.beep_end = 0 # When the beep stops (ticks_ms), 0 = not beeping

    # Turns the buzzer on without blocking the loop. update turns it off again.

    def beep(self, duration=100):
        if not self.muted:
            self.pin.on()
            self.beep_end = time.ticks_add(time.ticks_ms(), duration)

    def update(self):
        if self.beep_end and time.ticks_diff(self.beep_end, time.ticks_ms()) <= 0:
            self.pin.off()
            self.beep_end = 0

    def mute(self):
        self.muted = True
        self.pin.off() # Also stops a beep

# BATTERY

class Battery:

    def __init__(self, state):
        self.state = state
        self.adc = ADC(Pin(0))
        self.adc.atten(ADC.ATTN_11DB)

    def update(self):
        raw = self.adc.read_u16()
        voltage = (raw / 65535) * 3.3

        # Juster efter spændingsdeler

        voltage *= 2
        self.state.battery_voltage = voltage
        p = int(max(0, min(100,((voltage - 3.2) * 100))))
        self.state.battery_percent = p

# BUTTON

class Button:

    def __init__(self, state, buzzer, device):

        self.state = state
        self.buzzer = buzzer
        self.device = device
        self.pin = Pin(5, Pin.IN, Pin.PULL_UP)
        self.press_start = None

    def update(self):

        pressed = not self.pin.value()

        # Start

        if pressed and self.press_start is None:
            self.press_start = time.ticks_ms()

        # Hold inde

        if pressed and self.press_start:
            duration = time.ticks_diff(time.ticks_ms(), self.press_start)

            if duration > 2000:
                self.state.show_battery = True

            if duration > 10000:
                self.device.enter_sleep()

        # Slip

        if not pressed and self.press_start:

            duration = time.ticks_diff(time.ticks_ms(), self.press_start)

            self.press_start = None
            self.state.show_battery = False

            if duration < 500:

                self.buzzer.mute()

                print("Alarm muted")

# MAIN DEVICE

class SecurityDevice:

    def __init__(self):

        if NEED_START_PIN:
            self.start_pin = Pin(16, Pin.IN, Pin.PULL_UP)
        self.state = SystemState()
        self.rgb = RGB(self.state)
        self.buzzer = Buzzer()
        self.battery = Battery(self.state)
        self.mqtt = MQTT()
        self.wifi = wifi.WiFiManager(self.state)
        self.gnss = GNSS(self.state)
        self.last_gps_publish = 0
        self.button = Button(self.state, self.buzzer, self)
        self.wdt = WDT(timeout=WATCHDOG_TIMEOUT)
        self.lp_timeout = None
        self.last_heartbeat = time.time()
        self.jam_changed = False # True when the jam status has changed and not been sent yet

    
    def mqtt_flash(self):
        self.state.mqtt_flash = True


    def boot(self):
        print("BOOTING")

        boot_start = time.time()

        # WiFi først

        while not self.state.wifi_ready:

            self.wifi.update()
            self.rgb.update()

            if (time.time() - boot_start> 120):
            
                print("WiFi timeout")
            
                break

            time.sleep_ms(100)

        # GNSS bagefter
        
        print("Waiting for GNSS...")

        gnss_start = time.time()

        while not self.state.gnss_ready:

            self.wifi.update()
            self.mqtt.update()
            self.gnss.update()
            self.gnss.update_jamming()
            self.rgb.update()

            if time.time() - gnss_start > 30:
                print("GNSS Timeout")
                break

            time.sleep_ms(100)

        if self.state.gnss_ready:
            print("GNSS Ready")

        # MQTT til sidst

        if self.state.wifi_ready:

            try:

                self.mqtt.connect()
                self.mqtt.set_tx_callback(self.mqtt_flash)

            except Exception as e:

                print("MQTT startup error:", e)

        # Normal drift

        self.state.mode = STATE_NORMAL

        print("SYSTEM READY")

    # Tænd knap/start knap
    
    def wait_for_start(self):

        print("Waiting for GPIO23")

        self.rgb.off()

        while self.start_pin.value():

            self.rgb.set(0, 0, 1)

            time.sleep_ms(100)

            self.rgb.off()

            time.sleep_ms(900)

        print("Start signal received")

        # Vent på at knappen slippes igen

        while not self.start_pin.value():

            time.sleep_ms(50)
    
    def enter_sleep(self):

        print("Entering sleep")

        self.state.mode = STATE_SLEEP

        for _ in range(3):
            self.rgb.set(0, 0, 1)
            self.buzzer.beep(100)

            time.sleep(0.2)
            self.buzzer.update() # The loop is not running here, so the beep is turned off here

            self.rgb.off()

            time.sleep(0.2)

        self.mqtt.disconnect()
        self.state.wifi_ready = False
        self.state.gnss_ready = False

        raise SystemExit("Sleep requested")


    def supervise(self):

        # Hold WiFi i live

        if not self.state.wifi_ready:
            self.wifi.update()

        # LP mode hvis WiFi mangler

        if self.state.wifi_ready:
            self.lp_timeout = None
            if self.state.mode == STATE_LOW_POWER:
                print("Leaving LOW POWER")
                self.state.mode = STATE_NORMAL

        else:
            if self.lp_timeout is None:
                self.lp_timeout = time.time()

            elif (time.time() - self.lp_timeout) > 300:

                if self.state.mode != STATE_LOW_POWER:
                    print("Entering LOW POWER")
                    self.state.mode = STATE_LOW_POWER


    # Jamming detection

    def jamming(self):
        """Called from loop. Once a second gnss.update_jamming gives new data
        to jamming_det, and state.jamming and state.jam_level (light + buzzer) are updated from the result.
        When the result changes, jam_changed is set, so loop sends the next GPS
        payload at once (not after 60 s) with the new jam status.
        No separate jamming message is sent, because the server expects every
        message on gps/data to have lat/lon (it crashes and sends no ACK otherwise)."""

        if self.gnss.update_jamming():

            status = self.gnss.jam_status()
            result = status["result"]

            dead_zone = result is not None and result.startswith("DEAD ZONE") # Bad connection, not jamming

            self.state.jamming = result is not None and result != "OK" and not dead_zone

            # Light level: red when both AGC and C/N0 see it, or C/N0 says JAMMING,
            # yellow when only AGC sees it, or C/N0 says WARN / BAD WARNING
            # A dead zone gives no jamming light or beep

            if result is None or result == "OK" or dead_zone:
                level = 0

            elif result.startswith("JAMMING") or status["cndr"] == "JAMMING":
                level = 2

            else:
                level = 1

            # When it gets worse: short beep for yellow, 10 s beep for red (muted by a short button press)

            if level > self.state.jam_level:
                self.buzzer.beep(100 if level == 1 else 10000)

            self.state.jam_level = level

            if result != self.state.jam_status:

                self.state.jam_status = result
                print("[JAM STATUS]", result)

                if result is not None: # None until the first calibration is done

                    self.jam_changed = True # Sent with the next GPS payload in loop

    # hovedloop, der kaldes hvert 100ms. Her opdateres alle komponenter, og der sendes data til MQTT broker.

    def loop(self):

        self.wdt.feed()
        self.mqtt.update()
        self.battery.update()

        # GNSS

        payload = self.gnss.update()

        # Nothing is sent while the jamming detection is calibrating (the first ~50 s),
        # so the server only gets payloads with a real jam status

        if payload is not None and self.state.gnss_ready and self.state.jam_status is not None:

            now = time.time()

            # mqtt.publish drops messages while it waits for an ACK, so a jam change waits until it can be sent

            jam_now = self.jam_changed and not self.mqtt.waiting_ack

            if now - self.last_gps_publish >= 60 or jam_now:

                # print("[MQTT TX]", payload["lat"], payload["lon"])

                # The jam status is added to the GPS payload, so the server
                # gets it together with lat/lon

                jam = self.gnss.jam_status()

                payload["jamming"] = self.state.jamming # True = AGC or C/N0 sees jamming
                payload["jam_status"] = self.state.jam_status # OK, POSSIBLE JAMMING or JAMMING
                payload["agc"] = jam["agc"] # The active AGC checks (empty = no gain drop)
                payload["cndr"] = jam["cndr"] # The C/N0 status from CNDR_det

                # Only cleared when publish worked, otherwise the jam change is tried again with the next payload

                if self.mqtt.publish(payload):
                    self.jam_changed = False

                self.last_gps_publish = now

        # Jamming

        self.jamming()

        self.button.update()
        self.buzzer.update()
        self.supervise()
        self.rgb.update()
        gc.collect()
    
    # Hovedfunktion for at køre enheden.
    
    def run(self):

        while True:

            if NEED_START_PIN:
                self.wait_for_start()

            self.boot()

            print("READY")

            try:

                while True:
                    self.loop()

                    time.sleep_ms(100)

            except SystemExit:

                print("Device sleeping")
                
                self.rgb.off()

                continue

            except Exception as e:
                sys.print_exception(e)

                while True:
                    time.sleep(1)

# START

device = SecurityDevice()

device.run()