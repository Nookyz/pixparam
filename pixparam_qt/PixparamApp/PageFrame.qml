import QtQuick
import QtQuick.Layouts

// Common page frame: title, one-line explanation and content.
Item {
  id: root

  property string title
  property string subtitle
  default property alias content: body.data

  ColumnLayout {
    anchors.fill: parent
    anchors.margins: 28
    spacing: 18

    ColumnLayout {
      Layout.fillWidth: true
      spacing: 4

      Text {
        text: root.title
        color: Theme.text
        font.pixelSize: 24
        font.weight: Font.DemiBold
      }

      Text {
        Layout.fillWidth: true
        text: root.subtitle
        color: Theme.muted
        font.pixelSize: 14
        wrapMode: Text.Wrap
      }
    }

    ColumnLayout {
      id: body

      Layout.fillWidth: true
      Layout.fillHeight: true
      spacing: 14
    }
  }
}
