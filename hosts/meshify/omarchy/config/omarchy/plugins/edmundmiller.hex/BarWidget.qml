import QtQuick
import QtQuick.Effects
import Quickshell.Io
import qs.Ui

// Blood Hex publishes a generic microphone tray icon, so the bar shows its
// logo here instead and hides that tray item (shell.json omarchy.tray.hidden).
BarWidget {
  id: root
  moduleName: "edmundmiller.hex"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight
  // "" means Blood Hex is not answering; otherwise its control-socket mode.
  property string mode: ""
  readonly property bool active: mode !== "" && mode !== "hidden"

  function send(command) {
    return ["sh", "-c", "printf '%s\\n' \"$1\" | socat -t1 - \"UNIX-CONNECT:$HOME/.blood-hex/ctl.sock\"", "sh", command]
  }

  Process {
    id: status
    command: root.send("state")
    running: true
    property string seen: ""
    onStarted: seen = ""
    stdout: SplitParser {
      onRead: line => {
        const match = /^mode=(\S+)/.exec(line.trim())
        if (match) status.seen = match[1]
      }
    }
    onExited: root.mode = seen
  }

  Timer {
    interval: root.active ? 500 : 2000
    running: true
    repeat: true
    onTriggered: if (!status.running) status.running = true
  }

  Process {
    id: action
    onExited: status.running = true
  }

  BarIconButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    tooltipText: root.mode === "" ? "Blood Hex is not running" : "Blood Hex: click to dictate, right-click for settings"
    iconComponent: Component {
      Image {
        id: logo
        source: Qt.resolvedUrl("blood-hex.svg")
        width: button.iconSize
        height: button.iconSize
        sourceSize.width: Math.round(button.iconSize * 2)
        sourceSize.height: Math.round(button.iconSize * 2)
        fillMode: Image.PreserveAspectFit
        opacity: root.mode === "" ? 0.35 : 1
        // The bar sizes icons by the union of their children's bounds; the
        // core's padded effect item would otherwise shrink the icon to a dot.
        clip: true

        // 0 at rest; pulses between 0.35 and 1 while listening or transcribing.
        property real glow: 0
        SequentialAnimation on glow {
          running: root.active
          loops: Animation.Infinite
          onRunningChanged: if (!running) logo.glow = 0
          NumberAnimation { to: 1; duration: 800; easing.type: Easing.InOutSine }
          NumberAnimation { to: 0.35; duration: 800; easing.type: Easing.InOutSine }
        }

        // Whole-logo halo. The layer is not a child, so it can spill past the
        // outer ring without changing the bar's measured icon size.
        layer.enabled: glow > 0
        layer.effect: MultiEffect {
          brightness: logo.glow * 0.18
          shadowEnabled: true
          shadowColor: "#ff1a2e"
          shadowBlur: 1
          shadowOpacity: logo.glow * 0.78
          shadowScale: 1 + logo.glow * 0.22
          shadowHorizontalOffset: 0
          shadowVerticalOffset: 0
        }

        // The core brightens to a hot pink at the peak of each pulse.
        Image {
          id: core
          anchors.fill: parent
          source: Qt.resolvedUrl("blood-hex-core.svg")
          sourceSize: parent.sourceSize
          fillMode: Image.PreserveAspectFit
          layer.enabled: logo.glow > 0
          layer.effect: MultiEffect {
            brightness: logo.glow * 0.45
            shadowEnabled: true
            shadowColor: "#ff4a5a"
            shadowBlur: 1
            shadowOpacity: logo.glow * 0.78
            shadowScale: 1 + logo.glow * 0.6
            shadowHorizontalOffset: 0
            shadowVerticalOffset: 0
          }
        }
      }
    }
    onPressed: function(mouseButton) {
      if (action.running || root.mode === "") return
      action.command = mouseButton === Qt.RightButton
        ? root.send("settings")
        : ["omarchy-dictation", "toggle"]
      action.running = true
    }
  }
}
