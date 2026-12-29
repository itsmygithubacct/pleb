"""Run the session's actual lifecycle section with private process stand-ins.

The earlier configuration/storage preflight is covered separately. In a mapped
user namespace its host-root ancestors are deliberately untrusted; this fixture
supplies normalized settings and executes the unchanged lifecycle source text.
"""
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import tempfile
import time
import unittest

from _env_support import clean_env

ROOT = Path(__file__).resolve().parents[1]


class SessionProcesses(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='pleb-session-', dir=Path.home())
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.bin = self.root / 'bin'
        self.bin.mkdir()
        self.handles = []
        self.controls = []
        self.addCleanup(self.cleanup)
        for name in ('xset', 'xsetroot', 'xrandr', 'xterm'):
            self.script(name, '#!/bin/sh\nexit 0\n')
        # Never the real xdotool: nothing here may reach a display. It records
        # what it was asked, and does nothing.
        self.script('xdotool', '#!/bin/sh\nprintf "%s\\n" "$@" >"$FIXTURE_ROOT/xdotool.argv"\nexit 0\n')
        self.script('xprop', '''#!/bin/sh
if [ "$FIXTURE_MODE" = adopted ] || { [ "$FIXTURE_MODE" = ready ] && [ -f "$FIXTURE_ROOT/wm.pid" ]; }; then
    printf '_NET_SUPPORTING_WM_CHECK: window id # 0x123\n'
else
    exit 1
fi
''')
        for name in ('wm', 'kilix'):
            self.script(name, '''#!/usr/bin/python3
import os,signal,time
from pathlib import Path
name=Path(__file__).name
signal.signal(signal.SIGTERM,signal.SIG_IGN)
Path(os.environ['FIXTURE_ROOT'],name+'.pid').write_text(str(os.getpid()))
if name=='kilix' and os.environ['FIXTURE_MODE']=='adopted': raise SystemExit(0)
while True: time.sleep(.05)
''')
        self.env = clean_env(self.root, PATH=str(self.bin)+':/usr/bin:/bin',
                             DISPLAY='', XAUTHORITY='', PLEB_MIC_DEFAULT='off',
                             PLEB_CLIPBOARD='off', PLEB_NO_FILL='1',
                             PLEB_CONFIG_HOME=str(self.root/'config'),
                             PLEB_DESKTOP='0', PLEB_RESPAWN='0',
                             PLEB_WM=str(self.bin/'wm'), PLEB_WM_TIMEOUT='30',
                             PLEB_LOG=str(self.root/'session.log'),
                             KILIX=str(self.bin/'kilix'), KILIX_DIR=str(self.root/'absent'),
                             FIXTURE_ROOT=str(self.root), FIXTURE_MODE='starting')
        source = (ROOT/'bin/pleb-session').read_text()
        lifecycle = source.split('# --- window manager ---', 1)[1]
        # the rescue-terminal definitions that precede the lifecycle section
        self.rescue = '# --- rescue terminals' + source.split(
            '# --- rescue terminals', 1)[1].split('# --- locate a runnable kilix', 1)[0]
        # The lifecycle calls _pleb_installed, which the real session defines
        # earlier. Take it verbatim, its package tree relocated to an empty
        # fixture path so an installed pleb package cannot reach this test.
        start = source.index('_PLEB_PACKAGED_TREE=/usr/lib/pleb\n')
        mapping = source[start:source.index('\n}\n', start) + 3].replace(
            '_PLEB_PACKAGED_TREE=/usr/lib/pleb',
            '_PLEB_PACKAGED_TREE=' + str(self.root/'no-package'))
        self.driver = self.root/'session-under-test'
        self.driver.write_text('''#!/bin/bash
set -u
_PLEB_OPENBOX_CONFIG_DEFAULT=0
PLEB_OPENBOX_CONFIG=/unused
_PLEB_KILIX_ARGS_DEFAULT=1
_PLEB_RUN_ALIASES_DEFAULT=1
KILIX_RUN_ALIAS_APPS=
KILIX_RUN_ALIAS_EXCLUDE_APPS=
exec >>"$PLEB_LOG" 2>&1
'''+mapping+'''
'''+self.rescue+'''
# --- window manager ---'''+lifecycle)
        self.driver.chmod(0o700)

    def script(self, name, text):
        p = self.bin/name
        p.write_text(text)
        p.chmod(0o700)

    def start(self):
        with (self.root/'startup.log').open('w') as log:
            self.process = subprocess.Popen([str(self.driver)], env=self.env,
                                            stdout=log, stderr=log)
        self.handles.append((self.process.pid, os.pidfd_open(self.process.pid)))
        return self.process

    def child(self, name, previous=None):
        path = self.root/(name+'.pid')
        until = time.monotonic()+8
        while True:
            try:
                pid = int(path.read_text())
                if pid != previous:
                    fd = os.pidfd_open(pid)
                    self.handles.append((pid, fd))
                    return pid
            except (FileNotFoundError, ProcessLookupError, ValueError):
                pass
            if time.monotonic() >= until or self.process.poll() is not None:
                self.fail('child did not start: '+self.log())
            time.sleep(.02)

    def engine_exits(self, *statuses):
        self.script('kilix', '''#!/usr/bin/python3
import json,os,time
from pathlib import Path
root=Path(os.environ['FIXTURE_ROOT'])
record=root/'engine-runs.json'
runs=json.loads(record.read_text()) if record.exists() else []
statuses='''+repr(statuses)+'''
status=statuses[min(len(runs),len(statuses)-1)]
runs.append({'pid':os.getpid(),'status':status,
             'startup_token':os.environ.get('KITTY_PTY_BROKER_STARTUP_TOKEN'),
             'recover_startup':os.environ.get('KITTY_PTY_BROKER_RECOVER_STARTUP')})
pending=record.with_suffix('.pending')
pending.write_text(json.dumps(runs))
pending.replace(record)
(root/'kilix.pid').write_text(str(os.getpid()))
time.sleep(.2)
if status is not None: raise SystemExit(status)
while True: time.sleep(.05)
''')

    def engine_runs(self):
        return json.loads((self.root/'engine-runs.json').read_text())

    def log(self):
        p = self.root/'session.log'
        return p.read_text() if p.exists() else (self.root/'startup.log').read_text()

    def cleanup(self):
        for _, fd in reversed(self.handles):
            try:
                signal.pidfd_send_signal(fd, signal.SIGKILL)
            except ProcessLookupError:
                pass
            os.close(fd)
        if hasattr(self, 'process'):
            self.process.wait(timeout=5)
        for control in self.controls:
            control.wait(timeout=5)

    def assert_stopped(self, *pids):
        for pid in pids:
            self.assertFalse(Path('/proc',str(pid)).exists(), (pid,self.log()))

    def test_term_during_window_manager_startup_reaps_resistant_child(self):
        p = self.start()
        wm = self.child('wm')
        p.terminate()
        self.assertEqual(p.wait(timeout=7), 143, self.log())
        self.assert_stopped(wm)
        self.assertFalse((self.root/'kilix.pid').exists())

    def test_no_wm_kiosk_shutdown_reaps_resistant_engine(self):
        self.env.update(PLEB_WM='none', PLEB_RESPAWN='1')
        p = self.start()
        engine = self.child('kilix')
        p.terminate()
        self.assertEqual(p.wait(timeout=7), 143, self.log())
        self.assert_stopped(engine)

    def test_owned_wm_and_engine_shutdown_is_bounded_and_reaped(self):
        self.env['FIXTURE_MODE']='ready'
        p = self.start()
        wm, engine = self.child('wm'), self.child('kilix')
        p.terminate()
        self.assertEqual(p.wait(timeout=7), 143, self.log())
        self.assert_stopped(wm, engine)

    def test_failed_wm_readiness_reaps_resistant_child(self):
        self.env['PLEB_WM_TIMEOUT']='1'
        p = self.start()
        wm = self.child('wm')
        self.assertEqual(p.wait(timeout=7), 78, self.log())
        self.assert_stopped(wm)

    def test_adopted_wm_control_survives_normal_session_exit(self):
        control = subprocess.Popen(['/usr/bin/python3','-c','import time;time.sleep(30)'])
        self.controls.append(control)
        self.handles.append((control.pid,os.pidfd_open(control.pid)))
        self.env['FIXTURE_MODE']='adopted'
        p = self.start()
        self.assertEqual(p.wait(timeout=7), 0, self.log())
        self.assertIsNone(control.poll())
        self.assertFalse((self.root/'wm.pid').exists())

    def test_signal_between_spawn_and_identity_publication_is_deferred(self):
        text = self.driver.read_text()
        # Deterministically interrupt the actual launch helper at its publication
        # boundary. The child and cleanup are real; only signal timing is injected.
        text = text.replace('    child=$!\n', '    child=$!\n'
                            '    printf "%s" "$child" >"$FIXTURE_ROOT/launch.pid"\n'
                            '    kill -TERM "$$"\n', 1)
        self.driver.write_text(text)
        p = self.start()
        self.assertEqual(p.wait(timeout=7), 143, self.log())
        self.assert_stopped(int((self.root/'launch.pid').read_text()))

    def test_wrong_start_tick_does_not_signal_a_live_direct_child(self):
        setup = self.driver.read_text().split('PLEB_WM_ACTIVE="$(_pleb_wm_window)"', 1)[0]
        self.driver.write_text(setup+'''
"$KILIX" &
control=$!
_pleb_record_identity "$control" expected
_pleb_stop_owned "$control:0" || exit 81
_pleb_owned_alive "$control" "$expected" || exit 82
_pleb_stop_owned "$control:$expected" || exit 83
''')
        p = self.start()
        self.assertEqual(p.wait(timeout=7), 0, self.log())

    def test_ended_group_leader_does_not_keep_the_others_running(self):
        setup = self.driver.read_text().split('PLEB_WM_ACTIVE="$(_pleb_wm_window)"', 1)[0]
        self.driver.write_text(setup+'''
setsid sh -c 'sleep 30 & echo $! >"$FIXTURE_ROOT/member.pid"' &
leader=$!
wait "$leader"
"$KILIX" &
control=$!
_pleb_record_identity "$control" expected
_pleb_stop_owned "$leader:1" "$control:$expected"
stopped=$?
kill "$(cat "$FIXTURE_ROOT/member.pid")"
[ "$stopped" = 0 ] || exit 81
! _pleb_owned_alive "$control" "$expected" || exit 82
''')
        p = self.start()
        self.assertEqual(p.wait(timeout=7), 0, self.log())

    def test_cleanup_failure_is_not_reported_as_success(self):
        setup = self.driver.read_text().split('PLEB_WM_ACTIVE="$(_pleb_wm_window)"', 1)[0]
        self.driver.write_text(setup+'\n_pleb_stop_owned() { return 1; }\nexit 0\n')
        p = self.start()
        self.assertEqual(p.wait(timeout=7), 1, self.log())

    def test_recovery_terminal_remains_owned_during_signal(self):
        self.env['PLEB_WM_TIMEOUT']='1'
        self.script('xterm', (self.bin/'kilix').read_text())
        p = self.start()
        wm = self.child('wm')
        terminal = self.child('xterm')
        p.terminate()
        self.assertEqual(p.wait(timeout=7), 143, self.log())
        self.assert_stopped(wm, terminal)

    def recording_xterm(self):
        self.script('xterm', '#!/bin/sh\nprintf "%s\\n" "$@" >"$FIXTURE_ROOT/xterm.argv"\nexit 0\n')

    def wait_for(self, name):
        path = self.root / name
        until = time.monotonic() + 8
        while not path.exists():
            if time.monotonic() >= until:
                self.fail(name + ' was not written: ' + self.log())
            time.sleep(.02)
        time.sleep(.05)
        return path.read_text().splitlines()

    def test_the_recovery_terminal_carries_the_rescue_class_and_the_callers_arguments(self):
        # The window manager never comes up, so the session opens its rescue
        # terminal through _pleb_recovery_terminal.
        self.env['PLEB_WM_TIMEOUT'] = '1'
        self.recording_xterm()
        p = self.start()
        argv = self.wait_for('xterm.argv')
        p.wait(timeout=7)
        self.assertEqual(argv[:4], ['-name', 'pleb-recovery', '-geometry', '100x30'], argv)
        self.assertNotIn('-class', argv)        # the class stays XTerm: app-defaults
        self.assertEqual(argv[4:7], ['-e', 'sh', '-c'], argv)
        self.assertEqual(argv[-1], str(self.root / 'session.log'))

    def test_the_recovery_terminal_is_given_the_input_focus_without_a_pointer_action(self):
        self.env.update(PLEB_WM_TIMEOUT='1', DISPLAY=':77')
        self.recording_xterm()
        p = self.start()
        self.assertEqual(self.wait_for('xdotool.argv'),
                         ['search', '--sync', '--onlyvisible', '--classname', 'pleb-recovery',
                          'windowfocus', '%1'])
        p.wait(timeout=7)

    def test_no_display_means_no_focus_attempt_and_the_terminal_still_opens(self):
        self.env['PLEB_WM_TIMEOUT'] = '1'
        self.recording_xterm()
        p = self.start()                      # DISPLAY is empty
        argv = self.wait_for('xterm.argv')
        p.wait(timeout=7)
        self.assertEqual(argv[:2], ['-name', 'pleb-recovery'])
        self.assertFalse((self.root / 'xdotool.argv').exists())

    def test_a_missing_kilix_opens_the_same_rescue_terminal(self):
        """The pre-window-manager branch of pleb-session, run as written with a
        recording xterm and xdotool and no display server."""
        source = (ROOT / 'bin/pleb-session').read_text()
        block = source.split('if [ ! -x "$KILIX" ]; then', 1)[1].split('\nfi\n', 1)[0]
        self.recording_xterm()
        script = self.root / 'missing-kilix'
        script.write_text('#!/bin/bash\nset -u\n' + self.rescue +
                          'KILIX=/nonexistent/kilix\nif [ ! -x "$KILIX" ]; then' + block + '\nfi\n')
        script.chmod(0o700)
        self.env['DISPLAY'] = ':77'
        done = subprocess.run([str(script)], env=self.env, capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        argv = self.wait_for('xterm.argv')
        self.assertEqual(argv[:4], ['-name', 'pleb-recovery', '-geometry', '100x30'], argv)
        self.assertEqual(argv[-1], '/nonexistent/kilix')
        self.assertEqual(self.wait_for('xdotool.argv')[-3:], ['pleb-recovery', 'windowfocus', '%1'])

    def with_services(self):
        self.env.update(PLEB_SESSION_SERVICES='on', PLEB_INPUT_METHOD='off',
                        DISPLAY=':77', DBUS_SESSION_BUS_ADDRESS='unix:path=/fixture',
                        PYTHONPATH=str(self.root), FIXTURE_MODE='ready')
        locker = self.root / 'pleb-lock'
        locker.write_text((ROOT / 'bin/pleb-lock').read_text())
        locker.chmod(0o700)
        self.script('i3lock', '#!/bin/sh\nexit 0\n')
        self.script('xfconf-query', '#!/bin/sh\nexit 0\n')
        for name in ('xss-lock', 'screensaver', 'notifications', 'lxpolkit', 'xfce4-power-manager', 'blueman-applet', 'udiskie'):
            # Publish a complete registration record before logind can observe it.
            body = (self.bin / 'wm').read_text().replace(
                "Path(os.environ['FIXTURE_ROOT'],name+'.pid').write_text(str(os.getpid()))",
                "record = Path(os.environ['FIXTURE_ROOT'],name+'.pid')\n"
                "pending = record.with_suffix('.pending')\n"
                "pending.write_text(str(os.getpid()))\n"
                "pending.replace(record)")
            self.script(name, body)
        # The installed ScreenSaver replaced xssproxy. Keep the session's
        # service launch/readiness/supervision path and supply its private
        # daemon stand-in at the two installed paths this fixture relocates.
        module = self.root / 'screensaver.py'
        module.write_text('''import os,sys,time
from pathlib import Path
if '--wait-ready' in sys.argv:
    expected = sys.argv[sys.argv.index('--wait-ready') + 1]
    record = Path(os.environ['FIXTURE_ROOT'], 'screensaver.pid')
    until = time.monotonic() + 3
    while not record.exists() and time.monotonic() < until: time.sleep(.01)
    raise SystemExit(0 if record.exists() and record.read_text() == expected else 1)
record = Path(os.environ['FIXTURE_ROOT'], 'screensaver.pid')
pending = record.with_suffix('.pending')
pending.write_text(str(os.getpid()))
pending.replace(record)
while True: time.sleep(.05)
''')
        notifications = self.root / 'notification_center.py'
        notifications.write_text(module.read_text().replace('screensaver.pid', 'notifications.pid'))
        self.driver.write_text(self.driver.read_text().replace(
            'notifications=/usr/local/lib/pleb/notification_center.py', 'notifications=' + str(notifications)))
        self.script('xdg-screensaver', '#!/bin/sh\nexit 0\n')
        self.driver.write_text(self.driver.read_text().replace(
            'module=/usr/local/lib/pleb/screensaver.py', 'module=' + str(module)).replace(
            'session_bin=/usr/local/lib/pleb/session-bin', 'session_bin=' + str(self.bin)))
        # Only logind is a stand-in here. Process ownership, signals, service
        # launch arguments and the session supervision loop execute unchanged.
        (self.root / 'dbus.py').write_text('''
import os
from pathlib import Path
class SystemBus:
    def get_object(self,*args): return self
def Interface(obj,*args): return obj
def _inhibitors(self,**kwargs):
    p=Path(os.environ['FIXTURE_ROOT'],'xss-lock.pid')
    return [('sleep','fixture','fixture','delay',os.getuid(),int(p.read_text()))] if p.exists() else []
SystemBus.ListInhibitors=_inhibitors
''')

    def test_openbox_runs_without_the_input_method_applications_keep(self):
        # RC5 VM: with XMODIFIERS=@im=ibus inherited from the login, Openbox
        # opened the IBus XIM server and stopped managing windows after an
        # IBus restart. Applications keep the input method.
        self.with_services()
        profile = self.root/'rc.xml'
        profile.write_text('<openbox_config/>\n')
        self.driver.write_text(self.driver.read_text().replace(
            'PLEB_OPENBOX_CONFIG=/unused', 'PLEB_OPENBOX_CONFIG='+str(profile), 1))
        record = (self.bin/'wm').read_text().replace(
            "Path(os.environ['FIXTURE_ROOT'],name+'.pid').write_text(str(os.getpid()))",
            "Path(os.environ['FIXTURE_ROOT'],name+'.env').write_text("
            "'\\n'.join(k+'='+v for k,v in os.environ.items() if 'IM_MODULE' in k or k=='XMODIFIERS'))\n"
            "Path(os.environ['FIXTURE_ROOT'],name+'.pid').write_text(str(os.getpid()))")
        self.script('openbox', record.replace("name=Path(__file__).name", "name='wm'"))
        self.script('kilix', record)
        self.script('ibus-daemon', record.replace("name=Path(__file__).name", "name='ibus'"))
        self.script('ibus', '#!/bin/sh\n[ "$1" = address ] && echo unix:path=/fixture-ibus\n')
        self.script('dbus-update-activation-environment', '#!/bin/sh\nexit 0\n')
        self.env.update(PLEB_WM='openbox', PLEB_INPUT_METHOD='ibus', XMODIFIERS='@im=ibus')
        p = self.start()
        self.child('wm'); self.child('kilix')
        wm = dict(line.split('=', 1) for line in (self.root/'wm.env').read_text().splitlines())
        engine = dict(line.split('=', 1) for line in (self.root/'kilix.env').read_text().splitlines())
        p.terminate()
        p.wait(timeout=7)
        self.assertEqual(wm.get('XMODIFIERS'), '@im=none', self.log())
        self.assertEqual(engine.get('GTK_IM_MODULE'), 'ibus', self.log())
        self.assertEqual(engine.get('XMODIFIERS'), '@im=ibus', self.log())

    def test_lock_keys_and_suspend_lock_reach_the_supervised_locker(self):
        # Review D B1: Openbox (W-l, C-A-l) and xfce4-power-manager (the seeded
        # suspend LockCommand) run pleb-lock with the environment pleb-session
        # gave them. If the session id is exported after they start, pleb-lock
        # runs i3lock itself: LockedHint is never set and capture continues
        # behind the lock. Each must hand the lock to logind's session instead.
        self.with_services()
        profile = self.root/'rc.xml'
        profile.write_text('<openbox_config/>\n')
        self.driver.write_text(self.driver.read_text().replace(
            'PLEB_OPENBOX_CONFIG=/unused', 'PLEB_OPENBOX_CONFIG='+str(profile), 1))
        record = (self.bin/'wm').read_text().replace(
            "Path(os.environ['FIXTURE_ROOT'],name+'.pid').write_text(str(os.getpid()))",
            "import json\n"
            "with open(Path(os.environ['FIXTURE_ROOT'],'order.log'),'a') as log: log.write('start '+name+'\\n')\n"
            "Path(os.environ['FIXTURE_ROOT'],name+'.env').write_text(json.dumps(dict(os.environ)))\n"
            "Path(os.environ['FIXTURE_ROOT'],name+'.pid').write_text(str(os.getpid()))")
        self.script('openbox', record.replace("name=Path(__file__).name", "name='wm'"))
        self.script('xfce4-power-manager', record)
        self.script('dbus-update-activation-environment',
                    '#!/bin/sh\necho "publish $*" >>"$FIXTURE_ROOT/order.log"\n')
        self.env.update(PLEB_WM='openbox', XDG_SESSION_ID='7')
        p = self.start()
        self.child('wm'); self.child('xfce4-power-manager'); self.child('kilix')
        p.terminate()
        p.wait(timeout=7)
        order = (self.root/'order.log').read_text().splitlines()
        published = [i for i, line in enumerate(order)
                     if line.startswith('publish ') and 'PLEB_DESKTOP_SESSION_ID' in line.split()]
        self.assertTrue(published, (order, self.log()))
        self.assertLess(published[0], order.index('start wm'), order)
        stubs = self.root/'lock-stubs'
        stubs.mkdir()
        for name in ('loginctl', 'i3lock'):
            stub = stubs/name
            stub.write_text('#!/usr/bin/python3\nimport json,os,sys\nfrom pathlib import Path\n'
                            "Path(os.environ['LOCK_RECORD']).write_text(json.dumps([Path(sys.argv[0]).name]+sys.argv[1:]))\n")
            stub.chmod(0o700)
        for launcher in ('wm', 'xfce4-power-manager'):
            with self.subTest(launcher=launcher):
                env = json.loads((self.root/(launcher+'.env')).read_text())
                env.update(PATH=str(stubs)+':'+env['PATH'],
                           LOCK_RECORD=str(self.root/(launcher+'.lock')))
                result = subprocess.run([ROOT/'bin/pleb-lock'], env=env,
                                        capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(json.loads((self.root/(launcher+'.lock')).read_text()),
                                 ['loginctl', 'lock-session', '--', '7'])

    def test_owned_desktop_services_are_reaped_with_the_session(self):
        self.with_services()
        p = self.start()
        children = [self.child(name) for name in ('wm', 'xss-lock', 'screensaver', 'notifications', 'lxpolkit',
                    'xfce4-power-manager', 'blueman-applet', 'udiskie', 'kilix')]
        p.terminate()
        self.assertEqual(p.wait(timeout=7), 143, self.log())
        self.assert_stopped(*children)

    def test_default_login_recovers_killed_frontend_without_replacing_services(self):
        self.with_services()
        p = self.start()
        names = ('wm', 'xss-lock', 'screensaver', 'notifications', 'lxpolkit',
                 'xfce4-power-manager', 'blueman-applet', 'udiskie')
        children = [self.child(name) for name in names]
        original = self.child('kilix')
        fd = next(fd for pid, fd in self.handles if pid == original)
        signal.pidfd_send_signal(fd, signal.SIGKILL)
        replacement = self.child('kilix', previous=original)
        self.assertNotEqual(original, replacement)
        self.assertIsNone(p.poll(), self.log())
        for name, pid in zip(names, children):
            self.assertEqual(int((self.root/(name+'.pid')).read_text()), pid)
            self.assertTrue(Path('/proc', str(pid)).exists(), self.log())
        p.terminate()
        self.assertEqual(p.wait(timeout=7), 143, self.log())
        self.assert_stopped(*children, original, replacement)

    def test_default_login_clean_frontend_exit_ends_session(self):
        self.with_services()
        self.engine_exits(0)
        p = self.start()
        children = [self.child(name) for name in ('wm', 'xss-lock', 'screensaver', 'notifications',
                    'lxpolkit', 'xfce4-power-manager', 'blueman-applet', 'udiskie')]
        self.assertEqual(p.wait(timeout=7), 0, self.log())
        self.assertEqual(len(self.engine_runs()), 1)
        self.assert_stopped(*children)

    def test_recovery_off_ends_failed_frontend_and_cleans_up_services(self):
        self.with_services()
        self.env['PLEB_RECOVER_CRASHES'] = 'off'
        self.engine_exits(17)
        p = self.start()
        children = [self.child(name) for name in ('wm', 'xss-lock', 'screensaver', 'notifications',
                    'lxpolkit', 'xfce4-power-manager', 'blueman-applet', 'udiskie')]
        self.assertEqual(p.wait(timeout=7), 17, self.log())
        self.assertEqual(len(self.engine_runs()), 1)
        self.assert_stopped(*children)

    def test_auto_recovery_keeps_nested_session_exit_behavior(self):
        self.env['FIXTURE_MODE'] = 'ready'
        self.engine_exits(17)
        p = self.start()
        wm = self.child('wm')
        self.assertEqual(p.wait(timeout=7), 17, self.log())
        self.assertEqual(len(self.engine_runs()), 1)
        self.assert_stopped(wm)

    def test_auto_recovery_keeps_adopted_window_manager_exit_behavior(self):
        self.with_services()
        self.env['FIXTURE_MODE'] = 'adopted'
        self.engine_exits(17)
        p = self.start()
        self.assertEqual(p.wait(timeout=7), 17, self.log())
        self.assertEqual(len(self.engine_runs()), 1)
        self.assertFalse((self.root/'wm.pid').exists())

    def test_explicit_recovery_retries_failure_then_ends_on_clean_exit(self):
        self.env.update(PLEB_WM='none', PLEB_RECOVER_CRASHES='on')
        self.env.update(KITTY_PTY_BROKER_STARTUP_TOKEN='f'*32,
                        KITTY_PTY_BROKER_RECOVER_STARTUP='1')
        self.engine_exits(17, 17, 0)
        p = self.start()
        self.assertEqual(p.wait(timeout=12), 0, self.log())
        runs = self.engine_runs()
        self.assertEqual([run['status'] for run in runs], [17, 17, 0])
        token = runs[0]['startup_token']
        self.assertRegex(token, r'^[0-9a-f]{32}$')
        self.assertNotEqual(token, self.env['KITTY_PTY_BROKER_STARTUP_TOKEN'])
        self.assertEqual([run['startup_token'] for run in runs], [token]*3)
        self.assertEqual([run['recover_startup'] for run in runs], ['0', '1', '1'])

    def test_kiosk_still_restarts_clean_frontend_exit(self):
        self.env.update(PLEB_WM='none', PLEB_RESPAWN='1')
        self.engine_exits(0, None)
        p = self.start()
        until = time.monotonic()+8
        while not (self.root/'engine-runs.json').exists() or len(self.engine_runs()) < 2:
            if time.monotonic() >= until or p.poll() is not None:
                self.fail('kiosk did not restart clean exit: '+self.log())
            time.sleep(.02)
        replacement = self.child('kilix', previous=self.engine_runs()[0]['pid'])
        runs = self.engine_runs()
        self.assertEqual([run['recover_startup'] for run in runs], ['0', '0'])
        self.assertEqual(runs[0]['startup_token'], runs[1]['startup_token'])
        p.terminate()
        self.assertEqual(p.wait(timeout=7), 143, self.log())
        self.assertEqual(len(self.engine_runs()), 2)
        self.assert_stopped(replacement)

    def desktop_login(self, panes, *statuses, answers=True):
        """A login that starts a desktop, with `panes` left by earlier ones.

        Each pane is (arguments of a real `kilix` process, or None for another
        program, attached, settings of its own). Returns their processes by position.
        """
        source = (ROOT/'bin/pleb-session').read_text()
        block = source.split('    DESKTOP_ARGS=(env KILIX_IN_OVERLAY=1', 1)[1].split('--session-start)', 1)[0]
        for name in re.findall(r'\$\{?([A-Z][A-Z0-9_]*)', block):
            self.env.setdefault(name, '')
        self.env.update(PLEB_WM='none', PLEB_DESKTOP='1', KILIX_DESKTOP_PROVIDER='external')
        self.engine_exits(*statuses)
        engine = (self.bin/'kilix').read_text().split('\n', 1)[1]
        self.script('kilix', """#!/usr/bin/python3
import json,os,signal,sys,time
from pathlib import Path
root=Path(os.environ['FIXTURE_ROOT'])
if sys.argv[1:2] == ['desktop']:
    while True: time.sleep(.05)
if sys.argv[1:2] == ['pty']:
    with (root/'pty-calls').open('a') as stream: print(*sys.argv[2:], file=stream)
    if not """ + repr(answers) + """: sys.exit('no answer')
    rows=json.loads((root/'panes.json').read_text())
    if sys.argv[2] == 'list': print(json.dumps({'sessions': rows}))
    else:
        os.kill(next(row['child_pid'] for row in rows if row['id'] == sys.argv[3]), signal.SIGKILL)
        print(json.dumps({'result': 'verified_absent'}))
    sys.exit()
""" + engine)
        rows = []
        for number, (arguments, attached, *settings) in enumerate(panes):
            command = (['/usr/bin/python3', '-c', 'import time;time.sleep(60)'] if arguments is None
                       else arguments if arguments[0] == 'python3' else [str(self.bin/'kilix'), *arguments])
            pane = subprocess.Popen(command, cwd=self.bin, env={**self.env, **dict(*settings)})
            self.controls.append(pane)
            self.handles.append((pane.pid, os.pidfd_open(pane.pid)))
            rows.append({'id': f'pane{number}', 'child_pid': pane.pid, 'attached': attached,
                         'started_millis': 1000 + number})
        (self.root/'panes.json').write_text(json.dumps(rows))
        # A pane's command line is its own only after it has executed.
        for pane in self.controls:
            until = time.monotonic() + 5
            while b'python3' not in Path(f'/proc/{pane.pid}/cmdline').read_bytes().split(b'\0')[0]:
                self.assertLess(time.monotonic(), until)
                time.sleep(.01)
        return self.controls

    def pty_calls(self):
        path = self.root/'pty-calls'
        return path.read_text().splitlines() if path.exists() else []

    def test_a_new_login_desktop_ends_the_ones_left_over_and_no_other_pane(self):
        login, restarted = ('desktop', '--session-start'), ('desktop',)
        panes = self.desktop_login([(login, False), (restarted, False), (login, True),
                                    (('desktop', 'tui'), False), (None, False)], 0)
        p = self.start()
        self.assertEqual(p.wait(timeout=20), 0, self.log())
        self.assertEqual(self.pty_calls(), [
            'list --json',
            'kill pane0 --expect-started 1000 --yes --no-caller-check --json',
            'kill pane1 --expect-started 1001 --yes --no-caller-check --json'])
        self.assertEqual([pane.poll() for pane in panes], [-9, -9, None, None, None])
        self.assertEqual(len(self.engine_runs()), 1)
        self.assertEqual(self.log().count('desktop left by an earlier login: verified_absent'), 2)

    def test_a_new_login_keeps_desktops_that_no_login_started(self):
        """`kilix desktop cap` names its desktop only in the new tab's environment."""
        own = [(('desktop',), False, {'KILIX_DESKTOP_PROVIDER': 'cap'}),
               (('desktop',), False, {'KILIX_DESKTOP_PROVIDER': 'tui'}),
               (('desktop',), False, {'KILIX_DESKTOP_PROVIDER': 'external', 'KILIX_DESKTOP_FLAVOR': 'xp'}),
               (('python3', 'kilix', 'desktop'), False)]  # the shape of `ssh kilix desktop`
        old_login = (('desktop', '--session-start'), False, {'KILIX_DESKTOP_PROVIDER': 'cap'})
        panes = self.desktop_login([*own, old_login], 0)
        p = self.start()
        self.assertEqual(p.wait(timeout=20), 0, self.log())
        self.assertEqual([pane.poll() for pane in panes], [None, None, None, None, -9])

    def test_crash_recovery_keeps_the_desktop_it_is_about_to_reattach(self):
        self.env['PLEB_RECOVER_CRASHES'] = 'on'
        self.desktop_login([(('desktop', '--session-start'), True)], 17, 0)
        p = self.start()
        self.assertEqual(p.wait(timeout=20), 0, self.log())
        self.assertEqual([run['recover_startup'] for run in self.engine_runs()], ['0', '1'])
        self.assertEqual(self.pty_calls(), ['list --json'])

    def test_a_kiosk_restart_ends_the_desktop_of_the_closed_window(self):
        self.env['PLEB_RESPAWN'] = '1'
        self.desktop_login([(('desktop', '--session-start'), True)], 0, None)
        p = self.start()
        self.child('kilix')
        rows = json.loads((self.root/'panes.json').read_text())
        rows[0]['attached'] = False             # closing the window detached it
        (self.root/'panes.json').write_text(json.dumps(rows))
        until = time.monotonic() + 12
        while len(self.engine_runs()) < 2:
            self.assertLess(time.monotonic(), until, self.log())
            time.sleep(.02)
        self.child('kilix', previous=self.engine_runs()[0]['pid'])
        self.assertEqual([call.split()[0] for call in self.pty_calls()], ['list', 'list', 'kill'])
        p.terminate()
        self.assertEqual(p.wait(timeout=7), 143, self.log())

    def test_an_unanswered_question_about_old_panes_never_stops_a_login(self):
        panes = self.desktop_login([(('desktop', '--session-start'), False)], 0, answers=False)
        p = self.start()
        self.assertEqual(p.wait(timeout=20), 0, self.log())
        self.assertEqual(len(self.engine_runs()), 1)
        self.assertIsNone(panes[0].poll())

    def test_a_login_without_a_desktop_leaves_every_pane_alone(self):
        panes = self.desktop_login([(('desktop', '--session-start'), False)], 0)
        self.env['PLEB_DESKTOP'] = '0'
        p = self.start()
        self.assertEqual(p.wait(timeout=20), 0, self.log())
        self.assertEqual(self.pty_calls(), [])
        self.assertIsNone(panes[0].poll())

    def test_locker_death_during_retry_prevents_replacement_frontend(self):
        self.with_services()
        self.engine_exits(17, None)
        p = self.start()
        children = [self.child(name) for name in ('wm', 'xss-lock', 'screensaver', 'notifications',
                    'lxpolkit', 'xfce4-power-manager', 'blueman-applet', 'udiskie')]
        until = time.monotonic()+5
        while 'respawning in' not in self.log():
            if time.monotonic() >= until or p.poll() is not None:
                self.fail('frontend did not enter retry delay: '+self.log())
            time.sleep(.02)
        fd = next(fd for pid, fd in self.handles if pid == children[1])
        signal.pidfd_send_signal(fd, signal.SIGKILL)
        self.assertEqual(p.wait(timeout=7), 78, self.log())
        self.assertEqual(len(self.engine_runs()), 1)
        self.assert_stopped(*children)

    def test_locker_failure_ends_the_desktop_and_reaps_owned_children(self):
        self.with_services()
        p = self.start()
        children = [self.child(name) for name in ('wm', 'xss-lock', 'screensaver', 'notifications', 'lxpolkit',
                    'xfce4-power-manager', 'blueman-applet', 'udiskie', 'kilix')]
        fd = next(fd for pid, fd in self.handles if pid == children[1])
        signal.pidfd_send_signal(fd, signal.SIGKILL)
        self.assertEqual(p.wait(timeout=7), 78, self.log())
        self.assert_stopped(*children)

    def test_gui_route_is_exported_and_old_session_route_removed(self):
        source = self.root / 'source'
        (source / 'config').mkdir(parents=True)
        (source / 'kilix').symlink_to(self.bin / 'kilix')
        (source / 'config/gui_route.py').write_text(
            'import pathlib,sys\n'
            'assert sys.argv[1] == "prepare"\n'
            'p=pathlib.Path(sys.argv[2])/"route"\n'
            'p.mkdir(parents=True)\n'
            '(p/"evince").write_text("#!/bin/sh\\nexit 0\\n")\n'
            '(p/"evince").chmod(0o700)\n'
            'print(p)\n')
        old = self.root / 'old-route'
        old.mkdir()
        self.env.update(PLEB_WM='none', PLEB_SERVICES='off',
                        KILIX_DIR=str(source), PLEB_SESSION_HOME=str(self.root/'session'),
                        KILIX_GUI_ROUTE_BIN=str(old), PATH=str(old)+':'+self.env['PATH'])
        self.script('kilix', '#!/usr/bin/python3\nimport os,json\n'
                    'from pathlib import Path\n'
                    'Path(os.environ["FIXTURE_ROOT"], "route-env.json").write_text('
                    'json.dumps(dict(os.environ)))\n')
        p = self.start()
        self.assertEqual(p.wait(timeout=7), 0, self.log())
        env = json.loads((self.root/'route-env.json').read_text())
        route = self.root/'session/route'
        self.assertEqual(env['KILIX_GUI_ROUTE_BIN'], str(route))
        self.assertEqual(env['KILIX_PDF_VIEWER_EVINCE'], str(route/'evince'))
        self.assertEqual(env['PATH'].split(':')[0], str(route))
        self.assertNotIn(str(old), env['PATH'].split(':'))
        # Persistent broker shells keep this PATH after frontend shutdown.
        self.assertTrue(route.is_dir())

    def test_a_login_does_not_depend_on_the_gui_route(self):
        source = self.root / 'source'
        (source / 'config').mkdir(parents=True)
        (source / 'config/gui_route.py').write_text('raise SystemExit("No space left on device")\n')
        self.env.update(PLEB_WM='none', PLEB_SERVICES='off', KILIX_DIR=str(source), PLEB_SESSION_HOME=str(self.root/'session'))
        self.script('kilix', '#!/bin/sh\nprintf "%s" "${KILIX_GUI_ROUTE_BIN-none}" >"$FIXTURE_ROOT/route"\n')
        self.assertEqual(self.start().wait(timeout=7), 0, self.log())
        self.assertEqual((self.root/'route').read_text(), 'none')
        self.assertIn('No space left on device', self.log())
        self.assertIn('application routing is unavailable', self.log())

    def test_missing_locker_prevents_the_engine_from_starting(self):
        self.with_services()
        (self.bin / 'i3lock').unlink()
        # Constrain resolution so an installed host locker is never selected.
        self.driver.write_text(self.driver.read_text().replace(
            'command -v i3lock >/dev/null', 'command -v fixture-missing-locker >/dev/null'))
        p = self.start()
        # The locker starts before the window manager, so neither starts.
        self.assertEqual(p.wait(timeout=7), 78, self.log())
        self.assertFalse((self.root/'wm.pid').exists())
        self.assertFalse((self.root/'kilix.pid').exists())


if __name__ == '__main__':
    unittest.main()
