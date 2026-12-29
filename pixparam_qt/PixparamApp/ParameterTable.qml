import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Searchable list of parameters.
Rectangle {
  id: root

  required property var model // ParameterModel
  property string beforeTitle // empty: no such column
  property string afterTitle: qsTr("Value")
  property string noteTitle
  property bool checkable: false
  property string emptyText: qsTr("Nothing here")
  readonly property int valueWidth: 130

  Layout.fillWidth: true
  Layout.fillHeight: true
  Layout.minimumHeight: 120
  radius: Theme.radius
  color: Theme.surface
  border.width: 1
  border.color: Theme.border

  component Cell: Text {
    color: Theme.text
    font.pixelSize: 13
    elide: Text.ElideRight
    verticalAlignment: Text.AlignVCenter
  }

  component HeaderCell: Cell {
    color: Theme.muted
    font.pixelSize: 12
    font.weight: Font.DemiBold
  }

  ColumnLayout {
    anchors.fill: parent
    anchors.margins: 1
    spacing: 0

    RowLayout {
      Layout.fillWidth: true
      Layout.margins: 10
      spacing: 12

      TextField {
        id: search

        Layout.fillWidth: true
        Layout.maximumWidth: 320
        implicitHeight: 34
        leftPadding: 12
        placeholderText: qsTr("Search by name")
        placeholderTextColor: Theme.muted
        color: Theme.text
        font.pixelSize: 13
        text: root.model.query
        onTextEdited: root.model.query = text
        Keys.onEscapePressed: root.model.query = ""

        background: Rectangle {
          radius: 6
          color: Theme.window
          border.width: search.activeFocus ? 2 : 1
          border.color: search.activeFocus ? Theme.accent : Theme.border
        }
      }

      Item {
        Layout.fillWidth: true
      }

      Text {
        text: qsTr("%n parameter(s)", "", root.model.count).replace("(s)", root.model.count === 1 ? "" : "s")
        color: Theme.muted
        font.pixelSize: 13
      }
    }

    RowLayout {
      Layout.fillWidth: true
      Layout.leftMargin: 14
      Layout.rightMargin: 14
      Layout.preferredHeight: 28
      spacing: 12

      AppCheckBox {
        visible: root.checkable
        checked: root.model.allSelected
        Accessible.name: qsTr("Select all shown")
        onToggled: {
          root.model.selectVisible(checked);
          checked = Qt.binding(() => root.model.allSelected);
        }
      }

      HeaderCell {
        Layout.preferredWidth: 190
        text: qsTr("Parameter")
      }

      HeaderCell {
        Layout.preferredWidth: root.valueWidth
        visible: root.beforeTitle !== ""
        text: root.beforeTitle
      }

      HeaderCell {
        Layout.preferredWidth: root.valueWidth
        visible: root.afterTitle !== ""
        text: root.afterTitle
      }

      HeaderCell {
        Layout.fillWidth: true
        text: root.noteTitle
      }
    }

    Rectangle {
      Layout.fillWidth: true
      implicitHeight: 1
      color: Theme.border
    }

    ListView {
      id: list

      Layout.fillWidth: true
      Layout.fillHeight: true
      clip: true
      model: root.model
      boundsBehavior: Flickable.StopAtBounds
      ScrollBar.vertical: ScrollBar {}

      delegate: Rectangle {
        id: line

        required property int index
        required property string p_name
        required property string p_before
        required property string p_after
        required property string p_note
        required property bool p_warning
        required property bool p_selected

        width: ListView.view.width
        height: 32
        color: rowHover.hovered ? Theme.hover : "transparent"

        HoverHandler {
          id: rowHover
        }

        RowLayout {
          anchors.fill: parent
          anchors.leftMargin: 14
          anchors.rightMargin: 14
          spacing: 12

          AppCheckBox {
            visible: root.checkable
            checked: line.p_selected
            Accessible.name: line.p_name
            onToggled: {
              root.model.setSelected(line.index, checked);
              checked = Qt.binding(() => line.p_selected);
            }
          }

          Cell {
            Layout.preferredWidth: 190
            text: line.p_name
            font.family: Theme.mono
            opacity: root.checkable && !line.p_selected ? 0.5 : 1
          }

          Cell {
            Layout.preferredWidth: root.valueWidth
            visible: root.beforeTitle !== ""
            text: line.p_before === "" ? "\u2013" : line.p_before
            color: Theme.muted
          }

          Cell {
            Layout.preferredWidth: root.valueWidth
            visible: root.afterTitle !== ""
            text: line.p_after === "" ? "\u2013" : line.p_after
            font.weight: root.beforeTitle !== "" ? Font.DemiBold : Font.Normal
          }

          Cell {
            Layout.fillWidth: true
            text: line.p_note
            color: line.p_warning ? Theme.warn : Theme.muted
          }
        }
      }

      Text {
        anchors.centerIn: parent
        visible: list.count === 0
        text: root.model.query !== "" ? qsTr("No parameter matches \"%1\"").arg(root.model.query) : root.emptyText
        color: Theme.muted
        font.pixelSize: 14
      }
    }
  }
}
