# Othello Implementation Plan

## Goal

This document turns the Othello design into an execution plan that can be implemented in low-risk slices.

The immediate goal is not to ship every nice-to-have detail at once. The goal is to deliver a stable MVP with the full core experience:

- standard 8x8 Othello rules
- Human vs Human mode
- Human vs PC mode with a deterministic simple AI
- mouse-first board interaction
- legal move hints and hover preview
- undo support
- visible placement and reversal animations

## MVP Scope Freeze

The first playable version should stay within the following boundaries:

- Use the classic 8x8 board only
- Support local Human vs Human and local Human vs PC only
- Use a 1-ply heuristic CPU only; do not add minimax yet
- Use mouse-first gameplay; keyboard shortcuts are optional and not required for MVP
- Use pygame shapes, gradients, and text only; no external art dependency
- Keep one board theme: Neon Arena
- Show legal move hints and hover ghost preview
- Include undo for both HvH and HvPC
- Include placement animation and reversal animation from the first playable scene

Do not include these in MVP:

- online play
- save/load match state across app restarts
- multiple AI difficulty levels
- replay timeline viewer
- ranking or profile system
- audio system beyond very light optional click effects

## Recommended Package Layout

Add package: `maogame/games/othello/`

- `__init__.py`
  - define `GAME`
  - provide lazy `scene_factory`
- `logic.py`
  - board state, rules, move generation, undo history, and CPU move choice
- `scene.py`
  - setup menus, match scene, mouse handling, button handling, animations, and result overlay

Suggested tests:

- `tests/test_othello_logic.py`
- `tests/test_othello_scene.py`
- update `tests/test_registry.py`

## Engineering Strategy

Use a logic-first implementation order.

Reasoning:

- Othello legality, flipping, pass rules, undo, and CPU selection are deterministic and easy to lock down in `unittest`.
- The biggest user-visible risk is visual-state drift during animations. A stable logic model and explicit animation state machine reduce that risk.
- Registry integration and scene work should come after the rules are already trustworthy.

## Core Technical Decisions

### Board Representation

- Represent the board as an 8x8 immutable-friendly structure such as `tuple[tuple[int, ...], ...]` or a copied list-of-lists wrapped by `BoardState`.
- Keep helper functions pure where practical so tests remain simple.

### Undo Strategy

- Prefer snapshot history over reconstructing from move deltas for MVP.
- Each committed move stores a full pre-move snapshot or equivalent exact rollback state.
- HvPC undo should pop back to the last human decision point rather than only the most recent CPU step.

### Animation Strategy

- Treat animation as scene-local presentation state layered on top of already computed logic transitions.
- When a move is committed:
- first compute the full logical result,
- then enqueue animation events for the newly placed disk and all flipped disks,
- lock board input until the animation queue completes,
- only then allow the next human action or start CPU delay.

This avoids mixing partial board mutation with mid-animation rule evaluation.

## Implementation Slices

### Slice 1: Package Skeleton And Registry

Goal: make the game appear in the launcher with a minimal placeholder scene.

Tasks:

1. Add `maogame/games/othello/__init__.py`
2. Add a minimal `scene.py` that can render a placeholder title safely
3. Register the game in the central game list
4. Update registry tests if needed

Done when:

- launcher shows Othello
- selecting Othello does not crash
- registry tests still pass without importing pygame during registry-only access

### Slice 2: Core Rule Engine

Goal: implement the complete Othello rules as pure logic.

Recommended structures:

- `Disk`
- `Coord`
- `Move`
- `BoardState`
- `MatchOptions`

Recommended implementation order:

1. `new_game_state`
2. `in_bounds`
3. `opponent`
4. `flips_for_move`
5. `is_legal_move`
6. `legal_moves`
7. `apply_move`
8. `score_counts`
9. `can_player_move`
10. `apply_pass`
11. `is_terminal`
12. `winner_for_state`

Key rules to prove early:

- starting board is correct
- opening legal moves are correct
- multi-direction flips work
- pass logic is correct
- terminal detection is correct

Done when:

- core rules are covered in `tests/test_othello_logic.py`
- all move legality and flip tests pass deterministically

### Slice 3: Undo Foundation

Goal: add exact rollback behavior before any final scene work depends on it.

Tasks:

1. Add snapshot history to `BoardState` or companion state
2. Implement `undo_one_step`
3. Define helper logic for HvPC paired undo semantics
4. Add tests for initial-state undo, single-step HvH undo, and paired HvPC undo

Important constraint:

- Do not make undo depend on reversing animation output. Undo must operate on canonical logic state only.

Done when:

- undo restores board, counts, active side, and pass state exactly

### Slice 4: Simple CPU Opponent

Goal: make Human vs PC playable with stable, predictable AI.

Tasks:

1. Implement `heuristic_score`
2. Implement `choose_cpu_move`
3. Add deterministic tie-breaking
4. Add scenario tests for corner preference and legality

Recommended heuristic order:

1. corner bonus
2. danger penalty for early X/C squares
3. opponent mobility reduction
4. self mobility increase
5. flip count as a weak tiebreak signal

Done when:

- CPU always returns a legal move or `None`
- repeated test runs produce identical move choices

### Slice 5: Match Scene Skeleton

Goal: get a real playable board on screen without full polish.

Tasks:

1. Build mode select screen
2. Build HvPC setup options for player side and hint default
3. Render the 8x8 board and current disk state
4. Render turn label, counts, Undo, Hint, and Back controls
5. Map mouse coordinates to board cells
6. Apply legal human moves by click

Defer within this slice:

- advanced gradients
- polished animation timing
- result overlay styling

Done when:

- a user can play a full HvH match with mouse clicks even if visuals are still plain

### Slice 6: Hint And Hover Interaction

Goal: make move readability strong before animation polish.

Tasks:

1. Compute active-side legal move markers from logic state
2. Add Hint toggle UI
3. Add hover hit-testing for board cells
4. Show ghost disk preview on legal hover only
5. Ignore illegal hover preview states

Done when:

- hint markers update correctly after each move or pass
- hover preview never appears on illegal cells

### Slice 7: Animation Pipeline

Goal: make placement and reversal animation reliable and readable.

Tasks:

1. Add scene-level animation queue or state machine
2. Add placement animation for the newly placed disk
3. Add reversal animation for every flipped disk
4. Lock board input during animation playback
5. Add short CPU think delay after animation completion
6. Add undo rollback animation

Implementation notes:

- Animation state should reference concrete board coordinates, start time, duration, and target side.
- The rendered board should be composed from base logic state plus temporary animation overrides.
- Avoid evaluating legal moves from partial animated frames.

Done when:

- every move visibly places a new disk
- every flipped disk visibly reverses
- clicks during animation cannot corrupt state

### Slice 8: Pass, Endgame, And Result Flow

Goal: complete the match lifecycle.

Tasks:

1. Add pass banner when a side has no legal move
2. Automatically hand turn to the other side
3. Detect final board or double-pass endgame
4. Show result overlay with winner or draw and final counts
5. Add Play Again and Back to Launcher actions

Done when:

- a full HvH or HvPC match can start, progress, end, and restart cleanly

### Slice 9: Visual Polish

Goal: raise the board from functional to intentionally styled.

Tasks:

1. Add board gradient and glow treatment
2. Add glossy disk shading and rim highlights
3. Add strong hover states for buttons and legal cells
4. Refine animation easing and timing
5. Tune spacing and typography for launcher-sized windows

Done when:

- the scene looks deliberately themed rather than placeholder
- counts, turn state, and legal moves remain readable at a glance

### Slice 10: Integration And Validation

Goal: confirm the game fits the repo and remains stable.

Tasks:

1. Run `tests/test_othello_logic.py`
2. Run `tests/test_othello_scene.py`
3. Run `tests/test_registry.py`
4. Run full unittest suite
5. Run short headless smoke test

Done when:

- Othello works without breaking existing games

## File-Level Task Checklist

### `maogame/games/othello/__init__.py`

- define `GAME`
- set title, summary, and age band
- implement lazy `scene_factory`

### `maogame/games/othello/logic.py`

- define disk constants or enum
- define dataclasses for board and move state
- create starting board
- implement legal move scanning in 8 directions
- implement flip collection
- implement move application and count updates
- implement pass handling and terminal detection
- implement exact undo behavior
- implement CPU heuristic scoring and move choice

### `maogame/games/othello/scene.py`

- mode select UI
- HvPC setup UI
- board layout math
- board rendering
- disk rendering
- hint marker rendering
- hover preview rendering
- button hit-testing
- animation queue/state machine
- placement animation
- reversal animation
- undo rollback animation
- result overlay

### `tests/test_othello_logic.py`

- initial board tests
- legal move tests
- flip tests
- count update tests
- pass tests
- terminal tests
- winner and draw tests
- undo tests
- CPU legality tests
- CPU corner preference tests

### `tests/test_othello_scene.py`

- board cell hit-testing
- legal click applies move
- illegal click does not mutate state
- hint toggle updates scene state
- hover preview legality
- input lock during animation
- undo button behavior
- CPU-turn input blocking

### `tests/test_registry.py`

- confirm Othello is registered
- confirm game id and title are stable

## Suggested Development Order

Recommended commit order:

1. package registration and placeholder scene
2. pure rule engine tests and implementation
3. undo tests and implementation
4. CPU tests and implementation
5. playable board scene without heavy animation
6. hints and hover preview
7. animation pipeline
8. pass/result flow
9. visual polish
10. full validation

This order keeps failures local and avoids debugging animation and rule bugs at the same time.

## Suggested First Coding Milestone

If implementation starts now, the first coding milestone should be intentionally narrow:

1. create `maogame/games/othello/__init__.py`
2. register the game in the central registry
3. create `maogame/games/othello/logic.py`
4. implement starting board, legal move detection, flip detection, and move application
5. create `tests/test_othello_logic.py` covering the starting position and opening legal moves

Why this first:

- it establishes the most important invariant surface
- it is cheap to test repeatedly
- it gives the scene work a stable contract immediately

## Validation Commands

Use the repo's standard commands:

- `.venv/bin/python -m unittest tests.test_othello_logic`
- `.venv/bin/python -m unittest tests.test_othello_scene`
- `.venv/bin/python -m unittest tests.test_registry`
- `.venv/bin/python -m unittest discover -s tests`
- `.venv/bin/python -m maogame --headless --max-frames 3`

## Definition Of Done For MVP

MVP is complete when all of the following are true:

- Othello appears in the launcher and opens reliably
- a full HvH game can be finished with mouse input only
- a full HvPC game can be finished with the deterministic CPU
- legal move hints can be shown and hidden
- hover preview works only on legal cells
- undo works correctly in HvH and HvPC
- pass turns are handled automatically and clearly
- placement animation and reversal animation play on every move
- result overlay shows winner or draw with final counts
- logic and scene tests pass
- existing repo tests still pass

## Main Risks And Mitigations

### Risk: animation desynchronizes from board state

Mitigation:

- keep a canonical logic state
- render temporary animation overlays instead of partial logical mutation
- lock board input during animation playback

### Risk: HvPC undo behavior becomes confusing

Mitigation:

- define paired undo behavior before scene implementation
- test paired undo at logic level first
- show clear post-undo active-turn state

### Risk: CPU feels random or unfair

Mitigation:

- keep tie-breaking deterministic
- strongly prefer corners
- avoid premature deeper AI in MVP

### Risk: hover and hint layers clutter the board

Mitigation:

- keep hint markers small and centered
- keep ghost disk semi-transparent
- tune glow contrast against both black and white disks

## Open Decisions

- Whether a second CPU difficulty should follow immediately after MVP or wait until real playtesting feedback
- Whether undo should be animated as a ripple reversal or a simpler quick rollback
- Whether the title presented in the launcher should be `Othello`, `Othello / Reversi`, or a themed display title such as `Neon Othello`