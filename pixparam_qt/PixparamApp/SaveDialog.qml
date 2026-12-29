import QtQuick.Dialogs

FileDialog {
  property bool firmware: false

  fileMode: FileDialog.SaveFile
  defaultSuffix: firmware ? "apj" : "param"
  nameFilters: firmware ? [qsTr("ArduPilot firmware (*.apj)")] : [qsTr("Parameter files (*.param)")]
}
