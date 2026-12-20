import QtQuick
import QtQuick.Layouts
import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore

PlasmoidItem {
    id: applet
    Plasmoid.backgroundHints: PlasmaCore.Types.NoBackground
    preferredRepresentation: fullRepresentation
    fullRepresentation: Widget {
        panelOpacity: Plasmoid.configuration.panelOpacity / 100.0
        showForecast: Plasmoid.configuration.showForecast
    }
    toolTipMainText: "Bing & Radar"
    toolTipSubText: "Image du jour et précipitations"
}
