import QtQuick
import QtQuick.Layouts

PageFrame {
  id: root

  signal go(string page)
  signal copySettings

  title: qsTr("What do you want to do?")
  subtitle: qsTr("Nothing is written to a board until you confirm it.")

  GridLayout {
    Layout.fillWidth: true
    Layout.fillHeight: true
    Layout.maximumHeight: 344
    columns: 2
    columnSpacing: 14
    rowSpacing: 14

    TaskCard {
      title: qsTr("Copy settings to another board")
      description: qsTr("Read both boards, review the differences and write them. Calibrations stay out.")
      onClicked: root.copySettings()
    }

    TaskCard {
      title: qsTr("Back up a board")
      description: qsTr("Read all parameters over USB and save them to a file.")
      onClicked: root.go("board")
    }

    TaskCard {
      title: qsTr("Look inside a firmware file")
      description: qsTr("See the version, the target board and the parameters embedded in an .apj.")
      onClicked: root.go("firmware")
    }

    TaskCard {
      title: qsTr("Finish a freshly flashed board")
      description: qsTr("Make the parameters embedded in the firmware active and check them.")
      onClicked: root.go("activate")
    }

    TaskCard {
      title: qsTr("Write a parameter file to a board")
      description: qsTr("Preview the changes, write them and read every value back.")
      onClicked: root.go("write")
    }

    TaskCard {
      title: qsTr("Check a board against a file")
      description: qsTr("Find parameters that are missing or have a different value.")
      onClicked: root.go("check")
    }
  }

  Item {
    Layout.fillHeight: true
  }
}
