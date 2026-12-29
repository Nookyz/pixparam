import QtQuick
import QtQuick.Controls.Basic

CheckBox {
  id: control

  padding: 0
  spacing: 10
  implicitHeight: 24
  implicitWidth: text === "" ? 18 : 18 + spacing + label.implicitWidth
  font.pixelSize: 14

  indicator: Rectangle {
    y: (control.height - height) / 2
    width: 18
    height: 18
    radius: 4
    color: control.checked ? Theme.accent : Theme.surface
    border.width: control.visualFocus ? 2 : 1
    border.color: control.visualFocus ? Theme.text : control.checked ? Theme.accent : Theme.muted

    Text {
      anchors.centerIn: parent
      visible: control.checked
      text: "\u2713"
      color: Theme.accentText
      font.pixelSize: 13
      font.bold: true
    }
  }

  contentItem: Text {
    id: label

    leftPadding: control.text === "" ? 0 : 18 + control.spacing
    text: control.text
    font: control.font
    color: Theme.text
    verticalAlignment: Text.AlignVCenter
  }
}
