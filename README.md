# Zone heating with a Sonoff 4CH R3 and Zigbee sensors

Room-by-room heating in Home Assistant, with no cloud for the relays or sensors. A Sonoff 4CH R3 running ESPHome switches the heating for each room, Zigbee sensors measure the temperature, and a short Pyscript program decides when to heat and when to start the boiler. The actuators are from Engo M30. 

<p>
  <img src="images/manifold.jpg" height="330" alt="Underfloor heating manifold with four black actuators wired to the Sonoff 4CH R3">
  <img src="images/sonoff-installed.jpg" height="330" alt="Sonoff 4CH R3 mounted in the manifold cabinet">
</p>

Each relay opens one underfloor heating circuit through an electric actuator on the manifold.

## How it works

Each room has its own thermostat in Home Assistant, which you can adjust from your phone, plus its own sensor and relays. With a target of 24 °C:

| Room temperature | What happens |
|---|---|
| Drops to 23.7 °C (0.3 below target) | Only that room's relays turn on |
| Between 23.7 and 24 °C | Nothing changes |
| Reaches 24 °C | Only that room's relays turn off |

The boiler thermostat turns on when at least one room needs heat, and off when none does. Turning a room's thermostat off stops heating in that room only, with no frost protection.

If something fails:

- **A sensor has no reading for 2 minutes:** that room stops heating.
- **The Sonoff is offline:** its rooms are skipped and don't keep the boiler running.
- **The thermostat is offline:** it is left alone until it comes back.

## Hardware

| Part | Used here |
|---|---|
| Relays | Sonoff 4CH R3 (ESP8285, 1 MB flash) |
| Temperature sensors | 2 × SONOFF SNZB-02DR2 (Zigbee, through ZHA) |
| Actuators | 4 × E30NC-230 on the underfloor heating manifold (230 V), one per relay |
| Boiler thermostat | A Tuya thermostat, as a `climate` entity in Home Assistant |
| For flashing | Any classic ESP32 board, or a 3.3 V USB-serial adapter |

In the example, relays 1 and 2 belong to the living room, and relays 3 and 4 to the bedroom.

## What has been tested

| Part | Status |
|---|---|
| Flashing the Sonoff through an ESP32 | Done on real hardware |
| ESPHome configuration | In use at home; the published version has English names and compiles with ESPHome 2026.12.2 |
| Room thermostats and heating program | Tested in a real home with other names: raising one room's target turned on only its relays and the boiler, and lowering it turned them off. The published version makes the same decisions in simulated tests |
| Notification example | Simplified from a working automation, not tested in this form |

## ⚠️ Safety

- **The Sonoff 4CH R3 is connected to mains voltage.** Switch it off at the breaker before opening it.
- **Never connect the serial pins while it has mains power.** During flashing, power it only with 3.3 V from the adapter.
- Its outputs carry mains voltage. They are not dry contacts, so don't connect them directly to a boiler's low-voltage thermostat input.
- If Home Assistant stops while the heating is on, the boiler thermostat keeps its last setting. Keep the boiler's own safety limits active.
- The photos show one home installation, not a wiring guide. Mains voltage next to water pipes needs proper protection, so ask an electrician.

## Setup

Follow [docs/GUIDE.md](docs/GUIDE.md): flash the Sonoff, pair the sensors, then install the heating program.

## Project contents

| File | Purpose |
|---|---|
| `esphome/sonoff-4ch.yaml` | ESPHome configuration for the relays and buttons |
| `pyscript/heating.py` | Heating program for Home Assistant |
| `homeassistant/room_thermostats.yaml` | One adjustable thermostat per room |
| `homeassistant/thermostat_alert.yaml` | Optional phone notification |
| `tools/serial_bridge/` | Turns an ESP32 into a USB-serial adapter |
| `tests/` | Automated tests, no hardware needed: `python -m unittest discover -s tests` |

## License

[MIT](LICENSE) © 2026 AndreiT. This is an independent project, not affiliated with Sonoff, Tuya or Home Assistant.
