# Tests du projet
Pour les mainteneurs, depuis le dossier Bing-Radar, avec Python 3 et Pillow :
```sh
PYTHONPATH=programme python3 -m unittest discover -s tests -v
```
Les tests utilisent des répertoires temporaires, un serveur de test local
et des réponses réseau simulées. Aucune ville de test ne constitue une
valeur par défaut de l'installation.
