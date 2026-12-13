from __future__ import annotations

from array import array
from dataclasses import dataclass
from math import cos, pi, sin

import pygame

from maogame.core.input import is_back_key
from maogame.core.runtime import Runtime
from maogame.core.scene import Scene, SceneTransition

from .logic import (
    BoardState,
    Coord,
    GameStatus,
    difficulty_specs,
    is_lost,
    is_won,
    new_game_state,
    remaining_mines_estimate,
    reveal_tile,
    safe_open_hints,
    tile_is_flagged,
    tile_is_revealed,
    toggle_flag,
    visible_number,
)


@dataclass
class ButtonSpec:
    button_id: str
    label: str
    rect: pygame.Rect


@dataclass
class TileEffect:
    coord: Coord
    effect_type: str
    duration: float
    delay: float = 0.0
    elapsed: float = 0.0


class MinesweeperScene(Scene):
    def __init__(self) -> None:
        self._difficulties = difficulty_specs()
        self.selected_difficulty_index = 0
        self.view = "difficulty-select"
        self.active_tool = "open"
        self.state = new_game_state(self._difficulties[self.selected_difficulty_index])
        self.hover_cell: Coord | None = None
        self.hint_coords: tuple[Coord, ...] = ()
        self.status_message = "Choose a difficulty to begin."
        self.scene_time = 0.0
        self.result_overlay_timer = 0.0
        self.tile_effects: list[TileEffect] = []
        self._sound_ready = False
        self._sound_enabled = False
        self._sound_bank: dict[str, pygame.mixer.Sound] = {}

    def on_enter(self, runtime: Runtime) -> None:
        self._ensure_sound_bank()
        self._apply_cursor_for_view()

    def update(self, dt: float, runtime: Runtime) -> SceneTransition | None:
        self.scene_time += dt
        self._tick_effects(dt)
        if self.view == "result":
            self.result_overlay_timer = min(1.0, self.result_overlay_timer + dt / 0.35)
        else:
            self.result_overlay_timer = 0.0
        return None

    def handle_event(
        self, event: pygame.event.Event, runtime: Runtime
    ) -> SceneTransition | None:
        if event.type == pygame.MOUSEMOTION:
            self.hover_cell = self._board_cell_from_pos(event.pos, runtime)
            return None

        if event.type == pygame.KEYDOWN and is_back_key(event):
            if self.view == "difficulty-select":
                self._set_default_cursor()
                return SceneTransition(next_scene=runtime.launcher_scene())
            if self.view == "result":
                self.view = "difficulty-select"
                self.status_message = "Choose a difficulty to begin."
                self.hint_coords = ()
                self._apply_cursor_for_view()
                return None
            self._set_default_cursor()
            return SceneTransition(next_scene=runtime.launcher_scene())

        if event.type == pygame.KEYDOWN and self.view == "playing":
            if event.key == pygame.K_TAB:
                tool_id = "flag" if self.active_tool == "open" else "open"
                self._select_tool(tool_id)
                return None
            if event.key in (pygame.K_o, pygame.K_1):
                self._select_tool("open")
                return None
            if event.key in (pygame.K_f, pygame.K_2):
                self._select_tool("flag")
                return None

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            return self._handle_left_click(event.pos, runtime)

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 3 and self.view == "playing":
            coord = self._board_cell_from_pos(event.pos, runtime)
            if coord is not None:
                self._toggle_flag(coord)
        return None

    def render(self, surface: pygame.Surface, runtime: Runtime) -> None:
        width, height = surface.get_size()
        self._draw_background(surface, width, height)

        if self.view == "difficulty-select":
            self._render_difficulty_select(surface, runtime)
            return

        self._render_play_scene(surface, runtime)
        if self.view == "result":
            self._render_result_overlay(surface, runtime)

    def _handle_left_click(
        self, pos: tuple[int, int], runtime: Runtime
    ) -> SceneTransition | None:
        if self.view == "difficulty-select":
            for button in self._difficulty_buttons(runtime):
                if button.rect.collidepoint(pos):
                    self.selected_difficulty_index = int(button.button_id.split("-")[-1])
                    selected = self._selected_difficulty()
                    self.status_message = f"{selected.title}: {selected.rows}x{selected.cols} with {selected.mine_count} mines."
                    return None
            for button in self._menu_buttons(runtime):
                if not button.rect.collidepoint(pos):
                    continue
                if button.button_id == "start":
                    self._start_game()
                    return None
                self._set_default_cursor()
                return SceneTransition(next_scene=runtime.launcher_scene())
            return None

        if self.view == "result":
            for button in self._result_buttons(runtime):
                if not button.rect.collidepoint(pos):
                    continue
                if button.button_id == "play-again":
                    self._start_game()
                    return None
                if button.button_id == "choose-difficulty":
                    self.view = "difficulty-select"
                    self.status_message = "Choose a difficulty to begin."
                    self.hint_coords = ()
                    self._apply_cursor_for_view()
                    return None
                self._set_default_cursor()
                return SceneTransition(next_scene=runtime.launcher_scene())
            return None

        for button in self._tool_buttons(runtime):
            if button.rect.collidepoint(pos):
                self._select_tool(button.button_id)
                return None

        for button in self._action_buttons(runtime):
            if not button.rect.collidepoint(pos):
                continue
            if button.button_id == "hint":
                self._show_hints()
                return None
            if button.button_id == "restart":
                self._start_game()
                return None
            self._set_default_cursor()
            return SceneTransition(next_scene=runtime.launcher_scene())

        coord = self._board_cell_from_pos(pos, runtime)
        if coord is None:
            return None
        if self.active_tool == "flag":
            self._toggle_flag(coord)
            return None
        self._open_tile(coord, runtime)
        return None

    def _start_game(self) -> None:
        self.state = new_game_state(self._selected_difficulty())
        self.view = "playing"
        self.active_tool = "open"
        self.hover_cell = None
        self.hint_coords = ()
        self.tile_effects = []
        self.result_overlay_timer = 0.0
        self.status_message = "Open tiles and avoid the spark mines."
        self._apply_cursor_for_view()

    def _select_tool(self, tool_id: str) -> None:
        self.active_tool = tool_id
        if tool_id == "flag":
            self.status_message = "Flag tool selected. Shortcut: F, 2, or Tab."
        else:
            self.status_message = "Open tool selected. Shortcut: O, 1, or Tab."
        self._apply_cursor_for_view()

    def _selected_difficulty(self):
        return self._difficulties[self.selected_difficulty_index]

    def _open_tile(self, coord: Coord, runtime: Runtime) -> None:
        if tile_is_flagged(self.state, coord):
            self.status_message = "Remove the flag before opening this tile."
            self._play_sound("blocked")
            return

        rng = getattr(runtime, "rng", None)
        self.state, result = reveal_tile(self.state, coord, rng)
        self.hint_coords = ()
        if result.exploded:
            self.view = "result"
            self.result_overlay_timer = 0.0
            self.status_message = "Spark mine popped. Try again."
            self._queue_reveal_effects((coord,), exploded=True)
            self._play_sound("explode")
            self._apply_cursor_for_view()
            return
        if not result.revealed_coords:
            self.status_message = "That tile is already open."
            self._play_sound("blocked")
            return
        self._queue_reveal_effects(result.revealed_coords, exploded=False)
        if is_won(self.state):
            self.view = "result"
            self.result_overlay_timer = 0.0
            self.status_message = "Board cleared. Great scanning."
            self._play_sound("win")
            self._apply_cursor_for_view()
            return
        if result.cascaded:
            self.status_message = f"Nice. {len(result.revealed_coords)} tiles opened."
            self._play_sound("cascade")
        else:
            self.status_message = "Tile opened safely."
            self._play_sound("open")

    def _toggle_flag(self, coord: Coord) -> None:
        if tile_is_revealed(self.state, coord):
            self.status_message = "Revealed tiles cannot be flagged."
            self._play_sound("blocked")
            return
        was_flagged = tile_is_flagged(self.state, coord)
        self.state = toggle_flag(self.state, coord)
        self.hint_coords = tuple(hint for hint in self.hint_coords if hint != coord)
        self.status_message = "Flag removed." if was_flagged else "Flag placed."
        self._queue_flag_effect(coord)
        self._play_sound("flag-off" if was_flagged else "flag-on")

    def _show_hints(self) -> None:
        hints = safe_open_hints(self.state)
        self.hint_coords = tuple(hint.coord for hint in hints)
        if hints:
            self.status_message = f"{len(hints)} safe tile{'s' if len(hints) != 1 else ''} highlighted."
            self._play_sound("hint")
        else:
            self.status_message = "No sure hint yet."
            self._play_sound("blocked")

    def _tick_effects(self, dt: float) -> None:
        if not self.tile_effects:
            return
        remaining: list[TileEffect] = []
        for effect in self.tile_effects:
            if effect.delay > 0.0:
                effect.delay = max(0.0, effect.delay - dt)
                if effect.delay > 0.0:
                    remaining.append(effect)
                    continue
            effect.elapsed += dt
            if effect.elapsed < effect.duration:
                remaining.append(effect)
        self.tile_effects = remaining

    def _queue_reveal_effects(self, coords: tuple[Coord, ...], exploded: bool) -> None:
        self.tile_effects = [effect for effect in self.tile_effects if effect.coord not in coords]
        for index, coord in enumerate(coords):
            self.tile_effects.append(
                TileEffect(
                    coord=coord,
                    effect_type="explode" if exploded else "reveal",
                    duration=0.42 if exploded else 0.18,
                    delay=0.03 * index if len(coords) > 1 else 0.0,
                )
            )

    def _queue_flag_effect(self, coord: Coord) -> None:
        self.tile_effects = [effect for effect in self.tile_effects if not (effect.coord == coord and effect.effect_type == "flag")]
        self.tile_effects.append(TileEffect(coord=coord, effect_type="flag", duration=0.16))

    def _draw_background(self, surface: pygame.Surface, width: int, height: int) -> None:
        top = (201, 234, 255)
        bottom = (172, 225, 180)
        for y in range(height):
            blend = y / max(height - 1, 1)
            color = (
                int(top[0] + (bottom[0] - top[0]) * blend),
                int(top[1] + (bottom[1] - top[1]) * blend),
                int(top[2] + (bottom[2] - top[2]) * blend),
            )
            pygame.draw.line(surface, color, (0, y), (width, y))

        pygame.draw.circle(surface, (255, 222, 128), (104, 88), 48)
        cloud_offsets = ((0, 0), (34, 8), (-32, 10))
        for center_x, center_y, scale in ((820, 88, 1.0), (700, 122, 0.8)):
            for offset_x, offset_y in cloud_offsets:
                radius = int(28 * scale)
                pygame.draw.circle(surface, (255, 255, 255), (center_x + offset_x, center_y + offset_y), radius)

        hill_points = [(0, 470), (160, 400), (340, 445), (520, 382), (700, 436), (960, 390), (960, 640), (0, 640)]
        pygame.draw.polygon(surface, (122, 191, 104), hill_points)
        pygame.draw.polygon(surface, (97, 170, 88), [(0, 520), (200, 458), (420, 510), (640, 456), (960, 520), (960, 640), (0, 640)])

        for index in range(10):
            sway = sin(self.scene_time * 1.2 + index * 0.5)
            flower_x = 70 + index * 94
            flower_y = 478 + (index % 3) * 26
            petal_radius = 5 + (index % 2)
            stem_top = (flower_x, flower_y - 18 - int(2 * sway))
            pygame.draw.line(surface, (72, 136, 70), (flower_x, flower_y + 8), stem_top, width=2)
            for angle in (0, pi / 2, pi, 3 * pi / 2):
                petal_center = (
                    int(stem_top[0] + cos(angle) * 7),
                    int(stem_top[1] + sin(angle) * 7),
                )
                pygame.draw.circle(surface, (255, 244, 249), petal_center, petal_radius)
            pygame.draw.circle(surface, (246, 198, 88), stem_top, 4)

    def _render_difficulty_select(self, surface: pygame.Surface, runtime: Runtime) -> None:
        width = runtime.config.window_width
        title_font = pygame.font.SysFont("arialrounded", 42, bold=True)
        body_font = pygame.font.SysFont("georgia", 22, bold=True)
        card_font = pygame.font.SysFont("arialrounded", 24, bold=True)
        small_font = pygame.font.SysFont("georgia", 17)

        self._blit_center(surface, title_font, "Spark Sweep Minesweeper", (width // 2, 74), (44, 86, 57))
        self._blit_center(surface, body_font, "Mouse-first searching, safe hints, and big tiles for careful play.", (width // 2, 110), (55, 86, 63))

        mouse_pos = pygame.mouse.get_pos()
        for index, button in enumerate(self._difficulty_buttons(runtime)):
            selected = index == self.selected_difficulty_index
            hovered = button.rect.collidepoint(mouse_pos)
            self._draw_button(surface, button.rect, hovered, selected)
            difficulty = self._difficulties[index]
            badge_rect = pygame.Rect(button.rect.left + 16, button.rect.top + 16, 56, 26)
            pygame.draw.rect(surface, (255, 240, 190), badge_rect, border_radius=13)
            pygame.draw.rect(surface, (225, 184, 83), badge_rect, width=2, border_radius=13)
            self._blit_center(surface, small_font, f"{difficulty.mine_count}", badge_rect.center, (116, 88, 34))
            self._blit_center(surface, card_font, difficulty.title, (button.rect.centerx, button.rect.top + 34), (36, 70, 46))
            self._blit_center(surface, body_font, f"{difficulty.rows} x {difficulty.cols}", (button.rect.centerx, button.rect.top + 72), (48, 78, 56))
            self._blit_center(surface, body_font, f"{difficulty.mine_count} mines", (button.rect.centerx, button.rect.top + 104), (48, 78, 56))
            self._blit_center(surface, small_font, difficulty.summary, (button.rect.centerx, button.rect.top + 138), (67, 97, 72))

        for button in self._menu_buttons(runtime):
            hovered = button.rect.collidepoint(mouse_pos)
            selected = button.button_id == "start"
            self._draw_button(surface, button.rect, hovered, selected)
            self._blit_center(surface, body_font, button.label, button.rect.center, (36, 70, 46))

        self._blit_center(surface, body_font, self.status_message, (width // 2, 560), (55, 86, 63))

    def _render_play_scene(self, surface: pygame.Surface, runtime: Runtime) -> None:
        width = runtime.config.window_width
        title_font = pygame.font.SysFont("arialrounded", 34, bold=True)
        body_font = pygame.font.SysFont("georgia", 21, bold=True)
        small_font = pygame.font.SysFont("georgia", 18)

        board_rect = self._board_rect(runtime)
        control_panel_rect = self._control_panel_rect(runtime)
        header_rect = pygame.Rect(40, 18, width - 80, 98)
        pygame.draw.rect(surface, (255, 251, 241), header_rect, border_radius=24)
        pygame.draw.rect(surface, (132, 182, 117), header_rect, width=3, border_radius=24)
        self._blit_text(surface, title_font, self.state.difficulty.title, (52, 30), (38, 75, 49))
        self._blit_text(surface, body_font, f"Mines estimate: {remaining_mines_estimate(self.state)}", (54, 70), (48, 80, 57))
        self._blit_text(surface, small_font, self.status_message, (54, 100), (58, 88, 64))

        self._draw_board(surface, board_rect)
        self._draw_control_panel(surface, control_panel_rect)

        mouse_pos = pygame.mouse.get_pos()
        for button in self._tool_buttons(runtime):
            hovered = button.rect.collidepoint(mouse_pos)
            selected = button.button_id == self.active_tool
            self._draw_button(surface, button.rect, hovered, selected)
            self._blit_center(surface, body_font, button.label, button.rect.center, (36, 70, 46))

        for button in self._action_buttons(runtime):
            hovered = button.rect.collidepoint(mouse_pos)
            selected = button.button_id == "hint" and bool(self.hint_coords)
            self._draw_button(surface, button.rect, hovered, selected)
            self._blit_center(surface, body_font, button.label, button.rect.center, (36, 70, 46))

        self._blit_center(surface, small_font, "Tab switches tools. Left click uses the selected tool; right click toggles flags.", (width // 2, 616), (58, 88, 64))

    def _render_result_overlay(self, surface: pygame.Surface, runtime: Runtime) -> None:
        width = runtime.config.window_width
        height = runtime.config.window_height
        title_font = pygame.font.SysFont("arialrounded", 34, bold=True)
        body_font = pygame.font.SysFont("arial", 22)

        overlay_alpha = int(150 * self.result_overlay_timer)
        overlay = pygame.Surface((width, height), pygame.SRCALPHA)
        overlay.fill((24, 38, 28, overlay_alpha))
        surface.blit(overlay, (0, 0))

        panel = pygame.Rect(250, 190, 460, 210)
        grow = int(10 * (1.0 - self.result_overlay_timer))
        panel = panel.inflate(grow, grow)
        pygame.draw.rect(surface, (255, 248, 233), panel, border_radius=22)
        pygame.draw.rect(surface, (114, 160, 102), panel, width=3, border_radius=22)

        shimmer = pygame.Surface((panel.width, panel.height), pygame.SRCALPHA)
        for index in range(5):
            angle = self.scene_time * 1.8 + index * 1.1
            x = int(panel.width * 0.5 + cos(angle) * panel.width * 0.35)
            y = int(panel.height * 0.48 + sin(angle) * panel.height * 0.28)
            pygame.draw.circle(shimmer, (255, 238, 169, 30), (x, y), 22 + index * 2)
        surface.blit(shimmer, panel.topleft)

        title = "All clear." if is_won(self.state) else "Spark mine found."
        subtitle = "Play again or pick another board." if is_won(self.state) else "The hidden mines are now visible."
        self._blit_center(surface, title_font, title, (panel.centerx, panel.top + 48), (41, 77, 52))
        self._blit_center(surface, body_font, subtitle, (panel.centerx, panel.top + 92), (58, 88, 64))

        mouse_pos = pygame.mouse.get_pos()
        for button in self._result_buttons(runtime):
            hovered = button.rect.collidepoint(mouse_pos)
            selected = button.button_id == "play-again"
            self._draw_button(surface, button.rect, hovered, selected)
            self._blit_center(surface, body_font, button.label, button.rect.center, (36, 70, 46))

    def _draw_board(self, surface: pygame.Surface, board_rect: pygame.Rect) -> None:
        cell_size = board_rect.width // self.state.difficulty.cols
        frame_rect = board_rect.inflate(22, 22)
        pygame.draw.rect(surface, (123, 168, 95), frame_rect, border_radius=30)
        pygame.draw.rect(surface, (93, 126, 70), frame_rect, width=4, border_radius=30)
        self._draw_board_glow(surface, frame_rect)
        for row in range(self.state.difficulty.rows):
            for col in range(self.state.difficulty.cols):
                rect = pygame.Rect(
                    board_rect.left + col * cell_size,
                    board_rect.top + row * cell_size,
                    cell_size,
                    cell_size,
                )
                coord = (row, col)
                hidden = not tile_is_revealed(self.state, coord)
                hovered = coord == self.hover_cell
                hinted = coord in self.hint_coords
                flagged = tile_is_flagged(self.state, coord)
                exploded = coord == self.state.exploded_coord
                show_mine = coord in self.state.mine_coords and (is_lost(self.state) or self.view == "result")
                reveal_progress = self._effect_progress(coord, "reveal")
                flag_progress = self._effect_progress(coord, "flag")
                explode_progress = self._effect_progress(coord, "explode")
                hover_lift = -3 if hidden and hovered else 0

                tile_rect = rect.inflate(-4, -4).move(0, hover_lift)
                if reveal_progress is not None:
                    settle = 1.0 - min(reveal_progress, 1.0)
                    shrink = int(10 * (1.0 - settle))
                    tile_rect = tile_rect.inflate(-shrink, -shrink)
                if flag_progress is not None:
                    bounce = int(4 * sin(min(flag_progress, 1.0) * pi))
                    tile_rect = tile_rect.move(0, -bounce)

                fill = (236, 230, 204)
                border = (166, 156, 124)
                if hidden:
                    fill = (128, 187, 104) if not hovered else (146, 203, 120)
                    border = (80, 122, 70)
                if hinted and hidden:
                    border = (246, 190, 77)
                if exploded:
                    fill = (245, 151, 117)
                    border = (163, 69, 48)

                if hinted and hidden:
                    pulse = 0.5 + 0.5 * sin(self.scene_time * 6.0 + row * 0.7 + col * 0.4)
                    self._draw_hint_pulse(surface, tile_rect, pulse)

                if reveal_progress is not None and not hidden:
                    glow_alpha = int(45 * (1.0 - min(reveal_progress, 1.0)))
                    self._draw_tile_glow(surface, tile_rect, (255, 245, 185, glow_alpha))

                pygame.draw.rect(surface, fill, tile_rect, border_radius=10)
                pygame.draw.rect(surface, border, tile_rect, width=2, border_radius=10)
                pygame.draw.line(surface, (255, 255, 255, 0), tile_rect.topleft, tile_rect.topright)

                if flagged and hidden:
                    self._draw_flag(surface, tile_rect)
                elif show_mine:
                    self._draw_mine(surface, tile_rect, exploded, explode_progress)
                elif not hidden:
                    number = visible_number(self.state, coord)
                    if number:
                        self._draw_number(surface, tile_rect, number)

    def _draw_control_panel(self, surface: pygame.Surface, rect: pygame.Rect) -> None:
        panel = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(panel, (255, 250, 235, 234), panel.get_rect(), border_radius=24)
        pygame.draw.rect(panel, (130, 173, 116), panel.get_rect(), width=3, border_radius=24)
        band_rect = pygame.Rect(0, 0, rect.width, 74)
        pygame.draw.rect(panel, (240, 245, 225, 210), band_rect, border_radius=24)
        title_font = pygame.font.SysFont("arialrounded", 24, bold=True)
        hint_font = pygame.font.SysFont("georgia", 17, bold=True)
        self._blit_center(panel, title_font, "Tool Basket", (rect.width // 2, 28), (42, 76, 48))
        tool_text = "Tap leaves to open" if self.active_tool == "open" else "Plant flowers to flag"
        self._blit_center(panel, hint_font, tool_text, (rect.width // 2, 54), (67, 97, 72))
        self._blit_center(panel, hint_font, "Cursor changes with the active tool.", (rect.width // 2, rect.height - 22), (67, 97, 72))
        surface.blit(panel, rect.topleft)

    def _draw_board_glow(self, surface: pygame.Surface, frame_rect: pygame.Rect) -> None:
        glow_surface = pygame.Surface((frame_rect.width + 40, frame_rect.height + 40), pygame.SRCALPHA)
        glow_rect = glow_surface.get_rect(center=frame_rect.center)
        pygame.draw.rect(glow_surface, (255, 242, 190, 34), glow_surface.get_rect().inflate(-12, -12), border_radius=34)
        surface.blit(glow_surface, glow_rect)

    def _draw_hint_pulse(self, surface: pygame.Surface, rect: pygame.Rect, pulse: float) -> None:
        ring_surface = pygame.Surface((rect.width + 18, rect.height + 18), pygame.SRCALPHA)
        ring_rect = ring_surface.get_rect(center=rect.center)
        color = (255, 211, 93, int(90 + 80 * pulse))
        pygame.draw.rect(ring_surface, color, ring_surface.get_rect().inflate(-8, -8), width=4, border_radius=14)
        surface.blit(ring_surface, ring_rect)

    def _draw_tile_glow(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        color: tuple[int, int, int, int],
    ) -> None:
        glow_surface = pygame.Surface((rect.width + 16, rect.height + 16), pygame.SRCALPHA)
        glow_rect = glow_surface.get_rect(center=rect.center)
        pygame.draw.rect(glow_surface, color, glow_surface.get_rect().inflate(-6, -6), border_radius=14)
        surface.blit(glow_surface, glow_rect)

    def _draw_flag(self, surface: pygame.Surface, rect: pygame.Rect) -> None:
        pole_x = rect.left + rect.width // 2 - 6
        pygame.draw.line(surface, (92, 73, 50), (pole_x, rect.top + 12), (pole_x, rect.bottom - 12), width=4)
        pygame.draw.polygon(
            surface,
            (233, 98, 107),
            [(pole_x + 2, rect.top + 12), (rect.right - 12, rect.top + 20), (pole_x + 2, rect.top + 30)],
        )
        pygame.draw.circle(surface, (255, 240, 175), (rect.right - 13, rect.top + 14), 4)

    def _draw_mine(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        exploded: bool,
        explode_progress: float | None,
    ) -> None:
        center = rect.center
        color = (199, 62, 44) if exploded else (67, 71, 79)
        pygame.draw.circle(surface, color, center, rect.width // 5)
        ray_scale = 1.0
        if explode_progress is not None:
            ray_scale = 1.0 + 0.7 * sin(min(explode_progress, 1.0) * pi)
        for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0), (1, 1), (-1, -1), (1, -1), (-1, 1)):
            pygame.draw.line(
                surface,
                color,
                center,
                (
                    center[0] + int(dx * (rect.width // 3) * ray_scale),
                    center[1] + int(dy * (rect.height // 3) * ray_scale),
                ),
                width=3,
            )
        if exploded and explode_progress is not None:
            spark_surface = pygame.Surface((rect.width + 40, rect.height + 40), pygame.SRCALPHA)
            spark_rect = spark_surface.get_rect(center=center)
            for index in range(8):
                angle = index * (pi / 4) + explode_progress * 2.2
                spark_x = int(spark_surface.get_rect().centerx + cos(angle) * (12 + 18 * explode_progress))
                spark_y = int(spark_surface.get_rect().centery + sin(angle) * (12 + 18 * explode_progress))
                pygame.draw.circle(spark_surface, (255, 218, 105, 120), (spark_x, spark_y), 4)
            surface.blit(spark_surface, spark_rect)

    def _draw_number(self, surface: pygame.Surface, rect: pygame.Rect, number: int) -> None:
        colors = {
            1: (58, 103, 196),
            2: (46, 138, 81),
            3: (196, 72, 72),
            4: (102, 74, 168),
            5: (190, 112, 48),
            6: (60, 136, 147),
            7: (78, 85, 92),
            8: (128, 88, 60),
        }
        font = pygame.font.SysFont("arialrounded", max(20, rect.width // 2), bold=True)
        text = font.render(str(number), True, colors.get(number, (44, 76, 52)))
        text_rect = text.get_rect(center=rect.center)
        surface.blit(text, text_rect)

    def _difficulty_buttons(self, runtime: Runtime) -> list[ButtonSpec]:
        width = runtime.config.window_width
        top = 160
        card_width = 220
        gap = 24
        left = (width - (card_width * 3 + gap * 2)) // 2
        buttons = []
        for index in range(3):
            rect = pygame.Rect(left + index * (card_width + gap), top, card_width, 170)
            buttons.append(ButtonSpec(button_id=f"difficulty-{index}", label="", rect=rect))
        return buttons

    def _menu_buttons(self, runtime: Runtime) -> list[ButtonSpec]:
        width = runtime.config.window_width
        return [
            ButtonSpec("start", "Start", pygame.Rect(width // 2 - 136, 392, 126, 48)),
            ButtonSpec("back", "Back", pygame.Rect(width // 2 + 10, 392, 126, 48)),
        ]

    def _tool_buttons(self, runtime: Runtime) -> list[ButtonSpec]:
        panel = self._control_panel_rect(runtime)
        left = panel.left + 26
        width = panel.width - 52
        top = panel.top + 88
        return [
            ButtonSpec("open", "Open", pygame.Rect(left, top, width, 50)),
            ButtonSpec("flag", "Flag", pygame.Rect(left, top + 64, width, 50)),
        ]

    def _action_buttons(self, runtime: Runtime) -> list[ButtonSpec]:
        panel = self._control_panel_rect(runtime)
        left = panel.left + 26
        width = panel.width - 52
        top = panel.top + 228
        return [
            ButtonSpec("hint", "Hint", pygame.Rect(left, top, width, 46)),
            ButtonSpec("restart", "Restart", pygame.Rect(left, top + 58, width, 46)),
            ButtonSpec("menu", "Menu", pygame.Rect(left, top + 116, width, 46)),
        ]

    def _result_buttons(self, runtime: Runtime) -> list[ButtonSpec]:
        return [
            ButtonSpec("play-again", "Play Again", pygame.Rect(286, 316, 120, 44)),
            ButtonSpec("choose-difficulty", "Boards", pygame.Rect(420, 316, 120, 44)),
            ButtonSpec("menu", "Menu", pygame.Rect(554, 316, 120, 44)),
        ]

    def _board_rect(self, runtime: Runtime) -> pygame.Rect:
        difficulty = self.state.difficulty
        board_size = 504
        cell_size = min(board_size // difficulty.cols, board_size // difficulty.rows)
        width = cell_size * difficulty.cols
        height = cell_size * difficulty.rows
        left = 54
        top = 128
        return pygame.Rect(left, top, width, height)

    def _control_panel_rect(self, runtime: Runtime) -> pygame.Rect:
        board_rect = self._board_rect(runtime)
        left = board_rect.right + 28
        top = board_rect.top + 6
        width = runtime.config.window_width - left - 40
        height = board_rect.height - 12
        return pygame.Rect(left, top, width, height)

    def _board_cell_from_pos(self, pos: tuple[int, int], runtime: Runtime) -> Coord | None:
        if self.view not in ("playing", "result"):
            return None
        board_rect = self._board_rect(runtime)
        if not board_rect.collidepoint(pos):
            return None
        cell_size = board_rect.width // self.state.difficulty.cols
        col = (pos[0] - board_rect.left) // cell_size
        row = (pos[1] - board_rect.top) // cell_size
        if 0 <= row < self.state.difficulty.rows and 0 <= col < self.state.difficulty.cols:
            return (row, col)
        return None

    def _draw_button(
        self, surface: pygame.Surface, rect: pygame.Rect, hovered: bool, selected: bool
    ) -> None:
        fill = (248, 243, 223) if selected else (247, 250, 238)
        if hovered:
            fill = (255, 248, 213) if selected else (238, 246, 227)
        border = (230, 187, 82) if selected else (130, 173, 116)
        pygame.draw.rect(surface, fill, rect, border_radius=16)
        pygame.draw.rect(surface, border, rect, width=2, border_radius=16)
        highlight_rect = pygame.Rect(rect.left + 8, rect.top + 6, rect.width - 16, max(10, rect.height // 3))
        highlight_surface = pygame.Surface(highlight_rect.size, pygame.SRCALPHA)
        pygame.draw.rect(highlight_surface, (255, 255, 255, 42), highlight_surface.get_rect(), border_radius=12)
        surface.blit(highlight_surface, highlight_rect.topleft)

    def _apply_cursor_for_view(self) -> None:
        if self.view != "playing":
            self._set_system_cursor(pygame.SYSTEM_CURSOR_ARROW)
            return
        self._set_system_cursor(self._active_cursor_constant())

    def _active_cursor_constant(self) -> int:
        if self.active_tool == "flag":
            return pygame.SYSTEM_CURSOR_CROSSHAIR
        return pygame.SYSTEM_CURSOR_HAND

    def _set_default_cursor(self) -> None:
        self._set_system_cursor(pygame.SYSTEM_CURSOR_ARROW)

    def _set_system_cursor(self, cursor_constant: int) -> None:
        try:
            pygame.mouse.set_cursor(pygame.cursors.Cursor(cursor_constant))
        except (pygame.error, TypeError):
            return

    def _effect_progress(self, coord: Coord, effect_type: str) -> float | None:
        for effect in reversed(self.tile_effects):
            if effect.coord == coord and effect.effect_type == effect_type and effect.delay <= 0.0:
                return min(1.0, effect.elapsed / effect.duration)
        return None

    def _ensure_sound_bank(self) -> None:
        if self._sound_ready:
            return
        self._sound_ready = True
        try:
            if pygame.mixer.get_init() is None:
                pygame.mixer.init(frequency=22050, size=-16, channels=1)
            self._sound_bank = {
                "open": self._build_tone_sound((523.25,), 0.08, 0.13),
                "cascade": self._build_tone_sound((523.25, 659.25, 783.99), 0.13, 0.14),
                "flag-on": self._build_tone_sound((392.0, 523.25), 0.09, 0.13),
                "flag-off": self._build_tone_sound((523.25, 392.0), 0.09, 0.12),
                "hint": self._build_tone_sound((659.25, 783.99), 0.12, 0.11),
                "explode": self._build_tone_sound((220.0, 174.61, 261.63), 0.28, 0.15),
                "win": self._build_tone_sound((523.25, 659.25, 783.99, 1046.5), 0.24, 0.16),
                "blocked": self._build_tone_sound((277.18,), 0.06, 0.08),
            }
            self._sound_enabled = True
        except pygame.error:
            self._sound_enabled = False
            self._sound_bank = {}

    def _build_tone_sound(
        self,
        frequencies: tuple[float, ...],
        duration: float,
        volume: float,
    ) -> pygame.mixer.Sound:
        mixer_state = pygame.mixer.get_init()
        if mixer_state is None:
            raise pygame.error("Mixer is not initialized.")
        sample_rate = mixer_state[0]
        total_samples = max(1, int(sample_rate * duration))
        samples = array("h")
        attack = max(1, int(total_samples * 0.08))
        release = max(1, int(total_samples * 0.2))

        for index in range(total_samples):
            t = index / sample_rate
            if index < attack:
                envelope = index / attack
            elif index > total_samples - release:
                envelope = max(0.0, (total_samples - index) / release)
            else:
                envelope = 1.0
            sample_value = 0.0
            for freq_index, frequency in enumerate(frequencies):
                phase = 0.5 * freq_index
                sample_value += sin(2.0 * pi * frequency * t + phase)
            sample_value /= max(len(frequencies), 1)
            sample_value *= envelope * volume
            samples.append(int(max(-1.0, min(1.0, sample_value)) * 32767))

        return pygame.mixer.Sound(buffer=samples.tobytes())

    def _play_sound(self, sound_name: str) -> None:
        if not self._sound_enabled:
            return
        sound = self._sound_bank.get(sound_name)
        if sound is not None:
            sound.play()

    def _blit_center(
        self,
        surface: pygame.Surface,
        font: pygame.font.Font,
        text: str,
        center: tuple[int, int],
        color: tuple[int, int, int],
    ) -> None:
        rendered = font.render(text, True, color)
        rect = rendered.get_rect(center=center)
        surface.blit(rendered, rect)

    def _blit_text(
        self,
        surface: pygame.Surface,
        font: pygame.font.Font,
        text: str,
        pos: tuple[int, int],
        color: tuple[int, int, int],
    ) -> None:
        surface.blit(font.render(text, True, color), pos)