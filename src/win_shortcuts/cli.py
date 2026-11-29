import sys

from . import __version__

USAGE = "foydalanish: win-shortcuts [run|apply|restore|status|pins|snap up/down/left/right|debug|terminal [ctrl-c]|check-update|version]"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    cmd = argv[0] if argv else "run"
    if cmd == "run":
        from .gui import run
        return run()
    if cmd == "apply":
        from . import shortcuts
        print("\n".join(shortcuts.apply()))
    elif cmd == "restore":
        from . import shortcuts
        print("\n".join(shortcuts.restore()))
    elif cmd == "check-update":
        from . import updater
        res = updater.check_update()
        print(f"yangi versiya: v{res['version']}" if res else f"v{__version__} — eng yangisi")
    elif cmd == "xcape-start":
        from . import xfce
        if xfce.MARKER.exists():
            xfce.start_xcape()
    elif cmd == "status":
        from . import shortcuts
        print("\n".join(shortcuts.status()))
    elif cmd == "show-desktop":
        from . import windows
        windows.show_desktop()
    elif cmd == "app":
        from . import windows
        if len(argv) != 2 or not argv[1].isdigit():
            print(USAGE, file=sys.stderr)
            return 2
        return windows.app(int(argv[1]))
    elif cmd == "snap":
        from . import windows
        return windows.snap(argv[1] if len(argv) > 1 else "")
    elif cmd == "debug":
        from . import windows
        print(windows.read_log() or "log bo'sh")
    elif cmd == "pins":
        from . import windows
        print("Win+raqam elementlari (taskbar tartibi):")
        print("\n".join(windows.slot_report()) or "yo'q")
        print("\nmahkamlangan dasturlar va ularning kalitlari:")
        print("\n".join(f"  {i}: {a['name']} kalitlar={a['keys']}" for i, a in enumerate(windows.pins(), 1)) or "  yo'q")
        print("\n(raqamlar panelingizdagi launcherlar tartibiga mos bo'lishi kerak; mos kelmasa shu natijani yuboring)")
    elif cmd == "minimize":
        from . import xfce
        xfce.minimize()
    elif cmd == "terminal":
        from . import terminal
        mode = argv[1] if len(argv) > 1 else "default"
        if mode not in ("default", "ctrl-c"):
            print(USAGE, file=sys.stderr)
            return 2
        print("\n".join(terminal.apply(copy_ctrl_c=(mode == "ctrl-c"))))
    elif cmd == "root-install":
        from .rootinstall import main as root_main
        return root_main(argv[1:])
    elif cmd == "version":
        print(__version__)
    else:
        print(USAGE, file=sys.stderr)
        return 2
    return 0
