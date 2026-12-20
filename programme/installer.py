#!/usr/bin/env python3
"""Bing & Radar: graphical, per-user installation for KDE Plasma."""
import importlib.util
import json
import http.client
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlencode
from security import VERSION, TOKEN_HEADER, read_token, new_token, open_https

TITLE = 'Bing & Radar'
APP = 'bing-radar-widget'
PLUGIN = 'org.local.bingradar'
PORT = 17844
HERE = Path(__file__).resolve().parent
DATA = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local/share')
CONFIG = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config')
CACHE = Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache') / APP
INSTALL = DATA / APP
APPLET = DATA / 'plasma/plasmoids' / PLUGIN
LOCATION = CONFIG / APP / 'location.json'
TOKEN_PATH = CONFIG / APP / 'access-token'
UNIT = CONFIG / 'systemd/user' / (APP + '.service')
AUTOSTART = CONFIG / 'autostart' / (APP + '.desktop')
MENU = DATA / 'applications' / (APP + '-configuration.desktop')
UNINSTALL_MENU = DATA / 'applications' / (APP + '-desinstallation.desktop')
PYTHON = Path('/usr/bin/python3') if Path('/usr/bin/python3').is_file() else Path(sys.executable)

def run(args, timeout=30):
    try:
        return subprocess.run([str(x) for x in args], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return subprocess.CompletedProcess(args, 127, '', '')

def put(path, content, mode=0o644):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write(content.encode('utf-8'))
    try:
        tmp.chmod(mode)
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)

def desktop_quote(value):
    # Desktop Entry specification: escape special characters within quotes.
    return '"' + str(value).replace('\\', '\\\\').replace('"', '\\"').replace('$', '\\$').replace('`', '\\`').replace('%', '%%') + '"'

def unit_quote(value):
    return '"' + str(value).replace('\\', '\\\\').replace('"', '\\"').replace('%', '%%').replace('$', '$$') + '"'

def desktop(name, args, comment, hidden=False):
    return ('[Desktop Entry]\nType=Application\nName=' + name + '\nComment=' + comment +
            '\nIcon=weather-showers\nTerminal=false\nStartupNotify=false\nCategories=Utility;\n' +
            ('NoDisplay=true\n' if hidden else '') + 'Exec=' + ' '.join(desktop_quote(x) for x in args) + '\n')

class Dialog:
    def __init__(self):
        self.tool = shutil.which('kdialog') or shutil.which('zenity')
        self.kde = bool(self.tool and Path(self.tool).name == 'kdialog')
        if not self.tool:
            import tkinter as tk
            from tkinter import messagebox, simpledialog
            self.tk, self.msg, self.simple = tk, messagebox, simpledialog
            self.root = tk.Tk()
            self.root.withdraw()

    def call(self, *args):
        return subprocess.run([self.tool, '--title', TITLE, *args], capture_output=True, text=True)

    def info(self, message):
        if self.tool: self.call('--msgbox', message) if self.kde else self.call('--info', '--text=' + message)
        else: self.msg.showinfo(TITLE, message)

    def error(self, message):
        if self.tool: self.call('--error', message) if self.kde else self.call('--error', '--text=' + message)
        else: self.msg.showerror(TITLE, message)

    def ask(self, message):
        if self.tool:
            return self.call('--yesno', message).returncode == 0 if self.kde else self.call('--question', '--text=' + message).returncode == 0
        return self.msg.askyesno(TITLE, message)

    def entry(self, message, value=''):
        if self.tool:
            r = self.call('--inputbox', message, value) if self.kde else self.call('--entry', '--text=' + message, '--entry-text=' + value)
            return r.stdout.rstrip('\n') if r.returncode == 0 else None
        return self.simple.askstring(TITLE, message, initialvalue=value, parent=self.root)

    def choose(self, message, labels):
        if self.tool:
            entries = [v for i, label in enumerate(labels) for v in (str(i), label)]
            r = self.call('--menu', message, *entries) if self.kde else self.call('--list', '--text=' + message, '--column=ID', '--column=Ville', '--hide-column=1', '--width=650', '--height=420', *entries)
            if r.returncode != 0: return None
            try:
                i = int(r.stdout.strip())
                return i if 0 <= i < len(labels) else None
            except ValueError: return None
        tk = self.tk
        win = tk.Toplevel(self.root)
        win.title(TITLE); win.geometry('680x420')
        tk.Label(win, text=message, anchor='w', wraplength=650).pack(fill='x', padx=14, pady=12)
        frame = tk.Frame(win); frame.pack(fill='both', expand=True, padx=14)
        bar = tk.Scrollbar(frame); bar.pack(side='right', fill='y')
        box = tk.Listbox(frame, yscrollcommand=bar.set, exportselection=False); box.pack(fill='both', expand=True)
        bar.config(command=box.yview)
        for label in labels: box.insert('end', label)
        answer = []
        def select(*_):
            if box.curselection(): answer.append(box.curselection()[0]); win.destroy()
        box.bind('<Double-Button-1>', select)
        tk.Button(win, text='Sélectionner', command=select).pack(side='right', padx=14, pady=12)
        tk.Button(win, text='Annuler', command=win.destroy).pack(side='right', pady=12)
        win.grab_set(); win.wait_window()
        return answer[0] if answer else None

def search(query):
    uri = 'https://geocoding-api.open-meteo.com/v1/search?' + urlencode({'name':query, 'count':50, 'language':'fr', 'format':'json'})
    with open_https(uri, timeout=12) as result:
        raw = result.read(1_000_001)
        if len(raw) > 1_000_000: raise ValueError('Réponse trop volumineuse')
        obj = json.loads(raw)
    from service import valid_coordinates
    return [r for r in obj.get('results', []) if isinstance(r,dict) and r.get('name') and valid_coordinates(r)]

def city_label(r):
    parts = [str(r.get(k) or '') for k in ('name','admin2','admin1','country')]
    return ' — '.join(dict.fromkeys(x for x in parts if x))

def choose_location(dialog, previous=''):
    value = previous
    while True:
        query = dialog.entry('Recherchez votre ville ou saisissez son code postal.\n\nLa météo et le radar seront centrés sur le lieu choisi.', value)
        if query is None: return None
        query = ' '.join(query.split())
        value = query
        if not 2 <= len(query) <= 160:
            dialog.error('Saisissez au moins deux caractères.'); continue
        try: results = search(query)
        except Exception:
            dialog.error('Impossible de joindre le service de recherche. Vérifiez votre connexion Internet, puis réessayez.')
            continue
        if not results:
            dialog.error('Aucune commune trouvée. Vérifiez le nom ou essayez un code postal.'); continue
        labels = [city_label(r) + '  (' + str(round(r['latitude'],3)) + ', ' + str(round(r['longitude'],3)) + ')' for r in results]
        index = dialog.choose('Sélectionnez le lieu exact dans la liste des résultats.', labels)
        if index is None: continue
        selected = results[index]
        if dialog.ask('Lieu sélectionné :\n\n' + city_label(selected) + '\n\nConfirmer ce choix ?'):
            fields = ('name','admin1','admin2','country','country_code','latitude','longitude','timezone','id','feature_code')
            return {'query':query, 'country_code':str(selected.get('country_code') or '').upper(),
                    'selected':{k:selected[k] for k in fields if k in selected}}

def plasma_major():
    r = run(['plasmashell','--version'], 10)
    m = re.search(r'plasmashell\s+([56])\.', r.stdout + r.stderr)
    if m: return int(m.group(1))
    r = run(['dpkg-query','-W','-f=${Version}','plasma-workspace'])
    m = re.search(r'(?:^|:)([56])\.',r.stdout)
    if m: return int(m.group(1))
    raise RuntimeError('KDE Plasma 5 ou 6 n’a pas été détecté.')

def health():
    try:
        key = read_token(TOKEN_PATH)
        conn = http.client.HTTPConnection('127.0.0.1', PORT, timeout=1)
        try:
            conn.request('GET', '/health', headers={TOKEN_HEADER:key})
            r = conn.getresponse()
            body = json.loads(r.read(1024))
            return r.status == 200 and body.get('service') == APP and body.get('version') == VERSION
        finally: conn.close()
    except Exception: return False

def stop_service():
    run(['systemctl','--user','stop',APP+'.service'])
    pid_file = CACHE / 'service.pid'
    try:
        pid = int(pid_file.read_text())
        proc = Path('/proc') / str(pid)
        if proc.stat().st_uid == os.getuid() and str(INSTALL/'service.py').encode() in (proc/'cmdline').read_bytes().split(b'\0'):
            os.kill(pid, signal.SIGTERM)
    except (OSError, ValueError): pass
    pid_file.unlink(missing_ok=True)

def start_service(restart=False):
    if restart: stop_service()
    if health(): return True
    run(['systemctl','--user','daemon-reload'])
    result = run(['systemctl','--user','start',APP+'.service'])
    if result.returncode != 0:
        CACHE.mkdir(parents=True,exist_ok=True)
        with (CACHE/'service.log').open('ab') as log:
            proc = subprocess.Popen([str(PYTHON),str(INSTALL/'service.py'),'--serve'],
                                    stdin=subprocess.DEVNULL,stdout=log,stderr=log,start_new_session=True)
        put(CACHE/'service.pid', str(proc.pid), 0o600)
    for _ in range(30):
        if health(): return True
        time.sleep(.25)
    return False

def private_dir(path):
    if path.is_symlink(): raise RuntimeError('Le dossier privé du widget est un lien symbolique.')
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if path.stat().st_uid != os.getuid(): raise RuntimeError('Dossier du widget appartenant à un autre compte.')
    path.chmod(0o700)

def ensure_token():
    private_dir(TOKEN_PATH.parent)
    try: return read_token(TOKEN_PATH)
    except (OSError,ValueError):
        if TOKEN_PATH.is_symlink(): raise RuntimeError('Clé du widget non valide.')
        token = new_token()
        put(TOKEN_PATH,token+'\n',0o600)
        return token

def install_files(major, location):
    stop_service()
    private_dir(INSTALL)
    private_dir(CACHE)
    private_dir(CACHE/'media')
    token = ensure_token()
    for f in ('service.py','installer.py','security.py'):
        if HERE/f != INSTALL/f:
            shutil.copy2(HERE/f,INSTALL/f)
    folder = APPLET
    folder.parent.mkdir(parents=True, exist_ok=True)
    # Prepare a complete applet, then replace only our own folder.
    temp = Path(tempfile.mkdtemp(prefix='.bing-radar-', dir=folder.parent))
    backup = None
    try:
        (temp/'contents/ui').mkdir(parents=True)
        (temp/'contents/config').mkdir()
        for f in ('Widget.qml','ActionButton.qml','configAppearance.qml'):
            shutil.copy2(HERE/'ui'/f,temp/'contents/ui'/f)
        put(temp/'contents/ui/LocalSettings.qml',
            'import QtQuick 2.15\nQtObject {\n    readonly property string token: '+json.dumps(token)+
            '\n    readonly property string mediaDirectory: '+json.dumps((CACHE/'media').resolve().as_uri())+'\n}\n',0o600)
        ver = HERE / ('plasma'+str(major))
        shutil.copy2(ver/'main.qml',temp/'contents/ui/main.qml')
        shutil.copy2(ver/'metadata.json',temp/'metadata.json')
        shutil.copy2(ver/'config.qml',temp/'contents/config/config.qml')
        shutil.copy2(HERE/'main.xml',temp/'contents/config/main.xml')
        if folder.exists():
            backup = temp.with_name(temp.name+'-old'); folder.rename(backup)
        temp.rename(folder)
    except Exception:
        if backup and backup.exists() and not folder.exists(): backup.rename(folder)
        raise
    finally:
        if temp.exists(): shutil.rmtree(temp)
        if backup and backup.exists() and folder.exists(): shutil.rmtree(backup)
    put(LOCATION,json.dumps(location,ensure_ascii=False,indent=2),0o600)
    script = INSTALL/'installer.py'
    command = [PYTHON, script]
    put(UNIT, '[Unit]\nDescription=Bing & Radar - service local\n[Service]\nType=simple\nExecStart='+
        ' '.join(unit_quote(v) for v in (PYTHON,INSTALL/'service.py','--serve'))+
        '\nRestart=on-failure\nRestartSec=5\nNoNewPrivileges=yes\nUMask=0077\nLockPersonality=yes\nRestrictRealtime=yes\nRestrictSUIDSGID=yes\nSystemCallArchitectures=native\nLimitNOFILE=128\nLimitCORE=0\nTasksMax=48\nMemoryMax=512M\nEnvironment='+unit_quote('XDG_CONFIG_HOME='+str(CONFIG))+
        '\nEnvironment='+unit_quote('XDG_CACHE_HOME='+str(CACHE.parent))+'\n')
    put(AUTOSTART,desktop(TITLE,command+['--start-service'],'Démarrage du service météo',True))
    put(MENU,desktop('Configurer Bing & Radar',command+['--configure'],'Choisir la ville et actualiser la météo'))
    put(UNINSTALL_MENU,desktop('Désinstaller Bing & Radar',command+['--uninstall'],'Retirer le widget et son service local'))
    run(['kbuildsycoca'+str(major)], 15)

def plasma_script(script):
    # Plasma's own desktop scripting API, no edits to Plasma's config files.
    for name in ('qdbus6','qdbus','qdbus-qt5'):
        path = shutil.which(name)
        if path:
            r = run([path,'org.kde.plasmashell','/PlasmaShell','org.kde.PlasmaShell.evaluateScript',script],10)
            if r.returncode == 0: return r.stdout
    r = run(['busctl','--user','call','org.kde.plasmashell','/PlasmaShell','org.kde.PlasmaShell','evaluateScript','s',script],10)
    return r.stdout if r.returncode == 0 else None

def add_widget():
    script = """var ds = desktops(); var found = false;
for (var i = 0; i < ds.length; i++) {
 var ws = ds[i].widgets();
 for (var j = 0; j < ws.length; j++) if (ws[j].type === '%s') found = true;
}
if (!found && ds.length) ds[0].addWidget('%s');""" % (PLUGIN, PLUGIN)
    return plasma_script(script) is not None

def remove_widget(plugin):
    # Only plugin IDs discovered from metadata or owned by this application.
    if not re.fullmatch(r'[A-Za-z0-9._-]+', plugin): return
    plasma_script("""var ds = desktops(); for(var i=0;i<ds.length;i++){var ws=ds[i].widgets();for(var j=0;j<ws.length;j++)if(ws[j].type==='%s')ws[j].remove();}""" % plugin)

def legacy_packages():
    # Recognize the previous app by its original localhost endpoint and UI,
    # then query package ownership rather than embedding its historical name.
    results = []
    for path in Path('/usr/share/plasma/plasmoids').glob('*/contents/ui/Widget.qml'):
        try:
            qml = path.read_text()
            if 'http://127.0.0.1:17843' not in qml or 'Radar des précipitations' not in qml or 'Image du jour' not in qml: continue
            root = path.parents[2]
            meta = json.loads((root/'metadata.json').read_text())
            plugin = meta['KPlugin']['Id']
            if not str(meta['KPlugin']['Name']).startswith(TITLE) or not re.fullmatch(r'[A-Za-z0-9._-]+',plugin): continue
            owner = run(['dpkg-query','-S',path]).stdout.split(': ',1)[0].strip()
            if re.fullmatch(r'[a-z0-9][a-z0-9+.-]+',owner) and owner != APP:
                results.append((owner,plugin))
        except (OSError,ValueError,KeyError): continue
    return list(dict.fromkeys(results))

def migrate(dialog):
    previous = legacy_packages()
    if not previous: return
    if not dialog.ask('Une ancienne version de Bing & Radar a été détectée.\n\nVoulez-vous la retirer pour ne garder que le nouveau widget ?\nUne autorisation administrateur pourra être demandée. Vos images téléchargées seront conservées.'):
        return
    if not shutil.which('pkexec'):
        dialog.info('La nouvelle version est installée. Retirez l’ancien widget depuis le mode édition du bureau et son ancien paquet dans Discover.'); return
    names = [name for name,_ in previous]
    # No shell, no autoremove and only the verified package owner(s).
    for name in names: run(['systemctl','--user','stop',name+'.service'])
    result = run(['pkexec','/usr/bin/apt-get','-y','--no-auto-remove','remove',*names],180)
    if result.returncode == 0:
        for _,plugin in previous: remove_widget(plugin)
    else:
        for name in names: run(['systemctl','--user','start',name+'.service'])
        dialog.info('La suppression de l’ancienne version n’a pas abouti. La nouvelle version reste installée. Vous pouvez retirer l’ancien widget depuis le bureau.')

def dependencies(dialog):
    r = run([PYTHON,'-c','import PIL; from PIL import Image, ImageDraw, ImageFont, ImageOps'])
    if r.returncode == 0: return True
    if shutil.which('pkexec') and dialog.ask('Le composant Python Pillow est nécessaire aux images et au radar.\n\nInstaller ce composant avec une autorisation administrateur ?'):
        r = run(['pkexec','/usr/bin/apt-get','-y','install','python3-pil'],240)
        if r.returncode == 0 and run([PYTHON,'-c','from PIL import Image, ImageDraw, ImageFont, ImageOps']).returncode == 0: return True
    dialog.error('Le composant python3-pil est nécessaire. Installez-le depuis votre gestionnaire de logiciels, puis relancez l’installateur.')
    return False

def previous_city():
    try: return json.loads(LOCATION.read_text()).get('query','')
    except (OSError,ValueError): return ''

def uninstall(dialog):
    if not dialog.ask('Retirer Bing & Radar et son service de votre session ?\n\nLes images téléchargées ne seront pas supprimées.'): return
    remove_widget(PLUGIN); stop_service()
    for path in (AUTOSTART, UNIT, MENU, UNINSTALL_MENU): path.unlink(missing_ok=True)
    for path in (APPLET, INSTALL, CONFIG/APP, CACHE):
        if path.is_dir(): shutil.rmtree(path)
    run(['systemctl','--user','daemon-reload'])
    dialog.info('Bing & Radar a été désinstallé.')

def main():
    if '--start-service' in sys.argv:
        return 0 if start_service() else 1
    try: dialog = Dialog()
    except Exception:
        # Open the documentation graphically rather than launch a terminal.
        readme = HERE.parent/'LISEZ-MOI.txt'
        if readme.exists(): run(['xdg-open',readme])
        return 1
    try:
        if os.getuid() == 0:
            dialog.error('Lancez l’installation depuis votre session normale.'); return 1
        if '--uninstall' in sys.argv:
            uninstall(dialog); return 0
        if '--configure' in sys.argv:
            location = choose_location(dialog, previous_city())
            if location is None: return 0
            put(LOCATION,json.dumps(location,ensure_ascii=False,indent=2),0o600)
            if start_service(restart=True): dialog.info('Ville modifiée : '+city_label(location['selected'])+'\n\nLa météo et le radar vont s’actualiser.')
            else: dialog.error('Le réglage est enregistré, mais le service n’a pas démarré. Relancez la configuration.')
            return 0
        major = plasma_major()
        upgrading = APPLET.exists()
        if not dialog.ask('Bing & Radar est un widget indépendant destiné à un usage personnel non commercial.\n\nLes services météo reçoivent la ville ou le code postal recherché, les coordonnées du lieu choisi et des requêtes cartographiques. Bing peut recevoir des demandes d’images et de métadonnées. Ces services voient votre adresse IP. Aucun compte n’est requis.\n\nLes images restent sur votre ordinateur et ne doivent pas être redistribuées sans autorisation.\n\nContinuer l’installation ?'): return 0
        if not dependencies(dialog): return 1
        location = choose_location(dialog, previous_city())
        if location is None: return 0
        install_files(major,location)
        if not start_service(restart=True):
            dialog.error('Le widget a été installé, mais le service local n’a pas démarré. Réessayez en ouvrant Configurer Bing & Radar dans le menu des applications.')
            return 1
        added = False
        if dialog.ask('Installation réussie !\n\nVoulez-vous ajouter Bing & Radar automatiquement sur le bureau ?'):
            added = add_widget()
        migrate(dialog)
        if upgrading:
            if dialog.ask('Le widget a été mis à jour. Pour charger la nouvelle interface sécurisée, Plasma doit être actualisé. Voulez-vous redémarrer uniquement le bureau Plasma ? Vos applications resteront ouvertes.'):
                r=run(['systemctl','--user','restart','plasma-plasmashell.service'],20)
                if r.returncode != 0:
                    dialog.info('Reconnectez-vous à votre session KDE pour charger la nouvelle interface.')
            else:
                dialog.info('Reconnectez-vous à votre session KDE pour charger la nouvelle interface.')
        dialog.info('Bing & Radar est prêt.\n\n'+city_label(location['selected'])+
            ('\n\nLe widget a été demandé au bureau.' if added else '')+
            '\n\nSi le widget n’apparaît pas : clic droit sur le bureau → Ajouter des composants graphiques → Bing & Radar.\n\nPour changer de ville : ouvrez Configurer Bing & Radar dans le menu des applications. La première actualisation peut prendre quelques instants.')
        return 0
    except Exception as exc:
        dialog.error('L’opération n’a pas pu se terminer.\n\n'+str(exc))
        return 1

if __name__ == '__main__':
    raise SystemExit(main())
