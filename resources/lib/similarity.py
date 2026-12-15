import re
from difflib import SequenceMatcher

# Verwandte Genre-Gruppen (alles kleingeschrieben)
GENRE_CLUSTERS = {
    'western': {
        'western', 'spaghetti western', 'italo-western', 'neo-western', 'frontier'
    },
    'comedy': {
        'comedy', 'komödie', 'romantische komödie', 'romantic comedy', 'romcom',
        'satire', 'parodie', 'slapstick', 'dark comedy', 'schwarze komödie', 'buddy comedy'
    },
    'sci_fi': {
        'science fiction', 'sci-fi', 'scifi', 'sf', 'weltraum', 'space',
        'cyberpunk', 'dystopie', 'dystopia', 'time travel', 'zeitreise', 'alien', 'extraterrestrial'
    },
}

# Füllwörter / Sequel-Marker, um Basis-Titel bei Fortsetzungen & Remakes zu erkennen
STOP_WORDS = {
    'der', 'die', 'das', 'den', 'dem', 'des', 'ein', 'eine', 'einer', 'einem', 'einen',
    'the', 'a', 'an', 'of', 'and', 'und', 'in', 'on', 'at', 'to', 'for', 'with', 'von', 'im', 'am'
}

REMAKE_TOKENS = {
    'remake', 'neuverfilmung', 'reboot', 'reborn', 'origins', 'anfang', 'beginnt', 'returns', 'rückkehr'
}


def _split_tokens(text):
    if not text:
        return set()
    return {part.strip().lower() for part in re.split(r'[,;/|]+', str(text)) if part.strip()}


def _normalize_title(title):
    t = (title or '').lower()
    t = re.sub(r'\(.*?\)|\[.*?\]', ' ', t)
    t = re.sub(r'[^a-z0-9äöüß\s]+', ' ', t)
    words = [w for w in t.split() if w]
    return ' '.join(words)


def _core_title_words(title):
    norm = _normalize_title(title)
    words = []
    for w in norm.split():
        if w in STOP_WORDS or w in REMAKE_TOKENS:
            continue
        # Römische oder arabische Teilnummern am Ende (z. B. "2", "ii", "3", "iii") ignorieren
        if w.isdigit() or w in {'i', 'ii', 'iii', 'iv', 'v', 'vi', 'vii', 'viii', 'ix', 'x'}:
            continue
        words.append(w)
    return set(words)


def _genre_clusters(genres_set):
    matched = set()
    for cluster_name, keywords in GENRE_CLUSTERS.items():
        for g in genres_set:
            if g in keywords or any(kw in g for kw in keywords):
                matched.add(cluster_name)
                break
    return matched


def _title_similarity_score(ref_title, item_title):
    if not ref_title or not item_title:
        return 0

    ref_norm = _normalize_title(ref_title)
    item_norm = _normalize_title(item_title)
    if not ref_norm or not item_norm:
        return 0

    score = 0

    # Exakter oder fast identischer Titel (z. B. Original vs. Remake)
    if ref_norm == item_norm:
        score += 140
    elif ref_norm in item_norm or item_norm in ref_norm:
        # Echter Teilstring deutet stark auf Fortsetzung, Untertitel oder Neuverfilmung hin
        score += 95

    # Gemeinsame Kernwörter (ohne Artikel/Füllwörter/Teilnummern)
    ref_core = _core_title_words(ref_title)
    item_core = _core_title_words(item_title)
    if ref_core and item_core:
        overlap = len(ref_core.intersection(item_core))
        if overlap > 0:
            ratio = overlap / max(len(ref_core), len(item_core))
            score += int(round(overlap * 35 + ratio * 45))

    # Zeichenähnlichkeit als Ergänzung
    seq_ratio = SequenceMatcher(None, ref_norm, item_norm).ratio()
    if seq_ratio >= 0.55:
        score += int(round((seq_ratio - 0.5) * 80))

    return score


def sort_by_similarity(reference_item, items):
    """
    Bewertet alle Items relativ zum reference_item und sortiert sie absteigend.
    Priorisiert Titel-Ähnlichkeit (Fortsetzungen/Remakes) und Genre-Nähe
    (inkl. Western, Comedy und Science Fiction) besonders stark.
    """
    ref_genres = _split_tokens(reference_item.get('genre', ''))
    ref_clusters = _genre_clusters(ref_genres)
    ref_actors = _split_tokens(reference_item.get('actors', ''))
    ref_artist = (reference_item.get('artist_director') or '').strip().lower()
    ref_title = reference_item.get('title') or ''
    ref_year = reference_item.get('year') or 0
    ref_format = (reference_item.get('format') or '').strip().lower()

    scored_items = []
    for item in items:
        if item['id'] == reference_item['id']:
            scored_items.append((100000, item))
            continue

        score = 0

        # 1. Titel-Ähnlichkeit (Fortsetzungen, Reihen, Neuverfilmungen)
        score += _title_similarity_score(ref_title, item.get('title') or '')

        # 2. Direkte Genre-Überschneidung & verwandte Genre-Cluster (Western, Comedy, Sci-Fi)
        item_genres = _split_tokens(item.get('genre', ''))
        common_genres = ref_genres.intersection(item_genres)
        score += len(common_genres) * 45

        item_clusters = _genre_clusters(item_genres)
        common_clusters = ref_clusters.intersection(item_clusters)
        if common_clusters:
            # Zusätzlicher Schub, wenn beide im selben Themencluster liegen (z. B. Western, Comedy, Sci-Fi)
            score += len(common_clusters) * 35

        # 3. Regisseur / Künstler
        item_artist = (item.get('artist_director') or '').strip().lower()
        if ref_artist and item_artist == ref_artist:
            score += 30

        # 4. Schauspieler-Überschneidung
        item_actors = _split_tokens(item.get('actors', ''))
        common_actors = ref_actors.intersection(item_actors)
        score += len(common_actors) * 15

        # 5. Zeitliche Nähe (Erscheinungsjahr)
        item_year = item.get('year') or 0
        if ref_year > 0 and item_year > 0:
            year_diff = abs(ref_year - item_year)
            if year_diff == 0:
                score += 15
            elif year_diff <= 3:
                score += 10
            elif year_diff <= 10:
                score += 4

        # 6. Format
        item_format = (item.get('format') or '').strip().lower()
        if ref_format and item_format == ref_format:
            score += 5

        scored_items.append((score, item))

    scored_items.sort(key=lambda x: x[0], reverse=True)
    return [x[1] for x in scored_items]
