# Bing & Radar 2.1.1 — sécurité, confidentialité et diffusion

## Architecture et données

- Le service tourne sous le compte de la session, jamais en tant que root.
  L'installateur peut demander une autorisation PolicyKit pour installer
  Pillow depuis les dépôts Debian ou retirer le paquet précédent, après
  consentement. Il ne demande ni ne conserve de mot de passe.
- Le serveur ne se lie qu'à 127.0.0.1:17844. Chaque installation génère
  une clé aléatoire de 256 bits. Les requêtes d'état, de rafraîchissement,
  de téléchargement et de santé du service exigent cette clé dans un en-tête.
  Elle est stockée en local, avec des droits 0600, dans le dossier utilisateur
  de configuration et un composant QML généré par l'installateur.
- Les cartes et miniatures sont lues directement dans le cache privé ;
  le serveur HTTP ne livre plus de fichiers. Les chemins sont strictement
  limités aux noms d'images générés par ce programme.
- La récupération réseau est limitée à des domaines HTTPS précis,
  inclus dans programme/security.py. Chaque redirection est validée avant
  d'être suivie. Les proxys automatiques de l'environnement ne sont pas
  utilisés. Un réseau nécessitant un proxy peut donc ne pas fonctionner.
- Le serveur comporte huit connexions concurrentes au maximum, des délais
  d'attente et des tailles de réponses plafonnées. Le service utilise une
  politique sans acquisition de nouveaux privilèges, une création de fichiers
  privée, un plafond de descripteurs et n'écrit pas de vidage mémoire.
  L'unité systemd ajoute un plafond mémoire de 512 Mio, un maximum de 48 tâches
  et des restrictions de processus. Le lancement de secours hors systemd
  conserve les protections intégrées au programme, mais pas tous les plafonds
  systemd. Il ne s'agit pas d'une isolation complète du système de fichiers.
- Une clé locale ne protège pas contre un programme ayant déjà les droits
  du même utilisateur ou d'un administrateur. Les comptes distincts et les
  sites extérieurs ne reçoivent pas la clé. Cette version ne constitue pas un
  audit indépendant, et les dépendances doivent rester à jour.
- Le lieu choisi et son fuseau horaire sont stockés localement. Le service
  ne collecte pas de GPS, de mot de passe, de journal de navigation ni de
  télémétrie du widget. Les fournisseurs voient les requêtes nécessaires
  et l'adresse IP d'origine. Le texte cherché est envoyé à Open-Meteo ;
  les coordonnées à son API de prévision, les indices de tuiles à OSM et
  RainViewer. Les fichiers d'image personnels ne sont pas envoyés.
- Les images sauvegardées dans Téléchargements sont conservées lors de la
  désinstallation. Le cache et les paramètres propres au widget sont retirés.
  L'historique du journal systemd est géré par Debian.

## Sources et conditions d'utilisation

Le code original est sous licence MIT (voir LICENSE). Cette licence ne
confère aucun droit sur les photographies, cartes, marques ou données des
tiers. Les images et données météo ne sont pas distribuées avec le ZIP.

* **Open-Meteo** : https://open-meteo.com/en/terms —
  données CC BY 4.0, accès gratuit limité aux usages non commerciaux et
  aux quotas. Attribution à Open-Meteo dans l'interface. Les prévisions sont
  reformattées pour affichage. Conditions du service distinctes de la
  licence des données. Confidentialité : voir le même lien.
* **RainViewer** : https://www.rainviewer.com/api.html —
  API gratuite pour usage personnel/éducatif, petits projets communautaires,
  sans garantie de disponibilité. Source indiquée avec lien dans le widget.
  https://www.rainviewer.com/api/transition-faq.html — zoom max. 7,
  historique uniquement et limite annoncée de 100 demandes par IP/minute.
  Le widget limite les demandes par processus à 70/minute ; une même IP
  partagée par plusieurs instances peut atteindre la limite du fournisseur.
* **OpenStreetMap** : https://operations.osmfoundation.org/policies/tiles/ —
  usage modéré, identifiant d'application, attribution visible,
  cache des tuiles respectant les en-têtes ou 7 jours par défaut.
  Pas de téléchargement massif ni de préchargement. Disponibilité non
  garantie. Signaler une erreur de carte : https://www.openstreetmap.org/fixthemap.
  Les couleurs et le repère du lieu sont ajoutés par le widget.
* **Bing** : https://www.microsoft.com/fr/servicesagreement —
  contenus de tiers, usage personnel non commercial et autres droits
  selon les autorisations applicables. https://support.microsoft.com/en-us/bing/explore-the-homepage
  indique que certaines images ont des restrictions de téléchargement.
  Le bouton enregistre uniquement une copie de l'image déjà mise en cache
  par KDE ; les aperçus obtenus en secours ne sont pas enregistrables via
  ce bouton. Ne redistribuez aucune photographie sans autorisation.
  Bing & Radar est indépendant et n'est pas approuvé par Microsoft.
  Les liens d'informations Bing s'ouvrent seulement à la demande.

Revérifiez les conditions des fournisseurs avant une diffusion à grande
échelle. La publication du seul code n'autorise pas automatiquement
l'utilisation ou la redistribution des contenus de services tiers au sein
d'un produit public/commercial. En particulier, les droits liés à Bing et
l'autorisation de l'intégration publique doivent être clarifiés avec les
ayants droit si nécessaire. Aucune certification de conformité n'est affirmée.

## Vérification et publication

La source de la version est incluse ; aucun compte ni secret réel n'est
nécessaire pour lire et tester le code. L'archive est accompagnée d'un dossier
de vérification séparé. Comparez l'empreinte SHA-256 et la signature à une
empreinte de clé publique obtenue par un canal de confiance avant exécution.
Une clé de signature d'édition temporaire ne remplace pas une identité
d'éditeur vérifiée ; utilisez une clé pérenne que vous contrôlez pour les
prochaines versions publiques.

Ne publiez jamais access-token, LocalSettings.qml généré, location.json,
cache, journaux ou image téléchargée. Le LocalSettings.qml inclus dans les
sources est un modèle vide et ne contient aucune donnée d'installation.
N'ajoutez pas de dépôt ou de système de mise à jour automatique non vérifié.

Compatibilité : configurations Plasma 5/6 et tests des deux arborescences ;
tests de service et test d'intégration Qt 6 avec données synthétiques.
Le lancement graphique n'a pas encore été testé sur une machine réelle
exécutant les deux générations de Debian/KDE ; effectuez ce test avant une
diffusion publique. La présence du code sur GitHub ne constitue pas une validation des conditions des services ou de la sécurité.
