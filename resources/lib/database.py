import sqlite3
import os
import xbmcvfs
import xbmcaddon

ADDON = xbmcaddon.Addon()
PROFILE_DIR = xbmcvfs.translatePath(ADDON.getAddonInfo('profile'))
if not os.path.exists(PROFILE_DIR):
    os.makedirs(PROFILE_DIR)

DB_PATH = os.path.join(PROFILE_DIR, 'wonderwall_media.db')

class MediaDatabase:
    def __init__(self):
        self.conn = sqlite3.connect(DB_PATH)
        self.conn.row_factory = sqlite3.Row
        self.create_tables()

    def create_tables(self):
        cursor = self.conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS media (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filepath TEXT UNIQUE,
                title TEXT,
                media_type TEXT, -- 'movie' oder 'music'
                artist_director TEXT,
                genre TEXT,
                year INTEGER,
                actors TEXT, -- Kommagetrennt
                cover_path TEXT
            )
        ''')
        self.conn.commit()

    def insert_item(self, item):
        cursor = self.conn.cursor()
        cursor.execute('''
            INSERT OR REPLACE INTO media 
            (filepath, title, media_type, artist_director, genre, year, actors, cover_path)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            item['filepath'], item['title'], item['media_type'],
            item['artist_director'], item['genre'], item['year'],
            item['actors'], item['cover_path']
        ))
        self.conn.commit()

    def get_filtered_items(self, media_type=None, genre=None, artist=None):
        query = "SELECT * FROM media WHERE 1=1"
        params = []
        if media_type:
            query += " AND media_type = ?"
            params.append(media_type)
        if genre:
            query += " AND genre LIKE ?"
            params.append(f"%{genre}%")
        if artist:
            query += " AND artist_director LIKE ?"
            params.append(f"%{artist}%")
        query += (
            " ORDER BY CASE"
            " WHEN cover_path IS NULL OR TRIM(cover_path) = ''"
            " OR LOWER(cover_path) = 'defaultvideo.png' THEN 1 ELSE 0 END,"
            " title COLLATE NOCASE"
        )

        cursor = self.conn.cursor()
        cursor.execute(query, params)
        return [dict(row) for row in cursor.fetchall()]
