import xbmc
import xbmcgui
import xbmcaddon
from resources.lib.database import MediaDatabase
from resources.lib.scanner import scan_directories
from resources.lib.similarity import sort_by_similarity

ADDON = xbmcaddon.Addon()
ADDON_PATH = ADDON.getAddonInfo('path')

# Grid-Konfiguration für 1920x1080 (unterhalb von Topbar + Label 10 + Label 200)
COLS = 8
ROWS = 4
MAX_ITEMS = COLS * ROWS
START_X = 50
START_Y = 145
COVER_W = 205
COVER_H = 195
GAP_X = 22
GAP_Y = 16
HIGHLIGHT_PAD = 5
BORDER_THICKNESS = 5
BORDER_COLOR = 'FF00D4FF'

class WonderWallWindow(xbmcgui.WindowXML):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.db = MediaDatabase()
        self.items = []
        self.controls_map = {}  # item_id -> {'control': ControlButton, 'x': int, 'y': int, 'item': dict}
        self.id_to_item = {}    # control_id -> item dict
        self.current_filter = {}
        self.border_bars = {}
        self.focus_frame = None

    def _create_border_bars(self):
        if self.border_bars:
            return
        white = 'special://xbmc/media/white.png'
        self.border_bars = {
            'top': xbmcgui.ControlImage(0, 0, 10, BORDER_THICKNESS, white, colorDiffuse=BORDER_COLOR),
            'bottom': xbmcgui.ControlImage(0, 0, 10, BORDER_THICKNESS, white, colorDiffuse=BORDER_COLOR),
            'left': xbmcgui.ControlImage(0, 0, BORDER_THICKNESS, 10, white, colorDiffuse=BORDER_COLOR),
            'right': xbmcgui.ControlImage(0, 0, BORDER_THICKNESS, 10, white, colorDiffuse=BORDER_COLOR),
        }
        for bar in self.border_bars.values():
            bar.setVisible(False)
            self.addControl(bar)

    def _destroy_border_bars(self):
        for bar in self.border_bars.values():
            self.removeControl(bar)
        self.border_bars = {}

    def _move_focus_frame(self, x, y, w=COVER_W, h=COVER_H):
        if not self.border_bars:
            return
        t = BORDER_THICKNESS
        top = self.border_bars['top']
        bottom = self.border_bars['bottom']
        left = self.border_bars['left']
        right = self.border_bars['right']

        top.setPosition(x - t, y - t)
        top.setWidth(w + 2 * t)
        top.setHeight(t)

        bottom.setPosition(x - t, y + h)
        bottom.setWidth(w + 2 * t)
        bottom.setHeight(t)

        left.setPosition(x - t, y)
        left.setWidth(t)
        left.setHeight(h)

        right.setPosition(x + w, y)
        right.setWidth(t)
        right.setHeight(h)

        for bar in self.border_bars.values():
            bar.setVisible(True)

    def onInit(self):
        self._init_focus_frame()

        # Beim ersten Start prüfen, ob DB leer ist -> Verzeichnisse scannen
        self.items = self.db.get_filtered_items()
        if not self.items:
            self._prompt_and_scan()
            self.items = self.db.get_filtered_items()

        self.build_wall(animate=False)

    def _init_focus_frame(self):
        if self.focus_frame is None:
            self.focus_frame = xbmcgui.ControlImage(
                START_X - HIGHLIGHT_PAD,
                START_Y - HIGHLIGHT_PAD,
                COVER_W + 2 * HIGHLIGHT_PAD,
                COVER_H + 2 * HIGHLIGHT_PAD,
                'special://xbmc/media/white.png',
                colorDiffuse='FF00D4FF'
            )
            self.focus_frame.setVisible(False)
            self.addControl(self.focus_frame)

    def _move_focus_frame(self, x, y, w=COVER_W, h=COVER_H):
        if self.focus_frame is None:
            return
        self.focus_frame.setPosition(x - HIGHLIGHT_PAD, y - HIGHLIGHT_PAD)
        self.focus_frame.setWidth(w + 2 * HIGHLIGHT_PAD)
        self.focus_frame.setHeight(h + 2 * HIGHLIGHT_PAD)
        self.focus_frame.setVisible(True)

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
        self.id_to_item = {}

        # Nicht mehr sichtbare Controls entfernen
        for item_id in list(self.controls_map.keys()):
            if item_id not in visible_ids:
                self.removeControl(self.controls_map[item_id]['control'])
                del self.controls_map[item_id]

        # Controls positionieren oder neu anlegen
        for idx, item in enumerate(visible_items):
            target_x, target_y = self._get_grid_coords(idx)
            item_id = item['id']
            cover = item['cover_path'] if item.get('cover_path') else 'DefaultVideo.png'

            if item_id in self.controls_map:
                entry = self.controls_map[item_id]
                ctrl = entry['control']
                old_x, old_y = entry['x'], entry['y']

                if animate and (old_x != target_x or old_y != target_y):
                    dx = old_x - target_x
                    dy = old_y - target_y
                    ctrl.setPosition(target_x, target_y)
                    ctrl.setAnimations([
                        ('conditional',
                         f'effect=slide start={dx},{dy} end=0,0 time=650 tween=cubic easing=out condition=true')
                    ])
                else:
                    ctrl.setPosition(target_x, target_y)

                entry['x'] = target_x
                entry['y'] = target_y
                entry['item'] = item
            else:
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
                    'y': target_y,
                    'item': item
                }

            self.id_to_item[self.controls_map[item_id]['control'].getId()] = item

        # Highlight-Rahmen über die Cover legen (Reihenfolge in Kodi = Z-Order)
        if self.focus_frame is not None:
            self.removeControl(self.focus_frame)
            self.focus_frame = None
            self._init_focus_frame()

        # Navigation zwischen den Covern verknüpfen
        self._wire_navigation(visible_items)

        if visible_items:
            first_entry = self.controls_map[visible_items[0]['id']]
            first_ctrl = first_entry['control']
            self.setFocus(first_ctrl)
            self._update_header(visible_items[0])
            self._move_focus_frame(first_entry['x'], first_entry['y'])
        elif self.focus_frame is not None:
            self.focus_frame.setVisible(False)
        
        xbmc.log(
            f"[WonderWall] items={len(self.items)}, visible={len(visible_items)}, cols={COLS}, rows={ROWS}",
            xbmc.LOGINFO
        )
        self._destroy_border_bars()
        self._create_border_bars()

    def _wire_navigation(self, visible_items):
        count = len(visible_items)
        if count == 0:
            return

        # Optionaler Anschluss nach oben an die Filter-Buttons in wonderwall.xml
        top_bar_target = None
        for top_id in (101, 102, 103, 104, 105):
            try:
                top_bar_target = self.getControl(top_id)
                break
            except RuntimeError:
                continue

        for idx, item in enumerate(visible_items):
            entry = self.controls_map[item['id']]
            ctrl = entry['control']

            left_idx = (idx - 1) % count
            right_idx = (idx + 1) % count

            up_idx = idx - COLS
            if up_idx >= 0:
                up_ctrl = self.controls_map[visible_items[up_idx]['id']]['control']
            elif top_bar_target is not None:
                up_ctrl = top_bar_target
            else:
                # Letzte Zeile derselben Spalte (falls vorhanden)
                last_row_idx = ((count - 1) // COLS) * COLS + (idx % COLS)
                if last_row_idx >= count:
                    last_row_idx -= COLS
                up_ctrl = self.controls_map[visible_items[max(0, last_row_idx)]['id']]['control']

            down_idx = idx + COLS
            if down_idx < count:
                down_ctrl = self.controls_map[visible_items[down_idx]['id']]['control']
            else:
                # Zurück in die oberste Zeile derselben Spalte
                top_idx = idx % COLS
                down_ctrl = self.controls_map[visible_items[top_idx]['id']]['control']

            left_ctrl = self.controls_map[visible_items[left_idx]['id']]['control']
            right_ctrl = self.controls_map[visible_items[right_idx]['id']]['control']
            ctrl.setNavigation(up_ctrl, down_ctrl, left_ctrl, right_ctrl)

    def _update_header(self, item):
        try:
            header = self.getControl(10)
        except RuntimeError:
            return
        info = f"{item['title']} ({item['year']})  |  {item['artist_director']}  |  {item['genre']}  [{item['format']}]"
        header.setLabel(info)

    def onFocus(self, controlId):
        item = self.id_to_item.get(controlId)
        if item:
            self._update_header(item)
            entry = self.controls_map.get(item['id'])
            if entry:
                self._move_focus_frame(entry['x'], entry['y'])

    def onClick(self, controlId):
        selected_item = self.id_to_item.get(controlId)
        if not selected_item:
            return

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
            [
                'Alle anzeigen',
                'Nur Filme',
                'Nur Musik',
                'Nach Genre filtern',
                'Nach Künstler/Regisseur filtern',
                'Nach Format filtern (MKV, FLAC, MP3...)'
            ]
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
        if action.getId() in [xbmcgui.ACTION_CONTEXT_MENU, xbmcgui.ACTION_MOUSE_RIGHT_CLICK]:
            self._open_filter_menu()
        else:
            super().onAction(action)


if __name__ == '__main__':
    ui = WonderWallWindow('wonderwall.xml', ADDON_PATH, 'default', '1080i')
    try:
        ui.doModal()
    finally:
        ui.close()
        del ui
