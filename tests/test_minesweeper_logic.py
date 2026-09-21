from __future__ import annotations

import random
import unittest

from maogame.games.minesweeper.logic import (
    BoardState,
    DifficultySpec,
    GameStatus,
    HintReason,
    adjacent_mine_count,
    difficulty_specs,
    is_lost,
    is_won,
    new_game_state,
    remaining_mines_estimate,
    reveal_tile,
    safe_open_hints,
    seed_board,
    tile_is_flagged,
    toggle_flag,
)


class MinesweeperLogicTests(unittest.TestCase):
    def test_difficulty_specs_match_planned_boards(self) -> None:
        specs = difficulty_specs()

        self.assertEqual([spec.level_id for spec in specs], ["sprout", "meadow", "trail"])
        self.assertEqual(
            [(spec.rows, spec.cols, spec.mine_count) for spec in specs],
            [(8, 8, 8), (10, 10, 16), (12, 12, 24)],
        )

    def test_seed_board_is_deterministic_and_keeps_first_click_safe(self) -> None:
        difficulty = difficulty_specs()[0]
        first = seed_board(new_game_state(difficulty), (3, 3), random.Random(11))
        second = seed_board(new_game_state(difficulty), (3, 3), random.Random(11))

        self.assertEqual(first.mine_coords, second.mine_coords)
        self.assertTrue(first.seeded)
        self.assertNotIn((3, 3), first.mine_coords)
        self.assertEqual(adjacent_mine_count(first, (3, 3)), 0)

    def test_first_reveal_cascades_from_safe_opening(self) -> None:
        difficulty = difficulty_specs()[0]

        state, result = reveal_tile(new_game_state(difficulty), (3, 3), random.Random(5))

        self.assertFalse(result.exploded)
        self.assertTrue(result.cascaded)
        self.assertGreater(len(result.revealed_coords), 1)
        self.assertEqual(state.status, GameStatus.PLAYING)

    def test_revealing_a_mine_marks_loss(self) -> None:
        state = self._state(
            rows=3,
            cols=3,
            mines={(1, 1)},
        )

        next_state, result = reveal_tile(state, (1, 1))

        self.assertTrue(result.exploded)
        self.assertEqual(result.exploded_coord, (1, 1))
        self.assertTrue(is_lost(next_state))

    def test_toggle_flag_tracks_remaining_mine_estimate(self) -> None:
        state = self._state(rows=3, cols=3, mines={(0, 0), (2, 2)}, revealed={(1, 1)})

        state = toggle_flag(state, (0, 1))
        unchanged = toggle_flag(state, (1, 1))

        self.assertTrue(tile_is_flagged(state, (0, 1)))
        self.assertEqual(remaining_mines_estimate(state), 1)
        self.assertEqual(unchanged.flagged_coords, state.flagged_coords)

        state = toggle_flag(state, (0, 1))

        self.assertFalse(tile_is_flagged(state, (0, 1)))
        self.assertEqual(remaining_mines_estimate(state), 2)

    def test_cascade_can_finish_board_and_mark_win(self) -> None:
        state = self._state(rows=4, cols=4, mines={(0, 0)})

        next_state, result = reveal_tile(state, (3, 3))

        self.assertTrue(is_won(next_state))
        self.assertEqual(next_state.safe_tiles_remaining, 0)
        self.assertEqual(len(result.revealed_coords), 15)

    def test_satisfied_number_hints_return_safe_tiles(self) -> None:
        state = self._state(
            rows=2,
            cols=2,
            mines={(0, 0)},
            revealed={(1, 0)},
            flagged={(0, 0)},
        )

        hints = safe_open_hints(state)

        hint_map = {hint.coord: hint.reason for hint in hints}
        self.assertEqual(
            hint_map,
            {
                (0, 1): HintReason.SATISFIED_NUMBER,
                (1, 1): HintReason.SATISFIED_NUMBER,
            },
        )

    def test_subset_hints_find_safe_difference_tiles(self) -> None:
        state = self._state(
            rows=3,
            cols=3,
            mines={(0, 0)},
            revealed={(0, 1), (1, 0), (1, 1), (1, 2), (2, 0), (2, 2)},
        )

        hints = safe_open_hints(state)
        hint_map = {hint.coord: hint.reason for hint in hints}

        self.assertEqual(hint_map.get((2, 1)), HintReason.SUBSET_SAFE)

    def test_no_hint_is_returned_for_guess_position(self) -> None:
        state = self._state(
            rows=2,
            cols=2,
            mines={(0, 0)},
            revealed={(1, 1)},
        )

        self.assertEqual(safe_open_hints(state), [])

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
        adjacent_counts = self._adjacent_counts(rows, cols, mines)
        safe_total = (rows * cols) - len(mines)
        safe_revealed = sum(1 for coord in revealed if coord not in mines)
        return BoardState(
            difficulty=difficulty,
            mine_coords=frozenset(mines),
            adjacent_counts=adjacent_counts,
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