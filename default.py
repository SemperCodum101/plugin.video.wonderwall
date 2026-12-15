import os
import xbmc
import xbmcgui
import xbmcaddon
from resources.lib.database import MediaDatabase
from resources.lib.scanner import scan_directories
from resources.lib.similarity import sort_by_similarity

ADDON = xbmcaddon.Addon()
ADDON_PATH = ADDON.getAddonInfo('path')

# Grid-Konfiguration für 1920x1080
COLS = 8
ROWS = 4
MAX_ITEMS = COLS * ROWS
START_X = 50
START_Y = 115
COVER_W = 205
COVER_H = 220
GAP_X = 22
GAP_Y = 20


class WonderWallWindow(xbmcgui.WindowXMLDialog):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.db = MediaDatabase()
        self.items = []
        self.controls_map = {}  # item_id -> {'control': ControlButton, 'x': int, 'y': int}
        self.current_filter = {}

    def onInit(self):
        # Beim ersten Start prüfen, ob DB leer ist -> Verzeichnisse scannen
        self.items = self.db.get_filtered_items()
        if not self.items:
            self._prompt_and_scan()
            self.items = self.db.get_filtered_items()

        self.build_wall(animate=False)

    def _prompt_and_scan(self):
        dialog = xbmcgui.Dialog()
        folder = dialog.browse(0, 'Medienverzeichnis zum Scannen wählen', 'files')
        if folder:
            p_dialog = xbmcgui.DialogProgress()
            p_dialog.create('Wonderwall Scanner', 'Scanne Medien und Metadaten...')
            scan_directories([folder], self.db)
            p_dialog.close()

    def _get_grid_coords(self, index):
        col = index % COLS
        row = index // COLS
        x = START_X + col * (COVER_W + GAP_X)
        y = START_Y + row * (COVER_H + GAP_Y)
        return x, y

    def build_wall(self, animate=True):
        visible_items = self.items[:MAX_ITEMS]
        visible_ids = {item['id'] for item in visible_items}

        # Nicht mehr sichtbare Controls ausblenden/entfernen
        for item_id in list(self.controls_map.keys()):
            if item_id not in visible_ids:
                self.removeControl(self.controls_map[item_id]['control'])
                del self.controls_map[item_id]

        # Controls positionieren oder neu anlegen
        for idx, item in enumerate(visible_items):
            target_x, target_y = self._get_grid_coords(idx)
            item_id = item['id']
            cover = item['cover_path'] if item['cover_path'] else 'DefaultVideo.png'

            if item_id in self.controls_map:
                # Existierendes Cover: Position aktualisieren und Flug-Animation starten
                entry = self.controls_map[item_id]
                ctrl = entry['control']
                old_x, old_y = entry['x'], entry['y']

                if animate and (old_x != target_x or old_y != target_y):
                    dx = old_x - target_x
                    dy = old_y - target_y
                    ctrl.setPosition(target_x, target_y)
                    # Slide von der alten relativen Position (dx, dy) zur neuen Zielposition (0, 0)
                    ctrl.setAnimations([
                        ('conditional',
                         f'effect=slide start={dx},{dy} end=0,0 time=650 tween=cubic easing=out condition=true')
                    ])
                else:
                    ctrl.setPosition(target_x, target_y)

                entry['x'] = target_x
                entry['y'] = target_y
            else:
                # Neues Cover erzeugen
                ctrl = xbmcgui.ControlButton(
                    target_x, target_y, COVER_W, COVER_H,
                    label='',
                    focusTexture=cover,
                    noFocusTexture=cover
                )
                self.addControl(ctrl)
                if animate:
                    ctrl.setAnimations([
                        ('conditional', 'effect=fade start=0 end=100 time=500 condition=true')
                    ])
                self.controls_map[item_id] = {
                    'control': ctrl,
                    'x': target_x,
                    'y': target_y
                }

        # Navigation (Steuerkreuz / Tastatur) zwischen den Covern verknüpfen
        self._wire_navigation(visible_items)

        if visible_items:
            first_ctrl = self.controls_map[visible_items[0]['id']]['control']
            self.setFocus(first_ctrl)
            self._update_header(visible_items[0])

    def _wire_navigation(self, visible_items):
        count = len(visible_items)
        for idx, item in enumerate(visible_items):
            ctrl = self.controls_map[item['id']]['control']
            left = self.controls_map[visible_items[(idx - 1) % count]['id']]['control']
            right = self.controls_map[visible_items[(idx + 1) % count]['id']]['control']
            up = self.controls_map[visible_items[(idx - COLS) % count]['id']]['control']
            down = self.controls_map[visible_items[(idx + COLS) % count]['id']]['control']
            ctrl.setNavigation(up, down, left, right)

    def _update_header(self, item):
        header = self.getControl(10)
        info = f"{item['title']} ({item['year']})  |  {item['artist_director']}  |  {item['genre']}  [{item['format']}]"
        header.setLabel(info)

    def onFocus(self, controlId):
        for item in self.items[:MAX_ITEMS]:
            entry = self.controls_map.get(item['id'])
            if entry and entry['control'].getId() == controlId:
                self._update_header(item)
                break

    def onClick(self, controlId):
        selected_item = None
        for item in self.items[:MAX_ITEMS]:
            entry = self.controls_map.get(item['id'])
            if entry and entry['control'].getId() == controlId:
                selected_item = item
                break

        if not selected_item:
            return

        # Auswahlmenü beim Klick auf ein Cover
        dialog = xbmcgui.Dialog()
        choice = dialog.select(
            selected_item['title'],
            [
                '▶ Jetzt abspielen',
                '✨ Ähnliche Medien finden (Kaleidoskop-Sortierung)',
                '🔍 Nach Kriterien filtern (Genre, Künstler, Format)',
                '📂 Neues Verzeichnis scannen'
            ]
        )

        if choice == 0:
            self.close()
            xbmc.Player().play(selected_item['filepath'])

        elif choice == 1:
            # Ähnlichkeits-Sortierung anwenden und Cover über den Bildschirm fliegen lassen
            self.items = sort_by_similarity(selected_item, self.items)
            self.build_wall(animate=True)

        elif choice == 2:
            self._open_filter_menu()

        elif choice == 3:
            self._prompt_and_scan()
            self.items = self.db.get_filtered_items(**self.current_filter)
            self.build_wall(animate=True)

    def _open_filter_menu(self):
        dialog = xbmcgui.Dialog()
        filter_type = dialog.select(
            'Filterkriterium wählen',
            ['Alle anzeigen', 'Nur Filme', 'Nur Musik', 'Nach Genre filtern', 'Nach Künstler/Regisseur filtern', 'Nach Format filtern (MKV, FLAC, MP3...)']
        )

        if filter_type == 0:
            self.current_filter = {}
        elif filter_type == 1:
            self.current_filter = {'media_type': 'movie'}
        elif filter_type == 2:
            self.current_filter = {'media_type': 'music'}
        elif filter_type == 3:
            val = dialog.input('Genre eingeben (z.B. Action, Sci-Fi, Rock):')
            if val:
                self.current_filter['genre'] = val
        elif filter_type == 4:
            val = dialog.input('Künstler oder Regisseur eingeben:')
            if val:
                self.current_filter['artist'] = val
        elif filter_type == 5:
            val = dialog.input('Format eingeben (z.B. MKV, MP4, FLAC):')
            if val:
                self.current_filter['fmt'] = val

        self.items = self.db.get_filtered_items(**self.current_filter)
        self.build_wall(animate=True)

    def onAction(self, action):
        # Kontextmenü-Taste (C oder Rechtsklick) öffnet direkt das Filtermenü
        if action.getId() in [xbmcgui.ACTION_CONTEXT_MENU, xbmcgui.ACTION_MOUSE_RIGHT_CLICK]:
            self._open_filter_menu()
        else:
            super().onAction(action)


if __name__ == '__main__':
    ui = WonderWallWindow('wonderwall.xml', ADDON_PATH, 'Default', '1080')
    ui.doModal()
    ui.close()
    del ui
