pragma Singleton
import QtQuick

QtObject {
  property bool dark: Application.styleHints.colorScheme === Qt.Dark

  readonly property color window: dark ? "#14181d" : "#f3f5f7"
  readonly property color sidebar: dark ? "#101317" : "#e8ecf0"
  readonly property color surface: dark ? "#1c2229" : "#ffffff"
  readonly property color hover: dark ? "#252d36" : "#eef2f5"
  readonly property color border: dark ? "#323c47" : "#d5dbe1"
  readonly property color text: dark ? "#e6eaee" : "#1b2430"
  readonly property color muted: dark ? "#9aa6b2" : "#586472"
  readonly property color accent: dark ? "#56b4de" : "#0b6590"
  readonly property color accentText: dark ? "#0d1a22" : "#ffffff"
  readonly property color selected: dark ? "#1d3543" : "#d6e6ef"

  readonly property color good: dark ? "#6cc58c" : "#1d7043"
  readonly property color goodFill: dark ? "#1a3023" : "#e3f3e9"
  readonly property color warn: dark ? "#e0b050" : "#855400"
  readonly property color warnFill: dark ? "#352b15" : "#fbf0d9"
  readonly property color bad: dark ? "#f08a80" : "#b3261e"
  readonly property color badFill: dark ? "#3a1f1d" : "#fbe7e5"

  readonly property int radius: 8
  readonly property string mono: Qt.platform.os === "windows" ? "Consolas" : Qt.platform.os === "osx" ? "Menlo" : "monospace"
}
