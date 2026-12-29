import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

// Port chooser. All pages share one list of ports and one selected port.
ColumnLayout {
  id: root

  required property var ports
  property string label: qsTr("Board")

  Layout.fillWidth: true
  spacing: 6
  opacity: enabled ? 1 : 0.6

  Text {
    text: root.label
    color: Theme.text
    font.pixelSize: 13
    font.weight: Font.DemiBold
  }

  ComboBox {
    id: box

    Layout.fillWidth: true
    implicitHeight: 46
    leftPadding: 14
    font.pixelSize: 14
    model: root.ports.items
    textRole: "device"
    valueRole: "device"
    currentIndex: root.ports.items.findIndex(p => p.device === root.ports.current)
    displayText: root.ports.current !== "" ? root.ports.current : count > 0 ? qsTr("Select a port") : qsTr("Connect a board by USB")
    onActivated: index => root.ports.current = root.ports.items[index].device

    contentItem: Text {
      text: box.displayText
      color: root.ports.current !== "" ? Theme.text : Theme.muted
      font: box.font
      verticalAlignment: Text.AlignVCenter
      elide: Text.ElideMiddle
    }

    background: Rectangle {
      radius: Theme.radius
      color: box.hovered ? Theme.hover : Theme.surface
      border.width: box.visualFocus ? 2 : 1
      border.color: box.visualFocus ? Theme.accent : Theme.border
    }

    delegate: ItemDelegate {
      id: portItem

      required property var modelData
      required property int index

      width: ListView.view.width
      highlighted: box.highlightedIndex === index

      contentItem: Column {
        Text {
          width: parent.width
          text: portItem.modelData.device
          color: Theme.text
          font.pixelSize: 14
          elide: Text.ElideMiddle
        }

        Text {
          width: parent.width
          text: portItem.modelData.text
          color: Theme.muted
          font.pixelSize: 12
          elide: Text.ElideRight
        }
      }

      background: Rectangle {
        color: portItem.highlighted ? Theme.selected : "transparent"
      }
    }
  }
}
