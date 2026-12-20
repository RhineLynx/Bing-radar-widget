import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 1.15

Item {
    id: root
    implicitWidth: 390
    implicitHeight: 790
    Layout.preferredWidth: implicitWidth
    Layout.preferredHeight: implicitHeight
    Layout.minimumWidth: 320
    Layout.minimumHeight: 665
    property real panelOpacity: 0.55
    property bool showForecast: true
    readonly property string endpoint: "http://127.0.0.1:17844"
    readonly property color foreground: "#edf5fa"
    readonly property color secondary: "#b3c2cd"
    readonly property color muted: "#8d9fae"
    readonly property color accent: "#79ccff"
    property var snapshot: ({})
    readonly property var wallpaper: snapshot.wallpaper || ({})
    readonly property var location: snapshot.location || ({})
    readonly property var weather: location.resolved ? (snapshot.weather || ({})) : ({})
    readonly property var radar: location.resolved ? (snapshot.radar || ({})) : ({})
    readonly property var errors: snapshot.errors || ({})
    readonly property var frames: radar.frames || []
    property int frameIndex: 0
    property bool animating: false
    property bool connecting: true
    property bool online: false
    property bool busy: false
    property string refreshMessage: ""
    property string downloadMessage: ""
    property bool downloading: false
    property bool downloadSucceeded: false
    property int refreshSequence: 0
    property bool requestPending: false
    property real nowSeconds: Date.now() / 1000
    readonly property var currentFrame: frames.length > frameIndex && frameIndex >= 0 ? frames[frameIndex] : null

    LocalSettings { id: local }
    function media(path) {
        if (typeof path !== "string" || !/^\/media\/(wallpaper-[0-9a-f]{16}\.jpg|map-[0-9a-f]{12}\.png|radar-[0-9]+-[0-9a-f]{12}\.png)$/.test(path)) return ""
        return local.mediaDirectory + "/" + path.substring(7)
    }
    function finite(value) { return typeof value === "number" && isFinite(value) }
    function degree(value) { return finite(value) ? Math.round(value) + "°" : "—" }
    function hhmm(stamp) {
        if (!finite(stamp)) return "—"
        return Qt.formatTime(new Date(stamp * 1000), "HH:mm")
    }
    function frameTime(frame) { return frame && frame.local_time ? frame.local_time : (frame ? hhmm(frame.time) : "—") }
    function dayName(index, date) {
        if (index === 0) return "Aujourd'hui"
        if (index === 1) return "Demain"
        if (typeof date !== "string") return "Après-demain"
        return ["Dim.", "Lun.", "Mar.", "Mer.", "Jeu.", "Ven.", "Sam."][new Date(date + "T12:00:00").getDay()] || "Après-demain"
    }
    function sourceOld(stamp, maximum) { return !finite(stamp) || nowSeconds - stamp > maximum }
    function refreshState() {
        if (busy) return
        busy = true
        var oldIndex = frameIndex
        var old = currentFrame ? currentFrame.time : null
        var wasLatest = frames.length === 0 || oldIndex === frames.length - 1
        var xhr = new XMLHttpRequest()
        var serial = ++refreshSequence
        xhr.onreadystatechange = function() {
            if (xhr.readyState !== XMLHttpRequest.DONE || serial !== refreshSequence) return
            busy = false
            connecting = false
            if (xhr.status !== 200) { online = false; return }
            try {
                var next = JSON.parse(xhr.responseText)
                if (next.schema !== 1) { online = false; return }
                var newFrames = (next.radar && next.radar.frames) || []
                // Preserve the selected historical frame across automatic updates.
                var newIndex = Math.max(0, newFrames.length - 1)
                if ((animating || !wasLatest) && old !== null) {
                    for (var i = 0; i < newFrames.length; ++i) {
                        if (newFrames[i].time === old) { newIndex = i; break }
                    }
                }
                // Change slider range before setting the selected frame; Qt clamps values to its current range.
                // Avoid recreating images on every poll when the state is unchanged.
                if (JSON.stringify(snapshot) !== JSON.stringify(next)) snapshot = next
                frameIndex = newIndex
                if (frames.length < 2) animating = false
                online = true
            } catch (e) { online = false }
        }
        xhr.open("GET", endpoint + "/state", true)
        xhr.setRequestHeader("X-Bing-Radar-Token", local.token)
        xhr.send()
        watchdog.restart()
    }
    function forceRefresh() {
        if (requestPending) return
        requestPending = true
        refreshMessage = "Actualisation…"
        var xhr = new XMLHttpRequest()
        xhr.onreadystatechange = function() {
            if (xhr.readyState !== XMLHttpRequest.DONE) return
            requestPending = false
            if (xhr.status === 202) refreshMessage = "Actualisation demandée"
            else if (xhr.status === 200) refreshMessage = "Actualisation récente"
            else refreshMessage = "Service local indisponible"
            messageTimer.restart()
            refreshState()
        }
        xhr.open("POST", endpoint + "/refresh", true)
        xhr.setRequestHeader("X-Bing-Radar-Token", local.token)
        xhr.setRequestHeader("X-Widget-Refresh", "1")
        xhr.send("")
        messageTimer.restart()
    }

    function downloadWallpaper() {
        if (downloading || wallpaper.local !== true || !wallpaper.original || !wallpaper.image) return
        downloading = true
        downloadSucceeded = false
        downloadMessage = "Enregistrement de l’image…"
        var xhr = new XMLHttpRequest()
        xhr.onreadystatechange = function() {
            if (xhr.readyState !== XMLHttpRequest.DONE) return
            downloading = false
            try {
                var result = JSON.parse(xhr.responseText)
                if (xhr.status === 200) {
                    downloadSucceeded = true
                    downloadMessage = (result.already_exists ? "Déjà enregistrée dans " : "Image enregistrée dans ") + result.directory.split("/").pop() + " : " + result.filename
                } else downloadMessage = result.error || "Téléchargement impossible"
            } catch (e) { downloadMessage = "Service local indisponible" }
            downloadTimer.restart()
        }
        xhr.open("POST", endpoint + "/download", true)
        xhr.setRequestHeader("X-Bing-Radar-Token", local.token)
        xhr.setRequestHeader("Content-Type", "application/json")
        xhr.setRequestHeader("X-Widget-Download", "1")
        xhr.send(JSON.stringify({image: wallpaper.image}))
        downloadTimer.restart()
    }

    Component.onCompleted: refreshState()
    Timer { interval: 12000; repeat: true; running: true; onTriggered: { root.nowSeconds = Date.now() / 1000; root.refreshState() } }
    Timer { id: watchdog; interval: 8000; repeat: false; onTriggered: { if (root.busy) { ++root.refreshSequence; root.busy = false; root.online = false; root.connecting = false } } }
    Timer { id: downloadTimer; interval: 12000; repeat: false; onTriggered: { root.downloadMessage = ""; root.downloading = false } }
    Timer { id: messageTimer; interval: 6000; repeat: false; onTriggered: { root.refreshMessage = ""; root.requestPending = false } }
    Timer { interval: 750; repeat: true; running: root.animating && root.frames.length > 1; onTriggered: root.frameIndex = (root.frameIndex + 1) % root.frames.length }

    Rectangle {
        anchors.fill: parent
        anchors.margins: 1
        radius: 18
        color: Qt.rgba(0.083, 0.118, 0.149, root.panelOpacity)
        border.color: "#527b8791"
        border.width: 1
    }
    ColumnLayout {
        id: layout
        anchors.fill: parent
        anchors.margins: 15
        spacing: 7

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Canvas {
                Layout.preferredWidth: 22
                Layout.preferredHeight: 22
                Layout.alignment: Qt.AlignVCenter
                onPaint: {
                    var ctx = getContext("2d")
                    ctx.clearRect(0, 0, width, height)
                    ctx.strokeStyle = "#d2e7f2"
                    ctx.lineWidth = 1.5
                    ctx.lineCap = "round"
                    ctx.lineJoin = "round"
                    // A tiny picture-frame icon, matching the restrained header style.
                    ctx.beginPath()
                    ctx.moveTo(4, 2.8); ctx.lineTo(18, 2.8)
                    ctx.quadraticCurveTo(19.2, 2.8, 19.2, 4)
                    ctx.lineTo(19.2, 17.8); ctx.quadraticCurveTo(19.2, 19.2, 17.8, 19.2)
                    ctx.lineTo(4, 19.2); ctx.quadraticCurveTo(2.8, 19.2, 2.8, 17.8)
                    ctx.lineTo(2.8, 4); ctx.quadraticCurveTo(2.8, 2.8, 4, 2.8)
                    ctx.closePath(); ctx.stroke()
                    ctx.beginPath(); ctx.arc(7.7, 7.3, 1.55, 0, Math.PI * 2); ctx.stroke()
                    ctx.beginPath(); ctx.moveTo(3.2, 15.7)
                    ctx.lineTo(8.6, 11.6); ctx.lineTo(12, 14.2)
                    ctx.lineTo(15.8, 9.9); ctx.lineTo(19, 13.2); ctx.stroke()
                }
            }
            Text { text: "Image du jour"; color: root.foreground; font.pixelSize: 19; font.weight: Font.DemiBold; Layout.fillWidth: true }
            ActionButton { glyph: "↓"; hint: "Télécharger l’image originale"; subtle: true; enabled: root.online && root.wallpaper.local === true && !!root.wallpaper.original && !root.downloading; onClicked: root.downloadWallpaper() }
            ActionButton { glyph: "⟳"; hint: "Actualiser les données"; subtle: true; enabled: !root.requestPending; onClicked: root.forceRefresh() }
        }

        Rectangle {
            id: photoFrame
            Layout.fillWidth: true
            Layout.preferredHeight: Math.max(78, Math.min(108, root.height * 0.15))
            radius: 9
            color: "#172b39"
            border.color: "#486477"
            clip: true
            Image {
                id: photo
                anchors.fill: parent; anchors.margins: 1
                source: root.media(root.wallpaper.image)
                asynchronous: true; cache: true
                fillMode: Image.PreserveAspectCrop
            }
            Text {
                anchors.centerIn: parent
                width: parent.width - 18
                visible: photo.status !== Image.Ready
                text: root.connecting ? "Chargement de l'image…" : "Image non disponible"
                color: root.secondary; font.pixelSize: 13; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap
            }
        }

        Text {
            Layout.fillWidth: true
            text: root.wallpaper.title || (root.wallpaper.image ? "Fond d'écran Bing" : "En attente de l'image")
            textFormat: Text.PlainText
            color: root.foreground
            font.pixelSize: 20; font.weight: Font.DemiBold
            wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight
        }
        Text {
            Layout.fillWidth: true
            visible: text.length > 0
            text: root.wallpaper.description || root.wallpaper.notice || ""
            textFormat: Text.PlainText
            font.pixelSize: 13; color: root.secondary
            wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Text {
                Layout.fillWidth: true
                text: root.wallpaper.credit || root.wallpaper.source || "Bing"
                textFormat: Text.PlainText; color: root.muted; font.pixelSize: 11
                wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight
            }
            Button {
                id: infoButton
                visible: typeof root.wallpaper.link === "string" && root.wallpaper.link.indexOf("https://") === 0
                text: "En savoir plus ↗"
                font.pixelSize: 12
                padding: 3; hoverEnabled: true
                contentItem: Text { text: infoButton.text; color: root.accent; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter; font.pixelSize: 12 }
                background: Rectangle { radius: 4; color: infoButton.hovered ? "#30485c" : "transparent" }
                onClicked: Qt.openUrlExternally(root.wallpaper.link)
            }
        }
        Text {
            Layout.fillWidth: true
            text: root.errors.wallpaper ? "Bing : données en cache" : (root.wallpaper.local === false ? "Fond du bureau non vérifié" : "")
            visible: text.length > 0
            color: "#f4c98e"; font.pixelSize: 11; wrapMode: Text.Wrap
        }
        Text {
            Layout.fillWidth: true
            text: root.downloadMessage; textFormat: Text.PlainText
            visible: text.length > 0
            color: root.downloadSucceeded ? "#9be1bb" : root.secondary
            font.pixelSize: 11; wrapMode: Text.WrapAnywhere; maximumLineCount: 2; elide: Text.ElideRight
        }
        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: "#4e677a" }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            ColumnLayout {
                Layout.fillWidth: true; spacing: 2
                Text { Layout.fillWidth: true; text: root.location.name || "Ville à configurer"; textFormat: Text.PlainText; font.pixelSize: 24; font.weight: Font.DemiBold; color: root.foreground; wrapMode: Text.Wrap; maximumLineCount: 2; elide: Text.ElideRight }
                Text { Layout.fillWidth: true; visible: text.length > 0; text: root.location.resolved ? [root.location.region, root.location.country].filter(function(p){return !!p}).join(" · ") : ""; textFormat: Text.PlainText; color: root.muted; font.pixelSize: 11; elide: Text.ElideRight }
                Text { Layout.fillWidth: true; text: root.weather.condition || (root.location.resolved ? "Météo locale" : "Configuration de la ville"); textFormat: Text.PlainText; color: root.secondary; font.pixelSize: 13; elide: Text.ElideRight }
                Text { visible: root.finite(root.weather.feels_like); text: "Ressenti " + root.degree(root.weather.feels_like); font.pixelSize: 11; color: root.muted }
            }
            Text { text: root.weather.icon || "·"; color: root.accent; font.pixelSize: 34 }
            Text { text: root.finite(root.weather.temp) ? Math.round(root.weather.temp) + " °C" : "— °C"; color: root.foreground; font.pixelSize: 31; font.weight: Font.DemiBold }
        }
        Text {
            Layout.fillWidth: true
            visible: !!root.errors.location || !!root.errors.weather || (root.finite(root.weather.updated) && root.sourceOld(root.weather.updated, 3600))
            text: root.errors.location ? root.errors.location : "Prévisions non actualisées"; textFormat: Text.PlainText; wrapMode: Text.Wrap; font.pixelSize: 11; color: "#f4c98e"
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 5
            visible: root.showForecast && root.height >= 700 && (root.weather.days || []).length > 0
            Repeater {
                model: root.weather.days || []
                Rectangle {
                    Layout.fillWidth: true
                    Layout.preferredHeight: 46
                    color: "#344c5e65"; radius: 7
                    ColumnLayout {
                        anchors.fill: parent; anchors.margins: 5; spacing: 1
                        Text { Layout.fillWidth: true; color: root.secondary; font.pixelSize: 10; horizontalAlignment: Text.AlignHCenter; text: root.dayName(index, modelData.date); elide: Text.ElideRight }
                        Text { Layout.fillWidth: true; color: root.foreground; font.pixelSize: 12; font.weight: Font.Medium; horizontalAlignment: Text.AlignHCenter; text: (modelData.icon || "·") + "  " + root.degree(modelData.min) + " / " + root.degree(modelData.max); elide: Text.ElideRight }
                        Text { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; color: root.accent; font.pixelSize: 10; text: root.finite(modelData.rain) ? "Pluie " + Math.round(modelData.rain) + "%" : "—" }
                    }
                }
            }
        }
        Text { Layout.fillWidth: true; text: "Radar des précipitations"; color: root.foreground; font.pixelSize: 15; font.weight: Font.Medium }
        Rectangle {
            id: radarMap
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.preferredHeight: Math.max(165, root.width * .61)
            Layout.minimumHeight: 150
            color: "#152531"; radius: 8; clip: true; border.color: "#426178"
            Image {
                id: base
                anchors.fill: parent; anchors.margins: 1
                source: root.media(root.radar.base)
                fillMode: Image.PreserveAspectCrop; asynchronous: true; cache: true
            }
            Repeater {
                model: root.frames
                Image {
                    anchors.fill: parent; anchors.margins: 1
                    source: root.media(modelData.image)
                    fillMode: Image.PreserveAspectCrop; asynchronous: true; cache: true
                    visible: index === root.frameIndex && status === Image.Ready
                }
            }
            Text {
                anchors.centerIn: parent
                width: parent.width - 20
                visible: root.frames.length === 0
                color: root.secondary; font.pixelSize: 13; horizontalAlignment: Text.AlignHCenter; wrapMode: Text.Wrap
                text: root.online && !root.location.resolved && !root.location.query ? "Choisissez une ville dans Configurer Bing & Radar" : (root.connecting || (root.online && !root.errors.radar) ? "Chargement du radar…" : "Radar indisponible")
            }
            Rectangle {
                anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 3
                width: osmCredit.implicitWidth + 10; height: osmCredit.implicitHeight + 5
                color: "#d2172734"; radius: 3; visible: root.frames.length > 0 || !!root.radar.base
                Text { id: osmCredit; anchors.centerIn: parent; text: root.radar.map_source === "schematic" ? "Carte simplifiée" : "© OpenStreetMap contributors"; font.pixelSize: 9; color: "#d5e0e9" }
                MouseArea { anchors.fill: parent; enabled: root.radar.map_source !== "schematic"; cursorShape: Qt.PointingHandCursor; onClicked: Qt.openUrlExternally("https://www.openstreetmap.org/copyright") }
            }
        }
        RowLayout {
            Layout.fillWidth: true; spacing: 8
            ActionButton { glyph: root.animating ? "Ⅱ" : "▶︎"; hint: root.animating ? "Pause" : "Animer le radar"; enabled: root.frames.length > 1; onClicked: { if (!root.animating && root.frameIndex === root.frames.length - 1) root.frameIndex = 0; root.animating = !root.animating } }
            ColumnLayout {
                Layout.fillWidth: true; spacing: 0
                Slider {
                    id: timeline
                    Layout.fillWidth: true; Layout.preferredHeight: 24
                    from: 0; to: Math.max(1, root.frames.length - 1); stepSize: 1
                    enabled: root.frames.length > 1
                    value: Math.min(to, root.frameIndex)
                    onMoved: { root.animating = false; root.frameIndex = Math.round(value) }
                    background: Rectangle {
                        x: timeline.leftPadding; y: timeline.topPadding + timeline.availableHeight / 2 - height / 2
                        width: timeline.availableWidth; height: 4; radius: 2; color: "#446072"
                        Rectangle { width: timeline.visualPosition * parent.width; height: parent.height; radius: 2; color: "#55b6f3" }
                    }
                    handle: Rectangle {
                        x: timeline.leftPadding + timeline.visualPosition * (timeline.availableWidth - width)
                        y: timeline.topPadding + timeline.availableHeight / 2 - height / 2
                        width: 14; height: 14; radius: 7; color: "#eef8ff"; border.color: timeline.activeFocus ? root.accent : "#477d9a"
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Text { text: root.frames.length ? root.frameTime(root.frames[0]) : "—"; font.pixelSize: 10; color: root.muted; Layout.fillWidth: true }
                    Text { text: root.currentFrame ? root.frameTime(root.currentFrame) : "—"; font.pixelSize: 11; color: root.foreground; font.weight: Font.Medium }
                    Text { text: root.frames.length ? root.frameTime(root.frames[root.frames.length - 1]) : "—"; font.pixelSize: 10; color: root.muted; horizontalAlignment: Text.AlignRight; Layout.fillWidth: true }
                }
            }
        }
        RowLayout {
            Layout.fillWidth: true; spacing: 7
            Text {
                Layout.fillWidth: true; color: root.muted; font.pixelSize: 11
                text: root.currentFrame ? ("Image de " + root.frameTime(root.currentFrame)) : "Radar observé"
                elide: Text.ElideRight
            }
            Text { text: "RainViewer ↗"; font.pixelSize: 11; color: root.accent; MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: Qt.openUrlExternally("https://www.rainviewer.com/") } }
        }
        Text {
            Layout.fillWidth: true
            font.pixelSize: 11; color: "#f4c98e"; wrapMode: Text.Wrap
            text: root.refreshMessage || (!root.online && !root.connecting ? "Service local indisponible · Ouvrez Configurer Bing & Radar" : root.errors.radar && !root.errors.location ? (root.frames.length ? "Radar non actualisé · " : "Radar indisponible · ") + root.errors.radar : root.frames.length > 0 && root.sourceOld(root.frames[root.frames.length - 1].time, 1800) ? "Dernière image radar ancienne" : root.radar.partial ? "Historique radar partiel" : "")
            visible: text.length > 0
        }
        RowLayout {
            Layout.fillWidth: true
            Text { text: "Bing · Open-Meteo"; color: root.muted; font.pixelSize: 10; Layout.fillWidth: true; MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: Qt.openUrlExternally("https://open-meteo.com/") } }
            Text { text: root.online ? "●  Connecté" : root.connecting ? "Connexion…" : "●  Hors ligne"; color: root.online ? "#8ed0b2" : root.muted; font.pixelSize: 10 }
        }
    }
}
