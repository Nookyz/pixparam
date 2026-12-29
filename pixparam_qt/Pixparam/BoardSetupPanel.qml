import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts
import Pixparam.Backend

// Parameter reset, reboot and verification of a board that is already flashed
// with `firmware`. The previous parameters are not saved. The host application may set the properties below.
Pane {
  id: root

  property string port: ""
  property url firmware
  readonly property bool running: setup.state === "running"
  readonly property bool ready: !running && port !== "" && firmware.toString() !== ""

  signal completed(bool ok, string summary)

  // Ask for confirmation and start.
  function requestStart() {
    if (ready)
      confirmDialog.open();
  }

  implicitWidth: 520
  implicitHeight: 560

  Timer {
    interval: 1500
    repeat: true
    running: root.visible && !root.running
    triggeredOnStart: true
    onTriggered: setup.refreshPorts()
  }

  FileDialog {
    id: fileDialog

    nameFilters: [qsTr("ArduPilot firmware (*.apj)")]
    onAccepted: root.firmware = selectedFile
  }

  MessageDialog {
    id: confirmDialog

    title: qsTr("Reset board parameters?")
    text: qsTr("All parameters on %1 will be erased, including calibrations.").arg(root.port)
    informativeText: qsTr("No backup is saved, so they cannot be restored. Remove the propellers before you continue.")
    buttons: MessageDialog.Ok | MessageDialog.Cancel
    onButtonClicked: button => {
      if (button !== MessageDialog.Ok)
        return;
      logArea.clear();
      setup.start(root.port, root.firmware);
    }
  }

  ColumnLayout {
    anchors.fill: parent
    spacing: 12

    GridLayout {
      Layout.fillWidth: true
      columns: 2
      columnSpacing: 12
      enabled: !root.running

      Label {
        text: qsTr("Board")
      }

      ComboBox {
        id: portBox

        objectName: "portBox"
        Layout.fillWidth: true
        model: setup.ports
        textRole: "text"
        valueRole: "device"
        displayText: root.port !== "" ? (currentIndex >= 0 ? currentText : root.port) : qsTr("Select a port")
        currentIndex: setup.ports.findIndex(p => p.device === root.port)
        onActivated: index => root.port = setup.ports[index].device
      }

      Label {
        text: qsTr("Firmware")
      }

      RowLayout {
        Layout.fillWidth: true

        Label {
          Layout.fillWidth: true
          elide: Text.ElideMiddle
          text: root.firmware.toString() !== "" ? decodeURIComponent(root.firmware.toString().split("/").pop()) : qsTr("No file selected")
        }

        Button {
          text: qsTr("Browse...")
          onClicked: fileDialog.open()
        }
      }
    }

    Repeater {
      model: setup.stages

      RowLayout {
        id: stageRow

        required property int index
        required property string modelData
        readonly property bool current: setup.stage === index
        readonly property bool done: setup.stage > index || (current && setup.state === "success")
        readonly property bool failed: current && setup.state === "failure"

        Layout.fillWidth: true
        spacing: 8

        Label {
          Layout.preferredWidth: 18
          horizontalAlignment: Text.AlignHCenter
          text: stageRow.failed ? "\u2715" : stageRow.done ? "\u2713" : stageRow.current ? "\u25CF" : "\u25CB"
          color: stageRow.failed ? "#d03b3b" : stageRow.done ? "#2e9e5b" : palette.windowText
        }

        Label {
          Layout.preferredWidth: 150
          text: stageRow.modelData
          font.bold: stageRow.current
          opacity: stageRow.current || stageRow.done ? 1 : 0.6
        }

        ProgressBar {
          Layout.fillWidth: true
          visible: stageRow.current && root.running
          indeterminate: setup.progress === 0
          value: setup.progress
        }
      }
    }

    Label {
      objectName: "summaryLabel"
      Layout.fillWidth: true
      visible: text !== ""
      wrapMode: Text.WordWrap
      font.bold: true
      color: setup.state === "failure" ? "#d03b3b" : "#2e9e5b"
      text: setup.summary
    }

    Label {
      Layout.fillWidth: true
      visible: setup.state === "success"
      wrapMode: Text.WordWrap
      text: qsTr("Calibrations were erased. Calibrate the accelerometer, compass and RC before flying.")
    }

    ListView {
      Layout.fillWidth: true
      Layout.preferredHeight: Math.min(contentHeight, 120)
      visible: count > 0
      clip: true
      model: setup.problems

      delegate: Label {
        required property var modelData

        text: qsTr("%1: expected %2, on the board %3").arg(modelData.name).arg(modelData.expected).arg(modelData.actual)
      }
    }

    ScrollView {
      Layout.fillWidth: true
      Layout.fillHeight: true

      TextArea {
        id: logArea

        objectName: "logArea"
        readOnly: true
        wrapMode: TextEdit.Wrap
        placeholderText: qsTr("Log")
      }
    }

    RowLayout {
      Layout.fillWidth: true

      Item {
        Layout.fillWidth: true
      }

      Button {
        text: qsTr("Cancel")
        visible: root.running
        onClicked: setup.cancel()
      }

      Button {
        objectName: "startButton"
        text: qsTr("Apply embedded parameters")
        highlighted: true
        enabled: root.ready
        onClicked: root.requestStart()
      }
    }
  }

  BoardSetup {
    id: setup

    onLogged: text => logArea.append(text)
    onCompleted: (ok, summary) => {
      logArea.append(summary);
      root.completed(ok, summary);
    }
  }
}
