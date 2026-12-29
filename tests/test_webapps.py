"""Web apps of Chromium browsers: their windows belong to the browser, but must land on the app's own icon,
and clicking it must bring the window back, not open another one."""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = tempfile.mkdtemp(prefix='wavedock-test-apps-')
os.environ['XDG_DATA_HOME'] = DATA
os.makedirs(os.path.join(DATA, 'applications'))
A, B, C, D = ('gogeeodleiagplnkbijfmakgejkppddk', 'nfeieaodcdghhkecggloemdhciekbppd',
              'aghbiahbpaijignceidepookljebhfak', 'hmjkmjkepdijhoojdojkdfohbdgmmhki')


def launcher(name, command, wmclass=''):
    with open(os.path.join(DATA, 'applications', name + '.desktop'), 'w') as f:
        f.write(f'[Desktop Entry]\nType=Application\nName={name}\nExec={command}\nStartupWMClass={wmclass}\nIcon=web\n')


def window(name):
    return f'{sys.executable} {HERE}/testwins.py {name} 1 "" --class Google-chrome'


launcher('google-chrome', '/usr/bin/google-chrome-stable %U', 'google-chrome')
launcher(f'chrome-{A}-Default', f'{window(f"chrome-{A}-Default")} --app-id={A}', f'crx_{A}')       # made by an old Chrome
launcher(f'chrome-{A}-Profile_1', f'google-chrome "--profile-directory=Profile 1" --app-id={A}', f'crx_{A}')
launcher(f'chrome-{B}-Default', f'google-chrome --profile-directory=Default --app-id={B}', f'chrome-{B}-Default')
launcher(f'brave-{A}-Default', f'sh -c "brave-browser --profile-directory=Default --app-id={A}"', f'crx_{A}')
launcher(f'chrome-{D}-Profile_2', f'google-chrome --profile-directory="Profile 2" --app-id={D}', f'chrome-{D}-Profile_2')
launcher('WebApp-Keep1', 'google-chrome --app="https://keep.google.com/" --class=WebApp-Keep1', 'WebApp-Keep1')
launcher('WebApp-Drive2', 'sh -c \'google-chrome --app="https://drive.google.com/drive/my-drive?hl=vi" --class=WebApp-Drive2\'',
         'WebApp-Drive2')
launcher('WebApp-Keep3', 'sh -c \'brave-browser --app="https://keep.google.com" --class=WebApp-Keep3\'', 'WebApp-Keep3')

from harness import DockTest, wd  # noqa: E402

KEY = f'chrome-{A}-Default.desktop'
t = DockTest('webapps', pinned=[KEY], hide_mode='never')


class Win:
    def __init__(self, name, group):
        self.names = name, group

    def get_class_instance_name(self):
        return self.names[0]

    def get_class_group_name(self):
        return self.names[1]

    def get_pid(self):
        return 0


def names(d):
    for name, group, want in (
            (f'chrome-{A}-Default', 'Google-chrome', f'chrome-{A}-Default'),        # new window name, old launcher
            (f'chrome-{A}-Profile_1', 'Google-chrome', f'chrome-{A}-Profile_1'),
            (f'brave-{A}-Default', 'Brave-browser', f'brave-{A}-Default'),
            (f'chrome-{B}-Default', 'Google-chrome', f'chrome-{B}-Default'),
            (f'crx_{B}', 'Google-chrome', f'chrome-{B}-Default'),                   # old window name, new launcher
            (f'crx_{D}', 'Google-chrome', f'chrome-{D}-Profile_2'),
            (f'chrome-{C}-Default', 'Google-chrome', 'google-chrome'),              # no launcher: the browser's
            (f'other-{B}-Default', 'Other-browser', None),                          # only Chrome has a launcher
            (f'chrome-{B}-Profile_9', 'Google-chrome', 'google-chrome'),            # another profile's app
            ('keep.google.com', 'Google-chrome', 'WebApp-Keep1'),
            ('keep.google.com', 'Brave-browser', 'WebApp-Keep3'),
            ('keep.google.com', 'WebApp-Keep3', 'WebApp-Keep3'),
            ('drive.google.com__drive_my-drive', 'WebApp-Keep1', 'WebApp-Drive2'),  # the class is the first app's
            ('google-chrome', 'Google-chrome', 'google-chrome'),
            ('google-chrome (/home/x/data)', 'Google-chrome', 'google-chrome')):
        got = d.apps.match_window(Win(name, group))
        got = got and got.get_id()
        t.check(f'{name}, {group}', got == (want and want + '.desktop'), got)


def item(d):
    return next(i for i in d.items if i.key == KEY)


def click(d):
    d.press_active_xid = None
    d.activate_item(item(d), 0)


def opened(d):
    n = [w.get_class_instance_name() for w in d.screen.get_windows()].count(f'chrome-{A}-Default')
    t.check('three clicks, one window', n == 1, n)
    t.check('the window is on the web app’s icon', len(item(d).windows) == 1, len(item(d).windows))


def close(d):
    for w in item(d).windows:
        w.close(0)


t.step(50, names)
t.step(3000, click)
t.step(2000, lambda d: t.spawn_windows('other', 1))
t.step(2000, click)
t.step(2000, click)
t.step(50, opened)
t.step(500, close)
t.run()
