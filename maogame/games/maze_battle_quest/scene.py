from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
import string

import pygame

from maogame.core.input import digit_choice, is_confirm_key, move_selection
from maogame.core.runtime import Runtime
from maogame.core.scene import Scene, SceneTransition

from .logic import (
    EnemySpawn,
    IdiomEntry,
    QuestionPrompt,
    accuracy_percent,
    all_difficulties,
    all_player_classes,
    apply_battle_result,
    attempt_move,
    build_maze,
    choose_question,
    compute_star_rating,
    initial_run_state,
    judge_answer,
    load_idiom_entries,
    mark_finished,
    place_enemies,
    use_chest_hint,
)


VALID_TEXT_CHARS = set(string.ascii_letters + string.digits + string.punctuation + " ")
_FADE_DURATION = 0.45
_ASSET_DIR = Path(__file__).with_name("assets")


@dataclass
class FadeEffect:
    grid_pos: tuple[int, int]
    enemy_kind: str
    ttl: float = _FADE_DURATION


@dataclass
class GridSparkle:
    grid_pos: tuple[int, int]
    ttl: float
    color: tuple[int, int, int]


class MazeBattleQuestScene(Scene):
    def __init__(self) -> None:
        self.phase = "role-select"
        self.player_class_index = 0
        self.difficulty_index = 0
        self.layout = None
        self.run_state = None
        self.enemies_by_id: dict[str, EnemySpawn] = {}
        self.current_enemy_id: str | None = None
        self.current_question: QuestionPrompt | None = None
        self.question_history: list[str] = []
        self.battle_choice_index = 0
        self.battle_text = ""
        self.feedback_text = "请选择你的角色。"
        self.feedback_kind = "info"
        self.bump_timer = 0.0
        self.animation_time = 0.0
        self.player_hit_timer = 0.0
        self.enemy_hit_timer = 0.0
        self.fade_effects: list[FadeEffect] = []
        self.grid_sparkles: list[GridSparkle] = []
        self.result_menu_index = 0
        self._scaled_sprite_cache: dict[tuple[str, int], pygame.Surface] = {}
        self.idiom_entries: tuple[IdiomEntry, ...] = (
            IdiomEntry(text="欢声雷动", grade_label="一年级"),
            IdiomEntry(text="春暖花开", grade_label="一年级"),
            IdiomEntry(text="勇往直前", grade_label="一年级"),
            IdiomEntry(text="温故知新", grade_label="一年级"),
        )

    def on_enter(self, runtime: Runtime) -> None:
        try:
            loaded_entries = load_idiom_entries()
        except FileNotFoundError:
            loaded_entries = ()
        if loaded_entries:
            self.idiom_entries = loaded_entries

    def handle_event(
        self, event: pygame.event.Event, runtime: Runtime
    ) -> SceneTransition | None:
        if event.type != pygame.KEYDOWN:
            return None

        if self.phase == "role-select":
            return self._handle_role_select(event, runtime)
        if self.phase == "difficulty-select":
            return self._handle_difficulty_select(event, runtime)
        if self.phase == "maze":
            return self._handle_maze(event, runtime)
        if self.phase == "battle":
            return self._handle_battle(event, runtime)
        return self._handle_result(event, runtime)

    def update(self, dt: float, runtime: Runtime) -> SceneTransition | None:
        self.animation_time += dt
        self.bump_timer = max(0.0, self.bump_timer - dt)
        self.player_hit_timer = max(0.0, self.player_hit_timer - dt)
        self.enemy_hit_timer = max(0.0, self.enemy_hit_timer - dt)
        for effect in self.fade_effects:
            effect.ttl -= dt
        self.fade_effects = [effect for effect in self.fade_effects if effect.ttl > 0]
        for sparkle in self.grid_sparkles:
            sparkle.ttl -= dt
        self.grid_sparkles = [sparkle for sparkle in self.grid_sparkles if sparkle.ttl > 0]
        return None

    def render(self, surface: pygame.Surface, runtime: Runtime) -> None:
        palette = runtime.config.palette
        self._draw_scene_background(surface, runtime)

        if self.phase == "role-select":
            self._render_role_select(surface, runtime)
            return
        if self.phase == "difficulty-select":
            self._render_difficulty_select(surface, runtime)
            return

        self._render_maze(surface, runtime)
        if self.phase == "battle":
            self._render_battle_overlay(surface, runtime)
        elif self.phase == "result":
            self._render_result_overlay(surface, runtime)

    def _handle_role_select(
        self, event: pygame.event.Event, runtime: Runtime
    ) -> SceneTransition | None:
        if event.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
            return SceneTransition(next_scene=runtime.launcher_scene())
        if event.key in (pygame.K_LEFT, pygame.K_UP):
            self.player_class_index = move_selection(self.player_class_index, -1, len(all_player_classes()))
            return None
        if event.key in (pygame.K_RIGHT, pygame.K_DOWN):
            self.player_class_index = move_selection(self.player_class_index, 1, len(all_player_classes()))
            return None
        if is_confirm_key(event):
            self.phase = "difficulty-select"
            self.feedback_text = "请选择迷宫难度。"
        return None

    def _handle_difficulty_select(
        self, event: pygame.event.Event, runtime: Runtime
    ) -> SceneTransition | None:
        if event.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
            self.phase = "role-select"
            self.feedback_text = "请选择你的角色。"
            return None
        if event.key in (pygame.K_LEFT, pygame.K_UP):
            self.difficulty_index = move_selection(self.difficulty_index, -1, len(all_difficulties()))
            return None
        if event.key in (pygame.K_RIGHT, pygame.K_DOWN):
            self.difficulty_index = move_selection(self.difficulty_index, 1, len(all_difficulties()))
            return None
        if is_confirm_key(event):
            self._start_run(runtime)
        return None

    def _handle_maze(
        self, event: pygame.event.Event, runtime: Runtime
    ) -> SceneTransition | None:
        if event.key == pygame.K_ESCAPE:
            return SceneTransition(next_scene=runtime.launcher_scene())

        if self.layout is None or self.run_state is None:
            return None

        if event.key == pygame.K_h and self.run_state.hints_remaining > 0:
            self.run_state, self.feedback_text = use_chest_hint(self.run_state, self.layout)
            self.feedback_kind = "info"
            return None

        direction = {
            pygame.K_UP: "N",
            pygame.K_RIGHT: "E",
            pygame.K_DOWN: "S",
            pygame.K_LEFT: "W",
        }.get(event.key)
        if direction is None:
            return None

        movement = attempt_move(self.layout, self.run_state, direction, tuple(self.enemies_by_id.values()))
        self.run_state = movement.next_state
        if movement.hit_wall:
            self.bump_timer = 0.18
            self.feedback_text = "前面是墙，走不过去。"
            self.feedback_kind = "error"
            return None

        if movement.encountered_enemy_id is not None:
            self._open_battle(runtime, movement.encountered_enemy_id)
            return None

        if movement.reached_chest:
            self.run_state = mark_finished(self.run_state)
            self.phase = "result"
            self.feedback_text = "你找到宝箱了。"
            self.feedback_kind = "success"
            return None

        self.feedback_text = "继续探索迷宫吧。"
        self.feedback_kind = "info"
        return None

    def _handle_battle(
        self, event: pygame.event.Event, runtime: Runtime
    ) -> SceneTransition | None:
        if event.key == pygame.K_ESCAPE:
            return SceneTransition(next_scene=runtime.launcher_scene())
        if self.current_question is None:
            return None

        if self.current_question.input_mode == "choice":
            direct_choice = digit_choice(event, len(self.current_question.choices))
            if direct_choice is not None:
                self.battle_choice_index = direct_choice
                self._submit_current_answer(runtime)
                return None
            if event.key in (pygame.K_LEFT, pygame.K_UP):
                self.battle_choice_index = move_selection(
                    self.battle_choice_index, -1, len(self.current_question.choices)
                )
                return None
            if event.key in (pygame.K_RIGHT, pygame.K_DOWN):
                self.battle_choice_index = move_selection(
                    self.battle_choice_index, 1, len(self.current_question.choices)
                )
                return None
            if is_confirm_key(event):
                self._submit_current_answer(runtime)
            return None

        if event.key == pygame.K_BACKSPACE:
            self.battle_text = self.battle_text[:-1]
            return None
        if is_confirm_key(event):
            if self.battle_text:
                self._submit_current_answer(runtime)
            return None
        typed = event.unicode if isinstance(event.unicode, str) else ""
        if len(typed) == 1 and typed in VALID_TEXT_CHARS:
            self.battle_text += typed
        return None

    def _handle_result(
        self, event: pygame.event.Event, runtime: Runtime
    ) -> SceneTransition | None:
        if event.key == pygame.K_ESCAPE:
            return SceneTransition(next_scene=runtime.launcher_scene())
        if event.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN):
            self.result_menu_index = 1 - self.result_menu_index
            return None
        if is_confirm_key(event):
            if self.result_menu_index == 0:
                self._start_run(runtime)
                return None
            return SceneTransition(next_scene=runtime.launcher_scene())
        return None

    def _start_run(self, runtime: Runtime) -> None:
        difficulty = self._difficulty
        player_class = self._player_class
        self.layout = build_maze(runtime.rng, difficulty)
        self.run_state = initial_run_state(self.layout, difficulty, player_class)
        self.enemies_by_id = {
            enemy.enemy_id: enemy for enemy in place_enemies(runtime.rng, self.layout, difficulty)
        }
        self.current_enemy_id = None
        self.current_question = None
        self.question_history.clear()
        self.battle_choice_index = 0
        self.battle_text = ""
        self.fade_effects.clear()
        self.grid_sparkles.clear()
        self.player_hit_timer = 0.0
        self.enemy_hit_timer = 0.0
        self.result_menu_index = 0
        self.phase = "maze"
        self.feedback_text = "方向键移动探索。战斗答题不限时。"
        self.feedback_kind = "info"

    def _open_battle(self, runtime: Runtime, enemy_id: str) -> None:
        self.current_enemy_id = enemy_id
        self._prepare_next_question(runtime)
        self.battle_choice_index = 0
        self.battle_text = ""
        self.phase = "battle"
        enemy = self.enemies_by_id[enemy_id]
        self.feedback_text = f"遭遇{self._enemy_label(enemy.enemy_kind)}，准备答题战斗。"
        self.feedback_kind = "info"

    def _prepare_next_question(self, runtime: Runtime) -> None:
        self.current_question = choose_question(
            runtime.rng,
            self._difficulty,
            tuple(self.question_history),
            idiom_entries=self.idiom_entries,
        )
        self.question_history.append(self.current_question.question_type)
        if len(self.question_history) > 6:
            self.question_history = self.question_history[-6:]

    def _submit_current_answer(self, runtime: Runtime) -> None:
        if self.run_state is None or self.current_question is None or self.current_enemy_id is None:
            return
        enemy = self.enemies_by_id[self.current_enemy_id]
        if self.current_question.input_mode == "choice":
            player_answer = self.current_question.choices[self.battle_choice_index]
        else:
            player_answer = self.battle_text
        was_correct = judge_answer(self.current_question, player_answer)
        resolution = apply_battle_result(self.run_state, enemy, was_correct)
        self.run_state = resolution.next_state

        if resolution.next_enemy is None:
            self.fade_effects.append(FadeEffect(grid_pos=enemy.grid_pos, enemy_kind=enemy.enemy_kind))
            self._spawn_grid_sparkles(enemy.grid_pos, (255, 221, 122))
            self.enemies_by_id.pop(enemy.enemy_id, None)
        else:
            self.enemies_by_id[enemy.enemy_id] = resolution.next_enemy
            if was_correct:
                self.enemy_hit_timer = 0.24

        if resolution.player_defeated:
            self.phase = "result"
            self.feedback_text = "体力耗尽，本轮结束。"
            self.feedback_kind = "error"
            self.current_enemy_id = None
            self.current_question = None
            return

        if resolution.enemy_defeated:
            self.phase = "maze"
            self.feedback_text = "敌人被击败了，前路畅通。"
            self.feedback_kind = "success"
            self.current_enemy_id = None
            self.current_question = None
            return

        self.current_question = None
        self.battle_choice_index = 0
        self.battle_text = ""
        if was_correct:
            self.feedback_text = "回答正确，敌人还剩一点体力。"
            self.feedback_kind = "success"
        elif resolution.player_damaged:
            self.feedback_text = "回答错误，失去 1 颗心。"
            self.feedback_kind = "error"
            self.player_hit_timer = 0.24
        else:
            self.feedback_text = "魔法护盾生效，这次没有掉血。"
            self.feedback_kind = "info"
            self.player_hit_timer = 0.16
        self._prepare_next_question(runtime)

    @property
    def _player_class(self):
        return all_player_classes()[self.player_class_index]

    @property
    def _difficulty(self):
        return all_difficulties()[self.difficulty_index]

    def _render_role_select(self, surface: pygame.Surface, runtime: Runtime) -> None:
        width = runtime.config.window_width
        palette = runtime.config.palette
        title_font = runtime.assets.font(46, bold=True)
        body_font = runtime.assets.font(24)
        card_title_font = runtime.assets.font(28, bold=True)
        card_text_font = runtime.assets.font(20)

        title = title_font.render("迷宫勇者寻宝", True, palette.text)
        surface.blit(title, title.get_rect(center=(width // 2, 74)))
        subtitle = body_font.render("先选择一位角色进入迷宫。", True, palette.text)
        surface.blit(subtitle, subtitle.get_rect(center=(width // 2, 116)))

        for index, player_class in enumerate(all_player_classes()):
            rect = pygame.Rect(90 + index * 260, 190, 220, 250)
            fill = palette.card_selected if index == self.player_class_index else palette.card
            pygame.draw.rect(surface, fill, rect, border_radius=24)
            pygame.draw.rect(surface, palette.card_border, rect, width=2, border_radius=24)
            glow_rect = pygame.Rect(rect.left + 52, rect.top + 18, 116, 116)
            pygame.draw.ellipse(surface, palette.accent_soft, glow_rect)
            icon_rect = pygame.Rect(rect.left + 70, rect.top + 28, 80, 80)
            self._draw_sprite(surface, runtime, self._player_sprite_name(player_class.class_id), icon_rect)
            label = card_title_font.render(player_class.title, True, palette.text)
            surface.blit(label, label.get_rect(center=(rect.centerx, rect.top + 138)))
            summary = card_text_font.render(player_class.summary, True, palette.text)
            surface.blit(summary, summary.get_rect(center=(rect.centerx, rect.top + 186)))

        footer = body_font.render("方向键选择，回车继续，Esc 返回。", True, palette.text)
        surface.blit(footer, footer.get_rect(center=(width // 2, 520)))

    def _render_difficulty_select(self, surface: pygame.Surface, runtime: Runtime) -> None:
        width = runtime.config.window_width
        palette = runtime.config.palette
        title_font = runtime.assets.font(42, bold=True)
        body_font = runtime.assets.font(24)
        small_font = runtime.assets.font(20)

        title = title_font.render("选择难度", True, palette.text)
        surface.blit(title, title.get_rect(center=(width // 2, 82)))
        hero_line = body_font.render(f"当前角色：{self._player_class.title}", True, palette.accent)
        surface.blit(hero_line, hero_line.get_rect(center=(width // 2, 126)))

        for index, difficulty in enumerate(all_difficulties()):
            rect = pygame.Rect(120 + index * 240, 210, 200, 220)
            fill = palette.card_selected if index == self.difficulty_index else palette.card
            pygame.draw.rect(surface, fill, rect, border_radius=24)
            pygame.draw.rect(surface, palette.card_border, rect, width=2, border_radius=24)
            title_surf = body_font.render(difficulty.title, True, palette.text)
            surface.blit(title_surf, title_surf.get_rect(center=(rect.centerx, rect.top + 36)))
            lines = (
                f"迷宫：{difficulty.maze_width}x{difficulty.maze_height}",
                f"敌人：{difficulty.normal_enemy_count + difficulty.elite_enemy_count}",
                f"生命：{difficulty.hearts + self._player_class.bonus_hearts}",
                "战斗：不限时",
            )
            for line_index, line in enumerate(lines):
                text = small_font.render(line, True, palette.text)
                surface.blit(text, text.get_rect(center=(rect.centerx, rect.top + 86 + line_index * 30)))

        footer = small_font.render("回车开始挑战，Esc 返回上一步。", True, palette.text)
        surface.blit(footer, footer.get_rect(center=(width // 2, 510)))

    def _render_maze(self, surface: pygame.Surface, runtime: Runtime) -> None:
        if self.layout is None or self.run_state is None:
            return
        palette = runtime.config.palette
        width = runtime.config.window_width
        height = runtime.config.window_height
        hud_font = runtime.assets.font(22)
        title_font = runtime.assets.font(28, bold=True)

        cell_size = int(min((width - 140) / self.layout.width, (height - 220) / self.layout.height))
        maze_width = cell_size * self.layout.width
        maze_height = cell_size * self.layout.height
        origin_x = (width - maze_width) // 2
        origin_y = 120

        panel_rect = pygame.Rect(origin_x - 16, origin_y - 16, maze_width + 32, maze_height + 32)
        pygame.draw.rect(surface, palette.card, panel_rect, border_radius=24)
        pygame.draw.rect(surface, palette.card_border, panel_rect, width=2, border_radius=24)

        title = title_font.render("迷宫勇者寻宝", True, palette.text)
        surface.blit(title, (40, 26))
        hero_line = hud_font.render(f"角色：{self._player_class.title}", True, palette.text)
        hearts_line = hud_font.render(f"生命：{self.run_state.remaining_hearts}", True, palette.text)
        score_line = hud_font.render(f"分数：{self.run_state.score}", True, palette.text)
        hint_line = hud_font.render(f"提示：{self.run_state.hints_remaining}", True, palette.text)
        surface.blit(hero_line, (40, 64))
        surface.blit(hearts_line, (300, 64))
        surface.blit(score_line, (470, 64))
        surface.blit(hint_line, (640, 64))

        for y, row in enumerate(self.layout.cells):
            for x, cell in enumerate(row):
                cell_rect = pygame.Rect(origin_x + x * cell_size, origin_y + y * cell_size, cell_size, cell_size)
                floor_sprite = "tile_floor_a" if (x + y) % 2 == 0 else "tile_floor_b"
                self._draw_asset_rect(surface, runtime, floor_sprite, cell_rect)
                if (x, y) == self.layout.chest_pos:
                    chest_rect = cell_rect.inflate(-cell_size // 6, -cell_size // 6)
                    self._draw_shadow(surface, chest_rect, alpha=70)
                    self._draw_sprite(surface, runtime, "chest", chest_rect)
                for enemy in self.enemies_by_id.values():
                    if enemy.grid_pos == (x, y):
                        self._draw_enemy(surface, runtime, cell_rect, enemy.enemy_kind, 255)
                for index, direction in enumerate(("N", "E", "S", "W")):
                    if not cell.walls[index]:
                        continue
                    wall_thickness = max(6, cell_size // 6)
                    if direction == "N":
                        wall_rect = pygame.Rect(cell_rect.left, cell_rect.top - wall_thickness // 2, cell_rect.width, wall_thickness)
                        self._draw_asset_rect(surface, runtime, "wall_tile", wall_rect)
                    elif direction == "E":
                        wall_rect = pygame.Rect(cell_rect.right - wall_thickness // 2, cell_rect.top, wall_thickness, cell_rect.height)
                        self._draw_asset_rect(surface, runtime, "wall_tile", wall_rect)
                    elif direction == "S":
                        wall_rect = pygame.Rect(cell_rect.left, cell_rect.bottom - wall_thickness // 2, cell_rect.width, wall_thickness)
                        self._draw_asset_rect(surface, runtime, "wall_tile", wall_rect)
                    else:
                        wall_rect = pygame.Rect(cell_rect.left - wall_thickness // 2, cell_rect.top, wall_thickness, cell_rect.height)
                        self._draw_asset_rect(surface, runtime, "wall_tile", wall_rect)

        for effect in self.fade_effects:
            cell_rect = pygame.Rect(
                origin_x + effect.grid_pos[0] * cell_size,
                origin_y + effect.grid_pos[1] * cell_size,
                cell_size,
                cell_size,
            )
            alpha = int(255 * (effect.ttl / _FADE_DURATION))
            self._draw_enemy(surface, runtime, cell_rect, effect.enemy_kind, alpha)

        for sparkle in self.grid_sparkles:
            self._draw_grid_sparkle(surface, sparkle, origin_x, origin_y, cell_size)

        player_rect = pygame.Rect(
            origin_x + self.run_state.player_pos[0] * cell_size,
            origin_y + self.run_state.player_pos[1] * cell_size,
            cell_size,
            cell_size,
        )
        self._draw_player(surface, runtime, player_rect, highlight=self.bump_timer > 0)

        footer = hud_font.render(self.feedback_text, True, self._feedback_color(palette))
        surface.blit(footer, footer.get_rect(center=(width // 2, height - 42)))
        controls = runtime.assets.font(18).render(
            "方向键移动，H 获取提示，Esc 返回游戏列表。",
            True,
            palette.text,
        )
        surface.blit(controls, controls.get_rect(center=(width // 2, height - 16)))

    def _render_battle_overlay(self, surface: pygame.Surface, runtime: Runtime) -> None:
        if self.current_question is None or self.current_enemy_id is None:
            return
        palette = runtime.config.palette
        overlay = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        overlay.fill((24, 33, 48, 172))
        surface.blit(overlay, (0, 0))

        card_rect = pygame.Rect(130, 80, 700, 470)
        pygame.draw.rect(surface, palette.card, card_rect, border_radius=28)
        pygame.draw.rect(surface, palette.card_border, card_rect, width=2, border_radius=28)

        enemy = self.enemies_by_id[self.current_enemy_id]
        title_font = runtime.assets.font(34, bold=True)
        body_font = runtime.assets.font(24)
        small_font = runtime.assets.font(20)
        title = title_font.render(f"战斗：{self._enemy_label(enemy.enemy_kind)}", True, palette.text)
        surface.blit(title, (card_rect.left + 28, card_rect.top + 24))
        hp_line = body_font.render(f"敌人体力：{enemy.hit_points}", True, palette.text)
        surface.blit(hp_line, (card_rect.left + 28, card_rect.top + 68))
        timer_line = small_font.render("本题不限时，想清楚再作答。", True, palette.accent)
        surface.blit(timer_line, (card_rect.left + 28, card_rect.top + 102))

        glow_rect = pygame.Rect(card_rect.left + 500, card_rect.top + 26, 156, 156)
        pygame.draw.ellipse(surface, palette.accent_soft, glow_rect)
        enemy_rect = pygame.Rect(card_rect.left + 520, card_rect.top + 36, 120, 120)
        self._draw_enemy(surface, runtime, enemy_rect, enemy.enemy_kind, 255)
        if self.enemy_hit_timer > 0:
            self._draw_battle_flash(surface, enemy_rect, (255, 239, 180, 110))

        self._draw_wrapped_text(
            surface,
            self.current_question.prompt_text,
            runtime.assets.font(28, bold=True),
            palette.text,
            pygame.Rect(card_rect.left + 28, card_rect.top + 160, card_rect.width - 56, 80),
        )
        hint = small_font.render(self.current_question.hint_text, True, palette.text)
        surface.blit(hint, (card_rect.left + 28, card_rect.top + 250))

        if self.current_question.input_mode == "choice":
            for index, choice in enumerate(self.current_question.choices):
                rect = pygame.Rect(card_rect.left + 44, card_rect.top + 292 + index * 52, card_rect.width - 88, 42)
                fill = palette.card_selected if index == self.battle_choice_index else palette.accent_soft
                pygame.draw.rect(surface, fill, rect, border_radius=14)
                pygame.draw.rect(surface, palette.card_border, rect, width=2, border_radius=14)
                label = body_font.render(f"{index + 1}. {choice}", True, palette.text)
                surface.blit(label, (rect.left + 16, rect.top + 8))
        else:
            input_rect = pygame.Rect(card_rect.left + 44, card_rect.top + 316, card_rect.width - 88, 60)
            pygame.draw.rect(surface, palette.accent_soft, input_rect, border_radius=16)
            pygame.draw.rect(surface, palette.card_border, input_rect, width=2, border_radius=16)
            typed = body_font.render(self.battle_text or "请在这里输入...", True, palette.text)
            surface.blit(typed, (input_rect.left + 16, input_rect.top + 16))
            helper = small_font.render("Backspace 删除，回车提交。", True, palette.text)
            surface.blit(helper, (input_rect.left, input_rect.bottom + 18))

    def _render_result_overlay(self, surface: pygame.Surface, runtime: Runtime) -> None:
        if self.run_state is None:
            return
        palette = runtime.config.palette
        overlay = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        overlay.fill((24, 33, 48, 165))
        surface.blit(overlay, (0, 0))

        card_rect = pygame.Rect(190, 120, 580, 380)
        pygame.draw.rect(surface, palette.card, card_rect, border_radius=28)
        pygame.draw.rect(surface, palette.card_border, card_rect, width=2, border_radius=28)
        title_font = runtime.assets.font(38, bold=True)
        body_font = runtime.assets.font(24)

        success = self.run_state.finish_reached
        title = title_font.render("成功找到宝箱" if success else "冒险结束", True, palette.text)
        surface.blit(title, title.get_rect(center=(card_rect.centerx, card_rect.top + 52)))

        chest_rect = pygame.Rect(card_rect.centerx - 56, card_rect.top + 76, 112, 112)
        self._draw_shadow(surface, chest_rect, alpha=90)
        self._draw_sprite(surface, runtime, "chest_open" if success else "chest", chest_rect)
        if success:
            self._draw_result_sparkles(surface, chest_rect)

        accuracy = accuracy_percent(self.run_state.correct_count, self.run_state.wrong_count)
        stars = compute_star_rating(self.run_state)
        lines = (
            f"分数：{self.run_state.score}",
            f"答对题数：{self.run_state.correct_count}",
            f"答错题数：{self.run_state.wrong_count}",
            f"正确率：{accuracy}%",
            f"星级：{'★' * stars if stars else '0'}",
        )
        for index, line in enumerate(lines):
            text = body_font.render(line, True, palette.text)
            surface.blit(text, text.get_rect(center=(card_rect.centerx, card_rect.top + 120 + index * 38)))

        buttons = ("再玩一局", "返回列表")
        for index, label in enumerate(buttons):
            rect = pygame.Rect(card_rect.left + 80 + index * 250, card_rect.bottom - 84, 170, 46)
            fill = palette.card_selected if index == self.result_menu_index else palette.accent_soft
            pygame.draw.rect(surface, fill, rect, border_radius=16)
            pygame.draw.rect(surface, palette.card_border, rect, width=2, border_radius=16)
            text = body_font.render(label, True, palette.text)
            surface.blit(text, text.get_rect(center=rect.center))

    def _enemy_label(self, enemy_kind: str) -> str:
        labels = {
            "slime": "史莱姆",
            "ghost": "小幽灵",
            "guardian": "宝箱守卫",
        }
        return labels.get(enemy_kind, "敌人")

    def _draw_player(
        self,
        surface: pygame.Surface,
        runtime: Runtime,
        cell_rect: pygame.Rect,
        highlight: bool,
    ) -> None:
        bob_offset = int(2 * (1 if highlight else 0.5) * math.sin(self.animation_time * 6.0))
        avatar = cell_rect.inflate(-cell_rect.width // 6, -cell_rect.height // 6).move(0, bob_offset)
        self._draw_shadow(surface, avatar, alpha=80)
        self._draw_sprite(
            surface,
            runtime,
            self._player_sprite_name(
                self._player_class.class_id,
                variant="hit" if self.player_hit_timer > 0 else self._walk_variant(),
            ),
            avatar,
        )
        if highlight:
            pygame.draw.rect(surface, (224, 107, 107), avatar, width=2, border_radius=10)

    def _draw_enemy(
        self,
        surface: pygame.Surface,
        runtime: Runtime,
        cell_rect: pygame.Rect,
        enemy_kind: str,
        alpha: int,
    ) -> None:
        bob_offset = int(2 * math.sin(self.animation_time * 5.0 + cell_rect.x * 0.01 + cell_rect.y * 0.01))
        sprite_rect = cell_rect.inflate(-cell_rect.width // 6, -cell_rect.height // 6).move(0, bob_offset)
        self._draw_shadow(surface, sprite_rect, alpha=max(30, alpha // 3))
        variant = "hit" if self.enemy_hit_timer > 0 and self.phase == "battle" else self._walk_variant()
        self._draw_sprite(surface, runtime, self._enemy_sprite_name(enemy_kind, variant=variant), sprite_rect, alpha=alpha)

    def _draw_wrapped_text(
        self,
        surface: pygame.Surface,
        text: str,
        font: pygame.font.Font,
        color: tuple[int, int, int],
        rect: pygame.Rect,
    ) -> None:
        words = text.split() if " " in text else list(text)
        lines: list[str] = []
        current = ""
        for word in words:
            separator = " " if " " in text else ""
            trial = f"{current}{separator}{word}".strip()
            if font.size(trial)[0] <= rect.width:
                current = trial
            else:
                if current:
                    lines.append(current)
                current = word
        if current:
            lines.append(current)
        for index, line in enumerate(lines[:3]):
            rendered = font.render(line, True, color)
            surface.blit(rendered, (rect.left, rect.top + index * (font.get_height() + 4)))

    def _feedback_color(self, palette):
        if self.feedback_kind == "success":
            return palette.success
        if self.feedback_kind == "error":
            return palette.error
        return palette.text

    def _draw_scene_background(self, surface: pygame.Surface, runtime: Runtime) -> None:
        width, height = surface.get_size()
        top = pygame.Color(237, 244, 255)
        bottom = pygame.Color(214, 229, 246)
        for y in range(height):
            blend = y / max(1, height - 1)
            color = (
                int(top.r + (bottom.r - top.r) * blend),
                int(top.g + (bottom.g - top.g) * blend),
                int(top.b + (bottom.b - top.b) * blend),
            )
            pygame.draw.line(surface, color, (0, y), (width, y))
        pygame.draw.circle(surface, (255, 255, 255), (width - 110, 80), 48)
        pygame.draw.circle(surface, (228, 237, 250), (80, height - 70), 72)

    def _draw_shadow(self, surface: pygame.Surface, rect: pygame.Rect, *, alpha: int) -> None:
        shadow = pygame.Surface((rect.width, max(8, rect.height // 4)), pygame.SRCALPHA)
        pygame.draw.ellipse(shadow, (34, 41, 56, alpha), shadow.get_rect())
        surface.blit(shadow, (rect.left, rect.bottom - shadow.get_height() // 2))

    def _draw_grid_sparkle(
        self,
        surface: pygame.Surface,
        sparkle: GridSparkle,
        origin_x: int,
        origin_y: int,
        cell_size: int,
    ) -> None:
        progress = sparkle.ttl / 0.45
        center_x = origin_x + sparkle.grid_pos[0] * cell_size + cell_size // 2
        center_y = origin_y + sparkle.grid_pos[1] * cell_size + cell_size // 2
        offsets = [(-8, -10), (10, -6), (-4, 8), (8, 10)]
        for index, (offset_x, offset_y) in enumerate(offsets):
            radius = max(2, int(4 * progress))
            x = center_x + offset_x + int(math.sin(self.animation_time * 6.0 + index) * 2)
            y = center_y + offset_y - int((1.0 - progress) * 10)
            pygame.draw.circle(surface, sparkle.color, (x, y), radius)

    def _draw_battle_flash(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        color: tuple[int, int, int, int],
    ) -> None:
        flash = pygame.Surface((rect.width + 24, rect.height + 24), pygame.SRCALPHA)
        pygame.draw.ellipse(flash, color, flash.get_rect())
        surface.blit(flash, (rect.left - 12, rect.top - 12))

    def _draw_result_sparkles(self, surface: pygame.Surface, chest_rect: pygame.Rect) -> None:
        sparkle_color = (255, 226, 120)
        centers = (
            (chest_rect.centerx - 38, chest_rect.top + 16),
            (chest_rect.centerx + 44, chest_rect.top + 12),
            (chest_rect.centerx - 10, chest_rect.top - 10),
            (chest_rect.centerx + 8, chest_rect.bottom - 4),
        )
        for index, center in enumerate(centers):
            radius = 3 + int((1 + math.sin(self.animation_time * 5.0 + index)) * 1.5)
            pygame.draw.circle(surface, sparkle_color, center, radius)

    def _draw_sprite(
        self,
        surface: pygame.Surface,
        runtime: Runtime | None,
        sprite_name: str,
        rect: pygame.Rect,
        *,
        alpha: int = 255,
    ) -> None:
        sprite = self._scaled_sprite(runtime, sprite_name, max(rect.width, rect.height))
        if sprite is None:
            pygame.draw.rect(surface, (160, 170, 190), rect, border_radius=8)
            return
        sprite_surface = sprite.copy()
        if alpha != 255:
            sprite_surface.set_alpha(alpha)
        sprite_rect = sprite_surface.get_rect(center=rect.center)
        surface.blit(sprite_surface, sprite_rect)

    def _draw_asset_rect(
        self,
        surface: pygame.Surface,
        runtime: Runtime,
        sprite_name: str,
        rect: pygame.Rect,
        *,
        alpha: int = 255,
    ) -> None:
        asset = self._rect_scaled_sprite(runtime, sprite_name, rect.size)
        if asset is None:
            pygame.draw.rect(surface, (175, 186, 204), rect)
            return
        drawn = asset.copy()
        if alpha != 255:
            drawn.set_alpha(alpha)
        surface.blit(drawn, rect)

    def _scaled_sprite(
        self,
        runtime: Runtime | None,
        sprite_name: str,
        size: int,
    ) -> pygame.Surface | None:
        cache_key = (sprite_name, size)
        if cache_key in self._scaled_sprite_cache:
            return self._scaled_sprite_cache[cache_key]
        sprite_path = _ASSET_DIR / f"{sprite_name}.png"
        if runtime is None:
            try:
                base = pygame.image.load(sprite_path).convert_alpha()
            except (FileNotFoundError, pygame.error):
                return None
        else:
            try:
                base = runtime.assets.image(sprite_path)
            except (FileNotFoundError, pygame.error):
                return None
        scaled = pygame.transform.scale(base, (size, size))
        self._scaled_sprite_cache[cache_key] = scaled
        return scaled

    def _rect_scaled_sprite(
        self,
        runtime: Runtime,
        sprite_name: str,
        size: tuple[int, int],
    ) -> pygame.Surface | None:
        cache_key = (sprite_name, size[0] * 10000 + size[1])
        if cache_key in self._scaled_sprite_cache:
            return self._scaled_sprite_cache[cache_key]
        sprite_path = _ASSET_DIR / f"{sprite_name}.png"
        try:
            base = runtime.assets.image(sprite_path)
        except (FileNotFoundError, pygame.error):
            return None
        scaled = pygame.transform.scale(base, size)
        self._scaled_sprite_cache[cache_key] = scaled
        return scaled

    def _player_sprite_name(self, class_id: str, *, variant: str = "idle") -> str:
        mapping = {
            "warrior": "player_warrior",
            "mage": "player_mage",
            "ranger": "player_ranger",
        }
        base = mapping[class_id]
        if variant == "idle":
            return base
        return f"{base}_{variant}"

    def _enemy_sprite_name(self, enemy_kind: str, *, variant: str = "idle") -> str:
        mapping = {
            "slime": "enemy_slime",
            "ghost": "enemy_ghost",
            "guardian": "enemy_guardian",
        }
        base = mapping.get(enemy_kind, "enemy_slime")
        if variant == "idle":
            return base
        return f"{base}_{variant}"

    def _walk_variant(self) -> str:
        return "step" if int(self.animation_time * 5.0) % 2 else "idle"

    def _spawn_grid_sparkles(self, grid_pos: tuple[int, int], color: tuple[int, int, int]) -> None:
        for ttl in (0.45, 0.38, 0.32, 0.27):
            self.grid_sparkles.append(GridSparkle(grid_pos=grid_pos, ttl=ttl, color=color))