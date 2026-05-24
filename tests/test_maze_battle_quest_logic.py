import random
import unittest

from maogame.games.maze_battle_quest.logic import (
    DEFAULT_ENGLISH_ENTRIES,
    DEFAULT_KNOWLEDGE_ENTRIES,
    DEFAULT_RADICAL_ENTRIES,
    EnglishEntry,
    IdiomEntry,
    KnowledgeEntry,
    RadicalEntry,
    all_difficulties,
    all_player_classes,
    apply_battle_result,
    attempt_move,
    build_maze,
    build_direction_question,
    build_english_question,
    build_keyboard_question,
    build_knowledge_question,
    build_idiom_question,
    build_arithmetic_question,
    build_memory_question,
    build_radical_question,
    choose_question,
    compute_star_rating,
    find_farthest_cell,
    initial_run_state,
    judge_answer,
    load_idiom_entries,
    mark_finished,
    place_enemies,
    player_class_for,
    shortest_path,
    use_chest_hint,
)


class MazeBattleQuestLogicTests(unittest.TestCase):
    def test_difficulties_match_expected_progression(self) -> None:
        difficulties = all_difficulties()

        self.assertEqual([difficulty.level_id for difficulty in difficulties], ["easy", "medium", "hard"])
        self.assertEqual((difficulties[0].maze_width, difficulties[0].maze_height), (8, 6))
        self.assertEqual((difficulties[1].maze_width, difficulties[1].maze_height), (12, 9))
        self.assertEqual((difficulties[2].maze_width, difficulties[2].maze_height), (16, 12))
        self.assertGreater(difficulties[1].normal_enemy_count, difficulties[0].normal_enemy_count)
        self.assertGreater(difficulties[2].normal_enemy_count, difficulties[1].normal_enemy_count)
        self.assertLess(difficulties[2].hearts, difficulties[0].hearts)

    def test_build_maze_is_solvable_and_uses_farthest_chest(self) -> None:
        difficulty = all_difficulties()[1]
        layout = build_maze(random.Random(11), difficulty)

        path = shortest_path(layout, layout.start_pos, layout.chest_pos)
        self.assertEqual(path, layout.solution_path)
        self.assertEqual(layout.chest_pos, find_farthest_cell(layout, layout.start_pos))
        self.assertGreater(len(path), 3)

    def test_build_maze_is_deterministic_for_same_seed(self) -> None:
        difficulty = all_difficulties()[0]
        first = build_maze(random.Random(23), difficulty)
        second = build_maze(random.Random(23), difficulty)

        self.assertEqual(self._layout_signature(first), self._layout_signature(second))

    def test_place_enemies_respects_protected_cells_and_counts(self) -> None:
        difficulty = all_difficulties()[2]
        layout = build_maze(random.Random(17), difficulty)
        enemies = place_enemies(random.Random(17), layout, difficulty)

        self.assertEqual(len(enemies), difficulty.normal_enemy_count + difficulty.elite_enemy_count)
        self.assertEqual(sum(enemy.hit_points == 2 for enemy in enemies), difficulty.elite_enemy_count)

        for enemy in enemies:
            self.assertNotEqual(enemy.grid_pos, layout.start_pos)
            self.assertNotEqual(enemy.grid_pos, layout.chest_pos)
            distance_from_start = len(shortest_path(layout, layout.start_pos, enemy.grid_pos)) - 1
            self.assertGreater(distance_from_start, 2)

    def test_place_enemies_forces_main_path_encounter(self) -> None:
        difficulty = all_difficulties()[1]
        layout = build_maze(random.Random(29), difficulty)
        enemies = place_enemies(random.Random(29), layout, difficulty)

        self.assertTrue(any(enemy.grid_pos in layout.solution_path for enemy in enemies))

    def test_initial_run_state_applies_player_class_bonuses(self) -> None:
        difficulty = all_difficulties()[0]
        layout = build_maze(random.Random(5), difficulty)
        warrior = player_class_for("warrior")
        mage = player_class_for("mage")

        warrior_state = initial_run_state(layout, difficulty, warrior)
        mage_state = initial_run_state(layout, difficulty, mage)

        self.assertEqual(warrior_state.remaining_hearts, difficulty.hearts + 1)
        self.assertEqual(mage_state.shields_remaining, 1)
        self.assertEqual(mage_state.player_pos, layout.start_pos)

    def test_attempt_move_reports_wall_collisions_and_enemy_encounters(self) -> None:
        difficulty = all_difficulties()[0]
        layout = build_maze(random.Random(31), difficulty)
        enemies = place_enemies(random.Random(31), layout, difficulty)
        state = initial_run_state(layout, difficulty, all_player_classes()[0])

        blocked_direction = next(
            direction
            for index, direction in enumerate(("N", "E", "S", "W"))
            if layout.cell_at(layout.start_pos).walls[index]
        )
        blocked_result = attempt_move(layout, state, blocked_direction, enemies)

        self.assertTrue(blocked_result.hit_wall)
        self.assertFalse(blocked_result.moved)
        self.assertEqual(blocked_result.next_state.player_pos, layout.start_pos)

        first_enemy = enemies[0]
        enemy_path = shortest_path(layout, layout.start_pos, first_enemy.grid_pos)
        moving_state = state
        encounter_result = None
        for step_index in range(1, len(enemy_path)):
            direction = self._direction_for_step(enemy_path[step_index - 1], enemy_path[step_index])
            encounter_result = attempt_move(layout, moving_state, direction, enemies)
            moving_state = encounter_result.next_state

        self.assertIsNotNone(encounter_result)
        self.assertEqual(encounter_result.encountered_enemy_id, first_enemy.enemy_id)

    def test_question_generation_and_judging_cover_first_three_types(self) -> None:
        rng = random.Random(41)
        difficulty = all_difficulties()[1]
        idiom_entries = (
            IdiomEntry(text="欢声雷动", grade_label="一年级"),
            IdiomEntry(text="春暖花开", grade_label="一年级"),
            IdiomEntry(text="勇往直前", grade_label="一年级"),
            IdiomEntry(text="温故知新", grade_label="一年级"),
        )

        arithmetic = build_arithmetic_question(rng, difficulty)
        idiom = build_idiom_question(rng, difficulty, idiom_entries)
        keyboard = build_keyboard_question(rng, difficulty, ("forest88", "magictrail", "maze123"))

        self.assertEqual(arithmetic.input_mode, "choice")
        self.assertTrue(judge_answer(arithmetic, arithmetic.correct_answer))
        self.assertEqual(idiom.input_mode, "choice")
        self.assertTrue(judge_answer(idiom, idiom.correct_answer))
        self.assertIn(idiom.correct_answer, idiom.choices)
        self.assertEqual(keyboard.input_mode, "text")
        self.assertTrue(judge_answer(keyboard, keyboard.correct_answer))

    def test_idiom_question_always_includes_correct_answer_in_choices(self) -> None:
        difficulty = all_difficulties()[1]
        idiom_entries = (
            IdiomEntry(text="欢声雷动", grade_label="一年级"),
            IdiomEntry(text="春暖花开", grade_label="一年级"),
            IdiomEntry(text="勇往直前", grade_label="一年级"),
            IdiomEntry(text="温故知新", grade_label="一年级"),
            IdiomEntry(text="百折不回", grade_label="一年级"),
            IdiomEntry(text="从容不迫", grade_label="一年级"),
        )

        for seed in range(50):
            question = build_idiom_question(random.Random(seed), difficulty, idiom_entries)
            self.assertEqual(len(question.choices), 4)
            self.assertIn(question.correct_answer, question.choices)
            self.assertEqual(len(set(question.choices)), 4)

    def test_english_and_knowledge_questions_judge_correctly(self) -> None:
        difficulty = all_difficulties()[0]
        english = build_english_question(
            random.Random(3),
            difficulty,
            (
                EnglishEntry(prompt_en="apple", answer_zh="苹果", distractors_zh=("香蕉", "梨", "桃子")),
            ),
        )
        knowledge = build_knowledge_question(
            random.Random(4),
            difficulty,
            (
                KnowledgeEntry(prompt_text="一年有几个季节？", correct_answer="4", distractors=("2", "3", "5")),
            ),
        )

        self.assertEqual(english.question_type, "english")
        self.assertIn(english.correct_answer, english.choices)
        self.assertTrue(judge_answer(english, english.correct_answer))
        self.assertEqual(knowledge.question_type, "knowledge")
        self.assertIn(knowledge.correct_answer, knowledge.choices)
        self.assertTrue(judge_answer(knowledge, knowledge.correct_answer))

    def test_extra_question_types_judge_correctly(self) -> None:
        difficulty = all_difficulties()[1]
        direction = build_direction_question(random.Random(9), difficulty)
        memory = build_memory_question(random.Random(10), difficulty)
        radical = build_radical_question(
            random.Random(11),
            difficulty,
            (
                RadicalEntry(prompt_text="哪个偏旁和“河”相同？", correct_answer="氵", distractors=("扌", "亻", "木")),
            ),
        )

        self.assertEqual(direction.question_type, "direction")
        self.assertIn(direction.correct_answer, direction.choices)
        self.assertTrue(judge_answer(direction, direction.correct_answer))
        self.assertEqual(memory.question_type, "memory")
        self.assertIn(memory.correct_answer, memory.choices)
        self.assertTrue(judge_answer(memory, memory.correct_answer))
        self.assertEqual(radical.question_type, "radical")
        self.assertIn(radical.correct_answer, radical.choices)
        self.assertTrue(judge_answer(radical, radical.correct_answer))

    def test_direction_question_uses_rule_based_unique_answer(self) -> None:
        for difficulty in all_difficulties():
            seen_answers: dict[tuple[str, str], str] = {}
            for seed in range(300):
                question = build_direction_question(random.Random(seed), difficulty)
                self.assertIn(question.correct_answer, question.choices)
                self.assertEqual(len(question.choices), 4)
                self.assertIsNotNone(question.metadata)
                rule = str(question.metadata["rule"])
                shown = str(question.metadata["shown"])
                predicted = self._next_direction_from_rule(rule, shown)
                self.assertEqual(predicted, question.correct_answer)
                key = (rule, shown)
                if key in seen_answers:
                    self.assertEqual(seen_answers[key], question.correct_answer)
                else:
                    seen_answers[key] = question.correct_answer

    def test_choice_questions_always_have_four_options_and_one_correct_answer(self) -> None:
        difficulties = all_difficulties()
        for difficulty in difficulties:
            for seed in range(300):
                question = choose_question(
                    random.Random(seed),
                    difficulty,
                    history=(),
                    idiom_entries=(
                        IdiomEntry(text="欢声雷动", grade_label="一年级"),
                        IdiomEntry(text="春暖花开", grade_label="一年级"),
                        IdiomEntry(text="勇往直前", grade_label="一年级"),
                        IdiomEntry(text="温故知新", grade_label="一年级"),
                    ),
                    keyboard_sequences=("maze123", "forest88", "magictrail"),
                    english_entries=(
                        EnglishEntry(prompt_en="book", answer_zh="书", distractors_zh=("本子", "铅笔", "书包")),
                    ),
                    knowledge_entries=(
                        KnowledgeEntry(prompt_text="彩虹常见有几种颜色？", correct_answer="7", distractors=("5", "6", "8")),
                    ),
                    radical_entries=(
                        RadicalEntry(prompt_text="哪个偏旁和“河”相同？", correct_answer="氵", distractors=("扌", "亻", "木")),
                    ),
                )
                if question.input_mode != "choice":
                    continue
                self.assertEqual(len(question.choices), 4)
                self.assertEqual(len(set(question.choices)), 4)
                self.assertIn(question.correct_answer, question.choices)

    def test_default_banks_are_large_enough_for_replay(self) -> None:
        self.assertGreaterEqual(len(DEFAULT_ENGLISH_ENTRIES), 15)
        self.assertGreaterEqual(len(DEFAULT_KNOWLEDGE_ENTRIES), 15)
        self.assertGreaterEqual(len(DEFAULT_RADICAL_ENTRIES), 15)
        self.assertGreaterEqual(len(load_idiom_entries()), 120)

    def test_keyboard_pool_has_enough_variety_for_each_difficulty(self) -> None:
        thresholds = {"easy": 7, "medium": 6, "hard": 6}
        for difficulty in all_difficulties():
            seen = {
                build_keyboard_question(random.Random(seed), difficulty).correct_answer
                for seed in range(300)
            }
            self.assertGreaterEqual(len(seen), thresholds[difficulty.level_id])

    def test_choose_question_avoids_three_identical_types_in_a_row(self) -> None:
        difficulty = all_difficulties()[0]
        rng = random.Random(7)
        question = choose_question(
            rng,
            difficulty,
            history=("idiom", "idiom"),
            idiom_entries=(
                IdiomEntry(text="欢声雷动", grade_label="一年级"),
                IdiomEntry(text="春暖花开", grade_label="一年级"),
                IdiomEntry(text="勇往直前", grade_label="一年级"),
                IdiomEntry(text="温故知新", grade_label="一年级"),
            ),
            keyboard_sequences=("maze123",),
        )

        self.assertNotEqual(question.question_type, "idiom")

    def test_choose_question_can_return_new_required_types(self) -> None:
        difficulty = all_difficulties()[0]
        english_types = set()
        knowledge_types = set()
        for seed in range(20):
            question = choose_question(
                random.Random(seed),
                difficulty,
                history=(),
                idiom_entries=(
                    IdiomEntry(text="欢声雷动", grade_label="一年级"),
                    IdiomEntry(text="春暖花开", grade_label="一年级"),
                    IdiomEntry(text="勇往直前", grade_label="一年级"),
                    IdiomEntry(text="温故知新", grade_label="一年级"),
                ),
                keyboard_sequences=("maze123",),
                english_entries=(
                    EnglishEntry(prompt_en="book", answer_zh="书", distractors_zh=("本子", "铅笔", "书包")),
                ),
                knowledge_entries=(
                    KnowledgeEntry(prompt_text="彩虹常见有几种颜色？", correct_answer="7", distractors=("5", "6", "8")),
                ),
            )
            if question.question_type == "english":
                english_types.add(question.question_type)
            if question.question_type == "knowledge":
                knowledge_types.add(question.question_type)

        self.assertEqual(english_types, {"english"})
        self.assertEqual(knowledge_types, {"knowledge"})

    def test_choose_question_can_return_extra_extension_types(self) -> None:
        difficulty = all_difficulties()[1]
        seen_types = set()
        for seed in range(60):
            question = choose_question(
                random.Random(seed),
                difficulty,
                history=(),
                idiom_entries=(
                    IdiomEntry(text="欢声雷动", grade_label="一年级"),
                    IdiomEntry(text="春暖花开", grade_label="一年级"),
                    IdiomEntry(text="勇往直前", grade_label="一年级"),
                    IdiomEntry(text="温故知新", grade_label="一年级"),
                ),
                keyboard_sequences=("maze123",),
                english_entries=(
                    EnglishEntry(prompt_en="book", answer_zh="书", distractors_zh=("本子", "铅笔", "书包")),
                ),
                knowledge_entries=(
                    KnowledgeEntry(prompt_text="彩虹常见有几种颜色？", correct_answer="7", distractors=("5", "6", "8")),
                ),
                radical_entries=(
                    RadicalEntry(prompt_text="哪个偏旁和“河”相同？", correct_answer="氵", distractors=("扌", "亻", "木")),
                ),
            )
            if question.question_type in {"direction", "memory", "radical"}:
                seen_types.add(question.question_type)

        self.assertEqual(seen_types, {"direction", "memory", "radical"})

    def test_hard_mode_biases_toward_sequence_and_input_types(self) -> None:
        easy = all_difficulties()[0]
        hard = all_difficulties()[2]

        easy_focus = 0
        hard_focus = 0
        target_types = {"keyboard", "memory", "direction"}

        for seed in range(1200):
            easy_question = choose_question(
                random.Random(seed),
                easy,
                history=(),
                idiom_entries=(
                    IdiomEntry(text="欢声雷动", grade_label="一年级"),
                    IdiomEntry(text="春暖花开", grade_label="一年级"),
                    IdiomEntry(text="勇往直前", grade_label="一年级"),
                    IdiomEntry(text="温故知新", grade_label="一年级"),
                ),
            )
            hard_question = choose_question(
                random.Random(seed + 10_000),
                hard,
                history=(),
                idiom_entries=(
                    IdiomEntry(text="欢声雷动", grade_label="一年级"),
                    IdiomEntry(text="春暖花开", grade_label="一年级"),
                    IdiomEntry(text="勇往直前", grade_label="一年级"),
                    IdiomEntry(text="温故知新", grade_label="一年级"),
                ),
            )
            if easy_question.question_type in target_types:
                easy_focus += 1
            if hard_question.question_type in target_types:
                hard_focus += 1

        self.assertGreater(hard_focus, easy_focus)

    def test_choose_question_respects_allowed_types_for_mode(self) -> None:
        difficulty = all_difficulties()[1]
        allowed = {"english", "keyboard", "memory"}
        seen = set()
        for seed in range(80):
            question = choose_question(
                random.Random(seed),
                difficulty,
                allowed_types=("english", "keyboard", "memory"),
                idiom_entries=(
                    IdiomEntry(text="欢声雷动", grade_label="一年级"),
                    IdiomEntry(text="春暖花开", grade_label="一年级"),
                    IdiomEntry(text="勇往直前", grade_label="一年级"),
                    IdiomEntry(text="温故知新", grade_label="一年级"),
                ),
            )
            self.assertIn(question.question_type, allowed)
            seen.add(question.question_type)
        self.assertEqual(seen, allowed)

    def test_apply_battle_result_handles_enemy_damage_and_mage_shield(self) -> None:
        difficulty = all_difficulties()[0]
        layout = build_maze(random.Random(13), difficulty)
        mage_state = initial_run_state(layout, difficulty, player_class_for("mage"))
        enemy = place_enemies(random.Random(13), layout, difficulty)[0]

        wrong_result = apply_battle_result(mage_state, enemy, was_correct=False)
        self.assertEqual(wrong_result.next_state.remaining_hearts, mage_state.remaining_hearts)
        self.assertEqual(wrong_result.next_state.shields_remaining, 0)
        self.assertFalse(wrong_result.player_damaged)

        hit_result = apply_battle_result(wrong_result.next_state, enemy, was_correct=True)
        self.assertTrue(hit_result.enemy_defeated)
        self.assertIsNone(hit_result.next_enemy)
        self.assertIn(enemy.enemy_id, hit_result.next_state.defeated_enemy_ids)

    def test_star_rating_depends_on_finish_accuracy_and_hearts(self) -> None:
        difficulty = all_difficulties()[0]
        layout = build_maze(random.Random(53), difficulty)
        state = initial_run_state(layout, difficulty, player_class_for("warrior"))
        finished_state = mark_finished(
            state.__class__(
                player_class_id=state.player_class_id,
                player_pos=layout.chest_pos,
                remaining_hearts=3,
                defeated_enemy_ids=state.defeated_enemy_ids,
                score=state.score,
                correct_count=9,
                wrong_count=1,
                shields_remaining=state.shields_remaining,
                hints_remaining=state.hints_remaining,
                finish_reached=state.finish_reached,
            )
        )

        self.assertEqual(compute_star_rating(state), 0)
        self.assertEqual(compute_star_rating(finished_state), 3)

    def test_mark_finished_applies_chest_and_heart_bonus_once(self) -> None:
        difficulty = all_difficulties()[0]
        layout = build_maze(random.Random(97), difficulty)
        base_state = initial_run_state(layout, difficulty, player_class_for("warrior"))
        scored_state = base_state.__class__(
            player_class_id=base_state.player_class_id,
            player_pos=layout.chest_pos,
            remaining_hearts=3,
            defeated_enemy_ids=base_state.defeated_enemy_ids,
            score=25,
            correct_count=base_state.correct_count,
            wrong_count=base_state.wrong_count,
            shields_remaining=base_state.shields_remaining,
            hints_remaining=base_state.hints_remaining,
            finish_reached=False,
        )

        finished = mark_finished(scored_state)
        self.assertTrue(finished.finish_reached)
        self.assertEqual(finished.score, 25 + 50 + 3 * 10)

        finished_again = mark_finished(finished)
        self.assertEqual(finished_again.score, finished.score)

    def test_hunter_hint_consumes_one_charge(self) -> None:
        difficulty = all_difficulties()[0]
        layout = build_maze(random.Random(61), difficulty)
        ranger_state = initial_run_state(layout, difficulty, player_class_for("ranger"))

        hinted_state, hint_text = use_chest_hint(ranger_state, layout)

        self.assertEqual(hinted_state.hints_remaining, 0)
        self.assertIn("宝箱方向", hint_text)

    def _layout_signature(self, layout) -> tuple:
        return (
            layout.width,
            layout.height,
            layout.start_pos,
            layout.chest_pos,
            layout.solution_path,
            tuple(cell.walls for row in layout.cells for cell in row),
        )

    def _direction_for_step(self, current, nxt) -> str:
        dx = nxt[0] - current[0]
        dy = nxt[1] - current[1]
        mapping = {(0, -1): "N", (1, 0): "E", (0, 1): "S", (-1, 0): "W"}
        return mapping[(dx, dy)]

    def _next_direction_from_rule(self, rule: str, shown: str) -> str:
        if len(shown) < 2:
            raise ValueError("Direction question requires at least two shown steps")
        labels = ("上", "右", "下", "左")
        index_by_label = {label: index for index, label in enumerate(labels)}

        if rule == "alternate":
            first = shown[0]
            second = shown[1]
            return second if shown[-1] == first else first

        last_index = index_by_label[shown[-1]]
        if rule == "rotate_cw":
            return labels[(last_index + 1) % 4]
        if rule == "rotate_ccw":
            return labels[(last_index - 1) % 4]
        if rule == "opposite":
            return labels[(last_index + 2) % 4]
        raise ValueError(f"Unsupported direction rule: {rule}")