import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs
import QtQuick.Layouts

// File chooser that also accepts a dropped file.
ColumnLayout {
  id: root

  property string label
  property string placeholder: qsTr("Drop a file here or choose one")
  property bool firmware: false
  property url file
  readonly property bool filled: file.toString() !== ""

  signal picked(url file)

  function describe(url) {
    return decodeURIComponent(url.toString().split("/").pop());
  }

  Layout.fillWidth: true
  spacing: 6
  opacity: enabled ? 1 : 0.6

  Text {
    text: root.label
    color: Theme.text
    font.pixelSize: 13
    font.weight: Font.DemiBold
  }

  Rectangle {
    Layout.fillWidth: true
    implicitHeight: 46
    radius: Theme.radius
    color: drop.containsDrag ? Theme.selected : Theme.surface
    border.width: drop.containsDrag ? 2 : 1
    border.color: drop.containsDrag ? Theme.accent : Theme.border

    RowLayout {
      anchors.fill: parent
      anchors.leftMargin: 14
      anchors.rightMargin: 5
      spacing: 8

      Text {
        id: nameText

        Layout.fillWidth: true
        text: root.filled ? root.describe(root.file) : root.placeholder
        color: root.filled ? Theme.text : Theme.muted
        font.pixelSize: 14
        elide: Text.ElideMiddle

        HoverHandler {
          id: nameHover
        }

        ToolTip.visible: nameHover.hovered && root.filled
        ToolTip.delay: 600
        ToolTip.text: decodeURIComponent(root.file.toString().replace(/^file:\/\//, ""))
      }

      AppButton {
        text: root.filled ? qsTr("Change") : qsTr("Choose")
        topPadding: 7
        bottomPadding: 7
        onClicked: dialog.open()
      }
    }

    DropArea {
      id: drop

      anchors.fill: parent
      keys: ["text/uri-list"]
      onDropped: event => {
        if (event.urls.length > 0)
          root.picked(event.urls[0]);
      }
    }
  }

  FileDialog {
    id: dialog

    title: root.label
    nameFilters: root.firmware ? [qsTr("ArduPilot firmware (*.apj)")] : [qsTr("Parameter files (*.param *.params *.parm *.txt)"), qsTr("All files (*)")]
    onAccepted: root.picked(selectedFile)
  }
}
