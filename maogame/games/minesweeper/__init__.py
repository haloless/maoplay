from maogame.core.registry import GameSpec


def create_scene():
    from .scene import MinesweeperScene

    return MinesweeperScene()


GAME = GameSpec(
    game_id="minesweeper",
    title="Spark Sweep Minesweeper",
    summary="A child-friendly Minesweeper with large tiles, safe hints, and playful effects.",
    age_band="Ages 6+",
    scene_factory=create_scene,
)