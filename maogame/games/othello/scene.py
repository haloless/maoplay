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
    Disk,
    apply_move,
    apply_pass,
    can_player_move,
    choose_cpu_move,
    is_terminal,
    legal_moves,
    new_game_state,
    undo_one_step,
    undo_to_player_turn,
)


@dataclass
class ActionButton:
    button_id: str
    label: str
    rect: pygame.Rect
    enabled: bool = True


@dataclass
class CellAnimation:
    coord: Coord
    from_disk: Disk
    to_disk: Disk
    duration: float
    delay: float = 0.0
    elapsed: float = 0.0


class OthelloScene(Scene):
    placement_duration = 0.18
    flip_duration = 0.22
    undo_duration = 0.16
    cpu_delay = 0.42

    def on_enter(self, runtime: Runtime) -> None:
        self._ensure_sound_bank()

    def render(self, surface: pygame.Surface, runtime: Runtime) -> None:
        self._draw_background(surface, runtime)

        if self.view == "mode-select":
            self._render_mode_select(surface, runtime)
            return

        if self.view == "setup":
            self._render_setup(surface, runtime)
            return

        self._render_board_scene(surface, runtime)
        if self.view == "result":
            self._render_result_overlay(surface, runtime)

    def __init__(self) -> None:
        self.view = "mode-select"
        self.game_mode = "hvpc"
        self.human_side = Disk.BLACK
        self.hints_enabled = True
        self.state = new_game_state()
        self.hover_cell: Coord | None = None
        self.status_message = "Choose a mode to begin."
        self.pass_banner_text = ""
        self.pass_banner_timer = 0.0
        self.cpu_think_timer = 0.0
        self.post_action_pending = False
        self.animations: list[CellAnimation] = []
        self.scene_time = 0.0
        self.result_overlay_timer = 0.0
        self.last_move_highlight: Coord | None = None
        self.last_move_highlight_timer = 0.0
        self._sound_ready = False
        self._sound_enabled = False
        self._sound_bank: dict[str, pygame.mixer.Sound] = {}

    def handle_event(
        self, event: pygame.event.Event, runtime: Runtime
    ) -> SceneTransition | None:
        if event.type == pygame.MOUSEMOTION:
            self._handle_mouse_motion(event.pos, runtime)
            return None

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            return self._handle_mouse_down(event.pos, runtime)

        if event.type != pygame.KEYDOWN:
            return None

        if is_back_key(event):
            if self.view == "mode-select":
                return SceneTransition(next_scene=runtime.launcher_scene())
            if self.view == "setup":
                self.view = "mode-select"
                self.status_message = "Choose a mode to begin."
                return None
            return SceneTransition(next_scene=runtime.launcher_scene())

        if self.view in ("playing", "result"):
            if event.key == pygame.K_u:
                self._handle_undo()
            elif event.key == pygame.K_h:
                self.hints_enabled = not self.hints_enabled
        return None

    def update(self, dt: float, runtime: Runtime) -> SceneTransition | None:
        self.scene_time += dt
        if self.pass_banner_timer > 0.0:
            self.pass_banner_timer = max(0.0, self.pass_banner_timer - dt)
        if self.last_move_highlight_timer > 0.0:
            self.last_move_highlight_timer = max(0.0, self.last_move_highlight_timer - dt)
            if self.last_move_highlight_timer == 0.0:
                self.last_move_highlight = None

        if self.view == "result":
            self.result_overlay_timer = min(1.0, self.result_overlay_timer + dt / 0.48)
        else:
            self.result_overlay_timer = 0.0

        self._tick_animations(dt)
        if self.animations:
            return None

        if self.post_action_pending and self.view == "playing":
            self._resolve_after_turn()
            return None

        if self.cpu_think_timer > 0.0:
            self.cpu_think_timer = max(0.0, self.cpu_think_timer - dt)
            if self.cpu_think_timer == 0.0 and self._is_cpu_turn():
                self._perform_cpu_turn()

        return None

    def _handle_mouse_motion(self, pos: tuple[int, int], runtime: Runtime) -> None:
        if self.view not in ("playing", "result"):
            self.hover_cell = None
            return
        self.hover_cell = self._board_cell_from_pos(pos, runtime)

    def _handle_mouse_down(
        self, pos: tuple[int, int], runtime: Runtime
    ) -> SceneTransition | None:
        if self.view == "mode-select":
            for button in self._mode_buttons(runtime):
                if button.rect.collidepoint(pos):
                    self.game_mode = button.button_id
                    self.view = "setup"
                    self.status_message = "Choose options and start the match."
                    return None
            return None

        if self.view == "setup":
            for button in self._setup_buttons(runtime):
                if not button.rect.collidepoint(pos) or not button.enabled:
                    continue
                if button.button_id == "back":
                    self.view = "mode-select"
                    self.status_message = "Choose a mode to begin."
                    return None
                if button.button_id == "side-black":
                    self.human_side = Disk.BLACK
                    return None
                if button.button_id == "side-white":
                    self.human_side = Disk.WHITE
                    return None
                if button.button_id == "toggle-hints":
                    self.hints_enabled = not self.hints_enabled
                    return None
                if button.button_id == "start":
                    self._start_match()
                    return None
            return None

        if self.view == "result":
            for button in self._result_buttons(runtime):
                if not button.rect.collidepoint(pos):
                    continue
                if button.button_id == "play-again":
                    self._start_match()
                    return None
                return SceneTransition(next_scene=runtime.launcher_scene())

        for button in self._control_buttons(runtime):
            if not button.rect.collidepoint(pos) or not button.enabled:
                continue
            if button.button_id == "undo":
                self._handle_undo()
                return None
            if button.button_id == "hints":
                self.hints_enabled = not self.hints_enabled
                return None
            if button.button_id == "menu":
                return SceneTransition(next_scene=runtime.launcher_scene())

        if self.view != "playing" or self._board_input_locked():
            return None

        coord = self._board_cell_from_pos(pos, runtime)
        if coord is None:
            return None
        if coord not in set(legal_moves(self.state, self.state.active_side)):
            self.status_message = "That square is not a legal move."
            return None

        self._perform_human_move(coord)
        return None

    def _start_match(self) -> None:
        self.state = new_game_state()
        self.hover_cell = None
        self.pass_banner_text = ""
        self.pass_banner_timer = 0.0
        self.cpu_think_timer = 0.0
        self.post_action_pending = True
        self.animations = []
        self.result_overlay_timer = 0.0
        self.last_move_highlight = None
        self.last_move_highlight_timer = 0.0
        self.view = "playing"
        if self.game_mode == "hvpc":
            side_text = "Black" if self.human_side == Disk.BLACK else "White"
            self.status_message = f"Human vs CPU. You are {side_text}."
        else:
            self.status_message = "Human vs Human match started."

    def _perform_human_move(self, coord: Coord) -> None:
        previous_state = self.state
        self.state = apply_move(self.state, self.state.active_side, coord)
        self.status_message = f"{self._side_label(previous_state.active_side)} placed at {self._coord_label(coord)}."
        self._queue_move_animations(previous_state, self.state)
        self.post_action_pending = True
        self.cpu_think_timer = 0.0

    def _perform_cpu_turn(self) -> None:
        move = choose_cpu_move(self.state, self.state.active_side)
        if move is None:
            self.state = apply_pass(self.state, self.state.active_side)
            self.pass_banner_text = f"{self._side_label(self.state.last_move.side)} must pass."
            self.pass_banner_timer = 1.0
            self.post_action_pending = True
            self.status_message = "CPU had no legal move."
            self._play_sound("pass")
            return

        previous_state = self.state
        self.state = apply_move(self.state, self.state.active_side, move)
        self.status_message = f"CPU played {self._coord_label(move)}."
        self._queue_move_animations(previous_state, self.state)
        self.post_action_pending = True

    def _resolve_after_turn(self) -> None:
        if is_terminal(self.state):
            self.view = "result"
            self.post_action_pending = False
            self.cpu_think_timer = 0.0
            self.result_overlay_timer = 0.0
            self._play_sound("draw" if self.state.black_count == self.state.white_count else "win")
            return

        active_side = self.state.active_side
        if not can_player_move(self.state, active_side):
            self.state = apply_pass(self.state, active_side)
            self.pass_banner_text = f"{self._side_label(active_side)} has no legal move. Turn passes."
            self.pass_banner_timer = 1.2
            self.status_message = self.pass_banner_text
            self.post_action_pending = True
            self.cpu_think_timer = 0.0
            self._play_sound("pass")
            return

        self.post_action_pending = False
        if self._is_cpu_turn():
            self.cpu_think_timer = self.cpu_delay
            self.status_message = "CPU is thinking..."
        else:
            self.cpu_think_timer = 0.0

    def _handle_undo(self) -> None:
        if self.view != "playing":
            return
        if self.animations:
            return

        previous_state = self.state
        if self.game_mode == "hvpc":
            restored_state = undo_to_player_turn(self.state, self.human_side)
        else:
            restored_state = undo_one_step(self.state)

        if restored_state == previous_state:
            self.status_message = "Nothing to undo."
            return

        self.state = restored_state
        self.cpu_think_timer = 0.0
        self.post_action_pending = False
        self.pass_banner_timer = 0.0
        self.pass_banner_text = ""
        self._queue_undo_animations(previous_state, restored_state)
        self.status_message = "Move undone."
        self._play_sound("undo")

    def _tick_animations(self, dt: float) -> None:
        if not self.animations:
            return

        remaining: list[CellAnimation] = []
        for animation in self.animations:
            if animation.delay > 0.0:
                animation.delay = max(0.0, animation.delay - dt)
                if animation.delay > 0.0:
                    remaining.append(animation)
                    continue
            animation.elapsed += dt
            if animation.elapsed < animation.duration:
                remaining.append(animation)
        self.animations = remaining

    def _queue_move_animations(self, previous_state: BoardState, next_state: BoardState) -> None:
        move = next_state.last_move
        if move is None or move.was_pass or move.coord is None:
            self.animations = []
            return

        self.last_move_highlight = move.coord
        self.last_move_highlight_timer = 0.6
        self._play_sound("place")
        if move.flipped_coords:
            self._play_sound("flip")

        animations = [
            CellAnimation(
                coord=move.coord,
                from_disk=Disk.EMPTY,
                to_disk=move.side,
                duration=self.placement_duration,
            )
        ]
        for index, coord in enumerate(move.flipped_coords):
            row, col = coord
            animations.append(
                CellAnimation(
                    coord=coord,
                    from_disk=previous_state.board[row][col],
                    to_disk=next_state.board[row][col],
                    duration=self.flip_duration,
                    delay=0.025 * index,
                )
            )
        self.animations = animations

    def _queue_undo_animations(self, previous_state: BoardState, restored_state: BoardState) -> None:
        animations: list[CellAnimation] = []
        for row in range(8):
            for col in range(8):
                before_disk = previous_state.board[row][col]
                after_disk = restored_state.board[row][col]
                if before_disk == after_disk:
                    continue
                animations.append(
                    CellAnimation(
                        coord=(row, col),
                        from_disk=before_disk,
                        to_disk=after_disk,
                        duration=self.undo_duration,
                        delay=0.01 * (row + col),
                    )
                )
        self.animations = animations
        self.last_move_highlight = None
        self.last_move_highlight_timer = 0.0

    def _board_input_locked(self) -> bool:
        return (
            self.animations
            or self.post_action_pending
            or self.cpu_think_timer > 0.0
            or self._is_cpu_turn()
        )

    def _is_cpu_turn(self) -> bool:
        return self.view == "playing" and self.game_mode == "hvpc" and self.state.active_side != self.human_side

    def _draw_background(self, surface: pygame.Surface, runtime: Runtime) -> None:
        width = runtime.config.window_width
        height = runtime.config.window_height
        top = (8, 20, 32)
        bottom = (3, 10, 18)
        for y in range(height):
            blend = y / max(height - 1, 1)
            color = (
                int(top[0] + (bottom[0] - top[0]) * blend),
                int(top[1] + (bottom[1] - top[1]) * blend),
                int(top[2] + (bottom[2] - top[2]) * blend),
            )
            pygame.draw.line(surface, color, (0, y), (width, y))

        glow_surface = pygame.Surface((width, height), pygame.SRCALPHA)
        pygame.draw.circle(glow_surface, (0, 220, 180, 36), (120, 90), 180)
        pygame.draw.circle(glow_surface, (26, 120, 255, 28), (width - 120, height - 90), 220)
        drift_x = int(40 * sin(self.scene_time * 0.7))
        drift_y = int(24 * sin(self.scene_time * 0.5 + 1.4))
        pygame.draw.circle(
            glow_surface,
            (255, 216, 100, 18),
            (width // 2 + drift_x, height // 2 + drift_y),
            210,
        )
        for index in range(16):
            x = (index * 137) % width
            y = (index * 83 + 40) % height
            alpha = 18 + int(10 * sin(self.scene_time * 1.1 + index))
            pygame.draw.circle(glow_surface, (190, 244, 255, max(alpha, 6)), (x, y), 2)
        surface.blit(glow_surface, (0, 0))

        scan_surface = pygame.Surface((width, height), pygame.SRCALPHA)
        for y in range(0, height, 6):
            pygame.draw.line(scan_surface, (255, 255, 255, 6), (0, y), (width, y))
        surface.blit(scan_surface, (0, 0))

    def _render_mode_select(self, surface: pygame.Surface, runtime: Runtime) -> None:
        width = runtime.config.window_width
        title_font = runtime.assets.font(54, bold=True)
        body_font = runtime.assets.font(22)
        card_title_font = runtime.assets.font(28, bold=True)
        card_body_font = runtime.assets.font(20)

        self._blit_center(surface, title_font, "Neon Othello", (width // 2, 82), (230, 245, 252))
        self._blit_center(
            surface,
            body_font,
            "Pick a mode. Mouse play, legal-move hints, undo, and animated flips are enabled.",
            (width // 2, 122),
            (173, 208, 220),
        )

        mouse_pos = pygame.mouse.get_pos()
        descriptions = {
            "hvh": "Two local players share the same board.",
            "hvpc": "Play against a deterministic simple CPU.",
        }
        for button in self._mode_buttons(runtime):
            hovered = button.rect.collidepoint(mouse_pos)
            self._draw_panel(surface, button.rect, hovered)
            self._blit_center(surface, card_title_font, button.label, (button.rect.centerx, button.rect.top + 48), (236, 247, 250))
            self._blit_center(surface, card_body_font, descriptions[button.button_id], (button.rect.centerx, button.rect.top + 98), (160, 198, 206))

        self._blit_center(surface, body_font, self.status_message, (width // 2, 560), (125, 185, 192))

    def _render_setup(self, surface: pygame.Surface, runtime: Runtime) -> None:
        width = runtime.config.window_width
        title_font = runtime.assets.font(44, bold=True)
        body_font = runtime.assets.font(22)
        section_font = runtime.assets.font(24, bold=True)

        panel_rect = pygame.Rect(170, 110, width - 340, 400)
        self._draw_panel(surface, panel_rect, False)

        self._blit_center(surface, title_font, "Match Setup", (width // 2, 150), (236, 247, 250))
        mode_label = "Human vs CPU" if self.game_mode == "hvpc" else "Human vs Human"
        self._blit_center(surface, body_font, mode_label, (width // 2, 184), (150, 208, 216))

        mouse_pos = pygame.mouse.get_pos()
        if self.game_mode == "hvpc":
            self._blit_center(surface, section_font, "Choose your side", (width // 2, 244), (226, 240, 246))

        for button in self._setup_buttons(runtime):
            hovered = button.rect.collidepoint(mouse_pos)
            selected = False
            if button.button_id == "side-black" and self.human_side == Disk.BLACK:
                selected = True
            if button.button_id == "side-white" and self.human_side == Disk.WHITE:
                selected = True
            if button.button_id == "toggle-hints" and self.hints_enabled:
                selected = True
            self._draw_button(surface, button, hovered, selected)

        hint_text = "Hints start ON" if self.hints_enabled else "Hints start OFF"
        self._blit_center(surface, body_font, hint_text, (width // 2, 380), (150, 208, 216))
        self._blit_center(surface, body_font, self.status_message, (width // 2, 470), (150, 208, 216))

    def _render_board_scene(self, surface: pygame.Surface, runtime: Runtime) -> None:
        board_rect = self._board_rect(runtime)
        panel_rect = self._panel_rect(runtime)
        title_font = runtime.assets.font(42, bold=True)
        body_font = runtime.assets.font(22)
        stat_font = runtime.assets.font(24, bold=True)
        small_font = runtime.assets.font(18)

        self._blit_text(surface, title_font, "Neon Othello", (56, 34), (235, 246, 250))
        self._blit_text(surface, body_font, self._mode_label(), (58, 74), (145, 204, 212))

        self._draw_panel(surface, panel_rect, False)
        self._draw_board(surface, board_rect)
        self._draw_last_move_highlight(surface, board_rect)
        self._draw_disks(surface, board_rect)
        self._draw_hints_and_hover(surface, board_rect)

        black_count, white_count = self.state.black_count, self.state.white_count
        self._blit_text(surface, stat_font, f"Black: {black_count}", (panel_rect.left + 24, panel_rect.top + 28), (243, 246, 249))
        self._blit_text(surface, stat_font, f"White: {white_count}", (panel_rect.left + 24, panel_rect.top + 64), (243, 246, 249))

        turn_text = self._current_turn_text()
        turn_color = (120, 227, 177) if not self._is_cpu_turn() else (253, 197, 95)
        self._blit_text(surface, stat_font, turn_text, (panel_rect.left + 24, panel_rect.top + 128), turn_color)

        info_lines = (
            self.status_message,
            "Mouse: click a glowing legal square to place.",
            "U: undo    H: hint toggle    Esc: menu",
        )
        for index, line in enumerate(info_lines):
            self._blit_text(
                surface,
                small_font,
                line,
                (panel_rect.left + 24, panel_rect.top + 176 + index * 24),
                (154, 193, 200),
            )

        mouse_pos = pygame.mouse.get_pos()
        for button in self._control_buttons(runtime):
            hovered = button.rect.collidepoint(mouse_pos)
            selected = button.button_id == "hints" and self.hints_enabled
            self._draw_button(surface, button, hovered, selected)

        if self.pass_banner_timer > 0.0 and self.pass_banner_text:
            banner_rect = pygame.Rect(board_rect.left, board_rect.top - 52, board_rect.width, 38)
            overlay = pygame.Surface((banner_rect.width, banner_rect.height), pygame.SRCALPHA)
            overlay.fill((8, 18, 28, 210))
            pygame.draw.rect(overlay, (65, 189, 201, 170), overlay.get_rect(), width=2, border_radius=16)
            surface.blit(overlay, banner_rect.topleft)
            self._blit_center(surface, small_font, self.pass_banner_text, banner_rect.center, (228, 244, 250))

    def _render_result_overlay(self, surface: pygame.Surface, runtime: Runtime) -> None:
        width = runtime.config.window_width
        height = runtime.config.window_height
        progress = self._ease_out_back(self.result_overlay_timer)

        overlay = pygame.Surface((width, height), pygame.SRCALPHA)
        overlay.fill((4, 10, 16, int(190 * min(progress, 1.0))))
        surface.blit(overlay, (0, 0))

        panel_rect = pygame.Rect(width // 2 - 220, height // 2 - 160, 440, 300)
        panel_rect.inflate_ip(int(28 * (1.0 - progress)), int(18 * (1.0 - progress)))
        panel_rect.move_ip(0, int(26 * (1.0 - progress)))
        self._draw_panel(surface, panel_rect, True)
        self._draw_result_burst(surface, panel_rect, progress)

        title_font = runtime.assets.font(40, bold=True)
        body_font = runtime.assets.font(24)
        small_font = runtime.assets.font(20)
        count_font = runtime.assets.font(28, bold=True)

        winner_color = (240, 214, 120) if self.state.black_count != self.state.white_count else (190, 235, 244)
        winner_y = panel_rect.top + 56 + int(8 * sin(self.scene_time * 4.0) * progress)

        self._blit_center(surface, title_font, self._winner_text(), (panel_rect.centerx, winner_y), winner_color)
        self._blit_center(
            surface,
            body_font,
            f"Final score  Black {self.state.black_count}  White {self.state.white_count}",
            (panel_rect.centerx, panel_rect.top + 110),
            (170, 209, 216),
        )
        lead_text = self._lead_text()
        self._blit_center(surface, count_font, lead_text, (panel_rect.centerx, panel_rect.top + 152), (228, 242, 246))
        self._blit_center(surface, small_font, "Undo is disabled after the match ends.", (panel_rect.centerx, panel_rect.top + 214), (146, 186, 192))
        self._blit_center(surface, small_font, "Play again for another neon match.", (panel_rect.centerx, panel_rect.top + 242), (146, 186, 192))

        mouse_pos = pygame.mouse.get_pos()
        for button in self._result_buttons(runtime):
            hovered = button.rect.collidepoint(mouse_pos)
            self._draw_button(surface, button, hovered, False)

    def _draw_board(self, surface: pygame.Surface, board_rect: pygame.Rect) -> None:
        pulse = 0.5 + 0.5 * sin(self.scene_time * 2.1)
        outer_rect = board_rect.inflate(26, 26)
        outer_surface = pygame.Surface((outer_rect.width, outer_rect.height), pygame.SRCALPHA)
        pygame.draw.rect(outer_surface, (6, 30, 36, 220), outer_surface.get_rect(), border_radius=34)
        pygame.draw.rect(
            outer_surface,
            (68, 235, 214, 110 + int(35 * pulse)),
            outer_surface.get_rect(),
            width=3,
            border_radius=34,
        )
        surface.blit(outer_surface, outer_rect.topleft)

        pygame.draw.rect(surface, (10, 40, 44), board_rect.inflate(20, 20), border_radius=30)
        pygame.draw.rect(surface, (16, 72, 74), board_rect, border_radius=24)
        pygame.draw.rect(surface, (87, 242, 217), board_rect, width=3, border_radius=24)

        cell_size = board_rect.width // 8
        for row in range(8):
            for col in range(8):
                cell_rect = pygame.Rect(
                    board_rect.left + col * cell_size,
                    board_rect.top + row * cell_size,
                    cell_size,
                    cell_size,
                )
                tint = (20, 92, 88) if (row + col) % 2 == 0 else (18, 82, 80)
                pygame.draw.rect(surface, tint, cell_rect)
                highlight_alpha = 22 if (row + col) % 2 == 0 else 12
                highlight_surface = pygame.Surface((cell_rect.width, cell_rect.height), pygame.SRCALPHA)
                pygame.draw.rect(highlight_surface, (255, 255, 255, highlight_alpha), highlight_surface.get_rect().inflate(-2, -cell_rect.height // 2), border_radius=10)
                surface.blit(highlight_surface, cell_rect.topleft)
                pygame.draw.rect(surface, (32, 123, 118), cell_rect, width=1)

        marker_radius = max(4, cell_size // 10)
        for row in (1, 6):
            for col in (1, 6):
                center = (
                    board_rect.left + col * cell_size + cell_size // 2,
                    board_rect.top + row * cell_size + cell_size // 2,
                )
                pygame.draw.circle(surface, (104, 232, 218), center, marker_radius)

    def _draw_last_move_highlight(self, surface: pygame.Surface, board_rect: pygame.Rect) -> None:
        if self.last_move_highlight is None or self.last_move_highlight_timer <= 0.0:
            return

        cell_size = board_rect.width // 8
        row, col = self.last_move_highlight
        cell_rect = pygame.Rect(
            board_rect.left + col * cell_size,
            board_rect.top + row * cell_size,
            cell_size,
            cell_size,
        )
        progress = self.last_move_highlight_timer / 0.6
        overlay = pygame.Surface((cell_rect.width, cell_rect.height), pygame.SRCALPHA)
        alpha = int(110 * progress)
        pygame.draw.rect(overlay, (248, 210, 108, alpha), overlay.get_rect(), border_radius=12)
        surface.blit(overlay, cell_rect.topleft)
        center = cell_rect.center
        radius = int(cell_size * (0.24 + 0.2 * (1.0 - progress)))
        pygame.draw.circle(surface, (255, 233, 152), center, radius, width=2)

    def _draw_disks(self, surface: pygame.Surface, board_rect: pygame.Rect) -> None:
        cell_size = board_rect.width // 8
        active_animations = {
            animation.coord: animation
            for animation in self.animations
            if animation.delay == 0.0
        }
        for row in range(8):
            for col in range(8):
                cell_rect = pygame.Rect(
                    board_rect.left + col * cell_size,
                    board_rect.top + row * cell_size,
                    cell_size,
                    cell_size,
                )
                animation = active_animations.get((row, col))
                if animation is not None:
                    self._draw_animated_disk(surface, cell_rect, animation)
                    continue
                disk = self.state.board[row][col]
                if disk != Disk.EMPTY:
                    self._draw_disk(surface, cell_rect, disk)

    def _draw_hints_and_hover(self, surface: pygame.Surface, board_rect: pygame.Rect) -> None:
        legal = set(legal_moves(self.state, self.state.active_side)) if self.view == "playing" else set()
        cell_size = board_rect.width // 8
        hint_pulse = 0.5 + 0.5 * sin(self.scene_time * 4.2)

        if self.hints_enabled:
            for row, col in legal:
                center = (
                    board_rect.left + col * cell_size + cell_size // 2,
                    board_rect.top + row * cell_size + cell_size // 2,
                )
                inner_radius = max(6, cell_size // 8)
                outer_radius = max(12, cell_size // 6) + int(4 * hint_pulse)
                pygame.draw.circle(surface, (239, 205, 118), center, inner_radius, width=2)
                ring_surface = pygame.Surface((outer_radius * 2 + 8, outer_radius * 2 + 8), pygame.SRCALPHA)
                pygame.draw.circle(
                    ring_surface,
                    (239, 205, 118, 54 + int(36 * hint_pulse)),
                    ring_surface.get_rect().center,
                    outer_radius,
                    width=2,
                )
                surface.blit(ring_surface, ring_surface.get_rect(center=center))

        if (
            self.hover_cell is not None
            and self.hover_cell in legal
            and not self._board_input_locked()
        ):
            row, col = self.hover_cell
            cell_rect = pygame.Rect(
                board_rect.left + col * cell_size,
                board_rect.top + row * cell_size,
                cell_size,
                cell_size,
            )
            self._draw_disk(surface, cell_rect, self.state.active_side, alpha=120)

    def _draw_animated_disk(
        self,
        surface: pygame.Surface,
        cell_rect: pygame.Rect,
        animation: CellAnimation,
    ) -> None:
        progress = min(1.0, animation.elapsed / max(animation.duration, 0.001))

        if animation.from_disk == Disk.EMPTY and animation.to_disk != Disk.EMPTY:
            eased = self._ease_out_back(progress)
            scale = 0.2 + 0.8 * eased
            glow_alpha = int(140 * (1.0 - progress))
            y_offset = int((1.0 - self._ease_out(progress)) * -18)
            self._draw_disk(
                surface,
                cell_rect,
                animation.to_disk,
                scale=scale,
                glow_alpha=glow_alpha,
                y_offset=y_offset,
            )
            return

        if animation.to_disk == Disk.EMPTY and animation.from_disk != Disk.EMPTY:
            scale = max(0.1, 1.0 - self._ease_in_out(progress))
            alpha = int(255 * (1.0 - progress))
            self._draw_disk(surface, cell_rect, animation.from_disk, scale=scale, alpha=alpha)
            return

        if progress < 0.5:
            phase = self._ease_in_out(progress / 0.5)
            scale_x = max(0.08, 1.0 - phase)
            self._draw_disk(surface, cell_rect, animation.from_disk, scale_x=scale_x, scale_y=0.94)
        else:
            phase = self._ease_out((progress - 0.5) / 0.5)
            scale_x = max(0.08, phase)
            glow_alpha = int(130 * (1.0 - phase))
            self._draw_disk(
                surface,
                cell_rect,
                animation.to_disk,
                scale_x=scale_x,
                scale_y=0.94,
                glow_alpha=glow_alpha,
            )

    def _draw_disk(
        self,
        surface: pygame.Surface,
        cell_rect: pygame.Rect,
        disk: Disk,
        *,
        scale: float = 1.0,
        scale_x: float = 1.0,
        scale_y: float = 1.0,
        alpha: int = 255,
        glow_alpha: int = 0,
        y_offset: int = 0,
    ) -> None:
        if disk == Disk.EMPTY:
            return

        base_color = (18, 22, 28) if disk == Disk.BLACK else (242, 246, 248)
        shadow_color = (0, 0, 0, 70)
        highlight_color = (100, 230, 230, min(glow_alpha, 120)) if disk == Disk.BLACK else (255, 255, 255, min(glow_alpha, 120))

        disk_surface = pygame.Surface((cell_rect.width, cell_rect.height), pygame.SRCALPHA)
        scaled_width = max(6, int(cell_rect.width * 0.72 * scale * scale_x))
        scaled_height = max(6, int(cell_rect.height * 0.72 * scale * scale_y))
        disk_rect = pygame.Rect(0, 0, scaled_width, scaled_height)
        disk_rect.center = (cell_rect.width // 2, cell_rect.height // 2 + y_offset)

        shadow_rect = disk_rect.move(0, 4)
        pygame.draw.ellipse(disk_surface, shadow_color, shadow_rect)

        if glow_alpha > 0:
            glow_rect = disk_rect.inflate(12, 12)
            pygame.draw.ellipse(disk_surface, highlight_color, glow_rect)

        pygame.draw.ellipse(disk_surface, (*base_color, alpha), disk_rect)
        rim_color = (92, 242, 226, alpha) if disk == Disk.BLACK else (180, 210, 220, alpha)
        pygame.draw.ellipse(disk_surface, rim_color, disk_rect, width=2)

        shine_rect = pygame.Rect(disk_rect.left + 6, disk_rect.top + 6, max(6, disk_rect.width // 3), max(6, disk_rect.height // 4))
        shine_color = (255, 255, 255, min(alpha, 95)) if disk == Disk.BLACK else (255, 255, 255, min(alpha, 150))
        pygame.draw.ellipse(disk_surface, shine_color, shine_rect)
        surface.blit(disk_surface, cell_rect.topleft)

    def _draw_panel(self, surface: pygame.Surface, rect: pygame.Rect, emphasized: bool) -> None:
        panel_surface = pygame.Surface((rect.width, rect.height), pygame.SRCALPHA)
        fill = (7, 16, 28, 218) if emphasized else (6, 18, 30, 196)
        border = (88, 242, 217, 220) if emphasized else (65, 189, 201, 170)
        pygame.draw.rect(panel_surface, fill, panel_surface.get_rect(), border_radius=26)
        inner_rect = panel_surface.get_rect().inflate(-18, -18)
        pygame.draw.rect(panel_surface, (255, 255, 255, 10), inner_rect, border_radius=20)
        pygame.draw.rect(panel_surface, border, panel_surface.get_rect(), width=2, border_radius=26)
        surface.blit(panel_surface, rect.topleft)

    def _draw_button(
        self,
        surface: pygame.Surface,
        button: ActionButton,
        hovered: bool,
        selected: bool,
    ) -> None:
        fill = (17, 60, 74)
        border = (82, 188, 202)
        text_color = (221, 239, 244)
        if selected:
            fill = (26, 110, 118)
            border = (240, 208, 108)
        elif hovered and button.enabled:
            fill = (23, 79, 89)
            border = (104, 228, 220)
        elif not button.enabled:
            fill = (24, 40, 50)
            border = (52, 80, 92)
            text_color = (118, 143, 152)

        pygame.draw.rect(surface, fill, button.rect, border_radius=18)
        pygame.draw.rect(surface, border, button.rect, width=2, border_radius=18)
        font = pygame.font.SysFont(None, 28)
        self._blit_center(surface, font, button.label, button.rect.center, text_color)

    def _mode_buttons(self, runtime: Runtime) -> list[ActionButton]:
        width = runtime.config.window_width
        top = 220
        button_width = 280
        button_height = 150
        gap = 34
        total_width = button_width * 2 + gap
        left = width // 2 - total_width // 2
        return [
            ActionButton("hvh", "Human vs Human", pygame.Rect(left, top, button_width, button_height)),
            ActionButton("hvpc", "Human vs CPU", pygame.Rect(left + button_width + gap, top, button_width, button_height)),
        ]

    def _setup_buttons(self, runtime: Runtime) -> list[ActionButton]:
        width = runtime.config.window_width
        buttons = [
            ActionButton("back", "Back", pygame.Rect(width // 2 - 260, 420, 110, 44)),
            ActionButton("toggle-hints", "Hints", pygame.Rect(width // 2 - 70, 330, 140, 48)),
            ActionButton("start", "Start Match", pygame.Rect(width // 2 + 120, 420, 160, 48)),
        ]
        if self.game_mode == "hvpc":
            buttons.extend(
                [
                    ActionButton("side-black", "Play Black", pygame.Rect(width // 2 - 180, 270, 150, 48)),
                    ActionButton("side-white", "Play White", pygame.Rect(width // 2 + 30, 270, 150, 48)),
                ]
            )
        return buttons

    def _control_buttons(self, runtime: Runtime) -> list[ActionButton]:
        panel_rect = self._panel_rect(runtime)
        button_width = panel_rect.width - 48
        top = panel_rect.bottom - 158
        return [
            ActionButton("undo", "Undo", pygame.Rect(panel_rect.left + 24, top, button_width, 44), enabled=bool(self.state.history) and not self.animations),
            ActionButton("hints", "Hints", pygame.Rect(panel_rect.left + 24, top + 54, button_width, 44)),
            ActionButton("menu", "Back to Menu", pygame.Rect(panel_rect.left + 24, top + 108, button_width, 44)),
        ]

    def _result_buttons(self, runtime: Runtime) -> list[ActionButton]:
        width = runtime.config.window_width
        height = runtime.config.window_height
        top = height // 2 + 34
        return [
            ActionButton("play-again", "Play Again", pygame.Rect(width // 2 - 170, top, 150, 46)),
            ActionButton("menu", "Launcher", pygame.Rect(width // 2 + 20, top, 150, 46)),
        ]

    def _board_rect(self, runtime: Runtime) -> pygame.Rect:
        width = runtime.config.window_width
        height = runtime.config.window_height
        size = min(height - 140, width - 360, 500)
        size = max(360, size)
        left = 58
        top = (height - size) // 2 + 18
        return pygame.Rect(left, top, size, size)

    def _panel_rect(self, runtime: Runtime) -> pygame.Rect:
        board_rect = self._board_rect(runtime)
        width = runtime.config.window_width
        right_margin = 34
        return pygame.Rect(board_rect.right + 26, 108, width - board_rect.right - right_margin - 26, 420)

    def _board_cell_from_pos(self, pos: tuple[int, int], runtime: Runtime) -> Coord | None:
        board_rect = self._board_rect(runtime)
        if not board_rect.collidepoint(pos):
            return None
        cell_size = board_rect.width // 8
        col = (pos[0] - board_rect.left) // cell_size
        row = (pos[1] - board_rect.top) // cell_size
        if 0 <= row < 8 and 0 <= col < 8:
            return (int(row), int(col))
        return None

    def _mode_label(self) -> str:
        return "Human vs CPU" if self.game_mode == "hvpc" else "Human vs Human"

    def _current_turn_text(self) -> str:
        if self.view == "result":
            return "Match complete"
        if self.game_mode == "hvpc":
            return "Your turn" if self.state.active_side == self.human_side else "CPU turn"
        return f"{self._side_label(self.state.active_side)} turn"

    def _winner_text(self) -> str:
        if self.state.black_count == self.state.white_count:
            return "Draw Game"
        if self.state.black_count > self.state.white_count:
            return "Black Wins"
        return "White Wins"

    def _side_label(self, side: Disk) -> str:
        return "Black" if side == Disk.BLACK else "White"

    def _coord_label(self, coord: Coord) -> str:
        row, col = coord
        return f"{chr(ord('A') + col)}{row + 1}"

    def _ease_out(self, value: float) -> float:
        inverse = 1.0 - value
        return 1.0 - inverse * inverse * inverse

    def _ease_in_out(self, value: float) -> float:
        return 0.5 - 0.5 * cos(pi * value)

    def _ease_out_back(self, value: float) -> float:
        overshoot = 1.70158
        t = value - 1.0
        return 1.0 + (overshoot + 1.0) * t * t * t + overshoot * t * t

    def _lead_text(self) -> str:
        diff = abs(self.state.black_count - self.state.white_count)
        if diff == 0:
            return "Dead even. Nobody cracked the board."
        side = "Black" if self.state.black_count > self.state.white_count else "White"
        return f"{side} leads by {diff} disk{'s' if diff != 1 else ''}."

    def _draw_result_burst(
        self,
        surface: pygame.Surface,
        panel_rect: pygame.Rect,
        progress: float,
    ) -> None:
        burst_surface = pygame.Surface((panel_rect.width + 120, panel_rect.height + 120), pygame.SRCALPHA)
        center = burst_surface.get_rect().center
        for index in range(14):
            angle = self.scene_time * 0.6 + index * (pi / 7)
            radius = 120 + 18 * sin(self.scene_time * 1.8 + index)
            x = int(center[0] + cos(angle) * radius)
            y = int(center[1] + sin(angle) * radius)
            color = (240, 207, 108, int(50 * progress)) if index % 2 == 0 else (86, 232, 223, int(44 * progress))
            pygame.draw.circle(burst_surface, color, (x, y), 8 + (index % 3) * 2)
        surface.blit(burst_surface, burst_surface.get_rect(center=panel_rect.center))

    def _ensure_sound_bank(self) -> None:
        if self._sound_ready:
            return
        self._sound_ready = True
        try:
            if pygame.mixer.get_init() is None:
                pygame.mixer.init(frequency=22050, size=-16, channels=1)
            self._sound_bank = {
                "place": self._build_tone_sound((392.0,), 0.08, 0.16),
                "flip": self._build_tone_sound((523.25, 659.25), 0.09, 0.12),
                "undo": self._build_tone_sound((330.0, 247.0), 0.12, 0.13),
                "pass": self._build_tone_sound((220.0,), 0.11, 0.10),
                "win": self._build_tone_sound((523.25, 659.25, 783.99), 0.22, 0.16),
                "draw": self._build_tone_sound((392.0, 440.0), 0.18, 0.12),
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
        release = max(1, int(total_samples * 0.18))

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
                phase = 0.4 * freq_index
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
        surface.blit(rendered, rendered.get_rect(center=center))

    def _blit_text(
        self,
        surface: pygame.Surface,
        font: pygame.font.Font,
        text: str,
        topleft: tuple[int, int],
        color: tuple[int, int, int],
    ) -> None:
        rendered = font.render(text, True, color)
        surface.blit(rendered, topleft)