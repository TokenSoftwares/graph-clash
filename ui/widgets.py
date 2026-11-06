"""Reusable UI widgets: buttons, toggles, sliders, cyclers and a text input."""

from __future__ import annotations

import pygame

from gfx import draw, theme

SOUND_HOOK = None  # set by the App: callable(name)
_clipboard = [""]


def play_sound(name: str) -> None:
    if SOUND_HOOK is not None:
        SOUND_HOOK(name)


class Widget:
    def __init__(self, rect):
        self.rect = pygame.Rect(rect)
        self.visible = True
        self.enabled = True

    def handle_event(self, event) -> bool:
        return False

    def update(self, dt: float) -> None:
        pass

    def draw(self, surf) -> None:
        pass


class Button(Widget):
    STYLES = {
        "primary": theme.BLUE,
        "success": theme.GREEN,
        "danger": theme.RED,
        "accent": theme.PURPLE,
        "warning": theme.YELLOW,
        "ghost": theme.TEXT_DIM,
    }

    def __init__(self, rect, text, on_click=None, style="primary", size=20, icon=None, color=None):
        super().__init__(rect)
        self.text = text
        self.on_click = on_click
        self.style = style
        self.size = size
        self.icon = icon            # optional callable(surf, rect, color)
        self.color = color
        self.hover = 0.0
        self.hovered = False
        self.focused = False
        self.pressed = False

    @property
    def accent(self) -> tuple:
        return self.color or self.STYLES.get(self.style, theme.BLUE)

    def handle_event(self, event) -> bool:
        if not self.visible:
            return False
        if event.type == pygame.MOUSEMOTION:
            was = self.hovered
            self.hovered = self.rect.collidepoint(event.pos)
            if self.hovered and not was and self.enabled:
                play_sound("hover")
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.rect.collidepoint(event.pos):
            if self.enabled:
                self.pressed = True
            else:
                play_sound("error")
            return True
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            was = self.pressed
            self.pressed = False
            if was and self.enabled and self.rect.collidepoint(event.pos):
                self.click()
                return True
        return False

    def click(self) -> None:
        play_sound("click")
        if self.on_click:
            self.on_click()

    def update(self, dt: float) -> None:
        target = 1.0 if (self.hovered or self.focused) and self.enabled else 0.0
        self.hover += (target - self.hover) * min(1.0, dt * 14)

    def draw(self, surf) -> None:
        if not self.visible:
            return
        h = self.hover
        accent = self.accent if self.enabled else theme.TEXT_FAINT
        rect = self.rect.inflate(int(h * 6), int(h * 4))
        if self.pressed:
            rect = rect.move(0, 1)
        if h > 0.05 and self.enabled:
            draw.panel(surf, rect.inflate(8, 8), draw.scale_color(accent, 0.35), None, radius=14, alpha=int(70 * h))
        fill = draw.lerp_color(theme.PANEL, draw.scale_color(accent, 0.32), 0.35 + 0.65 * h if self.enabled else 0)
        border = draw.lerp_color(theme.BORDER, accent, 0.45 + 0.55 * h)
        draw.panel(surf, rect, fill, border, radius=10, alpha=245, width=2)
        color = draw.lerp_color(theme.TEXT, (255, 255, 255), h) if self.enabled else theme.TEXT_FAINT
        if self.icon:
            self.icon(surf, rect, color)
        elif self.text:
            draw.draw_text(surf, self.text, rect.center, self.size, color, "center", bold=True)


class Toggle(Widget):
    def __init__(self, rect, label, value=False, on_change=None, size=18):
        super().__init__(rect)
        self.label = label
        self.value = value
        self.on_change = on_change
        self.size = size
        self.anim = 1.0 if value else 0.0
        self.hovered = False

    def handle_event(self, event) -> bool:
        if not self.visible or not self.enabled:
            return False
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.rect.collidepoint(event.pos):
            self.value = not self.value
            play_sound("click")
            if self.on_change:
                self.on_change(self.value)
            return True
        return False

    def update(self, dt: float) -> None:
        self.anim += ((1.0 if self.value else 0.0) - self.anim) * min(1.0, dt * 14)

    def draw(self, surf) -> None:
        if not self.visible:
            return
        color = theme.TEXT if self.hovered else theme.TEXT_DIM
        draw.draw_text(surf, self.label, (self.rect.x, self.rect.centery), self.size, color, "midleft")
        pill = pygame.Rect(0, 0, 52, 26)
        pill.midright = self.rect.midright
        track = draw.lerp_color(theme.PANEL_LIGHT, draw.scale_color(theme.GREEN, 0.55), self.anim)
        pygame.draw.rect(surf, track, pill, border_radius=13)
        pygame.draw.rect(surf, draw.lerp_color(theme.BORDER, theme.GREEN, self.anim), pill, 2, border_radius=13)
        kx = pill.x + 13 + (pill.w - 26) * self.anim
        pygame.draw.circle(surf, (240, 244, 255), (int(kx), pill.centery), 9)


class Slider(Widget):
    def __init__(self, rect, label, value=0.5, on_change=None, size=18):
        super().__init__(rect)
        self.label = label
        self.value = value
        self.on_change = on_change
        self.size = size
        self.dragging = False

    @property
    def track(self) -> pygame.Rect:
        return pygame.Rect(self.rect.x + self.rect.w * 0.45, self.rect.centery - 3, self.rect.w * 0.45, 6)

    def _set_from(self, x) -> None:
        tr = self.track
        v = max(0.0, min(1.0, (x - tr.x) / tr.w))
        if abs(v - self.value) > 1e-4:
            self.value = v
            if self.on_change:
                self.on_change(v)

    def handle_event(self, event) -> bool:
        if not self.visible:
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.track.inflate(16, 24).collidepoint(event.pos):
            self.dragging = True
            self._set_from(event.pos[0])
            return True
        if event.type == pygame.MOUSEMOTION and self.dragging:
            self._set_from(event.pos[0])
            return True
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1 and self.dragging:
            self.dragging = False
            play_sound("click")
            return True
        return False

    def draw(self, surf) -> None:
        draw.draw_text(surf, self.label, (self.rect.x, self.rect.centery), self.size, theme.TEXT_DIM, "midleft")
        tr = self.track
        pygame.draw.rect(surf, theme.PANEL_LIGHT, tr, border_radius=3)
        fill = pygame.Rect(tr.x, tr.y, int(tr.w * self.value), tr.h)
        pygame.draw.rect(surf, theme.BLUE, fill, border_radius=3)
        kx = tr.x + tr.w * self.value
        draw.blit_glow(surf, (kx, tr.centery), draw.scale_color(theme.BLUE, 0.6), 16)
        pygame.draw.circle(surf, (240, 244, 255), (int(kx), tr.centery), 9)
        draw.draw_text(surf, f"{int(round(self.value * 100))}%", (self.rect.right, self.rect.centery), 15,
                       theme.TEXT_DIM, "midright", mono=True)


class Cycler(Widget):
    """Label on the left, ``< value >`` on the right. Click to cycle."""

    def __init__(self, rect, label, options, index=0, on_change=None, size=18, value_width=None):
        super().__init__(rect)
        self.label = label
        self.options = list(options)
        self.index = index
        self.on_change = on_change
        self.size = size
        self.value_width = value_width or int(self.rect.w * 0.5)
        self.hovered = False

    @property
    def value(self):
        return self.options[self.index]

    @property
    def value_rect(self) -> pygame.Rect:
        r = pygame.Rect(0, 0, self.value_width, self.rect.h)
        r.midright = self.rect.midright
        return r

    def set_index(self, i: int, notify: bool = True) -> None:
        self.index = i % len(self.options)
        if notify and self.on_change:
            self.on_change(self.index)

    def handle_event(self, event) -> bool:
        if not self.visible or not self.enabled:
            return False
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.value_rect.collidepoint(event.pos)
        if event.type == pygame.MOUSEBUTTONDOWN and self.value_rect.collidepoint(event.pos):
            if event.button == 1:
                left = event.pos[0] < self.value_rect.x + 34
                self.set_index(self.index + (-1 if left else 1))
                play_sound("click")
                return True
            if event.button == 3:
                self.set_index(self.index - 1)
                play_sound("click")
                return True
        return False

    def draw(self, surf) -> None:
        if not self.visible:
            return
        draw.draw_text(surf, self.label, (self.rect.x, self.rect.centery), self.size, theme.TEXT_DIM, "midleft")
        vr = self.value_rect
        draw.panel(surf, vr, theme.PANEL_LIGHT if self.hovered else theme.PANEL,
                   theme.BLUE if self.hovered else theme.BORDER, radius=8, width=1)
        draw.arrow(surf, (vr.x + 16, vr.centery), -1, 6, theme.BLUE)
        draw.arrow(surf, (vr.right - 16, vr.centery), 1, 6, theme.BLUE)
        text = draw.fit_text(str(self.value), self.size, vr.w - 64, bold=True)
        draw.draw_text(surf, text, vr.center, self.size, theme.TEXT, "center", bold=True)


class TextInput(Widget):
    PAD = 10

    def __init__(self, rect, text="", placeholder="", size=20, mono=False, max_len=40,
                 on_change=None, on_submit=None, accent=theme.BLUE, blur_on_outside=True):
        super().__init__(rect)
        self.text = text
        self.placeholder = placeholder
        self.size = size
        self.mono = mono
        self.max_len = max_len
        self.on_change = on_change
        self.on_submit = on_submit
        self.accent = accent
        self.blur_on_outside = blur_on_outside
        self.cursor = len(text)
        self.anchor = None
        self.focused = False
        self.dragging = False
        self.blink = 0.0
        self.scroll = 0
        self.valid = True

    @property
    def font(self):
        return theme.font(self.size, mono=self.mono)

    # --- editing ------------------------------------------------------------------
    def set_text(self, text: str, notify: bool = False) -> None:
        self.text = text[: self.max_len]
        self.cursor = len(self.text)
        self.anchor = None
        if notify:
            self._changed()

    def selection(self):
        if self.anchor is None or self.anchor == self.cursor:
            return None
        return (min(self.anchor, self.cursor), max(self.anchor, self.cursor))

    def _changed(self) -> None:
        self.blink = 0.0
        if self.on_change:
            self.on_change(self.text)

    def _delete_selection(self) -> bool:
        sel = self.selection()
        if not sel:
            return False
        a, b = sel
        self.text = self.text[:a] + self.text[b:]
        self.cursor = a
        self.anchor = None
        return True

    def insert(self, s: str) -> None:
        self._delete_selection()
        room = self.max_len - len(self.text)
        if room <= 0:
            play_sound("error")
            return
        s = s[:room]
        self.text = self.text[: self.cursor] + s + self.text[self.cursor:]
        self.cursor += len(s)
        self.anchor = None
        play_sound("type")
        self._changed()

    def _word_left(self, i: int) -> int:
        while i > 0 and not self.text[i - 1].isalnum():
            i -= 1
        while i > 0 and self.text[i - 1].isalnum():
            i -= 1
        return i

    def _word_right(self, i: int) -> int:
        n = len(self.text)
        while i < n and not self.text[i].isalnum():
            i += 1
        while i < n and self.text[i].isalnum():
            i += 1
        return i

    def _index_at(self, mx: int) -> int:
        x = mx - (self.rect.x + self.PAD) + self.scroll
        f = self.font
        best, best_d = 0, abs(x)
        for i in range(1, len(self.text) + 1):
            d = abs(f.size(self.text[:i])[0] - x)
            if d < best_d:
                best, best_d = i, d
        return best

    def _copy(self) -> None:
        sel = self.selection()
        if not sel:
            return
        s = self.text[sel[0]:sel[1]]
        _clipboard[0] = s
        try:
            pygame.scrap.put_text(s)
        except Exception:
            pass

    def _paste(self) -> None:
        s = None
        try:
            s = pygame.scrap.get_text()
        except Exception:
            s = None
        if not s:
            s = _clipboard[0]
        s = "".join(ch for ch in (s or "") if ch.isprintable())
        if s:
            self.insert(s)

    # --- events -------------------------------------------------------------------
    def handle_event(self, event) -> bool:
        if not self.visible or not self.enabled:
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.rect.collidepoint(event.pos):
                self.focused = True
                i = self._index_at(event.pos[0])
                if pygame.key.get_mods() & pygame.KMOD_SHIFT:
                    if self.anchor is None:
                        self.anchor = self.cursor
                else:
                    self.anchor = i
                self.cursor = i
                self.dragging = True
                self.blink = 0.0
                return True
            if self.blur_on_outside:
                self.focused = False
            return False
        if event.type == pygame.MOUSEMOTION and self.dragging:
            self.cursor = self._index_at(event.pos[0])
            return True
        if event.type == pygame.MOUSEBUTTONUP and event.button == 1 and self.dragging:
            self.dragging = False
            return True
        if not self.focused:
            return False
        if event.type == pygame.TEXTINPUT:
            s = "".join(ch for ch in event.text if ch.isprintable() and ch != "\t")
            if s:
                self.insert(s)
            return True
        if event.type == pygame.KEYDOWN:
            return self._key(event)
        return False

    def _move(self, new: int, shift: bool) -> None:
        if shift:
            if self.anchor is None:
                self.anchor = self.cursor
        else:
            self.anchor = None
        self.cursor = max(0, min(len(self.text), new))
        self.blink = 0.0

    def _key(self, event) -> bool:
        k = event.key
        mods = event.mod
        cmd = bool(mods & (pygame.KMOD_CTRL | pygame.KMOD_META))
        shift = bool(mods & pygame.KMOD_SHIFT)
        alt = bool(mods & pygame.KMOD_ALT)
        sel = self.selection()
        if k == pygame.K_LEFT:
            if sel and not shift:
                self._move(sel[0], False)
            else:
                self._move(0 if cmd else self._word_left(self.cursor) if alt else self.cursor - 1, shift)
            return True
        if k == pygame.K_RIGHT:
            if sel and not shift:
                self._move(sel[1], False)
            else:
                self._move(len(self.text) if cmd else self._word_right(self.cursor) if alt else self.cursor + 1, shift)
            return True
        if k == pygame.K_HOME:
            self._move(0, shift)
            return True
        if k == pygame.K_END:
            self._move(len(self.text), shift)
            return True
        if k == pygame.K_BACKSPACE:
            if self._delete_selection():
                pass
            elif self.cursor > 0:
                start = 0 if cmd else self._word_left(self.cursor) if alt else self.cursor - 1
                self.text = self.text[:start] + self.text[self.cursor:]
                self.cursor = start
            else:
                return True
            self._changed()
            return True
        if k == pygame.K_DELETE:
            if self._delete_selection():
                pass
            elif self.cursor < len(self.text):
                end = self._word_right(self.cursor) if alt else self.cursor + 1
                self.text = self.text[: self.cursor] + self.text[end:]
            else:
                return True
            self._changed()
            return True
        if cmd and k == pygame.K_a:
            self.anchor = 0
            self.cursor = len(self.text)
            return True
        if cmd and k == pygame.K_c:
            self._copy()
            return True
        if cmd and k == pygame.K_x:
            self._copy()
            if self._delete_selection():
                self._changed()
            return True
        if cmd and k == pygame.K_v:
            self._paste()
            return True
        if k in (pygame.K_RETURN, pygame.K_KP_ENTER):
            if self.on_submit:
                self.on_submit()
            return True
        return bool(event.unicode and event.unicode.isprintable() and not cmd)

    # --- drawing ------------------------------------------------------------------
    def update(self, dt: float) -> None:
        self.blink += dt

    def draw(self, surf) -> None:
        if not self.visible:
            return
        border = self.accent if self.focused else theme.BORDER
        if not self.valid and self.text:
            border = theme.RED
        if self.focused:
            draw.panel(surf, self.rect.inflate(6, 6), draw.scale_color(border, 0.4), None, radius=12, alpha=90)
        draw.panel(surf, self.rect, (10, 13, 30), border, radius=9, alpha=250, width=2)
        f = self.font
        inner = self.rect.inflate(-self.PAD * 2, -4)
        cursor_x = f.size(self.text[: self.cursor])[0]
        if cursor_x - self.scroll > inner.w - 4:
            self.scroll = cursor_x - inner.w + 4
        elif cursor_x - self.scroll < 0:
            self.scroll = max(0, cursor_x - 20)
        if f.size(self.text)[0] < inner.w:
            self.scroll = 0
        old_clip = surf.get_clip()
        surf.set_clip(inner.clip(old_clip) if old_clip else inner)
        tx = inner.x - self.scroll
        ty = self.rect.centery
        sel = self.selection()
        if sel and self.focused:
            x0 = tx + f.size(self.text[: sel[0]])[0]
            x1 = tx + f.size(self.text[: sel[1]])[0]
            pygame.draw.rect(surf, draw.scale_color(self.accent, 0.45), (x0, ty - f.get_height() // 2, x1 - x0, f.get_height()))
        if self.text:
            draw.draw_text(surf, self.text, (tx, ty), self.size, theme.TEXT, "midleft", mono=self.mono)
        elif not self.focused or self.placeholder:
            draw.draw_text(surf, self.placeholder, (tx, ty), self.size, theme.TEXT_FAINT, "midleft", mono=self.mono)
        if self.focused and (self.blink % 1.0) < 0.55:
            cx = tx + cursor_x
            h = f.get_height()
            pygame.draw.line(surf, self.accent, (cx, ty - h // 2 + 2), (cx, ty + h // 2 - 2), 2)
        surf.set_clip(old_clip)
