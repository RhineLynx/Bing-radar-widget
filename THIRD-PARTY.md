# Third-party services / Services tiers

The MIT licence covers the original program code, not third-party data, imagery, trademarks or online service access. This project is independent. No third-party photos, live radar tiles or map tiles are bundled. Demo images are original AI-generated illustration and actual Qt renderings using synthetic weather/radar.

| Provider | Usage and limitations |
| --- | --- |
| [Microsoft Bing — service agreement](https://www.microsoft.com/fr/servicesagreement/) | Personal non-commercial use and additional limits on copying, redistribution, downloading and using material in products. The widget primarily reads the existing KDE picture cache. Its metadata/preview fallback relies on Bing. The download button only copies a locally cached KDE image. Do not assume that publishing the code authorises public integration or distribution of Bing material. |
| [Open-Meteo — terms](https://open-meteo.com/en/terms) | Free access for non-commercial use within provider limits, CC BY 4.0 data attribution. Weather and geocoding. |
| [RainViewer — API](https://www.rainviewer.com/api.html) | Free public access targeted at personal, educational and small-scale community use. Attribution and cache-aware limited requests are required; do not assume high-volume or commercial use is authorised. |
| [OpenStreetMap — tile policy](https://operations.osmfoundation.org/policies/tiles/) | Visible attribution, a distinct user-agent, responsible caching and moderate usage; no bulk downloading. [Copyright and licences](https://www.openstreetmap.org/copyright). |

The detailed French statement is [SECURITE-ET-SERVICES.md](SECURITE-ET-SERVICES.md). These links point to the providers' own terms; review them before publication and again when usage changes. The prepared release is a preview and not a certification of compliance.

## Confidentialité / Privacy

No GPS location or telemetry is collected by the widget. Open-Meteo receives the place/postcode search and selected place coordinates; weather and map providers receive the location-related requests and usual network information such as the source IP. Bing receives picture/metadata requests if needed. No private accounts, tokens, local images or other personal files are sent to a project-controlled server. Providers have their own privacy policies.

Le code est sous MIT, mais cela ne donne aucun droit sur les contenus tiers. Ne publiez pas de photographies Bing ou de données de radar réelles dans des captures sans autorisation. Avant diffusion publique, clarifiez notamment les droits d'intégration Bing et les conditions du radar pour l'audience envisagée.
