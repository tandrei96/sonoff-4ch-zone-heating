# Room-by-room heating for Home Assistant, using the Pyscript integration.
# Copy this file to /config/pyscript/heating.py and change the settings below.
#
# 1. Each room has its own thermostat in Home Assistant, adjustable from your
#    phone (see homeassistant/room_thermostats.yaml). With a target of 24 C, only that
#    room's relays turn on when it drops 0.3 C below the target (23.7 C), and
#    they turn off when it reaches the target (24 C). In between, the relays
#    stay as they are (hysteresis), so they don't click constantly.
# 2. If at least one room needs heat, turn on the boiler thermostat.
#    If no room needs heat, turn it off.
#
# state, log, task, switch, climate, state_trigger and time_trigger are
# provided by Pyscript and don't need to be imported.

from datetime import datetime, timezone

# ---------------------------------------------------------------- settings

THERMOSTAT = "climate.boiler_thermostat"   # the thermostat that starts the boiler
BOILER_ON_TEMP = 30        # set when heat is needed; higher than any room will reach
BOILER_OFF_TEMP = 23       # set just before turning the thermostat off

START_BELOW = 0.3          # how far below the target a room drops before heating starts
SENSOR_TIMEOUT = 120       # seconds without a reading before the room is switched off

# To add a room, add another block. The first relay shows whether the room is heating.
ROOMS = [
    {
        "name": "Living room",
        "sensor": "sensor.living_room_temperature",
        "relays": ["switch.sonoff_4ch_relay_1",
                   "switch.sonoff_4ch_relay_2"],
        "thermostat": "climate.living_room_heating",   # sets the target temperature
        "default_target": 24.0,    # used only if the room thermostat is missing
    },
    {
        "name": "Bedroom",
        "sensor": "sensor.bedroom_temperature",
        "relays": ["switch.sonoff_4ch_relay_3",
                   "switch.sonoff_4ch_relay_4"],
        "thermostat": "climate.bedroom_heating",
        "default_target": 24.0,
    },
]


# ------------------------------------------------------------------- logic

def heating():
    # Several triggers can fire at almost the same time. Only one copy runs;
    # the check every 5 minutes catches anything missed because of this.
    task.unique("heating", kill_me=True)

    any_room_needs_heat = False

    for room in ROOMS:
        # Skip the room if its relays don't respond (Sonoff offline).
        relays_ok = True
        for relay in room["relays"]:
            relay_state = state.get(relay)
            if relay_state != "on" and relay_state != "off":
                log.warning(f"{room['name']}: relay {relay} is '{relay_state}', cannot control the room")
                relays_ok = False
                break
        if not relays_ok:
            continue

        # Sensors return text such as "23.4" or "unavailable".
        try:
            temperature = float(state.get(room["sensor"]))
        except (ValueError, TypeError):
            temperature = None

        # Target temperature from the room thermostat. Pyscript raises NameError
        # if the entity doesn't exist.
        room_target = room["default_target"]
        room_off = False
        try:
            room_off = state.get(room["thermostat"]) == "off"
            room_attributes = state.getattr(room["thermostat"])
            if room_attributes is not None and room_attributes.get("temperature") is not None:
                room_target = float(room_attributes.get("temperature"))
        except NameError:
            log.warning(f"{room['name']}: {room['thermostat']} is missing, using {room_target} C")

        # Keep the current state unless a limit is crossed.
        needs_heat = state.get(room["relays"][0]) == "on"

        if room_off:
            needs_heat = False
        elif temperature is None:
            # Ignore short dropouts; stop heating only after SENSOR_TIMEOUT.
            last_changed = state.get(room["sensor"] + ".last_changed")
            seconds_without_value = (datetime.now(timezone.utc) - last_changed).total_seconds()
            if seconds_without_value >= SENSOR_TIMEOUT:
                needs_heat = False
        elif temperature <= round(room_target - START_BELOW, 2):
            needs_heat = True
        elif temperature >= room_target:
            needs_heat = False

        # Send commands only to relays that are not already in the right state.
        changed = False
        for relay in room["relays"]:
            relay_on = state.get(relay) == "on"
            if needs_heat and not relay_on:
                switch.turn_on(entity_id=relay)
                changed = True
            elif not needs_heat and relay_on:
                switch.turn_off(entity_id=relay)
                changed = True

        if changed:
            if needs_heat:
                action = "on"
            else:
                action = "off"
            if temperature is None:
                log.warning(f"{room['name']}: the sensor has no value, relays {action}")
            else:
                log.info(f"{room['name']}: {temperature} C, relays {action}")

        if needs_heat:
            any_room_needs_heat = True

    # The boiler thermostat
    thermostat_mode = state.get(THERMOSTAT)
    if thermostat_mode == "unavailable" or thermostat_mode == "unknown":
        log.warning(f"The thermostat is '{thermostat_mode}', leaving it unchanged")
        return

    attributes = state.getattr(THERMOSTAT)
    if attributes is None:
        thermostat_target = None
    else:
        thermostat_target = attributes.get("temperature")

    if any_room_needs_heat:
        if (thermostat_mode == "off"
                or thermostat_target is None
                or thermostat_target < BOILER_ON_TEMP - 0.5):
            log.info(f"At least one room needs heat, thermostat to {BOILER_ON_TEMP} C")
            climate.turn_on(entity_id=THERMOSTAT)
            task.sleep(2)          # give the thermostat time to turn on
            climate.set_temperature(entity_id=THERMOSTAT, temperature=BOILER_ON_TEMP)
    else:
        if thermostat_mode != "off":
            log.info(f"No room needs heat, thermostat to {BOILER_OFF_TEMP} C and off")
            climate.set_temperature(entity_id=THERMOSTAT, temperature=BOILER_OFF_TEMP)
            task.sleep(2)
            climate.turn_off(entity_id=THERMOSTAT)


# ---------------------------------------------------------------- triggers

WATCHED = [
    THERMOSTAT,                    # thermostat turned on or off
    THERMOSTAT + ".temperature",   # its target temperature changed
]
for room in ROOMS:
    WATCHED.append(room["sensor"])
    WATCHED.append(room["thermostat"])                    # turned on or off
    WATCHED.append(room["thermostat"] + ".temperature")   # target changed


@state_trigger(WATCHED)
def on_change(**kwargs):
    heating()


# At startup, after a Pyscript reload and every 5 minutes as a safety net.
@time_trigger("startup", "period(now, 5min)")
def periodic_check(**kwargs):
    heating()
