import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs
import QtQuick.Layouts

ApplicationWindow {
  id: window

  // Set from Python, see app.py
  required property var ports
  required property var board
  required property var compare
  required property var writer
  required property var check
  required property var firmware
  required property var embed
  required property var setup

  property string page: "start"
  property int copyStep: 0
  property bool forceClose: false
  readonly property bool boardBusy: board.busy || window.writer.busy || check.busy || setup.state === "running"
  readonly property var pageOrder: ["start", "board", "compare", "write", "check", "firmware", "embed", "activate"]

  width: 1080
  height: 720
  minimumWidth: 900
  minimumHeight: 620
  visible: true
  title: "pixparam"
  color: Theme.window
  font.pixelSize: 14

  palette.window: Theme.window
  palette.windowText: Theme.text
  palette.base: Theme.surface
  palette.text: Theme.text
  palette.button: Theme.surface
  palette.buttonText: Theme.text
  palette.mid: Theme.muted
  palette.midlight: Theme.hover
  palette.light: Theme.hover
  palette.dark: Theme.accent
  palette.highlight: Theme.accent
  palette.highlightedText: Theme.accentText
  palette.toolTipBase: Theme.surface
  palette.toolTipText: Theme.text

  onClosing: close => {
    if (boardBusy && !forceClose) {
      close.accepted = false;
      closeDialog.open();
    }
  }

  MessageDialog {
    id: closeDialog

    title: qsTr("Quit now?")
    text: qsTr("The program is still working with the board.")
    informativeText: qsTr("If you quit, the board may keep only a part of the new values. Backups are already saved.")
    buttons: MessageDialog.Close | MessageDialog.Cancel
    onButtonClicked: button => {
      if (button === MessageDialog.Close) {
        window.forceClose = true;
        window.close();
      }
    }
  }

  Timer {
    interval: 1500
    repeat: true
    running: !window.boardBusy
    triggeredOnStart: true
    onTriggered: window.ports.refresh()
  }

  Connections {
    target: window.board

    function onSavedTo(file) {
      if (window.copyStep === 1) {
        window.compare.source = file;
        window.copyStep = 2;
      } else if (window.copyStep === 2) {
        window.compare.target = file;
        window.copyStep = 0;
        window.page = "compare";
      }
    }
  }

  function openWrite(file) {
    if (!window.writer.busy) {
      writePage.file = file;
      window.writer.reset();
    }
    page = "write";
  }

  RowLayout {
    anchors.fill: parent
    spacing: 0

    Rectangle {
      Layout.fillHeight: true
      Layout.preferredWidth: 208
      color: Theme.sidebar

      ColumnLayout {
        anchors.fill: parent
        anchors.margins: 12
        anchors.topMargin: 20
        spacing: 2

        Text {
          Layout.leftMargin: 12
          Layout.bottomMargin: 14
          text: "pixparam"
          color: Theme.text
          font.pixelSize: 18
          font.weight: Font.DemiBold
        }

        Repeater {
          model: [
            {
              page: "start",
              text: qsTr("Start")
            },
            {
              section: qsTr("Board")
            },
            {
              page: "board",
              text: qsTr("Read a board")
            },
            {
              page: "compare",
              text: qsTr("Compare")
            },
            {
              page: "write",
              text: qsTr("Write to a board")
            },
            {
              page: "check",
              text: qsTr("Check")
            },
            {
              section: qsTr("Firmware")
            },
            {
              page: "firmware",
              text: qsTr("Firmware file")
            },
            {
              page: "embed",
              text: qsTr("Embed in firmware")
            },
            {
              page: "activate",
              text: qsTr("Finish flashing")
            }
          ]

          ColumnLayout {
            id: entry

            required property var modelData

            Layout.fillWidth: true
            spacing: 0

            Text {
              Layout.leftMargin: 12
              Layout.topMargin: 16
              Layout.bottomMargin: 4
              visible: entry.modelData.section !== undefined
              text: entry.modelData.section ?? ""
              color: Theme.muted
              font.pixelSize: 12
            }

            NavButton {
              objectName: "nav_" + (entry.modelData.page ?? "")
              visible: entry.modelData.page !== undefined
              text: entry.modelData.text ?? ""
              current: window.page === entry.modelData.page
              onClicked: window.page = entry.modelData.page
            }
          }
        }

        Item {
          Layout.fillHeight: true
        }

        RowLayout {
          Layout.leftMargin: 12
          Layout.bottomMargin: 6
          spacing: 8

          Rectangle {
            implicitWidth: 8
            implicitHeight: 8
            radius: 4
            color: window.boardBusy ? Theme.warn : window.ports.items.length > 0 ? Theme.good : Theme.muted
          }

          Text {
            text: window.boardBusy ? qsTr("Working with the board") : window.ports.items.length > 0 ? qsTr("USB device connected") : qsTr("No board connected")
            color: Theme.muted
            font.pixelSize: 12
          }
        }
      }
    }

    StackLayout {
      Layout.fillWidth: true
      Layout.fillHeight: true
      currentIndex: window.pageOrder.indexOf(window.page)

      StartPage {
        onGo: page => window.page = page
        onCopySettings: {
          window.copyStep = 1;
          window.page = "board";
        }
      }

      BoardPage {
        controller: window.board
        ports: window.ports
        boardBusy: window.boardBusy
        copyStep: window.copyStep
        onStopCopy: window.copyStep = 0
        onUseAsSource: file => {
          window.compare.source = file;
          window.page = "compare";
        }
        onUseAsTarget: file => {
          window.compare.target = file;
          window.page = "compare";
        }
      }

      ComparePage {
        controller: window.compare
        onWrite: file => window.openWrite(file)
        onEmbed: file => {
          embedPage.file = file;
          window.page = "embed";
        }
      }

      WritePage {
        id: writePage

        controller: window.writer
        ports: window.ports
        boardBusy: window.boardBusy
      }

      CheckPage {
        controller: window.check
        ports: window.ports
        boardBusy: window.boardBusy
      }

      FirmwarePage {
        controller: window.firmware
        onWrite: file => window.openWrite(file)
        onEmbed: file => {
          embedPage.firmware = file;
          window.page = "embed";
        }
      }

      EmbedPage {
        id: embedPage

        controller: window.embed
        onWrite: file => window.openWrite(file)
      }

      ActivatePage {
        setup: window.setup

        ports: window.ports
        boardBusy: window.boardBusy
      }
    }
  }
}
