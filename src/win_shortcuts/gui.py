"""Tray ilovasi: shortcutlarni qo'llash, yangilanish haqida xabar berish."""
import fcntl
import json
import subprocess
import threading

import gi

gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

from . import __version__, shortcuts, updater  # noqa: E402

CHECK_EVERY = 6 * 3600
STATE = shortcuts.CONF_DIR / "state.json"


def load_state():
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {}


def save_state(d):
    shortcuts.CONF_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    STATE.write_text(json.dumps(d))


def ask(text, sec=None):
    d = Gtk.MessageDialog(message_type=Gtk.MessageType.QUESTION, text=text)
    if sec:
        d.format_secondary_text(sec)
    d.add_button("Yo'q", Gtk.ResponseType.NO)
    d.add_button("Ha", Gtk.ResponseType.YES)
    d.set_default_response(Gtk.ResponseType.YES)
    r = d.run()
    d.destroy()
    return r == Gtk.ResponseType.YES


def info(text, sec=None):
    d = Gtk.MessageDialog(message_type=Gtk.MessageType.INFO, buttons=Gtk.ButtonsType.OK, text=text)
    if sec:
        d.format_secondary_text(sec)
    d.run()
    d.destroy()


def single_instance():
    shortcuts.CONF_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    f = open(shortcuts.CONF_DIR / "lock", "w")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return None
    return f


class Tray:
    def __init__(self, lock):
        self.lock, self.notified, self.busy = lock, None, False
        self.icon = Gtk.StatusIcon.new_from_icon_name("input-keyboard")
        self.icon.set_tooltip_text(f"Win Shortcuts v{__version__}")
        self.menu = Gtk.Menu()
        items = [
            ("Windows shortcutlarini qo'llash", self.on_apply),
            ("Asl holatga qaytarish", self.on_restore),
            ("Holatni ko'rsatish", self.on_status),
            ("Yangilanishni tekshirish", lambda *_: self.check(True)),
            ("Chiqish", lambda *_: Gtk.main_quit()),
        ]
        for label, cb in items:
            it = Gtk.MenuItem(label=label)
            it.connect("activate", cb)
            self.menu.append(it)
        self.menu.show_all()
        self.icon.connect("popup-menu", self.popup)
        self.icon.connect("activate", lambda i: self.popup(i, 1, Gtk.get_current_event_time()))
        GLib.timeout_add_seconds(5, self.startup)
        GLib.timeout_add_seconds(CHECK_EVERY, self.periodic)

    def popup(self, icon, button, time):
        self.menu.popup(None, None, Gtk.StatusIcon.position_menu, icon, button, time)

    def startup(self):
        st = load_state()
        if "applied" not in st:
            if ask("Windows shortcutlarini qo'llaymi?", "Asl sozlamalar zaxiraga olinadi, istalgan payt qaytarish mumkin."):
                self.on_apply()
        elif st.get("applied") and st.get("version") != __version__:
            self.on_apply(silent=True)  # yangi versiya — yangi shortcutlar
        self.check(False)
        return False

    def periodic(self):
        self.check(False)
        return True

    def on_apply(self, *_, silent=False):
        try:
            rep = shortcuts.apply()
            save_state({"applied": True, "version": __version__})
            if not silent:
                info("Shortcutlar qo'llandi", "\n".join(rep))
        except Exception as e:  # noqa: BLE001
            info("Xatolik", str(e))

    def on_restore(self, *_):
        if not ask("Asl shortcutlarni qaytaraymi?"):
            return
        try:
            rep = shortcuts.restore()
            save_state({"applied": False, "version": __version__})
            info("Tayyor", "\n".join(rep))
        except Exception as e:  # noqa: BLE001
            info("Xatolik", str(e))

    def on_status(self, *_):
        info("Holat", "\n".join(shortcuts.status()))

    def check(self, manual):
        def work():
            res, err = None, None
            try:
                res = updater.check_update()
            except Exception as e:  # noqa: BLE001
                err = str(e)
            GLib.idle_add(self.on_check, res, err, manual)
        threading.Thread(target=work, daemon=True).start()

    def on_check(self, res, err, manual):
        if err:
            if manual:
                info("Tekshirib bo'lmadi", err)
        elif res is None:
            if manual:
                info("Yangilanish yo'q", f"v{__version__} — eng so'nggi versiya.")
        elif manual or res["version"] != self.notified:
            self.notified = res["version"]
            if ask(f"Yangilanish mavjud: v{res['version']}",
                   f"Hozirgi versiya: v{__version__}. Yangilaymizmi? (parol so'raladi)"):
                self.install(res)
        return False

    def install(self, res):
        if self.busy:
            return
        self.busy = True
        self.icon.set_tooltip_text("Yangilanmoqda...")

        def work():
            err = None
            try:
                updater.install(res)
            except Exception as e:  # noqa: BLE001
                err = str(e)
            GLib.idle_add(self.on_installed, err)
        threading.Thread(target=work, daemon=True).start()

    def on_installed(self, err):
        self.busy = False
        self.icon.set_tooltip_text(f"Win Shortcuts v{__version__}")
        if err:
            info("Yangilash muvaffaqiyatsiz", err)
        elif ask("Yangilandi", "Yangi versiyani ishga tushirish uchun qayta ishga tushiraymi?"):
            self.lock.close()
            subprocess.Popen(["sh", "-c", "sleep 1; exec win-shortcuts"], start_new_session=True)
            Gtk.main_quit()
        return False


def run():
    lock = single_instance()
    if lock is None:
        return 0
    Tray(lock)
    Gtk.main()
    return 0
