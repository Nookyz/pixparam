import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

PageFrame {
  id: root

  required property var controller
  property url firmware
  property url file

  signal write(url file)

  title: qsTr("Embed in firmware")
  subtitle: qsTr("Creates a new .apj with your parameters as defaults. The original file does not change.")

  onFirmwareChanged: if (firmware.toString() !== "")
    controller.inspect(firmware)

  RowLayout {
    Layout.fillWidth: true
    spacing: 14
    enabled: !root.controller.busy

    FileField {
      Layout.preferredWidth: 1
      label: qsTr("Original firmware")
      firmware: true
      file: root.firmware
      onPicked: file => root.firmware = file
    }

    FileField {
      Layout.preferredWidth: 1
      label: qsTr("Parameters to embed")
      file: root.file
      onPicked: file => root.file = file
    }
  }

  Banner {
    visible: root.controller.problem === "no-area"
    kind: "warn"
    title: qsTr("Parameters cannot be embedded in this firmware")
    text: qsTr("It was built without the parameter area. Write the parameters to the board instead, or build the firmware at custom.ardupilot.org with \"Enable apj_tool parameter area\".")

    AppButton {
      text: qsTr("Write to a board")
      onClicked: root.write(root.file)
    }
  }

  Banner {
    visible: root.controller.problem === "crc"
    kind: "warn"
    title: qsTr("The firmware checksum is wrong")
    text: qsTr("The file is damaged or was edited by another program. Use the original file if you can.")

    AppCheckBox {
      id: acceptCrc

      text: qsTr("Use it anyway")
    }
  }

  Banner {
    visible: root.controller.error !== ""
    kind: "bad"
    title: qsTr("The firmware was not created")
    text: root.controller.error
  }

  Banner {
    visible: root.controller.output.toString() !== ""
    kind: "good"
    title: qsTr("Firmware created and verified")
    text: root.controller.summary + "\n" + qsTr("Next: flash it, then use \"Finish flashing\" so that the embedded values replace those saved on the board.")
  }

  ParameterTable {
    visible: root.controller.output.toString() !== ""
    model: root.controller.parameters
    beforeTitle: qsTr("Embedded before")
    afterTitle: qsTr("Embedded now")
  }

  Item {
    Layout.fillHeight: true
    visible: root.controller.output.toString() === ""
  }

  RowLayout {
    Layout.fillWidth: true

    Item {
      Layout.fillWidth: true
    }

    AppButton {
      primary: true
      text: qsTr("Create firmware...")
      enabled: !root.controller.busy && root.firmware.toString() !== "" && root.file.toString() !== "" && (root.controller.problem === "" || (root.controller.problem === "crc" && acceptCrc.checked))
      onClicked: saveDialog.open()
    }
  }

  SaveDialog {
    id: saveDialog

    firmware: true
    onAccepted: root.controller.build(root.firmware, root.file, selectedFile, acceptCrc.checked)
  }
}
