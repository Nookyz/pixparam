import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

AbstractButton {
  id: control

  property string title
  property string description

  Layout.fillWidth: true
  Layout.preferredWidth: 1
  Layout.fillHeight: true
  Layout.maximumHeight: 105
  padding: 16
  Accessible.name: title

  contentItem: ColumnLayout {
    spacing: 6

    Text {
      Layout.fillWidth: true
      text: control.title
      color: Theme.text
      font.pixelSize: 16
      font.weight: Font.DemiBold
      wrapMode: Text.Wrap
    }

    Text {
      Layout.fillWidth: true
      Layout.fillHeight: true
      text: control.description
      color: Theme.muted
      font.pixelSize: 13
      lineHeight: 1.2
      wrapMode: Text.Wrap
    }
  }

  background: Rectangle {
    radius: Theme.radius
    color: control.hovered ? Theme.hover : Theme.surface
    border.width: control.visualFocus ? 2 : 1
    border.color: control.visualFocus || control.hovered ? Theme.accent : Theme.border
  }

  HoverHandler {
    cursorShape: Qt.PointingHandCursor
  }
}
