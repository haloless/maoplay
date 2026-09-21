# Minesweeper Design

## Concept Summary

- Game ID: minesweeper
- Working title: Spark Sweep Minesweeper
- Target player level: early primary school learners who can control a mouse and recognize small numbers
- Primary learning goals: build mouse confidence, careful clicking, and step-by-step logical deduction
- Session length: 3-8 minutes per round

Spark Sweep Minesweeper is a child-friendly, mouse-first adaptation of classic Minesweeper. The player uncovers a field of large rounded tiles, reads nearby number clues, marks likely mines, and clears every safe tile without triggering a hidden spark mine. The design keeps boards small enough to preserve large clickable tiles, offers provably safe hints, and uses cheerful sound and animation so mistakes feel playful rather than harsh.

## Why It Fits This Repo

- Mine placement, number generation, reveal cascades, hint detection, and win-loss checks can live cleanly in `logic.py` without pygame dependencies.
- Tile rendering, hover feedback, button handling, sounds, and animation belong in `scene.py`, matching the repo's existing split.
- The game is self-contained under `maogame.games.minesweeper` and can be registered lazily like the other titles.
- The rule set is deterministic after seeding and should be straightforward to cover with `unittest`.

## Assumptions

- MVP is single-player only.
- Mouse-first play is required; keyboard shortcuts can be added later but are not required for the first version.
- The first click must always be safe, and the board generator may defer mine placement until that click.
- Hints should teach deduction and should never reveal information that is not logically provable from the visible board.

## Candidate Presentation Concepts Considered

1. Garden Scout
- Rounded grass tiles, flower flags, bright clue numbers, and colorful spark-burst mine explosions.
- Friendly for younger players and easy to read.
- Best fit for the child-focused goal.

2. Toy Workshop
- Wooden toy blocks, wind-up hazard markers, and tinkly workshop sounds.
- Strong tactile feel and clear click affordances.
- Slightly busier visuals than necessary for reading numbers quickly.

3. Treasure Map Sweep
- Sand tiles, gem markers, and puff-cloud trap effects.
- Adventurous tone and easy difficulty labeling.
- Lower number contrast unless tightly controlled.

## Selected Direction

Garden Scout is the selected direction.

Rationale:
- It softens the mine theme without hiding the classic Minesweeper structure.
- Rounded grassy tiles and bright flowers support the requirement that tiles be easy for a child to observe.
- Spark-burst loss effects can feel fun and readable without looking violent.

## Final Gameplay Requirements

### Core Rules

- The game follows classic Minesweeper structure: hidden mines, numbered clue tiles, flagging, safe reveals, win by revealing all non-mine tiles, lose by opening a mine.
- The first open action must always land on a safe tile.
- The first open action should prefer a zero-adjacent tile when the generator can do so without special-case complexity.
- Revealing a zero tile must automatically cascade to adjacent zero regions and their bordering numbered tiles.
- Flagged tiles cannot be opened until unflagged.
- The player may win even if some mines remain unflagged, as long as every non-mine tile is revealed.

### Mouse-First Interaction Model

- The default interaction uses large on-screen tool buttons: `Open` and `Flag`.
- Left click on the board applies the currently selected tool.
- Right click may toggle a flag directly as an optional shortcut, but MVP must remain fully playable without requiring right click.
- Hovering a hidden tile should visibly raise or glow that tile before click.
- Misclicks on already revealed tiles or blocked actions should produce soft feedback rather than silent failure.

### Difficulty Levels And Board Sizing

The board must stay visually large inside the current 960x640 app window. The recommended playfield target is a square board area around 504x504 pixels, leaving room for a top status band and bottom control row.

Selected MVP difficulties:

1. Sprout
- Board: 8x8
- Mines: 8
- Approximate tile size on a 504 px board: 63 px
- Purpose: first-time mouse control and early deduction

2. Meadow
- Board: 10x10
- Mines: 16
- Approximate tile size on a 504 px board: 50 px
- Purpose: balanced default mode with enough clues for logic practice

3. Trail
- Board: 12x12
- Mines: 24
- Approximate tile size on a 504 px board: 42 px
- Purpose: harder deduction while keeping tiles large enough for children to read and target

Difficulty constraints:
- Do not exceed 12 columns or 12 rows in MVP.
- Do not reduce tile size below roughly 40 px in the main play layout.
- Show board size and mine count directly on each difficulty card so the parent or child can choose intentionally.

### Turn-Free Player Loop

1. Choose difficulty.
2. Start with `Open` selected.
3. Reveal safe spaces, read number clues, and switch to `Flag` when the child wants to mark a mine.
4. Use the Hint button when the board contains a provably safe next move.
5. Repeat until the board is cleared or a mine is triggered.
6. On win or loss, show a short celebratory or playful result overlay with replay options.

## Hint Requirements

- The game must be able to highlight tiles that can be opened immediately and safely.
- Highlighted tiles must always be logically safe from the current visible board state.
- Hint logic must never guess and must never expose a mine location directly in MVP.

### Safe Hint Rules For MVP

The hint system should compute safe open tiles using local deterministic rules:

1. Satisfied-number rule
- If a revealed numbered tile already has the same count of adjacent flags as its clue number, every other adjacent hidden unflagged tile is safe to open.

2. Equal-remainder subset rule
- Compare two revealed numbered tiles after subtracting adjacent flags.
- If both tiles need the same number of remaining mines, and one hidden-neighbor set is a subset of the other, then every tile in the larger-only remainder is safe.

Hint behavior requirements:
- The Hint button should pulse or glow only when at least one safe hint exists.
- Pressing Hint should highlight all currently safe open tiles for a short duration or until the next action.
- If no safe hint exists, the button should show a gentle `No sure hint yet` state instead of fabricating a move.
- The scene may optionally show a one-line explanation such as `These tiles are safe because this flower number already has all its flags.`

## Visual Direction And Feedback Plan

### Art Direction

- Use chunky rounded square tiles with a soft grass or felt-board look.
- Hidden tiles should feel raised and touchable, with a visible hover lift.
- Revealed tiles should flatten and brighten so state changes are obvious.
- Number clues should use high-contrast colors with bold outlines.
- Mines should read as playful spark-bombs or poppers rather than military explosives.

### Feedback Plan

- Hover: tile brightens and lifts by a few pixels.
- Open success: quick pop animation and light click sound.
- Cascade reveal: ripple of smaller pops with twinkle accents.
- Flag placement: short plant or pin animation with a clean marker sound.
- Safe hint: animated ring or leaf-glow highlight around safe tiles.
- Loss: colorful spark burst, brief board shake, then reveal remaining mines.
- Win: board shimmer, success chime, and a small shower of stars or petals.

## Logic Requirements (`logic.py`)

### Data Model

- `Coord`: row and column tuple.
- `DifficultySpec`: dataclass with id, label, rows, cols, mine_count, and optional description.
- `GameStatus`: enum or string constants for `ready`, `playing`, `won`, and `lost`.
- `HintReason`: enum or string constants for why a tile is safe.
- `HintTile`: dataclass with coord and reason.
- `RevealResult`: dataclass listing newly revealed coords, whether a mine exploded, whether the reveal cascaded, and resulting status.
- `BoardState`: dataclass containing:
- difficulty spec,
- mine positions,
- adjacent counts,
- revealed coords,
- flagged coords,
- status,
- first_click_coord or seeded flag,
- exploded coord if any,
- remaining safe tile count.

Representation guidance:
- Keep the state immutable-friendly, for example by storing mine positions, revealed tiles, and flagged tiles as `frozenset[Coord]`.
- Keep adjacency counts precomputed after seeding so scene queries stay cheap.
- Keep hint computation pure and derived from visible state.

### Required Functions

- `difficulty_specs() -> tuple[DifficultySpec, ...]`
- `new_game_state(difficulty: DifficultySpec) -> BoardState`
- `neighbors(state, coord) -> list[Coord]`
- `seed_board(state, first_click: Coord, rng) -> BoardState`
- `adjacent_mine_count(state, coord) -> int`
- `tile_is_revealed(state, coord) -> bool`
- `tile_is_flagged(state, coord) -> bool`
- `toggle_flag(state, coord) -> BoardState`
- `reveal_tile(state, coord, rng=None) -> tuple[BoardState, RevealResult]`
- `cascade_reveal(state, start_coord) -> tuple[BoardState, tuple[Coord, ...]]`
- `visible_number(state, coord) -> int | None`
- `safe_open_hints(state) -> list[HintTile]`
- `remaining_mines_estimate(state) -> int`
- `is_won(state) -> bool`
- `is_lost(state) -> bool`

### Logic Rules

- `logic.py` must not depend on pygame.
- Mine placement must exclude the first opened tile.
- Reveal cascade must be deterministic and easy to test.
- Flagging an already revealed tile should be ignored safely.
- Once the state is `won` or `lost`, board mutations should be blocked except through a full restart.
- Hint results must only include currently hidden, unflagged, provably safe tiles.

## Scene And UI Requirements (`scene.py`)

### Scene Flow

1. Intro / Difficulty Select
- Large difficulty cards for Sprout, Meadow, and Trail.
- Short parent-friendly text describing board size and mine count.
- Start button and Back button.

2. Active Play Scene
- Top HUD with difficulty label, remaining mine estimate, restart, and hint button.
- Centered square board with large tiles.
- Bottom tool row with `Open`, `Flag`, and Back controls.

3. Result Overlay
- Win or loss message.
- Replay same difficulty.
- Return to difficulty select.
- Return to launcher.

### Layout Guidance

- Keep the board centered and square.
- Reserve enough vertical space so the smallest tiles in Trail mode still remain at least about 42 px.
- Use large control buttons no smaller than about 120x44 px where practical.
- Keep the Hint button close to the main board so children learn to connect the prompt with the grid.

### Readability And Accessibility

- Tile borders must remain visible against both hidden and revealed states.
- Number clues must use bold text with strong contrast and not rely on color alone for readability.
- Hidden, revealed, flagged, hinted, and exploded tiles must all have distinct silhouettes or shading, not only distinct colors.
- Hover states should be visible but must not obscure clue numbers.
- Result messaging should be large enough to read from a normal child desk distance.
- Right-click-only mechanics must not be required for success.

### Mouse Operation Requirements

- Hover states for buttons and board tiles are required.
- Clicking a difficulty card selects it clearly.
- Clicking `Open` and `Flag` must visibly switch the active tool.
- Left-clicking a tile with the selected tool must respond immediately.
- Optional right-click flagging should mirror the on-screen `Flag` tool behavior.
- After a loss, the board should stop accepting input except for replay or navigation controls.

## Sound And Animation Requirements

### Sound

- Include short sounds for:
- tile open,
- cascade sequence,
- flag place/remove,
- hint activation,
- mine explosion,
- win result.
- Sounds should be cheerful and short, not startling.
- Provide a path to disable sounds through a scene-level toggle or future shared settings hook.

### Animation

- Opening one tile: quick scale-down then settle, target 90-140 ms.
- Cascade reveal: stagger newly revealed tiles in a short outward ripple, target 40-70 ms per wave.
- Hint highlight: looping ring or pulse that remains readable and not distracting.
- Flag place/remove: small bounce or plant motion, target 100-140 ms.
- Mine explosion: bright spark burst plus brief screen shake, target 300-450 ms, followed by mine reveal.
- Win animation: short board shimmer or star sweep, target under 700 ms before replay options appear.

## Package And Registration Plan

- Add package: `maogame/games/minesweeper/`
- Files:
- `__init__.py` with `GAME` registration object
- `logic.py` for board generation, reveal rules, flags, and hints
- `scene.py` for menus, mouse handling, rendering, sounds, and animation
- Optional `assets/` only if bundled sound files are easier than generated tones

Registration summary:
- keep scene import lazy inside the factory
- title should clearly indicate Minesweeper while still feeling child-friendly

## Implementation Milestones

1. Logic foundation
- difficulty specs, first-click-safe board generation, neighbor counting, reveal cascade, and win-loss checks

2. Flagging and hint model
- flag toggling, remaining mine estimate, safe hint detection, and deterministic tests for satisfied-number and subset hint cases

3. Base playable scene
- difficulty selection, large-board layout, open/flag tools, and mouse-only full play loop

4. Feedback layer
- hover states, hint highlight presentation, win-loss overlays, and clear status messaging

5. Fun polish
- sound effects, cascade animation, spark explosion sequence, and final readability tuning

6. Integration and validation
- launcher registration, targeted tests, full unittest run, and headless smoke test

## Test Matrix (`unittest`)

Create tests in `tests/test_minesweeper_logic.py` and `tests/test_minesweeper_scene.py`.

1. Difficulty specs
- difficulty list includes Sprout, Meadow, and Trail with the selected board sizes and mine counts

2. First-click safety
- first reveal never lands on a mine
- first reveal seeds the board deterministically for a supplied RNG

3. Number generation
- adjacent mine counts are correct for representative seeded boards

4. Reveal behavior
- revealing a safe numbered tile opens only that tile
- revealing a zero tile cascades correctly
- revealing a mine sets loss state and records exploded coord

5. Flag behavior
- hidden tiles can be flagged and unflagged
- revealed tiles cannot be flagged
- remaining mine estimate updates correctly

6. Hint behavior
- satisfied-number rule returns the expected safe tiles
- subset rule returns the expected safe tiles
- hints never include flagged, revealed, or mined tiles in tested deterministic boards

7. Win-loss rules
- game wins when all non-mine tiles are revealed
- game blocks further mutations after win or loss

8. Scene interaction
- clicking difficulty cards changes selected difficulty
- clicking open tool and flag tool changes active mode
- clicking a tile reveals or flags according to active tool
- right-click flagging, if implemented, mirrors the flag tool

9. Scene hint and result flow
- hint button highlights safe tiles only when available
- loss overlay appears after a mine is opened
- replay resets the board using the current difficulty

10. Layout safety
- scene board layout keeps the selected MVP board sizes within the intended tile-size floor

## Acceptance Criteria

1. A child can complete a full round using only the mouse and on-screen controls.
2. The game offers at least three difficulty levels with large readable tiles.
3. The first reveal is always safe.
4. Hint highlights only appear for provably safe open tiles.
5. The board clearly distinguishes hidden, revealed, flagged, hinted, and exploded states.
6. The game includes fun sound and animation feedback, including a readable mine explosion effect.
7. Logic unit tests cover board generation, reveal cascade, flags, hints, and win-loss rules.
8. The game can be registered in the launcher without forcing pygame import during registry-only tests.

## Open Decisions (TBD)

- TBD: whether the first click should be guaranteed to reveal a zero tile or only a safe non-mine tile.
- TBD: whether bundled `.wav` assets or generated tones are the lighter-weight sound implementation for this repo.
- TBD: whether a later version should add optional chord-click behavior on satisfied numbered tiles.