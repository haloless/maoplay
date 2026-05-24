from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from pathlib import Path
from random import Random
import re


GridPos = tuple[int, int]
_DIRECTION_ORDER = ("N", "E", "S", "W")
_DIRECTION_DELTAS = {
    "N": (0, -1),
    "E": (1, 0),
    "S": (0, 1),
    "W": (-1, 0),
}
_OPPOSITE_DIRECTIONS = {"N": "S", "E": "W", "S": "N", "W": "E"}


@dataclass(frozen=True)
class DifficultyConfig:
    level_id: str
    title: str
    maze_width: int
    maze_height: int
    normal_enemy_count: int
    elite_enemy_count: int
    hearts: int
    fog_enabled: bool = False


@dataclass(frozen=True)
class MazeCell:
    x: int
    y: int
    walls: tuple[bool, bool, bool, bool]


@dataclass(frozen=True)
class MazeLayout:
    width: int
    height: int
    cells: tuple[tuple[MazeCell, ...], ...]
    start_pos: GridPos
    chest_pos: GridPos
    solution_path: tuple[GridPos, ...]

    def cell_at(self, pos: GridPos) -> MazeCell:
        x, y = pos
        return self.cells[y][x]


@dataclass(frozen=True)
class EnemySpawn:
    enemy_id: str
    grid_pos: GridPos
    enemy_kind: str
    hit_points: int


@dataclass(frozen=True)
class PlayerClass:
    class_id: str
    title: str
    summary: str
    bonus_hearts: int = 0
    shield_charges: int = 0
    hint_charges: int = 0


@dataclass(frozen=True)
class IdiomEntry:
    text: str
    grade_label: str


@dataclass(frozen=True)
class EnglishEntry:
    prompt_en: str
    answer_zh: str
    distractors_zh: tuple[str, ...]


@dataclass(frozen=True)
class KnowledgeEntry:
    prompt_text: str
    correct_answer: str
    distractors: tuple[str, ...]


@dataclass(frozen=True)
class RadicalEntry:
    prompt_text: str
    correct_answer: str
    distractors: tuple[str, ...]


@dataclass(frozen=True)
class QuestionPrompt:
    question_id: str
    question_type: str
    prompt_text: str
    choices: tuple[str, ...]
    correct_answer: str
    input_mode: str
    hint_text: str = ""
    metadata: dict[str, str | int] | None = None


@dataclass(frozen=True)
class RunState:
    player_class_id: str
    player_pos: GridPos
    remaining_hearts: int
    defeated_enemy_ids: tuple[str, ...] = ()
    score: int = 0
    correct_count: int = 0
    wrong_count: int = 0
    shields_remaining: int = 0
    hints_remaining: int = 0
    finish_reached: bool = False


@dataclass(frozen=True)
class MovementResult:
    next_state: RunState
    moved: bool
    hit_wall: bool
    encountered_enemy_id: str | None = None
    reached_chest: bool = False


@dataclass(frozen=True)
class BattleResolution:
    next_state: RunState
    next_enemy: EnemySpawn | None
    enemy_defeated: bool
    player_damaged: bool
    player_defeated: bool


DIFFICULTIES = (
    DifficultyConfig(
        level_id="easy",
        title="简单",
        maze_width=8,
        maze_height=6,
        normal_enemy_count=3,
        elite_enemy_count=0,
        hearts=5,
        fog_enabled=False,
    ),
    DifficultyConfig(
        level_id="medium",
        title="中等",
        maze_width=12,
        maze_height=9,
        normal_enemy_count=5,
        elite_enemy_count=0,
        hearts=4,
        fog_enabled=False,
    ),
    DifficultyConfig(
        level_id="hard",
        title="困难",
        maze_width=16,
        maze_height=12,
        normal_enemy_count=7,
        elite_enemy_count=1,
        hearts=3,
        fog_enabled=True,
    ),
)

PLAYER_CLASSES = (
    PlayerClass(
        class_id="warrior",
        title="小勇士",
        summary="初始多 1 颗心。",
        bonus_hearts=1,
    ),
    PlayerClass(
        class_id="mage",
        title="小魔法师",
        summary="每局可免伤 1 次。",
        shield_charges=1,
    ),
    PlayerClass(
        class_id="ranger",
        title="小猎手",
        summary="每局可提示宝箱方向 1 次。",
        hint_charges=1,
    ),
)

DEFAULT_KEYBOARD_SEQUENCES = (
    "asdf",
    "jkl;",
    "cat42",
    "sun7",
    "maze9",
    "tree5",
    "moon8",
    "fish3",
    "book4",
    "rain2",
    "brave12",
    "arrow321",
    "flower66",
    "dragon77",
    "happycat",
    "sunrise1",
    "forest22",
    "letter88",
    "pixelhero",
    "forest88",
    "magictrail",
    "spacequest",
    "starlight7",
    "adventure88",
    "treasure123",
    "mazeguardian",
    "cloudisland",
)

DEFAULT_ENGLISH_ENTRIES = (
    EnglishEntry(prompt_en="apple", answer_zh="苹果", distractors_zh=("香蕉", "橙子", "西瓜")),
    EnglishEntry(prompt_en="dog", answer_zh="小狗", distractors_zh=("小猫", "小鸟", "小鱼")),
    EnglishEntry(prompt_en="sun", answer_zh="太阳", distractors_zh=("月亮", "星星", "白云")),
    EnglishEntry(prompt_en="book", answer_zh="书", distractors_zh=("铅笔", "尺子", "书包")),
    EnglishEntry(prompt_en="water", answer_zh="水", distractors_zh=("牛奶", "果汁", "面包")),
    EnglishEntry(prompt_en="cat", answer_zh="小猫", distractors_zh=("小狗", "小兔", "小马")),
    EnglishEntry(prompt_en="bird", answer_zh="小鸟", distractors_zh=("蝴蝶", "蜻蜓", "蜜蜂")),
    EnglishEntry(prompt_en="moon", answer_zh="月亮", distractors_zh=("太阳", "彩虹", "白云")),
    EnglishEntry(prompt_en="star", answer_zh="星星", distractors_zh=("月亮", "太阳", "流星")),
    EnglishEntry(prompt_en="tree", answer_zh="树", distractors_zh=("花", "草", "叶子")),
    EnglishEntry(prompt_en="flower", answer_zh="花", distractors_zh=("树", "草", "果实")),
    EnglishEntry(prompt_en="milk", answer_zh="牛奶", distractors_zh=("水", "果汁", "米饭")),
    EnglishEntry(prompt_en="rice", answer_zh="米饭", distractors_zh=("面条", "馒头", "牛奶")),
    EnglishEntry(prompt_en="school", answer_zh="学校", distractors_zh=("公园", "超市", "医院")),
    EnglishEntry(prompt_en="teacher", answer_zh="老师", distractors_zh=("医生", "司机", "警察")),
    EnglishEntry(prompt_en="chair", answer_zh="椅子", distractors_zh=("桌子", "窗户", "书包")),
    EnglishEntry(prompt_en="window", answer_zh="窗户", distractors_zh=("门", "墙", "地板")),
    EnglishEntry(prompt_en="red", answer_zh="红色", distractors_zh=("蓝色", "绿色", "黄色")),
    EnglishEntry(prompt_en="blue", answer_zh="蓝色", distractors_zh=("红色", "白色", "紫色")),
    EnglishEntry(prompt_en="happy", answer_zh="开心", distractors_zh=("难过", "生气", "紧张")),
    EnglishEntry(prompt_en="friend", answer_zh="朋友", distractors_zh=("老师", "家人", "邻居")),
)

DEFAULT_KNOWLEDGE_ENTRIES = (
    KnowledgeEntry(prompt_text="一年有几个季节？", correct_answer="4", distractors=("2", "3", "5")),
    KnowledgeEntry(prompt_text="彩虹常见有几种颜色？", correct_answer="7", distractors=("5", "6", "8")),
    KnowledgeEntry(prompt_text="白天在天空中最常见的星体是什么？", correct_answer="太阳", distractors=("月亮", "火星", "北极星")),
    KnowledgeEntry(prompt_text="青蛙小时候生活在水里的名字是什么？", correct_answer="蝌蚪", distractors=("小鱼", "蚂蚁", "蜻蜓")),
    KnowledgeEntry(prompt_text="中国国旗上大星星旁边有几颗小星星？", correct_answer="4", distractors=("3", "5", "6")),
    KnowledgeEntry(prompt_text="人体正常有几只眼睛？", correct_answer="2", distractors=("1", "3", "4")),
    KnowledgeEntry(prompt_text="一周有几天？", correct_answer="7", distractors=("5", "6", "8")),
    KnowledgeEntry(prompt_text="中国传统节日春节常用什么颜色表达喜庆？", correct_answer="红色", distractors=("黑色", "灰色", "棕色")),
    KnowledgeEntry(prompt_text="植物进行光合作用主要需要哪一种气体？", correct_answer="二氧化碳", distractors=("氧气", "氮气", "氦气")),
    KnowledgeEntry(prompt_text="地球围着哪个星体公转？", correct_answer="太阳", distractors=("月亮", "金星", "火星")),
    KnowledgeEntry(prompt_text="1米等于多少厘米？", correct_answer="100", distractors=("10", "50", "1000")),
    KnowledgeEntry(prompt_text="“春夏秋冬”中排在第三个的是哪一季？", correct_answer="秋", distractors=("春", "夏", "冬")),
    KnowledgeEntry(prompt_text="熊猫主要吃什么？", correct_answer="竹子", distractors=("胡萝卜", "苹果", "玉米")),
    KnowledgeEntry(prompt_text="红绿灯中表示“可以通行”的颜色是？", correct_answer="绿色", distractors=("红色", "黄色", "蓝色")),
    KnowledgeEntry(prompt_text="一天有多少小时？", correct_answer="24", distractors=("12", "36", "48")),
    KnowledgeEntry(prompt_text="我国常用的文字是什么？", correct_answer="汉字", distractors=("假名", "西里尔字母", "象形符号")),
    KnowledgeEntry(prompt_text="下列哪种动物会下蛋？", correct_answer="母鸡", distractors=("小猫", "小狗", "小羊")),
    KnowledgeEntry(prompt_text="“口渴了要喝什么”最合适？", correct_answer="水", distractors=("沙子", "石头", "树叶")),
    KnowledgeEntry(prompt_text="太阳从哪个方向升起？", correct_answer="东", distractors=("西", "南", "北")),
    KnowledgeEntry(prompt_text="写字时常用来擦错字的文具是？", correct_answer="橡皮", distractors=("尺子", "铅笔盒", "卷笔刀")),
)

DEFAULT_RADICAL_ENTRIES = (
    RadicalEntry(prompt_text="哪个偏旁和“河”相同？", correct_answer="氵", distractors=("扌", "亻", "木")),
    RadicalEntry(prompt_text="哪个偏旁和“打”相同？", correct_answer="扌", distractors=("氵", "口", "女")),
    RadicalEntry(prompt_text="哪个偏旁和“你”相同？", correct_answer="亻", distractors=("讠", "木", "虫")),
    RadicalEntry(prompt_text="哪个偏旁和“树”相同？", correct_answer="木", distractors=("氵", "火", "纟")),
    RadicalEntry(prompt_text="哪个偏旁和“说”相同？", correct_answer="讠", distractors=("扌", "心", "山")),
    RadicalEntry(prompt_text="哪个偏旁和“妈”相同？", correct_answer="女", distractors=("马", "亻", "氵")),
    RadicalEntry(prompt_text="哪个偏旁和“喝”相同？", correct_answer="口", distractors=("氵", "扌", "木")),
    RadicalEntry(prompt_text="哪个偏旁和“明”相同？", correct_answer="日", distractors=("月", "目", "田")),
    RadicalEntry(prompt_text="哪个偏旁和“问”相同？", correct_answer="门", distractors=("口", "心", "木")),
    RadicalEntry(prompt_text="哪个偏旁和“跑”相同？", correct_answer="足", distractors=("手", "口", "女")),
    RadicalEntry(prompt_text="哪个偏旁和“林”相同？", correct_answer="木", distractors=("禾", "土", "日")),
    RadicalEntry(prompt_text="哪个偏旁和“语”相同？", correct_answer="讠", distractors=("纟", "钅", "氵")),
    RadicalEntry(prompt_text="哪个偏旁和“想”相同？", correct_answer="心", distractors=("口", "目", "扌")),
    RadicalEntry(prompt_text="哪个偏旁和“鸡”相同？", correct_answer="鸟", distractors=("马", "鱼", "虫")),
    RadicalEntry(prompt_text="哪个偏旁和“虫”相同？", correct_answer="虫", distractors=("鸟", "鱼", "犬")),
    RadicalEntry(prompt_text="哪个偏旁和“休”相同？", correct_answer="亻", distractors=("扌", "讠", "氵")),
    RadicalEntry(prompt_text="哪个偏旁和“海”相同？", correct_answer="氵", distractors=("木", "火", "口")),
    RadicalEntry(prompt_text="哪个偏旁和“姐”相同？", correct_answer="女", distractors=("口", "土", "纟")),
    RadicalEntry(prompt_text="哪个偏旁和“跑”中的“足”最接近？", correct_answer="足", distractors=("扌", "木", "火")),
    RadicalEntry(prompt_text="哪个偏旁和“唱”相同？", correct_answer="口", distractors=("言", "心", "木")),
)

_ARROW_LABELS = ("上", "右", "下", "左")
_ARROW_TO_GLYPH = {"上": "↑", "右": "→", "下": "↓", "左": "←"}
_ARROW_INDEX = {label: index for index, label in enumerate(_ARROW_LABELS)}

_IDIOM_SOURCE = Path(__file__).resolve().parents[3] / "doc" / "小学成语.md"
_IDIOM_LINE_RE = re.compile(r"^\d+\.(\S{4})[:：]")


def all_player_classes() -> tuple[PlayerClass, ...]:
    return PLAYER_CLASSES


def all_difficulties() -> tuple[DifficultyConfig, ...]:
    return DIFFICULTIES


def difficulty_for(level_id: str) -> DifficultyConfig:
    for difficulty in DIFFICULTIES:
        if difficulty.level_id == level_id:
            return difficulty
    available = ", ".join(difficulty.level_id for difficulty in DIFFICULTIES)
    raise ValueError(f"Unknown difficulty '{level_id}'. Available difficulties: {available}")


def player_class_for(class_id: str) -> PlayerClass:
    for player_class in PLAYER_CLASSES:
        if player_class.class_id == class_id:
            return player_class
    available = ", ".join(player_class.class_id for player_class in PLAYER_CLASSES)
    raise ValueError(f"Unknown player class '{class_id}'. Available classes: {available}")


def initial_run_state(layout: MazeLayout, difficulty: DifficultyConfig, player_class: PlayerClass) -> RunState:
    return RunState(
        player_class_id=player_class.class_id,
        player_pos=layout.start_pos,
        remaining_hearts=difficulty.hearts + player_class.bonus_hearts,
        shields_remaining=player_class.shield_charges,
        hints_remaining=player_class.hint_charges,
    )


def build_maze(rng: Random, difficulty: DifficultyConfig) -> MazeLayout:
    grid = [
        [{direction: True for direction in _DIRECTION_ORDER} for _ in range(difficulty.maze_width)]
        for _ in range(difficulty.maze_height)
    ]
    start_pos = (0, 0)
    stack = [start_pos]
    visited = {start_pos}

    while stack:
        x, y = stack[-1]
        candidates: list[tuple[str, GridPos]] = []
        for direction, (dx, dy) in _DIRECTION_DELTAS.items():
            nx = x + dx
            ny = y + dy
            if 0 <= nx < difficulty.maze_width and 0 <= ny < difficulty.maze_height:
                neighbor = (nx, ny)
                if neighbor not in visited:
                    candidates.append((direction, neighbor))

        if not candidates:
            stack.pop()
            continue

        direction, neighbor = rng.choice(candidates)
        nx, ny = neighbor
        grid[y][x][direction] = False
        grid[ny][nx][_OPPOSITE_DIRECTIONS[direction]] = False
        visited.add(neighbor)
        stack.append(neighbor)

    cells = tuple(
        tuple(
            MazeCell(
                x=x,
                y=y,
                walls=tuple(grid[y][x][direction] for direction in _DIRECTION_ORDER),
            )
            for x in range(difficulty.maze_width)
        )
        for y in range(difficulty.maze_height)
    )

    provisional_layout = MazeLayout(
        width=difficulty.maze_width,
        height=difficulty.maze_height,
        cells=cells,
        start_pos=start_pos,
        chest_pos=start_pos,
        solution_path=(start_pos,),
    )
    chest_pos = find_farthest_cell(provisional_layout, start_pos)
    solution_path = shortest_path(provisional_layout, start_pos, chest_pos)
    return MazeLayout(
        width=difficulty.maze_width,
        height=difficulty.maze_height,
        cells=cells,
        start_pos=start_pos,
        chest_pos=chest_pos,
        solution_path=solution_path,
    )


def neighbors_for_cell(layout: MazeLayout, pos: GridPos) -> tuple[GridPos, ...]:
    x, y = pos
    cell = layout.cell_at(pos)
    neighbors: list[GridPos] = []
    for index, direction in enumerate(_DIRECTION_ORDER):
        if cell.walls[index]:
            continue
        dx, dy = _DIRECTION_DELTAS[direction]
        nx = x + dx
        ny = y + dy
        if 0 <= nx < layout.width and 0 <= ny < layout.height:
            neighbors.append((nx, ny))
    return tuple(neighbors)


def find_farthest_cell(layout: MazeLayout, start_pos: GridPos) -> GridPos:
    distances = _distance_map(layout, start_pos)
    return max(distances, key=lambda pos: (distances[pos], pos[1], pos[0]))


def shortest_path(layout: MazeLayout, start_pos: GridPos, end_pos: GridPos) -> tuple[GridPos, ...]:
    queue: deque[GridPos] = deque([start_pos])
    parents: dict[GridPos, GridPos | None] = {start_pos: None}

    while queue:
        current = queue.popleft()
        if current == end_pos:
            break
        for neighbor in neighbors_for_cell(layout, current):
            if neighbor in parents:
                continue
            parents[neighbor] = current
            queue.append(neighbor)

    if end_pos not in parents:
        raise ValueError(f"No path from {start_pos} to {end_pos}")

    path: list[GridPos] = []
    current: GridPos | None = end_pos
    while current is not None:
        path.append(current)
        current = parents[current]
    path.reverse()
    return tuple(path)


def place_enemies(rng: Random, layout: MazeLayout, difficulty: DifficultyConfig) -> tuple[EnemySpawn, ...]:
    if difficulty.normal_enemy_count < 1:
        raise ValueError("At least one normal enemy is required so the main path cannot be skipped.")

    distances = _distance_map(layout, layout.start_pos)
    protected_cells = {
        pos for pos, distance in distances.items() if distance <= 2 or pos in (layout.start_pos, layout.chest_pos)
    }

    solution_candidates = [
        pos for pos in layout.solution_path[1:-1] if pos not in protected_cells
    ]
    if not solution_candidates:
        raise ValueError("Maze does not contain a valid main-path enemy position.")

    all_candidates = [
        (x, y)
        for y in range(layout.height)
        for x in range(layout.width)
        if (x, y) not in protected_cells
    ]
    total_enemy_count = difficulty.normal_enemy_count + difficulty.elite_enemy_count
    if len(all_candidates) < total_enemy_count:
        raise ValueError("Not enough open cells to place enemies for this difficulty.")

    required_path_pos = rng.choice(solution_candidates)
    used_positions = {required_path_pos}

    elite_positions: list[GridPos] = []
    if difficulty.elite_enemy_count:
        elite_pool = [pos for pos in all_candidates if pos not in used_positions]
        elite_pool.sort(key=lambda pos: (_manhattan_distance(pos, layout.chest_pos), pos[1], pos[0]))
        elite_positions = elite_pool[: difficulty.elite_enemy_count]
        used_positions.update(elite_positions)

    remaining_pool = [pos for pos in all_candidates if pos not in used_positions]
    additional_normal_count = difficulty.normal_enemy_count - 1
    additional_normals = rng.sample(remaining_pool, additional_normal_count) if additional_normal_count else []

    enemies: list[EnemySpawn] = []
    normal_positions = [required_path_pos, *additional_normals]
    for index, pos in enumerate(normal_positions, start=1):
        enemies.append(
            EnemySpawn(
                enemy_id=f"enemy-{index}",
                grid_pos=pos,
                enemy_kind="ghost" if _is_dead_end(layout, pos) else "slime",
                hit_points=1,
            )
        )

    offset = len(enemies)
    for elite_index, pos in enumerate(elite_positions, start=1):
        enemies.append(
            EnemySpawn(
                enemy_id=f"enemy-{offset + elite_index}",
                grid_pos=pos,
                enemy_kind="guardian",
                hit_points=2,
            )
        )
    return tuple(enemies)


def active_enemies(enemies: tuple[EnemySpawn, ...], state: RunState) -> tuple[EnemySpawn, ...]:
    defeated = set(state.defeated_enemy_ids)
    return tuple(enemy for enemy in enemies if enemy.enemy_id not in defeated)


def attempt_move(
    layout: MazeLayout,
    state: RunState,
    direction: str,
    enemies: tuple[EnemySpawn, ...],
) -> MovementResult:
    if direction not in _DIRECTION_DELTAS:
        raise ValueError(f"Unsupported direction '{direction}'")

    x, y = state.player_pos
    cell = layout.cell_at(state.player_pos)
    direction_index = _DIRECTION_ORDER.index(direction)
    if cell.walls[direction_index]:
        return MovementResult(next_state=state, moved=False, hit_wall=True)

    dx, dy = _DIRECTION_DELTAS[direction]
    next_pos = (x + dx, y + dy)
    next_state = RunState(
        player_class_id=state.player_class_id,
        player_pos=next_pos,
        remaining_hearts=state.remaining_hearts,
        defeated_enemy_ids=state.defeated_enemy_ids,
        score=state.score,
        correct_count=state.correct_count,
        wrong_count=state.wrong_count,
        shields_remaining=state.shields_remaining,
        hints_remaining=state.hints_remaining,
        finish_reached=state.finish_reached,
    )

    encountered_enemy_id = None
    defeated = set(state.defeated_enemy_ids)
    for enemy in enemies:
        if enemy.enemy_id in defeated:
            continue
        if enemy.grid_pos == next_pos:
            encountered_enemy_id = enemy.enemy_id
            break

    return MovementResult(
        next_state=next_state,
        moved=True,
        hit_wall=False,
        encountered_enemy_id=encountered_enemy_id,
        reached_chest=next_pos == layout.chest_pos,
    )


def load_idiom_entries(source_path: Path | None = None) -> tuple[IdiomEntry, ...]:
    idiom_path = _IDIOM_SOURCE if source_path is None else source_path
    grade_label = "Unknown"
    entries: list[IdiomEntry] = []
    for raw_line in idiom_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("小学生成语大全："):
            grade_label = line.split("：", 1)[1]
            continue
        match = _IDIOM_LINE_RE.match(line)
        if not match:
            continue
        idiom = match.group(1)
        entries.append(IdiomEntry(text=idiom, grade_label=grade_label))
    return tuple(entries)


def build_arithmetic_question(rng: Random, difficulty: DifficultyConfig) -> QuestionPrompt:
    if difficulty.level_id == "easy":
        if rng.random() < 0.5:
            left = rng.randint(1, 10)
            right = rng.randint(1, 10)
            prompt_text = f"请计算：{left} + {right}"
            answer = left + right
        else:
            left = rng.randint(4, 20)
            right = rng.randint(1, left - 1)
            prompt_text = f"请计算：{left} - {right}"
            answer = left - right
    elif difficulty.level_id == "medium":
        mode = rng.choice(("add", "sub", "mul"))
        if mode == "add":
            left = rng.randint(10, 60)
            right = rng.randint(10, 40)
            prompt_text = f"请计算：{left} + {right}"
            answer = left + right
        elif mode == "sub":
            left = rng.randint(30, 99)
            right = rng.randint(10, left - 1)
            prompt_text = f"请计算：{left} - {right}"
            answer = left - right
        else:
            left = rng.randint(2, 9)
            right = rng.randint(2, 9)
            prompt_text = f"请计算：{left} x {right}"
            answer = left * right
    else:
        mode = rng.choice(("mul-add", "add-sub"))
        if mode == "mul-add":
            left = rng.randint(2, 8)
            right = rng.randint(2, 8)
            bonus = rng.randint(3, 15)
            prompt_text = f"请计算：({left} x {right}) + {bonus}"
            answer = left * right + bonus
        else:
            left = rng.randint(30, 80)
            middle = rng.randint(10, 30)
            right = rng.randint(5, 20)
            prompt_text = f"请计算：({left} + {middle}) - {right}"
            answer = left + middle - right

    choices = tuple(str(choice) for choice in _numeric_choices(rng, answer))
    return QuestionPrompt(
        question_id=f"arithmetic-{difficulty.level_id}-{answer}",
        question_type="arithmetic",
        prompt_text=prompt_text,
        choices=choices,
        correct_answer=str(answer),
        input_mode="choice",
        hint_text="方向键选择答案，回车确认。",
    )


def build_idiom_question(
    rng: Random,
    difficulty: DifficultyConfig,
    idiom_entries: tuple[IdiomEntry, ...] | None = None,
) -> QuestionPrompt:
    entries = load_idiom_entries() if idiom_entries is None else idiom_entries
    if not entries:
        raise ValueError("Idiom question generation requires at least one idiom entry.")

    entry = rng.choice(entries)
    missing_index = rng.randrange(4)
    correct_char = entry.text[missing_index]
    masked = entry.text[:missing_index] + "□" + entry.text[missing_index + 1 :]
    distractors = {correct_char}
    shuffled_entries = list(entries)
    rng.shuffle(shuffled_entries)
    for other_entry in shuffled_entries:
        if len(other_entry.text) != 4:
            continue
        distractors.add(other_entry.text[missing_index])
        if len(distractors) == 4:
            break
    fallback_chars = "山水花云月风海雷日春"
    for char in fallback_chars:
        distractors.add(char)
        if len(distractors) == 4:
            break

    wrong_choices = [char for char in distractors if char != correct_char]
    rng.shuffle(wrong_choices)
    choices = wrong_choices[:3] + [correct_char]
    rng.shuffle(choices)
    return QuestionPrompt(
        question_id=f"idiom-{entry.text}-{missing_index}",
        question_type="idiom",
        prompt_text=f"请补全成语：{masked}",
        choices=tuple(choices),
        correct_answer=correct_char,
        input_mode="choice",
        hint_text="请选择正确的缺失汉字。",
        metadata={"idiom": entry.text, "grade": entry.grade_label},
    )


def build_keyboard_question(
    rng: Random,
    difficulty: DifficultyConfig,
    keyboard_sequences: tuple[str, ...] | None = None,
) -> QuestionPrompt:
    sequences = DEFAULT_KEYBOARD_SEQUENCES if keyboard_sequences is None else keyboard_sequences
    min_len, max_len = _keyboard_length_range(difficulty)
    candidates = [sequence for sequence in sequences if min_len <= len(sequence) <= max_len]
    if not candidates:
        generated = "".join(rng.choice("abcdefghijklmnopqrstuvwxyz0123456789") for _ in range(min_len))
    else:
        generated = rng.choice(candidates)
    return QuestionPrompt(
        question_id=f"keyboard-{difficulty.level_id}-{generated}",
        question_type="keyboard",
        prompt_text=f"请准确输入：{generated}",
        choices=(),
        correct_answer=generated,
        input_mode="text",
        hint_text="完整输入后按回车提交。",
    )


def build_english_question(
    rng: Random,
    difficulty: DifficultyConfig,
    english_entries: tuple[EnglishEntry, ...] | None = None,
) -> QuestionPrompt:
    entries = DEFAULT_ENGLISH_ENTRIES if english_entries is None else english_entries
    if not entries:
        raise ValueError("English question generation requires at least one entry.")

    entry = rng.choice(entries)
    distractors = list(dict.fromkeys(entry.distractors_zh))
    rng.shuffle(distractors)
    choices = distractors[:3] + [entry.answer_zh]
    rng.shuffle(choices)
    return QuestionPrompt(
        question_id=f"english-{entry.prompt_en}",
        question_type="english",
        prompt_text=f"英文单词“{entry.prompt_en}”对应哪个中文？",
        choices=tuple(choices),
        correct_answer=entry.answer_zh,
        input_mode="choice",
        hint_text="请选择正确的中文意思。",
    )


def build_knowledge_question(
    rng: Random,
    difficulty: DifficultyConfig,
    knowledge_entries: tuple[KnowledgeEntry, ...] | None = None,
) -> QuestionPrompt:
    entries = DEFAULT_KNOWLEDGE_ENTRIES if knowledge_entries is None else knowledge_entries
    if not entries:
        raise ValueError("Knowledge question generation requires at least one entry.")

    entry = rng.choice(entries)
    choices = list(dict.fromkeys((*entry.distractors, entry.correct_answer)))
    if len(choices) < 4:
        raise ValueError("Knowledge question generation requires three unique distractors.")
    rng.shuffle(choices)
    return QuestionPrompt(
        question_id=f"knowledge-{hash(entry.prompt_text)}",
        question_type="knowledge",
        prompt_text=entry.prompt_text,
        choices=tuple(choices[:4]),
        correct_answer=entry.correct_answer,
        input_mode="choice",
        hint_text="请选择你认为正确的答案。",
    )


def build_direction_question(rng: Random, difficulty: DifficultyConfig) -> QuestionPrompt:
    rule_id = rng.choice(("alternate", "rotate_cw", "rotate_ccw", "opposite"))
    shown_length = 3 if difficulty.level_id == "easy" else 4 if difficulty.level_id == "medium" else 5

    if rule_id == "alternate":
        first = rng.choice(_ARROW_LABELS)
        second_candidates = [label for label in _ARROW_LABELS if label != first]
        second = rng.choice(second_candidates)
        shown_steps = [first if index % 2 == 0 else second for index in range(shown_length)]
        correct_answer = second if shown_length % 2 == 1 else first
        rule_text = "按“两个方向交替”规律"
    elif rule_id == "rotate_cw":
        start = rng.choice(_ARROW_LABELS)
        start_index = _ARROW_INDEX[start]
        shown_steps = [_ARROW_LABELS[(start_index + index) % 4] for index in range(shown_length)]
        correct_answer = _ARROW_LABELS[(start_index + shown_length) % 4]
        rule_text = "每一步顺时针转 90°"
    elif rule_id == "rotate_ccw":
        start = rng.choice(_ARROW_LABELS)
        start_index = _ARROW_INDEX[start]
        shown_steps = [_ARROW_LABELS[(start_index - index) % 4] for index in range(shown_length)]
        correct_answer = _ARROW_LABELS[(start_index - shown_length) % 4]
        rule_text = "每一步逆时针转 90°"
    else:
        start = rng.choice(_ARROW_LABELS)
        start_index = _ARROW_INDEX[start]
        shown_steps = [_ARROW_LABELS[(start_index + index * 2) % 4] for index in range(shown_length)]
        correct_answer = _ARROW_LABELS[(start_index + shown_length * 2) % 4]
        rule_text = "每一步转到相反方向"

    display = " ".join(_ARROW_TO_GLYPH[step] for step in shown_steps)
    choices = list(_ARROW_LABELS)
    rng.shuffle(choices)
    return QuestionPrompt(
        question_id=f"direction-{rule_id}-{'-'.join(shown_steps)}",
        question_type="direction",
        prompt_text=f"观察方向序列：{display}。{rule_text}，下一步应该选哪一个方向？",
        choices=tuple(choices),
        correct_answer=correct_answer,
        input_mode="choice",
        hint_text="先找到方向变化规律，再选择下一步。",
        metadata={"rule": rule_id, "shown": "".join(shown_steps), "length": shown_length},
    )


def build_memory_question(rng: Random, difficulty: DifficultyConfig) -> QuestionPrompt:
    sequence_length = 3 if difficulty.level_id == "easy" else 4 if difficulty.level_id == "medium" else 5
    symbols = "123456789ABCDEF"
    target = "".join(rng.choice(symbols) for _ in range(sequence_length))
    choices = {target}
    while len(choices) < 4:
        candidate = "".join(rng.choice(symbols) for _ in range(sequence_length))
        choices.add(candidate)
    choice_list = list(choices)
    rng.shuffle(choice_list)
    return QuestionPrompt(
        question_id=f"memory-{target}",
        question_type="memory",
        prompt_text=f"请记住这个序列：{target}。下面哪一项完全相同？",
        choices=tuple(choice_list),
        correct_answer=target,
        input_mode="choice",
        hint_text="仔细比较每个字符的顺序。",
    )


def build_radical_question(
    rng: Random,
    difficulty: DifficultyConfig,
    radical_entries: tuple[RadicalEntry, ...] | None = None,
) -> QuestionPrompt:
    entries = DEFAULT_RADICAL_ENTRIES if radical_entries is None else radical_entries
    if not entries:
        raise ValueError("Radical question generation requires at least one entry.")

    entry = rng.choice(entries)
    choices = list(dict.fromkeys((*entry.distractors, entry.correct_answer)))
    if len(choices) < 4:
        raise ValueError("Radical question generation requires three unique distractors.")
    rng.shuffle(choices)
    return QuestionPrompt(
        question_id=f"radical-{hash(entry.prompt_text)}",
        question_type="radical",
        prompt_text=entry.prompt_text,
        choices=tuple(choices[:4]),
        correct_answer=entry.correct_answer,
        input_mode="choice",
        hint_text="请选择正确的偏旁部首。",
    )


def choose_question(
    rng: Random,
    difficulty: DifficultyConfig,
    history: tuple[str, ...] = (),
    allowed_types: tuple[str, ...] | None = None,
    idiom_entries: tuple[IdiomEntry, ...] | None = None,
    keyboard_sequences: tuple[str, ...] | None = None,
    english_entries: tuple[EnglishEntry, ...] | None = None,
    knowledge_entries: tuple[KnowledgeEntry, ...] | None = None,
    radical_entries: tuple[RadicalEntry, ...] | None = None,
) -> QuestionPrompt:
    builders = {
        "arithmetic": lambda: build_arithmetic_question(rng, difficulty),
        "idiom": lambda: build_idiom_question(rng, difficulty, idiom_entries),
        "keyboard": lambda: build_keyboard_question(rng, difficulty, keyboard_sequences),
        "english": lambda: build_english_question(rng, difficulty, english_entries),
        "knowledge": lambda: build_knowledge_question(rng, difficulty, knowledge_entries),
        "direction": lambda: build_direction_question(rng, difficulty),
        "memory": lambda: build_memory_question(rng, difficulty),
        "radical": lambda: build_radical_question(rng, difficulty, radical_entries),
    }
    if allowed_types is None:
        available_types = list(builders)
    else:
        allowed_set = set(allowed_types)
        available_types = [question_type for question_type in builders if question_type in allowed_set]

    if not available_types:
        raise ValueError("Question selection requires at least one available question type.")

    if (
        len(history) >= 2
        and history[-1] == history[-2]
        and history[-1] in available_types
        and len(available_types) > 1
    ):
        available_types.remove(history[-1])

    weights = _question_weights_by_difficulty(difficulty)
    weighted_pairs = [(question_type, weights.get(question_type, 1.0)) for question_type in available_types]
    choices, probs = zip(*weighted_pairs)
    question_type = rng.choices(choices, weights=probs, k=1)[0]
    return builders[question_type]()


def judge_answer(question: QuestionPrompt, player_answer: str) -> bool:
    answer = player_answer.strip()
    if answer == question.correct_answer:
        return True
    if question.input_mode == "choice" and answer.isdigit():
        index = int(answer) - 1
        if 0 <= index < len(question.choices):
            answer = question.choices[index]
    return answer == question.correct_answer


def apply_battle_result(state: RunState, enemy: EnemySpawn, was_correct: bool) -> BattleResolution:
    if was_correct:
        next_enemy_hp = enemy.hit_points - 1
        next_enemy = None
        enemy_defeated = False
        defeated_enemy_ids = state.defeated_enemy_ids
        score_gain = 5
        if next_enemy_hp <= 0:
            enemy_defeated = True
            defeated_enemy_ids = (*state.defeated_enemy_ids, enemy.enemy_id)
            score_gain += 20 if enemy.enemy_kind == "guardian" else 10
        else:
            next_enemy = EnemySpawn(
                enemy_id=enemy.enemy_id,
                grid_pos=enemy.grid_pos,
                enemy_kind=enemy.enemy_kind,
                hit_points=next_enemy_hp,
            )
        next_state = RunState(
            player_class_id=state.player_class_id,
            player_pos=state.player_pos,
            remaining_hearts=state.remaining_hearts,
            defeated_enemy_ids=defeated_enemy_ids,
            score=state.score + score_gain,
            correct_count=state.correct_count + 1,
            wrong_count=state.wrong_count,
            shields_remaining=state.shields_remaining,
            hints_remaining=state.hints_remaining,
            finish_reached=state.finish_reached,
        )
        return BattleResolution(
            next_state=next_state,
            next_enemy=next_enemy,
            enemy_defeated=enemy_defeated,
            player_damaged=False,
            player_defeated=False,
        )

    shields_remaining = state.shields_remaining
    remaining_hearts = state.remaining_hearts
    player_damaged = False
    if shields_remaining > 0:
        shields_remaining -= 1
    else:
        remaining_hearts -= 1
        player_damaged = True

    next_state = RunState(
        player_class_id=state.player_class_id,
        player_pos=state.player_pos,
        remaining_hearts=remaining_hearts,
        defeated_enemy_ids=state.defeated_enemy_ids,
        score=state.score,
        correct_count=state.correct_count,
        wrong_count=state.wrong_count + 1,
        shields_remaining=shields_remaining,
        hints_remaining=state.hints_remaining,
        finish_reached=state.finish_reached,
    )
    return BattleResolution(
        next_state=next_state,
        next_enemy=enemy,
        enemy_defeated=False,
        player_damaged=player_damaged,
        player_defeated=remaining_hearts <= 0,
    )


def mark_finished(state: RunState) -> RunState:
    if state.finish_reached:
        return state

    finish_bonus = 50 + max(0, state.remaining_hearts) * 10
    return RunState(
        player_class_id=state.player_class_id,
        player_pos=state.player_pos,
        remaining_hearts=state.remaining_hearts,
        defeated_enemy_ids=state.defeated_enemy_ids,
        score=state.score + finish_bonus,
        correct_count=state.correct_count,
        wrong_count=state.wrong_count,
        shields_remaining=state.shields_remaining,
        hints_remaining=state.hints_remaining,
        finish_reached=True,
    )


def accuracy_percent(correct_count: int, wrong_count: int) -> int:
    total = correct_count + wrong_count
    if total == 0:
        return 0
    return round((correct_count / total) * 100)


def compute_star_rating(state: RunState) -> int:
    if not state.finish_reached:
        return 0
    accuracy = accuracy_percent(state.correct_count, state.wrong_count)
    if accuracy >= 85 and state.remaining_hearts >= 2:
        return 3
    if accuracy >= 70:
        return 2
    return 1


def use_chest_hint(state: RunState, layout: MazeLayout) -> tuple[RunState, str]:
    if state.hints_remaining <= 0:
        return state, "没有剩余提示次数了。"
    next_state = RunState(
        player_class_id=state.player_class_id,
        player_pos=state.player_pos,
        remaining_hearts=state.remaining_hearts,
        defeated_enemy_ids=state.defeated_enemy_ids,
        score=state.score,
        correct_count=state.correct_count,
        wrong_count=state.wrong_count,
        shields_remaining=state.shields_remaining,
        hints_remaining=state.hints_remaining - 1,
        finish_reached=state.finish_reached,
    )
    return next_state, f"宝箱方向：{direction_to_chest(state.player_pos, layout.chest_pos)}。"


def direction_to_chest(player_pos: GridPos, chest_pos: GridPos) -> str:
    x_delta = chest_pos[0] - player_pos[0]
    y_delta = chest_pos[1] - player_pos[1]
    vertical = "南边" if y_delta > 0 else "北边" if y_delta < 0 else ""
    horizontal = "东边" if x_delta > 0 else "西边" if x_delta < 0 else ""
    if vertical and horizontal:
        return f"{vertical}{horizontal}"
    if vertical:
        return vertical
    if horizontal:
        return horizontal
    return "就在当前位置"


def _distance_map(layout: MazeLayout, start_pos: GridPos) -> dict[GridPos, int]:
    distances = {start_pos: 0}
    queue: deque[GridPos] = deque([start_pos])

    while queue:
        current = queue.popleft()
        current_distance = distances[current]
        for neighbor in neighbors_for_cell(layout, current):
            if neighbor in distances:
                continue
            distances[neighbor] = current_distance + 1
            queue.append(neighbor)
    return distances


def _manhattan_distance(a: GridPos, b: GridPos) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _is_dead_end(layout: MazeLayout, pos: GridPos) -> bool:
    return len(neighbors_for_cell(layout, pos)) <= 1


def _numeric_choices(rng: Random, answer: int) -> tuple[int, ...]:
    choices = {answer}
    while len(choices) < 4:
        offset = rng.randint(-9, 9)
        candidate = max(0, answer + offset)
        choices.add(candidate)
    options = list(choices)
    rng.shuffle(options)
    return tuple(options[:4])


def _keyboard_length_range(difficulty: DifficultyConfig) -> tuple[int, int]:
    if difficulty.level_id == "easy":
        return (3, 5)
    if difficulty.level_id == "medium":
        return (6, 8)
    return (9, 12)


def _question_weights_by_difficulty(difficulty: DifficultyConfig) -> dict[str, float]:
    if difficulty.level_id == "easy":
        return {
            "arithmetic": 1.3,
            "idiom": 1.2,
            "keyboard": 0.9,
            "english": 1.1,
            "knowledge": 1.1,
            "direction": 0.9,
            "memory": 0.8,
            "radical": 1.0,
        }
    if difficulty.level_id == "medium":
        return {
            "arithmetic": 1.2,
            "idiom": 1.1,
            "keyboard": 1.0,
            "english": 1.0,
            "knowledge": 1.0,
            "direction": 1.1,
            "memory": 1.1,
            "radical": 1.0,
        }
    return {
        "arithmetic": 1.0,
        "idiom": 0.9,
        "keyboard": 1.4,
        "english": 0.9,
        "knowledge": 0.9,
        "direction": 1.3,
        "memory": 1.4,
        "radical": 1.0,
    }