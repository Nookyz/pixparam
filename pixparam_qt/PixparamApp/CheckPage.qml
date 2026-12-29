import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

PageFrame {
  id: root

  required property var controller
  required property var ports
  property url expected
  property url actual
  property bool boardBusy: false
  readonly property bool useBoard: boardOption.checked

  title: qsTr("Check")
  subtitle: qsTr("Make sure that every parameter from a file has the same value on a board. Nothing is written.")

  FileField {
    label: qsTr("Expected values")
    file: root.expected
    enabled: !root.controller.busy
    onPicked: file => {
      root.expected = file;
      root.controller.clear();
    }
  }

  RowLayout {
    spacing: 18
    enabled: !root.controller.busy

    AppRadioButton {
      id: boardOption

      checked: true
      text: qsTr("Compare with a connected board")
      onToggled: root.controller.clear()
    }

    AppRadioButton {
      text: qsTr("Compare with a saved file")
      onToggled: root.controller.clear()
    }
  }

  PortField {
    visible: root.useBoard
    ports: root.ports
    enabled: !root.controller.busy
  }

  FileField {
    visible: !root.useBoard
    label: qsTr("Parameters read from the board")
    file: root.actual
    enabled: !root.controller.busy
    onPicked: file => {
      root.actual = file;
      root.controller.clear();
    }
  }

  ProgressBar {
    Layout.fillWidth: true
    visible: root.controller.busy
    indeterminate: root.controller.progress === 0
    value: root.controller.progress
  }

  Banner {
    visible: root.controller.error !== "" || root.controller.summary !== ""
    kind: root.controller.error !== "" || !root.controller.ok ? "bad" : "good"
    title: root.controller.error !== "" ? qsTr("Could not check") : root.controller.summary
    text: root.controller.error
  }

  ParameterTable {
    visible: root.controller.parameters.total > 0
    model: root.controller.parameters
    beforeTitle: qsTr("Expected")
    afterTitle: qsTr("On the board")
  }

  Item {
    Layout.fillHeight: true
    visible: root.controller.parameters.total === 0
  }

  RowLayout {
    Layout.fillWidth: true

    Item {
      Layout.fillWidth: true
    }

    AppButton {
      visible: root.controller.busy
      text: qsTr("Cancel")
      onClicked: root.controller.cancel()
    }

    AppButton {
      objectName: "startCheck"
      visible: !root.controller.busy
      primary: true
      text: qsTr("Check")
      enabled: root.expected.toString() !== "" && (root.useBoard ? root.ports.current !== "" && !root.boardBusy : root.actual.toString() !== "")
      onClicked: root.useBoard ? root.controller.checkBoard(root.expected, root.ports.current) : root.controller.checkFile(root.expected, root.actual)
    }
  }
}
