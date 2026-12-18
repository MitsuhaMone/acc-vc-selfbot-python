# acc-vc-selfbot (Python)

Versi Python dari [sivvv0/acc-vc-selfbot](https://github.com/sivvv0/acc-vc-selfbot),
dibuat menggunakan [dolfies/discord.py-self](https://github.com/dolfies/discord.py-self).

Script ini menjaga akun Discord tetap berada di satu voice channel selama 24/7:

1. Login memakai token akun.
2. Saat siap, join voice channel target dengan `self_mute=True` dan `self_deaf=False`
   (sama seperti `selfMute: true, selfDeaf: false` di versi JavaScript).
3. Kalau akun terputus dari voice atau dipindah ke channel lain, akun otomatis
   join lagi ke channel target.
4. Kalau join gagal (channel penuh, tidak ada izin, koneksi putus), script
   mencoba lagi dengan jeda yang membesar dari 5 detik sampai maksimal 5 menit.
5. Watchdog memeriksa posisi voice setiap 30 detik dan join ulang kalau perlu.

## Syarat

- Python 3.10 atau lebih baru.

## Instalasi

```bash
# Linux / macOS
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -U -r requirements.txt

# Windows (PowerShell)
py -3 -m venv .venv
.venv\Scripts\Activate.ps1
py -3 -m pip install -U -r requirements.txt
```

Catatan: `discord.py-self` memakai nama paket `discord` yang sama dengan
`discord.py` biasa, jadi jangan pasang keduanya di environment yang sama.
Kalau sebelumnya sudah terpasang `discord.py`, hapus dulu:

```bash
python3 -m pip uninstall discord.py
```

## Konfigurasi

Edit `config.json` (formatnya sama seperti versi JavaScript, jadi file config
lama bisa langsung dipakai):

```json
{
    "Token": "tokenhere",
    "Guild": "123456789012345678",
    "Channel": "123456789012345678",
    "SelfMute": true,
    "SelfDeaf": false
}
```

| Field      | Isi                                                        |
|------------|------------------------------------------------------------|
| `Token`    | Token akun Discord.                                        |
| `Guild`    | ID server tempat voice channel berada.                     |
| `Channel`  | ID voice channel target.                                   |
| `SelfMute` | Opsional, default `true`.                                  |
| `SelfDeaf` | Opsional, default `false`.                                 |

Cara mengambil ID: aktifkan **Developer Mode** di Discord
(Settings → Advanced → Developer Mode), lalu klik kanan server / voice channel
dan pilih **Copy Server ID** / **Copy Channel ID**.

### Cara mengambil token

Token diambil dari sesi Discord Web yang sedang login, memakai Developer Tools
bawaan browser (Chrome, Edge, atau Firefox di komputer):

1. Buka [discord.com/app](https://discord.com/app) di browser dan login memakai
   akun yang mau dipakai untuk selfbot ini.
2. Buka Developer Tools dengan `F12` atau `Ctrl+Shift+I`
   (di macOS: `Cmd+Option+I`).
3. Masuk ke tab **Network**, lalu refresh halaman dengan `Ctrl+R`
   (di macOS: `Cmd+R`) supaya daftar request-nya terisi.
4. Di kolom filter, ketik `science`, lalu klik salah satu request yang muncul.
   Kalau tidak ada, klik request lain yang URL-nya mengandung `discord.com/api/`,
   misalnya `messages` atau `library`.
5. Di panel detail request, buka bagian **Headers**, scroll ke
   **Request Headers**, lalu cari baris `authorization:`.
6. Salin seluruh nilai di sebelah kanan `authorization:` — itulah tokennya.
   Tempel ke field `Token` di `config.json`, apa adanya: tanpa awalan `Bot`,
   tanpa spasi, dan tanpa tanda kutip tambahan.
7. Tutup Developer Tools.

Kalau baris `authorization:` tidak ada, berarti request yang dipilih bukan
request API Discord — pilih request lain yang URL-nya mengandung
`discord.com/api/` dan ulangi langkah 5–6.

Peringatan penting:

- Token setara dengan password: siapa pun yang memegangnya bisa mengakses akun
  secara penuh. Jangan pernah mengirim token ke siapa pun, termasuk lewat
  screenshot, dan jangan commit `config.json` ke GitHub.
- Jangan memakai situs atau aplikasi "token grabber", dan jangan menempel
  script apa pun ke tab Console dari sumber yang tidak dikenal — itu cara
  paling umum akun dicuri.
- Kalau token sampai bocor, segera ganti password akun dan aktifkan 2FA.
  Mengganti password akan membuat token lama tidak berlaku, jadi ulangi
  langkah di atas untuk mengambil token yang baru.
- Cara ini paling mudah dilakukan di browser desktop; aplikasi Discord di
  HP tidak menyediakan Developer Tools.

Alternatif tanpa menulis token di file: set environment variable
`DISCORD_TOKEN`, `GUILD_ID`, dan `CHANNEL_ID` (opsional juga `SELF_MUTE`
dan `SELF_DEAF`). Environment variable menang atas isi `config.json`.

Jangan pernah membagikan token ke siapa pun dan jangan commit `config.json`
ke GitHub — file itu sudah masuk `.gitignore`.

## Menjalankan

```bash
# Periksa config dulu tanpa login
python3 main.py --check-config

# Jalankan
python3 main.py
```

Opsi lain:

```bash
python3 main.py --config /path/ke/config.json   # config di lokasi lain
python3 main.py --verbose                       # log debug
```

Berhenti dengan `Ctrl+C`. Untuk jalan terus di server/VPS, jalankan di dalam
`tmux`/`screen`, atau sebagai service systemd.

## Catatan

Mengotomatiskan akun pengguna (selfbot) melanggar Terms of Service Discord,
dan library `discord.py-self` sendiri menyatakan hal yang sama di README-nya.
Gunakan dengan risiko sendiri.
