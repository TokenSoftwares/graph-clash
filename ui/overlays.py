"""In-game modal overlays: pause menu, equation help, shot history, round results."""

from __future__ import annotations

import pygame

from game import config
from gfx import draw, theme

from .widgets import Button


class PauseMenu:
    def __init__(self, on_resume, on_restart, on_settings, on_menu, restart_label="RESTART ROUND"):
        self.visible = False
        self.rect = pygame.Rect(0, 0, 380, 380)
        self.rect.center = (640, 360)
        x = self.rect.x + 50
        w = self.rect.w - 100
        y = self.rect.y + 90
        self.on_menu = on_menu
        self.confirm = False
        self.buttons = [
            Button((x, y, w, 52), "RESUME", on_resume, "success"),
            Button((x, y + 66, w, 52), restart_label, on_restart, "primary"),
            Button((x, y + 132, w, 52), "SETTINGS", on_settings, "accent"),
            Button((x, y + 198, w, 52), "MAIN MENU", self._menu, "danger"),
        ]

    def open(self) -> None:
        self.visible = True
        self.confirm = False
        self.buttons[3].text = "MAIN MENU"

    def _menu(self) -> None:
        if self.confirm:
            self.on_menu()
        else:
            self.confirm = True
            self.buttons[3].text = "CLICK TO CONFIRM"

    def handle_event(self, event) -> bool:
        for b in self.buttons:
            if b.handle_event(event):
                return True
        return True

    def update(self, dt) -> None:
        for b in self.buttons:
            b.update(dt)

    def draw(self, surf) -> None:
        draw.dim_screen(surf, 160)
        draw.panel(surf, self.rect, theme.PANEL, theme.PURPLE, radius=18, alpha=250, width=2)
        draw.draw_text(surf, "PAUSED", (self.rect.centerx, self.rect.y + 28), 34, theme.TEXT, "midtop", bold=True)
        for b in self.buttons:
            b.draw(surf)


HELP_SECTIONS = [
    ("How shots work", [
        "Your curve always starts at YOU:  the game draws  y = f(x) - f(0).",
        "x is the distance travelled in your firing direction (Tab flips it).",
        "1 unit = 1 grid square. Positive y is up.",
        "If f(0) is undefined (log x, sqrt-like) the curve starts at a tiny x > 0.",
        "Curves that blow up at 0, like 1/x, fizzle at once - shift them: 1/(x + 1).",
    ]),
    ("Operators", ["+  -  *  /     ^ or ** for powers     ( )     2x means 2*x"]),
    ("Functions", [
        "sin  cos  tan  asin  acos  atan  sinh  cosh  tanh",
        "sqrt  cbrt  abs  log (= ln)  log10  log2  exp",
        "floor  ceil  sign  min(a, b)  max(a, b)       constants: pi  e  tau",
    ]),
    ("Try these", [
        "0.25*x                 straight line, gentle climb",
        "-0.05*x^2 + 1.2*x      arc over obstacles",
        "3*sin(x/2)             wavy path",
        "x^3/400 - 0.2*x        dip then climb",
        "5*exp(-((x-8)/3)^2)    hop over a wall at x = 8",
    ]),
]


class HelpOverlay:
    def __init__(self):
        self.visible = False
        self.rect = pygame.Rect(0, 0, 760, 520)
        self.rect.center = (640, 350)
        self.close_btn = Button((self.rect.right - 140, self.rect.bottom - 62, 120, 44), "GOT IT", self.hide, "primary")

    def show(self) -> None:
        self.visible = True

    def hide(self) -> None:
        self.visible = False

    def handle_event(self, event) -> bool:
        if self.close_btn.handle_event(event):
            return True
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_RETURN):
            self.hide()
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and not self.rect.collidepoint(event.pos):
            self.hide()
            return True
        return event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.KEYDOWN, pygame.TEXTINPUT)

    def update(self, dt) -> None:
        self.close_btn.update(dt)

    def draw(self, surf) -> None:
        draw.dim_screen(surf, 150)
        draw.panel(surf, self.rect, theme.PANEL, theme.PURPLE, radius=18, alpha=250, width=2)
        draw.draw_text(surf, "EQUATION HELP", (self.rect.x + 30, self.rect.y + 22), 26, theme.TEXT, bold=True)
        y = self.rect.y + 70
        for title, lines in HELP_SECTIONS:
            draw.draw_text(surf, title.upper(), (self.rect.x + 30, y), 14, theme.PURPLE, bold=True)
            y += 22
            for line in lines:
                mono = title in ("Operators", "Functions", "Try these")
                draw.draw_text(surf, line, (self.rect.x + 40, y), 14 if mono else 15, theme.TEXT, mono=mono)
                y += 21
            y += 10
        self.close_btn.draw(surf)


class HistoryPanel:
    """Shot history for the current match. Click an entry to reuse it."""

    ROW = 46

    def __init__(self, rect, on_pick):
        self.rect = pygame.Rect(rect)
        self.on_pick = on_pick
        self.visible = False
        self.records: list = []
        self.scroll = 0
        self.hover = -1
        self.can_pick = True
        self.close_btn = Button((self.rect.right - 40, self.rect.y + 10, 30, 30), "x", self.toggle, "ghost", 16)

    def toggle(self) -> None:
        self.visible = not self.visible
        self.scroll = 0

    def _rows_rect(self) -> pygame.Rect:
        return pygame.Rect(self.rect.x + 10, self.rect.y + 50, self.rect.w - 20, self.rect.h - 60)

    def _index_at(self, pos) -> int:
        rr = self._rows_rect()
        if not rr.collidepoint(pos):
            return -1
        i = (pos[1] - rr.y) // self.ROW + self.scroll
        return i if 0 <= i < len(self.records) else -1

    def handle_event(self, event) -> bool:
        if not self.visible:
            return False
        if self.close_btn.handle_event(event):
            return True
        if event.type == pygame.MOUSEMOTION:
            self.hover = self._index_at(event.pos)
        if event.type == pygame.MOUSEWHEEL and self.rect.collidepoint(pygame.mouse.get_pos()):
            max_scroll = max(0, len(self.records) - self._rows_rect().h // self.ROW)
            self.scroll = max(0, min(max_scroll, self.scroll - event.y))
            return True
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.rect.collidepoint(event.pos):
            i = self._index_at(event.pos)
            if i >= 0 and self.can_pick:
                self.on_pick(self.records[len(self.records) - 1 - i])  # rows are newest-first
            return True
        return False

    def update(self, dt) -> None:
        self.close_btn.update(dt)

    def draw(self, surf) -> None:
        if not self.visible:
            return
        draw.panel(surf, self.rect, (12, 15, 34), theme.PURPLE, radius=14, alpha=245, width=2)
        draw.draw_text(surf, "SHOT HISTORY", (self.rect.x + 16, self.rect.y + 16), 16, theme.TEXT, bold=True)
        hint = "click to reuse" if self.can_pick else "wait for your turn"
        draw.draw_text(surf, hint, (self.rect.x + 16, self.rect.y + 36), 11, theme.TEXT_FAINT)
        self.close_btn.draw(surf)
        rr = self._rows_rect()
        if not self.records:
            draw.draw_text(surf, "No shots yet.", rr.center, 14, theme.TEXT_FAINT, "center")
            return
        visible = rr.h // self.ROW
        rows = list(reversed(self.records))
        for k in range(visible):
            i = k + self.scroll
            if i >= len(rows):
                break
            rec = rows[i]
            r = pygame.Rect(rr.x, rr.y + k * self.ROW, rr.w, self.ROW - 4)
            if i == self.hover and self.can_pick:
                draw.panel(surf, r, theme.PANEL_LIGHT, rec.color, radius=8, width=1)
            pygame.draw.rect(surf, rec.color, (r.x + 4, r.y + 6, 3, r.h - 12), border_radius=2)
            head = f"R{rec.round} T{rec.turn}  {rec.name}"
            draw.draw_text(surf, draw.fit_text(head, 11, r.w - 110, bold=True), (r.x + 14, r.y + 4), 11, rec.color, bold=True)
            draw.draw_text(surf, rec.result, (r.right - 8, r.y + 4), 11, theme.TEXT_DIM, "topright")
            arrow = "→" if rec.direction > 0 else "←"
            eq = draw.fit_text(f"{arrow} y = {rec.equation}", 13, r.w - 24, mono=True)
            draw.draw_text(surf, eq, (r.x + 14, r.y + 21), 13, theme.TEXT, mono=True)


class RoundOverlay:
    def __init__(self, players, wins, winner, round_no, match_over, on_continue, by_limit=False, max_rounds=None):
        """``players`` must already be ranked (MatchState.standings)."""
        self.max_rounds = max_rounds
        self.by_limit = by_limit
        self.players = players
        self.wins = wins
        self.winner = winner
        self.round_no = round_no
        self.match_over = match_over
        self.age = 0.0
        self.rect = pygame.Rect(0, 0, 620, 150 + 46 * len(players) + 70)
        self.rect.center = (640, 370)
        label = "SEE RESULTS" if match_over else "NEXT ROUND"
        self.button = Button((self.rect.centerx - 130, self.rect.bottom - 66, 260, 50), label, on_continue, "success")

    def handle_event(self, event) -> bool:
        if self.age < 0.6:
            return True
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
            self.button.click()
            return True
        self.button.handle_event(event)
        return True

    def update(self, dt) -> None:
        self.age += dt
        self.button.update(dt)

    def draw(self, surf) -> None:
        k = draw.ease_out_cubic(self.age / 0.4)
        draw.dim_screen(surf, int(150 * k))
        rect = self.rect.move(0, int((1 - k) * 40))
        color = self.winner.color if self.winner else theme.TEXT_DIM
        draw.panel(surf, rect.inflate(14, 14), draw.scale_color(color, 0.4), None, radius=22, alpha=int(90 * k))
        draw.panel(surf, rect, theme.PANEL, color, radius=18, alpha=250, width=2)
        of = f" OF {self.max_rounds}" if self.max_rounds else ""
        head = f"ROUND {self.round_no}{of} - TURN LIMIT REACHED" if self.by_limit else f"ROUND {self.round_no}{of} COMPLETE"
        draw.draw_text(surf, head, (rect.centerx, rect.y + 22), 16, theme.TEXT_DIM,
                       "midtop", bold=True)
        if self.by_limit:
            title = f"{self.winner.name.upper()} WINS ON HEALTH" if self.winner else "TURN LIMIT - DRAW"
        else:
            title = f"{self.winner.name.upper()} WINS THE ROUND" if self.winner else "DRAW - NOBODY SURVIVED"
        img = draw.glow_title(draw.fit_text(title, 34, rect.w - 60, bold=True), 34, (255, 255, 255), color)
        draw.blit_add(surf, img, img.get_rect(center=(rect.centerx, rect.y + 80)), k)
        y = rect.y + 130
        for p in self.players:
            r = pygame.Rect(rect.x + 40, y, rect.w - 80, 38)
            draw.panel(surf, r, theme.PANEL_LIGHT, draw.scale_color(p.color, 0.6), radius=8, width=1)
            pygame.draw.circle(surf, p.color, (r.x + 18, r.centery), 7)
            draw.draw_text(surf, draw.fit_text(p.name, 16, 200, bold=True), (r.x + 34, r.centery), 16, theme.TEXT,
                           "midleft", bold=True)
            draw.draw_text(surf, f"{p.damage_dealt} dmg", (r.x + 300, r.centery), 14, theme.TEXT_DIM, "midleft", mono=True)
            w = self.wins.get(p.id, 0)
            draw.draw_text(surf, f"{w} win{'s' if w != 1 else ''}", (r.right - 14, r.centery), 16, theme.YELLOW,
                           "midright", bold=True)
            y += 46
        if self.age >= 0.6:
            self.button.draw(surf)
            draw.draw_text(surf, "Enter", (self.button.rect.right + 12, self.button.rect.centery), 12,
                           theme.TEXT_FAINT, "midleft")
