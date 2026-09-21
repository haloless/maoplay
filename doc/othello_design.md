# Othello Design

## Concept Summary

- Game ID: othello
- Working title: Neon Othello
- Target player level: 8+ or any child/adult ready for simple board-strategy play
- Primary learning goal: Build turn planning, pattern recognition, and consequence tracking
- Session length: 8-15 minutes per match

Neon Othello is a mouse-first 8x8 board game based on classic Othello/Reversi rules. It supports both Human vs Human and Human vs PC play, includes undo, shows legal move hints, and uses a polished neon-table style so the game feels more special than a plain grid.

## Why It Fits This Repo

- Core rules, move generation, flipping, undo history, and simple AI can live cleanly in `logic.py` without pygame dependencies.
- Rendering, hover states, click handling, animations, and menu flow belong in `scene.py`, matching the existing repo split.
- The game is self-contained and fits a normal `maogame.games.othello` package with lazy registration.
- The rules are deterministic and straightforward to cover with `unittest`.

## Assumptions

- The repo can support a strategy game even though it is less quiz-oriented than some current titles.
- MVP will be mouse-first; keyboard-only parity is not required for the first playable version.
- The first CPU opponent should feel understandable and fair, not strong.

## Candidate Presentation Concepts Considered

1. Classic Wooden Table
- Warm wood board, realistic disks, low visual risk.
- Very readable and easy to implement.
- Downside: can look generic beside the repo's more playful games.

2. Neon Arena
- Dark teal board, glowing move markers, glossy black and white disks, animated edge lights.
- Feels modern and distinct while staying readable.
- Slightly more rendering work, but still achievable with pygame primitives.

3. Ink Garden
- Soft paper texture, brush-ring hints, calming ambient style.
- Child-friendly and artistic.
- Downside: weaker contrast unless tuned carefully.

4. Space Command Grid
- Sci-fi board with hologram disks and terminal HUD.
- Memorable and playful.
- Downside: theme can distract from the board state.

## Selected Direction

Neon Arena is the selected visual direction.

Rationale:
- It gives the user-requested cool style without making the board harder to read.
- Legal moves and hover targets can be shown with clear glow markers.
- It supports satisfying disk-flip animation using simple scaling and color transitions.

## Final Gameplay Requirements

### Core Rules

- Standard 8x8 Othello rules.
- Initial setup uses the standard four center disks.
- Black moves first.
- A move is legal only if placing a disk brackets one or more opponent disks in at least one of the 8 directions.
- All bracketed lines are flipped immediately after a legal move.
- If the active player has no legal moves, that player automatically passes.
- The match ends when:
- both players have no legal moves, or
- the board is full.
- Winner is the player with more disks at end of match.
- A tied disk count results in a draw state.

### Supported Modes

1. Human vs Human
- Two local players alternate on the same device.
- Both players use the mouse to place disks.

2. Human vs PC
- One local player plays against a simple CPU opponent.
- MVP options:
- human can choose to play Black or White before the match starts,
- CPU automatically takes the other side.

### Turn Flow

1. Determine active side.
2. Compute legal moves.
3. If no legal moves exist, show a short pass banner and hand turn to the other side.
4. If legal moves exist:
- render hint markers on all legal cells,
- allow the active human player to click a legal cell, or
- if CPU turn, choose a move using the simple AI.
5. Apply flips.
6. Push move into undo history.
7. Update disk counts, turn indicator, and endgame state.

## Undo Requirements

- Undo must be available during active play through a visible on-screen button.
- Undo must not be available after the match result screen is shown.

Human vs Human undo behavior:
- Each press undoes exactly one move.
- Undo returns the board, turn, counts, and pass state to the previous snapshot.

Human vs PC undo behavior:
- If the CPU has already answered the player's last move, one undo press removes both the CPU move and the immediately preceding human move.
- This returns control to the human player so they can choose a different move.
- If undo is pressed before the CPU has taken its turn, only the human's pending last move is undone.

Implementation rule:
- Store full immutable move snapshots or equivalent reconstructable history so undo is exact and simple to reason about.

## Hint Requirements

- The game must show all currently legal placement locations for the active side.
- Legal locations should appear as small glowing rings or dots centered in empty cells.
- On mouse hover over a legal cell, show a ghost disk in the active player's color.
- Add a Hint toggle button with two states:
- On: legal move markers are visible,
- Off: legal move markers are hidden, but hovering a legal cell can still show the ghost disk.

Optional enhancement after MVP:
- A stronger recommendation hint can highlight one suggested move using the same heuristic as the CPU.

## Simple AI Requirements

The CPU should be deterministic, understandable, and good enough for casual play.

### AI Strategy For MVP

- Evaluate all legal moves and choose the move with the highest heuristic score.
- Use a 1-ply search only for MVP; no minimax is required.
- Break ties deterministically in row-major order so tests remain stable.

### Heuristic Priorities

1. Prefer corner squares strongly.
2. Avoid giving away dangerous X-squares and C-squares early when better options exist.
3. Prefer moves that reduce the opponent's next-turn mobility.
4. Prefer moves that increase the CPU's own legal move count next turn.
5. Prefer higher flip count only as a lower-priority signal.

### AI Timing

- After the human move resolves, wait about 250-500 ms before the CPU places its disk so the action is readable.
- CPU thinking delay should be scene-level only; logic functions remain synchronous and testable.

## Logic Requirements (`logic.py`)

### Data Model

- `Disk`: enum or equivalent constants for empty, black, white.
- `Coord`: row and column tuple.
- `Move`: dataclass with side, coord, flipped_coords, and whether the turn followed a pass.
- `BoardState`: dataclass containing:
- board grid,
- active side,
- black count,
- white count,
- consecutive_passes,
- winner if terminal,
- move history or snapshot history.
- `MatchOptions`: dataclass containing mode, human side, hint default, and CPU enabled flag.

### Required Functions

- `new_game_state() -> BoardState`
- `opponent(side) -> Disk`
- `in_bounds(row, col) -> bool`
- `legal_moves(state, side) -> list[Coord]`
- `flips_for_move(state, side, coord) -> list[Coord]`
- `is_legal_move(state, side, coord) -> bool`
- `apply_move(state, side, coord) -> BoardState`
- `apply_pass(state, side) -> BoardState`
- `can_player_move(state, side) -> bool`
- `is_terminal(state) -> bool`
- `winner_for_state(state) -> Disk | None`
- `score_counts(state) -> tuple[int, int]`
- `undo_one_step(state) -> BoardState`
- `choose_cpu_move(state, side) -> Coord | None`
- `heuristic_score(state, side, coord) -> int`

### Logic Rules

- Logic must not depend on pygame.
- Board representation should be easy to copy safely for undo.
- `apply_move` must reject illegal coordinates with a clear exception or guard return, whichever matches repo style.
- Endgame winner must be computed from disk counts only when terminal.
- Automatic passes should be explicit in state so the scene can show pass messaging.

## Scene And UI Requirements (`scene.py`)

### Scene Flow

1. Mode Select
- Buttons: Human vs Human, Human vs PC.

2. Match Setup
- If Human vs PC, let the player choose Black or White.
- Let the player toggle hints default On or Off.
- Button to start match.

3. Match Scene
- Main board, score HUD, turn banner, Undo button, Hint toggle, Back button.

4. Result Overlay
- Winner, final counts, Play Again, Back to Launcher.

### Board Interaction

- Entire match must be playable with the mouse.
- Clicking a legal empty cell commits the move.
- Clicking an illegal cell does nothing except optional soft feedback.
- Hovering a legal cell shows a ghost disk preview.
- Hovering an illegal cell should not mislead the player with a preview.

### Placement And Reversal Animation Requirements

- Every legal move must trigger a visible placement animation for the newly placed disk.
- Placement animation should feel crisp and readable rather than slow:
- target duration about 120-220 ms,
- use a short drop, scale-in, or glow-settle effect,
- finish in the exact final board position with no ambiguity about the committed move.
- Every flipped disk must animate its reversal instead of changing instantly.
- Reversal animation should communicate side change clearly:
- target duration about 160-280 ms per disk,
- use a horizontal squash/rotate illusion or scale-through-thin flip effect,
- transition through a narrow mid-flip state before revealing the new face color.
- When one move flips multiple disks, the scene may animate them:
- simultaneously for speed, or
- in a very short ripple ordered from the placed disk outward for extra polish.
- Input on the board should be temporarily locked while placement and flip animations are playing so state and visuals cannot desynchronize.
- Undo should also animate the board rollback in a short readable way, but this can be simpler than forward move animation.

### Visual Direction

- Use a dark teal or green board field with subtle gradient lighting.
- Use glossy black and ivory disks with a slight rim highlight.
- Use cyan or gold glow markers for legal-move hints.
- Use a sleek, arcade-style title treatment and large readable labels.
- Add restrained motion:
- disk placement animation for the newly committed move,
- disk reversal animation for every flipped disk,
- turn-indicator pulse,
- result overlay fade-in.

### Layout

- Center: square 8x8 board.
- Top-left: match title and mode label.
- Top-right: disk counts for Black and White.
- Bottom-left: active turn indicator.
- Bottom-center: Undo and Hint buttons.
- Bottom-right: Back button.
- On wider screens, optionally place counts and controls in side panels while keeping the board centered.

### Readability And Accessibility

- Cell boundaries must remain readable against the board texture.
- Hint markers must not hide the disk colors.
- Active-turn messaging must be visible without reading tiny text.
- Avoid relying on color alone; use labels such as `Black Turn` and `White Turn`.

## Mouse Operation Requirements

- Menu buttons support hover and click states.
- Board cells map cleanly from mouse coordinates to row and column.
- Undo, Hint, Play Again, and Back are clickable.
- During CPU turn, board clicks should be ignored.

## Asset Needs

- MVP should use pygame shapes, gradients, and text only.
- No external art is required for the first version.
- Optional enhancement: one stylized title font if licensing is clearly acceptable.

## Package And Registration Plan

- Add package: `maogame/games/othello/`
- Files:
- `__init__.py` with `GAME` registration object
- `logic.py` for rules, undo, and CPU move selection
- `scene.py` for menus, board rendering, mouse handling, and animations
- Registration summary:
- title should clearly indicate the game is Othello/Reversi,
- scene import must stay lazy inside the factory.

## Implementation Milestones

1. Logic foundation
- Implement board representation, legal move search, flipping, pass handling, terminal detection, and winner calculation.
- Add snapshot-based undo support.

2. CPU opponent
- Implement heuristic move scoring with deterministic tiebreaking.
- Add tests for corners, legality, and stable choice behavior.

3. Base playable scene
- Build mode select and match setup screens.
- Render board, counts, turn banner, and mouse-driven placement.
- Add legal move hints and ghost disk hover preview.

4. Undo and flow polish
- Add Undo behavior for both HvH and HvPC.
- Add pass messaging, result overlay, and replay flow.
- Animate undo rollback clearly enough that players can track what changed.

5. Visual polish
- Add neon board treatment, placement animation, reversal animation, hover glow, and button states.
- Validate readability on both larger and smaller window sizes.

6. Integration and validation
- Register the game in the launcher.
- Run targeted unit tests, full unittest suite, and short headless smoke test.

## Test Matrix (`unittest`)

Create tests in `tests/test_othello_logic.py` and `tests/test_othello_scene.py`.

1. Initial state
- Board starts with the standard four center disks.
- Black is the first active player.
- Initial counts are 2 black and 2 white.

2. Move legality
- Legal moves from the starting position match the standard four black openings.
- Illegal moves return no flips.
- Out-of-bounds coordinates are rejected safely.

3. Move application
- Applying a legal move places one disk and flips the expected line.
- Multi-direction flips work correctly.
- Counts update correctly after each move.

4. Pass and terminal handling
- A player with no legal moves triggers a pass state.
- Two consecutive no-move turns end the game.
- Full board also ends the game.
- Winner and draw detection match final counts.

5. Undo
- HvH undo restores the exact previous board and active side.
- HvPC undo after a CPU reply removes both the CPU move and prior human move.
- Undo from the initial state leaves the board unchanged.

6. CPU selection
- CPU always returns a legal move when one exists.
- CPU returns `None` when no move exists.
- CPU prefers a corner over a non-corner when both are legal.
- Tie-breaking is deterministic.

7. Hint and hover scene behavior
- Scene exposes or computes legal markers for the active side.
- Hovering a legal cell shows a preview state.
- Hovering an illegal cell does not.

8. Mouse interaction scene behavior
- Clicking a legal cell applies a move.
- Clicking an illegal cell does not mutate state.
- Buttons trigger Undo, Hint toggle, and Back actions correctly.
- Board input is ignored during CPU turn.

## Acceptance Criteria

1. A full Human vs Human match can be played with mouse input only.
2. A full Human vs PC match can be played with a deterministic simple CPU opponent.
3. Legal move hints can be displayed and hidden with a UI toggle.
4. Hovering a legal cell shows a ghost disk preview.
5. Undo works correctly in both modes, including paired undo behavior for HvPC.
6. Pass turns are handled automatically and clearly communicated.
7. Endgame winner or draw is shown with final black and white counts.
8. Logic unit tests cover legal moves, flipping, pass handling, undo, and CPU heuristics.
9. The game appears in the launcher without requiring pygame import during registry-only tests.
10. Every committed move shows a placement animation for the new disk and a reversal animation for all flipped disks.
11. The visual presentation includes at least board glow, hover preview, and animated move feedback so the interface feels intentionally styled rather than plain.

## Open Decisions (TBD)

- TBD: whether to expose more than one CPU difficulty in the first public version.
- TBD: whether HvPC should default the human player to Black or remember the last chosen side.
- TBD: whether the stronger single-move recommendation hint should ship in MVP or follow after baseline legal-move hints.