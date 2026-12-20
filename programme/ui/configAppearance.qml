import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

Item {
    id: page
    property alias cfg_panelOpacity: opacitySlider.value
    property alias cfg_showForecast: forecastCheck.checked
    implicitWidth: 380
    implicitHeight: 150
    ColumnLayout {
        anchors.fill: parent; anchors.margins: 14; spacing: 14
        Label { text: "Opacité de l'encart" }
        RowLayout {
            Layout.fillWidth: true
            Slider { id: opacitySlider; from: 55; to: 100; stepSize: 1; value: 55; Layout.fillWidth: true }
            Label { text: Math.round(opacitySlider.value) + " %" }
        }
        CheckBox { id: forecastCheck; checked: true; text: "Afficher les prévisions sur 3 jours" }
        Item { Layout.fillHeight: true }
    }
}
