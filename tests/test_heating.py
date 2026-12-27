"""Tests without Home Assistant: a simulated Pyscript environment."""
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

SCRIPT = Path(__file__).resolve().parents[1] / "pyscript" / "heating.py"


class House:
    """Just enough of Pyscript to run heating.py."""

    def __init__(self, script=SCRIPT, function="heating"):
        self.states, self.target, self.calls = {}, 23, []
        self.room_targets = {}
        self.changed = datetime.now(timezone.utc)
        decorator = lambda *a: (lambda f: f)
        quiet = lambda *a, **k: None
        self.env = {
            "state": SimpleNamespace(get=self.get, getattr=self.attributes),
            "switch": SimpleNamespace(turn_on=lambda entity_id: self.set(entity_id, "on"),
                                      turn_off=lambda entity_id: self.set(entity_id, "off")),
            "climate": SimpleNamespace(turn_on=lambda entity_id: self.set(entity_id, "heat"),
                                       turn_off=lambda entity_id: self.set(entity_id, "off"),
                                       set_temperature=self.set_temperature),
            "task": SimpleNamespace(unique=quiet, sleep=quiet),
            "log": SimpleNamespace(info=quiet, warning=quiet),
            "state_trigger": decorator, "time_trigger": decorator,
        }
        exec(compile(Path(script).read_text(encoding="utf-8"), str(script), "exec"), self.env)
        self.run = self.env[function]

    def get(self, name):
        if name.endswith(".last_changed"):
            return self.changed
        if name not in self.states:
            raise NameError(name)       # what Pyscript does for a missing entity
        return self.states[name]

    def attributes(self, entity):
        return {"temperature": self.room_targets.get(entity, self.target)} if entity in self.states else None

    def set(self, entity, value):
        self.states[entity] = value
        self.calls.append((entity, value))

    def set_temperature(self, entity_id, temperature):
        self.target = temperature
        self.calls.append((entity_id, temperature))


class HeatingTest(unittest.TestCase):
    def setUp(self):
        self.h = House()
        self.boiler = self.h.env["THERMOSTAT"]
        self.living, self.bedroom = self.h.env["ROOMS"]
        self.h.states = {self.boiler: "off", self.living["sensor"]: "23.8", self.bedroom["sensor"]: "23.8"}
        for relay in self.living["relays"] + self.bedroom["relays"]:
            self.h.states[relay] = "off"
        for room in (self.living, self.bedroom):
            self.h.states[room["thermostat"]] = "heat"
            self.h.room_targets[room["thermostat"]] = 24.0

    def relays(self, room):
        return [self.h.states[r] for r in room["relays"]]

    def test_cold_room_heats_only_itself_and_starts_boiler(self):
        self.h.states[self.living["sensor"]] = "23.7"
        self.h.run()
        self.assertEqual(self.relays(self.living), ["on", "on"])
        self.assertEqual(self.relays(self.bedroom), ["off", "off"])
        self.assertEqual((self.h.states[self.boiler], self.h.target), ("heat", 30))

    def test_between_limits_nothing_changes(self):
        self.h.run()
        self.assertEqual(self.h.calls, [])
        self.test_cold_room_heats_only_itself_and_starts_boiler()
        self.h.states[self.living["sensor"]] = "23.99"
        self.h.calls.clear()
        self.h.run()
        self.assertEqual(self.h.calls, [])

    def test_boiler_stops_only_when_all_rooms_are_warm(self):
        for room in (self.living, self.bedroom):
            self.h.states[room["sensor"]] = "23.0"
        self.h.run()
        self.h.states[self.living["sensor"]] = "24.0"
        self.h.run()
        self.assertEqual(self.relays(self.living), ["off", "off"])
        self.assertEqual(self.h.states[self.boiler], "heat")
        self.h.states[self.bedroom["sensor"]] = "24.0"
        self.h.run()
        self.assertEqual(self.h.states[self.boiler], "off")

    def test_each_room_follows_its_own_target(self):
        self.h.room_targets = {self.living["thermostat"]: 22.0, self.bedroom["thermostat"]: 20.5}
        # room temperature, expected relays: starts at target - 0.3, stops at target
        for room, other, steps in (
                (self.living, self.bedroom, [("21.71", "off"), ("21.7", "on"), ("21.99", "on"), ("22.0", "off"), ("21.8", "off")]),
                (self.bedroom, self.living, [("20.21", "off"), ("20.2", "on"), ("20.49", "on"), ("20.5", "off"), ("20.3", "off")])):
            for temperature, expected in steps:
                self.h.states[room["sensor"]] = temperature
                self.h.run()
                self.assertEqual(self.relays(room), [expected] * 2, temperature)
                self.assertEqual(self.relays(other), ["off", "off"])

    def test_raising_the_target_starts_heating(self):
        self.h.run()
        self.assertEqual(self.relays(self.living), ["off", "off"])
        self.h.room_targets[self.living["thermostat"]] = 24.5
        self.h.run()
        self.assertEqual(self.relays(self.living), ["on", "on"])
        self.assertEqual(self.relays(self.bedroom), ["off", "off"])

    def test_room_turned_off_never_heats(self):
        self.test_cold_room_heats_only_itself_and_starts_boiler()
        self.h.states[self.living["thermostat"]] = "off"
        self.h.states[self.living["sensor"]] = "15"
        self.h.run()
        self.assertEqual(self.relays(self.living), ["off", "off"])
        self.assertEqual(self.h.states[self.boiler], "off")

    def test_missing_room_thermostat_uses_default_target(self):
        del self.h.states[self.living["thermostat"]]
        for temperature, expected in (("23.7", "on"), ("24.0", "off")):
            self.h.states[self.living["sensor"]] = temperature
            self.h.run()
            self.assertEqual(self.relays(self.living), [expected] * 2)

    def test_lost_sensor_stops_heating_after_timeout(self):
        self.test_cold_room_heats_only_itself_and_starts_boiler()
        self.h.states[self.living["sensor"]] = "unavailable"
        self.h.run()
        self.assertEqual(self.relays(self.living), ["on", "on"])
        self.h.changed -= timedelta(seconds=121)
        self.h.run()
        self.assertEqual(self.relays(self.living), ["off", "off"])
        self.assertEqual(self.h.states[self.boiler], "off")

    def test_sonoff_offline_does_not_run_boiler(self):
        for room in (self.living, self.bedroom):
            self.h.states[room["sensor"]] = "20"
            for relay in room["relays"]:
                self.h.states[relay] = "unavailable"
        self.h.states[self.boiler] = "heat"
        self.h.run()
        self.assertEqual(self.h.states[self.boiler], "off")

    def test_thermostat_offline_is_left_alone(self):
        self.h.states[self.boiler] = "unavailable"
        self.h.states[self.living["sensor"]] = "20"
        self.h.run()
        self.assertEqual(self.relays(self.living), ["on", "on"])
        self.assertEqual(self.h.states[self.boiler], "unavailable")


if __name__ == "__main__":
    unittest.main()
