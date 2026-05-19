import os
import random
import unittest
from unittest.mock import MagicMock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from maogame.games.maze_battle_quest.scene import MazeBattleQuestScene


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