from umqtt.simple import MQTTClient
from time import sleep_ms

class Mqtt:

    def __init__(self, client_id, server, port=8883, user=None, password=None):
        if not user or not password:
            raise ValueError("MQTT username and password are required")
        self.client = MQTTClient(
            client_id,
            server,
            port=port,
            user=user,
            password=password,
            keepalive=60,
            ssl=True,
            ssl_params={"server_hostname": server}
        )

    def connect(self):
        while True:
            try:
                self.client.connect()
                print("MQTT connected")
                break
            except Exception as e:
                print("MQTT failed:", repr(e))
                sleep_ms(5000)

    

    def publish(self, topic, message):
        self.client.publish(topic, message)

    def subscribe(self, topic):
        self.client.subscribe(topic)

    def set_callback(self, callback):
        self.client.set_callback(callback)

    def check_msg(self):
        self.client.check_msg()

    def disconnect(self):
        self.client.disconnect()