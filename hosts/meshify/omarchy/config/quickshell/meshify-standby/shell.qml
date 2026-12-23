import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

ShellRoot {
  // Observe input even when an application stops the normal idle timer.
  IdleMonitor {
    id: input
    timeout: 150
    respectInhibitors: false
    onIsIdleChanged: heartbeat.restart()
  }

  Timer {
    id: heartbeat
    running: true
    repeat: true
    triggeredOnStart: true
    interval: 60000
    onTriggered: {
      if (!sample.running) {
        sample.idle = input.isIdle
        sample.running = true
      }
    }
  }

  Process {
    id: sample
    property bool idle: false
    command: ["/usr/bin/timeout", "-v", "12s", Quickshell.env("HOME") + "/.local/bin/meshify-idle-check",
              "--observe", idle ? "idle" : "active"]
    stdout: SplitParser { onRead: data => console.log(data) }
    onExited: (code, status) => {
      if (code !== 0) console.warn("Standby observation failed:", code)
      if (idle !== input.isIdle) heartbeat.restart()
    }
  }
}
