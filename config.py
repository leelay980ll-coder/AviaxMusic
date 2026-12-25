from os import getenv
from dotenv import load_dotenv

load_dotenv()

class Config:
    def __init__(self):
        self.API_ID = int(getenv("API_ID", 0))
        self.API_HASH = getenv("API_HASH")

        self.BOT_TOKEN = getenv("BOT_TOKEN")
        self.MONGO_URL = getenv("MONGO_URL")

        self.LOGGER_ID = int(getenv("LOGGER_ID", 0))
        self.OWNER_ID = int(getenv("OWNER_ID", 0))
        self.CREATOR_ID = int(getenv("CREATOR_ID", self.OWNER_ID))
        self.BOT_NAME = getenv("BOT_NAME", "˚₊𝐂ᴇʟᴇsᴛᴇ ✘ 𝐌ᴜsɪᴄ˚")

        self.DURATION_LIMIT = int(getenv("DURATION_LIMIT", 60)) * 60
        self.QUEUE_LIMIT = int(getenv("QUEUE_LIMIT", 20))
        self.PLAYLIST_LIMIT = int(getenv("PLAYLIST_LIMIT", 20))

        self.SESSION1 = getenv("SESSION", None)
        self.SESSION2 = getenv("SESSION2", None)
        self.SESSION3 = getenv("SESSION3", None)

        self.UPDATE_CHANNEL = getenv("UPDATE_CHANNEL", "https://t.me/BotCreatorCloud")
        self.SUPPORT_CHANNEL = self.UPDATE_CHANNEL
        self.SUPPORT_CHAT = getenv("SUPPORT_CHAT", "https://t.me/+2MeJ2f3cntljZjVl")

        self.API_URL = getenv("API_URL", "https://pvtz.nexgenbots.xyz")
        self.VIDEO_API_URL = getenv("VIDEO_API_URL", "https://api.video.nexgenbots.xyz")
        self.API_KEY = getenv("API_KEY", "") # Get this value from https://console.nexgenbots.xyz

        self.AUTO_LEAVE: bool = getenv("AUTO_LEAVE", "False").lower() == "true"
        self.AUTO_END: bool = getenv("AUTO_END", "False").lower() == "true"

        # Restore the original generated thumbnails and uploaded play-image fallback.
        self.THUMB_GEN: bool = getenv("THUMB_GEN", "True").lower() == "true"
        self.VIDEO_PLAY: bool = getenv("VIDEO_PLAY", "True").lower() == "true"
        self.DOWNLOAD_TIMEOUT = int(getenv("DOWNLOAD_TIMEOUT", 180))
        self.DOWNLOAD_RETRIES = max(1, int(getenv("DOWNLOAD_RETRIES", 3)))
        # 9D is enabled for the requested audio mode; /9d off remains available per chat.
        self.NINE_D_ENABLED: bool = getenv("NINE_D_ENABLED", "True").lower() == "true"
        self.AUDIO_PROFILE = getenv("AUDIO_PROFILE", "9d").lower()
        self.AUDIO_FILTER = getenv(
            "AUDIO_FILTER",
            "apulsator=hz=0.09:amount=0.8,aecho=0.8:0.85:40:0.2",
        )

        self.LANG_CODE = getenv("LANG_CODE", "en")

        self.COOKIES_URL = [
            url for url in getenv("COOKIES_URL", "").split(" ")
            if url and "batbin.me" in url
        ]
        self.DEFAULT_THUMB = getenv("DEFAULT_THUMB", "anony/assets/celeste.jpg")
        # Image shown on every now-playing card; uploadable from the admin panel.
        self.PLAY_IMG = getenv("PLAY_IMG", self.DEFAULT_THUMB)
        self.PING_IMG = getenv("PING_IMG", "anony/assets/celeste.jpg")
        self.START_IMG = getenv("START_IMG", "anony/assets/celeste.jpg")

        # ── Low-load tuning (defaults keep CPU/RAM low; raise only if needed) ──
        # Video height cap for /vplay (480p default: far less decode/encode CPU
        # and bandwidth than 720p; set VIDEO_MAX_HEIGHT=720 to restore).
        self.VIDEO_MAX_HEIGHT = max(144, int(getenv("VIDEO_MAX_HEIGHT", "480")))
        # yt-dlp parallel fragment downloads (4 default; 8 was very bursty).
        self.DOWNLOAD_CONCURRENT_FRAGMENTS = max(
            1, int(getenv("DOWNLOAD_CONCURRENT_FRAGMENTS", "4")))
        # Background prefetch downloads at once (1 default: playback first).
        self.PREFETCH_CONCURRENCY = max(
            1, int(getenv("PREFETCH_CONCURRENCY", "1")))
        # Seconds between timer-button edits (10 default; was 7).
        self.TIMER_UPDATE_INTERVAL = max(
            5, int(getenv("TIMER_UPDATE_INTERVAL", "10")))
        # Thumbnail generation: off by default (GaussianBlur on 1280x720 is
        # the single most CPU-heavy background task). The uploaded PLAY_IMG
        # is shown instead. Set THUMB_GEN=True to re-enable.
        self.THUMB_GEN: bool = getenv("THUMB_GEN", "False").lower() == "true"
        # If thumbnails are enabled, cap how many render at once.
        self.THUMB_CONCURRENCY = max(
            1, int(getenv("THUMB_CONCURRENCY", "1")))
        # PyTgCalls frame cache per assistant client (seconds). 100 was
        # memory-heavy; 30 is plenty for smooth playback.
        self.CALL_CACHE_DURATION = max(
            10, int(getenv("CALL_CACHE_DURATION", "30")))

    def check(self):
        missing = [
            var
            for var in ["API_ID", "API_HASH", "BOT_TOKEN", "MONGO_URL", "LOGGER_ID", "OWNER_ID", "SESSION1"]
            if not getattr(self, var)
        ]
        if missing:
            raise SystemExit(f"Missing required environment variables: {', '.join(missing)}")
