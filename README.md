# Bing & Radar

**Your daily desktop picture, local weather and precipitation radar in one KDE Plasma widget.**

[Français 🇫🇷](README.fr.md) · [Security](SECURITY.md) · [Third-party services](THIRD-PARTY.md) · [MIT licence](LICENSE)

![Bing & Radar demonstration at 55% opacity on a mountain lake illustration](docs/images/desktop-demo.png)

*Demonstration captured from the actual Qt 6 widget using simulated weather, a schematic radar map and an original AI-generated landscape. It is not a real weather observation or a Bing photograph. The widget interface is currently in French.*

## Features

- Displays the picture of the day used by KDE Plasma, with its description and available attribution.
- Saves the original image already present in the KDE cache, for permitted personal use.
- City or postal-code search during graphical setup, with no predefined city.
- Current conditions, three-day forecast and an animated historical precipitation radar.
- Adjustable panel opacity, starting at **55%**.
- Graphical installation, location changes and uninstallation; no terminal required for ordinary use.
- Offline verification of the signed installation payload before running the installer.
- User-session service with a unique local authentication token, private cache and HTTPS allowlist.

<p align="center"><img src="docs/images/widget-demo.png" alt="Widget detail: picture, three-day weather and simulated radar" width="390"></p>

## Installation

> **Preview release 2.1.1.** The application has been tested with automated fixtures and Qt 6, but the complete graphical installation still needs validation on real Debian systems running Plasma 5 and 6. Do not treat this as an independently audited or production-certified release.

1. In the repository's **Releases** section, download the named release asset `Bing-Radar_2.1.1_tout-en-un.zip` (not GitHub's automatically generated source archive).
2. Extract the complete ZIP and open the `Bing-Radar` folder.
3. Double-click **Installer Bing & Radar**. If Dolphin asks, permit execution.
4. The window checks the SHA-256 digest, expected public key and Ed25519 signature of the enclosed payload. On success, click **Installer**. On failure, installation is blocked.
5. Search for a city or postal code, select the exact location and confirm.
6. The installer offers to add the widget to the desktop. If required, use the desktop's **Add Widgets** menu and search for Bing & Radar.

If your file manager blocks the desktop launcher, the included `Installer-Bing-Radar` executable is an alternative. Choose **Run**, not **Run in Terminal**. Do not run installers from inside an unextracted archive.

### Requirements

Debian with KDE Plasma 5 or 6, Python 3.10+, Pillow (`python3-pil`), Qt Quick Controls, OpenSSL and a graphical dialog utility (preferably KDialog; Zenity or Tkinter are alternatives). Internet is needed for weather, radar and online picture references, but not for signature verification.

Installation runs as your normal user. Optional dependency installation or removal of a detected older package may request administrator authorisation through a graphical dialog. Some third-party services may be unavailable in certain regions.

### Updating and changing location

Reopen the graphical installer to update. If upgrading an earlier version, accept the offered Plasma desktop restart or log out and back in once. Previously saved appearance settings may remain unchanged; set **Apparence → Opacité → 55%** to use the minimum.

Change the city from the application menu (**Configurer Bing & Radar**), and remove the widget and its service using **Désinstaller Bing & Radar**. Previously downloaded images are kept.

## Security and integrity

The graphical verification checks the **inner signed payload**; the outer ZIP and verification bootstrap are not themselves authenticated by that check. Before running any downloaded code, compare the outer ZIP's SHA-256 to a trusted published release note or authenticated publisher channel.

The 2.1.1 signed payload uses an ephemeral Ed25519 edition key. Its public-key DER SHA-256 fingerprint is:

```
8e791e5cf4aaad09544fba851eaef55c1b3a3e43761d97966a59171a6604430f
```

The signing key was deleted after this edition was signed. A maintainer should establish a durable signing identity for subsequent public releases. The source and a copy of the exact signed payload are included so that the verification tests can be reproduced. See [SECURITY.md](SECURITY.md).

## Development

- `programme/`: Python service, graphical installer and Plasma 5/6 QML sources.
- `tests/`: service and installer tests.
- `verification/`: offline bootstrap, public key, signature and exact signed test fixture.
- `docs/images/`: demonstration screenshots.
- `SECURITE-ET-SERVICES.md`: detailed security and service notes in French.

Run the fixture-based test suites from the repository root:

```sh
PYTHONPATH=programme python3 -m unittest discover -s tests -v
python3 -m unittest discover -s verification/tests -v
```

The second suite requires OpenSSL. At packaging time, all 30 application tests and 11 verification tests passed; the new GitHub workflow is provided to repeat them. Qt 6 was also exercised for the 2.1.0 release with a local mock service. The tests do not establish full real-world compatibility or a security audit.

## Licence and acknowledgements

The original program source is under the [MIT licence](LICENSE). Third-party service terms apply independently. **Bing & Radar is an independent project, not affiliated with or endorsed by Microsoft, KDE, Open-Meteo, RainViewer or OpenStreetMap.** The demo illustration and screenshots are original project material; they contain no third-party Bing photographs or real radar imagery.

- Microsoft Bing: daily wallpaper and available image information.
- [Open-Meteo](https://open-meteo.com/): weather and geocoding.
- [RainViewer](https://www.rainviewer.com/): historical radar.
- [OpenStreetMap contributors](https://www.openstreetmap.org/copyright): map data.

The free weather/radar services are intended for non-commercial or small-scale use under their respective terms. Bing content has separate rights restrictions; the preview/download integration is not a grant of rights to redistribute images or build a public product with Microsoft content. See [third-party conditions](THIRD-PARTY.md). Obtain any necessary permissions and complete real-system validation before promoting the public release.
