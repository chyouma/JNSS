from machine import Pin
from time import sleep_ms

# RGB LED
red = Pin(6, Pin.OUT)
green = Pin(20, Pin.OUT)
blue = Pin(19, Pin.OUT)

# Knapper (pull-up, aktive lave)
btn1 = Pin(7, Pin.IN, Pin.PULL_UP)
btn2 = Pin(21, Pin.IN, Pin.PULL_UP)

# Farver: (R, G, B)
colors = [
    (1, 0, 0),  # Rød
    (0, 1, 0),  # Grøn
    (0, 0, 1),  # Blå
    (1, 1, 0),  # Gul
    (1, 0, 1),  # Magenta
    (0, 1, 1),  # Cyan
    (1, 1, 1),  # Hvid
    (0, 0, 0),  # Slukket
]

index = 0

def set_color(c):
    red.value(c[0])
    green.value(c[1])
    blue.value(c[2])

set_color(colors[index])

while True:
    if btn1.value() == 0 or btn2.value() == 0:
        index = (index + 1) % len(colors)
        set_color(colors[index])

        # Vent på at knappen slippes
        while btn1.value() == 0 or btn2.value() == 0:
            sleep_ms(10)

        sleep_ms(50)  # debounce

    sleep_ms(10)