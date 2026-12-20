import QtQuick 2.15
import QtQuick.Layouts 1.15
import org.kde.plasma.plasmoid 2.0
import org.kde.plasma.core 2.0 as PlasmaCore

Item {
    id: applet
    Plasmoid.backgroundHints: PlasmaCore.Types.NoBackground
    Plasmoid.preferredRepresentation: Plasmoid.fullRepresentation
    Plasmoid.fullRepresentation: Widget {
        panelOpacity: plasmoid.configuration.panelOpacity / 100.0
        showForecast: plasmoid.configuration.showForecast
    }
    Plasmoid.toolTipMainText: "Bing & Radar"
    Plasmoid.toolTipSubText: "Image du jour et précipitations"
}
