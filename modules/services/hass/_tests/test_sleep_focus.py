"""Exercise exported Focus policy in isolated HA, without physical integrations."""

import asyncio
import copy
import json
import sys
import tempfile
import unittest
from datetime import datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

from homeassistant import bootstrap, loader
from homeassistant.config_entries import ConfigEntries
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util


with open(sys.argv.pop(1)) as config_file:
    CONFIG = json.load(config_file)

PHONES = ("edmunds_iphone", "monicas_iphone")
PEOPLE = ("person.edmund_miller", "person.moni")
CENTRAL = ZoneInfo("America/Chicago")


class SleepFocusTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.now = self.enterContext(patch.object(dt_util, "now"))
        self.utcnow = self.enterContext(patch.object(dt_util, "utcnow"))
        self.timestamp = self.enterContext(patch("homeassistant.core.time.time"))
        self.clock("2026-11-29T22:00:00")
        self.calls = []
        await self.start_hass()

    def clock(self, when):
        local = datetime.fromisoformat(when).replace(tzinfo=CENTRAL)
        self.now.return_value = local
        self.utcnow.return_value = local.astimezone(dt_util.UTC)
        self.timestamp.return_value = local.timestamp()

    async def start_hass(self):
        self.hass = HomeAssistant(self.directory.name)
        self.hass.config.skip_pip = True
        loader.async_setup(self.hass)
        config = copy.deepcopy(CONFIG)
        shared = next(a for a in config["automation"] if a["id"] == "sleep_focus_shared_routines")
        self.assertEqual(shared["action"][1], {"delay": {"minutes": 2}})
        shared["action"][1] = {"delay": {"milliseconds": 100}}
        self.hass.config_entries = ConfigEntries(self.hass, config)
        await bootstrap.async_load_base_functionality(self.hass)
        await self.hass.config.async_set_time_zone("America/Chicago")
        for entity in PEOPLE:
            self.hass.states.async_set(entity, "home")
        for domain in ("input_boolean", "input_select", "input_text", "template", "automation"):
            self.assertTrue(await async_setup_component(self.hass, domain, config))

        async def record(call):
            entity = call.data["entity_id"]
            self.calls.extend(entity if isinstance(entity, list) else [entity])
            if "script.sleep" in self.calls[-1:]:
                self.hass.states.async_set("input_boolean.goodnight", "on")
                self.hass.states.async_set("input_boolean.sleep_done", "on")
            elif "script.good_morning" in self.calls[-1:]:
                self.hass.states.async_set("input_boolean.goodnight", "off")
                self.hass.states.async_set("input_boolean.sleep_done", "off")

        self.hass.services.async_register("script", "turn_on", record)
        await self.hass.async_start()
        await self.hass.async_block_till_done()

    async def asyncTearDown(self):
        await self.hass.async_stop()

    async def focus(self, person, value):
        self.hass.states.async_set(f"sensor.{PHONES[person]}_focus_name", value)
        # Drain state processing without waiting for the pending debounce action.
        await asyncio.sleep(0.01)

    async def settle(self):
        await asyncio.sleep(0.15)
        await self.hass.async_block_till_done()

    async def enter_sleep(self):
        for person in range(2):
            await self.focus(person, "")
            await self.focus(person, "Sleep")

    async def test_waits_for_both_sleep_and_both_wake_once_per_night(self):
        await self.focus(0, "Work")
        await self.focus(0, "Sleep")
        await self.settle()
        self.assertEqual(self.calls, [])
        await self.focus(1, "")
        await self.focus(1, "Sleep")
        self.assertEqual(self.calls, [])
        await self.settle()
        self.assertEqual(self.calls, ["script.sleep"])
        # Alarm edits can reset phase flags, but must not repeat shutdown.
        self.clock("2026-11-29T22:05:00")
        self.hass.states.async_set("input_boolean.sleep_done", "off")
        await self.enter_sleep()
        await self.settle()
        self.assertEqual(self.calls, ["script.sleep"])
        self.clock("2026-11-30T07:15:00")
        await self.focus(0, "Work")
        await self.settle()
        self.assertEqual(self.calls, ["script.sleep"])
        await self.focus(1, "")
        await self.settle()
        self.assertEqual(self.calls, ["script.sleep", "script.good_morning"])
        # A second Sleep/off cycle must not repeat morning, even if night mode
        # is manually re-enabled. Preserve non-Sleep switches after waking.
        await self.enter_sleep()
        await self.focus(0, "Work")
        await self.focus(0, "")
        await self.focus(1, "")
        self.hass.states.async_set("input_boolean.goodnight", "on")
        await self.settle()
        self.assertEqual(self.calls, ["script.sleep", "script.good_morning"])

    async def test_flapping_and_presence_change_cancel_pending_shutdown(self):
        await self.enter_sleep()
        await self.focus(1, "")
        await self.settle()
        self.assertEqual(self.calls, [])
        await self.focus(1, "Sleep")
        self.hass.states.async_set(PEOPLE[0], "not_home")
        await self.hass.async_block_till_done()
        await self.settle()
        self.assertEqual(self.calls, [])

    async def test_away_phone_does_not_block_but_unknown_presence_does(self):
        self.hass.states.async_set(PEOPLE[1], "unknown")
        await self.focus(0, "")
        await self.focus(0, "Sleep")
        await self.settle()
        self.assertEqual(self.calls, [])
        self.hass.states.async_set(PEOPLE[1], "not_home")
        await self.settle()
        self.assertEqual(self.calls, [])  # Presence alone never initiates it.
        await self.focus(0, "")
        await self.focus(0, "Sleep")
        await self.settle()
        self.assertEqual(self.calls, ["script.sleep"])

    async def test_work_missing_unavailable_and_nobody_home_do_not_shut_down(self):
        await self.focus(0, "")
        await self.focus(0, "Work")
        await self.focus(1, "")
        await self.focus(1, "Work")
        await self.settle()
        self.assertEqual(self.calls, [])
        await self.focus(0, "Sleep")
        await self.focus(1, "unavailable")
        await self.settle()
        self.assertEqual(self.calls, [])
        self.hass.states.async_remove(f"sensor.{PHONES[1]}_focus_name")
        await self.settle()
        self.assertEqual(self.calls, [])
        for person in PEOPLE:
            self.hass.states.async_set(person, "not_home")
        await self.enter_sleep()
        await self.settle()
        self.assertEqual(self.calls, [])

    async def test_stale_phone_blocks_and_refresh_does_not_catch_up(self):
        await self.focus(0, "")
        await self.focus(0, "Sleep")
        self.clock("2026-11-29T22:16:00")
        await self.focus(1, "")
        await self.focus(1, "Sleep")
        await self.settle()
        self.assertEqual(self.calls, [])
        # A generic Companion heartbeat refreshes readiness, but cannot start
        # the shared routine without a new named Sleep transition.
        self.hass.states.async_set(f"sensor.{PHONES[0]}_last_update_trigger", "Periodic")
        await self.settle()
        self.assertEqual(self.calls, [])
        await self.focus(1, "")
        await self.focus(1, "Sleep")
        await self.settle()
        self.assertEqual(self.calls, ["script.sleep"])

    async def test_startup_reports_and_reconnects_are_not_verified_sleep(self):
        await self.focus(0, "Sleep")
        await self.focus(1, "Sleep")
        await self.settle()
        self.assertEqual(self.calls, [])
        self.clock("2026-11-30T07:30:00")
        self.hass.states.async_set("input_boolean.goodnight", "on")
        await self.focus(0, "")
        await self.focus(1, "")
        await self.settle()
        self.assertEqual(self.calls, [])
        await self.focus(0, "unavailable")
        await self.focus(0, "Sleep")
        await self.focus(0, "")
        await self.settle()
        self.assertEqual(self.calls, [])
        self.hass.states.async_set("input_boolean.monica_awake", "off")
        await self.focus(1, "Sleep")
        await self.focus(1, "unavailable")
        await self.settle()
        self.assertEqual(self.hass.states.get("input_boolean.monica_awake").state, "off")

    async def test_restart_clears_session_evidence(self):
        await self.enter_sleep()
        await self.settle()
        self.calls.clear()
        await self.hass.async_stop()
        self.clock("2026-11-30T07:30:00")
        await self.start_hass()
        for person in range(2):
            await self.focus(person, "Sleep")
            await self.focus(person, "")
        await self.settle()
        self.assertEqual(self.calls, [])
        for person in ("edmund", "monica"):
            self.assertEqual(self.hass.states.get(f"input_select.{person}_sleep_focus_phase").state, "unverified")

    async def test_daytime_sleep_and_early_exit_do_not_run_routines(self):
        self.clock("2026-11-29T15:00:00")
        await self.enter_sleep()
        await self.settle()
        self.assertEqual(self.calls, [])
        self.clock("2026-11-30T05:59:00")
        self.hass.states.async_set("input_boolean.goodnight", "on")
        await self.focus(0, "")
        await self.focus(1, "")
        await self.settle()
        self.assertEqual(self.calls, [])

    async def test_alarm_scheduler_cannot_bypass_shared_readiness(self):
        await self.focus(0, "")
        await self.focus(0, "Sleep")
        await self.focus(1, "Work")
        alarm = "2026-11-30T07:45:00-06:00"
        self.hass.states.async_set("sensor.edmund_s_eight_sleep_side_next_alarm", alarm)
        await self.hass.services.async_call(
            "input_text", "set_value",
            {"entity_id": "input_text.sleep_schedule_key", "value": alarm},
            blocking=True,
        )
        for night, prep, settled in (("off", "off", "off"), ("on", "on", "off"), ("on", "on", "on")):
            with self.subTest(night=night, prep=prep, settled=settled):
                for helper, state in zip(("goodnight", "get_ready_for_bed_done", "goodnight_done"), (night, prep, settled)):
                    self.hass.states.async_set(f"input_boolean.{helper}", state)
                self.hass.bus.async_fire("sleep_homeostasis_test_tick", {"now": "2026-11-29T23:55:00-06:00"})
                await self.hass.async_block_till_done()
                await self.settle()
                self.assertEqual(self.calls, [])


if __name__ == "__main__":
    unittest.main()
