from __future__ import annotations

from collections import deque
from dataclasses import dataclass, replace
from enum import Enum
from random import Random


Coord = tuple[int, int]


class GameStatus(Enum):
    READY = "ready"
    PLAYING = "playing"
    WON = "won"
    LOST = "lost"


class HintReason(Enum):
    SATISFIED_NUMBER = "satisfied-number"
    SUBSET_SAFE = "subset-safe"


@dataclass(frozen=True)
class DifficultySpec:
    level_id: str
    title: str
    rows: int
    cols: int
    mine_count: int
    summary: str = ""


@dataclass(frozen=True)
class HintTile:
    coord: Coord
    reason: HintReason


@dataclass(frozen=True)
class RevealResult:
    revealed_coords: tuple[Coord, ...]
    exploded: bool
    cascaded: bool
    status: GameStatus
    exploded_coord: Coord | None = None


@dataclass(frozen=True)
class BoardState:
    difficulty: DifficultySpec
    mine_coords: frozenset[Coord]
    adjacent_counts: tuple[tuple[int, ...], ...]
    revealed_coords: frozenset[Coord]
    flagged_coords: frozenset[Coord]
    status: GameStatus
    seeded: bool
    safe_tiles_remaining: int
    exploded_coord: Coord | None = None


DIFFICULTY_SPECS = (
    DifficultySpec(
        level_id="sprout",
        title="Sprout",
        rows=8,
        cols=8,
        mine_count=8,
        summary="Large beginner grid for first-time mouse play.",
    ),
    DifficultySpec(
        level_id="meadow",
        title="Meadow",
        rows=10,
        cols=10,
        mine_count=16,
        summary="Balanced board with more clue reading and planning.",
    ),
    DifficultySpec(
        level_id="trail",
        title="Trail",
        rows=12,
        cols=12,
        mine_count=24,
        summary="Denser deduction while keeping large child-readable tiles.",
    ),
)


def difficulty_specs() -> tuple[DifficultySpec, ...]:
    return DIFFICULTY_SPECS


def new_game_state(difficulty: DifficultySpec) -> BoardState:
    _validate_difficulty(difficulty)
    return BoardState(
        difficulty=difficulty,
        mine_coords=frozenset(),
        adjacent_counts=_empty_adjacent_counts(difficulty.rows, difficulty.cols),
        revealed_coords=frozenset(),
        flagged_coords=frozenset(),
        status=GameStatus.READY,
        seeded=False,
        safe_tiles_remaining=(difficulty.rows * difficulty.cols) - difficulty.mine_count,
    )


def neighbors(state: BoardState, coord: Coord) -> list[Coord]:
    row, col = coord
    found: list[Coord] = []
    for row_delta in (-1, 0, 1):
        for col_delta in (-1, 0, 1):
            if row_delta == 0 and col_delta == 0:
                continue
            next_row = row + row_delta
            next_col = col + col_delta
            if _in_bounds(state, (next_row, next_col)):
                found.append((next_row, next_col))
    return found


def seed_board(state: BoardState, first_click: Coord, rng: Random) -> BoardState:
    if state.seeded:
        return state
    if not _in_bounds(state, first_click):
        raise ValueError(f"First click {first_click} is outside the board.")

    all_coords = _all_coords(state)
    safe_zone = {first_click, *neighbors(state, first_click)}
    if len(all_coords) - len(safe_zone) >= state.difficulty.mine_count:
        candidate_coords = [coord for coord in all_coords if coord not in safe_zone]
    else:
        candidate_coords = [coord for coord in all_coords if coord != first_click]

    mine_coords = frozenset(rng.sample(candidate_coords, state.difficulty.mine_count))
    adjacent_counts = _compute_adjacent_counts(state.difficulty.rows, state.difficulty.cols, mine_coords)
    return replace(
        state,
        mine_coords=mine_coords,
        adjacent_counts=adjacent_counts,
        seeded=True,
        status=GameStatus.PLAYING,
    )


def adjacent_mine_count(state: BoardState, coord: Coord) -> int:
    row, col = coord
    return state.adjacent_counts[row][col]


def tile_is_revealed(state: BoardState, coord: Coord) -> bool:
    return coord in state.revealed_coords


def tile_is_flagged(state: BoardState, coord: Coord) -> bool:
    return coord in state.flagged_coords


def toggle_flag(state: BoardState, coord: Coord) -> BoardState:
    if not _in_bounds(state, coord):
        return state
    if state.status in (GameStatus.WON, GameStatus.LOST):
        return state
    if coord in state.revealed_coords:
        return state
    if coord in state.flagged_coords:
        return replace(state, flagged_coords=state.flagged_coords.difference((coord,)))
    return replace(state, flagged_coords=state.flagged_coords.union((coord,)))


def reveal_tile(state: BoardState, coord: Coord, rng: Random | None = None) -> tuple[BoardState, RevealResult]:
    if not _in_bounds(state, coord):
        return state, RevealResult((), False, False, state.status)
    if state.status in (GameStatus.WON, GameStatus.LOST):
        return state, RevealResult((), False, False, state.status)
    if coord in state.flagged_coords or coord in state.revealed_coords:
        return state, RevealResult((), False, False, state.status)

    active_state = state
    if not active_state.seeded:
        active_state = seed_board(active_state, coord, rng or Random())

    if coord in active_state.mine_coords:
        lost_state = replace(
            active_state,
            revealed_coords=active_state.revealed_coords.union((coord,)),
            status=GameStatus.LOST,
            exploded_coord=coord,
        )
        return lost_state, RevealResult((coord,), True, False, lost_state.status, exploded_coord=coord)

    if adjacent_mine_count(active_state, coord) == 0:
        next_state, revealed_coords = cascade_reveal(active_state, coord)
    else:
        next_state = _reveal_coords(active_state, (coord,))
        revealed_coords = (coord,)

    return next_state, RevealResult(
        revealed_coords=revealed_coords,
        exploded=False,
        cascaded=len(revealed_coords) > 1,
        status=next_state.status,
    )


def cascade_reveal(state: BoardState, start_coord: Coord) -> tuple[BoardState, tuple[Coord, ...]]:
    if start_coord in state.mine_coords:
        return state, ()

    queue = deque([start_coord])
    visited: set[Coord] = set()
    revealed_in_order: list[Coord] = []

    while queue:
        coord = queue.popleft()
        if coord in visited:
            continue
        visited.add(coord)
        if coord in state.revealed_coords or coord in state.flagged_coords:
            continue
        if coord in state.mine_coords:
            continue

        revealed_in_order.append(coord)
        if adjacent_mine_count(state, coord) != 0:
            continue

        for neighbor in neighbors(state, coord):
            if neighbor not in visited:
                queue.append(neighbor)

    return _reveal_coords(state, tuple(revealed_in_order)), tuple(revealed_in_order)


def visible_number(state: BoardState, coord: Coord) -> int | None:
    if coord not in state.revealed_coords:
        return None
    if coord in state.mine_coords:
        return None
    return adjacent_mine_count(state, coord)


def safe_open_hints(state: BoardState) -> list[HintTile]:
    if not state.seeded or state.status in (GameStatus.WON, GameStatus.LOST):
        return []

    hints_by_coord: dict[Coord, HintReason] = {}
    clue_entries = list(_clue_entries(state))

    for clue_coord, hidden_neighbors, remaining_mines in clue_entries:
        if remaining_mines == 0:
            for hidden_coord in hidden_neighbors:
                hints_by_coord.setdefault(hidden_coord, HintReason.SATISFIED_NUMBER)

    for index, (left_coord, left_hidden, left_remaining) in enumerate(clue_entries):
        if left_remaining <= 0:
            continue
        left_hidden_set = set(left_hidden)
        for right_coord, right_hidden, right_remaining in clue_entries[index + 1 :]:
            if left_coord == right_coord or left_remaining != right_remaining:
                continue
            right_hidden_set = set(right_hidden)

            if left_hidden_set and left_hidden_set < right_hidden_set:
                for hidden_coord in sorted(right_hidden_set - left_hidden_set):
                    hints_by_coord.setdefault(hidden_coord, HintReason.SUBSET_SAFE)
            elif right_hidden_set and right_hidden_set < left_hidden_set:
                for hidden_coord in sorted(left_hidden_set - right_hidden_set):
                    hints_by_coord.setdefault(hidden_coord, HintReason.SUBSET_SAFE)

    return [HintTile(coord=coord, reason=hints_by_coord[coord]) for coord in sorted(hints_by_coord)]


def remaining_mines_estimate(state: BoardState) -> int:
    return state.difficulty.mine_count - len(state.flagged_coords)


def is_won(state: BoardState) -> bool:
    return state.status == GameStatus.WON


def is_lost(state: BoardState) -> bool:
    return state.status == GameStatus.LOST


def _validate_difficulty(difficulty: DifficultySpec) -> None:
    if difficulty.mine_count >= difficulty.rows * difficulty.cols:
        raise ValueError("Mine count must leave at least one safe tile.")


def _empty_adjacent_counts(rows: int, cols: int) -> tuple[tuple[int, ...], ...]:
    return tuple(tuple(0 for _ in range(cols)) for _ in range(rows))


def _all_coords(state: BoardState) -> list[Coord]:
    return [(row, col) for row in range(state.difficulty.rows) for col in range(state.difficulty.cols)]


def _in_bounds(state: BoardState, coord: Coord) -> bool:
    row, col = coord
    return 0 <= row < state.difficulty.rows and 0 <= col < state.difficulty.cols


def _compute_adjacent_counts(
    rows: int, cols: int, mine_coords: frozenset[Coord]
) -> tuple[tuple[int, ...], ...]:
    counts = [[0 for _ in range(cols)] for _ in range(rows)]
    for row in range(rows):
        for col in range(cols):
            if (row, col) in mine_coords:
                continue
            total = 0
            for row_delta in (-1, 0, 1):
                for col_delta in (-1, 0, 1):
                    if row_delta == 0 and col_delta == 0:
                        continue
                    next_row = row + row_delta
                    next_col = col + col_delta
                    if 0 <= next_row < rows and 0 <= next_col < cols:
                        if (next_row, next_col) in mine_coords:
                            total += 1
            counts[row][col] = total
    return tuple(tuple(row) for row in counts)


def _reveal_coords(state: BoardState, coords: tuple[Coord, ...]) -> BoardState:
    newly_revealed = tuple(coord for coord in coords if coord not in state.revealed_coords)
    if not newly_revealed:
        return state

    revealed_coords = state.revealed_coords.union(newly_revealed)
    safe_reveals = sum(1 for coord in newly_revealed if coord not in state.mine_coords)
    safe_tiles_remaining = max(0, state.safe_tiles_remaining - safe_reveals)
    status = GameStatus.WON if safe_tiles_remaining == 0 else GameStatus.PLAYING
    return replace(
        state,
        revealed_coords=revealed_coords,
        safe_tiles_remaining=safe_tiles_remaining,
        status=status,
    )


def _clue_entries(state: BoardState) -> tuple[tuple[Coord, tuple[Coord, ...], int], ...]:
    entries: list[tuple[Coord, tuple[Coord, ...], int]] = []
    for coord in sorted(state.revealed_coords):
        if coord in state.mine_coords:
            continue
        clue_value = adjacent_mine_count(state, coord)
        if clue_value <= 0:
            continue
        hidden_neighbors = tuple(
            neighbor
            for neighbor in neighbors(state, coord)
            if neighbor not in state.revealed_coords and neighbor not in state.flagged_coords
        )
        if not hidden_neighbors:
            continue
        flagged_neighbors = sum(1 for neighbor in neighbors(state, coord) if neighbor in state.flagged_coords)
        remaining_mines = clue_value - flagged_neighbors
        if remaining_mines < 0:
            continue
        entries.append((coord, hidden_neighbors, remaining_mines))
    return tuple(entries)