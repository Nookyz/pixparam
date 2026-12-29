import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

PageFrame {
  id: root

  required property var controller
  readonly property var tabs: [
    {
      group: "changed",
      text: qsTr("Different"),
      hint: qsTr("Both boards have these parameters, with different values.")
    },
    {
      group: "added",
      text: qsTr("Missing on target"),
      hint: qsTr("Usually these appear on the target after a feature is enabled.")
    },
    {
      group: "excluded",
      text: qsTr("Left out"),
      hint: qsTr("Calibrations, sensor IDs and counters belong to one board and are not copied.")
    },
    {
      group: "removed",
      text: qsTr("Only on target"),
      hint: qsTr("There is nothing to copy for these. They stay as they are.")
    }
  ]
  property int tab: 0

  signal write(url file)
  signal embed(url file)

  title: qsTr("Compare")
  subtitle: qsTr("Find what to change on one board to make it work like another. Choose two parameter files.")

  onTabChanged: controller.parameters.group = tabs[tab].group
  Component.onCompleted: controller.parameters.group = tabs[tab].group

  RowLayout {
    Layout.fillWidth: true
    spacing: 14

    FileField {
      Layout.preferredWidth: 1
      label: qsTr("Copy from (the configured board)")
      file: root.controller.source
      onPicked: file => root.controller.source = file
    }

    FileField {
      Layout.preferredWidth: 1
      label: qsTr("Copy to (the board to change)")
      file: root.controller.target
      onPicked: file => root.controller.target = file
    }
  }

  Banner {
    visible: root.controller.error !== ""
    kind: "bad"
    title: qsTr("Could not compare")
    text: root.controller.error
  }

  Banner {
    visible: root.controller.savedFile.toString() !== ""
    kind: "good"
    title: qsTr("Difference saved")
    text: decodeURIComponent(root.controller.savedFile.toString().split("/").pop())

    AppButton {
      text: qsTr("Embed in firmware")
      onClicked: root.embed(root.controller.savedFile)
    }

    AppButton {
      primary: true
      text: qsTr("Write to a board")
      onClicked: root.write(root.controller.savedFile)
    }
  }

  ColumnLayout {
    Layout.fillWidth: true
    visible: root.controller.compared
    spacing: 8

    RowLayout {
      Layout.fillWidth: true
      spacing: 4

      Repeater {
        model: root.tabs

        AbstractButton {
          id: tabButton

          required property int index
          required property var modelData
          readonly property bool current: root.tab === index

          objectName: "tab_" + modelData.group
          padding: 9
          leftPadding: 13
          rightPadding: 13
          text: modelData.text + "  " + root.controller.counts[modelData.group]
          onClicked: root.tab = index

          contentItem: Text {
            text: tabButton.text
            color: tabButton.current ? Theme.accent : Theme.text
            font.pixelSize: 14
            font.weight: tabButton.current ? Font.DemiBold : Font.Normal
          }

          background: Rectangle {
            radius: Theme.radius
            color: tabButton.current ? Theme.selected : tabButton.hovered ? Theme.hover : "transparent"
            border.width: tabButton.visualFocus ? 2 : 0
            border.color: Theme.accent
          }
        }
      }
    }

    Text {
      Layout.fillWidth: true
      text: root.tabs[root.tab].hint
      color: Theme.muted
      font.pixelSize: 13
      wrapMode: Text.Wrap
    }
  }

  ParameterTable {
    visible: root.controller.compared
    model: root.controller.parameters
    checkable: root.tab < 2
    beforeTitle: qsTr("On target now")
    afterTitle: qsTr("On source")
    noteTitle: root.tab === 2 ? qsTr("Reason") : root.tab < 2 ? qsTr("Take care") : ""
    emptyText: qsTr("No parameters in this group")
  }

  Item {
    Layout.fillHeight: true
    visible: !root.controller.compared
  }

  RowLayout {
    Layout.fillWidth: true
    visible: root.controller.compared
    spacing: 10

    AppCheckBox {
      id: rules

      checked: root.controller.useRules
      text: qsTr("Leave out calibrations and sensor IDs")
      onToggled: root.controller.useRules = checked
    }

    Text {
      Layout.fillWidth: true
      visible: !rules.checked
      text: qsTr("Calibrations of another board make flying unsafe.")
      color: Theme.warn
      font.pixelSize: 13
      wrapMode: Text.Wrap
    }

    Item {
      Layout.fillWidth: rules.checked
    }

    AppButton {
      objectName: "saveDifference"
      primary: true
      text: qsTr("Save %1 selected...").arg(root.controller.selected)
      enabled: root.controller.selected > 0
      onClicked: saveDialog.open()
    }
  }

  SaveDialog {
    id: saveDialog

    onAccepted: root.controller.save(selectedFile)
  }
}
