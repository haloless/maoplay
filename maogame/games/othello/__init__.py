from maogame.core.registry import GameSpec


def create_scene():
    from .scene import OthelloScene

    return OthelloScene()


GAME = GameSpec(
    game_id="othello",
    title="Neon Othello",
    summary="Classic Othello with mouse play, hints, undo, and a simple CPU.",
    age_band="8+",
    scene_factory=create_scene,
)