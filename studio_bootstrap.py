"""Local Shorts Studio Windows-friendly startup, using only the Python standard library.

Selects an unused port, preserves settings across extracted releases, and prints diagnostics.
"""
import os
import shutil
import socket
import subprocess
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOG = ROOT / 'logs'
LOG.mkdir(exist_ok=True)
START = LOG / 'startup.log'
APP_NAME = 'LocalShortsStudio'


def message(value):
    line = f'[{datetime.now():%Y-%m-%d %H:%M:%S}] {value}'
    print(line, flush=True)
    with START.open('a', encoding='utf-8') as fp:
        fp.write(line + '\n')


def redact(s):
    key_file = ROOT / '.env'
    if key_file.is_file():
        for line in key_file.read_text(encoding='utf-8-sig', errors='replace').splitlines():
            if '=' in line and not line.lstrip().startswith('#'):
                name, value = line.split('=', 1)
                if name.strip().endswith(('KEY', 'TOKEN')) and value.strip() and len(value.strip()) > 7:
                    s = s.replace(value.strip(), '[REDACTED]')
    return s

def command(args, label):
    message(label)
    result = subprocess.run(args, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding='utf-8', errors='replace')
    if result.returncode:
        (LOG / 'last_command_error.log').write_text(redact(result.stdout[-16000:]), encoding='utf-8')
        print(redact(result.stdout[-4000:]), flush=True)
        raise RuntimeError(f'{label} failed (exit {result.returncode}); see logs\\last_command_error.log')
    message(label + ': OK')
    return result.stdout


def credential_count(path):
    if not path.is_file():
        return 0
    try:
        values = dict(line.strip().split('=', 1) for line in path.read_text(encoding='utf-8-sig').splitlines()
                      if '=' in line and not line.lstrip().startswith('#'))
        return sum(bool(values.get(key, '').strip()) for key in
                   ('GEMINI_API_KEY', 'GROQ_API_KEY', 'CLOUDFLARE_API_TOKEN'))
    except (UnicodeError, ValueError, OSError):
        return 0


def settings_store():
    location = os.environ.get('LOCALAPPDATA')
    if location:
        return Path(location) / APP_NAME / 'settings'
    return Path.home() / '.localshortsstudio' / 'settings'


def legacy_projects():
    """Only inspect predictable, local previous extraction locations (never upload settings)."""
    downloads = Path.home() / 'Downloads'
    roots = [ROOT.parent.parent, downloads]
    found = []
    for base in roots:
        if not base.is_dir():
            continue
        for pattern in ('LocalShortsStudio_v*/LocalShortsStudio', 'LocalShortsStudio*/LocalShortsStudio',
                        'LocalShortsStudio_v*', 'LocalShortsStudio'):
            for p in base.glob(pattern):
                if p.is_dir() and p.resolve() != ROOT.resolve() and p not in found:
                    found.append(p)
        # v4.7: GitHub "Download ZIP" folders (VideoAi-main, and VideoAi-main\VideoAi-main when Windows
        # extracts into a folder of the same name); only folders that really are this studio count
        for pattern in ('VideoAi*', 'videoai*', 'VideoAi*/VideoAi*', 'videoai*/videoai*'):
            for p in base.glob(pattern):
                if (p.is_dir() and (p / 'studio_bootstrap.py').is_file() and p.resolve() != ROOT.resolve()
                        and p not in found):
                    found.append(p)
    return found


def restore_settings():
    """A local install's real settings always win; never overwrite user changes."""
    store = settings_store()
    store.mkdir(parents=True, exist_ok=True)
    previous = legacy_projects()
    env = ROOT / '.env'
    saved_env = store / '.env'
    if credential_count(env):
        shutil.copy2(env, saved_env)
        message('Using credentials already stored in this installation.')
    elif credential_count(saved_env):
        shutil.copy2(saved_env, env)
        message('Restored saved credentials from local Windows user settings.')
    else:
        candidates = sorted((p / '.env' for p in previous if credential_count(p / '.env')),
                            key=lambda p: (credential_count(p), p.stat().st_mtime), reverse=True)
        if candidates:
            shutil.copy2(candidates[0], env)
            shutil.copy2(env, saved_env)
            message('Imported existing credentials from an older Local Shorts Studio installation.')
        else:
            if not env.exists():
                shutil.copy2(ROOT / '.env.example', env)
            message('No existing API credentials found. Configure them once in .env.')

    config = ROOT / 'config.toml'
    default = ROOT / 'config.example.toml'
    saved_config = store / 'config.toml'
    local_custom = config.is_file() and config.read_bytes() != default.read_bytes()
    if local_custom:
        shutil.copy2(config, saved_config)
        message('Keeping current custom configuration.')
    elif saved_config.is_file():
        shutil.copy2(saved_config, config)
        message('Restored saved custom configuration.')
    else:
        candidates = [p / 'config.toml' for p in previous if (p / 'config.toml').is_file()]
        candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        if candidates:
            shutil.copy2(candidates[0], config)
            shutil.copy2(config, saved_config)
            message('Imported existing configuration from an older installation.')
        elif not config.exists():
            shutil.copy2(default, config)
            message('Created history configuration from included defaults.')


def restore_topic_history():
    """Carry forward prior topic history so a fresh extraction avoids repeats.

    Never overwrites data in the current installation and never copies old
    credentials or generated media into another location.
    """
    import json
    local = ROOT / 'data' / 'history.json'
    if local.is_file():
        return
    candidates = []
    for project in legacy_projects():
        history = project / 'data' / 'history.json'
        if history.is_file() and history.stat().st_size < 2_000_000:
            try:
                items = json.loads(history.read_text(encoding='utf-8'))
                if isinstance(items, list) and all(isinstance(x, dict) for x in items):
                    candidates.append((history.stat().st_mtime, history))
            except (OSError, UnicodeError, ValueError):
                pass
    if candidates:
        local.parent.mkdir(exist_ok=True)
        shutil.copy2(max(candidates)[1], local)
        message('Imported previously used history topics to avoid repeating them.')


def _dir_size(path, limit):
    total = 0
    for f in path.rglob('*'):
        if f.is_file():
            total += f.stat().st_size
            if total > limit:
                break
    return total


def restore_kids():
    """v4.7: the kids section's own settings, its drawn characters and its list of past videos come with you to
    a newer download, like the keys do. Nothing in this folder is ever overwritten."""
    import json
    kids = ROOT / 'kids'
    kids.mkdir(exist_ok=True)
    store = settings_store()
    store.mkdir(parents=True, exist_ok=True)
    config, saved = kids / 'config.toml', store / 'kids_config.toml'
    previous = sorted(legacy_projects(), key=lambda p: p.stat().st_mtime, reverse=True)
    if config.is_file():
        shutil.copy2(config, saved)
    elif saved.is_file():
        shutil.copy2(saved, config)
        message('Restored saved kids settings.')
    else:
        old = next((p / 'kids' / 'config.toml' for p in previous if (p / 'kids' / 'config.toml').is_file()), None)
        if old:
            shutil.copy2(old, config)
            shutil.copy2(config, saved)
            message('Imported kids settings from an older download.')
    history = kids / 'data' / 'history.json'
    if not history.is_file():
        for p in previous:
            old = p / 'kids' / 'data' / 'history.json'
            try:
                if old.is_file() and old.stat().st_size < 2_000_000 and isinstance(
                        json.loads(old.read_text(encoding='utf-8')), list):
                    history.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(old, history)
                    message('Imported the list of earlier kids videos (keeps new videos different).')
                    break
            except (OSError, UnicodeError, ValueError):
                continue
    cast = kids / 'cast'
    if not (cast.is_dir() and any(cast.iterdir())):
        for p in previous:
            old = p / 'kids' / 'cast'
            # drawn characters and places are reused for free; videos in kids\output are left where they are
            if old.is_dir() and any(old.glob('*/sprite.png')) and _dir_size(old, 500_000_000) <= 500_000_000:
                shutil.copytree(old, cast, dirs_exist_ok=True)
                message('Imported your drawn kids characters and places from an older download.')
                break


def restore_stories():
    """v4.8: the Stories 18-24 section's settings and its list of past stories come with you to a newer
    download. Nothing in this folder is ever overwritten."""
    stories = ROOT / 'stories'
    stories.mkdir(exist_ok=True)
    store = settings_store()
    store.mkdir(parents=True, exist_ok=True)
    config, saved = stories / 'config.toml', store / 'stories_config.toml'
    previous = sorted(legacy_projects(), key=lambda p: p.stat().st_mtime, reverse=True)
    if config.is_file():
        shutil.copy2(config, saved)
    elif saved.is_file():
        shutil.copy2(saved, config)
        message('Restored saved Stories 18-24 settings.')
    history = stories / 'data' / 'history.json'
    if not history.is_file():
        for p in previous:
            old = p / 'stories' / 'data' / 'history.json'
            if old.is_file() and old.stat().st_size < 2_000_000:
                history.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(old, history)
                message('Imported the list of earlier Stories 18-24 videos.')
                break


YOUTUBE_FILES = ('client_secret.json', 'data/youtube_token.json', 'data/youtube_settings.json',
                 'kids/data/youtube_token.json', 'kids/data/youtube_settings.json',
                 'stories/data/youtube_token.json', 'stories/data/youtube_settings.json')


def restore_youtube():
    """v5.2: your YouTube connections (history, kids, stories) and client_secret.json come with you to a
    newer download. A private copy lives in your user folder (%LOCALAPPDATA%\\LocalShortsStudio\\youtube), never
    in the app folder or in git. Nothing here is ever overwritten; a Disconnect in the app removes the copy."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from studio import user_data
    kept = user_data.root() / 'youtube'
    first = not kept.is_dir()  # the first v5.2 start may still find a sign-in in an older download
    kept.mkdir(parents=True, exist_ok=True)
    previous = sorted(legacy_projects(), key=lambda p: p.stat().st_mtime, reverse=True) if first else []
    restored = 0
    for name in YOUTUBE_FILES:
        rel = Path(name)
        here, copy = ROOT / rel, kept / '__'.join(rel.parts)
        if here.is_file():
            if not copy.is_file():
                shutil.copy2(here, copy)
            continue
        source = copy if copy.is_file() else next((p / rel for p in previous if (p / rel).is_file()), None)
        if source:
            here.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, here)
            if not copy.is_file():
                shutil.copy2(here, copy)
            restored += 1
    if restored:
        message(f'Kept your YouTube connection from before ({restored} file(s)).')


def _ffmpeg_candidates():
    appdata = os.getenv('LOCALAPPDATA', '')
    found = []
    if appdata:
        found.append(Path(appdata) / 'Microsoft' / 'WinGet' / 'Links' / 'ffmpeg.exe')
        found += list((Path(appdata) / 'Microsoft' / 'WinGet' / 'Packages').glob('Gyan.FFmpeg*/*/bin/ffmpeg.exe'))
    found.append(Path('C:/ffmpeg/bin/ffmpeg.exe'))
    return [p for p in found if p.is_file()]


def ensure_ffmpeg():
    """Find FFmpeg; on Windows install it once with winget when it is missing."""
    if shutil.which('ffmpeg'):
        return
    found = _ffmpeg_candidates()
    if not found and os.name == 'nt' and shutil.which('winget'):
        message('FFmpeg not found. Installing it now (one time only)...')
        subprocess.run(['winget', 'install', '--id', 'Gyan.FFmpeg', '-e', '--silent',
                        '--accept-package-agreements', '--accept-source-agreements'], cwd=ROOT)
        found = _ffmpeg_candidates()
    if not found:
        raise RuntimeError('FFmpeg not found. Install it with: winget install --id Gyan.FFmpeg -e '
                           '(or from https://www.gyan.dev/ffmpeg/builds/) and start again.')
    os.environ['PATH'] = str(found[0].parent) + os.pathsep + os.environ.get('PATH', '')
    message('Using FFmpeg from ' + str(found[0].parent))


def ask_for_keys_once():
    """First run without keys: open .env in Notepad so the user can paste them, then continue."""
    env = ROOT / '.env'
    if credential_count(env) or os.name != 'nt' or not sys.stdin or not sys.stdin.isatty():
        return
    print()
    print('=' * 60)
    print(' API KEYS NEEDED (one time only, all have free plans)')
    print('=' * 60)
    print(' Notepad will open the .env file. Paste your keys after the = signs,')
    print(' then SAVE (Ctrl+S) and CLOSE Notepad. The studio continues by itself.')
    print('   Gemini (scripts):     https://aistudio.google.com/apikey')
    print('   Groq (backup):        https://console.groq.com/keys')
    print('   Cloudflare (images):  https://dash.cloudflare.com  (Account ID + Workers AI token)')
    print(' You can skip this: the dashboard opens anyway and shows what is missing.')
    print()
    subprocess.run(['notepad.exe', str(env)])
    if credential_count(env):
        shutil.copy2(env, settings_store() / '.env')
        message('API keys saved. They are kept for future downloads of the studio too.')
    else:
        message('No keys entered yet. Add them later in .env and restart.')


def port_is_available(port):
    """Request an exclusive IPv4 bind; do not terminate other processes."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        try:
            sock.bind(('127.0.0.1', port))
        except OSError:
            return False
    return True


def start_streamlit(py):
    attempted = []
    for port in range(8501, 8531):
        if not port_is_available(port):
            message(f'Port {port} is busy; trying the next port.')
            continue
        url = f'http://localhost:{port}'
        message(f'Starting Studio on {url} (keep this terminal open).')
        cmd = [str(py), '-m', 'streamlit', 'run', 'app.py', '--server.address', '127.0.0.1',
               '--server.port', str(port), '--server.headless', 'false',
               '--browser.gatherUsageStats', 'false']
        # Output remains visible and is also recorded for troubleshooting.
        startup_output = []
        with (LOG / 'streamlit.log').open('a', encoding='utf-8') as log:
            proc = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace',
                                    bufsize=1)
            try:
                for line in proc.stdout:
                    print(redact(line), end='', flush=True)
                    log.write(redact(line))
                    log.flush()
                    if len(startup_output) < 60:
                        startup_output.append(line)
                rc = proc.wait()
            except KeyboardInterrupt:
                proc.terminate()
                proc.wait(timeout=10)
                message('Studio stopped by user.')
                return 0
        if rc == 0:
            return 0
        recent = ''.join(startup_output).lower()
        if 'port ' in recent and ('not available' in recent or 'already in use' in recent):
            attempted.append(port)
            message(f'Port {port} became unavailable during launch; retrying.')
            continue
        raise RuntimeError(f'Streamlit exited with code {rc}. See logs\\streamlit.log')
    raise RuntimeError('No available Studio port between 8501 and 8530. ' + str(attempted))


def main():
    os.chdir(ROOT)
    message('Local Shorts Studio v5.2 starting')
    if sys.version_info < (3, 11) or sys.version_info >= (3, 13):
        raise RuntimeError('Python 3.11 or 3.12 (64-bit) required. Detected: ' + sys.version)
    restore_settings()
    restore_topic_history()
    try:
        restore_kids()
    except Exception as exc:  # never stop the studio over a copy
        message('kids settings import skipped: ' + redact(str(exc)))
    try:
        restore_stories()
    except Exception as exc:  # never stop the studio over a copy
        message('stories settings import skipped: ' + redact(str(exc)))
    try:
        restore_youtube()
    except Exception as exc:  # never stop the studio over a copy
        message('YouTube connection import skipped: ' + redact(str(exc)))
    ask_for_keys_once()
    try:  # v3.8: add new settings (trends, fact-check rounds, ...) without changing existing values
        subprocess.run([sys.executable, str(ROOT / 'configure.py'), '--add-missing'], cwd=ROOT, timeout=60)
    except Exception as exc:
        message('config upgrade skipped: ' + redact(str(exc)))
    ensure_ffmpeg()
    venv = ROOT / '.venv'
    py = venv / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    if not py.is_file():
        command([sys.executable, '-m', 'venv', str(venv)], 'Creating Python environment')
    flag = venv / '.lss_v38_dependencies_ready'
    if not flag.is_file():
        command([str(py), '-m', 'pip', 'install', '--disable-pip-version-check', '-r', 'requirements.txt'], 'Installing dependencies')
        flag.write_text('installed', encoding='utf-8')
    command([str(py), 'studio_startup_check.py'], 'Checking application imports')
    return start_streamlit(py)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        message('Stopped by user')
        sys.exit(0)
    except Exception as error:
        message('STARTUP ERROR: ' + redact(str(error)))
        (LOG / 'startup_traceback.log').write_text(traceback.format_exc(), encoding='utf-8')
        sys.exit(1)
