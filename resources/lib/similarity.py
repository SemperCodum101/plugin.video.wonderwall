def sort_by_similarity(reference_item, items):
    """
    Bewertet alle Items relativ zum reference_item und sortiert sie absteigend.
    """
    ref_genres = set(g.strip().lower() for g in reference_item['genre'].split(',') if g.strip())
    ref_actors = set(a.strip().lower() for a in reference_item['actors'].split(',') if a.strip())
    ref_artist = reference_item['artist_director'].strip().lower()
    ref_year = reference_item['year']
    ref_format = reference_item['format'].strip().lower()

    scored_items = []
    for item in items:
        if item['id'] == reference_item['id']:
            # Das gewählte Element selbst bekommt maximalen Score (bleibt Fokus/Anker)
            scored_items.append((10000, item))
            continue

        score = 0

        # 1. Künstler / Regisseur (sehr hohe Gewichtung)
        if ref_artist and item['artist_director'].strip().lower() == ref_artist:
            score += 40

        # 2. Genre-Überschneidung
        item_genres = set(g.strip().lower() for g in item['genre'].split(',') if g.strip())
        common_genres = ref_genres.intersection(item_genres)
        score += len(common_genres) * 25

        # 3. Schauspieler-Überschneidung
        item_actors = set(a.strip().lower() for a in item['actors'].split(',') if a.strip())
        common_actors = ref_actors.intersection(item_actors)
        score += len(common_actors) * 15

        # 4. Zeitliche Nähe (Erscheinungsjahr)
        if ref_year > 0 and item['year'] > 0:
            year_diff = abs(ref_year - item['year'])
            if year_diff == 0:
                score += 20
            elif year_diff <= 3:
                score += 12
            elif year_diff <= 10:
                score += 5

        # 5. Audio/Video-Format
        if ref_format == item['format'].strip().lower():
            score += 10

        scored_items.append((score, item))

    # Absteigend nach Score sortieren
    scored_items.sort(key=lambda x: x[0], reverse=True)
    return [x[1] for x in scored_items]
