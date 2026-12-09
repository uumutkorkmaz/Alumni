"""Translations of the announcements feed (merged into app/i18n_catalog.py).
Same format as the catalogue: visible English text -> Turkish, and Turkish -> English."""
EN_TO_TR: dict[str, str] = {
    "Share an announcement...": "Bir duyuru paylaş...",
    "No announcements yet. Publish the first one.": "Henüz duyuru yok. İlkini siz yayınlayın.",
    "Photo (optional)": "Fotoğraf (isteğe bağlı)",
    "JPEG, PNG or WebP, up to 4 MB.": "JPEG, PNG veya WebP, en fazla 4 MB.",
    "Preview of the chosen picture": "Seçilen fotoğrafın önizlemesi",
    "Current picture": "Mevcut fotoğraf",
    "Remove image": "Fotoğrafı kaldır",
    "Read more": "Devamını oku",
    "Show less": "Daha az göster",
    "Administrator": "Yönetici",
    "just now": "az önce",
    "1 minute ago": "1 dakika önce",
    "1 hour ago": "1 saat önce",
    "1 day ago": "1 gün önce",
    "Choose a picture.": "Bir fotoğraf seçin.",
    "The picture can be at most 4 MB.": "Fotoğraf en fazla 4 MB olabilir.",
    "The picture must be a JPEG, PNG or WebP file.": "Fotoğraf JPEG, PNG veya WebP dosyası olmalıdır.",
}
TR_TO_EN: dict[str, str] = {}
EN_TO_TR_PATTERNS: list[tuple[str, str]] = [
    (r"(\d+) minutes ago", "{0} dakika önce"),
    (r"(\d+) hours ago", "{0} saat önce"),
    (r"(\d+) days ago", "{0} gün önce"),
]
TR_TO_EN_PATTERNS: list[tuple[str, str]] = []
