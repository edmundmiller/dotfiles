import QtQuick
import Quickshell.Io
import qs.Ui

BarWidget {
  id: root
  moduleName: "edmundmiller.tinytype"
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight
  property string stateName: ""

  Process {
    id: status
    command: ["systemctl", "--user", "is-active", "tinytype.service"]
    running: true
    stdout: SplitParser { onRead: line => root.stateName = line.trim() }
  }

  Timer {
    interval: 5000
    running: true
    repeat: true
    onTriggered: status.running = true
  }

  Process {
    id: action
    onExited: status.running = true
  }

  BarIconButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    text: root.stateName === "failed" ? "T!" : "Tt"
    dimmed: root.stateName !== "active" && root.stateName !== "failed"
    tooltipText: root.stateName === "active" ? "TinyType: click to pause, right-click to undo"
      : root.stateName === "failed" ? "TinyType failed to start. Click to retry."
      : "TinyType: click to enable offline autocorrect"
    onPressed: function(mouseButton) {
      if (action.running || !root.stateName) return
      const active = root.stateName === "active"
      const undo = mouseButton === Qt.RightButton
      if (undo && !active) return
      action.command = ["systemctl", "--user"].concat(undo
        ? ["kill", "--kill-whom=main", "--signal=USR1"]
        : [active ? "stop" : "start"]).concat(["tinytype.service"])
      action.running = true
    }
  }
}
