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
        self.entity_timestamp = self.enterContext(patch("homeassistant.helpers.entity.timer"))
        self.clock("2026-11-29T22:00:00")
        self.calls = []
        await self.start_hass()
        self.hass.states.async_set("input_text.bedtime_target", "2026-11-29T21:45:00-06:00")

    def clock(self, when):
        local = datetime.fromisoformat(when).replace(tzinfo=CENTRAL)
        self.now.return_value = local
        self.utcnow.return_value = local.astimezone(dt_util.UTC)
        self.timestamp.return_value = local.timestamp()
        self.entity_timestamp.return_value = local.timestamp()

    async def start_hass(self):
        self.hass = HomeAssistant(self.directory.name)
        self.hass.config.skip_pip = True
        loader.async_setup(self.hass)
        config = copy.deepcopy(CONFIG)
        scheduler = next(a for a in config["automation"] if a["id"] == "circadian_sleep_homeostasis")
        scheduler["trigger"] = [t for t in scheduler["trigger"] if t["id"] == "test_tick"]
        reminders = next(a for a in config["automation"] if a["id"] == "personal_bedtime_reminders")
        reminders["trigger"] = [{"platform": "event", "event_type": "test_reminder_minute"}]
        shared = next(a for a in config["automation"] if a["id"] == "sleep_focus_shared_routines")
        for trigger in shared["trigger"]:
            if trigger["platform"] == "time_pattern":
                self.assertEqual(trigger.pop("minutes"), "/1")
                trigger.update(platform="event", event_type="test_shutdown_minute")
        delay = shared["action"][1]["then"][0]["delay"]
        self.assertEqual(delay.pop("minutes"), 2)
        delay["milliseconds"] = 100
        morning = next(a for a in config["automation"] if a["id"] == "sleep_focus_shared_morning")
        self.assertEqual(morning["action"][1], {"delay": {"seconds": 30}})
        morning["action"][1] = {"delay": {"milliseconds": 100}}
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

        self.alerts = []

        async def notify(call):
            if call.data["data"].get("push"):
                self.alerts.append((call.service, call.data["title"]))

        for phone in PHONES:
            self.hass.services.async_register("notify", f"mobile_app_{phone}", notify)
        self.hass.services.async_register("script", "turn_on", record)
        await self.hass.async_start()
        await self.hass.async_block_till_done()

    async def asyncTearDown(self):
        await self.hass.async_stop()

    async def focus(self, person, value):
        self.hass.states.async_set(
            f"sensor.{PHONES[person]}_focus_name", value, {"Is focused": bool(value)}
        )
        # Drain state processing without waiting for the pending debounce action.
        await asyncio.sleep(0.01)

    async def activity(self, person, value):
        self.hass.states.async_set(f"sensor.{PHONES[person]}_activity", value)
        await asyncio.sleep(0.01)

    async def walk(self, person):
        await self.activity(person, "Stationary")
        await self.activity(person, "Walking")

    async def settle(self):
        await asyncio.sleep(0.15)
        await self.hass.async_block_till_done()

    async def enter_sleep(self):
        for person in range(2):
            await self.focus(person, "")
            await self.focus(person, "Sleep")

    async def tick(self, time):
        self.clock(f"2026-11-29T{time}")
        self.hass.bus.async_fire("test_shutdown_minute")
        await self.settle()

    async def test_wind_down_focus_waits_for_target_plus_fifteen(self):
        self.clock("2026-11-29T21:15:00")
        self.hass.states.async_set("input_text.bedtime_target", "2026-11-29T22:00:00-06:00")
        await self.enter_sleep()
        await self.settle()
        self.assertEqual(self.calls, [])
        for time in ("21:35", "21:50", "22:00"):
            self.clock(f"2026-11-29T{time}:00")
            self.hass.bus.async_fire("test_reminder_minute")
            await self.settle()
        self.assertEqual(self.alerts[:2], [
            ("mobile_app_monicas_iphone", "Get ready for bed"),
            ("mobile_app_edmunds_iphone", "Get ready for bed"),
        ])
        self.assertCountEqual(self.alerts[2:], [
            ("mobile_app_monicas_iphone", "Time to get in bed"),
            ("mobile_app_edmunds_iphone", "Time to get in bed"),
        ])
        self.clock("2026-11-29T22:10:00")
        for phone in PHONES:
            self.hass.states.async_set(f"sensor.{phone}_last_update_trigger", "Periodic")
        await self.tick("22:14:00")
        self.assertEqual(self.calls, [])
        await self.tick("22:15:00")
        self.assertEqual(self.calls, ["script.sleep"])
        self.hass.states.async_set("input_boolean.sleep_done", "off")
        await self.tick("22:16:00")
        self.assertEqual(self.calls, ["script.sleep"])

    async def test_both_in_bed_without_named_focus(self):
        self.hass.states.async_set("input_text.bedtime_target", "2026-11-29T22:00:00-06:00")
        for person in range(2):
            await self.focus(person, "")
        self.clock("2026-11-29T22:21:00")
        self.hass.states.async_set("binary_sensor.edmund_s_eight_sleep_side_bed_presence", "on")
        await self.tick("22:24:00")
        self.assertEqual(self.calls, [])
        side = "binary_sensor.monica_s_eight_sleep_side_bed_presence"
        self.hass.states.async_set(side, "on")
        await self.tick("22:25:00")
        self.hass.states.async_set(side, "unavailable")
        await self.tick("22:26:00")
        self.hass.states.async_set(side, "on")
        await self.tick("22:27:00")
        self.assertEqual(self.calls, [])
        await self.tick("22:28:00")
        self.assertEqual(self.calls, ["script.sleep"])
        self.hass.states.async_set("input_boolean.sleep_done", "off")
        await self.tick("22:29:00")
        self.assertEqual(self.calls, ["script.sleep"])

    async def test_bed_occupancy_respects_schedule_and_home_presence(self):
        self.hass.states.async_set("input_text.bedtime_target", "2026-11-29T22:00:00-06:00")
        for name in ("edmund", "monica"):
            self.hass.states.async_set(f"binary_sensor.{name}_s_eight_sleep_side_bed_presence", "on")
        await self.tick("22:14:00")
        self.hass.states.async_set(PEOPLE[0], "Parking Lot")
        await self.tick("22:15:00")
        self.assertEqual(self.calls, [])
        self.hass.states.async_set("sensor.edmunds_iphone_ssid", "Aviato")
        await self.settle()
        await self.tick("22:16:00")
        self.assertEqual(self.calls, ["script.sleep"])

    async def test_dec16_parking_lot_on_home_wifi(self):
        self.clock("2026-12-16T18:23:43")
        self.hass.states.async_set(PEOPLE[0], "Parking Lot")
        self.clock("2026-12-16T18:24:14")
        self.hass.states.async_set("sensor.edmunds_iphone_ssid", "Aviato")
        self.hass.states.async_set("input_text.bedtime_target", "2026-12-16T22:00:00-06:00")
        for time in ("21:35", "21:50", "22:00"):
            self.clock(f"2026-12-16T{time}:00")
            self.hass.bus.async_fire("test_reminder_minute")
            await self.settle()
        self.assertEqual(
            [title for phone, title in self.alerts if phone == "mobile_app_edmunds_iphone"],
            ["Get ready for bed", "Time to get in bed"],
        )

        self.clock("2026-12-16T22:10:00")
        await self.focus(1, "")
        await self.focus(1, "Sleep")
        await self.settle()
        self.clock("2026-12-16T22:15:00")
        self.hass.bus.async_fire("test_shutdown_minute")
        await self.settle()
        self.assertEqual(self.calls, [])
        await self.focus(0, "")
        await self.focus(0, "Sleep")
        await self.settle()
        self.assertEqual(self.calls, ["script.sleep"])

    async def test_monica_alone_on_home_wifi(self):
        self.hass.states.async_set(PEOPLE[0], "not_home")
        self.hass.states.async_set("sensor.edmunds_iphone_ssid", "Hotel")
        self.hass.states.async_set(PEOPLE[1], "Parking Lot")
        self.hass.states.async_set("sensor.monicas_iphone_ssid", "Aviato")
        self.hass.states.async_set("input_text.bedtime_target", "2026-11-29T22:00:00-06:00")
        self.hass.bus.async_fire("test_reminder_minute")
        await self.settle()
        self.assertEqual(self.alerts, [("mobile_app_monicas_iphone", "Time to get in bed")])
        self.clock("2026-11-29T22:14:00")
        await self.focus(1, "")
        await self.focus(1, "Sleep")
        await self.settle()
        await self.tick("22:15:00")
        self.assertEqual(self.calls, [])
        await self.tick("22:16:00")
        self.assertEqual(self.calls, ["script.sleep"])

    async def test_scheduled_scenes_cannot_beat_the_phone_alerts(self):
        self.clock("2026-11-29T21:47:00")
        self.hass.states.async_set("input_text.bedtime_target", "2026-11-29T22:00:00-06:00")
        await self.enter_sleep()
        await self.settle()
        for time, script in (("21:50", "script.get_ready_for_bed"), ("22:00", "script.goodnight")):
            self.clock(f"2026-11-29T{time}:00")
            event = {"now": self.now.return_value.isoformat()}
            self.hass.bus.async_fire("sleep_homeostasis_test_tick", event)
            await self.settle()
            self.assertNotIn(script, self.calls)
            self.hass.bus.async_fire("test_reminder_minute")
            await self.settle()
            self.hass.bus.async_fire("sleep_homeostasis_test_tick", event)
            await self.settle()
            self.assertIn(script, self.calls)

    async def test_later_target_rechecks_staleness_and_presence(self):
        self.hass.states.async_set("input_text.bedtime_target", "2026-11-29T22:20:00-06:00")
        await self.enter_sleep()
        await self.settle()
        await self.tick("22:35:00")
        self.assertEqual(self.calls, [])
        self.hass.states.async_set(PEOPLE[1], "unknown")
        for phone in PHONES:
            self.hass.states.async_set(f"sensor.{phone}_last_update_trigger", "Periodic")
        await self.tick("22:38:00")
        self.assertEqual(self.calls, [])
        self.hass.states.async_set(PEOPLE[1], "home")
        await self.settle()
        await self.tick("22:39:00")
        self.assertEqual(self.calls, [])
        await self.tick("22:41:00")
        self.assertEqual(self.calls, ["script.sleep"])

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
        self.assertEqual(self.calls, ["script.sleep"])  # Focus alone is not bed exit.
        await self.walk(0)
        await self.settle()
        self.assertEqual(self.calls, ["script.sleep"])
        await self.walk(1)
        await self.settle()
        self.assertEqual(self.calls, ["script.sleep", "script.good_morning"])
        # A second Sleep/off cycle must not repeat morning, even if night mode
        # is manually re-enabled. Preserve non-Sleep switches after waking.
        await self.enter_sleep()
        await self.focus(0, "Work")
        await self.focus(0, "")
        await self.focus(1, "")
        self.hass.states.async_set("input_boolean.goodnight", "on")
        await self.walk(0)
        await self.walk(1)
        await self.settle()
        self.assertEqual(self.calls, ["script.sleep", "script.good_morning"])

    async def test_delayed_walking_after_noon_is_accepted_without_focus_refresh(self):
        await self.enter_sleep()
        await self.settle()
        self.calls.clear()
        self.clock("2026-11-30T07:00:00")
        await self.focus(0, "Work")
        await self.focus(1, "")
        await self.settle()
        self.assertEqual(self.calls, [])
        # iOS has delayed Edmund's Walking report by up to twelve hours.
        self.clock("2026-11-30T19:00:00")
        await self.walk(0)
        self.clock("2026-11-30T19:20:00")
        await self.walk(1)
        await self.settle()
        self.assertEqual(self.calls, ["script.good_morning"])
        # A delayed morning belongs to the night that started it, not the next
        # noon-boundary night. It must not suppress tomorrow's normal morning.
        self.clock("2026-11-30T22:00:00")
        self.hass.states.async_set("input_text.bedtime_target", "2026-11-30T21:45:00-06:00")
        await self.enter_sleep()
        await self.settle()
        self.clock("2026-12-01T07:00:00")
        await self.focus(0, "")
        await self.focus(1, "")
        await self.walk(0)
        await self.walk(1)
        await self.settle()
        self.assertEqual(self.calls, ["script.good_morning", "script.sleep", "script.good_morning"])

    async def test_walking_order_allowance_and_freshness_boundaries(self):
        await self.enter_sleep()
        await self.settle()
        self.calls.clear()
        self.clock("2026-11-30T07:00:00")
        await self.walk(0)
        await self.walk(1)
        self.clock("2026-11-30T07:02:01")
        await self.focus(0, "")
        await self.focus(1, "")
        await self.settle()
        self.assertEqual(self.calls, [])  # More than two minutes before Focus.
        self.clock("2026-11-30T08:00:00")
        await self.walk(0)
        self.clock("2026-11-30T09:00:00")
        await self.walk(1)
        await self.settle()
        self.assertEqual(self.calls, [])  # Exactly one hour old is stale.
        self.clock("2026-11-30T09:00:01")
        await self.walk(0)
        await self.settle()
        self.assertEqual(self.calls, ["script.good_morning"])

    async def test_walking_just_before_focus_and_ios_unknown_activity_are_valid(self):
        await self.enter_sleep()
        await self.settle()
        self.calls.clear()
        self.clock("2026-11-30T07:00:00")
        await self.walk(0)
        await self.activity(1, "Unknown")  # iOS category, not HA's unknown state.
        await self.activity(1, "Walking")
        self.clock("2026-11-30T07:02:00")
        await self.focus(0, "Work")
        await self.focus(1, "")
        await self.settle()
        self.assertEqual(self.calls, ["script.good_morning"])

    async def test_walking_expiring_during_settling_is_rechecked(self):
        await self.enter_sleep()
        await self.settle()
        self.calls.clear()
        self.clock("2026-11-30T07:00:00")
        await self.focus(0, "")
        await self.focus(1, "")
        await self.walk(0)
        self.clock("2026-11-30T07:59:59")
        await self.walk(1)
        self.clock("2026-11-30T08:00:01")
        await self.settle()
        self.assertEqual(self.calls, [])
        await self.walk(0)
        await self.settle()
        self.assertEqual(self.calls, ["script.good_morning"])

    async def test_snapshots_metadata_and_unknown_recovery_are_not_walking(self):
        await self.enter_sleep()
        await self.settle()
        self.calls.clear()
        self.clock("2026-11-30T07:00:00")
        await self.focus(0, "")
        await self.focus(1, "")
        await self.walk(0)
        await self.activity(1, "Walking")  # First snapshot, no observed transition.
        self.hass.states.async_set(f"sensor.{PHONES[1]}_activity", "Walking", {"Confidence": "High"})
        await self.settle()
        self.assertEqual(self.calls, [])
        await self.activity(1, "unavailable")
        await self.activity(1, "Walking")
        await self.settle()
        self.assertEqual(self.calls, [])
        await self.walk(1)
        await self.settle()
        self.assertEqual(self.calls, ["script.good_morning"])

    async def test_away_partner_and_sleep_reentry_cancel_pending_morning(self):
        await self.enter_sleep()
        await self.settle()
        self.calls.clear()
        self.clock("2026-11-30T07:00:00")
        await self.focus(0, "")
        await self.focus(1, "")
        await self.walk(0)
        await self.walk(1)
        self.hass.states.async_set(PEOPLE[1], "not_home")
        await self.settle()
        self.assertEqual(self.calls, [])
        self.hass.states.async_set(PEOPLE[1], "home")
        await self.walk(1)
        await self.settle()
        self.assertEqual(self.calls, [])  # Arrival does not revive old Focus exit.
        await self.focus(1, "Sleep")
        await self.focus(1, "")
        await self.walk(1)
        await self.focus(0, "Sleep")
        await self.settle()
        self.assertEqual(self.calls, [])
        await self.focus(0, "")
        await self.walk(0)
        await self.settle()
        self.assertEqual(self.calls, ["script.good_morning"])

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
        for person in ("edmund", "monica"):
            self.hass.states.async_set(f"input_text.{person}_bedtime_cue", "2026-11-29:2")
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
