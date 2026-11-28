"""root-install yordamchisi: soxta apt-get/dpkg-deb bilan (root shart emas)."""
import hashlib
import os
import stat
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))


def script(path, body):
    open(path, "w").write("#!/bin/sh\n" + body)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)


def main():
    tmp = tempfile.mkdtemp()
    log = os.path.join(tmp, "apt.log")
    script(os.path.join(tmp, "dpkg-deb"), 'printf "Package: win-shortcuts\\nVersion: 9.9.9\\n"\n')
    script(os.path.join(tmp, "apt-get"),
           f'echo "$@" >> {log}\n'
           f'f=$(eval echo \\${{$#}}); stat -c "%a" "$f" >> {log}; stat -c "%a" "$(dirname $f)" >> {log}\n'
           'if [ -n "$APT_FAIL" ]; then echo "E: Could not get lock /var/lib/dpkg/lock-frontend" >&2; exit 100; fi\n')
    os.environ["PATH"] = tmp + os.pathsep + os.environ["PATH"]

    from win_shortcuts import rootinstall

    deb = os.path.join(tmp, "x.deb")
    data = b"fake deb content"
    open(deb, "wb").write(data)
    sha = hashlib.sha256(data).hexdigest()

    assert rootinstall.main([deb, sha, "9.9.9"], require_root=False) == 0
    out = open(log).read().split()
    assert out[-2:] == ["644", "755"], out  # _apt o'qiy oladigan, root-egalikdagi nusxa
    assert "DPkg::Lock::Timeout=120" in open(log).read()

    assert rootinstall.main([deb, "0" * 64, "9.9.9"], require_root=False) == 2, "xato hash o'tib ketdi"
    assert rootinstall.main([deb, sha, "9.9.8"], require_root=False) == 2, "xato versiya o'tib ketdi"
    assert rootinstall.main([deb, "xyz", "9.9.9"], require_root=False) == 2
    link = os.path.join(tmp, "link.deb")
    os.symlink(deb, link)
    assert rootinstall.main([link, sha, "9.9.9"], require_root=False) == 2, "symlink o'tib ketdi"
    assert rootinstall.main([deb, sha, "9.9.9"]) == 2 or os.geteuid() == 0, "root tekshiruvi ishlamadi"

    os.environ["APT_FAIL"] = "1"
    assert rootinstall.main([deb, sha, "9.9.9"], require_root=False) == 100
    print("rootinstall testlari o'tdi")


if __name__ == "__main__":
    main()
