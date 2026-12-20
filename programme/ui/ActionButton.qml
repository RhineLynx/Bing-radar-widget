import QtQuick 2.15
import QtQuick.Controls 2.15

Button {
    id: control
    property string glyph: ""
    property string hint: ""
    property bool subtle: false
    implicitWidth: 34
    implicitHeight: 34
    padding: 0
    hoverEnabled: true
    opacity: enabled ? 1.0 : 0.45
    Accessible.name: hint
    ToolTip.visible: hovered && hint.length > 0
    ToolTip.text: hint
    ToolTip.delay: 450
    contentItem: Text {
        text: control.glyph
        color: control.subtle ? "#9aaebc" : "#edf6ff"
        font.pixelSize: 21
        font.weight: Font.Medium
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
    }
    background: Rectangle {
        radius: 8
        color: control.down ? "#345c76" : control.hovered ? "#304a5e" : control.subtle ? "transparent" : "#24435a"
        border.color: control.activeFocus ? "#87cffb" : "transparent"
        border.width: 1
    }
}
