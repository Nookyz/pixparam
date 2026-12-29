import QtQuick
import QtQuick.Controls.Basic

Button {
  id: control

  property bool primary: false

  leftPadding: 16
  rightPadding: 16
  topPadding: 9
  bottomPadding: 9
  opacity: enabled ? 1 : 0.45

  contentItem: Text {
    text: control.text
    font.pixelSize: 14
    font.weight: control.primary ? Font.DemiBold : Font.Normal
    color: control.primary ? Theme.accentText : Theme.text
    horizontalAlignment: Text.AlignHCenter
    verticalAlignment: Text.AlignVCenter
  }

  background: Rectangle {
    radius: Theme.radius
    color: control.primary ? (control.down ? Qt.darker(Theme.accent, 1.2) : control.hovered ? Qt.lighter(Theme.accent, 1.12) : Theme.accent) : (control.hovered || control.down ? Theme.hover : Theme.surface)
    border.width: control.visualFocus ? 2 : control.primary ? 0 : 1
    border.color: control.visualFocus ? Theme.text : Theme.border
  }

  HoverHandler {
    cursorShape: Qt.PointingHandCursor
  }
}
