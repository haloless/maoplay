from __future__ import annotations

from dataclasses import dataclass, replace
from enum import IntEnum


BOARD_SIZE = 8
DIRECTIONS: tuple[tuple[int, int], ...] = (
    (-1, -1),
    (-1, 0),
    (-1, 1),
    (0, -1),
    (0, 1),
    (1, -1),
    (1, 0),
    (1, 1),
)

POSITION_WEIGHTS: tuple[tuple[int, ...], ...] = (
    (120, -20, 20, 5, 5, 20, -20, 120),
    (-20, -40, -5, -5, -5, -5, -40, -20),
    (20, -5, 15, 3, 3, 15, -5, 20),
    (5, -5, 3, 3, 3, 3, -5, 5),
    (5, -5, 3, 3, 3, 3, -5, 5),
    (20, -5, 15, 3, 3, 15, -5, 20),
    (-20, -40, -5, -5, -5, -5, -40, -20),
    (120, -20, 20, 5, 5, 20, -20, 120),
)


class Disk(IntEnum):
    EMPTY = 0
    BLACK = 1
    WHITE = 2


Coord = tuple[int, int]
BoardGrid = tuple[tuple[Disk, ...], ...]


@dataclass(frozen=True)
class Move:
    side: Disk
    coord: Coord | None
    flipped_coords: tuple[Coord, ...] = ()
    was_pass: bool = False


@dataclass(frozen=True)
class StateSnapshot:
    board: BoardGrid
    active_side: Disk
    black_count: int
    white_count: int
    consecutive_passes: int
    winner: Disk | None
    last_move: Move | None


@dataclass(frozen=True)
class BoardState:
    board: BoardGrid
    active_side: Disk
    black_count: int
    white_count: int
    consecutive_passes: int = 0
    winner: Disk | None = None
    history: tuple[StateSnapshot, ...] = ()
    last_move: Move | None = None


def new_game_state() -> BoardState:
    board = [[Disk.EMPTY for _ in range(BOARD_SIZE)] for _ in range(BOARD_SIZE)]
    board[3][3] = Disk.WHITE
    board[3][4] = Disk.BLACK
    board[4][3] = Disk.BLACK
    board[4][4] = Disk.WHITE
    frozen_board = _freeze_board(board)
    black_count, white_count = _count_disks(frozen_board)
    return BoardState(
        board=frozen_board,
        active_side=Disk.BLACK,
        black_count=black_count,
        white_count=white_count,
    )


def opponent(side: Disk) -> Disk:
    if side == Disk.BLACK:
        return Disk.WHITE
    if side == Disk.WHITE:
        return Disk.BLACK
    raise ValueError("Empty disk does not have an opponent.")


def in_bounds(row: int, col: int) -> bool:
    return 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE


def legal_moves(state: BoardState, side: Disk) -> list[Coord]:
    moves: list[Coord] = []
    for row in range(BOARD_SIZE):
        for col in range(BOARD_SIZE):
            if flips_for_move(state, side, (row, col)):
                moves.append((row, col))
    return moves


def flips_for_move(state: BoardState, side: Disk, coord: Coord) -> list[Coord]:
    row, col = coord
    if not in_bounds(row, col):
        return []
    if state.board[row][col] != Disk.EMPTY:
        return []

    enemy = opponent(side)
    flipped: list[Coord] = []

    for row_delta, col_delta in DIRECTIONS:
        current_row = row + row_delta
        current_col = col + col_delta
        line: list[Coord] = []

        while in_bounds(current_row, current_col) and state.board[current_row][current_col] == enemy:
            line.append((current_row, current_col))
            current_row += row_delta
            current_col += col_delta

        if not line:
            continue
        if not in_bounds(current_row, current_col):
            continue
        if state.board[current_row][current_col] != side:
            continue
        flipped.extend(line)

    return flipped


def is_legal_move(state: BoardState, side: Disk, coord: Coord) -> bool:
    return bool(flips_for_move(state, side, coord))


def apply_move(state: BoardState, side: Disk, coord: Coord) -> BoardState:
    _validate_turn(state, side)
    flipped_coords = flips_for_move(state, side, coord)
    if not flipped_coords:
        raise ValueError(f"Illegal Othello move at {coord} for side {side.name}.")

    next_board = [list(row) for row in state.board]
    row, col = coord
    next_board[row][col] = side
    for flipped_row, flipped_col in flipped_coords:
        next_board[flipped_row][flipped_col] = side

    frozen_board = _freeze_board(next_board)
    black_count, white_count = _count_disks(frozen_board)
    next_state = BoardState(
        board=frozen_board,
        active_side=opponent(side),
        black_count=black_count,
        white_count=white_count,
        consecutive_passes=0,
        winner=None,
        history=state.history + (_snapshot_for_state(state),),
        last_move=Move(side=side, coord=coord, flipped_coords=tuple(flipped_coords), was_pass=False),
    )
    return _with_terminal_winner(next_state)


def apply_pass(state: BoardState, side: Disk) -> BoardState:
    _validate_turn(state, side)
    if can_player_move(state, side):
        raise ValueError(f"Cannot pass while {side.name} has a legal move.")

    next_state = BoardState(
        board=state.board,
        active_side=opponent(side),
        black_count=state.black_count,
        white_count=state.white_count,
        consecutive_passes=state.consecutive_passes + 1,
        winner=None,
        history=state.history + (_snapshot_for_state(state),),
        last_move=Move(side=side, coord=None, flipped_coords=(), was_pass=True),
    )
    return _with_terminal_winner(next_state)


def can_player_move(state: BoardState, side: Disk) -> bool:
    return bool(legal_moves(state, side))


def is_terminal(state: BoardState) -> bool:
    if state.black_count + state.white_count >= BOARD_SIZE * BOARD_SIZE:
        return True
    if state.consecutive_passes >= 2:
        return True
    return not can_player_move(state, Disk.BLACK) and not can_player_move(state, Disk.WHITE)


def winner_for_state(state: BoardState) -> Disk | None:
    if not is_terminal(state):
        return None
    if state.black_count > state.white_count:
        return Disk.BLACK
    if state.white_count > state.black_count:
        return Disk.WHITE
    return None


def score_counts(state: BoardState) -> tuple[int, int]:
    return (state.black_count, state.white_count)


def undo_one_step(state: BoardState) -> BoardState:
    if not state.history:
        return state
    snapshot = state.history[-1]
    return BoardState(
        board=snapshot.board,
        active_side=snapshot.active_side,
        black_count=snapshot.black_count,
        white_count=snapshot.white_count,
        consecutive_passes=snapshot.consecutive_passes,
        winner=snapshot.winner,
        history=state.history[:-1],
        last_move=snapshot.last_move,
    )


def undo_to_player_turn(state: BoardState, player_side: Disk) -> BoardState:
    if not state.history:
        return state

    restored_state = undo_one_step(state)
    while restored_state.history and restored_state.active_side != player_side:
        restored_state = undo_one_step(restored_state)
    return restored_state


def heuristic_score(state: BoardState, side: Disk, coord: Coord) -> int:
    if not is_legal_move(state, side, coord):
        return -10**9

    next_state = apply_move(state, side, coord)
    row, col = coord
    position_score = POSITION_WEIGHTS[row][col]
    corner_bonus = 250 if coord in ((0, 0), (0, 7), (7, 0), (7, 7)) else 0
    flip_score = len(next_state.last_move.flipped_coords) * 6 if next_state.last_move else 0

    opponent_side = next_state.active_side
    opponent_moves = legal_moves(next_state, opponent_side)
    opponent_mobility_penalty = len(opponent_moves) * 9
    self_mobility_score = _future_mobility_score(next_state, side, opponent_moves)
    disc_balance = _disc_difference(next_state, side)

    if next_state.black_count + next_state.white_count >= 54:
        disc_balance *= 4
    else:
        disc_balance *= 2

    return position_score + corner_bonus + flip_score + self_mobility_score - opponent_mobility_penalty + disc_balance


def choose_cpu_move(state: BoardState, side: Disk) -> Coord | None:
    candidates = legal_moves(state, side)
    if not candidates:
        return None

    best_coord: Coord | None = None
    best_score: int | None = None
    for coord in candidates:
        score = heuristic_score(state, side, coord)
        if best_score is None or score > best_score:
            best_coord = coord
            best_score = score
    return best_coord


def _freeze_board(rows: list[list[Disk]]) -> BoardGrid:
    return tuple(tuple(row) for row in rows)


def _count_disks(board: BoardGrid) -> tuple[int, int]:
    black_count = 0
    white_count = 0
    for row in board:
        for disk in row:
            if disk == Disk.BLACK:
                black_count += 1
            elif disk == Disk.WHITE:
                white_count += 1
    return black_count, white_count


def _snapshot_for_state(state: BoardState) -> StateSnapshot:
    return StateSnapshot(
        board=state.board,
        active_side=state.active_side,
        black_count=state.black_count,
        white_count=state.white_count,
        consecutive_passes=state.consecutive_passes,
        winner=state.winner,
        last_move=state.last_move,
    )


def _with_terminal_winner(state: BoardState) -> BoardState:
    winner = winner_for_state(state)
    if winner == state.winner:
        return state
    return replace(state, winner=winner)


def _validate_turn(state: BoardState, side: Disk) -> None:
    if side != state.active_side:
        raise ValueError(
            f"It is {state.active_side.name}'s turn, but move was requested for {side.name}."
        )


def _disc_difference(state: BoardState, side: Disk) -> int:
    if side == Disk.BLACK:
        return state.black_count - state.white_count
    return state.white_count - state.black_count


def _future_mobility_score(
    state: BoardState,
    side: Disk,
    opponent_moves: list[Coord],
) -> int:
    if not opponent_moves:
        return len(legal_moves(state, side)) * 12

    total_mobility = 0
    for opponent_coord in opponent_moves:
        reply_state = apply_move(state, state.active_side, opponent_coord)
        total_mobility += len(legal_moves(reply_state, side))

    average_mobility = total_mobility // len(opponent_moves)
    return average_mobility * 4