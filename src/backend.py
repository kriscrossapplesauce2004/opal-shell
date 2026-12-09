#!/usr/bin/env python3
"""Opal's optional Linux adapters. JSON-lines only; no shell-evaluated user input."""
import sys, os, json, subprocess, threading, time, pathlib, shutil, glob, select, struct, math, ast, operator, re, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from wallpaper_service import DEFAULTS as WALLPAPER_DEFAULTS, local_image, generate, valid_preference, image_library, browse_images
HOME = pathlib.Path.home()
# OPAL_STATE_DIR moves all state for a separate instance, such as the nested phone session.
STATE_DIR = pathlib.Path(os.environ['OPAL_STATE_DIR']) if os.environ.get('OPAL_STATE_DIR') else HOME / '.local/state/opal'
STORE = STATE_DIR / 'preferences.json'
lock = threading.Lock()
prefs_lock = threading.Lock()
JSON_SEPARATORS = (',', ':')
system_osk = None
# Quick Settings tile identifiers. The shell can reorder or hide these, but not add unknown ones.
QUICK_TILE_IDS = ('wifi','bluetooth','dnd','awake','theme','saver','mic','keyboard','motion','capture','autohide','clipboard','focus','convergence','android','media','devices')
QUICK_TILE_DEFAULT = ('wifi','bluetooth','dnd','awake','theme','saver','mic','keyboard')
def emit(data):
    with lock:
        print(json.dumps(data), flush=True)
@lru_cache(maxsize=64)
def command_available(name):
    return bool(shutil.which(name))

def run(*args, timeout=1.4):
    if not command_available(args[0]): return ''
    try: return subprocess.check_output(args, stderr=subprocess.DEVNULL, timeout=timeout).decode().strip()
    except (OSError, subprocess.SubprocessError): return ''
def spawn(args, env=None):
    try: subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, env=env)
    except OSError: emit({'event':'message', 'text':f'{args[0]} is not installed'})
BAR_STYLES = ('islands','dock','split','edge')
SHEET_SECTION_IDS = ('sliders','tiles','media','notifications','calendar','monitor','clipboard','focus','battery','devices')
SHEET_SECTION_DEFAULT = ('sliders','tiles','media','notifications')
PHONE_WIDGETS = ('glance','stack','media','calendar','battery','focus','photos','devices','clock','live','files')
def valid_phone_home(value):
    """Phone home layout: up to 8 pages of widgets and items; items are app ids, small folders, ~/Desktop files as {'path'}, or None for an empty cell."""
    def app_id(v): return isinstance(v,str) and 0<len(v)<300
    def item(v):
        if v is None or app_id(v): return True
        if isinstance(v,dict) and set(v)=={'path'}: return isinstance(v['path'],str) and v['path'].startswith('/') and 1<len(v['path'])<4096
        if isinstance(v,dict) and set(v)=={'pair','ratio'}: return isinstance(v['pair'],list) and len(v['pair'])==2 and all(map(app_id,v['pair'])) and type(v['ratio']) in (int,float) and .25<=v['ratio']<=.75
        return isinstance(v,dict) and set(v)=={'folder','apps'} and isinstance(v['folder'],str) and len(v['folder'])<=40 and isinstance(v['apps'],list) and 0<len(v['apps'])<=24 and all(map(app_id,v['apps']))
    if not isinstance(value,dict) or set(value)!={'pages'} or not isinstance(value['pages'],list) or not 0<len(value['pages'])<=8: return False
    for page in value['pages']:
        if not isinstance(page,dict) or set(page)!={'widgets','items'}: return False
        widgets,items=page['widgets'],page['items']
        # A widget is a kind name, or a kind with its size in grid cells.
        def widget(w):
            if isinstance(w,str): return w in PHONE_WIDGETS
            return isinstance(w,dict) and set(w)=={'kind','w','h'} and w['kind'] in PHONE_WIDGETS and type(w['w']) is int and type(w['h']) is int and 1<=w['w']<=8 and 1<=w['h']<=4
        kinds=[w if isinstance(w,str) else w.get('kind') if isinstance(w,dict) else None for w in widgets] if isinstance(widgets,list) else []
        if not isinstance(widgets,list) or len(widgets)>6 or len(set(kinds))!=len(kinds) or not all(map(widget,widgets)): return False
        if not isinstance(items,list) or len(items)>96 or not all(map(item,items)): return False
    return True

import system_tools
import activity_signals
import search_files
import home_data, weather, calendar_events, shell_prefs
import floating_mode
import theme_export
import omarchy_themes
import file_browse
import waydroid_bridge, waydroid_setup, android_store
import capture_service
import routines_engine

TIME = re.compile(r'([01]\d|2[0-3]):[0-5]\d')
PROFILE_KEYS = ('barStyle','iconStyle','quickTiles','sheetSections','light','palette','dynamicColors','dynamicPalette','colorScheme','glass','wallpaperPath','wallpaperFit','wallpaperDim','mode','taskbarCenter','taskbarLabels','taskbarClockDate','taskbarAutoHide','reduceMotion','desktopWidgets','resumeSuggestions','look','lookSurfaces','lookBlur','lookEdges','lookShadows','lookAppTransparency')
def valid_schedules(value):
    """Night light, dark mode and Do not disturb schedules: sun times or custom times."""
    if not isinstance(value,dict) or not set(value)<={'nightLight','darkMode','dnd'}: return False
    for item in value.values():
        if not isinstance(item,dict) or not set(item)<={'enabled','mode','from','to','temperature'}: return False
        if type(item.get('enabled',False)) is not bool or item.get('mode','custom') not in ('sun','custom'): return False
        if any(k in item and not (isinstance(item[k],str) and TIME.fullmatch(item[k])) for k in ('from','to')): return False
        if 'temperature' in item and (type(item['temperature']) is not int or not 2500<=item['temperature']<=6500): return False
    return True
def valid_dock_choices(value):
    if not isinstance(value,dict) or len(value)>16: return False
    for name,c in value.items():
        if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,64}',name) or not isinstance(c,dict) or set(c)-{'mode','phoneMode','resolution','scale'}: return False
        if c.get('mode') not in ('desktop','console','phone','mirror') or c.get('phoneMode') not in ('trackpad','screen','panel'): return False
        if not isinstance(c.get('resolution',''),str) or len(c.get('resolution',''))>40 or type(c.get('scale',1)) not in (int,float) or not .5<=c.get('scale',1)<=4: return False
    return True
def valid_theme_sync(value):
    if not isinstance(value,dict) or set(value)-{'font','iconTheme','cursorTheme','cursorSize','fontSize'}: return False
    text=lambda v: isinstance(v,str) and len(v)<=120 and not any(ch in v for ch in '\n\r\0')
    return all(text(v) for k,v in value.items() if k in ('font','iconTheme','cursorTheme')) and all(type(value[k])==int and lo<=value[k]<=hi for k,lo,hi in (('cursorSize',16,128),('fontSize',6,32)) if k in value)
LOOK_SURFACES = ('panels','menus','bars','widgets','shade','lock')
def valid_look(key, value):
    """The Look: a preset, per-surface overrides and four effect switches."""
    if key=='look': return value in ('glass','mixed','material')
    if key=='lookSurfaces': return isinstance(value,dict) and set(value)<=set(LOOK_SURFACES) and all(v in ('glass','solid') for v in value.values())
    return key in ('lookBlur','lookEdges','lookShadows','lookAppTransparency') and type(value)==bool
def valid_profiles(value):
    if not isinstance(value,dict) or len(value)>10: return False
    return all(isinstance(name,str) and 0<len(name)<=40 and isinstance(saved,dict) and set(saved)<=set(PROFILE_KEYS) for name,saved in value.items())

def load():
    base = {'mode':'auto', 'palette':0, 'light':False, 'dnd':False, 'glass':0.78, 'favorites':[], 'recent':[], 'wallpaper':0, 'pinsConfigured':False, 'taskbarAutoHide':False, 'taskbarLabels':True, 'phoneButtons':False, 'controllerLayout':'standard'}
    base['displayModes'] = {}
    base['phoneDisplay'] = ''
    base['taskbarOrder'] = []
    base['reduceMotion'] = False
    base['taskbarCenter'] = False
    base['taskbarClockDate'] = True
    base['barStyle'] = 'islands'
    base['iconStyle'] = 'raw'
    base['gamePins'] = []
    base['autoRotate'] = True
    base['themeExport'] = []
    base['themeSync'] = {}
    base['linkEnabled'] = False
    base['linkClipboard'] = True
    base['linkSession'] = True
    base['linkImportKde'] = True
    base['schedules'] = {}
    base['profiles'] = {}
    base['sheetSections'] = list(SHEET_SECTION_DEFAULT)
    base['quickTiles'] = list(QUICK_TILE_DEFAULT)
    base['phoneRows'] = 5
    base['waydroidSyncTheme'] = True
    base['waydroidAutoPosture'] = True
    base['waydroidBadge'] = True
    base['waydroidAspects'] = {}
    base['lockScramblePin'] = False
    base['routines'] = [dict(r) for r in routines_engine.DEFAULT_ROUTINES]
    base['activeModes'] = []
    base.update(WALLPAPER_DEFAULTS)

    try: base.update(json.loads(STORE.read_text()))
    except (OSError, ValueError): pass
    return base
prefs = load()
night_light = system_tools.NightLight()
WAYDROID = waydroid_bridge.WaydroidBridge(emit)
WAYDROID_SETUP = waydroid_setup.Installer(emit, WAYDROID)
ANDROID_STORE = android_store.Store(emit, WAYDROID)
CAPTURE = capture_service.CaptureService(emit)

GREETER_CACHE = pathlib.Path(os.environ.get('OPAL_GREETER_CACHE', '/var/cache/opal-greeter'))
GREETER_KEYS = ('light','palette','dynamicColors','dynamicPalette','colorScheme','wallpaperDim','reduceMotion')
def sync_greeter_theme(values=None, cache=None):
    """Copy theme roles and the wallpaper into the greeter cache when the installer made it writable for this user."""
    values = prefs if values is None else values
    cache = GREETER_CACHE if cache is None else cache
    if not cache.is_dir() or not os.access(cache, os.W_OK): return False
    theme = {key: values[key] for key in GREETER_KEYS if key in values}
    source = str(values.get('wallpaperPath') or '')
    if source.startswith('file://'):
        path = pathlib.Path(urllib.parse.unquote(source[7:]))
        if path.is_file() and path.suffix.lower() in ('.png','.jpg','.jpeg','.webp'):
            target = cache / ('wallpaper' + path.suffix.lower())
            try:
                if not target.exists() or target.stat().st_size != path.stat().st_size or target.stat().st_mtime < path.stat().st_mtime:
                    temp = target.with_suffix('.tmp'); shutil.copyfile(path, temp); temp.chmod(0o644); temp.replace(target)
                theme['wallpaperPath'] = target.as_uri()
            except OSError:
                pass
    temp = cache / 'theme.tmp'
    try:
        temp.write_text(json.dumps(theme, separators=JSON_SEPARATORS)); temp.chmod(0o644); temp.replace(cache / 'theme.json')
    except OSError:
        return False
    return True

def save():
    STORE.parent.mkdir(parents=True, exist_ok=True)
    temp = STORE.with_suffix('.tmp')
    temp.write_text(json.dumps(prefs, separators=JSON_SEPARATORS))
    temp.replace(STORE)
    emit({'event':'preferences', 'data':prefs.copy()})
    if system_osk: system_osk.refresh(prefs)
    threading.Thread(target=sync_greeter_theme,args=(prefs.copy(),),daemon=True).start()
    if (prefs.get('linkEnabled') is True)!=(LINK['service'] is not None): threading.Thread(target=link_apply,daemon=True).start()

def exit_with_parent():
    """Ask Linux to send SIGTERM to this child when the backend dies, so a reload never leaves an orphan keyboard."""
    try:
        import ctypes, signal as signals
        ctypes.CDLL('libc.so.6',use_errno=True).prctl(1,signals.SIGTERM,0,0,0)
    except (OSError,AttributeError):
        pass

VIRTUAL_KEYBOARD_WORDS=('virtual','uinput','ydotool','input-remapper','keyd','kanata','power button','sleep button','video bus','consumer control','system control','hotkeys','wmi')

def physical_keyboard_present(devices=None):
    """Report a real hardware keyboard: a kernel keyboard handler with LED support that is not a known virtual device."""
    try:
        text=devices if devices is not None else pathlib.Path('/proc/bus/input/devices').read_text(errors='replace')
    except OSError:
        return False
    for block in text.split('\n\n'):
        name=re.search(r'^N: Name="([^"]*)"',block,re.M)
        handlers=re.search(r'^H: Handlers=(.*)$',block,re.M)
        events=re.search(r'^B: EV=([0-9a-f]+)',block,re.M)
        if not (name and handlers and events):continue
        if 'kbd' not in handlers.group(1).split():continue
        # EV bit 17 is LED: full keyboards have lock lights, media buttons and remotes do not.
        if not int(events.group(1),16)&(1<<17):continue
        if any(word in name.group(1).lower() for word in VIRTUAL_KEYBOARD_WORDS):continue
        return True
    return False

def keyboard_command():
    """Return the system keyboard argument list and its name. Borealis is preferred; Squeekboard is the fallback."""
    override=os.environ.get('OPAL_KEYBOARD','')
    candidates=[override] if override else []
    candidates+=[shutil.which('opal-keyboard') or '',str(HOME/'.local'/'bin'/'opal-keyboard')]
    for path in candidates:
        if path and os.access(path,os.X_OK) and pathlib.Path(path).is_file():
            # Borealis reads the Opal preference file itself, so it needs no theme wrapper.
            return [path],'Borealis'
    squeekboard=shutil.which('squeekboard')
    launcher=pathlib.Path(__file__).with_name('osk_theme.py')
    if squeekboard and launcher.is_file():
        return [sys.executable,str(launcher),'--preferences',str(STORE),'--',squeekboard],'Squeekboard'
    return None,'No system keyboard is installed (Borealis or Squeekboard)'

class SystemOsk:
    def __init__(self):
        self.process = None
        self.generation = 0
        self.signature = ''
        self.name = 'System keyboard'
        self.hardware = False
        self.explicit = False
        self.lock = threading.Lock()

    def theme_signature(self, values):
        subset={key:values.get(key) for key in ('light','palette','dynamicColors','dynamicPalette','colorScheme')}
        return json.dumps(subset, sort_keys=True, separators=JSON_SEPARATORS)

    def publish(self, available, running, detail='', visible=False):
        emit({'event':'systemOsk','available':bool(available),'running':bool(running),'visible':bool(visible),'detail':detail,'hardware':bool(self.hardware)})

    def visible(self):
        commands=[]
        if command_available('gdbus'):
            commands.append(['gdbus','call','--session','--dest','sm.puri.OSK0','--object-path','/sm/puri/OSK0','--method','org.freedesktop.DBus.Properties.Get','sm.puri.OSK0','Visible'])
        if command_available('busctl'):
            commands.append(['busctl','--user','get-property','sm.puri.OSK0','/sm/puri/OSK0','sm.puri.OSK0','Visible'])
        for command in commands:
            try:
                reply=subprocess.check_output(command,stderr=subprocess.DEVNULL,timeout=.8,text=True).strip().lower()
            except (OSError,subprocess.SubprocessError):
                continue
            if 'true' in reply:return True
            if 'false' in reply:return False
        return None

    def wait_ready(self, process, generation):
        for _ in range(40):
            with self.lock:
                if generation!=self.generation or process is not self.process:return
            if process.poll() is not None:return
            visible=self.visible()
            if visible is not None:
                self.publish(True,True,'Wayland input method',visible)
                return
            time.sleep(.1)
        self.publish(True,False,self.name+' did not register its session D-Bus service')

    def set_visible(self, visible):
        if not self.process or self.process.poll() is not None:
            if not visible:return True
            self.start(explicit=True)
        deadline=time.monotonic()+2.5
        while time.monotonic()<deadline:
            if self.visible() is not None:break
            time.sleep(.05)
        commands=[]
        value='true' if visible else 'false'
        if command_available('gdbus'):
            commands.append(['gdbus','call','--session','--dest','sm.puri.OSK0','--object-path','/sm/puri/OSK0','--method','sm.puri.OSK0.SetVisible',value])
        if command_available('busctl'):
            commands.append(['busctl','--user','call','sm.puri.OSK0','/sm/puri/OSK0','sm.puri.OSK0','SetVisible','b',value])
        for command in commands:
            try:
                subprocess.run(command,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=1,check=True)
                self.publish(True,True,'Wayland input method',visible)
                return True
            except (OSError,subprocess.SubprocessError):
                continue
        self.publish(bool(keyboard_command()[0]),False,'System keyboard control is unavailable')
        return False

    def toggle(self):
        visible=self.visible()
        return self.set_visible(not bool(visible))

    def auto(self):
        """Run the keyboard only without a hardware keyboard, and follow keyboard hotplug."""
        threading.Thread(target=self.follow_hardware,daemon=True).start()

    def follow_hardware(self):
        last=None
        while True:
            present=physical_keyboard_present()
            if present!=last:
                last=present
                self.hardware=present
                with self.lock: running=bool(self.process and self.process.poll() is None)
                if present and running and not self.explicit:
                    self.stop()
                    self.publish(True,False,'Hidden while a hardware keyboard is connected')
                elif not present and not running:
                    self.start()
                elif present and not running:
                    self.publish(bool(keyboard_command()[0]),False,'Hidden while a hardware keyboard is connected')
            time.sleep(3)

    def start(self, explicit=False):
        self.explicit=explicit
        if os.environ.get('OPAL_SYSTEM_OSK','1') in ('0','false','no'):
            self.publish(False,False,'System keyboard disabled by OPAL_SYSTEM_OSK')
            return
        command,name=keyboard_command()
        if not command:
            self.publish(False,False,name)
            return
        # With a hardware keyboard, Borealis only appears on request, never on text focus.
        if name=='Borealis' and physical_keyboard_present():
            command=command+['--manual']
        with self.lock:
            if self.process and self.process.poll() is None: return
            self.generation+=1
            generation=self.generation
            self.name=name
            try:
                self.process=subprocess.Popen(command,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True,preexec_fn=exit_with_parent)
            except OSError as error:
                self.process=None
                self.publish(True,False,str(error))
                return
            process=self.process
            self.signature=self.theme_signature(prefs)
        self.publish(True,False,'Starting Wayland input method')
        threading.Thread(target=self.wait_ready,args=(process,generation),daemon=True).start()
        threading.Thread(target=self.watch,args=(process,generation),daemon=True).start()

    def watch(self, process, generation):
        code=process.wait()
        with self.lock:
            if generation!=self.generation or process is not self.process: return
            self.process=None
        detail=self.name+' exited' if code==0 else f'{self.name} exited with status {code}'
        self.publish(True,False,detail)

    def stop(self):
        with self.lock:
            self.generation+=1
            process=self.process
            self.process=None
        if not process or process.poll() is not None: return
        process.terminate()
        try: process.wait(timeout=1.5)
        except subprocess.TimeoutExpired:
            process.kill()
            try: process.wait(timeout=.5)
            except subprocess.TimeoutExpired: pass

    def restart(self):
        self.stop()
        self.start()

    def refresh(self, values):
        signature=self.theme_signature(values)
        if signature==self.signature: return
        self.signature=signature
        with self.lock: running=bool(self.process and self.process.poll() is None)
        # Borealis follows theme changes itself; only the Squeekboard wrapper needs a restart.
        if running and self.name!='Borealis': threading.Thread(target=self.restart,daemon=True).start()

def settings(which):
    choices = {
        'network': [['nm-connection-editor'], ['systemsettings','kcm_networkmanagement'], ['kitty','-e','nmtui']],
        'bluetooth': [['blueman-manager'], ['systemsettings','kcm_bluetooth']],
        'audio': [['pavucontrol'], ['systemsettings','kcm_pulseaudio']],
        'display': [['systemsettings','kcm_kscreen']],
        'files': [['xdg-open',str(HOME)]],
        'terminal': [['kitty'], ['foot'], ['alacritty']],
        'browser': [['xdg-open','https://www.google.com']],
        'steam': [['steam','-gamepadui']],
        'lock': [['loginctl','lock-session'], ['hyprlock']],
    }
    for cmd in choices.get(which, []):
        if shutil.which(cmd[0]): spawn(cmd); return
    emit({'event':'message','text':'No compatible application installed'})

CALCULATOR_OPS = {ast.Add:operator.add, ast.Sub:operator.sub, ast.Mult:operator.mul, ast.Div:operator.truediv, ast.Mod:operator.mod, ast.Pow:operator.pow}
def calculate(expr):
    # Deliberately tiny calculator, never Python eval or shell execution.
    def visit(n):
        if isinstance(n,ast.Constant) and type(n.value) in (int,float): return n.value
        if isinstance(n,ast.UnaryOp) and isinstance(n.op,(ast.UAdd,ast.USub)): return visit(n.operand) * (-1 if isinstance(n.op,ast.USub) else 1)
        if isinstance(n,ast.BinOp) and type(n.op) in CALCULATOR_OPS:
            a,b=visit(n.left),visit(n.right)
            if abs(a)>1e15 or abs(b)>1e15 or isinstance(n.op,ast.Pow) and abs(b)>12: raise ValueError()
            return CALCULATOR_OPS[type(n.op)](a,b)
        raise ValueError()
    try:
        if len(expr)>100: raise ValueError()
        value=visit(ast.parse(expr,mode='eval').body)
        if isinstance(value,complex) or not math.isfinite(value) or abs(value)>1e18: raise ValueError()
        return format(value,'.12g')
    except Exception: return ''

from clipboard_service import ClipboardHistory
def clipboard_emit(data):
    emit(data)
    # Opal Link: share new local clipboard text with paired devices.
    if data.get('event')=='clipboard' and data.get('items'):
        link_clipboard(data['items'][0].get('text',''))
def clipboard_source():
    # Optional: the focused app class tags a new clip. Other compositors give no source.
    if not os.environ.get('HYPRLAND_INSTANCE_SIGNATURE') or not shutil.which('hyprctl'): return ''
    try: return json.loads(subprocess.run(['hyprctl','-j','activewindow'],capture_output=True,text=True,timeout=1).stdout or '{}').get('class','')
    except (OSError,ValueError,AttributeError,subprocess.SubprocessError): return ''
clipboard = ClipboardHistory(clipboard_emit,clipboard_source)
def clipboard_open(identity):
    entry=clipboard.entry(identity)
    if not entry: return
    text=entry['text'].strip()
    if entry['kind']=='Link': link_open_url(text)
    elif entry['kind']=='Email' and shutil.which('xdg-open'): spawn(['xdg-open',text if text.startswith('mailto:') else 'mailto:'+text])
    elif entry['kind']=='Path':
        path=os.path.realpath(os.path.expanduser(text))
        if os.path.exists(path): spawn(['xdg-open',path])
        else: emit({'event':'message','text':'That path does not exist'})
    elif entry['kind']=='Image': spawn(['xdg-open',entry['image']])
from connectivity import Connectivity
connectivity = Connectivity(emit)
import display_ddc
ddc = display_ddc.Ddc(emit)
from hypr_actions import HyprActions
from convergence_policy import PREF_KEYS as CONVERGE_KEYS
from power_status import (connected_bluetooth_devices, cpu_governor,
                          merge_batteries, parse_bluetooth_battery,
                          parse_upower_batteries, primary_battery,
                          system_batteries)
hypr_actions = HyprActions()
import phone_commands, assistant, ai_features
import power_key
import game_profiles, gamescope_bridge
# Set when Opal runs as the gamescope shell; it then owns window roles, app focus and the frame limit.
GAMESCOPE=[None]
GAMES_LISTED = []


def publish_wallpapers(c):
    try:
        if c.get('browse'):
            data=browse_images(c.get('folder',''))
        else:
            data={'items':image_library(c.get('folder',''), prefs.get('wallpaperPath','')), 'folders':[], 'folder':'', 'parent':''}
        emit({'event':'wallpapers','request':c.get('request'), **data, 'error':''})
    except (ValueError, OSError) as error:
        emit({'event':'wallpapers','request':c.get('request'), 'items':[], 'error':str(error)})


def commands():
    for line in sys.stdin:
        try:
            c=json.loads(line); action=c.get('action')
            if action=='preference':
                key=c.get('key'); value=c.get('value')
                valid = key=='controllerLayout' and value in ('standard','nintendo') or key=='barStyle' and value in BAR_STYLES or key=='shelfDesign' and value in ('classic','live') or key=='iconStyle' and value in ('raw','squircle','themed') or key=='mode' and value in ('auto','desktop','phone','console') or key in ('palette','wallpaper') and type(value)==int and 0<=value<=3 or key in ('light','dnd','taskbarAutoHide','taskbarLabels','phoneButtons','reduceMotion','taskbarCenter','taskbarClockDate','autoRotate','onboarded','linkEnabled','linkClipboard','linkSession','linkImportKde','quickAccessGuide') and type(value)==bool or key=='glass' and type(value) in (int,float) and .45<=value<=1
                valid = valid or key=='themeExport' and isinstance(value,list) and all(v in system_tools.TARGETS for v in value) and len(set(value))==len(value)
                valid = valid or key=='themeSync' and valid_theme_sync(value)
                valid = valid or key=='schedules' and valid_schedules(value)
                valid = valid or key=='profiles' and valid_profiles(value)
                valid = valid or key=='dockChoices' and valid_dock_choices(value)
                valid = valid or key=='phoneHome' and valid_phone_home(value)
                valid = valid or key=='gamePins' and isinstance(value,list) and len(value)<=256 and all(isinstance(v,str) and 0<len(v)<300 for v in value) and len(set(value))==len(value)
                valid = valid or key=='sheetSections' and isinstance(value,list) and len(value)<=len(SHEET_SECTION_IDS) and all(v in SHEET_SECTION_IDS for v in value) and len(set(value))==len(value)
                valid = valid or key=='quickTiles' and isinstance(value,list) and len(value)<=len(QUICK_TILE_IDS) and all(v in QUICK_TILE_IDS for v in value) and len(set(value))==len(value)
                valid = valid or key=='phoneRows' and type(value)==int and 4<=value<=7
                valid = valid or valid_preference(key, value)
                valid = valid or home_data.valid_preference(key, value)
                valid = valid or phone_commands.valid_preference(key, value)
                valid = valid or key=='taskbarOrder' and isinstance(value,list) and len(value)<=128 and all(isinstance(v,str) and 0<len(v)<300 for v in value) and len(set(value))==len(value)
                valid = valid or key=='phoneDisplay' and isinstance(value,str) and 0<len(value)<=128 and all(ch.isalnum() or ch in '_.:-' for ch in value)
                valid = valid or key=='assistantMode' and value in ('ask','auto')
                valid = valid or key=='displayModes' and isinstance(value,dict) and len(value)<=32 and all(isinstance(k,str) and 0<len(k)<=200 and v in ('desktop','phone') for k,v in value.items())
                valid = valid or key in CONVERGE_KEYS and type(value)==bool
                valid = valid or key in ('floatingMode','respectCsd') and type(value)==bool
                valid = valid or key=='csdClasses' and isinstance(value,list) and all(isinstance(v,str) for v in value)
                valid = valid or key in ('omarchyFollow','omarchyWallpaper') and type(value)==bool
                valid = valid or key=='portalPicker' and value in ('touch','always','never') or key=='portalView' and value in ('grid','list')
                valid = valid or power_key.valid_preference(key, value)
                valid = valid or valid_look(key, value)
                valid = valid or key=='switcherScope' and value in ('all','workspace') or key=='switcherPreviews' and type(value)==bool
                valid = valid or game_profiles.valid_preference(key, value)
                valid = valid or waydroid_bridge.valid_preference(key, value)
                valid = valid or routines_engine.valid_preference(key, value)
                valid = valid or key=='lockScramblePin' and type(value)==bool
                valid = valid or shell_prefs.valid_preference(key, value, QUICK_TILE_IDS)
                valid = valid or ai_features.valid_preference(key, value)
                if valid:
                    with prefs_lock: prefs[key]=value; save()
                    if key in ('powerKey','powerKeyLayout') and POWER_KEY[0]: POWER_KEY[0].apply()
                    if key in ('floatingMode','respectCsd'): threading.Thread(target=floating_apply,args=(prefs.get('floatingMode',False),),daemon=True).start()
                    if key in ('light','dynamicPalette','dynamicColors') and prefs.get('floatingMode'): threading.Thread(target=floating_apply,args=(True,),daemon=True).start()
                    if key=='lookBlur': threading.Thread(target=floating_reload,daemon=True).start()
                    if key=='light' and prefs.get('waydroidSyncTheme') is not False:
                        threading.Thread(target=lambda v=value: WAYDROID.sync_theme(v), daemon=True).start()
                    if key in ('routines','activeModes'):
                        threading.Thread(target=evaluate_routines, daemon=True).start()
                    if key=='mode' and prefs.get('waydroidAutoPosture') is not False and WAYDROID.installed():
                        threading.Thread(target=WAYDROID.sync_posture,args=(value,),daemon=True).start()
                    if key==ai_features.KEY and value is False: stop_claude()

            elif action=='display-layouts':
                from display_layouts import publish
                runtime=os.environ.get('XDG_RUNTIME_DIR')
                if runtime and publish(runtime,c.get('mode'),c.get('displays')) and os.environ.get('HYPRLAND_INSTANCE_SIGNATURE') and shutil.which('hyprctl') and not hyprland_safe_mode():
                    subprocess.run(['hyprctl','reload','config-only'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
            elif action=='wallpaper-list':
                threading.Thread(target=publish_wallpapers,args=(c,),daemon=True).start()
            elif action=='wallpaper':
                try:
                    path = local_image(c.get('path')) if c.get('path') else None
                    extra={}
                    for key in ('wallpaperFit','wallpaperDim','wallpaper'):
                        if key not in c: continue
                        value=c[key]
                        if not (type(value) is int and 0<=value<=3 if key=='wallpaper' else valid_preference(key,value)):
                            raise ValueError('Invalid wallpaper preview settings.')
                        extra[key]=value
                    with prefs_lock:
                        prefs.update(extra)
                        prefs['wallpaperPath'] = path.as_uri() if path else ''
                        save()
                    emit({'event':'message','text':'Wallpaper updated' if path else 'Plain background restored'})
                except (ValueError, OSError) as error:
                    emit({'event':'message','text':str(error)})
            elif action=='matugen':
                emit({'event':'themeBusy','busy':True})
                try:
                    path = local_image(prefs.get('wallpaperPath'))
                    palette = generate(path, prefs.get('colorScheme','scheme-tonal-spot'))
                    with prefs_lock:
                        prefs['dynamicPalette'] = palette; prefs['omarchyTheme'] = ''
                        prefs['dynamicColors'] = True
                        save()
                    if prefs.get('floatingMode'): threading.Thread(target=floating_apply,args=(True,),daemon=True).start()
                    emit({'event':'message','text':'Wallpaper colors applied · light and dark palettes ready'})
                except Exception as error:
                    emit({'event':'message','text':str(error) if isinstance(error, ValueError) else 'Matugen could not read this image or generate colors. Previous colors kept.'})
                finally:
                    emit({'event':'themeBusy','busy':False})
            elif action in ('pin','recent'):
                app=c.get('id','')
                if isinstance(app,str) and 0<len(app)<300:
                    with prefs_lock:
                        key='favorites' if action=='pin' else 'recent'
                        items=list(prefs[key])
                        if action=='pin' and not prefs.get('pinsConfigured'):
                            defaults=c.get('initial',[])
                            if isinstance(defaults,list): items=[i for i in defaults[:24] if isinstance(i,str) and len(i)<300]
                            prefs['pinsConfigured']=True
                        if app in items: items.remove(app)
                        elif action=='pin': items.append(app)
                        if action=='recent': items.insert(0,app)
                        prefs[key]=items[:24]; save()
            elif action=='rotate':
                try: hypr_actions.rotate(c.get('output'),c.get('transform'))
                except (ValueError,OSError,subprocess.SubprocessError) as error: emit({'event':'message','text':str(error)})
            elif action=='close-window':
                try: hypr_actions.close(c.get('address'))
                except (ValueError,OSError,subprocess.SubprocessError) as error: emit({'event':'message','text':str(error)[:160]})
            elif action=='workspace-empty':
                try: hypr_actions.workspace_empty()
                except (ValueError,OSError,subprocess.SubprocessError) as error: emit({'event':'message','text':str(error)[:160]})
            elif action in ('focus-window','workspace','move-window'):
                try:
                    if action=='focus-window':hypr_actions.focus(c.get('address'))
                    elif action=='move-window':hypr_actions.move(c.get('address'),c.get('number'),c.get('follow') is True)
                    else:hypr_actions.workspace(c.get('number'))
                except (ValueError,OSError,subprocess.SubprocessError) as error:
                    emit({'event':'message','text':str(error)})
            elif phone_commands.handle(c,emit,GAMES_LISTED): pass
            elif action in ('ai-remove','ai-restore','ai-status'): threading.Thread(target=ai_command,args=(action,),daemon=True).start()
            elif isinstance(action,str) and action.startswith(('assistant','claude')) and not ai_features.enabled(prefs):
                if action=='claude-ask': emit({'event':'claude','id':int(c.get('id') or 0),'text':'AI features are turned off.','done':True,'error':True})
            elif assistant.handle(c,emit): pass
            elif action=='connectivity': connectivity.request(c)
            elif action=='ddc': ddc.request(c)
            elif action=='settings': settings(c.get('which'))
            elif action=='submap-reset':
                try: hypr_actions.submap_reset()
                except (OSError,subprocess.SubprocessError): pass
            elif action=='claude-ask' and isinstance(c.get('text'),str) and 0<len(c['text'])<8000:
                threading.Thread(target=ask_claude,args=(c['text'],int(c.get('id') or 0)),daemon=True).start()
            elif action=='claude-stop': stop_claude()
            elif action in ('theme-export','theme-export-remove') and os.environ.get('OPAL_NESTED'): pass
            elif action=='theme-export':
                def export(c=c):
                    options=dict(c.get('options') if isinstance(c.get('options'),dict) else {},**{k:v for k,v in (prefs.get('themeSync') or {}).items() if v not in ('',None)})
                    try: emit({'event':'themeExport','done':system_tools.export_theme(c.get('colors'),[t for t in (c.get('targets') or []) if t in system_tools.TARGETS],options=options)})
                    except (ValueError,OSError) as error: emit({'event':'message','text':'Theme export failed: '+str(error)})
                theme_export.DEBOUNCE.submit(lambda: threading.Thread(target=export,daemon=True).start())
            elif action=='theme-export-remove':
                try: system_tools.remove_export([t for t in (c.get('targets') or []) if t in system_tools.TARGETS])
                except OSError as error: emit({'event':'message','text':str(error)})
            elif action.startswith('portal-'): threading.Thread(target=portal_command,args=(c,),daemon=True).start()
            elif action=='omarchy-themes': threading.Thread(target=publish_omarchy,daemon=True).start()
            elif action=='omarchy-apply' and isinstance(c.get('id'),str): threading.Thread(target=omarchy_apply,args=(c['id'],),daemon=True).start()
            elif action=='omarchy-export': threading.Thread(target=omarchy_export,args=(c,),daemon=True).start()
            elif action=='theme-discover': threading.Thread(target=lambda:emit({'event':'themeChoices','data':theme_export.discover()}),daemon=True).start()
            elif action=='updates': threading.Thread(target=lambda:emit(dict(system_tools.updates(),event='updates')),daemon=True).start()
            elif action=='health': emit(dict(system_tools.health(),event='health'))
            elif action=='assistant-install':
                # Runs the official installer in a visible terminal, so the user sees every step.
                script='curl -fsSL https://claude.ai/install.sh | bash; echo; echo "Run claude once to sign in, then Opal can use it."; printf "Press Enter to close"; read _'
                term=next(([t]+([f] if f else []) for t,f in (('kitty','-e'),('foot',''),('alacritty','-e'),('wezterm','start'),('konsole','-e'),('gnome-terminal','--')) if shutil.which(t)),None)
                if term: spawn(term+['sh','-c',script])
                else: emit({'event':'message','text':'No terminal found to install Claude Code'})
            elif action=='system-update':
                command=system_tools.update_command()
                if command: spawn(command)
                else: emit({'event':'message','text':'No terminal found to run the update'})
            elif action=='monitors': threading.Thread(target=lambda:emit({'event':'monitors','data':system_tools.monitors()}),daemon=True).start()
            elif action=='monitors-apply':
                try: system_tools.apply_monitors(c.get('displays'),c.get('keep') is True); emit({'event':'monitorsApplied','keep':c.get('keep') is True})
                except (ValueError,OSError) as error: emit({'event':'message','text':str(error)})
                threading.Thread(target=lambda:(time.sleep(1),emit({'event':'monitors','data':system_tools.monitors()})),daemon=True).start()
            elif action=='night-light':
                if not night_light.set(c.get('enabled') is True,c.get('temperature') if type(c.get('temperature')) is int else 4000): emit({'event':'message','text':'Night light needs hyprsunset'})
            elif action=='sun-times':
                where=system_tools.zone_coordinates(); times=system_tools.sun_times(*where) if where else None
                emit({'event':'sun','sunrise':times[0] if times else '07:00','sunset':times[1] if times else '19:00','estimated':times is None})
            elif action in ('pointer','pointer-start','pointer-stop'): pointer_command(c)
            elif isinstance(action,str) and action.startswith('link-'):
                threading.Thread(target=link_command,args=(c,),daemon=True).start()
            elif isinstance(action,str) and action.startswith('waydroid-setup-'):
                threading.Thread(target=WAYDROID_SETUP.handle,args=(c,prefs.copy()),daemon=True).start()
            elif isinstance(action,str) and action.startswith('android-store-'):
                threading.Thread(target=ANDROID_STORE.handle,args=(c,prefs.copy()),daemon=True).start()
            elif isinstance(action,str) and action.startswith('waydroid-'):
                threading.Thread(target=WAYDROID.handle,args=(c,prefs.copy()),daemon=True).start()

            elif action=='game-library': threading.Thread(target=publish_games,daemon=True).start()
            elif action=='game-widgets': threading.Thread(target=publish_game_widgets,daemon=True).start()
            elif action=='steam-downloads': spawn(['steam','steam://open/downloads'])
            elif action=='capture-copy' and search_files.openable(c.get('path')): threading.Thread(target=copy_image,args=(os.path.realpath(c['path']),),daemon=True).start()
            elif isinstance(action,str) and action.startswith('capture-'):
                threading.Thread(target=CAPTURE.handle,args=(c,),daemon=True).start()
            elif action=='game-profile-start' and isinstance(c.get('id'),str): threading.Thread(target=profile_start,args=(c['id'],),daemon=True).start()
            elif action=='game-profile-end': threading.Thread(target=profile_end,daemon=True).start()
            elif action in ('console-enter','console-home','console-release','console-focus','console-close','console-overlay-input'): threading.Thread(target=console_action,args=(c,),daemon=True).start()
            elif action=='game-launch': launch_game(c.get('id'))
            elif action in ('perf-get','perf-set','perf-copy','game-detail','game-uninstall','game-steam'):
                import game_perf
                threading.Thread(target=game_perf.dispatch,args=(c,emit,spawn),daemon=True).start()
            elif action=='system-osk' and c.get('verb') in ('show','hide','toggle'):
                if not system_osk:
                    emit({'event':'systemOsk','available':False,'running':False,'visible':False,'detail':'System keyboard is not initialized'})
                elif c.get('verb')=='toggle': system_osk.toggle()
                else: system_osk.set_visible(c.get('verb')=='show')
            elif action=='volume': run('wpctl','set-volume','-l','1','@DEFAULT_AUDIO_SINK@',str(max(0,min(100,int(c['value']))))+'%')
            elif action=='audio-route-stream':
                try: system_tools.route_audio_stream(c.get('streamId'),c.get('sinkTarget',''))
                except (ValueError,OSError) as error: emit({'event':'message','text':str(error)})
            elif action=='mute': run('wpctl','set-mute','@DEFAULT_AUDIO_SINK@','toggle')
            elif action=='mic': run('wpctl','set-mute','@DEFAULT_AUDIO_SOURCE@','toggle')
            elif action=='brightness': run('brightnessctl','set',str(max(1,min(100,int(c['value']))))+'%')
            elif action=='keyboardLight': run('brightnessctl','-d','*kbd_backlight','set',str(max(0,min(100,int(c['value']))))+'%')
            elif action=='wifi': run('nmcli','radio','wifi','off' if c.get('enabled') else 'on')
            elif action=='bluetooth': run('bluetoothctl','power','off' if c.get('enabled') else 'on')
            elif action=='media' and c.get('verb') in ('play-pause','next','previous'):
                run('playerctl',c['verb'])
                threading.Thread(target=media_refresh,daemon=True).start()
            elif action=='profile' and c.get('value') in ('power-saver','balanced','performance'): run('powerprofilesctl','set',c['value'])
            elif isinstance(action,str) and (action.startswith('powerkey-') or action=='switch-user') and POWER_KEY[0]: POWER_KEY[0].handle(c)
            elif action=='screenshot' and GAMESCOPE[0]:
                threading.Thread(target=lambda:emit({'event':'message','text':'Screenshot saved to Pictures/Screenshots' if GAMESCOPE[0].screenshot() else 'Screenshot failed'}),daemon=True).start()
            elif action=='screenshot':
                threading.Thread(target=lambda:CAPTURE.screenshot(mode='screen',delay=0.45),daemon=True).start()
            elif action=='power' and c.get('verb') in ('suspend','reboot','poweroff'): spawn(['systemctl',c['verb']])
            elif action=='power' and c.get('verb')=='logout':
                if shutil.which('hyprctl'):
                    try: hypr_actions.exit()
                    except (ValueError,OSError,subprocess.SubprocessError): emit({'event':'message','text':'Could not end the Hyprland session'})
                else:
                    sid=os.environ.get('XDG_SESSION_ID','')
                    spawn(['loginctl','terminate-session',sid] if sid else ['loginctl','terminate-user',os.environ.get('USER','')])
            elif action=='calculate': emit({'event':'calculation','query':c.get('text',''),'result':calculate(c.get('text',''))})
            elif action=='file-search' and isinstance(c.get('text'),str): emit({'event':'fileSearch','query':c['text'],'items':search_files.search(c['text'])})
            elif action=='open-path' and search_files.openable(c.get('path')):
                real=os.path.realpath(c['path'])
                if real.lower().endswith('.apk') and WAYDROID.installed():
                    threading.Thread(target=WAYDROID.install_apk,args=(real,bool(prefs.get('light'))),daemon=True).start()
                else:
                    spawn(['xdg-open',real])

            elif action=='desktop-open' and home_data.inside(c.get('path'),home_data.desktop_dir()): spawn(home_data.launch_command(os.path.realpath(c['path'])))
            elif action=='desktop-trash' and home_data.inside(c.get('path'),home_data.desktop_dir()): run('gio','trash',os.path.realpath(c['path'])); home_state['desktop']=None
            elif action=='desktop-reveal' and home_data.inside(c.get('path'),home_data.desktop_dir()): spawn(['gdbus','call','--session','--dest','org.freedesktop.FileManager1','--object-path','/org/freedesktop/FileManager1','--method','org.freedesktop.FileManager1.ShowItems','["'+pathlib.Path(os.path.realpath(c['path'])).as_uri()+'"]',''])
            elif action=='tablet-tile' and isinstance(c.get('outputs'),list): threading.Thread(target=tablet_tile,args=([o for o in c['outputs'] if isinstance(o,str)][:8],),daemon=True).start()
            elif action=='window-tile' and isinstance(c.get('address'),str): threading.Thread(target=window_tile,args=(c['address'],),daemon=True).start()
            elif action=='window-minimize': threading.Thread(target=window_minimize,args=(c.get('address'),),daemon=True).start()
            elif action=='window-restore': threading.Thread(target=window_restore,args=(c.get('address'),),daemon=True).start()
            elif action=='window-snap' and floating_mode.valid_cell(c.get('cell')): threading.Thread(target=window_snap,args=(c.get('address'),c['cell'],c.get('monitor') if isinstance(c.get('monitor'),str) else '',c.get('assist') is True),daemon=True).start()
            elif action=='window-unsnap': threading.Thread(target=window_unsnap,args=(c.get('address'),),daemon=True).start()
            elif action=='window-resize-group' and isinstance(c.get('ratio'),(int,float)): threading.Thread(target=window_resize_group,args=(str(c.get('monitor') or ''),int(c.get('workspace') or 0),float(c['ratio'])),daemon=True).start()
            elif action=='window-focus-group' and isinstance(c.get('address'),str): threading.Thread(target=window_focus_group,args=(c['address'],),daemon=True).start()
            elif action=='window-maximize': threading.Thread(target=window_maximize,args=(c.get('address'),),daemon=True).start()

            elif action=='window-key-snap' and c.get('direction') in ('left','right','up','down'): threading.Thread(target=window_key_snap,args=(c.get('address'),c['direction']),daemon=True).start()
            elif action=='show-desktop': threading.Thread(target=show_desktop,daemon=True).start()
            elif action in ('desktop-new-folder','desktop-new-file'):
                made=home_data.create(home_data.desktop_dir(),'folder' if action=='desktop-new-folder' else 'file'); home_state['desktop']=None
                if not made: emit({'event':'message','text':'Could not make it on the desktop'})
            elif action=='desktop-terminal':
                command=home_data.terminal_command(home_data.desktop_dir())
                if command: spawn(command)
                else: emit({'event':'message','text':'No terminal app found'})
            elif action=='desktop-open-folder': spawn(['xdg-open',str(home_data.desktop_dir())])
            elif action=='home-refresh': home_state.update({'desktop':None,'weatherKey':None,'photo':0,'updates':0,'calendar':None})
            elif action=='clipboard':
                if shutil.which('wl-copy'): subprocess.run(['wl-copy'],input=str(c.get('text','')).encode('utf-8'),timeout=2)
            elif action=='clipboard-list': clipboard.publish()
            elif action=='clipboard-copy': clipboard.copy(c.get('id',''))
            elif action=='clipboard-delete': clipboard.delete(c.get('id',''))
            elif action=='clipboard-clear': clipboard.clear(c.get('pinned') is True)
            elif action=='clipboard-pin' and type(c.get('pinned')) is bool: clipboard.pin(c.get('id',''),c['pinned'])
            elif action=='clipboard-copy-text' and isinstance(c.get('text'),str): clipboard.copy_text(c['text'])
            elif action=='clipboard-open': clipboard_open(c.get('id',''))
            elif action=='clipboard-pause' and type(c.get('paused')) is bool: clipboard.set_paused(c['paused'])
            elif action=='web': spawn(['xdg-open','https://www.google.com/search?q='+__import__('urllib.parse',fromlist=['quote']).quote(str(c.get('text','')))])
            elif action=='room3d':
                verb=c.get('verb') if c.get('verb') in ('open','close','toggle') else 'toggle'
                if shutil.which('hyprctl'):
                    subprocess.run(['hyprctl','eval',f'if hl.plugin and hl.plugin.hypr3d then hl.plugin.hypr3d.{verb}() end'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5)
        except Exception as e: emit({'event':'message','text':'That action could not be completed'})

last_cpu=None
status_workers=ThreadPoolExecutor(max_workers=8, thread_name_prefix='opal-status')
status_cache={}
status_cache_lock=threading.Lock()
connected_battery_cache={'signature':(), 'time':0, 'items':[]}
connected_battery_cache_lock=threading.Lock()

def status_probe(specs):
    futures={}
    values={}
    now=time.monotonic()
    with status_cache_lock:
        for key,args,ttl in specs:
            cached=status_cache.get(key)
            if ttl and cached and now-cached[0] < ttl:
                values[key]=cached[1]
            else:
                futures[key]=status_workers.submit(run,*args)
    for key,future in futures.items():
        try: value=future.result()
        except Exception: value=''
        values[key]=value
        for spec_key,_,ttl in specs:
            if spec_key==key and ttl:
                with status_cache_lock: status_cache[key]=(time.monotonic(),value)
                break
    return values


def connected_bluetooth_batteries(rows):
    """Read connected Bluetooth battery levels at a bounded refresh rate."""
    devices = connected_bluetooth_devices(rows)
    signature = tuple(address for address, _ in devices)
    now = time.monotonic()
    with connected_battery_cache_lock:
        cached = connected_battery_cache
        if cached['signature'] == signature and now-cached['time'] < 20:
            return cached['items']
    futures = [(address, name, status_workers.submit(run, 'bluetoothctl', 'info', address)) for address, name in devices[:8]]
    batteries = []
    for address, name, future in futures:
        try:
            battery = parse_bluetooth_battery(address, name, future.result())
        except Exception:
            battery = None
        if battery:
            batteries.append(battery)
    with connected_battery_cache_lock:
        connected_battery_cache.update(signature=signature, time=now, items=batteries)
    return batteries

# The last answers from the audio and radio tools. See status().
last_known={}
def media_refresh():
    """Publish the track soon after a media command. The player needs a moment to change track."""
    time.sleep(.25)
    meta=run('playerctl','metadata','--format','{{title}}\n{{artist}}\n{{mpris:artUrl}}\n{{status}}').splitlines()
    if len(meta)>3: emit({'event':'status','data':{'track':meta[0],'artist':meta[1],'art':meta[2],'playing':meta[3]=='Playing'}})
AUDIO_EVENT=re.compile(r"Event '\w+' on (sink|source|server) ")
OUTPUT_EVENT=re.compile(r"Event '\w+' on server ")
def audio_fields(volume,output,mic):
    """Read the speaker and microphone fields from wpctl output."""
    fields={}
    # An empty answer means wpctl failed, not that the sound came back on.
    if volume: fields['muted']='MUTED' in volume
    if mic: fields['micMuted']='MUTED' in mic
    try: fields['volume']=round(float(volume.split()[1])*100)
    except (ValueError,IndexError): pass
    description=re.search(r'node\.description\s*=\s*"([^"]+)"',output)
    if description: fields['audioOutput']=description.group(1)
    return fields
def audio_snapshot(output_changed):
    """Read the audio state now. A new default output also clears the cached output name."""
    if output_changed:
        with status_cache_lock: status_cache.pop('audioOutput',None)
    values=status_probe(AUDIO_PROBES)
    return audio_fields(values['volume'],values['audioOutput'],values['mic'])
def listen_audio(publish):
    """Publish speaker and microphone changes when PipeWire reports them. The status poll stays as the fallback."""
    if not command_available('pactl'): return
    while True:
        try:
            process=subprocess.Popen(['pactl','subscribe'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,preexec_fn=exit_with_parent)
        except OSError:
            return
        descriptor=process.stdout.fileno()
        last={}
        while True:
            chunk=os.read(descriptor,4096)
            if not chunk: break
            # One read serves a burst of events.
            while select.select([descriptor],[],[],.03)[0]:
                more=os.read(descriptor,4096)
                if not more: break
                chunk+=more
            text=chunk.decode(errors='replace')
            if not AUDIO_EVENT.search(text): continue
            fields=audio_snapshot(bool(OUTPUT_EVENT.search(text)))
            changed={k:v for k,v in fields.items() if last.get(k)!=v}
            if changed:
                last.update(changed)
                publish(changed)
        process.wait()
        time.sleep(3)
def read_percent(value_path,top_path):
    """Read one sysfs level as a percent, or None when it is not available."""
    try: return round(int(pathlib.Path(value_path).read_text())/int(pathlib.Path(top_path).read_text())*100)
    except (OSError,ValueError,ZeroDivisionError): return None
def read_led(paths):
    """Return True when one of the LED files is on, or None when no file can be read."""
    state=None
    for path in paths:
        try: state=bool(state) or pathlib.Path(path).read_text().strip()!='0'
        except OSError: pass
    return state
def fast_state(found):
    """Read the lock keys and the lights from the sysfs paths in found."""
    state={}
    caps=read_led(found['caps'])
    numlock=read_led(found['num'])
    if caps is not None: state['capsLock']=caps
    if numlock is not None: state['numLock']=numlock
    for key,folder in (('brightness',found['backlight']),('keyboardLight',found['keyboardLight'])):
        if folder:
            percent=read_percent(folder+'/brightness',folder+'/max_brightness')
            if percent is not None: state[key]=percent
    return state
def find_fast_paths(root='/sys/class'):
    """Find the sysfs files that fast_state reads."""
    backlight=sorted(glob.glob(root+'/backlight/*'))
    keyboard=sorted(glob.glob(root+'/leds/*kbd_backlight'))
    return {'caps':glob.glob(root+'/leds/input*::capslock/brightness'),'num':glob.glob(root+'/leds/input*::numlock/brightness'),'backlight':backlight[-1] if backlight else '','keyboardLight':keyboard[0] if keyboard else ''}
def watch_fast_state(publish):
    """Publish lock key and light changes quickly. These small sysfs reads cost much less than the full status poll."""
    last={}
    found=find_fast_paths()
    tick=0
    while True:
        tick+=1
        # Keyboards can come and go, so look for them again now and then.
        if tick%25==0: found=find_fast_paths()
        state=fast_state(found)
        changed={k:v for k,v in state.items() if last.get(k)!=v}
        if changed:
            last.update(changed)
            publish(changed)
        time.sleep(.2)
AUDIO_PROBES=[
    ('volume',('wpctl','get-volume','@DEFAULT_AUDIO_SINK@'),0),
    ('audioOutput',('wpctl','inspect','@DEFAULT_AUDIO_SINK@'),10),
    ('mic',('wpctl','get-volume','@DEFAULT_AUDIO_SOURCE@'),0),
]
def status():
    global last_cpu
    # Compositor fields arrive independently from hypr_events, never from this poll.
    s={'volume':0,'muted':False,'network':'Offline','wifi':False,'bluetooth':False,'track':'','artist':'','art':'','playing':False,'battery':-1,'batteries':[],'charging':False,'brightness':-1,'cpu':0,'memory':0,'profile':'','governor':'','uptime':''}
    values=status_probe([
        *AUDIO_PROBES,
        ('network',('nmcli','-t','-f','NAME,TYPE','connection','show','--active'),3),
        ('wifi',('nmcli','radio','wifi'),3),
        ('bluetooth',('bluetoothctl','show'),5),
        ('media',('playerctl','metadata','--format','{{title}}\n{{artist}}\n{{mpris:artUrl}}\n{{status}}'),0),
        ('profile',('powerprofilesctl','get'),10),
        ('upower',('upower','-d'),20),
        ('connectedBluetooth',('bluetoothctl','devices','Connected'),20),
    ])
    s['audioOutput']='';s['micMuted']=False
    n=values['network']
    s['network']=next((l.rsplit(':',1)[0] for l in n.splitlines() if not l.endswith(':loopback')),'Offline')
    # An empty answer means the tool failed. Keep the last state, so the OSD never reports a false change.
    last_known.update(audio_fields(values['volume'],values['audioOutput'],values['mic']))
    if values['wifi']: last_known['wifi']=values['wifi']=='enabled'
    if values['bluetooth']: last_known['bluetooth']='Powered: yes' in values['bluetooth']
    # A radio that has not answered yet is left out. A slow start then does not look like someone turning it on.
    del s['wifi'],s['bluetooth']
    s.update(last_known)
    meta=values['media'].splitlines()
    if meta:
        for i,k in enumerate(('track','artist','art')):
            if len(meta)>i: s[k]=meta[i]
        s['playing']=len(meta)>3 and meta[3]=='Playing'
    batteries=merge_batteries(system_batteries(), parse_upower_batteries(values['upower']), connected_bluetooth_batteries(values['connectedBluetooth']))
    s['batteries']=batteries
    s['battery'],s['charging']=primary_battery(batteries)
    for b in sorted(glob.glob('/sys/class/backlight/*')):
        try: s['brightness']=round(int(pathlib.Path(b,'brightness').read_text())/int(pathlib.Path(b,'max_brightness').read_text())*100)
        except (OSError,ValueError,ZeroDivisionError): pass
    try:
        cpu=list(map(int,pathlib.Path('/proc/stat').read_text().splitlines()[0].split()[1:8])); total=sum(cpu); idle=cpu[3]+cpu[4]
        if last_cpu and total>last_cpu[0]: s['cpu']=round(100*(1-(idle-last_cpu[1])/(total-last_cpu[0])))
        last_cpu=(total,idle)
        mem={l.split(':')[0]:int(l.split()[1]) for l in pathlib.Path('/proc/meminfo').read_text().splitlines()}
        s['memory']=round(100*(1-mem['MemAvailable']/mem['MemTotal']))
        hrs=int(float(pathlib.Path('/proc/uptime').read_text().split()[0]))//3600
        s['uptime']=str(hrs)+'h'
    except (OSError,ValueError,KeyError): pass
    s['profile']=values['profile']
    s['governor']=cpu_governor()
    # Live activity signals: a running pacman transaction and camera use.
    s['pacman']=activity_signals.pacman_state()
    s['camera']=activity_signals.camera_users()
    return s

# CPU and memory change on almost every poll, so they travel in their own low-rate 'load' event.
LOAD_FIELDS=('cpu','memory')
LOAD_INTERVAL=4
def status_delta(previous, current):
    """Return the status fields that differ from the last publish; all fields when nothing was published."""
    return {k:v for k,v in current.items() if k not in LOAD_FIELDS and (k not in previous or previous[k]!=v)}
def load_delta(previous, current):
    """Return the CPU and memory values that differ from the last load publish."""
    return {k:current[k] for k in LOAD_FIELDS if k in current and (k not in previous or previous[k]!=current[k])}

# Floating window mode. Every Hyprland call goes through HyprActions; the plan comes from floating_mode.
floating_lock=threading.Lock()
floating_seen=set()
floating_primed=[False]
floating_saved_at=[0.0]
def hyprland_safe_mode():
    # After a crash Hyprland runs a recovery config; a reload then drops the user's own config.
    sig=os.environ.get('HYPRLAND_INSTANCE_SIGNATURE','')
    return bool(sig) and pathlib.Path(os.environ.get('XDG_RUNTIME_DIR','/run/user/%d'%os.getuid()),'hypr',sig,'recoverycfg.lua').exists()
def floating_reload():
    if not os.environ.get('HYPRLAND_INSTANCE_SIGNATURE') or not shutil.which('hyprctl'): return
    if hyprland_safe_mode():
        emit({'event':'message','text':'Hyprland is in safe mode. Log out and in to finish switching window modes.'})
        return
    subprocess.run(['hyprctl','reload','config-only'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
def window_tile(address):
    # A slide-over window goes back into the tiling.
    try: hypr_actions.set_floating(address,False)
    except (ValueError,OSError,subprocess.SubprocessError): pass
def floating_run(ops):
    for op in ops:
        try:
            if op['op']=='float': hypr_actions.set_floating(op['address'],op['value'])
            elif op['op']=='geometry': hypr_actions.geometry(op['address'],*op['rect'])
            elif op['op']=='unmaximize': hypr_actions.fullscreen(op['address'],0)
        except (ValueError,OSError,subprocess.SubprocessError): pass
def floating_apply(on):
    with floating_lock:
        state=floating_mode.load()
        try: clients=hypr_actions.clients()
        except (ValueError,OSError,subprocess.SubprocessError): clients=[]
        if on:
            try:
                floating_mode.STATE.parent.joinpath('hypr-titlebars.lua').write_text(floating_mode.titlebar_colors(prefs))
            except OSError: pass
            ops,before=floating_mode.plan_enable(clients,state.get('memory',{}))
            state['before']=before
            floating_mode.save(state)
            # The reload loads the rule that floats new windows and the titlebars.
            floating_reload()
            floating_run(ops)
        else:
            state['memory']=floating_mode.remember(state.get('memory',{}),clients)
            try: rules=floating_mode.user_float_rules(floating_mode.HYPR_CONFIG.read_text())
            except OSError: rules=[]
            ops=floating_mode.plan_disable(clients,state.get('before',[]),rules)
            floating_reload()
            floating_run(ops)
            state['before']=[]
            # Tiling has no snaps: forget them, and the sizes the plugin would restore.
            for address in state.pop('snapped',{}):
                try: hypr_actions.snap_restore_size(address,0,0)
                except (ValueError,OSError,subprocess.SubprocessError): pass
            floating_mode.save(state)
        floating_seen.clear()
        floating_seen.update(c.get('address') for c in clients)
def tablet_tile(outputs):
    # Tablets use desktop tiling: windows that phone mode floated or maximized there go back into the tiling.
    if prefs.get('floatingMode') or not outputs: return
    try:
        clients=hypr_actions.clients(); monitors=hypr_actions.monitors()
        rules=floating_mode.user_float_rules(floating_mode.HYPR_CONFIG.read_text())
    except (ValueError,OSError,subprocess.SubprocessError): return
    floating_run(floating_mode.plan_tile_outputs(clients,monitors,outputs,rules))
titlebar_seen={'at':0.0,'height':0}
def floating_titlebar():
    # Titlebars come from the hyprbars plugin when it is loaded. The answer is reused for a few seconds.
    if time.time()-titlebar_seen['at']<5: return titlebar_seen['height']
    try: height=floating_mode.TITLEBAR if 'hyprbars' in subprocess.run(['hyprctl','plugin','list'],capture_output=True,text=True,timeout=3).stdout else 0
    except (OSError,subprocess.SubprocessError): height=0
    titlebar_seen.update(at=time.time(),height=height)
    return height
def floating_watch(data):
    # While the mode is on: a new window opens where its app was last time, inside the screen, and places are remembered.
    windows=data.get('windows')
    if not prefs.get('floatingMode') or windows is None: return
    clients=[{'address':w.get('address'),'class':w.get('className',''),'title':w.get('title',''),'floating':w.get('floating'),'fullscreen':w.get('fullscreen',0),
              'workspace':{'id':w.get('workspace',0)},'at':w.get('at',[0,0]),'size':w.get('size',[0,0])} for w in windows]
    state=floating_mode.load()
    memory=state.get('memory',{})
    # The first snapshot after the backend starts only records the open windows: a restart must never move them.
    if not floating_primed[0]:
        floating_primed[0]=True
        floating_seen.update(c['address'] for c in clients)
    fresh=[c for c in clients if c['address'] not in floating_seen]
    floating_seen.update(c['address'] for c in clients)
    fresh=[c for c in fresh if c['floating'] and floating_mode.regular(c)]
    if fresh:
        try: monitors={m.get('name'):m for m in hypr_actions.monitors()}
        except (ValueError,OSError,subprocess.SubprocessError): monitors={}
        bar=floating_titlebar()
        for c in fresh:
            w=next((x for x in windows if x.get('address')==c['address']),{})
            monitor=monitors.get(w.get('monitor'))
            if not monitor: continue
            remembered=memory.get(c['class'])
            rect=remembered or [*c['at'],*c['size']]
            # A window without a remembered place does not land exactly on another one: it steps down and right.
            others=[x['at'] for x in clients if x['address']!=c['address'] and x['workspace']['id']==c['workspace']['id']]
            placed=floating_mode.cascade(rect,others,monitor,titlebar=0 if floating_mode.is_csd(c,prefs) else bar)
            if placed!=[int(v) for v in rect] or remembered: floating_run([{'op':'geometry','address':c['address'],'rect':placed}])
    if time.time()-floating_saved_at[0]>15:
        floating_saved_at[0]=time.time()
        live={c['address'] for c in clients}
        with floating_lock:
            state=floating_mode.load()
            state['snapped']={a:e for a,e in state.get('snapped',{}).items() if a in live}
            state['memory']=floating_mode.remember(state.get('memory',{}),clients,state['snapped'])
            floating_mode.save(state)
def floating_active(address):
    if isinstance(address,str) and address: return address
    try: return json.loads(subprocess.run(['hyprctl','-j','activewindow'],capture_output=True,text=True,timeout=3).stdout or '{}').get('address','')
    except (OSError,ValueError,subprocess.SubprocessError): return ''
def window_minimize(address):
    address=floating_active(address)
    try:
        client=next((c for c in hypr_actions.clients() if c.get('address')==address),None)
        if not client or int(client['workspace']['id'])<=0: return
        with floating_lock:
            state=floating_mode.load(); state.setdefault('minimized',{})[address]=int(client['workspace']['id']); floating_mode.save(state)
        hypr_actions.minimize(address)
    except (ValueError,OSError,KeyError,subprocess.SubprocessError): pass
def window_restore(address):
    try:
        with floating_lock:
            state=floating_mode.load(); number=state.get('minimized',{}).pop(address,None); floating_mode.save(state)
        hypr_actions.restore(address,number if type(number) is int and number>0 else 1)
    except (ValueError,OSError,subprocess.SubprocessError): pass
def client_monitor(client,monitors,name=''):
    if name:
        named=next((m for m in monitors if m.get('name')==name),None)
        if named: return named
    return next((m for m in monitors if m.get('id')==client.get('monitor')),None)
drag_origin={}
def drag_began(address):
    # Where a window was when its drag started: a drop that snaps it restores to this place later, not to where it was dropped.
    try:
        client=next((c for c in hypr_actions.clients() if c.get('address')==address),None)
        if client: drag_origin[address]=[int(v) for v in (*client.get('at',[0,0]),*client.get('size',[800,600]))]
    except (ValueError,OSError,subprocess.SubprocessError): pass
    while len(drag_origin)>32: drag_origin.pop(next(iter(drag_origin)))
def window_snap(address,cell,monitor_name='',assist=False):
    # Snap a window into a cell. The first snap remembers the window's free size and place: restoring, maximize again and dragging away return to it.
    address=floating_active(address)
    try:
        client=next((c for c in hypr_actions.clients() if c.get('address')==address),None)
        if not client: return
        monitors=hypr_actions.monitors()
        monitor=client_monitor(client,monitors,monitor_name)
        if not monitor: return
        if client.get('fullscreen'): hypr_actions.fullscreen(address,0)
        if not client.get('floating'): hypr_actions.set_floating(address,True)
        with floating_lock:
            state=floating_mode.load(); snapped=state.setdefault('snapped',{})
            origin=drag_origin.pop(address,None)
            entry=snapped.get(address) or {'rect':origin or [int(v) for v in (*client.get('at',[0,0]),*client.get('size',[800,600]))]}
            is_csd=floating_mode.is_csd(client,prefs)
            entry.update(cell=[float(v) for v in cell],monitor=monitor.get('name',''),workspace=int(monitor.get('activeWorkspace',{}).get('id',(client.get('workspace') or {}).get('id',0))),csd=is_csd)
            snapped[address]=entry
            floating_mode.save(state)
        bar=0 if is_csd else (floating_titlebar() if prefs.get('floatingMode') else 0)
        hypr_actions.geometry(address,*floating_mode.snap_rect(monitor,cell,titlebar=bar))
        if prefs.get('floatingMode'): hypr_actions.snap_restore_size(address,int(entry['rect'][2]),int(entry['rect'][3]))
        publish_snap_groups(state,monitors)
        if assist and prefs.get('floatingMode'): snap_assist(address,cell,entry,snapped)
    except (ValueError,OSError,subprocess.SubprocessError): pass
def publish_snap_groups(state=None,monitors=None):
    try:
        st=state if isinstance(state,dict) else floating_mode.load()
        mons=monitors if isinstance(monitors,list) else hypr_actions.monitors()
        emit({'event':'snapGroups','groups':floating_mode.snap_groups(st.get('snapped',{}),mons)})
    except (ValueError,OSError,subprocess.SubprocessError): pass
def window_resize_group(monitor_name,workspace,ratio):
    try:
        monitors=hypr_actions.monitors()
        monitor=next((m for m in monitors if m.get('name')==monitor_name),None) if monitor_name else (monitors[0] if monitors else None)
        if not monitor: return
        bar=floating_titlebar() if prefs.get('floatingMode') else 0
        with floating_lock:
            state=floating_mode.load()
            updated,ops=floating_mode.plan_resize_group(state.get('snapped',{}),monitor,workspace,ratio,titlebar=bar)
            state['snapped']=updated
            floating_mode.save(state)
        floating_run(ops)
        publish_snap_groups(state,monitors)
    except (ValueError,OSError,subprocess.SubprocessError): pass
def window_focus_group(address):
    try:
        state=floating_mode.load()
        members=floating_mode.group_addresses(state.get('snapped',{}),address) or [address]
        for addr in members:
            if addr in (state.get('minimized') or {}): window_restore(addr)
            else:
                try: hypr_actions.focus(addr); hypr_actions.raise_window(addr)
                except (ValueError,OSError,subprocess.SubprocessError): pass
        if address in members:
            try: hypr_actions.focus(address)
            except (ValueError,OSError,subprocess.SubprocessError): pass
    except (ValueError,OSError,subprocess.SubprocessError): pass
def snap_assist(address,cell,entry,snapped):

    # Offer the other windows for the rest of the layout. Cells that another snapped window of the workspace already fills stay out.
    filled=[e.get('cell') for a,e in snapped.items() if a!=address and e.get('monitor')==entry.get('monitor') and e.get('workspace')==entry.get('workspace')]
    cells=floating_mode.assist_cells(cell,filled)
    if not cells: return
    try: monitor=next((m for m in hypr_actions.monitors() if m.get('name')==entry.get('monitor')),None)
    except (ValueError,OSError,subprocess.SubprocessError): monitor=None
    if not monitor: return
    bar=floating_titlebar()
    emit({'event':'snapAssist','monitor':entry.get('monitor',''),'workspace':entry.get('workspace',0),
          'cells':[{'cell':c,'rect':floating_mode.snap_frame(monitor,c,titlebar=bar)} for c in cells],
          'exclude':[a for a,e in snapped.items() if e.get('workspace')==entry.get('workspace')]})
def window_unsnap(address,move=True):
    # Back to the free size and place the window had before its first snap.
    address=floating_active(address)
    with floating_lock:
        state=floating_mode.load(); entry=state.get('snapped',{}).pop(address,None); floating_mode.save(state)
    if not entry: return
    try:
        hypr_actions.snap_restore_size(address,0,0)
        if move: hypr_actions.geometry(address,*[int(v) for v in entry['rect']])
        publish_snap_groups(state)
    except (ValueError,OSError,KeyError,subprocess.SubprocessError): pass

def snapped_cell(address):
    return (floating_mode.load().get('snapped',{}).get(address) or {}).get('cell')
def window_maximize(address):
    # The titlebar's maximize button and a double click: maximize, or restore a maximized window.
    address=floating_active(address)
    if floating_mode.same_cell(snapped_cell(address),floating_mode.FULL): window_unsnap(address)
    else: window_snap(address,floating_mode.FULL)
def window_key_snap(address,direction):
    address=floating_active(address)
    step=floating_mode.next_cell(snapped_cell(address),direction)
    if step=='restore': window_unsnap(address)
    elif step=='minimize': window_minimize(address)
    elif step: window_snap(address,step)
snap_monitors={'at':0.0,'list':[]}
snap_seq=[0]
def cached_monitors():
    # A drag sends a zone change every few frames at most; the monitor list is reused for a moment.
    if time.time()-snap_monitors['at']>2:
        snap_monitors['list']=hypr_actions.monitors(); snap_monitors['at']=time.time()
    return snap_monitors['list']
def snap_preview(drag,seq):
    # Show where a drop would snap the window: the shell draws this rectangle on the zone's monitor. A newer zone wins over a slow older one.
    if not prefs.get('floatingMode'): return
    zone=drag.get('zone','')
    cell=floating_mode.ZONES.get(zone)
    if not cell:
        if seq==snap_seq[0]: emit({'event':'snapPreview','monitor':drag.get('monitor',''),'zone':'','rect':None})
        return
    try: monitor=next((m for m in cached_monitors() if m.get('name')==drag.get('monitor')),None)
    except (ValueError,OSError,subprocess.SubprocessError): monitor=None
    try: drag_client=next((c for c in hypr_actions.clients() if c.get('address')==drag.get('address')),None) if drag.get('address') else None
    except (ValueError,OSError,subprocess.SubprocessError): drag_client=None
    drag_bar=0 if (drag_client and floating_mode.is_csd(drag_client,prefs)) else floating_titlebar()
    if monitor and seq==snap_seq[0]: emit({'event':'snapPreview','monitor':monitor.get('name',''),'zone':zone,'rect':floating_mode.snap_frame(monitor,cell,titlebar=drag_bar)})
def floating_drag(drag):
    # The opal-windowing plugin reports drags: a drop in a zone snaps, and a snapped window dragged away is free again.
    kind=drag.get('kind'); address=drag.get('address','')
    if not prefs.get('floatingMode') or not address: return
    if kind=='unsnap':
        drag_origin.pop(address,None)
        window_unsnap(address,move=False)
    elif kind=='end' and drag.get('zone') in floating_mode.ZONES:
        zone=drag['zone']
        window_snap(address,floating_mode.ZONES[zone],monitor_name=drag.get('monitor',''),assist=zone!='top')
def show_desktop():
    # Minimize every window of the focused workspace, or bring back the ones this minimized.
    try:
        clients=hypr_actions.clients()
        workspace=json.loads(subprocess.run(['hyprctl','-j','activeworkspace'],capture_output=True,text=True,timeout=3).stdout or '{}').get('id',0)
    except (OSError,ValueError,subprocess.SubprocessError): return
    state=floating_mode.load()
    op,addresses=floating_mode.desktop_toggle(clients,workspace,state.get('desktopShown',[]))
    if op=='restore':
        for a in addresses: window_restore(a)
        state=floating_mode.load(); state['desktopShown']=[]; floating_mode.save(state)
    else:
        for a in addresses: window_minimize(a)
        state=floating_mode.load(); state['desktopShown']=addresses; floating_mode.save(state)

# Home sources: each one is published only when it changes.
home_state={'desktop':None,'weatherKey':None,'weatherAt':0,'photo':0,'updates':0,'calendar':None,'calendarAt':0}
def portal_rule(c):
    rule=c.get('rule') if isinstance(c.get('rule'),dict) else None
    return {k:[v for v in rule.get(k) or [] if isinstance(v,str) and len(v)<200][:64] for k in ('globs','mimes')} if rule else None
def portal_command(c):
    """The file picker the portal asks the shell to draw: listings, new folders and the final answer."""
    action=c.get('action')
    try:
        if action=='portal-browse':
            data=file_browse.listing(c.get('folder') or '',c.get('hidden') is True,portal_rule(c),c.get('directories') is True)
            emit(dict(data,event='portalFolder'))
        elif action=='portal-places':
            emit({'event':'portalPlaces','places':file_browse.places(),'recent':[] if c.get('directories') is True else file_browse.recent(rule=portal_rule(c))})
        elif action=='portal-mkdir':
            made=file_browse.make_folder(c.get('folder'),c.get('name'))
            emit(dict(file_browse.listing(c.get('folder'),c.get('hidden') is True,portal_rule(c),c.get('directories') is True),event='portalFolder',made=made))
        elif action=='portal-check':
            emit(dict(file_browse.save_target(c.get('folder'),c.get('name')),event='portalSaveCheck'))
        elif action=='portal-answer' and isinstance(c.get('token'),str):
            file_browse.send_answer({k:c[k] for k in ('token','uris','cancel','decline','filter') if k in c})
    except (ValueError,OSError) as error:
        emit({'event':'portalError','text':str(error) if isinstance(error,ValueError) else 'That did not work: '+(error.strerror or str(error))})
def publish_omarchy():
    themes=[omarchy_themes.summary(t) for t in omarchy_themes.discover()]
    now=omarchy_themes.current()
    emit({'event':'omarchyThemes','data':themes,'omarchy':now['name'] if now else '','installed':omarchy_themes.current_dir().is_dir()})
def omarchy_wear(theme, label):
    update=omarchy_themes.apply(theme, wallpaper=prefs.get('omarchyWallpaper') is not False)
    with prefs_lock: prefs.update(update); save()
    emit({'event':'message','text':label+' · '+theme['name']})
def omarchy_apply(name):
    theme=omarchy_themes.find(name)
    if theme: omarchy_wear(theme,'Theme applied')
    else: emit({'event':'message','text':'That theme is no longer installed'})
def omarchy_follow(now):
    """Omarchy switched themes: wear its staged copy, which includes the user's own overrides."""
    theme=omarchy_themes.read_dir(now['path'])
    if not theme: return
    theme.update(id=now['name'] if omarchy_themes.NAME.fullmatch(now['name']) else 'omarchy',name=omarchy_themes.title(now['name']))
    if now['background']: theme['backgrounds']=[now['background']]
    with prefs_lock: prefs['omarchySignature']=now['signature']
    omarchy_wear(theme,'Following Omarchy')
def omarchy_export(c):
    roles=c.get('roles') if isinstance(c.get('roles'),dict) else {}
    roles={k:v for k,v in roles.items() if k in omarchy_themes.TONES['dark'] and isinstance(v,str)}
    name=c.get('name') if isinstance(c.get('name'),str) else 'opal'
    try:
        path=omarchy_themes.export(roles,'light' if c.get('light') is True else 'dark',str(prefs.get('wallpaperPath') or ''),name)
        emit({'event':'message','text':'Saved as an Omarchy theme · '+path.replace(str(HOME),'~')})
        publish_omarchy()
    except (ValueError,OSError) as error:
        emit({'event':'message','text':'Could not save the theme: '+str(error)})
def home_watch():
    time.sleep(2)
    while True:
        try:
            sig=home_data.signature()
            if sig!=home_state['desktop']:
                home_state['desktop']=sig
                emit({'event':'desktopFiles','folder':str(home_data.desktop_dir()),'items':home_data.list_desktop()})
            city=str(prefs.get('weatherCity') or '').strip(); f=prefs.get('weatherFahrenheit') is True
            key=(city,f); now=time.time()
            if key!=home_state['weatherKey'] or now-home_state['weatherAt']>=weather.REFRESH:
                home_state['weatherKey']=key; home_state['weatherAt']=now
                emit({'event':'weather','data':weather.update(city,f,force=False) if city else None})
            # Calendars: on any file change, a change of the paths or zones, and every ten minutes so repeats move along.
            extra=tuple(p for p in (prefs.get('calendarPaths') or []) if isinstance(p,str)); zones=tuple(prefs.get('worldClocks') or ())
            ckey=(calendar_events.signature(extra),extra,zones)
            if ckey!=home_state['calendar'] or now-home_state['calendarAt']>=600:
                home_state['calendar']=ckey; home_state['calendarAt']=now
                emit({'event':'calendar','events':calendar_events.upcoming(extra=extra),'clocks':calendar_events.clocks(list(zones))})
            if now-home_state['photo']>=6*3600:
                home_state['photo']=now
                emit({'event':'photoMemory','data':home_data.memory(home_data.pictures())})
            # Following Omarchy: wear each theme it switches to, once per switch (the signature survives restarts).
            if prefs.get('omarchyFollow') is True:
                current=omarchy_themes.current()
                if current and current['signature']!=prefs.get('omarchySignature'): omarchy_follow(current)
            if now-home_state['updates']>=3*3600:
                home_state['updates']=now
                threading.Thread(target=lambda: emit({'event':'updates','count':home_data.pending_updates()}),daemon=True).start()
        except Exception: pass
        time.sleep(3)

def library_art():
    """Index existing local Steam artwork. Never download assets."""
    result={}
    bases=[HOME/'.local/share/Steam/appcache/librarycache', HOME/'.steam/steam/appcache/librarycache']
    seen=set()
    for base in bases:
        try:
            resolved=base.resolve()
            if resolved in seen or not base.is_dir(): continue
            seen.add(resolved)
            def add(path_entry, appid):
                if not appid.isdigit(): return
                name=path_entry.name.rsplit('.',1)[0].lower()
                kind='cover' if '600x900' in name or 'library_capsule' in name else 'hero' if 'library_hero' in name and 'blur' not in name else 'header' if 'library_header' in name or name=='header' else 'logo' if name=='logo' else None
                # Steam keeps the small square game icon as a hash-named JPEG beside the app folder's artwork.
                if kind is None and len(name)==40 and all(c in '0123456789abcdef' for c in name) and path_entry.name.lower().endswith('.jpg'): kind='icon'
                if kind: result.setdefault(appid,{})[kind]=pathlib.Path(path_entry.path).resolve().as_uri()
            directories=[]
            with os.scandir(base) as entries:
                for entry in entries:
                    if entry.is_file():
                        add(entry, entry.name.split('_',1)[0])
                    elif entry.is_dir():
                        directories.append((entry, entry.name, 0))
            while directories:
                entry, appid, depth=directories.pop()
                try:
                    with os.scandir(entry.path) as entries:
                        for path_entry in entries:
                            if path_entry.is_file():
                                add(path_entry, appid)
                            elif depth < 1 and path_entry.is_dir():
                                directories.append((path_entry, appid, depth+1))
                except OSError:
                    continue
        except OSError: continue
    return result

GAMES = {}
GAME_STATE = STATE_DIR / 'games.json'
def publish_games():
    """Index local games and art, remember launch commands by id, and send the list without them."""
    import game_library
    art = library_art()
    emit({'event':'libraryArt','data':art})
    try: played = json.loads(GAME_STATE.read_text())
    except (OSError, ValueError): played = {}
    games = game_library.library(art)
    GAMES.clear()
    listed = []
    for game in games:
        GAMES[game['id']] = game['launch']
        entry = {k: v for k, v in game.items() if k != 'launch'}
        entry['lastPlayed'] = max(int(entry.get('lastPlayed') or 0), int(played.get(game['id'], 0) if isinstance(played, dict) else 0))
        listed.append(entry)
    listed.sort(key=lambda g: (-g['lastPlayed'], g['title'].lower()))
    GAMES_LISTED[:]=listed
    emit({'event':'gameLibrary','data':listed})

def publish_game_widgets():
    import game_widgets
    try: emit(game_widgets.snapshot())
    except Exception as error: emit({'event':'message','text':'Game widgets: '+str(error)[:120]})

def copy_image(path):
    tool=['wl-copy','--type','image/png' if path.lower().endswith('.png') else 'image/jpeg'] if shutil.which('wl-copy') else None
    if not tool: emit({'event':'message','text':'wl-copy is not installed'}); return
    try:
        with open(path,'rb') as f: subprocess.run(tool,stdin=f,timeout=5,check=False)
        emit({'event':'message','text':'Screenshot copied'})
    except OSError: emit({'event':'message','text':'Could not copy that screenshot'})

def _power_get(): return run('powerprofilesctl','get') or 'balanced'
def _power_set(value): run('powerprofilesctl','set',value)
def _fps_get():
    import game_perf
    return game_perf.read_config().get('fpsLimit') or 0
def _fps_set(value):
    import game_perf
    game_perf.write_config(fps_limit=value)
    if GAMESCOPE[0]: GAMESCOPE[0].fps_limit(value)
def _tdp_set(value):
    import game_perf
    game_perf.set_tdp(value)
def _overlay_set(value):
    import game_perf
    game_perf.write_config(overlay=value)
PROFILES=game_profiles.Applier(_power_get,_power_set,_fps_get,_fps_set,_tdp_set,_overlay_set)
PROFILE_LOCK=threading.Lock()

def _routine_get(key):
    if key in ('dnd','light'): return bool(prefs.get(key))
    if key=='profile': return _power_get()
    if key=='nightLight': return bool(night_light.process and night_light.process.poll() is None)
    return None

def _routine_set(key,value):
    if key in ('dnd','light'):
        with prefs_lock: prefs[key]=bool(value); save()
    elif key=='profile' and value in ('power-saver','balanced','performance'):
        _power_set(value)
    elif key=='nightLight':
        night_light.set(bool(value),4000)

ROUTINES=routines_engine.RoutinesEngine(emit,_routine_get,_routine_set)
ROUTINE_LOCK=threading.Lock()
def evaluate_routines():
    with ROUTINE_LOCK:
        current=LINK.get('status') or {}
        state=LINK.get('compositor') or {}
        active=next((w for w in state.get('windows') or [] if w.get('address')==state.get('activeAddress')),{})
        ctx={
            'active_class':active.get('className',''),
            'charging':bool(current.get('charging')),
            'battery':int(current.get('battery',-1)),
            'network':str(current.get('network') or ''),
            'manual_ids':list(prefs.get('activeModes') or []),
        }
        ROUTINES.evaluate(prefs.get('routines'),ctx)
def profile_start(game_id):
    """A game came to the front: apply its profile, or the next-game preset."""
    with PROFILE_LOCK:
        if PROFILES.game==game_id: return
        profile=game_profiles.resolve(prefs,game_id)
        try: PROFILES.apply(game_id,profile)
        except Exception as error: emit({'event':'message','text':'Profile not applied: '+str(error)[:120]}); return
    emit({'event':'gameProfile','id':game_id,'profile':profile})
    import game_perf
    emit(game_perf.snapshot())
def profile_end():
    with PROFILE_LOCK:
        restored=PROFILES.restore()
    if restored:
        emit({'event':'gameProfile','id':'','profile':{}})
        import game_perf
        emit(game_perf.snapshot())

def console_action(c):
    """Game session roles on the running compositor: show the home, focus or close an app, give the overlay input."""
    action=c.get('action'); bridge=GAMESCOPE[0]
    try:
        if bridge:
            if action in ('console-enter','console-home'): bridge.home()
            elif action=='console-focus' and type(c.get('appid')) is int: bridge.focus(c['appid'])
            elif action=='console-close' and type(c.get('appid')) is int: bridge.close(c['appid'])
            elif action=='console-overlay-input': bridge.overlay_input(c.get('on') is True)
            return
        if not os.environ.get('HYPRLAND_INSTANCE_SIGNATURE'): return
        if action in ('console-enter','console-home'): hypr_actions.focus_named('Home')
        elif action=='console-release': hypr_actions.console_release()
        elif action=='console-focus' and isinstance(c.get('address'),str): hypr_actions.focus(c['address'])
    except (ValueError,OSError,subprocess.SubprocessError) as error:
        emit({'event':'message','text':'Game mode: '+str(error)[:160]})

def launch_game(game_id):
    """Launch only commands from the local index; the UI sends an id, never a command line."""
    command = GAMES.get(game_id) if isinstance(game_id, str) else None
    if not command: emit({'event':'message','text':'That game is no longer installed'}); return
    if not shutil.which(command[0]): emit({'event':'message','text':f'{command[0]} is not installed'}); return
    import game_perf
    spawn(command, game_perf.launch_env())
    try:
        try: played = json.loads(GAME_STATE.read_text())
        except (OSError, ValueError): played = {}
        if not isinstance(played, dict): played = {}
        played[game_id] = int(time.time())
        GAME_STATE.parent.mkdir(parents=True, exist_ok=True)
        temp = GAME_STATE.with_suffix('.tmp'); temp.write_text(json.dumps(played)); temp.replace(GAME_STATE)
    except OSError:
        pass

def controllers():
    from controller_mapping import device_maps, device_info, family, ranked_devices, NavigationState
    # Linux joystick API, read-only. Never grabs devices or injects global input.
    while True:
        f=None
        name=''
        profile='generic'
        for p in ranked_devices(glob.glob('/dev/input/js*')):
            candidate=None
            try:
                import fcntl
                candidate=open(p,'rb',buffering=0)
                buf=bytearray(128)
                fcntl.ioctl(candidate.fileno(), 0x80000000 | (128<<16) | (ord('j')<<8) | 0x13, buf)
                candidate_name=bytes(buf).split(b'\0',1)[0].decode(errors='replace')
                buttons=bytearray(1)
                fcntl.ioctl(candidate.fileno(), 0x80016a12, buttons)
                # Absolute pointer devices can expose js nodes too; they are not gamepads.
                if buttons[0]<6 or any(word in candidate_name.lower() for word in ('pointer','mouse','keyboard')):
                    candidate.close(); continue
                info=device_info(p)
                f=candidate; name=candidate_name; profile=family(info['name'] or candidate_name,info['vendor']); break
            except OSError:
                if candidate: candidate.close()
        emit({'event':'controller','connected':f is not None,'name':name})
        if f is None: time.sleep(5); continue
        try:
            button_codes,axis_codes=device_maps(f)
            # NavigationState owns hysteresis, repeat, trigger edges and the startup snapshot.
            navigation=NavigationState(button_codes,axis_codes,profile)
            while True:
                now=time.monotonic()
                if not select.select([f],[],[],navigation.wait(now))[0]:
                    for key in navigation.repeat(time.monotonic()): emit({'event':'navigation','key':key})
                    continue
                data=f.read(8)
                if len(data)!=8: break
                _,value,kind,number=struct.unpack('IhBB',data)
                for key in navigation.feed(kind,number,value,time.monotonic(),prefs.get('controllerLayout','standard')):
                    emit({'event':'navigation','key':key})
        except OSError: pass
        finally: f.close()
        time.sleep(2)

ORIENTATIONS = {'normal':0,'left-up':1,'bottom-up':2,'right-up':3}
def orientation_watch(process=None):
    """Follow iio-sensor-proxy through monitor-sensor and report accelerometer orientation. Quiet when there is no sensor."""
    if process is None:
        if not shutil.which('monitor-sensor'): return
        try: process=subprocess.Popen(['monitor-sensor','--accel'],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
        except OSError: return
    for line in process.stdout:
        match=re.search(r'(?:orientation changed|orientation): ([a-z-]+)',line)
        if match and match.group(1) in ORIENTATIONS:
            emit({'event':'orientation','value':match.group(1),'transform':ORIENTATIONS[match.group(1)]})

CLAUDE = {'process': None, 'id': 0}
CLAUDE_PROMPT = ("You are answering inside Opal, the user's desktop shell launcher. Keep answers short and plain. "
                 "When the user asks to change the shell, use the opal tools.")
def ask_claude(text, request):
    """Stream an answer from the Claude Code CLI (the user's own subscription) with the Opal MCP server attached."""
    stop_claude()
    if not shutil.which('claude'): emit({'event':'claude','id':request,'text':'Claude Code is not installed.','done':True,'error':True}); return
    server = str(pathlib.Path(__file__).resolve().with_name('opal_mcp.py'))
    config = json.dumps({'mcpServers': {'opal': {'command': 'python3', 'args': [server]}}})
    command = ['claude', '-p', text, '--output-format', 'stream-json', '--verbose', '--include-partial-messages', '--no-session-persistence',
               '--strict-mcp-config', '--mcp-config', config, '--allowedTools', 'mcp__opal', '--append-system-prompt', CLAUDE_PROMPT]
    try: process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, text=True, cwd=str(HOME))
    except OSError as error: emit({'event':'claude','id':request,'text':str(error),'done':True,'error':True}); return
    CLAUDE['process'], CLAUDE['id'] = process, request
    answer, tools = '', []
    for line in process.stdout:
        try: event = json.loads(line)
        except ValueError: continue
        kind = event.get('type')
        if kind == 'stream_event':
            delta = event.get('event', {}).get('delta', {})
            if delta.get('type') == 'text_delta':
                answer += delta.get('text', '')
                emit({'event':'claude','id':request,'text':answer,'tools':tools,'done':False})
        elif kind == 'assistant':
            for block in event.get('message', {}).get('content', []):
                if block.get('type') == 'tool_use':
                    tools.append(block.get('name', '').replace('mcp__opal__', '').replace('_', ' '))
                    emit({'event':'claude','id':request,'text':answer,'tools':tools,'done':False})
        elif kind == 'result':
            final = event.get('result') if isinstance(event.get('result'), str) else answer
            emit({'event':'claude','id':request,'text':final or answer,'tools':tools,'done':True,'error':bool(event.get('is_error'))})
    process.wait()
    if CLAUDE['process'] is process: CLAUDE['process'] = None

def ai_command(action):
    """AI-free mode. Remove turns AI off, takes AI entries out of other preferences and disconnects Claude Code; restore turns it back on."""
    if action=='ai-remove':
        stop_claude()
        with prefs_lock:
            prefs.update(ai_features.scrub(prefs)); prefs[ai_features.KEY]=False; save()
        done=ai_features.disconnect()
        emit({'event':'message','text':'AI features removed'+(' · Claude Code disconnected' if done else '')})
    elif action=='ai-restore':
        with prefs_lock: prefs[ai_features.KEY]=True; save()
        if ai_features.connect(pathlib.Path(__file__).resolve().with_name('opal_mcp.py')): emit({'event':'message','text':'AI features are on · Opal is connected to Claude Code'})
        else: emit({'event':'message','text':'AI features are on'})
    emit(dict(ai_features.status(),event='aiStatus',enabled=ai_features.enabled(prefs)))

def stop_claude():
    process = CLAUDE.get('process')
    if process and process.poll() is None:
        process.terminate()
    CLAUDE['process'] = None

def health_watch():
    """Check disks and temperatures every five minutes and updates every three hours; warn once per condition."""
    warned=set(); last_updates=0
    time.sleep(60)
    while True:
        report=system_tools.health(); emit(dict(report,event='health'))
        for disk in report['disks']:
            key='disk-'+disk['label']
            if disk['percent']>=92 and key not in warned: warned.add(key); emit({'event':'message','text':f"{disk['label']} disk is {disk['percent']}% full"})
            elif disk['percent']<88: warned.discard(key)
        if report['hottest']>=90 and 'hot' not in warned: warned.add('hot'); emit({'event':'message','text':f"Running hot: {report['hottest']}°C"})
        elif report['hottest']<80: warned.discard('hot')
        if time.time()-last_updates>3*3600:
            last_updates=time.time(); emit(dict(system_tools.updates(),event='updates'))
        time.sleep(300)

# ---------- Docked trackpad ----------
POINTER = {'process': None}
def pointer_command(c):
    """Forward validated trackpad commands to opal-pointer, which runs only while the phone is a trackpad."""
    action = c.get('action')
    process = POINTER['process']
    if action == 'pointer-stop':
        if process and process.poll() is None:
            try: process.stdin.close()
            except OSError: pass
            process.terminate()
        POINTER['process'] = None
        return
    if action == 'pointer-start':
        output = c.get('output')
        if not isinstance(output, str) or not re.fullmatch(r'[A-Za-z0-9._-]{1,64}', output): return
        if not process or process.poll() is not None:
            helper = shutil.which('opal-pointer') or str(HOME / '.local/bin/opal-pointer')
            if not os.path.exists(helper): emit({'event':'message','text':'The trackpad helper is not installed'}); return
            try: process = subprocess.Popen([helper], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, text=True, bufsize=1)
            except OSError as error: emit({'event':'message','text':str(error)}); return
            POINTER['process'] = process
        line = 'output ' + output
    elif action == 'pointer':
        op = c.get('op')
        if not process or process.poll() is not None: return
        if op in ('move', 'scroll'):
            dx, dy = c.get('dx'), c.get('dy')
            if type(dx) not in (int, float) or type(dy) not in (int, float) or abs(dx) > 4000 or abs(dy) > 4000: return
            line = '%s %.2f %.2f' % (op, dx, dy)
        elif op in ('down', 'up', 'click') and c.get('button') in ('left', 'right', 'middle'):
            line = op + ' ' + c['button']
        else:
            return
    else:
        return
    try: process.stdin.write(line + '\n'); process.stdin.flush()
    except (OSError, ValueError): POINTER['process'] = None

# ---------- Opal Link ----------
LINK = {'service': None}
def notify(title, body='', app='Opal Link', urgency='normal'):
    if shutil.which('notify-send'): spawn(['notify-send','-a',app,'-u',urgency,title[:200],body[:800]])

def link_clipboard(text):
    service=LINK['service']
    if not service or not prefs.get('linkClipboard',True) or not isinstance(text,str) or not text or len(text)>100000 or text==service.last_clipboard: return
    service.last_clipboard=text
    service.broadcast('kdeconnect.clipboard',{'content':text})

def link_copy(text):
    service=LINK['service']
    if service: service.last_clipboard=text
    try: subprocess.run(['wl-copy','--',text],timeout=5,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL); return True
    except (OSError,subprocess.SubprocessError): return False

def link_open_url(url):
    if isinstance(url,str) and re.match(r'https?://',url) and len(url)<4000 and shutil.which('xdg-open'): spawn(['xdg-open',url]); return True
    return False

def link_handlers(service):
    seen=set()
    def ping(device, body): notify('Ping from '+device.name, str(body.get('message','')))
    def notification(device, body):
        if body.get('isCancel') or body.get('silent') or not body.get('title') and not body.get('text'): return
        key=(device.id,body.get('id'),body.get('title'),body.get('text'))
        if key in seen: return
        seen.add(key)
        if len(seen)>500: seen.clear()
        notify(str(body.get('title') or body.get('appName') or ''), str(body.get('text','')), app=str(body.get('appName') or device.name)+' · '+device.name)
    def clip(device, body):
        if prefs.get('linkClipboard',True) and isinstance(body.get('content'),str): link_copy(body['content'])
    def share(device, body):
        if link_open_url(body.get('url')): return
        if isinstance(body.get('text'),str):
            if link_copy(body['text']): notify('Text from '+device.name,'Copied to the clipboard')
            return
        if body.get('filename'):
            def fetch():
                target=service.download(device,body,HOME/'Downloads')
                notify(('Received '+target.name) if target else 'A file from '+device.name+' did not arrive', str(target.parent) if target else '')
            threading.Thread(target=fetch,daemon=True).start()
    def find(device, body): notify(device.name+' is looking for this device','',urgency='critical')
    def handoff(device, body):
        kind,value=body.get('kind'),body.get('value')
        if kind=='url': link_open_url(value)
        elif kind=='app' and isinstance(value,str) and re.fullmatch(r'[A-Za-z0-9._-]{1,200}',value) and shutil.which('gtk-launch'): spawn(['gtk-launch',value])
        elif kind=='text' and isinstance(value,str): link_copy(value)
    def paired(device):
        if device.link:
            s=LINK.get('status') or {}
            device.link.send('kdeconnect.battery',{'currentCharge':s.get('battery',-1),'isCharging':bool(s.get('charging')),'thresholdEvent':0})
            if device.opal: device.link.send('opal.session',LINK.get('session') or {})
    service.handlers.update({'kdeconnect.ping':ping,'kdeconnect.notification':notification,'kdeconnect.clipboard':clip,'kdeconnect.clipboard.connect':clip,
                             'kdeconnect.share.request':share,'kdeconnect.findmyphone.request':find,'opal.handoff':handoff,'paired':paired})

def link_apply():
    """Start or stop Opal Link to match preferences."""
    import opal_link
    wanted=prefs.get('linkEnabled') is True
    service=LINK['service']
    if wanted and not service:
        service=opal_link.LinkService(emit, STATE_DIR/'link', device_type=prefs.get('linkDeviceType','desktop') if prefs.get('linkDeviceType') in ('desktop','laptop','phone','tablet') else 'desktop')
        link_handlers(service)
        try:
            if service.start(import_kde=prefs.get('linkImportKde',True) is not False): LINK['service']=service
        except (OSError,ValueError) as error:
            emit({'event':'link','status':'error','detail':str(error),'devices':[]})
    elif not wanted and service:
        service.stop(); LINK['service']=None
    elif not wanted:
        emit({'event':'link','status':'off','devices':[]})

def link_status(current):
    """Share battery with paired devices and the active app and media with paired Opal devices."""
    service=LINK['service']
    previous=LINK.get('status') or {}
    LINK['status']=current
    evaluate_routines()
    if not service: return
    if current.get('battery')!=previous.get('battery') or current.get('charging')!=previous.get('charging'):
        service.broadcast('kdeconnect.battery',{'currentCharge':current.get('battery',-1),'isCharging':bool(current.get('charging')),'thresholdEvent':0})
    link_session()

def link_compositor(data):
    """Keep the latest window list and focus from compositor patches."""
    state=LINK.setdefault('compositor',{})
    state.update({k:v for k,v in data.items() if k in ('windows','activeAddress')})
    evaluate_routines()
    link_session()

def link_session():
    service=LINK['service']
    if not service: return
    current=LINK.get('status') or {}
    state=LINK.get('compositor') or {}
    active=next((w for w in state.get('windows') or [] if w.get('address')==state.get('activeAddress')),{})
    share=prefs.get('linkSession',True) is not False
    session={'app':active.get('className','') if share else '','title':'','track':current.get('track','') if share else '','artist':current.get('artist','') if share else '','playing':bool(current.get('playing'))}
    if session!=LINK.get('session'):
        LINK['session']=session
        service.broadcast('opal.session',session,opal_only=True)

def link_command(c):
    action=c.get('action'); service=LINK['service']; ident=c.get('id')
    if action=='link-stop-kde':
        if shutil.which('pkill'): subprocess.run(['pkill','-x','kdeconnectd'],timeout=5)
        time.sleep(1); LINK['service']=None; link_apply(); return
    if not service: return
    if action=='link-refresh': service.announce(); service.publish()
    elif action=='link-pair': service.pair(ident)
    elif action=='link-accept': service.accept(ident,True)
    elif action=='link-reject': service.accept(ident,False)
    elif action=='link-unpair': service.unpair(ident)
    elif action=='link-ping': service.send(ident,'kdeconnect.ping',{})
    elif action=='link-ring': service.send(ident,'kdeconnect.findmyphone.request',{})
    elif action=='link-clipboard':
        text=next((e['text'] for e in clipboard.items if e['text']),'')
        if text: service.send(ident,'kdeconnect.clipboard',{'content':text})
    elif action=='link-handoff' and c.get('kind') in ('url','app','text') and isinstance(c.get('value'),str) and len(c['value'])<4000:
        service.send(ident,'opal.handoff',{'kind':c['kind'],'value':c['value']})

# The power key menu service, created in main().
POWER_KEY=[None]

def link_phone_url(url):
    """Open a tel: or sms: link on a reachable linked phone. An Opal phone gets a handoff, other phones a KDE Connect share."""
    service=LINK['service']
    if not service: return False
    with service.lock: devices=[d for d in service.devices.values() if d.link and d.paired and d.type=='phone']
    for device in devices:
        if device.opal: service.send(device.id,'opal.handoff',{'kind':'url','value':url})
        else: service.send(device.id,'kdeconnect.share.request',{'url':url})
        return True
    return False

def session_object_path(session_id):
    """Encode a logind session ID as its D-Bus object path, like systemd's bus_path_encode."""
    if not session_id: return ''
    out=''.join(c if c.isalnum() and c.isascii() and not (i==0 and c.isdigit()) else '_%02x'%ord(c) for i,c in enumerate(session_id))
    return '/org/freedesktop/login1/session/'+out

def logind_locks(session_id=None, monitor=None):
    """Follow logind Lock requests for this session, so loginctl lock-session and suspend open the Opal lock screen."""
    path=session_object_path(session_id if session_id is not None else os.environ.get('XDG_SESSION_ID',''))
    if not path or not shutil.which('gdbus'): return
    try:
        process=monitor or subprocess.Popen(['gdbus','monitor','--system','--dest','org.freedesktop.login1','--object-path',path],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
    except OSError:
        return
    for line in process.stdout:
        if line.startswith(path+':') and 'org.freedesktop.login1.Session.Lock ()' in line:
            emit({'event':'lock'})
        elif line.startswith(path+':') and 'org.freedesktop.login1.Session.Unlock ()' in line:
            emit({'event':'unlock'})

def main():
    import atexit, signal
    global system_osk
    system_osk=SystemOsk()
    atexit.register(clipboard.stop)
    atexit.register(system_osk.stop)
    atexit.register(status_workers.shutdown, wait=False, cancel_futures=True)
    def shutdown(signum, frame):
        clipboard.stop()
        system_osk.stop()
        raise SystemExit(0)
    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)
    threading.Thread(target=clipboard.watch,daemon=True).start()
    emit({'event':'preferences','data':prefs})
    system_osk.auto()
    threading.Thread(target=commands,daemon=True).start()
    threading.Thread(target=controllers,daemon=True).start()
    threading.Thread(target=logind_locks,daemon=True).start()
    POWER_KEY[0]=power_key.PowerKey(emit,prefs,hypr_actions,link_url=link_phone_url)
    atexit.register(POWER_KEY[0].stop)
    threading.Thread(target=POWER_KEY[0].start,daemon=True).start()
    threading.Thread(target=orientation_watch,daemon=True).start()
    threading.Thread(target=health_watch,daemon=True).start()
    threading.Thread(target=publish_games,daemon=True).start()
    threading.Thread(target=link_apply,daemon=True).start()
    threading.Thread(target=home_watch,daemon=True).start()
    if gamescope_bridge.active():
        # Opal is the gamescope shell: the bridge reports windows and focus instead of Hyprland.
        try:
            GAMESCOPE[0]=gamescope_bridge.Bridge(emit)
            threading.Thread(target=GAMESCOPE[0].run,daemon=True).start()
        except Exception as error:
            emit({'event':'message','text':'Gamescope bridge failed: '+str(error)[:160]})
    from hypr_events import listen as listen_hyprland
    def compositor_emit(data):
        emit(data)
        if data.get('event')=='compositor':
            link_compositor(data.get('data') or {})
            try: floating_watch(data.get('data') or {})
            except (ValueError,OSError,KeyError,TypeError): pass
            drag=(data.get('data') or {}).get('windowDrag')
            if drag and drag.get('kind')=='begin' and prefs.get('floatingMode'): threading.Thread(target=drag_began,args=(drag.get('address',''),),daemon=True).start()
            if drag and drag.get('kind') in ('end','unsnap'): threading.Thread(target=floating_drag,args=(drag,),daemon=True).start()
            if drag and drag.get('kind') in ('zone','end'):
                snap_seq[0]+=1
                threading.Thread(target=snap_preview,args=(drag if drag.get('kind')=='zone' else {'zone':''},snap_seq[0]),daemon=True).start()
    if not GAMESCOPE[0]: threading.Thread(target=listen_hyprland, args=(compositor_emit,), daemon=True).start()
    publish_status=lambda data: emit({'event':'status','data':data})
    threading.Thread(target=listen_audio,args=(publish_status,),daemon=True).start()
    threading.Thread(target=watch_fast_state,args=(publish_status,),daemon=True).start()
    last_published={}
    last_load={}
    last_load_time=float('-inf')
    while True:
        try:
            current=status()
            changed=status_delta(last_published,current)
            load=load_delta(last_load,current)
            if changed:
                emit({'event':'status','data':changed})
                last_published.update(changed)
            sent_load=bool(load) and time.monotonic()-last_load_time>=LOAD_INTERVAL
            if sent_load:
                emit({'event':'load','data':load})
                last_load.update(load)
                last_load_time=time.monotonic()
            if changed or sent_load: link_status(current)
        except Exception: pass
        time.sleep(2)

if __name__ == '__main__':
    main()
