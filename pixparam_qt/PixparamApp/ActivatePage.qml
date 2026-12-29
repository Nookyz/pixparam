import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs
import QtQuick.Layouts

PageFrame {
  id: root

  required property var setup
  required property var ports
  property url firmware
  property bool boardBusy: false
  readonly property bool running: setup.state === "running"

  title: qsTr("Finish flashing")
  subtitle: qsTr("Values saved on a board override those embedded in its firmware. This resets the board so that the embedded ones take effect, then checks them.")

  MessageDialog {
    id: confirmDialog

    title: qsTr("Reset the board?")
    text: qsTr("All parameters on %1 will be erased, including calibrations.").arg(root.ports.current)
    informativeText: qsTr("A backup is saved first. Remove the propellers before you continue.")
    buttons: MessageDialog.Ok | MessageDialog.Cancel
    onButtonClicked: button => {
      if (button === MessageDialog.Ok)
        setup.start(root.ports.current, root.firmware);
    }
  }

  RowLayout {
    Layout.fillWidth: true
    spacing: 14
    enabled: !root.running

    FileField {
      Layout.preferredWidth: 1
      label: qsTr("Firmware that is on the board")
      firmware: true
      file: root.firmware
      onPicked: file => root.firmware = file
    }

    PortField {
      Layout.preferredWidth: 1
      ports: root.ports
    }
  }

  Banner {
    visible: setup.state === "idle"
    kind: "warn"
    title: qsTr("This erases calibrations")
    text: qsTr("Flash the firmware with your usual tool first. Afterwards calibrate the accelerometer, compass and RC again.")
  }

  Banner {
    visible: setup.state === "success" || setup.state === "failure"
    kind: setup.state === "success" ? "good" : "bad"
    title: setup.state === "success" ? qsTr("The embedded parameters are active") : qsTr("Could not finish")
    text: setup.summary + (setup.state === "success" ? "\n" + qsTr("Calibrate the accelerometer, compass and RC before flying.") : "")
  }

  Column {
    Layout.fillWidth: true
    visible: setup.stage >= 0
    spacing: 10

    Repeater {
      model: setup.stages

      Row {
        id: stage

        required property int index
        required property string modelData
        readonly property bool current: setup.stage === index
        readonly property bool done: setup.stage > index || (current && setup.state === "success")
        readonly property bool failed: current && setup.state === "failure"

        spacing: 12

        Rectangle {
          width: 24
          height: 24
          radius: 12
          color: stage.failed ? Theme.bad : stage.done ? Theme.good : stage.current ? Theme.accent : "transparent"
          border.width: stage.failed || stage.done || stage.current ? 0 : 1
          border.color: Theme.muted

          Text {
            anchors.centerIn: parent
            text: stage.failed ? "\u2715" : stage.done ? "\u2713" : stage.index + 1
            color: stage.failed || stage.done || stage.current ? Theme.accentText : Theme.muted
            font.pixelSize: 12
            font.bold: true
          }
        }

        Text {
          width: 160
          height: 24
          verticalAlignment: Text.AlignVCenter
          text: stage.modelData
          color: stage.current || stage.done ? Theme.text : Theme.muted
          font.pixelSize: 14
          font.weight: stage.current ? Font.DemiBold : Font.Normal
        }

        ProgressBar {
          width: 260
          anchors.verticalCenter: parent.verticalCenter
          visible: stage.current && root.running
          indeterminate: setup.progress === 0
          value: setup.progress
        }
      }
    }
  }

  ListView {
    Layout.fillWidth: true
    Layout.fillHeight: true
    clip: true
    model: setup.problems

    delegate: Text {
      required property var modelData

      height: 26
      text: qsTr("%1: expected %2, on the board %3").arg(modelData.name).arg(modelData.expected).arg(modelData.actual)
      color: Theme.text
      font.pixelSize: 13
    }
  }

  RowLayout {
    Layout.fillWidth: true

    Item {
      Layout.fillWidth: true
    }

    AppButton {
      visible: root.running
      text: qsTr("Cancel")
      onClicked: setup.cancel()
    }

    AppButton {
      visible: !root.running
      primary: true
      text: qsTr("Reset and check...")
      enabled: root.firmware.toString() !== "" && root.ports.current !== "" && !root.boardBusy
      onClicked: confirmDialog.open()
    }
  }
}
