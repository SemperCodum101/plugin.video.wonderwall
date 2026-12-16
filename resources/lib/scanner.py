import os
import re
import xml.etree.ElementTree as ET
import xbmcgui
import xbmcaddon
import xbmcvfs

ADDON = xbmcaddon.Addon()
MEDIA_EXTS = {'.iso', '.mkv', '.mp4', '.avi', '.mov', '.m4v', '.ts'}
IMAGE_EXTS = {'.jpg', '.jpeg', '.png', '.gif', '.bmp', '.tif', '.tiff', '.webp', '.tbn'}

def _is_under_any_source(filepath, sources):
    if not filepath:
        return False
    norm_fp = filepath.replace('\\', '/').rstrip('/').lower()
    for src in sources:
        norm_src = src.replace('\\', '/').rstrip('/').lower()
        if norm_fp == norm_src or norm_fp.startswith(norm_src + '/'):
            return True
    return False


def _file_exists(filepath):
    if not filepath:
        return False
    if filepath.startswith(('smb://', 'nfs://', 'upnp://', 'special://')):
        return bool(xbmcvfs.exists(filepath))
    return os.path.isfile(filepath)


def get_saved_sources():
    raw = ADDON.getSetting('sources') or ''
    return [p.strip() for p in raw.split('|') if p.strip()]


def save_sources(sources):
    cleaned = []
    for p in sources:
        p = p.strip()
        if p and p not in cleaned:
            cleaned.append(p)
    ADDON.setSetting('sources', '|'.join(cleaned))


def add_source_dialog():
    dialog = xbmcgui.Dialog()
    folder = dialog.browse(0, 'Quellverzeichnis hinzufügen', 'files')
    if folder:
        sources = get_saved_sources()
        sources.append(folder)
        save_sources(sources)
    return get_saved_sources()


def rescan_sources(db, prompt_if_empty=True):
    sources = get_saved_sources()
    if not sources:
        if not prompt_if_empty:
            return False
        sources = add_source_dialog()
        if not sources:
            return False

    seen_filepaths = set()
    p_dialog = xbmcgui.DialogProgress()
    p_dialog.create('Wonderwall Scanner', 'Scanne gespeicherte Quellen und Unterordner...')
    try:
        total = len(sources)
        for idx, src in enumerate(sources, start=1):
            if p_dialog.iscanceled():
                return False
            p_dialog.update(int(idx * 100 / total), f"Scanne: {src}")
            _walk_xbmc_dir_collect(src, db, seen_filepaths)

        # Ungültige / veraltete Einträge bereinigen
        if hasattr(db, 'get_all_items') and hasattr(db, 'delete_item'):
            for existing in db.get_all_items():
                fp = existing.get('filepath', '')
                ext = os.path.splitext(fp)[1].lower()
                invalid = (
                    fp not in seen_filepaths
                    or ext not in MEDIA_EXTS
                    or not _is_under_any_source(fp, sources)
                    or not _file_exists(fp)
                )
                if invalid:
                    db.delete_item(existing['id'])
    finally:
        p_dialog.close()
    return True


def scan_directories(directories, db):
    for base_dir in directories:
        _walk_xbmc_dir(base_dir, db)


def _walk_xbmc_dir(path, db):
    dirs, files = xbmcvfs.listdir(path)

    for f in files or []:
        ext = os.path.splitext(f)[1].lower()
        if ext in MEDIA_EXTS:
            full_path = _join_path(path, f)
            cover = find_cover_for_media(full_path)
            meta = _parse_movie_metadata(path, f, full_path, ext, cover)
            db.insert_item(meta)

    for d in dirs or []:
        _walk_xbmc_dir(_join_path(path, d), db)


def _walk_xbmc_dir_collect(path, db, seen_filepaths):
    dirs, files = xbmcvfs.listdir(path)

    for f in files or []:
        ext = os.path.splitext(f)[1].lower()
        if ext in MEDIA_EXTS:
            full_path = _join_path(path, f)
            seen_filepaths.add(full_path)
            cover = find_cover_for_media(full_path)
            meta = _parse_movie_metadata(path, f, full_path, ext, cover)
            db.insert_item(meta)

    for d in dirs or []:
        _walk_xbmc_dir_collect(_join_path(path, d), db, seen_filepaths)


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
        'actors': actors,
        'cover_path': folder_cover
    }


def _list_dir_entries(folder_path):
    """Gibt (subdirs, files) für lokale Pfade und Kodi-VFS-Pfade (z. B. smb://) zurück."""
    if folder_path.startswith(('smb://', 'nfs://', 'upnp://', 'special://')):
        dirs, files = xbmcvfs.listdir(folder_path)
        return dirs or [], files or []
    try:
        entries = os.listdir(folder_path)
    except OSError:
        return [], []
    dirs, files = [], []
    for name in entries:
        full = os.path.join(folder_path, name)
        if os.path.isdir(full):
            dirs.append(name)
        elif os.path.isfile(full):
            files.append(name)
    return dirs, files


def _join_path(base, name):
    if base.startswith(('smb://', 'nfs://', 'upnp://', 'special://')):
        return base.rstrip('/') + '/' + name.lstrip('/')
    return os.path.join(base, name)


def find_cover_for_media(media_path):
    """Sucht nach <Titel>*poster*.*, *poster*.* oder folder.* im Ordner der Mediendatei."""
    if not media_path:
        return 'DefaultVideo.png'

    is_vfs = media_path.startswith(('smb://', 'nfs://', 'upnp://', 'special://'))
    if is_vfs:
        clean = media_path.rstrip('/')
        parent = clean.rsplit('/', 1)[0] if '/' in clean else clean
        filename = clean.rsplit('/', 1)[-1]
    else:
        parent = os.path.dirname(media_path)
        filename = os.path.basename(media_path)

    stem = os.path.splitext(filename)[0].lower()
    _, files = _list_dir_entries(parent)
    img_files = [f for f in files if os.path.splitext(f)[1].lower() in IMAGE_EXTS]

    # 1. Exakter/naher Bezug zum Dateinamen + "poster" (z. B. "2 Guns-poster.jpg")
    for f in img_files:
        low = f.lower()
        base_no_ext = os.path.splitext(low)[0]
        if 'poster' in low and (stem in base_no_ext or base_no_ext.startswith(stem)):
            return _join_path(parent, f)

    # 2. Irgendetwas mit "poster" im selben Verzeichnis (z. B. "poster.jpg")
    for f in img_files:
        if 'poster' in f.lower():
            return _join_path(parent, f)

    # 3. folder.* im selben Verzeichnis
    for f in img_files:
        if os.path.splitext(f.lower())[0] == 'folder':
            return _join_path(parent, f)

    # 4. Fallback auf folder.* oder *poster* im Elternverzeichnis
    if not is_vfs and parent:
        grandparent = os.path.dirname(parent)
        if grandparent and grandparent != parent:
            _, gp_files = _list_dir_entries(grandparent)
            gp_imgs = [f for f in gp_files if os.path.splitext(f)[1].lower() in IMAGE_EXTS]
            for f in gp_imgs:
                if os.path.splitext(f.lower())[0] == 'folder' or 'poster' in f.lower():
                    return _join_path(grandparent, f)

    return 'DefaultVideo.png'
