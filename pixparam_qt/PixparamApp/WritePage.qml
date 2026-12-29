import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

PageFrame {
  id: root

  required property var controller
  required property var ports
  property url file
  property bool boardBusy: false
  readonly property string step: controller.state
  readonly property bool finished: step === "done" || step === "failed"

  title: qsTr("Write to a board")
  subtitle: qsTr("A backup is saved first, then you review the changes. Each written value is read back.")

  Connections {
    target: root.controller

    function onLogged(text) {
      log.append(text);
    }
  }

  RowLayout {
    Layout.fillWidth: true
    spacing: 14
    enabled: !root.controller.busy

    FileField {
      Layout.preferredWidth: 1
      label: qsTr("Parameters to write")
      file: root.file
      onPicked: file => {
        root.file = file;
        root.controller.reset();
      }
    }

    PortField {
      Layout.preferredWidth: 1
      ports: root.ports
    }
  }

  // --- reading ---

  ColumnLayout {
    Layout.fillWidth: true
    visible: root.step === "reading" || root.step === "writing"
    spacing: 8

    Text {
      text: root.step === "reading" ? qsTr("Reading the board and saving a backup...") : qsTr("Writing. Do not unplug the board...")
      color: Theme.text
      font.pixelSize: 14
    }

    ProgressBar {
      Layout.fillWidth: true
      indeterminate: root.controller.progress === 0
      value: root.controller.progress
    }
  }

  // --- waiting for a reboot ---

  Banner {
    visible: root.step === "reboot"
    kind: "warn"
    title: qsTr("Restart the board to continue")
    text: qsTr("Some parameters appear only after a restart. Unplug USB and the battery, connect them again and wait about 10 seconds.") + (root.controller.hint !== "" ? "\n\n" + qsTr("Last attempt: %1").arg(root.controller.hint) : "")

    AppButton {
      text: qsTr("Stop here")
      onClicked: root.controller.answer(false)
    }

    AppButton {
      objectName: "rebootDone"
      primary: true
      text: qsTr("The board is on")
      onClicked: root.controller.answer(true)
    }
  }

  // --- result ---

  Banner {
    visible: root.finished
    kind: root.step === "done" ? "good" : "bad"
    title: root.step === "done" ? qsTr("Done") : qsTr("Not everything was applied")
    text: root.controller.summary + (root.step === "done" && root.controller.undoFile.toString() !== "" ? "\n" + qsTr("Restart the board once more, then check it against the same file.") : "")

    AppButton {
      text: qsTr("Open backups")
      onClicked: Qt.openUrlExternally(root.controller.backupFolder)
    }

    AppButton {
      visible: root.controller.undoFile.toString() !== ""
      text: qsTr("Undo...")
      onClicked: {
        root.file = root.controller.undoFile;
        root.controller.reset();
      }
    }
  }

  // --- review ---

  Text {
    visible: root.step === "review"
    text: qsTr("These values will change on the board:")
    color: Theme.text
    font.pixelSize: 15
    font.weight: Font.DemiBold
  }

  ParameterTable {
    visible: root.step === "review" || (root.finished && root.controller.parameters.total > 0)
    model: root.controller.parameters
    beforeTitle: root.step === "review" ? qsTr("On the board now") : qsTr("Expected")
    afterTitle: root.step === "review" ? qsTr("New value") : qsTr("On the board")
    noteTitle: root.step === "review" ? qsTr("Take care") : ""
  }

  ScrollView {
    Layout.fillWidth: true
    Layout.fillHeight: true
    visible: log.length > 0 && !(root.step === "review" || root.step === "idle" || (root.finished && root.controller.parameters.total > 0))

    TextArea {
      id: log

      readOnly: true
      color: Theme.muted
      font.family: Theme.mono
      font.pixelSize: 12
      wrapMode: TextEdit.Wrap

      background: Rectangle {
        radius: Theme.radius
        color: Theme.surface
        border.color: Theme.border
      }
    }
  }

  Item {
    Layout.fillHeight: true
    visible: root.step === "idle"
  }

  RowLayout {
    Layout.fillWidth: true
    spacing: 10

    AppCheckBox {
      id: safe

      visible: root.step === "review"
      text: qsTr("The propellers are removed")
    }

    Item {
      Layout.fillWidth: true
    }

    AppButton {
      visible: root.step === "reading" || root.step === "review"
      text: qsTr("Cancel")
      onClicked: root.step === "review" ? root.controller.answer(false) : root.controller.cancel()
    }

    AppButton {
      objectName: "confirmWrite"
      visible: root.step === "review"
      primary: true
      enabled: safe.checked
      text: root.controller.parameters.total === 1 ? qsTr("Write 1 parameter") : qsTr("Write %1 parameters").arg(root.controller.parameters.total)
      onClicked: root.controller.answer(true)
    }

    AppButton {
      objectName: "startWrite"
      visible: !root.controller.busy
      primary: true
      enabled: root.file.toString() !== "" && root.ports.current !== "" && !root.boardBusy
      text: qsTr("Read the board and preview")
      onClicked: {
        log.clear();
        safe.checked = false;
        root.controller.start(root.file, root.ports.current);
      }
    }
  }
}
