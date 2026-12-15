import os
import re
import xml.etree.ElementTree as ET
import xbmcvfs

VIDEO_EXTS = {'.mkv', '.mp4', '.avi', '.iso', '.m4v'}
AUDIO_EXTS = {'.flac', '.mp3', '.wav', '.m4a', '.ogg'}

def scan_directories(directories, db):
    for base_dir in directories:
        _walk_xbmc_dir(base_dir, db)

def _walk_xbmc_dir(path, db):
    dirs, files = xbmcvfs.listdir(path)
    
    # Cover im aktuellen Ordner suchen
    cover = ""
    for f in files:
        if f.lower() in {'poster.jpg', 'folder.jpg', 'cover.jpg', 'front.jpg'}:
            cover = os.path.join(path, f)
            break

    for f in files:
        ext = os.path.splitext(f)[1].lower()
        full_path = os.path.join(path, f)
        
        if ext in VIDEO_EXTS:
            meta = _parse_movie_metadata(path, f, full_path, ext, cover)
            db.insert_item(meta)
        elif ext in AUDIO_EXTS:
            meta = _parse_music_metadata(path, f, full_path, ext, cover)
            db.insert_item(meta)

    for d in dirs:
        _walk_xbmc_dir(os.path.join(path, d), db)

def _parse_movie_metadata(folder, filename, full_path, ext, folder_cover):
    title = os.path.splitext(filename)[0]
    year = 0
    genre = "Unbekannt"
    director = ""
    actors = ""
    
    # Jahr aus Dateinamen extrahieren z.B. "Matrix (1999)"
    year_match = re.search(r'\((\d{4})\)', title)
    if year_match:
        year = int(year_match.group(1))
        title = title.replace(year_match.group(0), '').strip()

    # Falls .nfo existiert, auslesen
    nfo_path = os.path.splitext(full_path)[0] + '.nfo'
    if xbmcvfs.exists(nfo_path):
        try:
            with xbmcvfs.File(nfo_path) as f:
                tree = ET.fromstring(f.read())
                title = tree.findtext('title') or title
                year = int(tree.findtext('year') or year)
                genres = [g.text for g in tree.findall('genre') if g.text]
                if genres:
                    genre = ", ".join(genres)
                director = tree.findtext('director') or ""
                actor_list = [a.findtext('name') for a in tree.findall('actor')[:5] if a.findtext('name')]
                actors = ", ".join(actor_list)
        except Exception:
            pass

    return {
        'filepath': full_path,
        'title': title,
        'media_type': 'movie',
        'artist_director': director,
        'genre': genre,
        'year': year,
        'format': ext.replace('.', '').upper(),
        'actors': actors,
        'cover_path': folder_cover
    }

def _parse_music_metadata(folder, filename, full_path, ext, folder_cover):
    # Ordnerstruktur Annahme: .../Artist/Album/Track.flac
    parts = folder.rstrip('/\\').split(os.sep)
    artist = parts[-2] if len(parts) >= 2 else "Unbekannter Künstler"
    album = parts[-1] if len(parts) >= 1 else filename
    
    return {
        'filepath': full_path,
        'title': f"{album} - {os.path.splitext(filename)[0]}",
        'media_type': 'music',
        'artist_director': artist,
        'genre': "Musik", # Erweiterbar mit mutagen für ID3/FLAC Tags
        'year': 2020,
        'format': ext.replace('.', '').upper(),
        'actors': "",
        'cover_path': folder_cover
    }
