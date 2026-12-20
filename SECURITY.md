# Security policy / Politique de sécurité

## Scope and trust / Portée et confiance

Bing & Radar 2.1.1 is a **preview**, not an independently audited product. The desktop widget and local service run in the current user's session. The service listens only on loopback and authenticates requests using a private per-installation key, has bounded connections and limits, reads images from a private cache, and restricts outgoing HTTPS destinations.

Les requêtes HTTP locales sont authentifiées, les images ne sont plus distribuées par le serveur HTTP, et certaines restrictions du processus sont activées. Le lancement de secours hors systemd ne bénéficie pas de toutes les limites de l'unité systemd. La vérification intégrée protège le programme signé mais non le lanceur extérieur. Elle ne garantit pas la sécurité contre un programme ayant déjà les droits du même compte, un administrateur ou une machine compromise.

**No full filesystem sandbox is claimed.** Keep Python, Pillow, Qt, KDE and OpenSSL up to date using the distribution's package manager. See [SECURITE-ET-SERVICES.md](SECURITE-ET-SERVICES.md) for detailed limitations, privacy and dependencies.

## Report vulnerabilities / Signaler une vulnérabilité

Prefer GitHub private vulnerability reporting if the repository owner has enabled it (Security → Report a vulnerability). Otherwise contact the repository owner privately or open a minimal issue asking for a private channel. Avoid posting exploit details, private tokens, location configuration, logs with personal information or downloaded photos in public.

Préférez le rapport privé GitHub si cette fonction est activée. Sinon, contactez le responsable du dépôt en privé sans publier de détails exploitables. Fournissez la version, la version de Debian/Plasma, un scénario de reproduction minimal et l'impact observé ; retirez les données privées. Aucune durée de correction ni maintenance garantie n'est annoncée.

## Release verification / Vérification des versions

The existing edition's public key and signature are included for reproducibility. The private key used for the edition has been deleted. Establish a durable publisher-controlled signing key before signing new public releases; announce its fingerprint via a trusted independent channel. Do not commit any private signing key, live access token or real installation configuration.

For the 2.1.1 preview, the outer single-file installation ZIP hash is:

```
e339751e5028d8800e68a3c55b36c0432595d51816f89e47aea4aef4d896f02e
```

The bootstrap validates the inner signed ZIP offline. Replacing the complete outer archive could replace the bootstrap as well; users should check the outer digest against the trusted release note before running it.

Maintainers: the signed fixture is a fixed release artifact. Editing `programme/` does not update the signature or the verified payload. Rebuild and sign a new payload with a trusted key, update the verifier's pinned digests, and test again before a new release. Never publish secrets or unreviewed installation code.
