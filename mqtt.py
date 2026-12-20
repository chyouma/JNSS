from umqtt.simple import MQTTClient
from storage import save_data, read_data, clear_data
from wifi_secrets import MQTT_BROKER, MQTT_CLIENT_ID, MQTT_USERNAME, MQTT_PASSWORD

import ssl
import json
import time


class MQTT:

    ALIVE_TIMEOUT = 15
    RECONNECT_TIME = 10
    ACK_TIMEOUT = 30 # Seconds to wait for the server's ACK. Over TLS and mobile data 10 s was often too short,
                     # so a message that did arrive was saved to the backup and sent again later

    DATA_TOPIC = b"gps/data"
    
    def __init__(
        self,
        client_id=MQTT_CLIENT_ID,
        broker=MQTT_BROKER,
        port=8883,
        username=MQTT_USERNAME,
        password=MQTT_PASSWORD
    ):

        if not client_id or not broker or not username or not password:
            raise ValueError("MQTT client ID, broker, username, and password must be configured")

        self.waiting_ack = False
        self.pending_payload = None
        self.last_tx_time = 0
        self.last_ack = 0
        self.msg_id = 0

        self.client_id = client_id
        self.ack_topic = "gps/ack/{}".format(client_id).encode()

        self.broker = broker
        self.port = port

        self.username = username
        self.password = password

        self.online = False

        self.last_alive = 0
        self.last_activity = 0
        self.last_publish = 0
        self.last_reconnect = 0

        self.tx_callback = None

        #
        # TLS
        #

        self.ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)

        self.ctx.verify_mode = ssl.CERT_NONE

        self.client = MQTTClient(
            client_id,
            broker,
            port=port,
            user=username,
            password=password,
            keepalive=60,
            ssl=self.ctx
        )

        self.client.set_callback(
            self._callback
        )

    # CALLBACK

    def _callback(self, topic, msg):

        self.last_activity = time.time()

        if topic == self.ack_topic:

            print("ACK RECEIVED")

            self.waiting_ack = False

            self.pending_payload = None

            self.last_ack = time.time()

            self.send_stored()

    # ACK Watchdog

    def check_ack(self):

        if not self.waiting_ack:

            return

        if (time.time()- self.last_tx_time) < self.ACK_TIMEOUT:
            return

        print("ACK TIMEOUT")

        save_data(self.pending_payload)

        self.waiting_ack = False

        self.pending_payload = None

    # CONNECT

    def connect(self):

        while True:

            try:

                print("MQTT connecting...")

                self.client.connect()

                self.client.subscribe(
                    self.ack_topic)

                now = time.time()
                self.online = True
                self.last_alive = now
                self.last_activity = now

                print("MQTT connected")

                return True

            except Exception as e:

                print("MQTT connect failed:", e)

                time.sleep(5)

    # RECONNECT

    def reconnect(self):

        if self.online:
            return

        now = time.time()

        if (now - self.last_reconnect < self.RECONNECT_TIME):
            
            return

        self.last_reconnect = now

        try:

            print("MQTT reconnect...")

            self.client.connect()
            self.client.subscribe(self.ack_topic)
            self.online = True
            self.last_activity = now
            self.last_alive = now
            self.send_stored()

            print("MQTT reconnected")

        except Exception as e:

            print("Reconnect failed:", e)

            self.online = False

    # PAYLOAD

    def _prepare_payload(self, data):

        if isinstance(data, dict):

            payload = data.copy()

            payload["device"] = (
                self.client_id)

            return json.dumps(payload)

        return str(data)

    # PUBLISH

    def publish(self, data):

        if data is None:

            # print("MQTT: None payload ignored")

            return False

        # Hvis vi allerede venter på ACK

        if self.waiting_ack:

            print("Waiting for ACK")

            return False

        # print("MQTT PUBLISH CALLED")

        payload = self._prepare_payload(data)

        print("MQTT PAYLOAD:")
        print(payload)

        self.last_publish = time.time()

        self.last_activity = self.last_publish

        if self.tx_callback:

            try:
                self.tx_callback()

            except Exception as e:

                print("TX callback error:", e)

        try:

            self.client.publish(self.DATA_TOPIC, payload)

            self.online = True
            self.waiting_ack = True
            self.pending_payload = payload
            self.last_tx_time = time.time()

            return True

        except Exception as e:

            print("MQTT publish failed:", e)

            self.online = False

            save_data(payload)

            print("Saved payload to backup")

            return False

    # SEND STORED

    def send_stored(self):
        stored = read_data()

        if not stored:
            return

        # Only one stored message is sent each time. send_stored is called on every ACK, so the
        # stored messages go out one per ACK, and not all at the same time

        print("Sending stored message (%d left)" % (len(stored) - 1))

        try:

            self.client.publish(self.DATA_TOPIC, stored[0])

            clear_data() # Write the rest back, without the one that was just sent

            for payload in stored[1:]:
                save_data(payload)

        except Exception as e:

            print("Stored upload failed:", e)

    # RECEIVE

    def check(self):

        try:

            self.client.check_msg()

        except Exception:

            self.online = False

    # CALLBACKS

    def set_tx_callback(
        self,
        callback
    ):

        self.tx_callback = callback

    # STATUS

    def is_online(self):

        return self.online

    def pi_alive(self):

        return (time.time() - self.last_alive < self.ALIVE_TIMEOUT)

    def heartbeat(self):

        return self.last_activity

    # DISCONNECT

    def disconnect(self):

        try:

            self.client.disconnect()

        except:
            pass

        self.online = False

    # UPDATE

    def update(self):

        self.check()

        self.reconnect()

        self.check_ack()
