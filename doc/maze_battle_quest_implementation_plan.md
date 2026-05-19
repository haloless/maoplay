# Maze Battle Quest Implementation Plan

## Goal

本文件用于把《迷宫勇者寻宝》拆成可执行的开发清单，帮助下一步按最小风险顺序推进实现。

目标不是一次做完整游戏，而是先交付一个稳定的 MVP：

- 随机矩形迷宫可生成且可通关
- 角色可移动，能遇敌，能答题战斗
- 答对敌人消失，答错玩家掉血
- 抵达宝箱通关，生命归零失败
- 战斗答题无时间限制

## MVP Scope Freeze

首个可玩版本建议明确锁定以下范围，避免范围蔓延：

- 保留矩形格迷宫，不做非矩形迷宫
- 敌人使用静态站位，不做巡逻
- 先做 3 个职业外观，职业被动只保留最容易验证的轻效果
- 战斗先支持 2 类输入形式：选择题、短输入题
- 首批只接 5 类题型：成语、算术、英语、键盘输入、知识题
- 不做全局倒计时，也不做战斗答题倒计时
- 迷雾系统作为第二阶段，不进入首个可玩版本

## Recommended Package Layout

新增包：`maogame/games/maze_battle_quest/`

- `__init__.py`
  - 注册 `GAME`
  - 在 `scene_factory` 中懒加载 `MazeBattleQuestScene`
- `logic.py`
  - 数据结构、迷宫生成、敌人布置、题目抽取、判题、状态推进
- `scene.py`
  - 角色选择、迷宫移动、战斗界面、结算界面、像素动画
- `data/idioms.json` 或 `data/idioms.py`
  - 从成语文档预处理后的结构化数据
- `data/english_words.json`
  - 英语题库
- `data/knowledge_quiz.json`
  - 离线知识题库
- `data/keyboard_sequences.txt`
  - 键盘输入序列

建议新增测试：`tests/test_maze_battle_quest_logic.py`

## Engineering Strategy

优先做“逻辑先行，场景后接”的切法。

原因：

- 迷宫、题目、判题和状态推进都可以先在 `unittest` 中稳定下来。
- pygame 场景复杂度更高，放在逻辑已稳定之后接入，返工更少。
- 当前仓库已有类似模式，`logic.py` 先可测、`scene.py` 再接 UI，是最稳妥路径。

## Implementation Slices

### Slice 1: Package Skeleton And Registry

目标：先让游戏出现在启动器中，但场景可以是最小占位。

任务：

1. 新建 `maogame/games/maze_battle_quest/__init__.py`
2. 新建最小 `scene.py`，先显示标题和“开发中”提示
3. 在游戏注册列表中加入 `maze_battle_quest`
4. 新增或更新注册测试，确保游戏可被发现

完成标志：

- 启动器能显示“迷宫勇者寻宝”
- 进入游戏不会崩溃

### Slice 2: Core Maze Logic

目标：把迷宫生成、终点选择和敌人布置做成纯逻辑可测模块。

建议数据结构：

- `DifficultyConfig`
- `MazeCell`
- `MazeLayout`
- `EnemySpawn`
- `RunState`

建议实现顺序：

1. `build_maze(rng, difficulty)`
2. `neighbors_for_cell(layout, pos)`
3. `shortest_path(layout, start, end)`
4. `find_farthest_cell(layout, start_pos)`
5. `place_enemies(rng, layout, difficulty)`

关键规则：

- 迷宫必须连通
- 宝箱放在最远格
- 敌人不在起点、宝箱和起点保护区
- 至少一个敌人在主路径上

完成标志：

- 纯单测可以证明迷宫可通关且敌人分布合法

### Slice 3: Question System Foundation

目标：建立统一题目接口，不急着一次接所有题型。

建议核心结构：

- `QuestionType`
- `QuestionPrompt`
- `QuestionPool`

建议字段：

- `question_id`
- `question_type`
- `prompt_text`
- `choices`
- `correct_answer`
- `input_mode`
- `hint_text`
- `metadata`

建议先实现的题型顺序：

1. 算术题
2. 成语选择题
3. 键盘输入题
4. 英语题
5. 知识题

原因：

- 算术题最容易随机生成并验证
- 成语题能尽早接入现有文档资产
- 键盘输入题能尽早验证输入框交互

关键函数：

- `build_arithmetic_question(rng, difficulty)`
- `build_idiom_question(rng, idiom_entries, difficulty)`
- `build_keyboard_question(rng, sequences, difficulty)`
- `build_english_question(rng, entries, difficulty)`
- `build_knowledge_question(rng, entries, difficulty)`
- `choose_question(rng, pools, difficulty, history)`
- `judge_answer(question, player_answer)`

完成标志：

- 题目系统在纯逻辑测试中可以稳定生成、判分和避免单一题型连刷

### Slice 4: Battle State Machine

目标：先做“遭遇敌人 -> 答题 -> 更新状态”的纯逻辑闭环。

建议增加：

- `BattleState`
- `ActiveEnemy`
- `apply_battle_result(state, enemy, was_correct)`
- `consume_mage_shield(state)` 或等价接口

必须先定清楚的规则：

- 普通敌人 1 血，精英敌人 2 血
- 答对后敌人减血，归零则移除
- 答错后玩家掉血
- 小魔法师每局一次免伤
- 无答题时间限制

完成标志：

- 战斗逻辑可以在不依赖 pygame 的情况下完整走通

### Slice 5: Basic Maze Scene

目标：玩家能在地图中走动并触发战斗。

场景最小需求：

- 角色选择页
- 难度选择页
- 迷宫探索页
- 结算页

优先实现：

1. tile 迷宫绘制
2. 玩家方向键移动
3. 撞墙反馈
4. 宝箱绘制
5. 敌人绘制与遭遇检测

暂缓项：

- 精细像素素材
- 迷雾
- 小地图
- 高级粒子特效

完成标志：

- 玩家可以从入口走到敌人或宝箱

### Slice 6: Battle Overlay UI

目标：把题目系统接到战斗叠层界面。

必须支持：

- 选择题按钮高亮与确认
- 输入题文本输入与退格
- 正确 / 错误反馈
- 敌人渐隐消失动画
- 返回迷宫场景

实现建议：

- 先做统一的战斗框架，再按 `input_mode` 切换绘制逻辑
- 先不做过多过场，保持切换清晰直接

完成标志：

- 从迷宫进入战斗后，能完成一整次答题并正确回写迷宫状态

### Slice 7: Content Integration

目标：把实际题库内容接入，而不只是 mock 数据。

任务：

1. 从 `doc/小学成语.md` 预处理出首批可用成语题
2. 整理英语基础词表
3. 整理知识题库 JSON
4. 整理键盘输入序列
5. 配置不同难度的题型权重

完成标志：

- 综合模式下可以稳定抽到不同学科题目

### Slice 8: Polish And Balance

目标：把 MVP 从“能跑”调到“能玩”。

任务：

1. 调整迷宫尺寸和敌人密度
2. 调整题型权重，避免输入题过多
3. 加入职业轻被动
4. 补齐结算页统计
5. 替换临时美术资源

## File-Level Task Checklist

### `maogame/games/maze_battle_quest/__init__.py`

- 定义 `GAME`
- 提供 lazy `scene_factory`
- 写明标题、摘要和年龄段

### `maogame/games/maze_battle_quest/logic.py`

- 定义难度配置
- 定义迷宫与题目 dataclass
- 实现迷宫生成
- 实现最远点搜索
- 实现敌人布置
- 实现题型生成与判题
- 实现战斗结果推进
- 实现评分与星级计算

### `maogame/games/maze_battle_quest/scene.py`

- 角色选择场景状态
- 难度选择状态
- 迷宫渲染
- 玩家移动与碰撞
- 战斗叠层 UI
- 动画更新
- 结算页

### `tests/test_maze_battle_quest_logic.py`

- 迷宫连通性测试
- 宝箱位置测试
- 敌人生成约束测试
- 题目生成测试
- 判题测试
- 战斗状态推进测试
- 职业轻被动测试
- 星级计算测试

## Suggested Development Order

建议按下面顺序提交，而不是一口气全部写完：

1. 纯逻辑迷宫与敌人测试
2. 题目系统与判题测试
3. 包注册与最小场景接入
4. 迷宫移动场景
5. 战斗叠层与答题交互
6. 实际题库接入
7. 视觉与平衡优化

这样做的好处是每一步都能验证，而且出问题时定位范围很小。

## Suggested First Coding Milestone

如果现在立刻开始开发，我建议第一步只做以下内容：

1. 新建游戏包和注册项
2. 在 `logic.py` 内完成难度配置与矩形迷宫生成
3. 新增 `tests/test_maze_battle_quest_logic.py`，先覆盖迷宫可通关、最远点、敌人合法生成

原因：

- 这是整个项目最核心的“地基”
- 纯逻辑最容易验证
- 一旦这部分稳定，后续 scene.py 只是在消费稳定数据

## Definition Of Done For MVP

MVP 完成时，应满足以下标准：

- 游戏能从启动器进入
- 玩家能选择角色并进入随机矩形迷宫
- 玩家可使用方向键稳定移动
- 敌人遭遇会打开战斗问答界面
- 战斗无时间限制
- 至少 5 类题型可在综合模式下出现
- 答对敌人会渐隐消失，答错玩家会掉血
- 玩家能通关并看到结算页
- 相关逻辑具备稳定的 `unittest` 覆盖

## Open Decisions

- 是否首版就启用全部职业被动，还是只上线小勇士生命加成
- 成语题是否先只做四字成语单字填空
- 英语题首版是否限制在单词级，不进入句子级
- 知识题库首版是否按年龄分层，还是统一难度后再细分