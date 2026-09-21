import unittest

from maogame.games.othello.logic import (
    BoardState,
    Disk,
    apply_move,
    apply_pass,
    can_player_move,
    choose_cpu_move,
    legal_moves,
    new_game_state,
    score_counts,
    undo_one_step,
    undo_to_player_turn,
)


class OthelloLogicTests(unittest.TestCase):
    def test_new_game_state_has_standard_opening(self) -> None:
        state = new_game_state()

        self.assertEqual(state.active_side, Disk.BLACK)
        self.assertEqual(score_counts(state), (2, 2))
        self.assertEqual(state.board[3][3], Disk.WHITE)
        self.assertEqual(state.board[3][4], Disk.BLACK)
        self.assertEqual(state.board[4][3], Disk.BLACK)
        self.assertEqual(state.board[4][4], Disk.WHITE)

    def test_opening_legal_moves_for_black_match_standard_positions(self) -> None:
        state = new_game_state()

        self.assertEqual(
            legal_moves(state, Disk.BLACK),
            [(2, 3), (3, 2), (4, 5), (5, 4)],
        )

    def test_apply_move_flips_expected_disk_and_updates_counts(self) -> None:
        state = apply_move(new_game_state(), Disk.BLACK, (2, 3))

        self.assertEqual(state.board[2][3], Disk.BLACK)
        self.assertEqual(state.board[3][3], Disk.BLACK)
        self.assertEqual(state.active_side, Disk.WHITE)
        self.assertEqual(score_counts(state), (4, 1))

    def test_apply_move_can_flip_multiple_directions(self) -> None:
        state = self._state_from_rows(
            [
                "........",
                ".B.B....",
                "..WW....",
                ".BW.....",
                "..WW....",
                ".B.B....",
                "........",
                "........",
            ],
            active_side=Disk.BLACK,
        )

        next_state = apply_move(state, Disk.BLACK, (3, 3))

        self.assertEqual(next_state.board[3][3], Disk.BLACK)
        self.assertEqual(next_state.board[2][3], Disk.BLACK)
        self.assertEqual(next_state.board[2][2], Disk.BLACK)
        self.assertEqual(next_state.board[3][2], Disk.BLACK)
        self.assertEqual(next_state.board[4][2], Disk.BLACK)
        self.assertEqual(next_state.board[4][3], Disk.BLACK)

    def test_apply_pass_advances_turn_when_side_has_no_moves(self) -> None:
        state = self._state_from_rows(
            [
                "BBBBBBBB",
                "BBBBBBBB",
                "BBBBBBBB",
                "BBBBBBBB",
                "BBBBBBBB",
                "BBBBBBBB",
                "BBBBBBBB",
                "BBBBBW.B",
            ],
            active_side=Disk.WHITE,
        )

        self.assertFalse(can_player_move(state, Disk.WHITE))
        self.assertTrue(can_player_move(state, Disk.BLACK))

        next_state = apply_pass(state, Disk.WHITE)

        self.assertEqual(next_state.active_side, Disk.BLACK)
        self.assertEqual(next_state.consecutive_passes, 1)
        self.assertTrue(next_state.last_move.was_pass)

    def test_undo_one_step_restores_previous_board(self) -> None:
        start_state = new_game_state()
        moved_state = apply_move(start_state, Disk.BLACK, (2, 3))

        restored_state = undo_one_step(moved_state)

        self.assertEqual(restored_state.board, start_state.board)
        self.assertEqual(restored_state.active_side, start_state.active_side)
        self.assertEqual(score_counts(restored_state), score_counts(start_state))

    def test_undo_to_player_turn_rewinds_cpu_reply_and_human_move(self) -> None:
        state = new_game_state()
        state = apply_move(state, Disk.BLACK, (2, 3))
        state = apply_move(state, Disk.WHITE, (2, 2))

        restored_state = undo_to_player_turn(state, Disk.BLACK)

        self.assertEqual(restored_state.board, new_game_state().board)
        self.assertEqual(restored_state.active_side, Disk.BLACK)

    def test_cpu_prefers_corner_when_corner_is_available(self) -> None:
        state = self._state_from_rows(
            [
                ".WB.....",
                "WW......",
                "BBW.....",
                "...B....",
                "........",
                "........",
                "........",
                "........",
            ],
            active_side=Disk.BLACK,
        )

        self.assertEqual(choose_cpu_move(state, Disk.BLACK), (0, 0))

    def _state_from_rows(self, rows: list[str], active_side: Disk) -> BoardState:
        board = []
        black_count = 0
        white_count = 0
        mapping = {
            ".": Disk.EMPTY,
            "B": Disk.BLACK,
            "W": Disk.WHITE,
        }
        for text_row in rows:
            board_row = []
            for char in text_row:
                disk = mapping[char]
                if disk == Disk.BLACK:
                    black_count += 1
                elif disk == Disk.WHITE:
                    white_count += 1
                board_row.append(disk)
            board.append(tuple(board_row))
        return BoardState(
            board=tuple(board),
            active_side=active_side,
            black_count=black_count,
            white_count=white_count,
        )


if __name__ == "__main__":
    unittest.main()