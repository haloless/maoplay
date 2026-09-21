# Minesweeper Implementation Plan

## Goal

This document turns the Minesweeper design into an execution plan that can be implemented in small, low-risk slices.

The immediate goal is not to reproduce every classic Minesweeper feature. The goal is to deliver a stable, child-friendly MVP with:

- three fixed difficulty levels
- large readable tiles
- first-click-safe board generation
- mouse-first open and flag interaction
- provably safe hint highlighting
- playful sound and animation feedback

## MVP Scope Freeze

The first playable version should stay within the following boundaries:

- single-player only
- fixed difficulties only: 8x8 with 8 mines, 10x10 with 16 mines, 12x12 with 24 mines
- board layout sized so the 12x12 board still keeps tiles at roughly 42 px or larger
- first click always safe
- on-screen `Open` and `Flag` tools required
- right-click flagging optional, not required
- hints only for provably safe open tiles
- no guessing-based helper
- visual theme: Garden Scout
- fun but lightweight sound and animation for reveal, cascade, flag, win, and explosion

Do not include these in MVP:

- custom board sizes
- timer leaderboards
- save and resume across app restarts
- advanced probability solver hints
- mandatory double-click chord controls
- online or multiplayer modes

## Recommended Package Layout

Add package: `maogame/games/minesweeper/`

- `__init__.py`
  - define `GAME`
  - provide lazy `scene_factory`
- `logic.py`
  - difficulty specs, board generation, reveal and flag rules, status checks, and safe hint detection
- `scene.py`
  - difficulty menu, board layout, mouse handling, visual states, sounds, and animation

Suggested tests:

- `tests/test_minesweeper_logic.py`
- `tests/test_minesweeper_scene.py`
- update `tests/test_registry.py`

## Engineering Strategy

Use a logic-first implementation order.

Reasoning:

- First-click-safe seeding, clue numbers, cascades, and hint proofs are the most important correctness surfaces.
- Once logic contracts are stable, the scene can focus on board readability, mouse comfort, and effects instead of guessing about rule behavior.
- The highest UX risk is state drift between reveal logic and animation, so animation should be layered on top of canonical logic state.

## Core Technical Decisions

### Board Generation Strategy

- Create the empty game state before mines are placed.
- Defer mine placement until the first reveal so the opening click can be guaranteed safe.
- Prefer excluding the first-click cell from mine placement at minimum.
- If implementation cost stays low, prefer also forcing the first-click cell to have zero adjacent mines.

### State Representation

- Keep `BoardState` immutable-friendly so tests can compare full states easily.
- Store mine locations, revealed tiles, and flagged tiles separately rather than mutating per-tile objects in place.
- Precompute adjacent mine counts once after seeding.

### Hint Strategy

- Compute hints from visible information only.
- Support two safe proof families in MVP:
- satisfied-number safe opens
- equal-remainder subset safe opens
- If no proof exists, return no hint rather than using a guess.

### Animation Strategy

- Logic should produce canonical state transitions first.
- Scene should translate those transitions into animation events such as reveal waves, flag bounces, and explosion bursts.
- Input on the board should lock while the loss explosion is playing, and may briefly lock during short reveal transitions if needed for clarity.

## Implementation Slices

### Slice 1: Package Skeleton And Registry

Goal: make the game appear in the launcher with a safe placeholder scene.

Tasks:

1. Add `maogame/games/minesweeper/__init__.py`
2. Add minimal `scene.py` placeholder that renders a title and back action safely
3. Register the game in the central registry
4. Update registry tests if needed

Done when:

- launcher shows Minesweeper
- selecting Minesweeper does not crash
- registry tests still pass without importing pygame during registry-only access

### Slice 2: Difficulty Specs And Board Seeding

Goal: establish the fixed board sizes and first-click-safe mine generation.

Tasks:

1. Define `DifficultySpec` and the three MVP difficulties
2. Create `new_game_state` for an unseeded board
3. Implement `seed_board` using a supplied RNG hook for deterministic tests
4. Precompute adjacent mine counts after seeding
5. Add tests for board dimensions, mine counts, and first-click safety

Done when:

- Sprout, Meadow, and Trail are represented in logic exactly as designed
- seeded boards contain the intended mine count
- the first revealed tile is never a mine

### Slice 3: Reveal, Cascade, Flags, And End States

Goal: make the pure board game fully playable in logic before scene work expands.

Tasks:

1. Implement `reveal_tile`
2. Implement zero-region cascade reveal
3. Implement `toggle_flag`
4. Implement win detection and loss detection
5. Block illegal mutations after terminal states
6. Add tests for numbered reveals, zero cascades, mine loss, flag behavior, and win conditions

Done when:

- deterministic logic tests prove the reveal loop works without scene involvement
- win and loss states are final and stable

### Slice 4: Safe Hint Engine

Goal: compute hintable safe moves before building the hint UI.

Tasks:

1. Implement satisfied-number safe-open detection
2. Implement equal-remainder subset safe-open detection
3. Return structured hint results with reasons
4. Add tests for both hint families and no-hint states

Done when:

- hint logic returns only hidden unflagged safe tiles in deterministic test boards
- no hint is returned when the board requires a guess

### Slice 5: Base Play Scene

Goal: deliver a fully playable mouse-first version without final polish.

Tasks:

1. Build difficulty select screen
2. Build board layout math for 8x8, 10x10, and 12x12 while preserving large tiles
3. Add top HUD and bottom tool row
4. Add `Open` and `Flag` tool switching
5. Map left-clicks on board tiles to logic actions
6. Add replay and back navigation

Done when:

- a child can start a difficulty and finish a round using only left-click plus on-screen controls
- board tiles remain comfortably readable at all three sizes

### Slice 6: Hint UI And Readability Pass

Goal: connect the safe hint engine to clear board guidance.

Tasks:

1. Add Hint button state and availability logic
2. Render highlighted safe tiles distinctly from hover and flags
3. Add optional one-line explanation text for hint reason
4. Ensure hint visuals never hide clue numbers
5. Add scene tests for hint visibility and state transitions

Done when:

- pressing Hint highlights only provably safe tiles
- hint states are readable and do not clutter the board

### Slice 7: Sound And Animation FX

Goal: make the game feel lively and forgiving.

Tasks:

1. Add hover lift and tile-open pop animation
2. Add cascade reveal ripple animation
3. Add flag placement and removal bounce
4. Add loss explosion burst and brief board shake
5. Add win shimmer or star sweep
6. Add short sounds for reveal, cascade, flag, hint, win, and explosion

Implementation notes:

- effects should stay short and readable for young players
- explosion should feel surprising and playful, not harsh
- scene should continue to derive correctness from logic state, not from animation state

Done when:

- all core actions have visible feedback
- mine loss produces a fun readable explosion sequence
- sounds and effects do not obscure board readability

### Slice 8: Integration, Validation, And Final Tuning

Goal: confirm the game fits the repo and remains stable.

Tasks:

1. Update launcher-facing metadata
2. Run `tests/test_minesweeper_logic.py`
3. Run `tests/test_minesweeper_scene.py`
4. Run `tests/test_registry.py`
5. Run the full unittest suite
6. Run the short headless smoke test
7. Tune any layout edge cases discovered during playtesting

Done when:

- Minesweeper integrates cleanly without breaking existing games
- tests and smoke validation pass

## File-Level Task Checklist

### `maogame/games/minesweeper/__init__.py`

- define `GAME`
- set game id, title, and short summary
- implement lazy `scene_factory`

### `maogame/games/minesweeper/logic.py`

- define `DifficultySpec`
- define `BoardState`, `RevealResult`, and hint structures
- define the three fixed difficulties
- implement deferred first-click-safe mine seeding
- precompute adjacent mine counts
- implement reveal behavior and zero cascades
- implement flag toggle rules
- implement win and loss detection
- implement remaining mine estimate
- implement safe hint detection for satisfied-number and subset cases

### `maogame/games/minesweeper/scene.py`

- difficulty select UI
- board layout math for three board sizes
- HUD and bottom control row
- open and flag tool switching
- board hover and click hit-testing
- hint button state and highlight rendering
- result overlays and replay flow
- hover, reveal, cascade, flag, win, and explosion animations
- sound loading or tone generation hooks

### `tests/test_minesweeper_logic.py`

- difficulty definitions
- first-click safety tests
- seeded mine count tests
- adjacent-count correctness tests
- zero-cascade tests
- mine-loss tests
- flag toggle tests
- win-condition tests
- safe-hint rule tests
- no-guess hint absence tests

### `tests/test_minesweeper_scene.py`

- difficulty selection tests
- board hit-testing tests
- open and flag tool tests
- left-click interaction tests
- optional right-click flag parity tests
- hint-button behavior tests
- result overlay tests
- tile-size floor or board-fit layout tests

### `tests/test_registry.py`

- confirm Minesweeper is registered
- confirm game id and title are stable

## Suggested Development Order

Recommended commit order:

1. package registration and placeholder scene
2. difficulty specs and first-click-safe board seeding
3. reveal, cascade, flag, and terminal-state logic
4. safe hint engine
5. playable mouse-first scene
6. hint UI and readability pass
7. sound and animation FX
8. full validation and tuning

This order keeps rule correctness ahead of effects work and makes failures easier to localize.

## Suggested First Coding Milestone

If implementation starts now, the first narrow milestone should be:

1. create `maogame/games/minesweeper/__init__.py`
2. register the game in the central registry
3. create `maogame/games/minesweeper/logic.py`
4. implement difficulty specs and first-click-safe seeding
5. create `tests/test_minesweeper_logic.py` covering board size, mine count, and safe opening

Why this first:

- it locks down the most important contract for the rest of the game
- it keeps early debugging inside pure logic
- it proves the child-friendly board sizing decisions before scene code exists

## Validation Commands

Use the repo's standard commands:

- `.venv/bin/python -m unittest tests.test_minesweeper_logic`
- `.venv/bin/python -m unittest tests.test_minesweeper_scene`
- `.venv/bin/python -m unittest tests.test_registry`
- `.venv/bin/python -m unittest discover -s tests`
- `.venv/bin/python -m maogame --headless --max-frames 3`

## Definition Of Done For MVP

MVP is complete when all of the following are true:

- Minesweeper appears in the launcher and opens reliably
- the game offers the three selected difficulty levels
- every difficulty keeps tiles large enough to read and click comfortably
- first click is always safe
- left-click plus on-screen controls are sufficient for full play
- safe hints highlight only provably safe open tiles
- loss includes a fun explosion effect and clear post-loss board state
- win and loss flows both offer replay cleanly
- logic and scene tests pass
- existing repo tests still pass

## Main Risks And Mitigations

### Risk: board generation makes first-click safety awkward or inconsistent

Mitigation:

- defer mine placement until the first reveal
- keep RNG injection explicit for tests
- test board sizes and mine counts independently from scene code

### Risk: hint logic becomes too clever to trust

Mitigation:

- restrict MVP hints to two proof families only
- return structured reasons for each hint
- add deterministic fixture boards for every hint rule

### Risk: smaller tiles on the hardest board become hard for children to target

Mitigation:

- cap MVP board size at 12x12
- lock layout to a board area that preserves about 42 px tiles
- add a layout test that asserts minimum tile size

### Risk: effects overwhelm clue readability

Mitigation:

- keep animations short
- layer highlights behind numbers
- tune sounds and screen shake conservatively

## Open Decisions

- Whether first click should guarantee a zero-adjacent reveal or only a safe tile
- Whether sounds should ship as tiny bundled assets or generated tones
- Whether post-MVP should add chord-click behavior on satisfied numbered tiles