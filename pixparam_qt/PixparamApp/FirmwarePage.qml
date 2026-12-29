import QtQuick
import QtQuick.Layouts

PageFrame {
  id: root

  required property var controller

  signal embed(url firmware)
  signal write(url file)

  title: qsTr("Firmware file")
  subtitle: qsTr("Version, target board and embedded parameters of an .apj file. The file is only read.")

  FileField {
    label: qsTr("Firmware")
    firmware: true
    file: root.controller.file
    enabled: !root.controller.busy
    onPicked: file => root.controller.open(file)
  }

  Banner {
    visible: root.controller.error !== ""
    kind: "bad"
    title: qsTr("Could not finish")
    text: root.controller.error
  }

  Flow {
    Layout.fillWidth: true
    visible: root.controller.facts.length > 0
    spacing: 28

    Repeater {
      model: root.controller.facts

      Column {
        id: fact

        required property var modelData

        spacing: 2

        Text {
          text: fact.modelData.label
          color: Theme.muted
          font.pixelSize: 12
        }

        Text {
          text: fact.modelData.value
          color: Theme.text
          font.pixelSize: 15
          font.weight: Font.Medium
        }
      }
    }
  }

  Banner {
    visible: root.controller.savedFile.toString() !== ""
    kind: "good"
    title: qsTr("Parameters saved")
    text: decodeURIComponent(root.controller.savedFile.toString().split("/").pop())

    AppButton {
      text: qsTr("Write to a board")
      onClicked: root.write(root.controller.savedFile)
    }
  }

  ParameterTable {
    visible: root.controller.facts.length > 0
    model: root.controller.parameters
    noteTitle: ""
    emptyText: qsTr("This firmware has no embedded parameters")
  }

  Item {
    Layout.fillHeight: true
    visible: root.controller.facts.length === 0
  }

  RowLayout {
    Layout.fillWidth: true
    visible: root.controller.facts.length > 0
    spacing: 10

    Text {
      Layout.fillWidth: true
      text: root.controller.sources !== "" ? qsTr("Stored in %1. These are only the embedded defaults, not all parameters of a board.").arg(root.controller.sources) : ""
      color: Theme.muted
      font.pixelSize: 13
      wrapMode: Text.Wrap
    }

    AppButton {
      visible: root.controller.editable
      text: qsTr("Embed other parameters")
      onClicked: root.embed(root.controller.file)
    }

    AppButton {
      primary: true
      text: qsTr("Save parameters...")
      enabled: root.controller.parameters.total > 0
      onClicked: saveDialog.open()
    }
  }

  SaveDialog {
    id: saveDialog

    onAccepted: root.controller.save(selectedFile)
  }
}
