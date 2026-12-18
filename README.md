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
