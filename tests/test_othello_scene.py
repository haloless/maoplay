import os
import unittest
from unittest.mock import MagicMock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame

from maogame.config import AppConfig
from maogame.games.othello.logic import Disk, new_game_state
from maogame.games.othello.scene import OthelloScene


class OthelloSceneTests(unittest.TestCase):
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
        return runtime

    def _click(self, scene: OthelloScene, runtime, row: int, col: int) -> None:
        board_rect = scene._board_rect(runtime)
        cell_size = board_rect.width // 8
        pos = (
            board_rect.left + col * cell_size + cell_size // 2,
            board_rect.top + row * cell_size + cell_size // 2,
        )
        event = pygame.event.Event(pygame.MOUSEBUTTONDOWN, {"button": 1, "pos": pos})
        scene.handle_event(event, runtime)

    def test_clicking_legal_cell_applies_human_move(self) -> None:
        runtime = self._runtime()
        scene = OthelloScene()
        scene.view = "playing"
        scene.game_mode = "hvpc"
        scene.human_side = Disk.BLACK
        scene.state = new_game_state()

        self._click(scene, runtime, 2, 3)

        self.assertEqual(scene.state.board[2][3], Disk.BLACK)
        self.assertEqual(scene.state.board[3][3], Disk.BLACK)
        self.assertEqual(scene.state.active_side, Disk.WHITE)
        self.assertTrue(scene.post_action_pending)

    def test_click_is_ignored_during_cpu_turn(self) -> None:
        runtime = self._runtime()
        scene = OthelloScene()
        scene.view = "playing"
        scene.game_mode = "hvpc"
        scene.human_side = Disk.WHITE
        scene.state = new_game_state()
        original_board = scene.state.board

        self._click(scene, runtime, 2, 3)

        self.assertEqual(scene.state.board, original_board)
        self.assertEqual(scene.state.active_side, Disk.BLACK)

    def test_cpu_takes_opening_turn_when_human_plays_white(self) -> None:
        runtime = self._runtime()
        scene = OthelloScene()
        scene.game_mode = "hvpc"
        scene.human_side = Disk.WHITE

        scene._start_match()
        scene.update(0.0, runtime)
        scene.update(scene.cpu_delay, runtime)

        self.assertEqual(len(scene.state.history), 1)
        self.assertIsNotNone(scene.state.last_move)
        self.assertEqual(scene.state.last_move.side, Disk.BLACK)
        self.assertEqual(scene.state.active_side, Disk.WHITE)


if __name__ == "__main__":
    unittest.main()