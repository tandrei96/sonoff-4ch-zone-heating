# Guide

## 1. Prepare the USB adapter

You can use a USB-serial adapter set to **3.3 V**, or an ESP32 board:

1. Open `tools/serial_bridge/serial_bridge.ino` in the Arduino IDE.
2. Choose your ESP32 board and port, then upload it.

This replaces the program currently on the ESP32.

## 2. Connect the Sonoff

**Disconnect the Sonoff from mains completely.** Open the case and find the 3V3, RX, TX and GND pins next to the chip.

| Sonoff | ESP32 |
|---|---|
| TX | GPIO16 |
| RX | GPIO17 |
| GND | GND |
| 3V3 | 3V3 (**not** 5V/VIN) |

With an ordinary USB-serial adapter, connect Sonoff TX to the adapter's RX and Sonoff RX to its TX.

To enter flashing mode, **hold the CH1 button while the Sonoff gets power**, then release it. Do this again whenever you restart it for another command.

## 3. Back up the original firmware

```
python -m pip install esptool
esptool --chip esp8266 --port COM5 --baud 115200 --before no-reset --after no-reset read-flash 0x0 0x100000 backup_sonoff4ch.bin
```

Replace `COM5` with your port. Keep the backup private: it may contain your Wi-Fi password and device keys.

Don't add `--no-stub`: reading the memory doesn't work with it.

## 4. Compile and write ESPHome

1. Copy `esphome/secrets.example.yaml` to `esphome/secrets.yaml` and fill it in. Use a **2.4 GHz** network.
2. Compile:
   ```
   cd esphome
   esphome compile sonoff-4ch.yaml
   ```
3. Write the `firmware.factory.bin` file, which ESPHome saves inside `esphome/.esphome/build/sonoff-4ch/`:
   ```
   esptool --chip esp8266 --port COM5 --baud 115200 --before no-reset --after no-reset write-flash --flash-mode dout 0x0 path/to/firmware.factory.bin
   ```
4. Wait for **Hash of data verified**, then disconnect everything.

Close the case before you connect the Sonoff to mains. Home Assistant finds it under **Settings > Devices & services**. Later updates work over Wi-Fi with `esphome run sonoff-4ch.yaml`.

## 5. Pair the Zigbee sensors

In Home Assistant, open **Settings > Devices & services > Zigbee Home Automation > Add device**, then put the sensor in pairing mode. Zigbee2MQTT also works, because the program only needs a temperature entity.

## 6. Add the room thermostats

1. Add the contents of `homeassistant/room_thermostats.yaml` to `configuration.yaml`, then change the relay and sensor names. If you already have a `climate:` section, add the two blocks to it instead.
2. Restart Home Assistant.
3. Open each new thermostat, set it to **Heat** and choose a temperature. New thermostats start turned off. Later, your settings are kept after a restart.

To show each thermostat in its room on your phone:

1. Go to **Settings > Devices & services > Entities** and search for the thermostat, for example `climate.living_room_heating`.
2. Open its settings (the gear icon) and choose the room under **Area**.
3. Select **Update**. Don't change the **Entity ID**, because the heating program uses it.

Give the thermostats names that are clearly different from the Zigbee sensors, so you don't adjust the wrong one.

Keep both tolerances at 100. The heating program makes the decisions, and the thermostat only shows them.

## 7. Install the heating program

1. Install [Pyscript](https://github.com/custom-components/pyscript) and add it under **Settings > Devices & services**.
2. Copy `pyscript/heating.py` to `/config/pyscript/heating.py`.
3. Change these to match your home:

| Setting | Meaning |
|---|---|
| `THERMOSTAT` | The thermostat that starts the boiler |
| `sensor`, `relays` | Entities for each room |
| `thermostat` | The room's thermostat from step 6, which sets the desired temperature |
| `default_target` | Used only if that thermostat is missing |
| `START_BELOW` | How far below the target heating starts (0.3 °C) |
| `BOILER_ON_TEMP` | Sent to the boiler thermostat when heat is needed. Must be higher than the temperature it measures |
| `SENSOR_TIMEOUT` | Seconds without a reading before the room stops heating |

You can find the exact entity names in **Developer tools > States**. To add a room, copy a block in `ROOMS` and one in the `climate:` section.

Run only one heating automation at a time, otherwise they will switch the relays against each other.

## Troubleshooting

| Problem | What to try |
|---|---|
| `No serial data received` | The Sonoff is not in flashing mode, or RX and TX are swapped. Hold CH1 while connecting power |
| `Serial noise` or `Invalid head of packet` | The Sonoff started normally instead of in flashing mode. Power it again with CH1 held |
| `ROM does not support read_flash_slow` | Remove `--no-stub` |
| ESPHome Web shows `Failed to initialize` | It can't reset the Sonoff through the bridge. Use the commands above |
| A room doesn't heat | Check that its thermostat is set to **Heat**, not off. Then check in **Developer tools > States** that its relays and sensor are not `unavailable` |
| A thermostat doesn't appear in its room | Set its **Area**, as described in step 6 |
| `device did not respond` when changing a comfort value | That setting belongs to the Zigbee sensor, which sleeps to save battery. The heating program doesn't use it. Set the temperature on the room thermostat instead |
| You want to see each decision | Set `custom_components.pyscript: info` under `logger: logs:` in `configuration.yaml` |
