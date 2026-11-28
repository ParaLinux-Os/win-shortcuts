"""pkexec bilan root sifatida ishlaydi: faylni root-egalikdagi papkaga nusxalab, qayta tekshirib, o'rnatadi.

Nusxa root'ga tegishli bo'lgani uchun tekshiruvdan keyin uni oddiy foydalanuvchi almashtira olmaydi,
apt'ning _apt foydalanuvchisi ham uni o'qiy oladi.
"""
import hashlib
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile

MAX_DEB = 50 * 1024 * 1024


def _err(msg):
    print(msg, file=sys.stderr)
    return 2


def main(args, require_root=True):
    if require_root and os.geteuid() != 0:
        return _err("bu buyruq faqat pkexec orqali ishlaydi")
    if len(args) != 3:
        return _err("foydalanish: root-install <fayl> <sha256> <versiya>")
    src, sha, ver = args
    if not re.fullmatch(r"[0-9a-f]{64}", sha) or not re.fullmatch(r"\d+\.\d+\.\d+", ver):
        return _err("noto'g'ri argument")
    try:
        fd = os.open(src, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError as e:
        return _err(f"fayl ochilmadi: {e}")
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size > MAX_DEB:
            return _err("fayl oddiy fayl emas yoki juda katta")
        uid = os.environ.get("PKEXEC_UID")
        if require_root and (uid is None or st.st_uid != int(uid)):
            return _err("fayl egasi mos emas")
        tmp = tempfile.mkdtemp(prefix="winsc-root-")
        try:
            os.chmod(tmp, 0o755)
            dest = os.path.join(tmp, f"win-shortcuts_{ver}_all.deb")
            h = hashlib.sha256()
            total = 0
            with open(dest, "wb") as out:
                while True:
                    chunk = f.read(65536)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_DEB:
                        return _err("fayl juda katta")
                    h.update(chunk)
                    out.write(chunk)
            os.chmod(dest, 0o644)
            if h.hexdigest() != sha:
                return _err("SHA256 mos kelmadi")
            meta = subprocess.run(["dpkg-deb", "--field", dest, "Package", "Version"],
                                  capture_output=True, text=True, timeout=30)
            fields = dict(line.split(": ", 1) for line in meta.stdout.splitlines() if ": " in line)
            if fields.get("Package") != "win-shortcuts" or fields.get("Version") != ver:
                return _err("paket nomi/versiyasi mos emas")
            env = dict(os.environ, DEBIAN_FRONTEND="noninteractive")
            r = subprocess.run(["apt-get", "install", "-y", "-o", "DPkg::Lock::Timeout=120", dest],
                               capture_output=True, text=True, env=env, timeout=900)
            lines = (r.stdout + "\n" + r.stderr).strip().splitlines()
            print("\n".join(lines[-12:]), file=sys.stderr)
            return r.returncode
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
