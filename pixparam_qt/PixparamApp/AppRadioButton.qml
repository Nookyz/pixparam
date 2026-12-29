import QtQuick
import QtQuick.Controls.Basic

RadioButton {
  id: control

  padding: 0
  spacing: 10
  implicitHeight: 24
  font.pixelSize: 14

  indicator: Rectangle {
    y: (control.height - height) / 2
    width: 18
    height: 18
    radius: 9
    color: Theme.surface
    border.width: control.checked ? 5 : control.visualFocus ? 2 : 1
    border.color: control.checked || control.visualFocus ? Theme.accent : Theme.muted
  }

  contentItem: Text {
    leftPadding: 18 + control.spacing
    text: control.text
    font: control.font
    color: Theme.text
    verticalAlignment: Text.AlignVCenter
  }
}
