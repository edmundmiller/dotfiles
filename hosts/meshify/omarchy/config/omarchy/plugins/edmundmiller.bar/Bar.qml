import QtQuick
import Quickshell
import qs.plugins.bar as Stock

Stock.Bar {
  id: root

  readonly property var barScreens: {
    const asus = Quickshell.screens.filter(screen => screen.name === "DP-3")
    return asus.length ? asus : Quickshell.screens
  }

  // The stock bar creates its panels, background and drag previews separately.
  Component.onCompleted: {
    for (const child of root.data) {
      if (child instanceof Variants)
        child.model = Qt.binding(() => root.barScreens)
    }
  }
}
