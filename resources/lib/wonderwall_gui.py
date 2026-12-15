import xbmc
import xbmcgui
import xbmcaddon
from resources.lib.database import MediaDatabase
from resources.lib.scanner import MediaScanner

ADDON = xbmcaddon.Addon()

# Grid-Layout Konstanten (1080p Koordinatenraum)
COLS = 7
ROWS = 3
START_X = 55
START_Y = 145
GAP_X = 25
GAP_Y = 25
COVER_W = 235
COVER_H = 285


class WonderWallWindow(xbmcgui.WindowXML):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.db = MediaDatabase()
        self.scanner = MediaScanner(self.db)

        # Aktive Filter
        self.filter_type = None
        self.filter_genre = None
        self.filter_artist = None
        self.filter_format = None

        # Verwaltet aktive Controls: {media_id: {'control': ControlButton, 'x': int, 'y': int, 'data': dict}}
        self.cover_widgets = {}
        self.items = []

    def onInit(self):
        self.reload_wall(animate=False)

    def _get_grid_coords(self, index):
        col = index % COLS
        row = index // COLS
        x = START_X + col * (COVER_W + GAP_X)
        y = START_Y + row * (COVER_H + GAP_Y)
        return x, y

    def reload_wall(self, animate=False):
        self.items = self.db.get_filtered_media(
            media_type=self.filter_type,
            genre=self.filter_genre,
            artist=self.filter_artist,
            fmt=self.filter_format
        )
        self.render_grid(self.items, animate=animate)

    def render_grid(self, ordered_items, animate=True):
        visible_items = ordered_items[:COLS * ROWS]
        visible_ids = {item['id'] for item in visible_items}

        # Nicht mehr sichtbare Controls entfernen
        to_remove = [mid for mid in self.cover_widgets if mid not in visible_ids]
        for mid in to_remove:
            self.removeControl(self.cover_widgets[mid]['control'])
            del self.cover_widgets[mid]

        # Sichtbare Cover neu anordnen oder erstellen
        for idx, item in enumerate(visible_items):
            target_x, target_y = self._get_grid_coords(idx)
            mid = item['id']

            if mid in self.cover_widgets:
                widget = self.cover_widgets[mid]
                ctrl = widget['control']
                old_x, old_y = widget['x'], widget['y']

                # Neue Zielposition setzen
                ctrl.setPosition(target_x, target_y)

                # Kaleidescape-Fluganimation von alter Position zu neuer Position
                if animate and (old_x != target_x or old_y != target_y):
                    dx = old_x - target_x
                    dy = old_y - target_y
                    # Gestaffelte Verzögerung (Staggering) für organischen Schwarm-Effekt
                    delay = (idx % COLS) * 25
                    anim = (
                        f"effect=slide start={dx},{dy} end=0,0 "
                        f"time=650 delay={delay} tween=cubic easing=out"
                    )
                    ctrl.setAnimations([('conditional', anim, 'true')])

                widget['x'] = target_x
                widget['y'] = target_y
                widget['data'] = item
            else:
                # Neues Cover-Control erzeugen
                ctrl = xbmcgui.ControlButton(
                    target_x, target_y, COVER_W, COVER_H,
                    label="",
                    focusTexture=item['cover_path'],
                    noFocusTexture=item['cover_path']
                )
                self.addControl(ctrl)
                if animate:
                    ctrl.setAnimations([
                        ('conditional', 'effect=zoom start=40 end=100 center=auto time=450 tween=back easing=out', 'true')
                    ])

                self.cover_widgets[mid] = {
                    'control': ctrl,
                    'x': target_x,
                    'y': target_y,
                    'data': item
                }

        # Navigation (Steuerkreuz / Tastatur) zwischen den Covern verknüpfen
        self._wire_navigation(visible_items)

        if visible_items:
            first_ctrl = self.cover_widgets[visible_items[0]['id']]['control']
            self.setFocus(first_ctrl)
            self._update_info_label(visible_items[0])

    def _wire_navigation(self, visible_items):
        total = len(visible_items)
        for idx, item in enumerate(visible_items):
            ctrl = self.cover_widgets[item['id']]['control']
            if idx > 0:
                ctrl.controlLeft(self.cover_widgets[visible_items[idx - 1]['id']]['control'])
            if idx + 1 < total:
                ctrl.controlRight(self.cover_widgets[visible_items[idx + 1]['id']]['control'])
            if idx - COLS >= 0:
                ctrl.controlUp(self.cover_widgets[visible_items[idx - COLS]['id']]['control'])
            else:
                ctrl.controlUp(self.getControl(101))  # Zurück zur Filterleiste
            if idx + COLS < total:
                ctrl.controlDown(self.cover_widgets[visible_items[idx + COLS]['id']]['control'])

    def onFocus(self, controlId):
        for widget in self.cover_widgets.values():
            if widget['control'].getId() == controlId:
                self._update_info_label(widget['data'])
                break

    def _update_info_label(self, item):
        info = f"[B]{item['title']}[/B] ({item['year'] or 'N/A'})  |  {item['artist_director']}  |  Genre: {item['genre']}  |  Format: {item['format_codec']}"
        self.getControl(200).setLabel(info)

    def onClick(self, controlId):
        # Filter-Buttons oben
        if controlId == 101:
            self._select_type_filter()
            return
        elif controlId == 102:
            self._select_db_filter('genre', 102, "Genre")
            return
        elif controlId == 103:
            self._select_db_filter('artist_director', 103, "Künstler/Regie")
            return
        elif controlId == 104:
            self._select_db_filter('format_codec', 104, "Format")
            return
        elif controlId == 105:
            self._run_scan()
            return

        # Klick auf ein Cover in der Wall
        for widget in self.cover_widgets.values():
            if widget['control'].getId() == controlId:
                self._handle_cover_action(widget['data'])
                break

    def _handle_cover_action(self, item):
        dialog = xbmcgui.Dialog()
        choice = dialog.select(
            f"{item['title']}",
            [
                "▶ Jetzt abspielen",
                "✨ Ähnliche Titel
