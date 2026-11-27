import sys

from . import __version__

USAGE = "foydalanish: win-shortcuts [run|apply|restore|check-update|version]"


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
    elif cmd == "version":
        print(__version__)
    else:
        print(USAGE, file=sys.stderr)
        return 2
    return 0
