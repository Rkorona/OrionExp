"""Map upstream categories, topics and text onto the categories Orion-Data uses."""
from __future__ import annotations

import re

DEFAULT = "Utility"

# F-Droid / IzzyOnDroid categories. Apps often list several, so order matters:
# narrow categories come first, broad ones ("Multimedia", "Security") last.
_FDROID = (
    ("Browsers", ("Browser",)),
    ("Games", ("Action Game", "Board Game", "Card Game", "Casual Game", "Educational Game",
               "Emulator", "Game Helper", "Games", "Party Game", "Platformer Game", "Puzzle Game",
               "Role-Playing Game", "Shooter Game", "Sport Game", "Strategy Game", "Visual Novel",
               "Word Game")),
    ("Music", ("Ambient Sound", "Lyrics", "Music Practice Tool", "Podcast", "Radio")),
    ("Reading", ("Audiobook", "Ebook Reader", "News")),
    ("Customization", ("Icon Pack", "Keyboard & IME", "Launcher", "Theming", "Wallpaper", "Xposed")),
    ("Social", ("Email", "Forum", "Messaging", "Social Network", "Voice & Video Chat",
                "Phone & SMS", "Contact")),
    ("Privacy", ("DNS & Hosts", "File Encryption & Vault", "Firewall", "Password & 2FA",
                 "Text Encryption", "VPN & Proxy")),
    ("Health", ("Diet", "Health Manager", "Medication", "Meditation", "Mental Health", "Workout")),
    ("Education", ("Translation & Dictionary",)),
    ("Development", ("Code & Forge", "Development")),
    ("Productivity", ("Bookmark", "Calendar & Agenda", "Digital Wellbeing", "Finance Manager",
                      "Habit Tracker", "Inventory", "Money", "Note", "Office", "Schedule",
                      "Shopping List", "Task", "Text Editor", "Time Tracker", "Writing")),
    ("Media", ("Camera", "Cast", "Draw", "Gallery", "Graphics", "Local Media Player",
               "Multimedia", "Online Media Player", "Recorder")),
    ("Health", ("Sports & Health",)),
    ("Education", ("Science & Education",)),
    ("Reading", ("Reading",)),
    ("Privacy", ("Security",)),
)

# Keywords for GitHub projects as (category, English words, Chinese words).
# Earlier entries win a tie.
_KEYWORDS = (
    ("Anime", r"anime|manga", "番剧|动漫|漫画"),
    ("Music", r"music|spotify|youtube.?music|podcast|radio|lyrics", "音乐|歌词"),
    ("Browsers", r"(web.?)?browser", "浏览器"),
    ("Games", r"game|games|emulator", "游戏|模拟器"),
    ("Reading", r"e?-?book|epub|reader|novel|rss|news", "阅读|小说"),
    ("Media", r"video|media.?player|iptv|gallery|camera|photo|jellyfin", "视频|播放器|相机|相册"),
    ("Social", r"chat|messenger|messaging|sms|telegram|mastodon|reddit|social", "聊天"),
    ("Privacy", r"vpn|proxy|firewall|password|2fa|encrypt(ion|ed)?|security", "代理|密码"),
    ("Customization", r"xposed|lsposed|launcher|wallpaper|widget|theme|icon.?pack|keyboard", "美化|桌面|壁纸|主题"),
    ("Health", r"health|fitness|workout|meditation|calorie|nutrition", "健康|健身"),
    ("Education", r"education|learn(ing)?|dictionary|flashcards?", "学习|词典"),
    ("Productivity", r"notes?|todo|to-do|task|calendar|habit|expense|finance|budget|productivity", "笔记|待办|记账"),
    ("Development", r"terminal|ssh|git|developer.?tools?|adb|debugging", "开发者|终端"),
)
# Word boundaries apply to English only, so Chinese text next to a word still matches.
_COMPILED = tuple(
    (name, re.compile(rf"(?<![a-z0-9])(?:{english})(?![a-z0-9])|{chinese}", re.IGNORECASE))
    for name, english, chinese in _KEYWORDS)
# Many unrelated apps advertise privacy, so the word alone only decides when nothing else does.
_PRIVACY_CLAIM = re.compile(r"privacy|隐私", re.IGNORECASE)


def from_fdroid(categories: list[str], text: str = "") -> str:
    found = set(categories)
    for name, upstream in _FDROID:
        if found.intersection(upstream):
            # F-Droid has no music category; its player categories cover audio and video.
            if name == "Media" and re.search(r"\bmusic\b", text, re.IGNORECASE):
                return "Music"
            return name
    return DEFAULT


def from_github(name: str, description: str, topics: list[str]) -> str:
    """Topics are chosen by the author, so they count twice as much as free text."""
    tags = " ".join(topics)
    text = f"{name} {description}"
    scores = [(2 * bool(pattern.search(tags)) + bool(pattern.search(text)), category)
              for category, pattern in _COMPILED]
    best = max(score for score, _ in scores)
    if best:
        return next(category for score, category in scores if score == best)
    return "Privacy" if _PRIVACY_CLAIM.search(f"{tags} {text}") else DEFAULT
