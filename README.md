# win-shortcuts

Linux Mint (Xfce va Cinnamon, X11) uchun Windows klaviatura shortcutlari. Tray'da ishlaydi, GitHub Releases orqali yangilanadi.

## O'rnatish
[Releases](https://github.com/TheUzbekDev/win-shortcuts/releases) dan `.deb` ni yuklab:

    sudo apt install ./win-shortcuts_X.Y.Z_all.deb

Birinchi ishga tushganda shortcutlarni qo'llashni so'raydi. Asl sozlamalar zaxiraga olinadi.

## Buyruqlar
    win-shortcuts apply | restore | check-update | version

## Qo'llanadigan shortcutlar
Win+E, Win+D, Win+L, Win+R, Win+I, Win+P, Win+Pause, Win+V (copyq kerak), Win+. (emoji dasturi kerak),
Win+Shift+S (maydonni clipboard'ga), Print, Alt+Print, Win+Up/Down/Left/Right, Win+Shift+Left/Right (monitor),
Win+Ctrl+Left/Right (ish stollari), Win+Tab (Mint'da mos kalit bo'lsa), Ctrl+Shift+Esc, Alt+F4.
Mint versiyasida mos kalit yoki dastur bo'lmasa, o'tkazib yuboriladi va hisobotda ko'rsatiladi.
Windows tugmalari bilan to'qnashadigan eski Mint bog'lamlari olib tashlanadi (restore qaytaradi).

## Xfce
`xfconf-query` orqali o'rnatiladi. Win tugmasi yakka o'zi bosilib **qo'yib yuborilganda** Whisker menyusini ochadi
(`xcape`: yakka Win -> Ctrl+Esc), shuning uchun Win+E, Win+D... kombinatsiyalariga halal bermaydi.
Win+Left/Right = yarimga yopishtirish, Win+Up = kattalashtirish/qaytarish, Win+Down = minimize.
`sudo apt install xcape` kerak (paket Recommends orqali o'zi tortadi).

## Buyruqlar (qo'shimcha)
    win-shortcuts status              # nima o'rnatilgan, nima yo'q
    win-shortcuts terminal            # xfce4-terminal: Ctrl+V + belgilangan matn avtomatik nusxalanadi
    win-shortcuts terminal ctrl-c     # Ctrl+C = nusxalash (ogohlantirish: Ctrl+C bilan to'xtatib bo'lmaydi)

Win+D (wmctrl) va Win+Down (xdotool) Win+E bilan bir xil usulda ishlaydi; kerakli dastur yo'q bo'lsa `status` aytadi.

## Win+D va Win+1..9 (Xfce, xdotool + x11-utils kerak)
- **Win+D**: ko'rinib turgan hamma oyna minimize bo'ladi. Yana bossangiz **faqat oxirgi faol oyna** qaytadi
  (maximize/tile holati saqlanadi), qolganlari minimize bo'lib qoladi.
- **Win+1..9**: paneldagi N-launcher. Dastur ishlamasa ishga tushadi; oynasi faol bo'lsa minimize bo'ladi;
  minimize bo'lsa oldingi holatida (maximize/yopishtirilgan) qaytadi; ochiq lekin orqada bo'lsa oldinga chiqadi. Ro'yxat: `win-shortcuts pins`.
  O'zingiz belgilash uchun `~/.config/win-shortcuts/pins.conf` yarating (har qatorda bitta `.desktop` fayl nomi yoki yo'li).

## Win+strelkalar (snap, wmctrl + xdotool + x11-utils kerak)
- **Win+Up**: tepa yarmi -> maximize. **Win+Down**: past yarmi -> minimize.
- Tepa/past yarmida **Win+Left/Right** = chorak ekran (masalan yuqori-chap).
- Teskari tugma bir qadam orqaga qaytaradi; oddiy holatga qaytganda asl joy/o'lcham tiklanadi.
- Chap/o'ng yarimda Win+Up/Down = chorak. Maximize'dan Win+Down = oddiy holat, Win+Left/Right = yarim.

## Yangilanish
Ilova 6 soatda bir `releases/latest` ni tekshiradi. Yangi versiya bo'lsa dialog chiqadi; "Ha" bosilsa:
faqat `github.com` hostlaridan HTTPS orqali yuklaydi, SHA256 ni tekshiradi, paket nomi/versiyasini reliz bilan solishtiradi,
`pkexec` bilan parol so'rab o'rnatadi. Ilova ichida hech qanday token yo'q.

Eslatma: checksum yuklash buzilishidan himoya qiladi; repo akkaunti buzilsa, hujumchi ikkalasini ham almashtira oladi.
Shuning uchun GitHub akkauntida 2FA yoqing.

## Yangi reliz
    git tag v1.0.1 && git push origin v1.0.1

GitHub Actions `.deb` ni build qilib, Release yaratadi.
