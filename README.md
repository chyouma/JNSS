JNSS is a public release of [ESP32_GNSS](https://github.com/chyouma/ESP32_GNSS),
originally created by [chyouma](https://github.com/chyouma), [Terasi](https://github.com/Terasine), [hipporippo](https://github.com/Hipporippo) and
[Cupez94](https://github.com/Cupez94). Their work is licensed under the
[MIT License](LICENSE).

# JNSS

GNSS jamming and spoofing detection on an ESP32. The ESP32 reads GPS data
and monitors signal quality (AGC and carrier-to-noise values), flags
suspected jamming, and sends the results over MQTT to a Raspberry Pi. The Pi
stores them in a PostgreSQL database, and a web dashboard shows the tracks
and detected jamming zones on a map.

## Structure
- Root `.py` files: ESP32 code (GNSS parsing, detection, Wi-Fi, MQTT, storage)
- `rpi_kode/`: Raspberry Pi side (MQTT bridge and database)
- `website/`: web dashboard (NiceGUI)
- `test_files/`: test and debugging scripts
