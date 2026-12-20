#!/usr/bin/env python3
"""Graphical offline verification, before running the signed installer.
This small bootstrap has no project-code imports.
"""
from pathlib import Path, PurePosixPath
import hashlib
import hmac
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile

TITLE = 'Bing & Radar — Installation sécurisée'
PYTHON = Path('/usr/bin/python3')
OPENSSL = Path('/usr/bin/openssl')
HERE = Path(__file__).resolve().parent
PAYLOAD = 'PROGRAMME-SIGNE.zip'
SIGNATURE = 'PROGRAMME-SIGNE.sig'
PUBLIC_KEY = 'CLE-PUBLIQUE.pem'
EXPECTED_SHA256 = '4f4d259d74238f838f1141ca241da86c75eb9eec3d6d9af276a8211e666c2e46'
EXPECTED_KEY_SHA256 = 'f57837f80f87c9914f22332e4ce38c31533bd15b771d13cc7a1796e985cfaa81'
MAX_PAYLOAD = 4 * 1024 * 1024
MAX_UNPACKED = 8 * 1024 * 1024
MAX_ENTRIES = 256

class VerificationError(Exception):
    pass

class Dialog:
    def __init__(self):
        self.tool = next((p for p in (Path('/usr/bin/kdialog'), Path('/usr/bin/zenity')) if p.is_file()), None)
        self.kde = self.tool is not None and self.tool.name == 'kdialog'
        if self.tool is None:
            import tkinter as tk
            from tkinter import messagebox
            self.root = tk.Tk()
            self.root.withdraw()
            self.msg = messagebox

    def call(self, *args):
        return subprocess.run([str(self.tool), '--title', TITLE, *args], capture_output=True, text=True).returncode

    def error(self, text):
        if self.tool:
            self.call('--error', text) if self.kde else self.call('--error', '--text=' + text)
        else:
            self.msg.showerror(TITLE, text)

    def verify_ok(self):
        message = ('Vérification réussie !\n\n'
                   '✓ Empreinte SHA-256 conforme\n'
                   '✓ Signature Ed25519 valide\n'
                   '✓ Clé publique conforme à la version 2.1.0\n\n'
                   'Le programme signé n’a pas été modifié.\n'
                   'La vérification s’est déroulée localement, sans Internet.\n\n'
                   'Voulez-vous installer Bing & Radar ?')
        if self.tool:
            if self.kde:
                return self.call('--yes-label', 'Installer', '--no-label', 'Fermer', '--yesno', message) == 0
            return self.call('--question', '--ok-label=Installer', '--cancel-label=Fermer', '--text=' + message) == 0
        return self.msg.askyesno(TITLE, message)

def bounded_read(path, limit):
    """Read only a regular file, without following a final symlink."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            meta = os.fstat(fd)
            if not stat.S_ISREG(meta.st_mode) or not 0 < meta.st_size <= limit:
                raise VerificationError('Fichier de vérification inattendu ou trop volumineux.')
            with os.fdopen(fd, 'rb', closefd=False) as handle:
                content = handle.read(limit + 1)
            if not content or len(content) > limit:
                raise VerificationError('Fichier de vérification inattendu ou trop volumineux.')
            return content
        finally:
            os.close(fd)
    except OSError as exc:
        raise VerificationError('Une pièce de vérification manque ou ne peut pas être lue. Extrayez de nouveau le ZIP complet.') from exc

def openssl(*args):
    if not OPENSSL.is_file() or not os.access(OPENSSL, os.X_OK):
        raise VerificationError('OpenSSL est nécessaire pour vérifier la signature. Installez le paquet « openssl » depuis Discover ou votre gestionnaire de logiciels, puis relancez cet installateur.')
    env = {k:v for k,v in os.environ.items() if not k.startswith('OPENSSL_')}
    env['OPENSSL_CONF'] = '/dev/null'
    try:
        return subprocess.run([str(OPENSSL),*map(str,args)],capture_output=True,timeout=8,env=env)
    except (OSError,subprocess.TimeoutExpired) as exc:
        raise VerificationError('Le moteur de vérification OpenSSL ne répond pas.') from exc

def verify_files(source, scratch):
    """Copy exact bounded bytes into a private directory, check, then return
    the immutable verified payload path. No code from the ZIP has run yet."""
    payload = bounded_read(source/PAYLOAD,MAX_PAYLOAD)
    signature = bounded_read(source/SIGNATURE,128)
    public = bounded_read(source/PUBLIC_KEY,4096)
    if not hmac.compare_digest(hashlib.sha256(payload).hexdigest(), EXPECTED_SHA256):
        raise VerificationError('L’empreinte du programme ne correspond pas à celle de la version officielle. L’installation est bloquée.')
    if len(signature) != 64:
        raise VerificationError('Le format de la signature Ed25519 est incorrect. L’installation est bloquée.')
    p,s,k = scratch/PAYLOAD,scratch/SIGNATURE,scratch/PUBLIC_KEY
    for target,data in ((p,payload),(s,signature),(k,public)):
        with target.open('xb') as f: f.write(data)
        target.chmod(0o600)
    key = openssl('pkey','-pubin','-in',k,'-outform','DER')
    if key.returncode != 0 or not hmac.compare_digest(hashlib.sha256(key.stdout).hexdigest(),EXPECTED_KEY_SHA256):
        raise VerificationError('La clé publique ne correspond pas à celle attendue. L’installation est bloquée.')
    proof = openssl('pkeyutl','-verify','-pubin','-inkey',k,'-rawin','-in',p,'-sigfile',s)
    if proof.returncode != 0:
        raise VerificationError('La signature numérique est invalide. L’installation est bloquée.')
    return p

def extract_verified(payload, dest):
    """Defence in depth: reject traversal, symlinks, duplicate entries and
    zip bombs even after verifying the exact signed archive."""
    try:
        with zipfile.ZipFile(payload) as z:
            infos = z.infolist()
            if len(infos)>MAX_ENTRIES or sum(i.file_size for i in infos)>MAX_UNPACKED:
                raise VerificationError('La structure du programme signé est inattendue.')
            seen = set()
            for item in infos:
                name = item.filename
                path = PurePosixPath(name)
                mode = item.external_attr >> 16
                kind = stat.S_IFMT(mode)
                if (not path.parts or path.parts[0] != 'Bing-Radar' or path.is_absolute()
                    or '\\' in name or ':' in name or any(part in ('..','.') for part in name.split('/'))
                    or name.rstrip('/') in seen or kind not in (0, stat.S_IFDIR, stat.S_IFREG)
                    or item.flag_bits & 1 or (item.is_dir() and kind == stat.S_IFREG)
                    or (not item.is_dir() and kind == stat.S_IFDIR)):
                    raise VerificationError('Un chemin ou un type de fichier du programme est inattendu.')
                seen.add(name.rstrip('/'))
            for item in infos:
                target = dest.joinpath(*PurePosixPath(item.filename).parts)
                if item.is_dir():
                    target.mkdir(parents=True,exist_ok=True)
                else:
                    target.parent.mkdir(parents=True,exist_ok=True)
                    with z.open(item) as src,target.open('xb') as out:
                        shutil.copyfileobj(src,out)
                    target.chmod(0o600)
        script = dest/'Bing-Radar/programme/installer.py'
        if not script.is_file(): raise VerificationError('Le programme d’installation signé est absent.')
        return script
    except (zipfile.BadZipFile,RuntimeError,OSError) as exc:
        raise VerificationError('Impossible de décompresser le programme signé. L’installation est bloquée.') from exc

def start_installer(script):
    # Isolated Python invocation. Only the now-verified program directory is
    # appended for local project imports. No user PYTHONPATH or current dir.
    command = [str(PYTHON),'-I','-c',
        'import sys, pathlib, runpy; p=pathlib.Path(sys.argv[1]); sys.path.insert(0,str(p.parent)); runpy.run_path(str(p),run_name="__main__")',
        str(script)]
    try:
        return subprocess.run(command, cwd=script.parent).returncode
    except OSError as exc:
        raise VerificationError('Impossible de démarrer le programme vérifié.') from exc

def main():
    try: dialog = Dialog()
    except Exception:
        # If graphical-dialog packages are unavailable, open instructions.
        try:
            subprocess.Popen(['/usr/bin/xdg-open',str(HERE.parent/'LISEZ-MOI.txt')],start_new_session=True)
        except OSError: pass
        return 1
    try:
        if os.getuid()==0:
            raise VerificationError('Ouvrez l’installateur dans votre session utilisateur habituelle, sans droits administrateur.')
        with tempfile.TemporaryDirectory(prefix='bing-radar-verification-') as tmp:
            root=Path(tmp)
            checked=verify_files(HERE,root)
            if not dialog.verify_ok():
                return 0
            unpacked=root/'extrait'
            unpacked.mkdir(mode=0o700)
            script=extract_verified(checked,unpacked)
            return start_installer(script)
    except VerificationError as exc:
        dialog.error('Vérification interrompue. Aucun programme n’a été installé.\n\n'+str(exc))
        return 1
    except Exception:
        dialog.error('La vérification ou le lancement a échoué. Si nécessaire, relancez l’installateur après avoir extrait le ZIP complet.')
        return 1

if __name__ == '__main__':
    raise SystemExit(main())
