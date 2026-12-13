from __future__ import annotations

import os
import random
import unittest
from unittest.mock import MagicMock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from maogame.config import AppConfig
from maogame.games.minesweeper.logic import BoardState, DifficultySpec, GameStatus, HintReason
from maogame.games.minesweeper.scene import MinesweeperScene


class MinesweeperSceneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        pygame.init()

    @classmethod
    def tearDownClass(cls) -> None:
        pygame.quit()

    def _runtime(self):
        runtime = MagicMock()
        runtime.config = AppConfig()
        runtime.launcher_scene.return_value = object()
        runtime.rng = random.Random(7)
        return runtime

    def _click_rect(self, scene: MinesweeperScene, runtime, rect: pygame.Rect, button: int = 1) -> None:
        event = pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": button, "pos": rect.center})
        scene.handle_event(event, runtime)

    def _click_board(self, scene: MinesweeperScene, runtime, row: int, col: int, button: int = 1) -> None:
        board_rect = scene._board_rect(runtime)
        cell_size = board_rect.width // scene.state.difficulty.cols
        pos = (
            board_rect.left + col * cell_size + cell_size // 2,
            board_rect.top + row * cell_size + cell_size // 2,
        )
        event = pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": button, "pos": pos})
        scene.handle_event(event, runtime)

    def test_selecting_difficulty_and_starting_begins_round(self) -> None:
        runtime = self._runtime()
        scene = MinesweeperScene()

        meadow_button = scene._difficulty_buttons(runtime)[1]
        start_button = scene._menu_buttons(runtime)[0]
        self._click_rect(scene, runtime, meadow_button.rect)
        self._click_rect(scene, runtime, start_button.rect)

        self.assertEqual(scene.view, "playing")
        self.assertEqual(scene.state.difficulty.level_id, "meadow")

    def test_open_tool_reveals_tiles(self) -> None:
        runtime = self._runtime()
        scene = MinesweeperScene()
        scene._start_game()

        self._click_board(scene, runtime, 3, 3)

        self.assertGreater(len(scene.state.revealed_coords), 0)
        self.assertEqual(scene.state.status, GameStatus.PLAYING)

    def test_flag_tool_toggles_flag_on_left_click(self) -> None:
        runtime = self._runtime()
        scene = MinesweeperScene()
        scene._start_game()

        flag_button = scene._tool_buttons(runtime)[1]
        self._click_rect(scene, runtime, flag_button.rect)
        self._click_board(scene, runtime, 0, 0)

        self.assertIn((0, 0), scene.state.flagged_coords)

    def test_right_click_flags_without_switching_tool(self) -> None:
        runtime = self._runtime()
        scene = MinesweeperScene()
        scene._start_game()

        self._click_board(scene, runtime, 0, 1, button=3)

        self.assertIn((0, 1), scene.state.flagged_coords)
        self.assertEqual(scene.active_tool, "open")

    def test_hint_button_highlights_safe_tiles(self) -> None:
        runtime = self._runtime()
        scene = MinesweeperScene()
        scene._start_game()
        scene.state = self._state(
            rows=2,
            cols=2,
            mines={(0, 0)},
            revealed={(1, 0)},
            flagged={(0, 0)},
        )

        hint_button = scene._action_buttons(runtime)[0]
        self._click_rect(scene, runtime, hint_button.rect)

        self.assertEqual(set(scene.hint_coords), {(0, 1), (1, 1)})

    def test_control_panel_buttons_do_not_overlap_board(self) -> None:
        runtime = self._runtime()
        scene = MinesweeperScene()
        scene._start_game()

        board_rect = scene._board_rect(runtime)
        control_panel_rect = scene._control_panel_rect(runtime)

        self.assertFalse(board_rect.colliderect(control_panel_rect))
        self.assertGreater(control_panel_rect.left, board_rect.right)
        self.assertTrue(all(not board_rect.colliderect(button.rect) for button in scene._tool_buttons(runtime)))
        self.assertTrue(all(not board_rect.colliderect(button.rect) for button in scene._action_buttons(runtime)))
        tool_buttons = scene._tool_buttons(runtime)
        action_buttons = scene._action_buttons(runtime)
        self.assertTrue(all(not tool.rect.colliderect(action.rect) for tool in tool_buttons for action in action_buttons))

    def test_cursor_mode_changes_with_active_tool(self) -> None:
        scene = MinesweeperScene()
        scene.view = "playing"

        scene.active_tool = "open"
        self.assertEqual(scene._active_cursor_constant(), pygame.SYSTEM_CURSOR_HAND)

        scene.active_tool = "flag"
        self.assertEqual(scene._active_cursor_constant(), pygame.SYSTEM_CURSOR_CROSSHAIR)

    def test_keyboard_shortcuts_switch_open_and_flag_tools(self) -> None:
        runtime = self._runtime()
        scene = MinesweeperScene()
        scene._start_game()

        scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_f}), runtime)
        self.assertEqual(scene.active_tool, "flag")

        scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_o}), runtime)
        self.assertEqual(scene.active_tool, "open")

    def test_tab_shortcut_toggles_open_and_flag_tools(self) -> None:
        runtime = self._runtime()
        scene = MinesweeperScene()
        scene._start_game()

        scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_TAB}), runtime)
        self.assertEqual(scene.active_tool, "flag")

        scene.handle_event(pygame.event.Event(pygame.KEYDOWN, {"key": pygame.K_TAB}), runtime)
        self.assertEqual(scene.active_tool, "open")

    def _state(
        self,
        rows: int,
        cols: int,
        mines: set[tuple[int, int]],
        revealed: set[tuple[int, int]] | None = None,
        flagged: set[tuple[int, int]] | None = None,
    ) -> BoardState:
        difficulty = DifficultySpec(
            level_id="test",
            title="Test",
            rows=rows,
            cols=cols,
            mine_count=len(mines),
        )
        revealed = revealed or set()
        flagged = flagged or set()
        safe_total = (rows * cols) - len(mines)
        safe_revealed = sum(1 for coord in revealed if coord not in mines)
        return BoardState(
            difficulty=difficulty,
            mine_coords=frozenset(mines),
            adjacent_counts=self._adjacent_counts(rows, cols, mines),
            revealed_coords=frozenset(revealed),
            flagged_coords=frozenset(flagged),
            status=GameStatus.PLAYING,
            seeded=True,
            safe_tiles_remaining=safe_total - safe_revealed,
        )

    def _adjacent_counts(
        self, rows: int, cols: int, mines: set[tuple[int, int]]
    ) -> tuple[tuple[int, ...], ...]:
        counts = []
        for row in range(rows):
            count_row = []
            for col in range(cols):
                if (row, col) in mines:
                    count_row.append(0)
                    continue
                total = 0
                for row_delta in (-1, 0, 1):
                    for col_delta in (-1, 0, 1):
                        if row_delta == 0 and col_delta == 0:
                            continue
                        next_row = row + row_delta
                        next_col = col + col_delta
                        if 0 <= next_row < rows and 0 <= next_col < cols:
                            if (next_row, next_col) in mines:
                                total += 1
                count_row.append(total)
            counts.append(tuple(count_row))
        return tuple(counts)


if __name__ == "__main__":
    unittest.main()