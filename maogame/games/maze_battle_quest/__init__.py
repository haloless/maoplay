from maogame.core.registry import GameSpec


def create_scene():
    from .scene import MazeBattleQuestScene

    return MazeBattleQuestScene()


GAME = GameSpec(
    game_id="maze_battle_quest",
    title="迷宫勇者寻宝",
    summary="探索随机迷宫，答题击败敌人，最终找到宝箱。",
    age_band="7-10 岁",
    scene_factory=create_scene,
)