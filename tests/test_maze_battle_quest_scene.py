import os
import random
import unittest
from unittest.mock import MagicMock

import pygame

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from maogame.games.maze_battle_quest.scene import QUESTION_MODES, MazeBattleQuestScene


class MazeBattleQuestSceneTests(unittest.TestCase):
    def _runtime(self):
        runtime = MagicMock()
        runtime.rng = random.Random(5)
        runtime.launcher_scene.return_value = object()
        return runtime

    def test_start_run_builds_maze_and_enemy_set(self) -> None:
        scene = MazeBattleQuestScene()
        runtime = self._runtime()

        scene._start_run(runtime)

        self.assertEqual(scene.phase, "maze")
        self.assertIsNotNone(scene.layout)
        self.assertIsNotNone(scene.run_state)
        self.assertGreater(len(scene.enemies_by_id), 0)

    def test_correct_battle_answer_returns_to_maze_for_easy_enemy(self) -> None:
        scene = MazeBattleQuestScene()
        runtime = self._runtime()
        scene._start_run(runtime)
        enemy = next(iter(scene.enemies_by_id.values()))

        scene._open_battle(runtime, enemy.enemy_id)
        question = scene.current_question
        self.assertIsNotNone(question)

        if question.input_mode == "choice":
            scene.battle_choice_index = question.choices.index(question.correct_answer)
        else:
            scene.battle_text = question.correct_answer

        scene._submit_current_answer(runtime)

        self.assertEqual(scene.phase, "maze")
        self.assertNotIn(enemy.enemy_id, scene.enemies_by_id)

    def test_difficulty_confirm_enters_mode_select_and_mode_filters_questions(self) -> None:
        scene = MazeBattleQuestScene()
        runtime = self._runtime()

        scene.phase = "difficulty-select"
        enter_event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RETURN, unicode="\r")
        scene._handle_difficulty_select(enter_event, runtime)
        self.assertEqual(scene.phase, "mode-select")

        english_index = next(index for index, mode in enumerate(QUESTION_MODES) if mode.mode_id == "english")
        scene.question_mode_index = english_index
        scene._start_run(runtime)
        allowed = {"english"}
        for _ in range(12):
            scene._prepare_next_question(runtime)
            self.assertIsNotNone(scene.current_question)
            self.assertIn(scene.current_question.question_type, allowed)

    def test_medium_difficulty_can_toggle_fog_with_f_key(self) -> None:
        scene = MazeBattleQuestScene()
        runtime = self._runtime()

        scene.difficulty_index = 1  # medium
        scene.question_mode_index = 0
        scene._start_run(runtime)
        self.assertFalse(scene.fog_enabled_for_run)

        toggle_event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_f, unicode="f")
        scene._handle_maze(toggle_event, runtime)
        self.assertTrue(scene.fog_enabled_for_run)

        scene._handle_maze(toggle_event, runtime)
        self.assertFalse(scene.fog_enabled_for_run)

    def test_wrong_battle_answer_exposes_correct_answer_in_feedback(self) -> None:
        scene = MazeBattleQuestScene()
        runtime = self._runtime()

        scene._start_run(runtime)
        enemy = next(iter(scene.enemies_by_id.values()))
        scene._open_battle(runtime, enemy.enemy_id)
        question = scene.current_question
        self.assertIsNotNone(question)

        if question.input_mode == "choice":
            wrong_index = next(
                index for index, choice in enumerate(question.choices) if choice != question.correct_answer
            )
            scene.battle_choice_index = wrong_index
        else:
            scene.battle_text = "__wrong__"

        scene._submit_current_answer(runtime)
        self.assertIn("正确答案", scene.feedback_text)

    def test_pressing_m_in_maze_shows_minimap_placeholder_feedback(self) -> None:
        scene = MazeBattleQuestScene()
        runtime = self._runtime()

        scene._start_run(runtime)
        minimap_event = pygame.event.Event(pygame.KEYDOWN, key=pygame.K_m, unicode="m")
        scene._handle_maze(minimap_event, runtime)

        self.assertIn("小地图", scene.feedback_text)

    def test_buffered_direction_executes_after_move_cooldown(self) -> None:
        scene = MazeBattleQuestScene()
        runtime = self._runtime()
        scene._start_run(runtime)

        first_direction = self._first_open_direction(scene.layout, scene.run_state.player_pos)
        first_key = self._key_for_direction(first_direction)
        first_event = pygame.event.Event(pygame.KEYDOWN, key=first_key, unicode="")
        scene._handle_maze(first_event, runtime)
        first_pos = scene.run_state.player_pos
        self.assertGreater(scene.move_cooldown, 0.0)

        second_direction = self._first_open_direction(scene.layout, scene.run_state.player_pos)
        second_key = self._key_for_direction(second_direction)
        second_event = pygame.event.Event(pygame.KEYDOWN, key=second_key, unicode="")
        before_second = scene.run_state.player_pos
        scene._handle_maze(second_event, runtime)

        self.assertEqual(scene.run_state.player_pos, before_second)
        self.assertEqual(scene.buffered_direction, second_direction)

        scene.update(scene.move_cooldown + 0.01, runtime)
        self.assertIsNone(scene.buffered_direction)
        self.assertTrue(scene.run_state.player_pos != before_second or scene.phase != "maze")

    def _first_open_direction(self, layout, pos) -> str:
        cell = layout.cell_at(pos)
        for direction, index in (("N", 0), ("E", 1), ("S", 2), ("W", 3)):
            if not cell.walls[index]:
                return direction
        raise AssertionError("Expected at least one open direction")

    def _key_for_direction(self, direction: str) -> int:
        mapping = {
            "N": pygame.K_UP,
            "E": pygame.K_RIGHT,
            "S": pygame.K_DOWN,
            "W": pygame.K_LEFT,
        }
        return mapping[direction]