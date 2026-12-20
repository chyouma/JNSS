import network, time

wifi = network.WLAN(network.STA_IF)
wifi.active(True)
wifi.connect("Lars tyndskidsmark ", "")

timeout = 15
while not wifi.isconnected() and timeout > 0:
    time.sleep(1)
    timeout -= 1

if wifi.isconnected():
    print("WiFi connected")
    print(wifi.ifconfig())
else:
    print("WiFi failed, status:", wifi.status())
    