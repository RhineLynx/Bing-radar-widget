# Bing & Radar

**Le fond d'écran du jour, la météo locale et un radar de précipitations dans un seul widget KDE Plasma.**

[English 🇬🇧](README.md) · [Sécurité](SECURITY.md) · [Services tiers](THIRD-PARTY.md) · [Licence MIT](LICENSE)

![Bing & Radar à 55 % d'opacité, sur un paysage illustratif](docs/images/desktop-demo.png)

*Démonstration capturée depuis le vrai widget sous Qt 6, avec une météo simulée, une carte schématique et un paysage original généré par IA. Il ne s'agit ni d'une observation météo réelle ni d'une photographie Bing.*

## Fonctionnalités

- Informations sur l'image du jour utilisée par Plasma, avec description et crédit lorsqu'ils sont disponibles.
- Copie de l'image originale déjà présente dans le cache KDE, pour un usage personnel autorisé.
- Recherche graphique de ville ou de code postal, sans ville prédéfinie.
- Météo actuelle, prévisions sur trois jours et animation du radar historique des précipitations.
- Opacité réglable, définie initialement à **55 %**.
- Installation, modification de la ville et désinstallation graphiques, sans terminal.
- Contrôle local du programme signé avant son exécution.
- Service utilisateur avec authentification locale propre à chaque installation, cache privé et liste de domaines HTTPS autorisés.

<p align="center"><img src="docs/images/widget-demo.png" alt="Détail du widget : image, météo sur trois jours et radar simulé" width="390"></p>

## Installation

> **Préversion 2.1.1.** Les tests automatisés et l'essai Qt 6 ont été réalisés, mais l'installation graphique complète reste à confirmer sur des systèmes Debian réels équipés de Plasma 5 et 6. Ce n'est pas une version auditée indépendamment ou certifiée pour la production.

1. Dans la rubrique **Releases**, téléchargez l'archive `Bing-Radar_2.1.1_tout-en-un.zip` (et non l'archive « Source code » générée automatiquement par GitHub).
2. Décompressez l'intégralité du ZIP, puis ouvrez le dossier `Bing-Radar`.
3. Double-cliquez sur **Installer Bing & Radar**. Autorisez l'exécution si Dolphin vous le demande.
4. La fenêtre contrôle l'empreinte SHA-256, la clé publique attendue et la signature Ed25519 du programme inclus. Si tout est conforme, choisissez **Installer** ; sinon, l'installation est bloquée.
5. Recherchez votre ville ou entrez son code postal, sélectionnez le résultat exact et confirmez.
6. L'installateur vous propose d'ajouter le widget au bureau. Si nécessaire, passez par **Ajouter des composants graphiques** et sélectionnez Bing & Radar.

Si le raccourci est bloqué, le fichier exécutable `Installer-Bing-Radar` sert de solution alternative : choisissez **Exécuter**, et non **Exécuter dans un terminal**. Ne lancez pas l'installateur depuis l'intérieur de l'archive.

### Prérequis

Debian avec KDE Plasma 5 ou 6, Python 3.10 ou plus récent, Pillow (`python3-pil`), Qt Quick Controls, OpenSSL et un utilitaire de dialogue graphique (KDialog de préférence, Zenity ou Tkinter en alternative). La vérification ne demande pas de connexion Internet ; les services météo, radar et informations d'images en ont besoin.

L'installation s'effectue dans la session utilisateur. Une autorisation administrateur peut être demandée uniquement pour l'installation facultative d'une dépendance ou la suppression confirmée d'un paquet précédent. La couverture radar varie selon les régions.

### Mise à jour et changement de ville

Relancez l'installateur graphique. En cas de mise à jour, acceptez le redémarrage du bureau Plasma proposé ou reconnectez-vous à votre session. Si l'opacité avait été enregistrée précédemment, choisissez **Apparence → Opacité → 55 %** pour retrouver la transparence maximale.

Le choix de ville est modifiable via **Configurer Bing & Radar** dans le menu des applications. **Désinstaller Bing & Radar** retire le widget et son service, mais conserve les images téléchargées.

## Sécurité et intégrité

La vérification graphique authentifie le programme **interne signé**. Elle ne constitue pas à elle seule une preuve d'authenticité du ZIP extérieur et du lanceur qui l'accompagne. Vérifiez également le SHA-256 du ZIP extérieur via une note de version de confiance avant d'exécuter un programme téléchargé.

Empreinte SHA-256 (format DER) de la clé publique Ed25519 de l'édition 2.1.1 :

```
8e791e5cf4aaad09544fba851eaef55c1b3a3e43761d97966a59171a6604430f
```

La clé de signature éphémère a été supprimée après cette édition ; les futures versions publiques doivent utiliser une identité d'éditeur pérenne. Voir [SECURITY.md](SECURITY.md) et [l'explication détaillée en français](SECURITE-ET-SERVICES.md).

## Développement

- `programme/` : service Python, installateur graphique, sources QML Plasma 5/6.
- `tests/` : tests de service et d'installation.
- `verification/` : lanceur hors ligne, clé publique, signature et archive signée exacte pour les tests.
- `docs/images/` : captures de démonstration.

Pour les mainteneurs uniquement, les tests se lancent depuis la racine du dépôt :

```sh
PYTHONPATH=programme python3 -m unittest discover -s tests -v
python3 -m unittest discover -s verification/tests -v
```

Les 30 tests d'application et les 11 tests de vérification ont réussi lors de la préparation. Un workflow GitHub permet de les relancer. Lors de la version 2.1.0, le test Qt 6 a également validé l'affichage avec un service simulé local. Cela ne remplace ni les essais en situation réelle ni un audit indépendant.

## Licence et crédits

Le code original est publié sous [licence MIT](LICENSE). Les données, marques, photographies et services tiers sont soumis à leurs propres conditions. **Bing & Radar est un projet indépendant, sans affiliation ni approbation par Microsoft, KDE, Open-Meteo, RainViewer ou OpenStreetMap.**

- Bing : image du jour et métadonnées disponibles.
- [Open-Meteo](https://open-meteo.com/) : prévisions météo et recherche de ville.
- [RainViewer](https://www.rainviewer.com/) : radar historique.
- [OpenStreetMap](https://www.openstreetmap.org/copyright) : fond cartographique.

Les services gratuits ont des conditions d'utilisation, des limites d'échelle et parfois des restrictions non commerciales. Pour Bing, la publication du code ne confère pas d'autorisation d'intégrer ou de redistribuer des photographies ou des données protégées. Consultez [les conditions des services](THIRD-PARTY.md), obtenez les autorisations nécessaires et validez l'installation réelle avant une promotion publique.
