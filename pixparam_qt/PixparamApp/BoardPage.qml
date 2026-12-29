import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

PageFrame {
  id: root

  required property var controller
  required property var ports
  property bool boardBusy: false

  // Guided copy: 0 - off, 1 - read the source board, 2 - read the target board
  property int copyStep: 0

  signal stopCopy
  signal useAsSource(url file)
  signal useAsTarget(url file)

  title: qsTr("Read a board")
  subtitle: qsTr("Reads all parameters over USB. Nothing on the board changes. Close Mission Planner and QGroundControl first.")

  Banner {
    visible: root.copyStep > 0
    title: root.copyStep === 1 ? qsTr("Step 1 of 3: the board to copy from") : qsTr("Step 2 of 3: the board to change")
    text: root.copyStep === 1 ? qsTr("Connect the configured board, read its parameters and save them to a file.") : qsTr("Unplug the first board and connect the second one. Read its parameters and save them to another file.")

    AppButton {
      text: qsTr("Leave guide")
      onClicked: root.stopCopy()
    }
  }

  RowLayout {
    Layout.fillWidth: true
    spacing: 10

    PortField {
      ports: root.ports
      enabled: !root.controller.busy
    }

    AppButton {
      Layout.alignment: Qt.AlignBottom
      Layout.preferredHeight: 46
      primary: !root.controller.busy
      text: root.controller.busy ? qsTr("Cancel") : qsTr("Read parameters")
      enabled: root.controller.busy || (root.ports.current !== "" && !root.boardBusy)
      onClicked: root.controller.busy ? root.controller.cancel() : root.controller.read(root.ports.current)
    }
  }

  ProgressBar {
    Layout.fillWidth: true
    visible: root.controller.busy
    indeterminate: root.controller.progress === 0
    value: root.controller.progress
  }

  Banner {
    visible: root.controller.error !== ""
    kind: "bad"
    title: qsTr("Could not finish")
    text: root.controller.error
  }

  Banner {
    visible: root.controller.savedFile.toString() !== "" && root.copyStep === 0
    kind: "good"
    title: qsTr("Saved")
    text: qsTr("To copy settings between boards, use this file as one side of the comparison.")

    AppButton {
      text: qsTr("Copy from this board")
      onClicked: root.useAsSource(root.controller.savedFile)
    }

    AppButton {
      text: qsTr("Copy to this board")
      onClicked: root.useAsTarget(root.controller.savedFile)
    }
  }

  ParameterTable {
    visible: root.controller.title !== ""
    model: root.controller.parameters
  }

  Item {
    Layout.fillHeight: true
    visible: root.controller.title === ""
  }

  RowLayout {
    Layout.fillWidth: true
    visible: root.controller.title !== ""

    Text {
      Layout.fillWidth: true
      text: root.controller.title
      color: Theme.muted
      font.pixelSize: 13
    }

    AppButton {
      primary: true
      text: qsTr("Save to a file...")
      onClicked: saveDialog.open()
    }
  }

  SaveDialog {
    id: saveDialog

    onAccepted: root.controller.save(selectedFile)
  }
}
