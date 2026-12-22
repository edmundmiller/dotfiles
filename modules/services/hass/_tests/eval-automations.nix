# Pure Nix eval test: assert structural properties of HA automation config.
#
# No VM needed — evaluates the NixOS module config and checks:
#   - Every automation has initial_state = true (use ensureEnabled from _lib.nix)
#   - Wake detection automations exist with guardrails
#   - Good Morning requires a manual/voice request or verified shared Sleep Focus
#   - Required automations/scenes still exist
#   - Key scene state guarantees remain intact
{ nixosConfig, pkgs }:
let
  inherit (builtins)
    filter
    length
    any
    head
    concatStringsSep
    ;

  inherit (pkgs.lib) hasInfix;

  haConfig = nixosConfig.config.services.home-assistant.config;
  adaptiveLighting = haConfig.adaptive_lighting or [ ];
  automations = haConfig.automation;
  scenes = haConfig.scene;
  scripts = haConfig.script;

  findAutomation =
    id:
    let
      matches = filter (a: (a.id or null) == id) automations;
    in
    if matches == [ ] then null else head matches;

  findScene =
    name:
    let
      matches = filter (s: (s.name or null) == name) scenes;
    in
    if matches == [ ] then null else head matches;

  findAdaptiveLighting =
    name:
    let
      matches = filter (c: (c.name or null) == name) adaptiveLighting;
    in
    if matches == [ ] then null else head matches;

  hasHomeAssistantStartTrigger =
    triggers: any (t: (t.platform or null) == "homeassistant" && (t.event or null) == "start") triggers;

  hasStateTrigger =
    automation: entityId: state:
    any (
      t: (t.platform or null) == "state" && (t.entity_id or null) == entityId && (t.to or null) == state
    ) (toList (automation.trigger or [ ]));

  hasStateTriggerFrom =
    automation: entityId: state:
    any (
      t: (t.platform or null) == "state" && (t.entity_id or null) == entityId && (t.from or null) == state
    ) (toList (automation.trigger or [ ]));

  hasStateTriggerForDuration =
    automation: entityIds: excludedStates: duration:
    any (
      t:
      (t.platform or null) == "state"
      && (t.entity_id or null) == entityIds
      && (t.not_to or null) == excludedStates
      && (t."for" or null) == duration
    ) (toList (automation.trigger or [ ]));

  hasStateTriggerAny =
    automation: entityId:
    any (t: (t.platform or null) == "state" && (t.entity_id or null) == entityId) (
      toList (automation.trigger or [ ])
    );

  hasStateTriggerIncluding =
    automation: entityId:
    any (t: (t.platform or null) == "state" && builtins.elem entityId (toList (t.entity_id or [ ]))) (
      toList (automation.trigger or [ ])
    );

  hasStateAttributeTrigger =
    automation: entityIds: attribute: duration:
    any (
      t:
      (t.platform or null) == "state"
      && (t.entity_id or null) == entityIds
      && (t.attribute or null) == attribute
      && (t."for" or null) == duration
    ) (toList (automation.trigger or [ ]));

  hasTemplateConditionContaining =
    conditions: text:
    any (c: (c.condition or null) == "template" && hasInfix text (c.value_template or "")) conditions;

  hasEventTrigger =
    automation: eventType:
    any (t: (t.platform or null) == "event" && (t.event_type or null) == eventType) (
      toList (automation.trigger or [ ])
    );

  hasActionCall =
    actions: actionName:
    any (a: (a.action or null) == actionName || (a.service or null) == actionName) actions;

  hasActionTarget =
    actions: actionName: entityIds:
    any (
      a:
      (
        ((a.action or null) == actionName || (a.service or null) == actionName)
        && (a.target.entity_id or null) == entityIds
      )
      || (
        if a ? choose then
          any (c: hasActionTarget (toList (c.sequence or [ ])) actionName entityIds) a.choose
        else
          false
      )
      || (if a ? default then hasActionTarget (toList a.default) actionName entityIds else false)
      || (
        if builtins.hasAttr "then" a then hasActionTarget (toList a."then") actionName entityIds else false
      )
      || (
        if builtins.hasAttr "else" a then hasActionTarget (toList a."else") actionName entityIds else false
      )
      || (
        if a ? repeat && a.repeat ? sequence then
          hasActionTarget (toList a.repeat.sequence) actionName entityIds
        else
          false
      )
    ) actions;

  hasActionCallDeep =
    actions: actionName:
    any (
      a:
      (a.action or null) == actionName
      || (a.service or null) == actionName
      || (
        if a ? choose then
          any (c: hasActionCallDeep (toList (c.sequence or [ ])) actionName) a.choose
        else
          false
      )
      || (if a ? default then hasActionCallDeep (toList a.default) actionName else false)
      || (if builtins.hasAttr "then" a then hasActionCallDeep (toList a."then") actionName else false)
      || (if builtins.hasAttr "else" a then hasActionCallDeep (toList a."else") actionName else false)
      || (
        if a ? repeat && a.repeat ? sequence then
          hasActionCallDeep (toList a.repeat.sequence) actionName
        else
          false
      )
    ) actions;

  hasActionContinueOnErrorDeep =
    actions: actionName:
    any (
      a:
      (
        ((a.action or null) == actionName || (a.service or null) == actionName)
        && (a.continue_on_error or false)
      )
      || (
        if a ? choose then
          any (c: hasActionContinueOnErrorDeep (toList (c.sequence or [ ])) actionName) a.choose
        else
          false
      )
      || (if a ? default then hasActionContinueOnErrorDeep (toList a.default) actionName else false)
      || (
        if builtins.hasAttr "then" a then
          hasActionContinueOnErrorDeep (toList a."then") actionName
        else
          false
      )
      || (
        if builtins.hasAttr "else" a then
          hasActionContinueOnErrorDeep (toList a."else") actionName
        else
          false
      )
    ) actions;

  countActionCallDeep =
    actions: actionName:
    builtins.foldl' (
      total: action:
      total
      + (if (action.action or null) == actionName || (action.service or null) == actionName then 1 else 0)
      + (
        if action ? choose then
          builtins.foldl' (
            choiceTotal: choice: choiceTotal + countActionCallDeep (toList (choice.sequence or [ ])) actionName
          ) 0 action.choose
        else
          0
      )
      + (if action ? default then countActionCallDeep (toList action.default) actionName else 0)
      + (
        if builtins.hasAttr "then" action then countActionCallDeep (toList action."then") actionName else 0
      )
      + (
        if builtins.hasAttr "else" action then countActionCallDeep (toList action."else") actionName else 0
      )
      + (
        if action ? repeat && action.repeat ? sequence then
          countActionCallDeep (toList action.repeat.sequence) actionName
        else
          0
      )
    ) 0 actions;

  hasWaitForStateDeep =
    actions: entityId: state:
    any (
      a:
      (
        a ? wait_for_trigger
        && any (
          t: (t.platform or null) == "state" && (t.entity_id or null) == entityId && (t.to or null) == state
        ) (toList a.wait_for_trigger)
        && (a.continue_on_timeout or true) == false
      )
      || (
        if a ? choose then
          any (c: hasWaitForStateDeep (toList (c.sequence or [ ])) entityId state) a.choose
        else
          false
      )
      || (if a ? default then hasWaitForStateDeep (toList a.default) entityId state else false)
      || (
        if builtins.hasAttr "then" a then hasWaitForStateDeep (toList a."then") entityId state else false
      )
      || (
        if builtins.hasAttr "else" a then hasWaitForStateDeep (toList a."else") entityId state else false
      )
    ) actions;

  hasActionDataDeep =
    actions: actionName: key: value:
    any (
      a:
      ((a.action or null) == actionName || (a.service or null) == actionName)
      && (a.data.${key} or null) == value
      || (
        if a ? choose then
          any (c: hasActionDataDeep (toList (c.sequence or [ ])) actionName key value) a.choose
        else
          false
      )
      || (if a ? default then hasActionDataDeep (toList a.default) actionName key value else false)
      || (
        if a ? repeat && a.repeat ? sequence then
          hasActionDataDeep (toList a.repeat.sequence) actionName key value
        else
          false
      )
    ) actions;

  hasActionVariable =
    actions: variableName: any (a: a ? variables && builtins.hasAttr variableName a.variables) actions;

  hasTargetEntity = actions: entityId: any (a: (a.target.entity_id or null) == entityId) actions;

  hasTimeGuard =
    conditions: target:
    any (c: (c.condition or null) == "time" && (c.after or null) == target) conditions;

  hasTimeGuardDeep =
    conditions: target:
    any (
      c:
      ((c.condition or null) == "time" && (c.after or null) == target)
      || (if c ? conditions then hasTimeGuardDeep (toList c.conditions) target else false)
    ) conditions;

  hasTimePatternTrigger =
    automation: minutes:
    any (t: (t.platform or null) == "time_pattern" && (t.minutes or null) == minutes) (
      toList (automation.trigger or [ ])
    );

  hasStateCondition =
    conditions: entityId: state:
    any (
      c:
      (c.condition or null) == "state" && (c.entity_id or null) == entityId && (c.state or null) == state
    ) conditions;

  toList =
    v:
    if builtins.isList v then
      v
    else if builtins.isAttrs v then
      [ v ]
    else
      [ ];

  last = list: builtins.elemAt list ((length list) - 1);

  allowedDisabledAutomations = [
    "sync_iphone_alarm_8sleep"
  ];

  missingInitialState = filter (
    a: !(a.initial_state or null) && !(builtins.elem (a.id or "") allowedDisabledAutomations)
  ) automations;

  initialStateAssertions = map (a: {
    test = false;
    msg = "automation '${a.alias or a.id or "??"}' missing initial_state = true (use ensureEnabled from _lib.nix)";
  }) missingInitialState;

  # Must exist
  edmundAwake = findAutomation "edmund_awake_detection";
  monicaAwake = findAutomation "monica_awake_detection";
  circadianSleepHomeostasis = findAutomation "circadian_sleep_homeostasis";
  busyBarBedtimeProgress = findAutomation "busy_bar_bedtime_progress";
  refreshEightSleepWakeSchedule = findAutomation "refresh_eight_sleep_wake_schedule";
  voiceWebhookSleep = findAutomation "voice_webhook_sleep";
  voiceWebhookInBed = findAutomation "voice_webhook_in_bed";
  bedtimeNudgeWebhook = findAutomation "bedtime_nudge_webhook";
  whiteNoiseWithBedtimeAudiobook = findAutomation "white_noise_with_bedtime_audiobook";
  syncIphoneAlarm8sleep = findAutomation "sync_iphone_alarm_8sleep";
  plantGlowLightOn = findAutomation "plant_glow_light_on";
  plantGlowLightOff = findAutomation "plant_glow_light_off";
  sleepFocusOffEdmund = findAutomation "sleep_focus_off_stop_edmund";
  sleepFocusOffMonica = findAutomation "sleep_focus_off_stop_monica";
  alSleepModeOff = findAutomation "al_sleep_mode_off";
  alDaytimeSleepCorrection = findAutomation "al_daytime_sleep_correction";
  entranceOccupancyNightLight = findAutomation "entrance_occupancy_night_light";
  frontDoorNightLights = findAutomation "front_door_night_lights";
  balconyOpensCouchLamp = findAutomation "balcony_opens_couch_lamp";
  arrivalFlashWallLamp = findAutomation "arrival_flash_wall_lamp";
  dimAutomatedWallLamp = findAutomation "dim_automated_wall_lamp";
  tvOnTurnsOffWallLamp = findAutomation "tv_on_turns_off_wall_lamp";
  legacyRoombaStart = findAutomation "roomba_start_last_person_leaves";
  robotCleaningScheduler = findAutomation "robot_cleaning_scheduler";
  robotCleaningArrivalDock = findAutomation "robot_cleaning_arrival_dock";
  robotCleaningExceptionMonitor = findAutomation "robot_cleaning_exception_monitor";
  robotCleaningEdmundPresenceVerified = findAutomation "robot_cleaning_edmund_presence_verified";
  robotCleaningMonicaPresenceVerified = findAutomation "robot_cleaning_monica_presence_verified";
  robotCleaningDispatch = scripts.robot_cleaning_dispatch or null;
  robotCleaningRefreshPresence = scripts.robot_cleaning_refresh_presence or null;
  robotCleaningRunJob = scripts.robot_cleaning_run_job or null;
  getReadyForBedScript = scripts.get_ready_for_bed or null;
  goodNightScript = scripts.goodnight or null;
  sleepScript = scripts.sleep or null;
  tvOnScript = scripts.tv_on or null;
  tvOffScript = scripts.tv_off or null;
  tvOffIfOnScript = scripts.tv_off_if_on or null;
  climatePolicy = findAutomation "climate_policy";
  climateDoorOpen = findAutomation "climate_pause_front_door_open";
  climateDoorClosed = findAutomation "climate_resume_front_door_closed";
  climateHoldWatchdog = findAutomation "climate_hold_watchdog";
  climateManualOverrideDetected = findAutomation "climate_manual_override_detected";
  climateManualOverrideFinished = findAutomation "climate_manual_override_finished";
  applyClimatePolicy = scripts.apply_climate_policy or null;
  applyEcobeeProfile = scripts.apply_ecobee_profile or null;
  applyEcobeeTarget = scripts.apply_ecobee_target or null;
  activateClimateManualOverride = scripts.activate_climate_manual_override or null;
  homeWifiSsids = [
    "sensor.edmunds_iphone_ssid"
    "sensor.monicas_iphone_ssid"
  ];
  thermostats = [
    "climate.main_floor"
    "climate.master_suite"
  ];
  vacationEndPresence = findAutomation "vacation_end_presence";
  vacationEndPresenceActions =
    if vacationEndPresence == null then [ ] else toList (vacationEndPresence.action or [ ]);
  extraComponents = nixosConfig.config.services.home-assistant.extraComponents;
  restCommands = haConfig.rest_command or { };
  busyBarBedtimeDraw = restCommands.busy_bar_bedtime_draw or null;
  busyBarBedtimeClear = restCommands.busy_bar_bedtime_clear or null;
  busyBarBedtimeDrawPayload =
    if busyBarBedtimeDraw == null then "" else busyBarBedtimeDraw.payload or "";
  busyBarBedtimeClearUrl = if busyBarBedtimeClear == null then "" else busyBarBedtimeClear.url or "";
  busyBarBedtimeProgressJson =
    if busyBarBedtimeProgress == null then "" else builtins.toJSON busyBarBedtimeProgress;
  busyBarBedtimeInBedTemplate =
    if busyBarBedtimeProgress == null then "" else busyBarBedtimeProgress.variables.in_bed_ts or "";
  inputNumbers = haConfig.input_number or { };
  inputDateTimes = haConfig.input_datetime or { };
  timers = haConfig.timer or { };
  applyClimatePolicyJson =
    if applyClimatePolicy == null then "" else builtins.toJSON applyClimatePolicy;
  climateDoorOpenActions =
    if climateDoorOpen == null then [ ] else toList (climateDoorOpen.action or [ ]);
  robotCleaningSchedulerJson =
    if robotCleaningScheduler == null then "" else builtins.toJSON robotCleaningScheduler;
  robotCleaningExceptionMonitorJson =
    if robotCleaningExceptionMonitor == null then "" else builtins.toJSON robotCleaningExceptionMonitor;
  robotCleaningExceptionMonitorActions =
    if robotCleaningExceptionMonitor == null then
      [ ]
    else
      toList (robotCleaningExceptionMonitor.action or [ ]);
  robotCleaningExceptionChoices =
    if length robotCleaningExceptionMonitorActions < 2 then
      [ ]
    else
      (builtins.elemAt robotCleaningExceptionMonitorActions 1).choose or [ ];
  robotCleaningStaleExceptionConditions =
    if robotCleaningExceptionChoices == [ ] then
      [ ]
    else
      toList ((head robotCleaningExceptionChoices).conditions or [ ]);
  robotCleaningRefreshPresenceJson =
    if robotCleaningRefreshPresence == null then "" else builtins.toJSON robotCleaningRefreshPresence;
  robotCleaningDispatchJson =
    if robotCleaningDispatch == null then "" else builtins.toJSON robotCleaningDispatch;
  robotCleaningRunJobJson =
    if robotCleaningRunJob == null then "" else builtins.toJSON robotCleaningRunJob;
  robotCleaningDispatchSequence =
    if robotCleaningDispatch == null then [ ] else toList (robotCleaningDispatch.sequence or [ ]);
  robotCleaningRunJobSequence =
    if robotCleaningRunJob == null then [ ] else toList (robotCleaningRunJob.sequence or [ ]);
  robotCleaningArrivalActions =
    if robotCleaningArrivalDock == null then [ ] else toList (robotCleaningArrivalDock.action or [ ]);

  goodMorningBothAwake = findAutomation "good_morning_both_awake";

  # Follow literal script calls through nested branches, without following
  # cancellation or revisiting scripts in a cycle. Dynamic/UI calls are out of scope.
  scriptReachesGoodMorning =
    scriptDefinitions: entityId: visited: value:
    if builtins.isList value then
      any (scriptReachesGoodMorning scriptDefinitions entityId visited) value
    else if builtins.isAttrs value then
      let
        service = value.action or (value.service or null);
        targets = pkgs.lib.toList (value.target.entity_id or (value.data.entity_id or [ ]));
        targetActivation = builtins.elem service [
          "script.turn_on"
          "script.toggle"
          "scene.turn_on"
          "homeassistant.turn_on"
          "homeassistant.toggle"
        ];
        calls =
          if targetActivation then
            targets
          else if builtins.isString service && pkgs.lib.hasPrefix "script." service then
            [ service ]
          else
            [ ];
        followsScript =
          calledEntity:
          let
            name = pkgs.lib.removePrefix "script." calledEntity;
          in
          builtins.isString calledEntity
          && pkgs.lib.hasPrefix "script." calledEntity
          # The approved entry point applies the scene itself. Its callers are
          # checked separately, so do not classify them as scene bypasses.
          && calledEntity != "script.good_morning"
          && !(builtins.elem calledEntity visited)
          && builtins.hasAttr name scriptDefinitions
          && scriptReachesGoodMorning scriptDefinitions entityId (visited ++ [ calledEntity ]) (
            scriptDefinitions.${name}.sequence or [ ]
          );
      in
      (entityId == "script.good_morning" && service == entityId)
      || (targetActivation && builtins.elem entityId targets)
      || any followsScript (
        filter (
          call:
          !(builtins.elem call [
            "script.turn_off"
            "script.reload"
          ])
        ) calls
      )
      || any (scriptReachesGoodMorning scriptDefinitions entityId visited) (builtins.attrValues value)
    else
      false;
  activatesGoodMorning = scriptReachesGoodMorning scripts;
  goodMorningAutomationCallers = filter (
    a: activatesGoodMorning "script.good_morning" [ ] (a.actions or (a.action or [ ]))
  ) automations;
  sharedFocus = findAutomation "sleep_focus_shared_routines";
  sharedMorning = findAutomation "sleep_focus_shared_morning";

  # Independent call graphs exercise both activation and cancellation paths.
  goodMorningCallFixtures = {
    helper.sequence = [ { action = "script.cycle"; } ];
    cycle.sequence = [
      { service = "script.helper"; }
      {
        choose = [
          {
            conditions = [ ];
            sequence = [
              {
                action = "script.turn_on";
                target.entity_id = [
                  "script.unrelated"
                  "script.good_morning"
                ];
              }
            ];
          }
        ];
      }
    ];
    harmless.sequence = [ { action = "script.harmless"; } ];
    scene_helper.sequence = [
      {
        action = "scene.turn_on";
        data.entity_id = "scene.good_morning";
      }
    ];
    good_morning.sequence = [
      {
        action = "scene.turn_on";
        target.entity_id = "scene.good_morning";
      }
    ];
  };
  goodMorningCallChecks =
    map
      (case: {
        test =
          scriptReachesGoodMorning goodMorningCallFixtures case.entity [ ] case.action == case.expected;
        msg = "Good Morning call tracing: ${case.name}";
      })
      [
        {
          name = "nested indirect call after a cycle";
          entity = "script.good_morning";
          action.action = "script.helper";
          expected = true;
        }
        {
          name = "targeted helper call";
          entity = "script.good_morning";
          action = {
            service = "script.turn_on";
            data.entity_id = "script.helper";
          };
          expected = true;
        }
        {
          name = "helper cancellation is not activation";
          entity = "script.good_morning";
          action = {
            action = "script.turn_off";
            target.entity_id = "script.helper";
          };
          expected = false;
        }
        {
          name = "cycle without activation terminates";
          entity = "script.good_morning";
          action.action = "script.harmless";
          expected = false;
        }
        {
          name = "missing script is not activation";
          entity = "script.good_morning";
          action.action = "script.missing";
          expected = false;
        }
        {
          name = "indirect scene bypass";
          entity = "scene.good_morning";
          action.action = "script.scene_helper";
          expected = true;
        }
        {
          name = "approved script is not a scene bypass";
          entity = "scene.good_morning";
          action.action = "script.good_morning";
          expected = false;
        }
      ];

  windingDownScene = findScene "Winding Down";
  getReadyForBedScene = findScene "Get Ready for Bed";
  goodNightScene = findScene "Good Night";
  inBedScene = findScene "In Bed";
  sleepScene = findScene "Sleep";
  goodMorningScene = findScene "Good Morning";
  midMorningScene = findScene "Mid-morning";
  sundownScene = findScene "Sundown";
  livingSpaceAdaptiveLighting = findAdaptiveLighting "Living Space";
  goodMorningScript = scripts.good_morning or null;
  goodMorningSequence =
    if goodMorningScript == null then [ ] else toList (goodMorningScript.sequence or [ ]);
  goodMorningIntent = haConfig.intent_script.GoodMorning or null;

  assertions = (initialStateAssertions ++ goodMorningCallChecks) ++ [
    {
      test =
        !(haConfig ? http)
        && builtins.elem 8123 nixosConfig.config.networking.firewall.allowedTCPPorts
        &&
          nixosConfig.config.services.tailscale.serve.services.homeassistant.endpoints."tcp:443"
          == "http://localhost:8123";
      msg = "HTTP must stay UI-managed after migration while firewall and Tailscale retain port 8123";
    }
    {
      test = edmundAwake != null;
      msg = "automation 'edmund_awake_detection' missing";
    }
    {
      test = monicaAwake != null;
      msg = "automation 'monica_awake_detection' missing";
    }
    {
      test = goodMorningBothAwake == null;
      msg = "Wake heuristics must not automatically activate Good Morning";
    }
    {
      test =
        builtins.sort builtins.lessThan (map (a: a.id or "") goodMorningAutomationCallers) == [
          "sleep_focus_shared_morning"
          "voice_webhook_good_morning"
        ]
        && builtins.all (
          a:
          let
            triggers = toList (a.triggers or (a.trigger or [ ]));
          in
          triggers != [ ] && builtins.all (t: (t.trigger or (t.platform or null)) == "webhook") triggers
        ) (filter (a: a.id == "voice_webhook_good_morning") goodMorningAutomationCallers);
      msg = "Only shared Sleep Focus and the webhook-only voice automation may activate script.good_morning";
    }
    {
      test =
        sharedFocus != null
        && sharedFocus.mode == "restart"
        && hasTimePatternTrigger sharedFocus "/1"
        && (builtins.head (builtins.elemAt sharedFocus.action 1)."then").delay.minutes == 2
        &&
          builtins.all
            (phase: (haConfig.input_select."${phase}_sleep_focus_phase".initial or null) == "unverified")
            [
              "edmund"
              "monica"
            ];
      msg = "Shared Sleep Focus must debounce for two minutes and discard restored session evidence";
    }
    {
      test =
        sharedMorning != null
        && sharedMorning.mode == "restart"
        && (builtins.elemAt sharedMorning.action 1).delay.seconds == 30
        && any (c: hasInfix "sleep_walking_at" (c.value_template or "")) sharedMorning.action
        && hasStateCondition sharedMorning.action "input_boolean.goodnight" "on"
        && builtins.all (person: (haConfig.input_text."${person}_sleep_walking_at".initial or null) == "") [
          "edmund"
          "monica"
        ];
      msg = "Automatic morning requires current Focus/Walking readiness, night mode, and a 30-second recheck";
    }
    {
      test = builtins.all (
        phase:
        hasStateCondition phase.conditions "binary_sensor.sleep_focus_everyone_asleep" "on"
        && hasStateCondition phase.conditions "input_boolean.sleep_done" "off"
      ) (pkgs.lib.take 2 (builtins.elemAt circadianSleepHomeostasis.action 1).choose);
      msg = "Alarm-driven shared-room phases must not bypass Sleep Focus readiness or regress after Sleep";
    }
    {
      test =
        !any (
          a: activatesGoodMorning "scene.good_morning" [ ] (a.actions or (a.action or [ ]))
        ) automations;
      msg = "Automations must not bypass script.good_morning to activate scene.good_morning";
    }
    {
      test = legacyRoombaStart == null;
      msg = "legacy departure-triggered Roomba start must be removed";
    }
    {
      test = robotCleaningScheduler != null && hasTimePatternTrigger robotCleaningScheduler "/5";
      msg = "robot cleaning scheduler must evaluate due work every 5 minutes";
    }
    {
      test =
        inputDateTimes ? robot_cleaning_last_presence_request
        && inputDateTimes ? robot_cleaning_edmund_presence_verified
        && inputDateTimes ? robot_cleaning_monica_presence_verified
        && robotCleaningEdmundPresenceVerified != null
        && robotCleaningMonicaPresenceVerified != null
        && hasStateTriggerAny robotCleaningEdmundPresenceVerified "device_tracker.edmunds_iphone"
        && hasStateTriggerAny robotCleaningMonicaPresenceVerified "device_tracker.monicas_iphone"
        && hasTargetEntity (toList robotCleaningEdmundPresenceVerified.action) "input_datetime.robot_cleaning_edmund_presence_verified"
        && hasTargetEntity (toList robotCleaningMonicaPresenceVerified.action) "input_datetime.robot_cleaning_monica_presence_verified";
      msg = "robot cleaning must persist real per-phone presence verification events across HA restarts";
    }
    {
      test =
        robotCleaningRefreshPresence != null
        && hasInfix "notify.mobile_app_edmunds_iphone" robotCleaningRefreshPresenceJson
        && hasInfix "notify.mobile_app_monicas_iphone" robotCleaningRefreshPresenceJson
        && hasInfix "request_location_update" robotCleaningRefreshPresenceJson
        && hasInfix "robot_cleaning_last_presence_request" robotCleaningRefreshPresenceJson
        && hasInfix "00:00:30" robotCleaningRefreshPresenceJson;
      msg = "robot cleaning presence preflight must silently request both phones and wait boundedly for replies";
    }
    {
      test =
        hasInfix "script.robot_cleaning_refresh_presence" robotCleaningSchedulerJson
        && hasInfix "robot_cleaning_edmund_presence_verified" robotCleaningSchedulerJson
        && hasInfix "robot_cleaning_monica_presence_verified" robotCleaningSchedulerJson;
      msg = "robot cleaning scheduler must preflight verified presence before dispatch";
    }
    {
      test =
        hasInfix "input_boolean.vacation_mode" robotCleaningExceptionMonitorJson
        && hasInfix "script.robot_cleaning_refresh_presence" robotCleaningExceptionMonitorJson
        && hasInfix "script.robot_cleaning_report_exception" robotCleaningExceptionMonitorJson;
      msg = "robot cleaning exception monitor must retry verified presence and stay silent during vacation";
    }
    {
      test = hasTemplateConditionContaining robotCleaningStaleExceptionConditions "input_datetime.robot_cleaning_last_dispatch";
      msg = "robot cleaning stale-response alert must stay silent after a same-day dispatch";
    }
    {
      test =
        hasInfix "09:00:00" robotCleaningSchedulerJson
        && hasInfix "20:00:00" robotCleaningSchedulerJson
        && hasInfix "device_tracker.edmunds_iphone" robotCleaningSchedulerJson
        && hasInfix "device_tracker.monicas_iphone" robotCleaningSchedulerJson
        && hasInfix "600" robotCleaningSchedulerJson
        && hasInfix "7200" robotCleaningSchedulerJson;
      msg = "robot cleaning scheduler must use the 9am-8pm window and fresh 10-minute phone absence";
    }
    {
      test =
        hasInfix "input_boolean.robot_cleaning_enabled" robotCleaningSchedulerJson
        && hasInfix "input_boolean.vacation_mode" robotCleaningSchedulerJson
        && hasInfix "input_boolean.guest_mode" robotCleaningSchedulerJson
        && hasInfix "input_boolean.goodnight" robotCleaningSchedulerJson
        && hasInfix "input_datetime.robot_cleaning_last_dispatch" robotCleaningSchedulerJson;
      msg = "robot cleaning scheduler must fail closed on enablement, household modes, and same-day retry";
    }
    {
      test =
        hasInfix "48 * 60 * 60" robotCleaningDispatchJson
        && hasInfix "7 * 24 * 60 * 60" robotCleaningDispatchJson
        && hasInfix "3 * 24 * 60 * 60" robotCleaningDispatchJson;
      msg = "robot cleaning dispatcher must encode the approved due intervals";
    }
    {
      test =
        robotCleaningDispatch != null
        &&
          countActionCallDeep (toList (robotCleaningDispatch.sequence or [ ])) "script.robot_cleaning_run_job"
          == 2
        && hasInfix "input_boolean.robot_cleaning_two_job_enabled" robotCleaningDispatchJson
        && !hasInfix "counter.robot_cleaning_pilot_successes" robotCleaningDispatchJson
        && !hasInfix "pilot" robotCleaningRunJobJson;
      msg = "robot cleaning dispatcher must cap work at two jobs without pilot gating";
    }
    {
      test =
        robotCleaningRunJob != null
        && hasActionCallDeep (toList (robotCleaningRunJob.sequence or [ ])) "vacuum.send_command"
        && hasActionContinueOnErrorDeep (toList (robotCleaningRunJob.sequence or [ ])) "vacuum.send_command"
        && hasInfix "pmap_id" robotCleaningRunJobJson
        && hasInfix "user_pmapv_id" robotCleaningRunJobJson
        && hasInfix "regions" robotCleaningRunJobJson
        && hasInfix "01:28:00" robotCleaningRunJobJson;
      msg = "robot job runner must handle mapped-room command errors within a 90-minute watchdog";
    }
    {
      test =
        hasInfix "sensor.rosie_battery" robotCleaningRunJobJson
        && hasInfix "binary_sensor.rosie_bin_full" robotCleaningRunJobJson
        && hasInfix "sensor.squirty_battery" robotCleaningRunJobJson
        && hasInfix "tank_level" robotCleaningRunJobJson
        && hasInfix "detected_pad" robotCleaningRunJobJson
        && hasInfix "successful_missions" robotCleaningRunJobJson
        && hasInfix "is_number" robotCleaningRunJobJson;
      msg = "robot job runner must guard readiness and require numeric successful mission evidence";
    }
    {
      test =
        robotCleaningDispatchSequence != [ ]
        && ((head robotCleaningDispatchSequence).condition or null) == "template"
        && hasInfix "09:00:00" ((head robotCleaningDispatchSequence).value_template or "")
        && hasInfix "600" ((head robotCleaningDispatchSequence).value_template or "")
        && hasInfix "input_datetime.robot_cleaning_last_dispatch" (
          (head robotCleaningDispatchSequence).value_template or ""
        )
        && length robotCleaningRunJobSequence > 1
        && ((head robotCleaningRunJobSequence).condition or null) == "template"
        && hasInfix "rosie_high_traffic" ((head robotCleaningRunJobSequence).value_template or "")
        && hasInfix "rosie_remaining" ((head robotCleaningRunJobSequence).value_template or "")
        && hasInfix "squirty_high_traffic" ((head robotCleaningRunJobSequence).value_template or "")
        && hasInfix "manual_test" ((builtins.elemAt robotCleaningRunJobSequence 1).value_template or "")
        && hasInfix "from_dispatch" ((builtins.elemAt robotCleaningRunJobSequence 1).value_template or "")
        && hasInfix "input_datetime.robot_cleaning_last_dispatch" (
          (builtins.elemAt robotCleaningRunJobSequence 1).value_template or ""
        );
      msg = "job scripts must whitelist job IDs and require explicit internal-dispatch or manual-test authorization";
    }
    {
      test =
        hasInfix "00:15:00" robotCleaningDispatchJson
        && hasInfix "selected_robot" robotCleaningDispatchJson;
      msg = "two-job chaining must wait boundedly for the first robot to dock";
    }
    {
      test =
        robotCleaningArrivalDock != null
        && hasStateTrigger robotCleaningArrivalDock "device_tracker.edmunds_iphone" "home"
        && hasStateTrigger robotCleaningArrivalDock "device_tracker.monicas_iphone" "home"
        && hasActionCallDeep robotCleaningArrivalActions "vacuum.return_to_base";
      msg = "phone arrival must retain robot docking";
    }
    {
      test =
        (haConfig.input_boolean.robot_cleaning_enabled.name or null) == "Robot Cleaning Enabled"
        &&
          (haConfig.input_boolean.robot_cleaning_two_job_enabled.name or null)
          == "Robot Cleaning Two-job Chaining"
        && !((haConfig.counter or { }) ? robot_cleaning_pilot_successes)
        && haConfig.input_datetime ? robot_cleaning_rosie_high_traffic_last_success
        && haConfig.input_datetime ? robot_cleaning_rosie_remaining_last_success
        && haConfig.input_datetime ? robot_cleaning_squirty_high_traffic_last_success;
      msg = "robot cleaning must expose persistent enablement and last-success helpers without a pilot counter";
    }

    {
      test = hasTimeGuard (toList (edmundAwake.condition or [ ])) "07:00:00";
      msg = "edmund_awake_detection missing time guard (after: 07:00:00)";
    }
    {
      test = hasTimeGuard (toList (monicaAwake.condition or [ ])) "07:00:00";
      msg = "monica_awake_detection missing time guard (after: 07:00:00)";
    }
    {
      test = hasStateCondition (toList (edmundAwake.condition or [ ])) "input_boolean.goodnight" "on";
      msg = "edmund_awake_detection missing condition: goodnight == on";
    }
    {
      test = hasStateCondition (toList (monicaAwake.condition or [ ])) "input_boolean.goodnight" "on";
      msg = "monica_awake_detection missing condition: goodnight == on";
    }

    {
      test = circadianSleepHomeostasis != null;
      msg = "automation 'circadian_sleep_homeostasis' missing";
    }
    {
      test =
        let
          reminders = findAutomation "personal_bedtime_reminders";
          config = builtins.toJSON reminders;
        in
        hasHomeAssistantStartTrigger reminders.trigger
        && hasTimePatternTrigger reminders "/1"
        && !(hasInfix "sleep_focus" config)
        && !(hasInfix "script.sleep" config)
        && !(hasInfix "notify.mobile_app" (builtins.toJSON circadianSleepHomeostasis.action));
      msg = "Personal reminders must recover at startup and stay separate from scheduled shutdown";
    }
    {
      test =
        let
          clear = findAutomation "clear_bedtime_live_activity";
        in
        clear != null
        && clear.trigger.platform == "time"
        && clear.trigger.at == "00:00:00"
        && builtins.all (a: a.data.message == "clear_notification") clear.action
        &&
          map (a: a.data.data.tag) clear.action == [
            "edmund-bedtime"
            "edmund-bedtime-alert"
            "monica-bedtime"
            "monica-bedtime-alert"
          ];
      msg = "Bedtime Live Activity must be dismissed with the same tag at midnight";
    }
    {
      test = refreshEightSleepWakeSchedule != null;
      msg = "automation 'refresh_eight_sleep_wake_schedule' missing";
    }
    {
      test = hasInfix "latest_wake - 30 * 60" (circadianSleepHomeostasis.variables.ideal_wake_ts or "");
      msg = "circadian_sleep_homeostasis must compute ideal wake as latest wake minus 30-minute smart window";
    }
    {
      test =
        hasInfix "ideal_wake - 6 * 90 * 60" (circadianSleepHomeostasis.variables.goodnight_ts or "")
        && !(hasInfix "script.sleep" (builtins.toJSON circadianSleepHomeostasis.action));
      msg = "The alarm scheduler must retain six cycles without bypassing shared Sleep";
    }
    {
      test = hasEventTrigger circadianSleepHomeostasis "sleep_homeostasis_test_tick";
      msg = "circadian_sleep_homeostasis missing hidden sleep_homeostasis_test_tick debug trigger";
    }
    {
      test = busyBarBedtimeProgress != null;
      msg = "automation 'busy_bar_bedtime_progress' missing";
    }
    {
      test = busyBarBedtimeProgress != null && (busyBarBedtimeProgress.initial_state or false);
      msg = "busy_bar_bedtime_progress must inherit initial_state = true";
    }
    {
      test =
        busyBarBedtimeProgress != null
        && hasTimePatternTrigger busyBarBedtimeProgress "/1"
        &&
          builtins.all
            (
              hour:
              any (
                trigger:
                (trigger.platform or null) == "time_pattern"
                && (trigger.hours or null) == hour
                && (trigger.minutes or null) == "/1"
              ) (toList (busyBarBedtimeProgress.trigger or [ ]))
            )
            [
              "20"
              "21"
              "22"
              "23"
            ];
      msg = "busy_bar_bedtime_progress must tick every minute from 8 PM through 11:59 PM";
    }
    {
      test =
        busyBarBedtimeProgress != null
        && hasStateTriggerAny busyBarBedtimeProgress "input_text.bedtime_target";
      msg = "BUSY Bar must follow the same nightly target as the phones";
    }
    {
      test =
        busyBarBedtimeProgress != null
        && hasHomeAssistantStartTrigger (toList (busyBarBedtimeProgress.trigger or [ ]));
      msg = "busy_bar_bedtime_progress missing Home Assistant start trigger";
    }
    {
      test =
        busyBarBedtimeProgress != null
        && hasEventTrigger busyBarBedtimeProgress "busy_bar_bedtime_test_tick";
      msg = "busy_bar_bedtime_progress missing hidden test event trigger";
    }
    {
      test =
        busyBarBedtimeProgress != null
        && hasActionContinueOnErrorDeep (toList (
          busyBarBedtimeProgress.action or [ ]
        )) "rest_command.busy_bar_bedtime_draw"
        && hasActionContinueOnErrorDeep (toList (
          busyBarBedtimeProgress.action or [ ]
        )) "rest_command.busy_bar_bedtime_clear";
      msg = "busy_bar_bedtime_progress must call both BUSY Bar REST actions with continue_on_error";
    }
    {
      test =
        busyBarBedtimeDraw != null
        && (busyBarBedtimeDraw.method or null) == "post"
        && (busyBarBedtimeDraw.content_type or null) == "application/json"
        && (busyBarBedtimeDraw.timeout or null) == 3
        && busyBarBedtimeClear != null
        && (busyBarBedtimeClear.method or null) == "delete"
        && (busyBarBedtimeClear.timeout or null) == 3;
      msg = "BUSY Bar REST commands must use the expected methods, JSON type, and timeout";
    }
    {
      test =
        hasInfix "home_assistant_bedtime" busyBarBedtimeDrawPayload
        && hasInfix ''"priority": 50'' busyBarBedtimeDrawPayload
        && hasInfix ''"id": "countdown"'' busyBarBedtimeDrawPayload
        && hasInfix ''"x": 36'' busyBarBedtimeDrawPayload
        && hasInfix ''"y": 0'' busyBarBedtimeDrawPayload
        && hasInfix ''"show_hours": "when_non_zero"'' busyBarBedtimeDrawPayload
        && hasInfix ''"timeout": 75'' busyBarBedtimeDrawPayload
        && hasInfix ''"id": "checkpoint_track"'' busyBarBedtimeDrawPayload
        && hasInfix ''"x": 1'' busyBarBedtimeDrawPayload
        && hasInfix ''"y": 10'' busyBarBedtimeDrawPayload
        && hasInfix ''"width": 70'' busyBarBedtimeDrawPayload
        && hasInfix ''"height": 6'' busyBarBedtimeDrawPayload
        && hasInfix ''"border_width": 1'' busyBarBedtimeDrawPayload
        && hasInfix ''"border_color": "#404040FF"'' busyBarBedtimeDrawPayload
        &&
          builtins.all
            (checkpoint: hasInfix ''"id": "checkpoint_${toString checkpoint}"'' busyBarBedtimeDrawPayload)
            [
              1
              2
              3
              4
              5
            ]
        &&
          builtins.all
            (
              position:
              hasInfix ''"x": ${toString position}'' busyBarBedtimeDrawPayload
              && hasInfix ''"y": 11'' busyBarBedtimeDrawPayload
              && hasInfix ''"width": 12'' busyBarBedtimeDrawPayload
              && hasInfix ''"height": 4'' busyBarBedtimeDrawPayload
            )
            [
              2
              16
              30
              44
              58
            ]
        && hasInfix "#00D4FFFF" busyBarBedtimeDrawPayload
        && hasInfix "#FFB000FF" busyBarBedtimeDrawPayload
        && hasInfix "#202020FF" busyBarBedtimeDrawPayload
        && !(hasInfix "checkpoint_label_" busyBarBedtimeDrawPayload)
        && !(hasInfix ''"type": "text"'' busyBarBedtimeDrawPayload)
        && !(hasInfix "gradient_h" busyBarBedtimeDrawPayload)
        && !(hasInfix "gradient_v" busyBarBedtimeDrawPayload);
      msg = "BUSY Bar draw payload must use the framed countdown and five solid checkpoint contract";
    }
    {
      test =
        hasInfix "?application_name=home_assistant_bedtime" busyBarBedtimeClearUrl
        && busyBarBedtimeClearUrl != "http://192.168.1.207/api/display/draw";
      msg = "BUSY Bar clear command must target only the bedtime Canvas application";
    }
    {
      test =
        hasInfix "input_text.bedtime_target" busyBarBedtimeInBedTemplate
        && hasInfix "1800" busyBarBedtimeProgressJson;
      msg = "BUSY Bar widget must share the in-bed offset and 30-minute activation window";
    }
    {
      test = voiceWebhookSleep == null;
      msg = "voice-facing Sleep webhook should be removed";
    }
    {
      test = voiceWebhookInBed == null;
      msg = "voice-facing In Bed webhook should be removed";
    }
    {
      test = bedtimeNudgeWebhook != null;
      msg = "automation 'bedtime_nudge_webhook' missing";
    }
    {
      test =
        getReadyForBedScript != null
        && goodNightScript != null
        && sleepScript != null
        && (
          let
            eveningSleepScripts = builtins.toJSON [
              (toList (getReadyForBedScript.sequence or [ ]))
              (toList (goodNightScript.sequence or [ ]))
              (toList (sleepScript.sequence or [ ]))
            ];
          in
          !(hasInfix "script.book_player_start" eveningSleepScripts)
          && !(hasInfix "music_assistant." eveningSleepScripts)
          && !(hasInfix "media_player." eveningSleepScripts)
        );
      msg = "evening sleep scripts must not control Music Assistant or media players";
    }
    {
      test =
        let
          tag = findAutomation "monica_mirror_nfc_get_ready_for_bed";
        in
        tag != null
        &&
          tag.trigger == {
            platform = "tag";
            tag_id = "6eb25d1e-ef99-476e-a496-06181b2ec05e";
          }
        && hasTimeGuard tag.condition "20:00:00"
        && hasStateCondition tag.condition "script.good_morning" "off"
        && tag.mode == "single"
        && hasActionTarget tag.action "timer.start" "timer.mirror_bedtime"
        && hasActionCallDeep tag.action "script.get_ready_for_bed"
        && !(hasActionCallDeep tag.action "script.goodnight");
      msg = "Monica's mirror NFC tag must guard daytime/morning scans and start prep, not Good Night";
    }
    {
      test =
        let
          countdown = findAutomation "mirror_bedtime_countdown";
          phase = head countdown.action;
          start = (head phase.choose).sequence;
          notifications = filter (a: hasInfix "notify.mobile_app_" (a.action or "")) start;
          clear = filter (a: hasInfix "notify.mobile_app_" (a.action or "")) phase.default;
          finished = (pkgs.lib.last phase.default)."then";
          phones = [
            "notify.mobile_app_edmunds_iphone"
            "notify.mobile_app_monicas_iphone"
          ];
        in
        countdown != null
        && timers.mirror_bedtime.duration == "00:12:00"
        && timers.mirror_bedtime.restore
        && map (a: a.action) notifications == phones
        && builtins.all (
          a:
          a.data.data.tag == "mirror-bedtime"
          && a.data.data.live_update
          && a.data.data.chronometer
          && a.data.data.when == "{{ target_ts }}"
          && !a.data.data.when_relative
          && a.continue_on_error
        ) notifications
        && hasInfix "finishes_at" (head start).variables.target_ts
        && map (a: a.action) clear == phones
        && builtins.all (
          a: a.data.message == "clear_notification" && a.data.data.tag == "mirror-bedtime"
        ) clear
        && map (a: a.action) finished == phones
        && builtins.all (a: a.data.title == "Time to brush teeth") finished
        && hasEventTrigger countdown "timer.finished"
        && hasEventTrigger countdown "timer.cancelled"
        && hasHomeAssistantStartTrigger countdown.trigger
        && hasActionCall start "rest_command.busy_bar_mirror_bedtime_draw"
        && hasInfix "home_assistant_mirror_bedtime" restCommands.busy_bar_mirror_bedtime_draw.payload
        && hasInfix "remaining_seconds" restCommands.busy_bar_mirror_bedtime_draw.payload
        && hasInfix "?application_name=home_assistant_mirror_bedtime" restCommands.busy_bar_mirror_bedtime_clear.url
        && hasStateTrigger busyBarBedtimeProgress "timer.mirror_bedtime" "idle"
        && hasInfix "timer.mirror_bedtime" (builtins.toJSON busyBarBedtimeProgress.condition);
      msg = "Mirror bedtime countdown must share a restored 12-minute deadline across both phones and a bounded BUSY Bar display, then clear and remind both phones";
    }
    {
      test =
        let
          tag = findAutomation "monica_nightstand_nfc_goodnight";
        in
        tag != null
        &&
          tag.trigger == {
            platform = "tag";
            tag_id = "a394c0fe-467f-4a3d-8060-c1158b74d689";
          }
        &&
          tag.condition == [
            {
              condition = "time";
              after = "20:00:00";
              before = "04:00:00";
            }
            {
              condition = "state";
              entity_id = "script.good_morning";
              state = "off";
            }
          ]
        && tag.mode == "single"
        && hasActionCallDeep tag.action "script.goodnight"
        && hasActionTarget tag.action "input_text.set_value" "input_text.monica_in_bed_at"
        && hasActionTarget tag.action "timer.cancel" "timer.mirror_bedtime";
      msg = "Monica's NFC tag must guard daytime/morning scans and support recording in bed before Good Night";
    }
    {
      test =
        let
          tag = findAutomation "phoebe_kibble_nfc_record_feeding";
          lastFed = haConfig.input_datetime.phoebe_last_fed or { };
        in
        tag != null
        &&
          tag.trigger == {
            platform = "tag";
            tag_id = [
              "729d23f5-3368-487e-bff0-3cf6a22cba29"
              "2e0ad6b4-069c-445a-a23f-4af99eccb21d"
            ];
          }
        && tag.mode == "queued"
        &&
          tag.action == [
            {
              action = "script.phoebe_record_food";
              data = {
                food = "kibble";
                cups = 0.25;
                scanner = "{{ trigger.event.data.get('device_id', '') }}";
              };
            }
          ]
        && (haConfig.script.phoebe_record_food.mode or null) == "queued"
        && (lastFed.has_date or false)
        && (lastFed.has_time or false)
        && !(lastFed ? initial);
      msg = "Both Phoebe kibble tags must queue 1/4 cup through the shared food recorder and preserve the restored cooldown";
    }
    {
      test = whiteNoiseWithBedtimeAudiobook != null;
      msg = "automation 'white_noise_with_bedtime_audiobook' missing";
    }
    {
      test =
        let
          triggers = toList (whiteNoiseWithBedtimeAudiobook.trigger or [ ]);
        in
        length triggers == 1
        && any (t: (t.platform or null) == "template" && (t."for" or null) == { minutes = 1; }) triggers;
      msg = "white_noise_with_bedtime_audiobook must require one continuous minute of its playback template";
    }
    {
      test =
        let
          conditions = toList (whiteNoiseWithBedtimeAudiobook.condition or [ ]);
        in
        hasStateCondition conditions "input_boolean.goodnight" "on"
        && hasStateCondition conditions "switch.eve_energy_20ebu4101" "off"
        && length conditions == 2;
      msg = "white_noise_with_bedtime_audiobook must gate on bedtime and an off outlet, not sleep_done or bed telemetry";
    }
    {
      test =
        hasActionCall (toList (whiteNoiseWithBedtimeAudiobook.action or [ ])) "switch.turn_on"
        && hasTargetEntity (toList (
          whiteNoiseWithBedtimeAudiobook.action or [ ]
        )) "switch.eve_energy_20ebu4101";
      msg = "white_noise_with_bedtime_audiobook must turn on the whitenoise machine";
    }
    {
      test = syncIphoneAlarm8sleep != null && (syncIphoneAlarm8sleep.initial_state or null) == false;
      msg = "automation 'sync_iphone_alarm_8sleep' should remain present but declaratively disabled until an iOS alarm source exists";
    }
    {
      test =
        plantGlowLightOn != null
        && (plantGlowLightOn.initial_state or false)
        && (plantGlowLightOn.trigger.at or null) == "08:00:00"
        && hasActionTarget plantGlowLightOn.action "switch.turn_on" [
          "switch.plant_glow_light"
          "switch.living_room_top_plant_light"
        ];
      msg = "plant lights must turn on at 8 AM and remain enabled across restarts";
    }
    {
      test =
        plantGlowLightOff != null
        && (plantGlowLightOff.initial_state or false)
        && (plantGlowLightOff.trigger.at or null) == "21:00:00"
        && hasActionTarget plantGlowLightOff.action "switch.turn_off" [
          "switch.plant_glow_light"
          "switch.living_room_top_plant_light"
        ];
      msg = "plant lights must turn off at 9 PM and remain enabled across restarts";
    }
    {
      test =
        tvOnScript != null
        && hasActionCall (toList (tvOnScript.sequence or [ ])) "media_player.turn_on"
        && hasTargetEntity (toList (tvOnScript.sequence or [ ])) "media_player.living_room"
        && !(hasTargetEntity (toList (tvOnScript.sequence or [ ])) "media_player.tv");
      msg = "script.tv_on must target Living Room Apple TV, not Cast media_player.tv";
    }
    {
      test =
        hasActionTarget haConfig.intent_script.PauseTv.action "media_player.media_pause"
          "media_player.living_room"
        &&
          hasActionTarget haConfig.intent_script.ResumeTv.action "media_player.media_play"
            "media_player.living_room";
      msg = "Voice TV playback must target the Living Room Apple TV, not the unavailable Cast TV";
    }
    {
      test =
        builtins.all
          (
            id:
            let
              automation = findAutomation id;
            in
            automation != null
            && (automation.trigger.entity_id or null) == "sensor.aranet4_bedroom_carbon_dioxide"
          )
          [
            "co2_elevated"
            "co2_poor"
            "co2_cleared"
          ];
      msg = "CO2 alerts must use the verified bedroom Aranet sensor, not a placeholder";
    }
    {
      test =
        let
          tvOnSequence = toList (tvOnScript.sequence or [ ]);
          tvOffSequence = toList (tvOffScript.sequence or [ ]);
          tvOffIfOnSequence = toList (tvOffIfOnScript.sequence or [ ]);
        in
        length tvOnSequence >= 3
        && hasActionTarget [ (head tvOnSequence) ] "remote.turn_on" "remote.living_room"
        && hasWaitForStateDeep tvOnSequence "remote.living_room" "on"
        && hasActionTarget [ (last tvOnSequence) ] "media_player.turn_on" "media_player.living_room"
        && hasActionTarget [ (head tvOffSequence) ] "media_player.turn_off" "media_player.living_room"
        && hasActionTarget [ (last tvOffSequence) ] "remote.turn_off" "remote.living_room"
        && hasActionTarget tvOffIfOnSequence "media_player.turn_off" "media_player.living_room"
        && hasActionTarget [ (last tvOffIfOnSequence) ] "remote.turn_off" "remote.living_room";
      msg = "TV scripts must reconnect before power-on and disconnect after power-off";
    }
    {
      test =
        dimAutomatedWallLamp != null
        && hasStateTrigger dimAutomatedWallLamp "light.essentials_a19_a60_5" "on"
        && hasTemplateConditionContaining (toList (
          dimAutomatedWallLamp.condition or [ ]
        )) "context.parent_id"
        && hasActionTarget (toList (
          dimAutomatedWallLamp.action or [ ]
        )) "light.turn_on" "light.essentials_a19_a60_5"
        && hasActionDataDeep (toList (dimAutomatedWallLamp.action or [ ])) "light.turn_on" "brightness" 64;
      msg = "automated Wall Lamp activations must dim it to 25% without changing manual turns";
    }
    {
      test =
        tvOnTurnsOffWallLamp != null
        && any (
          trigger:
          (trigger.platform or null) == "state"
          && (trigger.entity_id or null) == "media_player.living_room"
          && (trigger.from or null) == "off"
        ) (toList (tvOnTurnsOffWallLamp.trigger or [ ]))
        && hasActionTarget (toList (
          tvOnTurnsOffWallLamp.action or [ ]
        )) "light.turn_off" "light.essentials_a19_a60_5";
      msg = "TV power-on must turn off the Wall Lamp";
    }
    {
      test = sleepFocusOffEdmund != null;
      msg = "automation 'sleep_focus_off_stop_edmund' missing";
    }
    {
      test = sleepFocusOffMonica != null;
      msg = "automation 'sleep_focus_off_stop_monica' missing";
    }
    {
      test =
        hasActionTarget (toList sleepFocusOffEdmund.action) "switch.turn_off"
          "switch.edmund_s_eight_sleep_side_next_alarm"
        &&
          hasActionTarget (toList sleepFocusOffMonica.action) "switch.turn_off"
            "switch.monica_s_eight_sleep_side_next_alarm";
      msg = "Sleep Focus exit must cancel each person's verified Eight Sleep side alarm switch";
    }
    {
      test =
        sleepFocusOffEdmund != null
        && hasStateTriggerFrom sleepFocusOffEdmund "sensor.edmunds_iphone_focus_name" "Sleep"
        && sleepFocusOffMonica != null
        && hasStateTriggerFrom sleepFocusOffMonica "sensor.monicas_iphone_focus_name" "Sleep";
      msg = "Both Eight Sleep shutoff automations must use named Sleep Focus";
    }
    {
      test =
        edmundAwake != null
        && !(any (
          t:
          builtins.elem (t.entity_id or null) [
            "sensor.edmunds_iphone_focus_name"
            "binary_sensor.edmunds_iphone_focus"
          ]
        ) (toList (edmundAwake.trigger or [ ])));
      msg = "Focus changes must not mark Edmund awake and indirectly trigger Good Morning";
    }
    {
      test =
        sleepFocusOffEdmund != null
        && !(hasActionCall (toList (sleepFocusOffEdmund.action or [ ])) "eight_sleep.alarm_dismiss");
      msg = "sleep_focus_off_stop_edmund must not call unavailable eight_sleep.alarm_dismiss";
    }
    {
      test =
        sleepFocusOffMonica != null
        && !(hasActionCall (toList (sleepFocusOffMonica.action or [ ])) "eight_sleep.alarm_dismiss");
      msg = "sleep_focus_off_stop_monica must not call unavailable eight_sleep.alarm_dismiss";
    }
    {
      test = alDaytimeSleepCorrection != null;
      msg = "automation 'al_daytime_sleep_correction' missing";
    }
    {
      test =
        alSleepModeOff != null
        && hasStateCondition (toList (alSleepModeOff.condition or [ ])) "input_boolean.goodnight" "off";
      msg = "The 7 AM Adaptive Lighting cleanup must preserve sleep mode while Goodnight is on";
    }
    {
      test = entranceOccupancyNightLight != null;
      msg = "automation 'entrance_occupancy_night_light' missing";
    }
    {
      test =
        !(any (
          scene:
          let
            light = scene.entities."light.smart_night_light_w" or null;
          in
          light == "on" || (builtins.isAttrs light && (light.state or null) == "on")
        ) scenes);
      msg = "Scenes must leave entrance night-light activation to occupancy";
    }
    {
      test = frontDoorNightLights != null;
      msg = "automation 'front_door_night_lights' missing";
    }
    {
      test = hasStateTrigger frontDoorNightLights "binary_sensor.eve_door_20ebn9901_door" "on";
      msg = "front_door_night_lights must trigger when the front door opens";
    }
    {
      test = hasStateCondition (toList (frontDoorNightLights.condition or [ ])) "sun.sun" "below_horizon";
      msg = "front_door_night_lights must only run after dark";
    }
    {
      test = hasStateCondition (toList (
        frontDoorNightLights.condition or [ ]
      )) "input_boolean.goodnight" "off";
      msg = "front_door_night_lights must not wake the house after Good Night";
    }
    {
      test = hasActionTarget (toList (
        frontDoorNightLights.action or [ ]
      )) "light.turn_on" "light.living_room_couch_lamp";
      msg = "front_door_night_lights must turn on the couch lamp; entrance lighting belongs to occupancy";
    }
    {
      test = balconyOpensCouchLamp != null;
      msg = "automation 'balcony_opens_couch_lamp' missing";
    }
    {
      test = hasStateTrigger balconyOpensCouchLamp "binary_sensor.living_room_balcony_door" "on";
      msg = "balcony_opens_couch_lamp must trigger when the balcony door opens";
    }
    {
      test = hasActionTarget (toList (
        balconyOpensCouchLamp.action or [ ]
      )) "light.turn_on" "light.living_room_couch_lamp";
      msg = "balcony_opens_couch_lamp must turn on the couch lamp";
    }
    {
      test = hasStateCondition (toList (
        balconyOpensCouchLamp.condition or [ ]
      )) "input_boolean.goodnight" "on";
      msg = "balcony_opens_couch_lamp must only run after Good Night";
    }
    {
      test = hasStateCondition (toList (
        balconyOpensCouchLamp.condition or [ ]
      )) "light.living_room_couch_lamp" "off";
      msg = "balcony_opens_couch_lamp must preserve an already-on couch lamp";
    }
    {
      test = hasActionDataDeep (toList (
        balconyOpensCouchLamp.action or [ ]
      )) "light.turn_on" "brightness_pct" 10;
      msg = "balcony_opens_couch_lamp must use 10% brightness";
    }
    {
      test = hasWaitForStateDeep (toList (
        balconyOpensCouchLamp.action or [ ]
      )) "binary_sensor.living_room_balcony_door" "off";
      msg = "balcony_opens_couch_lamp must wait for the balcony door to close";
    }
    {
      test = hasActionTarget (toList (
        balconyOpensCouchLamp.action or [ ]
      )) "light.turn_off" "light.living_room_couch_lamp";
      msg = "balcony_opens_couch_lamp must turn the couch lamp back off";
    }
    {
      test = arrivalFlashWallLamp != null;
      msg = "automation 'arrival_flash_wall_lamp' missing";
    }
    {
      test = hasActionCall (toList (arrivalFlashWallLamp.action or [ ])) "scene.create";
      msg = "arrival_flash_wall_lamp must snapshot wall lamp state before flashing";
    }
    {
      test = hasActionVariable (toList (
        arrivalFlashWallLamp.action or [ ]
      )) "arrival_wall_lamp_previous_state";
      msg = "arrival_flash_wall_lamp must capture previous wall lamp state before flashing";
    }
    {
      test = hasActionCall (toList (arrivalFlashWallLamp.action or [ ])) "scene.turn_on";
      msg = "arrival_flash_wall_lamp must restore wall lamp state after flashing";
    }
    {
      test = hasActionCallDeep (toList (
        arrivalFlashWallLamp.action or [ ]
      )) "adaptive_lighting.set_manual_control";
      msg = "arrival_flash_wall_lamp must release Adaptive Lighting manual control after flashing";
    }
    {
      test = hasActionCallDeep (toList (arrivalFlashWallLamp.action or [ ])) "adaptive_lighting.apply";
      msg = "arrival_flash_wall_lamp must re-apply Adaptive Lighting after flashing";
    }
    {
      test = hasActionDataDeep (toList (
        arrivalFlashWallLamp.action or [ ]
      )) "adaptive_lighting.apply" "turn_on_lights" false;
      msg = "arrival_flash_wall_lamp must re-apply Adaptive Lighting without turning on an off lamp";
    }
    {
      test =
        (last (toList (arrivalFlashWallLamp.action or [ ]))).action or null == "adaptive_lighting.apply";
      msg = "arrival_flash_wall_lamp must finish by re-applying Adaptive Lighting";
    }
    {
      test = hasStateTrigger arrivalFlashWallLamp "person.edmund_miller" "Parking Lot";
      msg = "arrival_flash_wall_lamp must flash when Edmund enters Parking Lot";
    }
    {
      test = hasStateTrigger arrivalFlashWallLamp "person.moni" "Parking Lot";
      msg = "arrival_flash_wall_lamp must flash when Monica enters Parking Lot";
    }

    {
      test = windingDownScene != null;
      msg = "scene 'Winding Down' missing";
    }
    {
      test = getReadyForBedScene != null;
      msg = "scene 'Get Ready for Bed' missing";
    }
    {
      test = goodNightScene != null;
      msg = "scene 'Good Night' missing";
    }
    {
      test = inBedScene == null;
      msg = "scene 'In Bed' should be removed";
    }
    {
      test = sleepScene != null;
      msg = "scene 'Sleep' missing";
    }
    {
      test = goodMorningScene != null;
      msg = "scene 'Good Morning' missing";
    }
    {
      test = midMorningScene != null;
      msg = "scene 'Mid-morning' missing";
    }
    {
      test = sundownScene != null;
      msg = "scene 'Sundown' missing";
    }

    {
      test = hasTimePatternTrigger circadianSleepHomeostasis "/5";
      msg = "circadian_sleep_homeostasis must trigger every 5 minutes";
    }
    {
      test = hasTimeGuardDeep (toList (circadianSleepHomeostasis.condition or [ ])) "20:00:00";
      msg = "circadian_sleep_homeostasis missing 8 PM time guard";
    }
    {
      test = hasStateCondition (toList (
        circadianSleepHomeostasis.condition or [ ]
      )) "person.edmund_miller" "home";
      msg = "circadian_sleep_homeostasis missing Edmund home guard";
    }
    {
      test = hasHomeAssistantStartTrigger (toList (alDaytimeSleepCorrection.trigger or [ ]));
      msg = "al_daytime_sleep_correction missing homeassistant start trigger";
    }
    {
      test = hasActionCall (toList (entranceOccupancyNightLight.action or [ ])) "adaptive_lighting.apply";
      msg = "entrance_occupancy_night_light missing adaptive_lighting.apply action";
    }
    {
      test = hasStateCondition (toList (
        entranceOccupancyNightLight.condition or [ ]
      )) "light.smart_night_light_w" "off";
      msg = "entrance_occupancy_night_light must require the light to be off so returning motion preserves manual adjustments";
    }

    {
      test =
        let
          coverCfg = goodMorningScene.entities."cover.smartwings_window_covering" or null;
        in
        builtins.isAttrs coverCfg
        && (coverCfg.state or null) == "open"
        && (coverCfg.current_position or null) == 20;
      msg = "Good Morning scene cover.smartwings_window_covering must use state=open + current_position=20";
    }

    {
      test = (windingDownScene.entities."input_boolean.edmund_awake" or null) == "off";
      msg = "Winding Down scene doesn't reset edmund_awake to off";
    }
    {
      test = (windingDownScene.entities."input_boolean.monica_awake" or null) == "off";
      msg = "Winding Down scene doesn't reset monica_awake to off";
    }
    {
      test = (goodMorningScene.entities."input_boolean.edmund_awake" or null) == "off";
      msg = "Good Morning scene doesn't reset edmund_awake to off";
    }
    {
      test = (goodMorningScene.entities."input_boolean.monica_awake" or null) == "off";
      msg = "Good Morning scene doesn't reset monica_awake to off";
    }
    {
      test = (goodMorningScene.entities."input_text.sleep_schedule_key" or null) == "";
      msg = "Good Morning scene doesn't reset sleep_schedule_key";
    }
    {
      test = (goodMorningScene.entities."input_boolean.goodnight" or null) == "off";
      msg = "Good Morning scene doesn't turn off goodnight";
    }
    {
      test = (goodMorningScene.entities."switch.eve_energy_20ebu4101" or null) == "off";
      msg = "Good Morning scene doesn't turn off whitenoise";
    }
    {
      test = !(goodNightScene.entities ? "switch.eve_energy_20ebu4101");
      msg = "Good Night scene must not force whitenoise off (manual/automation owns it)";
    }
    {
      test = !(sleepScene.entities ? "switch.eve_energy_20ebu4101");
      msg = "Sleep scene must not force whitenoise off (manual/automation owns it)";
    }
    {
      test = (sleepScene.entities."switch.desk_monitor" or null) == "off";
      msg = "Sleep scene doesn't turn off switch.desk_monitor";
    }
    {
      test = (sleepScene.entities."switch.desk_pop" or null) == "off";
      msg = "Sleep scene doesn't turn off switch.desk_pop";
    }
    {
      test = (sleepScene.entities."switch.kitchen_dog_fountain" or null) == "off";
      msg = "Sleep scene doesn't turn off switch.kitchen_dog_fountain";
    }
    {
      test =
        (sleepScene.entities."switch.plant_glow_light" or null) == "off"
        && (sleepScene.entities."switch.living_room_top_plant_light" or null) == "off";
      msg = "Sleep scene must turn off both plant lights";
    }
    {
      test = (goodMorningScene.entities."switch.kitchen_dog_fountain" or null) == "on";
      msg = "Good Morning must restore the dog fountain after Sleep turns it off";
    }
    {
      test =
        (goodMorningScene.entities."switch.plant_glow_light" or null) == "on"
        && (goodMorningScene.entities."switch.living_room_top_plant_light" or null) == "on";
      msg = "Good Morning must restore both plant lights after Sleep turns them off";
    }
    {
      test = !(goodMorningScene.entities ? "switch.desk_monitor");
      msg = "Good Morning scene must not manage switch.desk_monitor directly";
    }
    {
      test = !(goodMorningScene.entities ? "switch.desk_pop");
      msg = "Good Morning scene must not manage switch.desk_pop directly";
    }
    {
      test =
        (goodMorningScript.mode or null) == "restart"
        &&
          goodMorningSequence == [
            {
              action = "scene.turn_on";
              target.entity_id = "scene.good_morning";
            }
            {
              parallel = [
                {
                  sequence = [
                    { delay = "00:10:00"; }
                    {
                      condition = "state";
                      entity_id = "input_boolean.goodnight";
                      state = "off";
                    }
                    {
                      action = "switch.turn_on";
                      target.entity_id = [
                        "switch.desk_monitor"
                        "switch.desk_pop"
                      ];
                    }
                  ];
                }
              ];
            }
          ];
      msg = "Manual Good Morning must apply the scene and guarded 10-minute desk timer";
    }
    {
      test =
        builtins.all
          (
            script:
            script != null
            && hasActionTarget (toList (script.sequence or [ ])) "script.turn_off" "script.good_morning"
          )
          [
            getReadyForBedScript
            goodNightScript
            sleepScript
          ];
      msg = "bedtime scripts must cancel a pending Good Morning desk timer";
    }
    {
      test =
        goodMorningIntent != null
        &&
          (goodMorningIntent.action or [ ]) == [
            {
              action = "script.turn_on";
              target.entity_id = "script.good_morning";
            }
          ];
      msg = "GoodMorning Assist intent must use script.good_morning so desk power is delayed";
    }
    {
      test =
        let
          cfg = windingDownScene.entities."light.essentials_a19_a60_5" or null;
        in
        builtins.isAttrs cfg
        && (cfg.state or null) == "on"
        && (cfg.brightness or null) == 115
        && (cfg.color_temp_kelvin or null) == 2700;
      msg = "Winding Down scene doesn't set wall lamp to reasonable low-light ambience";
    }
    {
      test =
        let
          sleepMode = "switch.adaptive_lighting_sleep_mode_living_space";
        in
        !(builtins.hasAttr sleepMode sleepScene.entities)
        && builtins.all (id: (sleepScene.entities.${id} or null) == "off") [
          "light.essentials_a19_a60_3"
          "light.essentials_a19_a60_4"
          "light.essentials_a19_a60_5"
        ]
        && hasActionTarget sleepScript.sequence "switch.turn_on" sleepMode;
      msg = "Sleep must turn off both nightstands and the wall lamp separately from Adaptive Lighting sleep mode";
    }
    {
      test = (goodMorningScene.entities."light.essentials_a19_a60_5" or null) == "on";
      msg = "Good Morning scene doesn't turn on wall lamp";
    }
    {
      test = (midMorningScene.entities."light.essentials_a19_a60_5" or null) == "off";
      msg = "Mid-morning scene doesn't turn off wall lamp";
    }
    {
      test =
        livingSpaceAdaptiveLighting != null
        && builtins.elem "light.essentials_a19_a60_5" (livingSpaceAdaptiveLighting.lights or [ ]);
      msg = "Living Space Adaptive Lighting must include wall lamp to avoid stale flash colors";
    }
    {
      test =
        livingSpaceAdaptiveLighting != null
        && builtins.elem "light.kitchen_trashcan" (livingSpaceAdaptiveLighting.lights or [ ])
        && builtins.elem "light.kitchen_dishwasher" (livingSpaceAdaptiveLighting.lights or [ ]);
      msg = "Living Space Adaptive Lighting must use the replacement kitchen Matter entities";
    }
    {
      test =
        let
          common = (findScene "Christmas Sundown").entities;
          lamp = brightness: {
            inherit brightness;
            state = "on";
          };
        in
        common == {
          "light.essentials_a19_a60_3" = lamp 48;
          "light.essentials_a19_a60_4" = lamp 48;
          "light.living_room_couch_lamp" = lamp 191;
          "light.nanoleaf_multicolor_hd_ls" = lamp 204;
          "cover.smartwings_window_covering" = "closed";
        }
        &&
          sundownScene.entities == common
          // {
            "light.kitchen_trashcan" = "on";
            "light.kitchen_dishwasher" = "on";
            "light.essentials_a19_a60_5" = "on";
          };
      msg = "Sundown must dim the lamps and close the blinds, adding kitchen and wall lights only outside Christmas";
    }
    {
      test = (haConfig.homeassistant.radius or null) == 30;
      msg = "Home zone radius must cover apartment GPS drift without overtaking the 33 m Parking Lot zone";
    }
    {
      test = climatePolicy != null;
      msg = "automation 'climate_policy' missing";
    }
    {
      test =
        applyEcobeeProfile != null
        && applyEcobeeTarget != null
        && hasActionCallDeep (toList (applyEcobeeProfile.sequence or [ ])) "select.select_option"
        && hasActionTarget (toList (applyEcobeeProfile.sequence or [ ])) "climate.set_hvac_mode" thermostats
        && hasInfix "button.main_floor_clear_hold" (builtins.toJSON applyEcobeeProfile)
        && hasInfix "button.master_suite_clear_hold" (builtins.toJSON applyEcobeeProfile)
        && countActionCallDeep (toList (applyEcobeeProfile.sequence or [ ])) "select.select_option" == 2
        && hasInfix "wait_template" (builtins.toJSON applyEcobeeProfile)
        && hasInfix "persistent_notification.create" (builtins.toJSON applyEcobeeProfile)
        && hasActionCallDeep (toList (applyEcobeeTarget.sequence or [ ])) "climate.set_temperature"
        && countActionCallDeep (toList (applyEcobeeTarget.sequence or [ ])) "climate.set_temperature" == 2
        && hasInfix "wait_template" (builtins.toJSON applyEcobeeTarget)
        && hasInfix "persistent_notification.create" (builtins.toJSON applyEcobeeTarget);
      msg = "climate policy must separate verified Ecobee profile transitions from exceptional raw targets";
    }
    {
      test =
        hasInfix "for_each" (builtins.toJSON applyEcobeeProfile)
        && hasInfix "repeat.item.selector" (builtins.toJSON applyEcobeeProfile)
        && hasInfix "repeat.item.clear_hold" (builtins.toJSON applyEcobeeProfile);
      msg = "Ecobee profile changes must serialize and verify each HomeKit thermostat independently";
    }
    {
      test =
        !hasInfix "states(repeat.item.selector) == profile" (builtins.toJSON applyEcobeeProfile)
        && hasInfix "state_attr(repeat.item.climate, 'temperature')" (builtins.toJSON applyEcobeeProfile);
      msg = "Ecobee profile verification must trust the thermostat target instead of stale HomeKit mode labels";
    }
    {
      test =
        countActionCallDeep (toList (applyEcobeeProfile.sequence or [ ])) "climate.set_temperature" == 2;
      msg = "Ecobee profile transitions must always send the exact target and retry once when cached HomeKit state looks correct";
    }
    {
      test =
        !hasTimePatternTrigger climatePolicy "/15"
        && climateHoldWatchdog == null
        && !(timers ? climate_policy_hold)
        && !hasStateAttributeTrigger climatePolicy thermostats "temperature" { seconds = 5; };
      msg = "profile-based climate control must not continuously enforce targets or run a hold watchdog";
    }
    {
      test =
        !(goodNightScene.entities ? "select.master_suite_current_mode")
        && !(sleepScene.entities ? "select.master_suite_current_mode")
        && !(goodMorningScene.entities ? "select.master_suite_current_mode");
      msg = "sleep scenes must not compete with the climate policy for Ecobee profile ownership";
    }
    {
      test =
        !(inputNumbers ? occupied_cooling_target)
        && !hasInfix "sensor.ercot_grid_status" applyClimatePolicyJson
        && !hasInfix "current_humidity" applyClimatePolicyJson;
      msg = "profile-based climate control must not apply hidden ERCOT or humidity target adjustments";
    }
    {
      test =
        hasStateTriggerForDuration climatePolicy
          [
            "person.edmund_miller"
            "person.moni"
          ]
          [
            "home"
            "unknown"
            "unavailable"
          ]
          { hours = 2; }
        && hasStateTriggerForDuration climatePolicy homeWifiSsids [
          "Aviato"
          "unknown"
          "unavailable"
        ] { hours = 2; }
        && hasInfix "states.person.edmund_miller.last_changed" applyClimatePolicyJson
        && hasInfix "states.person.moni.last_changed" applyClimatePolicyJson
        && hasInfix "states.sensor.edmunds_iphone_ssid.last_changed" applyClimatePolicyJson
        && hasInfix "states.sensor.monicas_iphone_ssid.last_changed" applyClimatePolicyJson
        && hasInfix "7200" applyClimatePolicyJson;
      msg = "climate policy must wait two hours after the latest GPS or home-WiFi transition before applying away cooling";
    }
    {
      test = applyClimatePolicy != null;
      msg = "script 'apply_climate_policy' missing";
    }
    {
      test =
        hasInfix "input_boolean.vacation_mode" applyClimatePolicyJson
        && hasInfix "timer.climate_manual_override" applyClimatePolicyJson
        && hasInfix "away_long_enough" applyClimatePolicyJson
        && hasInfix "input_boolean.goodnight" applyClimatePolicyJson
        && hasInfix "script.apply_ecobee_profile" applyClimatePolicyJson
        && hasInfix "script.apply_ecobee_target" applyClimatePolicyJson
        && hasInfix "temperature\":78" applyClimatePolicyJson;
      msg = "climate policy must resolve Vacation, manual override, Away, Sleep, and Home through one controller";
    }
    {
      test =
        hasStateTriggerIncluding climatePolicy "sensor.edmunds_iphone_ssid"
        && hasStateTriggerIncluding climatePolicy "sensor.monicas_iphone_ssid"
        && hasInfix "is_state('sensor.edmunds_iphone_ssid', 'Aviato')" applyClimatePolicyJson
        && hasInfix "is_state('sensor.monicas_iphone_ssid', 'Aviato')" applyClimatePolicyJson;
      msg = "climate policy must treat either phone on Aviato as occupied and re-evaluate WiFi transitions";
    }
    {
      test =
        hasInfix "expected_profile_temperature" applyClimatePolicyJson
        && hasInfix "76" applyClimatePolicyJson
        && hasInfix "72" applyClimatePolicyJson
        && !hasActionCallDeep (toList (applyClimatePolicy.sequence or [ ])) "climate.set_temperature";
      msg = "normal policy must select 72 F Home/Sleep and 76 F Away profiles instead of raw targets";
    }
    {
      test = hasActionTarget (toList (applyClimatePolicy.sequence or [ ])) "button.press" [
        "button.main_floor_clear_hold"
        "button.master_suite_clear_hold"
      ];
      msg = "apply_climate_policy must clear both holds on fallback";
    }
    {
      test =
        !(inputNumbers.climate_manual_override_target ? initial)
        && (activateClimateManualOverride.fields.temperature.default or null) == 74
        && (timers.climate_manual_override.duration or null) == "02:00:00";
      msg = "manual climate override must default to 74 F, persist its target across restarts, and expire after two hours";
    }
    {
      test =
        climateManualOverrideDetected != null
        && hasInfix "attribute\":\"temperature" (builtins.toJSON climateManualOverrideDetected)
        && hasInfix "context.parent_id" (builtins.toJSON climateManualOverrideDetected)
        && hasInfix "context.user_id" (builtins.toJSON climateManualOverrideDetected)
        && hasActionCall (toList (climateManualOverrideDetected.action or [ ])) "input_number.set_value"
        && hasActionCall (toList (climateManualOverrideDetected.action or [ ])) "timer.start"
        && hasActionCall (toList (
          climateManualOverrideDetected.action or [ ]
        )) "script.apply_climate_policy";
      msg = "authenticated HA thermostat target changes must activate one shared bounded manual override";
    }
    {
      test =
        activateClimateManualOverride != null
        && hasActionCall (toList (activateClimateManualOverride.sequence or [ ])) "input_number.set_value"
        && hasActionCall (toList (activateClimateManualOverride.sequence or [ ])) "timer.start"
        && hasActionCall (toList (
          activateClimateManualOverride.sequence or [ ]
        )) "script.apply_climate_policy"
        && hasInfix "timer.climate_manual_override" (builtins.toJSON applyClimatePolicy)
        && hasInfix "input_number.climate_manual_override_target" (builtins.toJSON applyClimatePolicy);
      msg = "explicit manual override must apply its target to both Ecobees without profile adjustment";
    }
    {
      test =
        climateManualOverrideFinished != null
        && hasInfix "timer.finished" (builtins.toJSON climateManualOverrideFinished)
        && hasInfix "timer.climate_manual_override" (builtins.toJSON climateManualOverrideFinished)
        && hasActionCall (toList (
          climateManualOverrideFinished.action or [ ]
        )) "script.apply_climate_policy";
      msg = "manual climate override expiry must resume the active comfort profile";
    }
    {
      test = climateDoorOpen != null && climateDoorClosed != null;
      msg = "front-door climate pause/resume automations missing";
    }
    {
      test = hasStateTrigger climateDoorOpen "binary_sensor.eve_door_20ebn9901_door" "on";
      msg = "front-door pause must trigger when the door opens";
    }
    {
      test =
        hasActionTarget climateDoorOpenActions "button.press" [
          "button.main_floor_clear_hold"
          "button.master_suite_clear_hold"
        ]
        && hasActionTarget climateDoorOpenActions "climate.set_hvac_mode" thermostats
        && !hasActionCall climateDoorOpenActions "timer.start";
      msg = "front-door pause must release both holds and stop HVAC without a watchdog";
    }
    {
      test = hasStateTrigger climateDoorClosed "binary_sensor.eve_door_20ebn9901_door" "off";
      msg = "front-door resume must trigger when the door closes";
    }
    {
      test = vacationEndPresence != null;
      msg = "automation 'vacation_end_presence' missing";
    }
    {
      test =
        !hasActionTarget vacationEndPresenceActions "button.press" [
          "button.main_floor_clear_hold"
          "button.master_suite_clear_hold"
        ]
        && hasActionCall vacationEndPresenceActions "script.apply_climate_policy";
      msg = "vacation end must delegate hold replacement to the profile controller";
    }
    {
      test = (scripts.cool_down or null) == null;
      msg = "legacy script.cool_down must stay removed";
    }
    {
      test = builtins.elem "smart_meter_texas" extraComponents;
      msg = "Smart Meter Texas component must be available for config-flow setup";
    }
    {
      test = builtins.elem "co2signal" extraComponents;
      msg = "Electricity Maps component must be available for config-flow setup";
    }
    {
      test = builtins.elem "mcp" extraComponents;
      msg = "Model Context Protocol client must be available for config-flow setup";
    }
    {
      test = builtins.elem "rest_command" extraComponents;
      msg = "REST command component must be available for BUSY Bar Canvas actions";
    }
  ];

  failures = filter (
    a: (!a.test && !(a.expectedFailure or false)) || (a.test && (a.expectedFailure or false))
  ) assertions;
  failureMessages = map (
    a: if a.expectedFailure or false then "  XPASS: ${a.msg}" else "  FAIL: ${a.msg}"
  ) failures;

  resultText =
    if failures == [ ] then
      "All ${toString (length assertions)} HA automation assertions passed."
    else
      concatStringsSep "\n" (
        [
          "${toString (length failures)}/${toString (length assertions)} assertions failed:"
        ]
        ++ failureMessages
      );
in
pkgs.runCommand "ha-automation-assertions"
  {
    passthru = { inherit assertions failures; };
  }
  ''
    ${
      if failures == [ ] then
        ''
          echo "${resultText}"
          mkdir -p $out
          echo "${resultText}" > $out/result
        ''
      else
        ''
          echo "${resultText}" >&2
          exit 1
        ''
    }
  ''
