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
BORDER_THICKNESS = 8
BORDER_COLOR = 'FFFFFFFF'
FOCUS_ZOOM_PERCENT = 108
COVER_FOCUS_ANIMATIONS = [
    (
        'focus',
        f'effect=zoom start=100 end={FOCUS_ZOOM_PERCENT} '
        'center=auto time=150 tween=cubic easing=out'
    ),
    (
        'unfocus',
        f'effect=zoom start={FOCUS_ZOOM_PERCENT} end=100 '
        'center=auto time=150 tween=cubic easing=out'
    ),
]

xbmc.log('Initializing WonderWallWindow', xbmc.LOGINFO)


class WonderWallWindow(xbmcgui.WindowXMLDialog):
    def __init__(self, *args, **kwargs):
        xbmc.log('__init__ called', xbmc.LOGINFO)
        super().__init__(*args, **kwargs)
        self.db = MediaDatabase()
        self.items = []
        self.current_row = 0
        self.controls_map = {}
        self.id_to_item = {}
        self.current_filter = {}
        self.focus_backing = None
        self.scrollbar_focused = False
        self.focus_changed_since_action = False
        self.scroll_focus_item_id = None
        self.side_menu_open = False
        self.side_menu_return_item = None

    def _create_focus_backing(self):
        if self.focus_backing is not None:
            return
        white = 'special://xbmc/media/white.png'
        self.focus_backing = xbmcgui.ControlImage(
            0, 0,
            COVER_W + COVER_W * (FOCUS_ZOOM_PERCENT - 100) // 100
            + 2 * BORDER_THICKNESS,
            COVER_H + COVER_H * (FOCUS_ZOOM_PERCENT - 100) // 100
            + 2 * BORDER_THICKNESS,
            white,
            colorDiffuse=BORDER_COLOR
        )
        self.focus_backing.setVisible(False)
        self.addControl(self.focus_backing)

    def _hide_focus_frame(self):
        if self.focus_backing is not None:
            self.focus_backing.setVisible(False)

    def _move_focus_frame(self, x, y, w=COVER_W, h=COVER_H):
        if self.focus_backing is None:
            return
        t = BORDER_THICKNESS
        frame_width = w + w * (FOCUS_ZOOM_PERCENT - 100) // 100 + 2 * t
        frame_height = h + h * (FOCUS_ZOOM_PERCENT - 100) // 100 + 2 * t
        frame_x = x - (frame_width - w) // 2
        frame_y = y - (frame_height - h) // 2
        self.focus_backing.setPosition(frame_x, frame_y)
        self.focus_backing.setWidth(frame_width)
        self.focus_backing.setHeight(frame_height)
        self.focus_backing.setVisible(True)

    def onInit(self):
        xbmc.log('onInit called', xbmc.LOGINFO)
        self.items = self.db.get_filtered_items()
        xbmc.log('get_filtered_items called: {0}'.format(len(self.items)), xbmc.LOGINFO)
        if not self.items:
            rescan_sources(self.db, prompt_if_empty=True)
            self.items = self.db.get_filtered_items(**self.current_filter)
        self._update_filter_button_labels()
        self.build_wall(animate=False)

    def _run_rescan(self):
        rescan_sources(self.db, prompt_if_empty=True)
        self.items = self.db.get_filtered_items(**self.current_filter)
        self.current_row = 0
        self.build_wall(animate=True)
        if self.side_menu_open:
            self._close_side_menu()

    def _add_and_scan_source(self):
        updated = add_source_dialog()
        if updated:
            rescan_sources(self.db, prompt_if_empty=False)
            self.items = self.db.get_filtered_items(**self.current_filter)
            self.current_row = 0
            self.build_wall(animate=True)

    def _apply_current_filter(self):
        self.items = self.db.get_filtered_items(**self.current_filter)
        self.current_row = 0
        self._update_filter_button_labels()
        self.build_wall(animate=True)
        if self.side_menu_open:
            self._close_side_menu()

    def _update_filter_button_labels(self):
        media_type = self.current_filter.get('media_type')
        type_label = {'movie': 'Filme', 'music': 'Musik'}.get(media_type, 'Alle')
        self.getControl(101).setLabel(f'Typ: {type_label}')
        self.getControl(102).setLabel(f"Genre: {self.current_filter.get('genre') or 'Alle'}")
        self.getControl(103).setLabel(
            f"Künstler/Regie: {self.current_filter.get('artist') or 'Alle'}"
        )

    def _select_media_type_filter(self):
        dialog = xbmcgui.Dialog()
        choice = dialog.select('Typ filtern', ['Alle anzeigen', 'Nur Filme', 'Nur Musik'])
        if choice < 0:
            return
        if choice == 0:
            self.current_filter.pop('media_type', None)
        else:
            self.current_filter['media_type'] = 'movie' if choice == 1 else 'music'
        self._apply_current_filter()

    def _select_genre_filter(self):
        dialog = xbmcgui.Dialog()
        choice = dialog.select('Genre filtern', ['Alle anzeigen', 'Genre eingeben'])
        if choice == 0:
            self.current_filter.pop('genre', None)
        elif choice == 1:
            genre = dialog.input('Genre eingeben')
            if not genre:
                return
            self.current_filter['genre'] = genre
        else:
            return
        self._apply_current_filter()

    def _select_artist_filter(self):
        dialog = xbmcgui.Dialog()
        choice = dialog.select(
            'Künstler/Regie filtern',
            ['Alle anzeigen', 'Künstler oder Regisseur eingeben']
        )
        if choice == 0:
            self.current_filter.pop('artist', None)
        elif choice == 1:
            artist = dialog.input('Künstler oder Regisseur eingeben')
            if not artist:
                return
            self.current_filter['artist'] = artist
        else:
            return
        self._apply_current_filter()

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

    def build_wall(self, animate=True, focus_item_id=None, scroll_direction=None):
        xbmc.log('build_wall called', xbmc.LOGINFO)
        visible_items, scroll_position_count = self._get_visible_items()
        visible_ids = {item['id'] for item in visible_items}
        self.id_to_item = {}
        scrollbar = self.getControl(400)
        scrollbar.setVisible(scroll_position_count > 1)
        if scroll_position_count > 1:
            scrollbar.setInt(self.current_row + 1, 1, 1, scroll_position_count)
        self._create_focus_backing()

        for item_id in list(self.controls_map.keys()):
            if item_id not in visible_ids:
                self.removeControl(self.controls_map[item_id]['control'])
                del self.controls_map[item_id]

        for idx, item in enumerate(visible_items):
            target_x, target_y = self._get_grid_coords(idx)
            row = idx // COLS
            if scroll_direction is None:
                delay = 0
            elif scroll_direction < 0:
                delay = (ROWS - 1 - row) * 80
            else:
                delay = row * 80
            delay_effect = f' delay={delay}' if delay else ''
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
                    animations = COVER_FOCUS_ANIMATIONS + [
                        ('conditional',
                         f'effect=slide start={dx},{dy} end=0,0 time=650{delay_effect} '
                         'tween=cubic easing=out condition=true')
                    ]
                else:
                    ctrl.setPosition(target_x, target_y)
                    animations = list(COVER_FOCUS_ANIMATIONS)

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
                animations = list(COVER_FOCUS_ANIMATIONS)
                if animate:
                    animations.append(
                        (
                            'conditional',
                            f'effect=fade start=0 end=100 time=500{delay_effect} condition=true'
                        )
                    )
                self.controls_map[item_id] = {
                    'control': ctrl,
                    'x': target_x,
                    'y': target_y,
                    'item': item
                }

            ctrl.setAnimations(animations)
            self.id_to_item[self.controls_map[item_id]['control'].getId()] = item

        self._wire_navigation(visible_items, scroll_position_count)
        first_item = self.current_row * COLS
        last_item = first_item + len(visible_items)
        range_label = (
            f"Cover {first_item + 1}-{last_item}/{len(self.items)}"
            if visible_items else 'Keine Cover'
        )
        self.getControl(200).setLabel(
            f"{range_label} | Links am Rand: Menü | Mausrad/PgUp/PgDn: eine Zeile | "
            "Scrollbar: Position | Cursor: Wall | OK: Ähnliche sortieren | Play: Abspielen"
        )

        xbmc.log(
            f"[WonderWall] items={len(self.items)}, visible={len(visible_items)}, "
            f"row={self.current_row + 1}, first={first_item + 1}",
            xbmc.LOGINFO
        )

        if visible_items:
            focused_item = next(
                (item for item in visible_items if item['id'] == focus_item_id),
                visible_items[0]
            )
            focused_entry = self.controls_map[focused_item['id']]
            keep_current_focus = (
                focus_item_id is not None
                and self.focused_item is not None
                and focus_item_id == self.focused_item.get('id')
            )
            if self.scrollbar_focused and scroll_position_count > 1:
                self.setFocus(scrollbar)
            elif not keep_current_focus:
                self.setFocus(focused_entry['control'])
            self.focused_item = focused_item
            self._update_header(focused_item)
            self._move_focus_frame(focused_entry['x'], focused_entry['y'])
        else:
            self._hide_focus_frame()

    def _get_visible_items(self):
        max_start = max(0, len(self.items) - MAX_ITEMS)
        max_row = (max_start + COLS - 1) // COLS
        scroll_position_count = max_row + 1
        self.current_row = min(max(self.current_row, 0), max_row)
        first_item = self.current_row * COLS
        return self.items[first_item:first_item + MAX_ITEMS], scroll_position_count

    def _change_row(self, offset, focus_item_id=None, wrap=False):
        _, scroll_position_count = self._get_visible_items()
        if wrap and scroll_position_count > 1:
            new_row = (self.current_row + offset) % scroll_position_count
        else:
            new_row = min(max(self.current_row + offset, 0), scroll_position_count - 1)
        if new_row != self.current_row:
            self.current_row = new_row
            self.build_wall(
                animate=wrap,
                focus_item_id=focus_item_id,
                scroll_direction=offset if wrap else None
            )

    def _wire_navigation(self, visible_items, scroll_position_count):
        count = len(visible_items)
        if count == 0:
            return

        for idx, item in enumerate(visible_items):
            ctrl = self.controls_map[item['id']]['control']

            row_start = (idx // COLS) * COLS
            row_end = min(row_start + COLS, count)
            left_idx = idx - 1 if idx > row_start else idx
            right_idx = idx + 1 if idx + 1 < row_end else idx

            up_idx = idx - COLS
            if up_idx >= 0:
                up_ctrl = self.controls_map[visible_items[up_idx]['id']]['control']
            elif scroll_position_count > 1:
                up_ctrl = ctrl
            else:
                last_row_idx = ((count - 1) // COLS) * COLS + (idx % COLS)
                if last_row_idx >= count:
                    last_row_idx -= COLS
                up_ctrl = self.controls_map[visible_items[max(0, last_row_idx)]['id']]['control']

            down_idx = idx + COLS
            if down_idx < count:
                down_ctrl = self.controls_map[visible_items[down_idx]['id']]['control']
            elif scroll_position_count > 1:
                down_ctrl = ctrl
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
        is_scroll_focus = (
            item is not None
            and item['id'] == self.scroll_focus_item_id
        )
        self.scroll_focus_item_id = None
        self.focus_changed_since_action = not is_scroll_focus
        self.scrollbar_focused = controlId == 400
        xbmc.log(f"onFocus id={controlId} mapped={controlId in self.id_to_item}", xbmc.LOGINFO)
        if item:
            self.focused_item = item
            self._update_header(item)
            entry = self.controls_map.get(item['id'])
            if entry:
                self._move_focus_frame(entry['x'], entry['y'])
        elif controlId in (400, 107):
            return
        else:
            self.focused_item = None
            self._hide_focus_frame()

    def _sync_scrollbar(self):
        _, scroll_position_count = self._get_visible_items()
        target_row = min(max(self.getControl(400).getInt() - 1, 0), scroll_position_count - 1)
        if target_row != self.current_row:
            self.current_row = target_row
            self.build_wall(animate=False)
            return True
        return False

    def _scroll_from_grid_edge(self, direction):
        focused_item = self._get_focused_item()
        if not focused_item:
            return

        visible_items, scroll_position_count = self._get_visible_items()
        focused_index = next(
            (idx for idx, item in enumerate(visible_items)
             if item['id'] == focused_item['id']),
            None
        )
        if focused_index is None:
            return

        at_edge = (
            focused_index < COLS
            if direction < 0
            else focused_index + COLS >= len(visible_items)
        )
        if not at_edge or scroll_position_count <= 1:
            return

        item_index = self.current_row * COLS + focused_index
        if direction < 0 and self.current_row == 0:
            next_index = (scroll_position_count - 1) * COLS + focused_index % COLS
        elif direction > 0 and self.current_row == scroll_position_count - 1:
            next_index = focused_index % COLS
        else:
            next_index = item_index + direction * COLS
        next_index = min(max(next_index, 0), len(self.items) - 1)
        next_item_id = self.items[next_index]['id']
        self.scroll_focus_item_id = next_item_id
        self._change_row(
            direction,
            focus_item_id=next_item_id,
            wrap=True
        )
        self.focus_changed_since_action = False

    def onClick(self, controlId):
        if controlId == 107:
            self._open_context_menu()
            return

        if controlId == 400:
            self._change_row(self.getControl(400).getInt() - 1 - self.current_row)
            return

        if controlId == 105:
            self._run_rescan()
            return

        if controlId == 101:
            self._select_media_type_filter()
            return

        if controlId == 102:
            self._select_genre_filter()
            return

        if controlId == 103:
            self._select_artist_filter()
            return

        if controlId == 106:
            self._open_sort_menu(anchor_item=self.side_menu_return_item)
            if self.side_menu_open:
                self._close_side_menu()
            return

        if controlId == 310:
            self._close_side_menu()
            return

        selected_item = self.id_to_item.get(controlId)
        if not selected_item:
            return

        self.items = sort_by_similarity(selected_item, self.items)
        self.current_row = 0
        self.build_wall(animate=True, focus_item_id=selected_item['id'])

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
        self.current_row = 0
        self.build_wall(animate=True)


    def _get_focused_item(self, controlId=None):
        if controlId is not None and controlId in self.id_to_item:
            return self.id_to_item[controlId]
        return getattr(self, 'focused_item', None)

    def _play_item(self, item):
        if item and item.get('filepath'):
            xbmc.Player().play(item['filepath'])

    def _sort_around_item(self, target_item):
        if not target_item:
            return
        window_start = self.current_row * COLS
        visible_items = self.items[window_start:window_start + MAX_ITEMS]
        clicked_idx = next(
            (i for i, it in enumerate(visible_items) if it['id'] == target_item['id']),
            0
        )
        arranged_items = self._arrange_around_anchor(target_item, visible_items, clicked_idx)
        self.items = (
            self.items[:window_start]
            + arranged_items
            + self.items[window_start + len(visible_items):]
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
            self.current_row = 0
            self.build_wall(animate=True)
        elif choice == 2:
            self.items = sorted(self.items, key=lambda x: x.get('year') or 0, reverse=True)
            self.current_row = 0
            self.build_wall(animate=True)
        elif choice == 3:
            self.items = self.db.get_filtered_items(**self.current_filter)
            self.current_row = 0
            self.build_wall(animate=True)

    def _open_context_menu(self):
        if self.side_menu_open:
            return
        self.side_menu_return_item = self._get_focused_item()
        self.getControl(300).setVisible(True)
        self.side_menu_open = True
        self.setFocus(self.getControl(101))

    def _close_side_menu(self):
        self.getControl(300).setVisible(False)
        self.side_menu_open = False
        return_item = self.side_menu_return_item
        self.side_menu_return_item = None
        entry = self.controls_map.get(return_item['id']) if return_item else None
        if entry:
            self.setFocus(entry['control'])
            return
        visible_items, _ = self._get_visible_items()
        if visible_items:
            self.setFocus(self.controls_map[visible_items[0]['id']]['control'])

    def onAction(self, action):
        action_id = action.getId()
        focus_changed = self.focus_changed_since_action
        if self.scroll_focus_item_id is not None:
            focused_item = self._get_focused_item()
            if focused_item and focused_item['id'] == self.scroll_focus_item_id:
                focus_changed = False
            else:
                self.scroll_focus_item_id = None
        self.focus_changed_since_action = False
        scrollbar_row_changed = False
        if self.scrollbar_focused:
            scrollbar_row_changed = self._sync_scrollbar()

        play_actions = {xbmcgui.ACTION_PLAYER_PLAY}
        if hasattr(xbmcgui, 'ACTION_PLAYER_PLAYPAUSE'):
            play_actions.add(xbmcgui.ACTION_PLAYER_PLAYPAUSE)

        if action_id == xbmcgui.ACTION_PAGE_UP:
            if not scrollbar_row_changed:
                self._change_row(-1, wrap=True)
        elif action_id == xbmcgui.ACTION_PAGE_DOWN:
            if not scrollbar_row_changed:
                self._change_row(1, wrap=True)
        elif action_id == xbmcgui.ACTION_MOUSE_WHEEL_UP:
            if not scrollbar_row_changed:
                self._change_row(-1, wrap=True)
        elif action_id == xbmcgui.ACTION_MOUSE_WHEEL_DOWN:
            if not scrollbar_row_changed:
                self._change_row(1, wrap=True)
        elif action_id == xbmcgui.ACTION_MOVE_LEFT:
            if not focus_changed and not scrollbar_row_changed and not self.scrollbar_focused:
                focused_item = self._get_focused_item()
                visible_items, _ = self._get_visible_items()
                focused_index = next(
                    (idx for idx, item in enumerate(visible_items)
                     if focused_item and item['id'] == focused_item['id']),
                    None
                )
                if focused_index is not None and focused_index % COLS == 0:
                    self._open_context_menu()
                    return
            super().onAction(action)
        elif action_id == xbmcgui.ACTION_MOVE_UP:
            if not focus_changed and not scrollbar_row_changed and not self.scrollbar_focused:
                self._scroll_from_grid_edge(-1)
        elif action_id == xbmcgui.ACTION_MOVE_DOWN:
            if not focus_changed and not scrollbar_row_changed and not self.scrollbar_focused:
                self._scroll_from_grid_edge(1)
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
