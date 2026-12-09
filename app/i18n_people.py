"""Translations of the users page and the profile photos (merged into app/i18n_catalog.py).
Same format as the catalogue: visible English text -> Turkish, and Turkish -> English."""
EN_TO_TR: dict[str, str] = {
    "Directory · People": "Rehber · Kişiler",
    "Academic and administrative staff": "Akademik ve idari kadro",
    "Graduate map": "Mezun haritası",
    "See where our graduates work": "Mezunlarımızın nerede çalıştığını gör",
    "Every graduate who shares a city appears on the map, next to the open job postings in the same places.":
        "Şehrini paylaşan her mezun haritada görünür; aynı yerlerdeki açık iş ilanlarıyla birlikte.",
    "Open the map": "Haritayı aç",
    "Profile photo": "Profil fotoğrafı",
    "seen by every signed-in member": "giriş yapan her üye görür",
    "Photo file (JPEG, PNG or WebP)": "Fotoğraf dosyası (JPEG, PNG veya WebP)",
    "Upload photo": "Fotoğraf yükle",
    "Replace photo": "Fotoğrafı değiştir",
    "Remove photo": "Fotoğrafı kaldır",
    "Remove your profile photo?": "Profil fotoğrafın kaldırılsın mı?",
    "JPEG, PNG or WebP, at most 2 MB. A square picture of your face works best.":
        "JPEG, PNG veya WebP, en çok 2 MB. Yüzünün göründüğü kare bir fotoğraf en iyisidir.",
    "Photo saved.": "Fotoğraf kaydedildi.",
    "Photo removed.": "Fotoğraf kaldırıldı.",
    "Choose a picture.": "Bir fotoğraf seç.",
    "The picture can be at most 2 MB.": "Fotoğraf en çok 2 MB olabilir.",
    "The picture must be a JPEG, PNG or WebP file.": "Fotoğraf JPEG, PNG veya WebP dosyası olmalı.",
    "No users yet. Add the first one below.": "Henüz kullanıcı yok. İlkini aşağıdan ekle.",
}
TR_TO_EN: dict[str, str] = {}
EN_TO_TR_PATTERNS: list[tuple[str, str]] = []
TR_TO_EN_PATTERNS: list[tuple[str, str]] = []
