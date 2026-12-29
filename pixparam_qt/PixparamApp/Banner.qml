import QtQuick
import QtQuick.Layouts

// Colored message with optional buttons placed on the right.
Rectangle {
  id: root

  property string kind: "info" // info, good, warn, bad
  property string title
  property string text
  default property alias actions: buttons.data

  readonly property color tone: kind === "good" ? Theme.good : kind === "warn" ? Theme.warn : kind === "bad" ? Theme.bad : Theme.accent

  Layout.fillWidth: true
  implicitHeight: row.implicitHeight + 24
  radius: Theme.radius
  color: kind === "good" ? Theme.goodFill : kind === "warn" ? Theme.warnFill : kind === "bad" ? Theme.badFill : Theme.selected

  RowLayout {
    id: row

    anchors.fill: parent
    anchors.margins: 12
    anchors.leftMargin: 16
    spacing: 12

    ColumnLayout {
      Layout.fillWidth: true
      spacing: 3

      Text {
        Layout.fillWidth: true
        visible: text !== ""
        text: root.title
        color: root.tone
        font.pixelSize: 15
        font.weight: Font.DemiBold
        wrapMode: Text.Wrap
      }

      Text {
        Layout.fillWidth: true
        visible: text !== ""
        text: root.text
        color: Theme.text
        font.pixelSize: 13
        lineHeight: 1.2
        wrapMode: Text.Wrap
      }
    }

    RowLayout {
      id: buttons

      spacing: 8
    }
  }
}
