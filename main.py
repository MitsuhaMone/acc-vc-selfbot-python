#!/usr/bin/env python3
"""
acc-vc-selfbot (Python)

Port Python dari https://github.com/sivvv0/acc-vc-selfbot
(menggunakan discord.py-self: https://github.com/dolfies/discord.py-self)

Perilaku yang sama dengan versi JavaScript-nya:
  1. Login memakai token akun.
  2. Saat siap (on_ready), join voice channel target
     dengan self_mute=True dan self_deaf=False.
  3. Kalau akun terputus dari voice, atau dipindah ke channel lain,
     akun otomatis join lagi ke channel target.

Tambahan supaya tahan jalan 24/7:
  - Retry dengan backoff (5 detik -> maks. 5 menit) kalau join gagal,
    misalnya channel penuh, tidak ada izin, atau koneksi putus.
  - Watchdog berkala yang memeriksa posisi voice dan join ulang
    kalau ternyata sudah tidak berada di channel target.
  - Konfigurasi bisa dioverride lewat environment variable, jadi token
    tidak wajib ditulis di file.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
import sys
from dataclasses import dataclass
from pathlib import Path

import discord

log = logging.getLogger("acc-vc-selfbot")

BASE_DIR = Path(__file__).resolve().parent


# --------------------------------------------------------------------------
# Konfigurasi
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Config:
    token: str
    guild_id: int
    channel_id: int
    self_mute: bool = True
    self_deaf: bool = False
    reconnect_delay: float = 5.0      # jeda retry pertama (detik)
    max_reconnect_delay: float = 300.0
    watchdog_interval: float = 30.0   # interval pemeriksaan berkala (detik)


def _pick(data: dict, *keys: str, default=None):
    """Ambil nilai pertama yang ada, mendukung format config lama & baru."""
    for key in keys:
        if key in data and data[key] not in (None, ""):
            return data[key]
    return default


def _as_bool(value, default: bool) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes", "on")
    return bool(value)


def _as_id(value, name: str) -> int:
    try:
        result = int(str(value).strip())
    except (TypeError, ValueError):
        raise ValueError(
            f"{name} harus berupa ID angka Discord, bukan {value!r}. "
            "Aktifkan Developer Mode di Discord, klik kanan server/channel, "
            "lalu pilih 'Copy Server ID' / 'Copy Channel ID'."
        ) from None
    if result <= 0:
        raise ValueError(f"{name} tidak valid: {value!r}")
    return result


def load_config(path: Path) -> Config:
    data: dict = {}
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"File config {path} bukan JSON yang valid: {exc}") from None
        if not isinstance(data, dict):
            raise ValueError(f"File config {path} harus berisi objek JSON.")
    elif not os.environ.get("DISCORD_TOKEN"):
        raise ValueError(
            f"File config tidak ditemukan: {path}\n"
            "Salin config.example.json menjadi config.json lalu isi, "
            "atau set environment variable DISCORD_TOKEN, GUILD_ID, CHANNEL_ID."
        )

    # Environment variable menang atas isi file (berguna untuk hosting).
    token = os.environ.get("DISCORD_TOKEN") or _pick(data, "Token", "token")
    guild = os.environ.get("GUILD_ID") or _pick(data, "Guild", "guild_id", "guild")
    channel = os.environ.get("CHANNEL_ID") or _pick(data, "Channel", "channel_id", "channel")

    if not token or str(token).strip() in ("", "tokenhere"):
        raise ValueError("Token belum diisi. Isi 'Token' di config.json atau set DISCORD_TOKEN.")
    if guild is None:
        raise ValueError("Guild belum diisi. Isi 'Guild' di config.json atau set GUILD_ID.")
    if channel is None:
        raise ValueError("Channel belum diisi. Isi 'Channel' di config.json atau set CHANNEL_ID.")

    return Config(
        token=str(token).strip(),
        guild_id=_as_id(guild, "Guild"),
        channel_id=_as_id(channel, "Channel"),
        self_mute=_as_bool(
            os.environ.get("SELF_MUTE", _pick(data, "SelfMute", "self_mute")), True
        ),
        self_deaf=_as_bool(
            os.environ.get("SELF_DEAF", _pick(data, "SelfDeaf", "self_deaf")), False
        ),
        reconnect_delay=float(_pick(data, "ReconnectDelay", "reconnect_delay", default=5.0)),
        max_reconnect_delay=float(
            _pick(data, "MaxReconnectDelay", "max_reconnect_delay", default=300.0)
        ),
        watchdog_interval=float(
            _pick(data, "WatchdogInterval", "watchdog_interval", default=30.0)
        ),
    )


# --------------------------------------------------------------------------
# Client
# --------------------------------------------------------------------------

class VoiceSelfBot(discord.Client):
    def __init__(self, config: Config) -> None:
        super().__init__()
        self.config = config
        self._ensure_task: asyncio.Task | None = None
        self._watchdog_task: asyncio.Task | None = None
        self._stopping = False

    # -- event -------------------------------------------------------------

    async def on_ready(self) -> None:
        log.info("Login sebagai %s (id=%s)", self.user, getattr(self.user, "id", "?"))
        if self._watchdog_task is None or self._watchdog_task.done():
            self._watchdog_task = asyncio.create_task(self._watchdog())
        self._schedule_ensure("on_ready")

    async def on_resumed(self) -> None:
        log.info("Koneksi gateway tersambung lagi.")
        self._schedule_ensure("on_resumed")

    async def on_disconnect(self) -> None:
        log.warning("Koneksi gateway terputus, menunggu tersambung lagi...")

    async def on_voice_state_update(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        # Hanya peduli perubahan voice state akun ini sendiri,
        # sama seperti pengecekan member.id di versi JavaScript.
        if self.user is None or member.id != self.user.id:
            return

        before_id = before.channel.id if before.channel else None
        after_id = after.channel.id if after.channel else None
        if before_id == after_id:
            return  # cuma mute/deaf/video yang berubah, bukan pindah channel

        if after_id == self.config.channel_id:
            log.info("Sudah berada di voice channel target (%s).", after_id)
            return

        if after_id is None:
            log.warning("Terputus dari voice channel, join ulang...")
        else:
            log.warning(
                "Dipindah ke voice channel %s, kembali ke channel target %s...",
                after_id,
                self.config.channel_id,
            )
        # Beri jeda singkat supaya state voice selesai diperbarui Discord.
        self._schedule_ensure("voice_state_update", delay=1.0)

    async def close(self) -> None:
        self._stopping = True
        for task in (self._watchdog_task, self._ensure_task):
            if task is not None and not task.done():
                task.cancel()
        await super().close()

    # -- logika join --------------------------------------------------------

    def _schedule_ensure(self, reason: str, delay: float = 0.0) -> None:
        if self._stopping:
            return
        if self._ensure_task is not None and not self._ensure_task.done():
            return  # proses join/retry sudah berjalan, tidak perlu antre
        self._ensure_task = asyncio.create_task(self._ensure_voice(reason, delay))
        self._ensure_task.add_done_callback(self._ensure_done)

    @staticmethod
    def _ensure_done(task: asyncio.Task) -> None:
        if task.cancelled():
            return
        exc = task.exception()
        if exc is not None:
            log.error("Proses join berhenti karena error: %r", exc)

    async def _watchdog(self) -> None:
        while not self._stopping:
            await asyncio.sleep(self.config.watchdog_interval)
            if self._stopping or not self.is_ready():
                continue
            guild = self.get_guild(self.config.guild_id)
            voice_client = guild.voice_client if guild else None
            in_target = (
                voice_client is not None
                and voice_client.is_connected()
                and voice_client.channel is not None
                and voice_client.channel.id == self.config.channel_id
            )
            if not in_target:
                log.warning("Watchdog: tidak berada di channel target, join ulang...")
                self._schedule_ensure("watchdog")

    async def _resolve_channel(self) -> discord.VoiceChannel | discord.StageChannel:
        guild = self.get_guild(self.config.guild_id)
        channel = guild.get_channel(self.config.channel_id) if guild else None
        if channel is None:
            # Belum ada di cache (mis. baru login): ambil langsung dari API.
            channel = await self.fetch_channel(self.config.channel_id)

        if not isinstance(channel, (discord.VoiceChannel, discord.StageChannel)):
            raise ValueError(
                f"Channel {self.config.channel_id} bukan voice/stage channel "
                f"(tipe: {type(channel).__name__}). Periksa lagi Channel ID-nya."
            )
        if channel.guild.id != self.config.guild_id:
            raise ValueError(
                f"Channel {self.config.channel_id} berada di guild "
                f"{channel.guild.id}, bukan guild {self.config.guild_id} "
                "yang ada di config."
            )
        return channel

    async def _join_once(self) -> None:
        channel = await self._resolve_channel()
        guild = channel.guild
        voice_client = guild.voice_client

        if (
            voice_client is not None
            and voice_client.is_connected()
            and voice_client.channel is not None
            and voice_client.channel.id == channel.id
        ):
            # Sudah di channel target: pastikan status mute/deaf sesuai config.
            me = guild.me
            voice = me.voice if me else None
            if voice is not None and (
                voice.self_mute != self.config.self_mute
                or voice.self_deaf != self.config.self_deaf
            ):
                await guild.change_voice_state(
                    channel=channel,
                    self_mute=self.config.self_mute,
                    self_deaf=self.config.self_deaf,
                )
                log.info(
                    "Status voice diperbarui (self_mute=%s, self_deaf=%s).",
                    self.config.self_mute,
                    self.config.self_deaf,
                )
            return

        if voice_client is not None and voice_client.is_connected():
            log.info("Pindah dari channel %s ke #%s...", voice_client.channel, channel.name)
            await voice_client.move_to(channel, timeout=30.0)
            await guild.change_voice_state(
                channel=channel,
                self_mute=self.config.self_mute,
                self_deaf=self.config.self_deaf,
            )
        else:
            if voice_client is not None:
                await voice_client.disconnect(force=True)
            log.info(
                "Join voice channel #%s di server %s (self_mute=%s, self_deaf=%s)...",
                channel.name,
                guild.name,
                self.config.self_mute,
                self.config.self_deaf,
            )
            await channel.connect(
                timeout=30.0,
                reconnect=True,
                self_mute=self.config.self_mute,
                self_deaf=self.config.self_deaf,
            )
        log.info("Berhasil berada di voice channel #%s.", channel.name)

    async def _ensure_voice(self, reason: str, delay: float = 0.0) -> None:
        if delay:
            await asyncio.sleep(delay)
        backoff = self.config.reconnect_delay
        while not self._stopping:
            try:
                await self._join_once()
                return
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - memang harus tahan semua error
                log.error(
                    "Gagal join voice (%s): %s: %s. Coba lagi dalam %.0f detik.",
                    reason,
                    type(exc).__name__,
                    exc,
                    backoff,
                )
                log.debug("Detail error join:", exc_info=True)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2, self.config.max_reconnect_delay)


# --------------------------------------------------------------------------
# Entrypoint
# --------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Selfbot Discord yang menjaga akun tetap di voice channel 24/7."
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=BASE_DIR / "config.json",
        help="Path file config (default: config.json di folder script ini).",
    )
    parser.add_argument(
        "--check-config",
        action="store_true",
        help="Periksa config saja, tanpa login.",
    )
    parser.add_argument("--verbose", action="store_true", help="Tampilkan log debug.")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    try:
        config = load_config(args.config)
    except (ValueError, OSError) as exc:
        print(f"Error config: {exc}", file=sys.stderr)
        return 2

    if args.check_config:
        print("Config valid.")
        print(f"  Guild        : {config.guild_id}")
        print(f"  Channel      : {config.channel_id}")
        print(f"  Self mute    : {config.self_mute}")
        print(f"  Self deaf    : {config.self_deaf}")
        print(f"  Token        : terisi ({len(config.token)} karakter, tidak ditampilkan)")
        return 0

    client = VoiceSelfBot(config)
    try:
        client.run(config.token, reconnect=True, log_handler=None)
    except discord.LoginFailure:
        print(
            "Error: login gagal. Token salah, kedaluwarsa, atau akun meminta verifikasi.",
            file=sys.stderr,
        )
        return 1
    except KeyboardInterrupt:
        print("\nDihentikan oleh pengguna.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
