import xbmc
import xbmcgui
import xbmcaddon
from resources.lib.database import MediaDatabase
from resources.lib.scanner import add_source_dialog
from resources.lib.scanner import scan_directories
from resources.lib.scanner import rescan_sources
from resources.lib.similarity import sort_by_similarity

ADDON = xbmcaddon.Addon()
ADDON_PATH = ADDON.getAddonInfo('path')

COLS = 8
ROWS = 4
MAX_ITEMS = COLS * ROWS
START_X = 50
START_Y = 145
COVER_W = 205
COVER_H = 195
GAP_X = 22
GAP_Y = 16
BORDER_THICKNESS = 5
BORDER_COLOR = 'FF00D4FF'

xbmc.log('Initializing WonderWallWindow', xbmc.LOGINFO)


class WonderWallWindow(xbmcgui.WindowXMLDialog):
    def __init__(self, *args, **kwargs):
        xbmc.log('__init__ called', xbmc.LOGINFO)
        super().__init__(*args, **kwargs)
        self.db = MediaDatabase()
        self.items = []
        self.current_page = 0
        self.controls_map = {}
        self.id_to_item = {}
        self.current_filter = {}
        self.border_bars = {}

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

    def _hide_focus_frame(self):
        for bar in self.border_bars.values():
            bar.setVisible(False)

    def _move_focus_frame(self, x, y, w=COVER_W, h=COVER_H):
        if not self.border_bars:
            return
        t = BORDER_THICKNESS
        self.border_bars['top'].setPosition(x - t, y - t)
        self.border_bars['top'].setWidth(w + 2 * t)
        self.border_bars['top'].setHeight(t)

        self.border_bars['bottom'].setPosition(x - t, y + h)
        self.border_bars['bottom'].setWidth(w + 2 * t)
        self.border_bars['bottom'].setHeight(t)

        self.border_bars['left'].setPosition(x - t, y)
        self.border_bars['left'].setWidth(t)
        self.border_bars['left'].setHeight(h)

        self.border_bars['right'].setPosition(x + w, y)
        self.border_bars['right'].setWidth(t)
        self.border_bars['right'].setHeight(h)

        for bar in self.border_bars.values():
            bar.setVisible(True)

    def onInit(self):
        xbmc.log('onInit called', xbmc.LOGINFO)
        self.items = self.db.get_filtered_items()
        xbmc.log('get_filtered_items called: {0}'.format(len(self.items)), xbmc.LOGINFO)
        if not self.items:
            rescan_sources(self.db, prompt_if_empty=True)
            self.items = self.db.get_filtered_items(**self.current_filter)
        self.build_wall(animate=False)

    def _run_rescan(self):
        rescan_sources(self.db, prompt_if_empty=True)
        self.items = self.db.get_filtered_items(**self.current_filter)
        self.current_page = 0
        self.build_wall(animate=True)

    def _add_and_scan_source(self):
        updated = add_source_dialog()
        if updated:
            rescan_sources(self.db, prompt_if_empty=False)
            self.items = self.db.get_filtered_items(**self.current_filter)
            self.current_page = 0
            self.build_wall(animate=True)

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
        xbmc.log('build_wall called', xbmc.LOGINFO)
        visible_items, page_count = self._get_visible_items()
        visible_ids = {item['id'] for item in visible_items}
        self.id_to_item = {}

        for item_id in list(self.controls_map.keys()):
            if item_id not in visible_ids:
                self.removeControl(self.controls_map[item_id]['control'])
                del self.controls_map[item_id]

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

        self._destroy_border_bars()
        self._create_border_bars()
        self._wire_navigation(visible_items)
        self.getControl(200).setLabel(
            f"Seite {self.current_page + 1}/{page_count} | PgUp/PgDn: weitere Cover | "
            "Cursor: Wall | OK: Ähnliche sortieren | Play: Abspielen | C: Menü"
        )

        xbmc.log(
            f"[WonderWall] items={len(self.items)}, visible={len(visible_items)}",
            xbmc.LOGINFO
        )

        if visible_items:
            first_entry = self.controls_map[visible_items[0]['id']]
            first_ctrl = first_entry['control']
            self.setFocus(first_ctrl)
            self._update_header(visible_items[0])
            self._move_focus_frame(first_entry['x'], first_entry['y'])
        else:
            self._hide_focus_frame()

    def _get_visible_items(self):
        page_count = max(1, (len(self.items) + MAX_ITEMS - 1) // MAX_ITEMS)
        self.current_page = min(max(self.current_page, 0), page_count - 1)
        first_item = self.current_page * MAX_ITEMS
        return self.items[first_item:first_item + MAX_ITEMS], page_count

    def _change_page(self, offset):
        page_count = max(1, (len(self.items) + MAX_ITEMS - 1) // MAX_ITEMS)
        new_page = min(max(self.current_page + offset, 0), page_count - 1)
        if new_page != self.current_page:
            self.current_page = new_page
            self.build_wall(animate=False)

    def _wire_navigation(self, visible_items):
        count = len(visible_items)
        if count == 0:
            return

        for idx, item in enumerate(visible_items):
            ctrl = self.controls_map[item['id']]['control']

            left_idx = (idx - 1) % count
            right_idx = (idx + 1) % count

            up_idx = idx - COLS
            if up_idx >= 0:
                up_ctrl = self.controls_map[visible_items[up_idx]['id']]['control']
            else:
                last_row_idx = ((count - 1) // COLS) * COLS + (idx % COLS)
                if last_row_idx >= count:
                    last_row_idx -= COLS
                up_ctrl = self.controls_map[visible_items[max(0, last_row_idx)]['id']]['control']

            down_idx = idx + COLS
            if down_idx < count:
                down_ctrl = self.controls_map[visible_items[down_idx]['id']]['control']
            else:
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
        info = f"{item['title']} ({item['year']})  |  {item['artist_director']}  |  {item['genre']}"
        header.setLabel(info)

    def onFocus(self, controlId):
        item = self.id_to_item.get(controlId)
        self.focused_item = item
        xbmc.log(f"onFocus id={controlId} mapped={controlId in self.id_to_item}", xbmc.LOGINFO)
        if item:
            self._update_header(item)
            entry = self.controls_map.get(item['id'])
            if entry:
                self._move_focus_frame(entry['x'], entry['y'])
        else:
            self._hide_focus_frame()

    def onClick(self, controlId):
        if controlId == 105:
            rescan_sources(self.db, prompt_if_empty=True)
            self.items = self.db.get_filtered_items(**self.current_filter)
            self.current_page = 0
            self.build_wall(animate=True)
            return

        if controlId in (101, 102, 103, 104):
            self._open_filter_menu()
            return

        selected_item = self.id_to_item.get(controlId)
        if not selected_item:
            return

        dialog = xbmcgui.Dialog()
        choice = dialog.select(
            selected_item['title'],
            [
                '▶ Jetzt abspielen',
                '✨ Ähnliche Medien finden (Kaleidoskop-Sortierung)',
                '🔍 Nach Kriterien filtern (Genre, Künstler)',
                '📂 Neues Verzeichnis scannen'
            ]
        )

        if choice == 0:
            self.close()
            xbmc.Player().play(selected_item['filepath'])
        elif choice == 1:
            self.items = sort_by_similarity(selected_item, self.items)
            self.current_page = 0
            self.build_wall(animate=True)
        elif choice == 2:
            self._open_filter_menu()
        elif choice == 3:
            self._prompt_and_scan()
            self.items = self.db.get_filtered_items(**self.current_filter)
            self.current_page = 0
            self.build_wall(animate=True)

    def _open_filter_menu(self):
        dialog = xbmcgui.Dialog()
        filter_type = dialog.select(
            'Filterkriterium wählen',
            [
                'Alle anzeigen',
                'Nach Genre filtern',
                'Nach Künstler/Regisseur filtern',
            ]
        )

        if filter_type == 0:
            self.current_filter = {}
        elif filter_type == 1:
            val = dialog.input('Genre eingeben (z.B. Action, Sci-Fi, Rock):')
            if val:
                self.current_filter['genre'] = val
        elif filter_type == 2:
            val = dialog.input('Künstler oder Regisseur eingeben:')
            if val:
                self.current_filter['artist'] = val

        self.items = self.db.get_filtered_items(**self.current_filter)
        self.current_page = 0
        self.build_wall(animate=True)


    def _get_focused_item(self, controlId=None):
        if controlId is not None and controlId in self.id_to_item:
            return self.id_to_item[controlId]
        return getattr(self, 'focused_item', None)

    def _play_item(self, item):
        if item and item.get('filepath'):
            self.close()
            xbmc.Player().play(item['filepath'])

    def _sort_around_item(self, target_item):
        if not target_item:
            return
        page_start = self.current_page * MAX_ITEMS
        page_items = self.items[page_start:page_start + MAX_ITEMS]
        clicked_idx = next(
            (i for i, it in enumerate(page_items) if it['id'] == target_item['id']),
            0
        )
        arranged_page = self._arrange_around_anchor(target_item, page_items, clicked_idx)
        self.items = (
            self.items[:page_start]
            + arranged_page
            + self.items[page_start + len(page_items):]
        )
        self.build_wall(animate=True)

    def _open_sort_menu(self, anchor_item=None):
        dialog = xbmcgui.Dialog()
        options = [
            'Ähnlichkeit (um aktuelles Element)',
            'Titel (A–Z)',
            'Jahr (neueste zuerst)',
            'Standard-Reihenfolge (Datenbank)'
        ]
        choice = dialog.select('Sortierung wählen', options)
        if choice == 0 and anchor_item:
            self._sort_around_item(anchor_item)
        elif choice == 1:
            self.items = sorted(self.items, key=lambda x: (x.get('title') or '').lower())
            self.current_page = 0
            self.build_wall(animate=True)
        elif choice == 2:
            self.items = sorted(self.items, key=lambda x: x.get('year') or 0, reverse=True)
            self.current_page = 0
            self.build_wall(animate=True)
        elif choice == 3:
            self.items = self.db.get_filtered_items(**self.current_filter)
            self.current_page = 0
            self.build_wall(animate=True)

    def _open_context_menu(self):
        item = self._get_focused_item()
        dialog = xbmcgui.Dialog()
        entries = [
            '✨ Nach Ähnlichkeit umsortieren',
            '🔀 Andere Sortierung wählen',
            '🔍 Filter setzen',
            '📂 Verzeichnisse scannen',
            '▶ Film abspielen'
        ]
        choice = dialog.select(item['title'] if item else 'Wonderwall Menü', entries)
        if choice == 0 and item:
            self._sort_around_item(item)
        elif choice == 1:
            self._open_sort_menu(anchor_item=item)
        elif choice == 2:
            self._open_filter_menu()
        elif choice == 3:
            self._run_rescan()
            self.items = self.db.get_filtered_items(**self.current_filter)
            self.current_page = 0
            self.build_wall(animate=True)
        elif choice == 4 and item:
            self._play_item(item)

    def onAction(self, action):
        action_id = action.getId()
        play_actions = {xbmcgui.ACTION_PLAYER_PLAY}
        if hasattr(xbmcgui, 'ACTION_PLAYER_PLAYPAUSE'):
            play_actions.add(xbmcgui.ACTION_PLAYER_PLAYPAUSE)

        if action_id == xbmcgui.ACTION_PAGE_UP:
            self._change_page(-1)
        elif action_id == xbmcgui.ACTION_PAGE_DOWN:
            self._change_page(1)
        elif action_id in (xbmcgui.ACTION_CONTEXT_MENU, xbmcgui.ACTION_MOUSE_RIGHT_CLICK):
            self._open_context_menu()
        elif action_id in play_actions:
            self._play_item(self._get_focused_item())
        else:
            super().onAction(action)


    def _arrange_around_anchor(self, anchor_item, all_items, anchor_idx):
        sorted_all = sort_by_similarity(anchor_item, all_items)
        others = [it for it in sorted_all if it['id'] != anchor_item['id']]

        limit = min(MAX_ITEMS, len(sorted_all))
        if limit == 0:
            return []

        safe_anchor = max(0, min(anchor_idx, limit - 1))
        anchor_col = safe_anchor % COLS
        anchor_row = safe_anchor // COLS

        # Positionen (außer dem Anker) nach Manhattan-Distanz zum Anker sortieren:
        # nächste Plätze -> höchste Ähnlichkeit, weiter entfernte Plätze -> geringere Ähnlichkeit
        other_indices = [i for i in range(limit) if i != safe_anchor]
        other_indices.sort(
            key=lambda i: (
                abs((i % COLS) - anchor_col) + abs((i // COLS) - anchor_row),
                i // COLS,
                i % COLS
            )
        )

        result = [None] * limit
        result[safe_anchor] = anchor_item

        other_iter = iter(others)
        for pos_idx in other_indices:
            nxt = next(other_iter, None)
            if nxt is not None:
                result[pos_idx] = nxt

        return [it for it in result if it is not None]



if __name__ == '__main__':
    ui = WonderWallWindow('wonderwall.xml', ADDON_PATH, 'default', '1080p')
    try:
        xbmc.log('doModal ...', xbmc.LOGINFO)
        ui.doModal()
    finally:
        ui.close()
        del ui
