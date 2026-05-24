from __future__ import annotations

from array import array
from dataclasses import dataclass
import math
from pathlib import Path
import string
import time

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


@dataclass(frozen=True)
class QuestionModeOption:
    mode_id: str
    title: str
    summary: str
    question_types: tuple[str, ...]


QUESTION_MODES = (
    QuestionModeOption(
        mode_id="mixed",
        title="综合模式",
        summary="语文、数学、英语、常识与记忆题混合出现。",
        question_types=("arithmetic", "idiom", "keyboard", "english", "knowledge", "direction", "memory", "radical"),
    ),
    QuestionModeOption(
        mode_id="chinese",
        title="语文模式",
        summary="聚焦语文题：成语填空与偏旁判断。",
        question_types=("idiom", "radical"),
    ),
    QuestionModeOption(
        mode_id="math",
        title="数学模式",
        summary="聚焦数学推理：算术与方向规律。",
        question_types=("arithmetic", "direction"),
    ),
    QuestionModeOption(
        mode_id="english",
        title="英语模式",
        summary="聚焦英语词义理解。",
        question_types=("english",),
    ),
    QuestionModeOption(
        mode_id="typing",
        title="键盘模式",
        summary="聚焦键盘输入准确性。",
        question_types=("keyboard",),
    ),
    QuestionModeOption(
        mode_id="knowledge",
        title="常识模式",
        summary="聚焦常识问答。",
        question_types=("knowledge",),
    ),
)


class MazeBattleQuestScene(Scene):
    def __init__(self) -> None:
        self.phase = "role-select"
        self.player_class_index = 0
        self.difficulty_index = 0
        self.question_mode_index = 0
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
        self.move_cooldown = 0.0
        self.buffered_direction: str | None = None
        self.animation_time = 0.0
        self.player_hit_timer = 0.0
        self.enemy_hit_timer = 0.0
        self.screen_flash_timer = 0.0
        self.victory_glow_timer = 0.0
        self.fog_enabled_for_run = False
        self.fade_effects: list[FadeEffect] = []
        self.grid_sparkles: list[GridSparkle] = []
        self.result_menu_index = 0
        self._scaled_sprite_cache: dict[tuple[str, int], pygame.Surface] = {}
        self._audio_attempted = False
        self._audio_enabled = False
        self._sfx: dict[str, pygame.mixer.Sound] = {}
        self._sfx_last_played: dict[str, float] = {}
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
        self._init_audio()

    def handle_event(
        self, event: pygame.event.Event, runtime: Runtime
    ) -> SceneTransition | None:
        if event.type != pygame.KEYDOWN:
            return None

        if self.phase == "role-select":
            return self._handle_role_select(event, runtime)
        if self.phase == "difficulty-select":
            return self._handle_difficulty_select(event, runtime)
        if self.phase == "mode-select":
            return self._handle_mode_select(event, runtime)
        if self.phase == "maze":
            return self._handle_maze(event, runtime)
        if self.phase == "battle":
            return self._handle_battle(event, runtime)
        return self._handle_result(event, runtime)

    def update(self, dt: float, runtime: Runtime) -> SceneTransition | None:
        self.animation_time += dt
        self.bump_timer = max(0.0, self.bump_timer - dt)
        self.move_cooldown = max(0.0, self.move_cooldown - dt)
        self.player_hit_timer = max(0.0, self.player_hit_timer - dt)
        self.enemy_hit_timer = max(0.0, self.enemy_hit_timer - dt)
        self.screen_flash_timer = max(0.0, self.screen_flash_timer - dt)
        self.victory_glow_timer = max(0.0, self.victory_glow_timer - dt)
        for effect in self.fade_effects:
            effect.ttl -= dt
        self.fade_effects = [effect for effect in self.fade_effects if effect.ttl > 0]
        for sparkle in self.grid_sparkles:
            sparkle.ttl -= dt
        self.grid_sparkles = [sparkle for sparkle in self.grid_sparkles if sparkle.ttl > 0]

        if self.phase == "maze" and self.buffered_direction is not None and self.move_cooldown <= 0:
            self._consume_buffered_move(runtime)
        return None

    def render(self, surface: pygame.Surface, runtime: Runtime) -> None:
        palette = runtime.config.palette
        self._draw_scene_background(surface, runtime)

        if self.phase == "role-select":
            self._render_role_select(surface, runtime)
            self._draw_scene_flash(surface)
            return
        if self.phase == "difficulty-select":
            self._render_difficulty_select(surface, runtime)
            self._draw_scene_flash(surface)
            return
        if self.phase == "mode-select":
            self._render_mode_select(surface, runtime)
            self._draw_scene_flash(surface)
            return

        self._render_maze(surface, runtime)
        if self.phase == "battle":
            self._render_battle_overlay(surface, runtime)
        elif self.phase == "result":
            self._render_result_overlay(surface, runtime)
        self._draw_scene_flash(surface)

    def _handle_role_select(
        self, event: pygame.event.Event, runtime: Runtime
    ) -> SceneTransition | None:
        if event.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
            self._play_sfx("back")
            return SceneTransition(next_scene=runtime.launcher_scene())
        if event.key in (pygame.K_LEFT, pygame.K_UP):
            self.player_class_index = move_selection(self.player_class_index, -1, len(all_player_classes()))
            self._play_sfx("move")
            return None
        if event.key in (pygame.K_RIGHT, pygame.K_DOWN):
            self.player_class_index = move_selection(self.player_class_index, 1, len(all_player_classes()))
            self._play_sfx("move")
            return None
        if is_confirm_key(event):
            self.phase = "difficulty-select"
            self.feedback_text = "请选择迷宫难度。"
            self.screen_flash_timer = 0.12
            self._play_sfx("confirm")
        return None

    def _handle_difficulty_select(
        self, event: pygame.event.Event, runtime: Runtime
    ) -> SceneTransition | None:
        if event.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
            self.phase = "role-select"
            self.feedback_text = "请选择你的角色。"
            self._play_sfx("back")
            return None
        if event.key in (pygame.K_LEFT, pygame.K_UP):
            self.difficulty_index = move_selection(self.difficulty_index, -1, len(all_difficulties()))
            self._play_sfx("move")
            return None
        if event.key in (pygame.K_RIGHT, pygame.K_DOWN):
            self.difficulty_index = move_selection(self.difficulty_index, 1, len(all_difficulties()))
            self._play_sfx("move")
            return None
        if is_confirm_key(event):
            self.phase = "mode-select"
            self.feedback_text = "请选择题目模式。"
            self.screen_flash_timer = 0.10
            self._play_sfx("confirm")
        return None

    def _handle_mode_select(
        self, event: pygame.event.Event, runtime: Runtime
    ) -> SceneTransition | None:
        if event.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
            self.phase = "difficulty-select"
            self.feedback_text = "请选择迷宫难度。"
            self._play_sfx("back")
            return None
        if event.key in (pygame.K_LEFT, pygame.K_UP):
            self.question_mode_index = move_selection(self.question_mode_index, -1, len(QUESTION_MODES))
            self._play_sfx("move")
            return None
        if event.key in (pygame.K_RIGHT, pygame.K_DOWN):
            self.question_mode_index = move_selection(self.question_mode_index, 1, len(QUESTION_MODES))
            self._play_sfx("move")
            return None
        if is_confirm_key(event):
            self._play_sfx("start")
            self._start_run(runtime)
        return None

    def _handle_maze(
        self, event: pygame.event.Event, runtime: Runtime
    ) -> SceneTransition | None:
        if event.key == pygame.K_ESCAPE:
            self._play_sfx("back")
            return SceneTransition(next_scene=runtime.launcher_scene())

        if self.layout is None or self.run_state is None:
            return None

        if event.key == pygame.K_h and self.run_state.hints_remaining > 0:
            self.run_state, self.feedback_text = use_chest_hint(self.run_state, self.layout)
            self.feedback_kind = "info"
            self._play_sfx("hint")
            return None

        if event.key == pygame.K_m:
            self.feedback_text = "小地图功能正在开发中，敬请期待。"
            self.feedback_kind = "info"
            self._play_sfx("confirm")
            return None

        if event.key == pygame.K_f and self._difficulty.level_id == "medium":
            self.fog_enabled_for_run = not self.fog_enabled_for_run
            state_text = "开启" if self.fog_enabled_for_run else "关闭"
            self.feedback_text = f"中等迷雾已{state_text}。"
            self.feedback_kind = "info"
            self._play_sfx("confirm")
            return None

        direction = {
            pygame.K_UP: "N",
            pygame.K_RIGHT: "E",
            pygame.K_DOWN: "S",
            pygame.K_LEFT: "W",
        }.get(event.key)
        if direction is None:
            return None

        self.buffered_direction = direction
        if self.move_cooldown <= 0:
            self._consume_buffered_move(runtime)
        return None

    def _consume_buffered_move(self, runtime: Runtime) -> None:
        if self.layout is None or self.run_state is None or self.buffered_direction is None:
            return

        direction = self.buffered_direction
        self.buffered_direction = None

        movement = attempt_move(self.layout, self.run_state, direction, tuple(self.enemies_by_id.values()))
        self.run_state = movement.next_state
        self.move_cooldown = 0.14
        if movement.hit_wall:
            self.bump_timer = 0.18
            self.screen_flash_timer = 0.10
            self.feedback_text = "前面是墙，走不过去。"
            self.feedback_kind = "error"
            self._play_sfx("wrong")
            return

        if movement.encountered_enemy_id is not None:
            self._open_battle(runtime, movement.encountered_enemy_id)
            self.move_cooldown = 0.0
            return

        if movement.reached_chest:
            self.run_state = mark_finished(self.run_state)
            self.phase = "result"
            self.feedback_text = "你找到宝箱了。"
            self.feedback_kind = "success"
            self.victory_glow_timer = 0.9
            self.screen_flash_timer = 0.24
            self._play_sfx("win")
            self.move_cooldown = 0.0
            return

        self.feedback_text = "继续探索迷宫吧。"
        self.feedback_kind = "info"
        self._play_sfx("step", cooldown_s=0.02)

    def _handle_battle(
        self, event: pygame.event.Event, runtime: Runtime
    ) -> SceneTransition | None:
        if event.key == pygame.K_ESCAPE:
            self._play_sfx("back")
            return SceneTransition(next_scene=runtime.launcher_scene())
        if self.current_question is None:
            return None

        if self.current_question.input_mode == "choice":
            direct_choice = digit_choice(event, len(self.current_question.choices))
            if direct_choice is not None:
                self.battle_choice_index = direct_choice
                self._play_sfx("confirm")
                self._submit_current_answer(runtime)
                return None
            if event.key in (pygame.K_LEFT, pygame.K_UP):
                self.battle_choice_index = move_selection(
                    self.battle_choice_index, -1, len(self.current_question.choices)
                )
                self._play_sfx("move")
                return None
            if event.key in (pygame.K_RIGHT, pygame.K_DOWN):
                self.battle_choice_index = move_selection(
                    self.battle_choice_index, 1, len(self.current_question.choices)
                )
                self._play_sfx("move")
                return None
            if is_confirm_key(event):
                self._play_sfx("confirm")
                self._submit_current_answer(runtime)
            return None

        if event.key == pygame.K_BACKSPACE:
            self.battle_text = self.battle_text[:-1]
            return None
        if is_confirm_key(event):
            if self.battle_text:
                self._play_sfx("confirm")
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
            self._play_sfx("back")
            return SceneTransition(next_scene=runtime.launcher_scene())
        if event.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN):
            self.result_menu_index = 1 - self.result_menu_index
            self._play_sfx("move")
            return None
        if is_confirm_key(event):
            if self.result_menu_index == 0:
                self._play_sfx("start")
                self._start_run(runtime)
                return None
            self._play_sfx("confirm")
            return SceneTransition(next_scene=runtime.launcher_scene())
        return None

    def _make_tone_sound(self, frequency_hz: float, duration_ms: int, volume: float) -> pygame.mixer.Sound | None:
        init = pygame.mixer.get_init()
        if init is None:
            return None
        sample_rate, sample_format, channels = init
        if abs(sample_format) != 16:
            return None

        signed = sample_format < 0
        sample_count = max(1, int(sample_rate * duration_ms / 1000))
        amplitude = int(32767 * max(0.0, min(volume, 1.0)))
        pcm = array("h" if signed else "H")

        for index in range(sample_count):
            phase = (2.0 * math.pi * frequency_hz * index) / sample_rate
            envelope = 1.0 - (index / sample_count)
            sample = int(math.sin(phase) * amplitude * envelope)
            if not signed:
                sample += 32768
            if channels <= 1:
                pcm.append(sample)
            else:
                for _ in range(channels):
                    pcm.append(sample)

        try:
            return pygame.mixer.Sound(buffer=pcm.tobytes())
        except pygame.error:
            return None

    def _init_audio(self) -> None:
        if self._audio_attempted:
            return
        self._audio_attempted = True

        try:
            if pygame.mixer.get_init() is None:
                pygame.mixer.init(frequency=22050, size=-16, channels=1, buffer=512)
        except pygame.error:
            self._audio_enabled = False
            return

        sfx_map = {
            "move": self._make_tone_sound(540.0, 55, 0.08),
            "confirm": self._make_tone_sound(760.0, 80, 0.14),
            "start": self._make_tone_sound(920.0, 140, 0.16),
            "step": self._make_tone_sound(320.0, 35, 0.05),
            "correct": self._make_tone_sound(980.0, 120, 0.19),
            "wrong": self._make_tone_sound(220.0, 180, 0.18),
            "hint": self._make_tone_sound(620.0, 120, 0.14),
            "win": self._make_tone_sound(1180.0, 200, 0.22),
            "back": self._make_tone_sound(420.0, 90, 0.10),
        }
        self._sfx = {name: sound for name, sound in sfx_map.items() if sound is not None}
        self._audio_enabled = bool(self._sfx)

    def _play_sfx(self, key: str, *, cooldown_s: float = 0.06) -> None:
        if not self._audio_enabled:
            return
        sound = self._sfx.get(key)
        if sound is None:
            return

        now = time.monotonic()
        last = self._sfx_last_played.get(key, 0.0)
        if now - last < cooldown_s:
            return

        try:
            sound.play()
            self._sfx_last_played[key] = now
        except pygame.error:
            self._audio_enabled = False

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
        self.screen_flash_timer = 0.0
        self.victory_glow_timer = 0.0
        self.move_cooldown = 0.0
        self.buffered_direction = None
        self.fog_enabled_for_run = self._difficulty.fog_enabled
        self.result_menu_index = 0
        self.phase = "maze"
        self.feedback_text = f"方向键移动探索。当前模式：{self._question_mode.title}。战斗答题不限时。"
        self.feedback_kind = "info"

    def _open_battle(self, runtime: Runtime, enemy_id: str) -> None:
        self.current_enemy_id = enemy_id
        self._prepare_next_question(runtime)
        self.battle_choice_index = 0
        self.battle_text = ""
        self.phase = "battle"
        self.screen_flash_timer = 0.08
        self._play_sfx("confirm")
        enemy = self.enemies_by_id[enemy_id]
        self.feedback_text = f"遭遇{self._enemy_label(enemy.enemy_kind)}，准备答题战斗。"
        self.feedback_kind = "info"

    def _prepare_next_question(self, runtime: Runtime) -> None:
        self.current_question = choose_question(
            runtime.rng,
            self._difficulty,
            tuple(self.question_history),
            allowed_types=self._question_mode.question_types,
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
        correct_answer = self.current_question.correct_answer
        was_correct = judge_answer(self.current_question, player_answer)
        resolution = apply_battle_result(self.run_state, enemy, was_correct)
        self.run_state = resolution.next_state

        if resolution.next_enemy is None:
            self.fade_effects.append(FadeEffect(grid_pos=enemy.grid_pos, enemy_kind=enemy.enemy_kind))
            self._spawn_grid_sparkles(enemy.grid_pos, (255, 221, 122))
            self.enemies_by_id.pop(enemy.enemy_id, None)
            self.screen_flash_timer = 0.14
        else:
            self.enemies_by_id[enemy.enemy_id] = resolution.next_enemy
            if was_correct:
                self.enemy_hit_timer = 0.24
                self.screen_flash_timer = 0.08

        if resolution.player_defeated:
            self.phase = "result"
            self.feedback_text = "体力耗尽，本轮结束。"
            self.feedback_kind = "error"
            self.current_enemy_id = None
            self.current_question = None
            self._play_sfx("wrong")
            return

        if resolution.enemy_defeated:
            self.phase = "maze"
            self.feedback_text = "敌人被击败了，前路畅通。"
            self.feedback_kind = "success"
            self.current_enemy_id = None
            self.current_question = None
            self._play_sfx("correct")
            return

        self.current_question = None
        self.battle_choice_index = 0
        self.battle_text = ""
        if was_correct:
            self.feedback_text = "回答正确，敌人还剩一点体力。"
            self.feedback_kind = "success"
            self._play_sfx("correct")
        elif resolution.player_damaged:
            self.feedback_text = f"回答错误，正确答案：{correct_answer}。失去 1 颗心。"
            self.feedback_kind = "error"
            self.player_hit_timer = 0.24
            self.screen_flash_timer = 0.16
            self._play_sfx("wrong")
        else:
            self.feedback_text = f"魔法护盾生效，正确答案：{correct_answer}。"
            self.feedback_kind = "info"
            self.player_hit_timer = 0.16
            self.screen_flash_timer = 0.10
            self._play_sfx("correct")
        self._prepare_next_question(runtime)

    @property
    def _player_class(self):
        return all_player_classes()[self.player_class_index]

    @property
    def _difficulty(self):
        return all_difficulties()[self.difficulty_index]

    @property
    def _question_mode(self) -> QuestionModeOption:
        return QUESTION_MODES[self.question_mode_index]

    def _render_role_select(self, surface: pygame.Surface, runtime: Runtime) -> None:
        width = runtime.config.window_width
        palette = runtime.config.palette
        title_font = runtime.assets.font(46, bold=True)
        body_font = runtime.assets.font(24)
        card_title_font = runtime.assets.font(28, bold=True)
        card_text_font = runtime.assets.font(20)

        self._draw_stage_banner(
            surface,
            runtime,
            title="迷宫勇者寻宝",
            subtitle="先挑一位伙伴，再出发去寻找会发光的宝箱。",
            rect=pygame.Rect(150, 28, 660, 122),
        )
        self._draw_floating_orbs(surface, pygame.Rect(40, 24, 880, 130), palette.accent_soft)

        for index, player_class in enumerate(all_player_classes()):
            rect = pygame.Rect(90 + index * 260, 190, 220, 250)
            fill = palette.card_selected if index == self.player_class_index else palette.card
            pygame.draw.rect(surface, fill, rect, border_radius=24)
            pygame.draw.rect(surface, palette.card_border, rect, width=2, border_radius=24)
            if index == self.player_class_index:
                halo = pygame.Surface((rect.width + 18, rect.height + 18), pygame.SRCALPHA)
                pygame.draw.rect(halo, (255, 223, 150, 92), halo.get_rect(), border_radius=30)
                surface.blit(halo, (rect.left - 9, rect.top - 9))
            glow_rect = pygame.Rect(rect.left + 52, rect.top + 18, 116, 116)
            pygame.draw.ellipse(surface, palette.accent_soft, glow_rect)
            icon_rect = pygame.Rect(rect.left + 70, rect.top + 28, 80, 80)
            self._draw_sprite(surface, runtime, self._player_sprite_name(player_class.class_id), icon_rect)
            label = card_title_font.render(player_class.title, True, palette.text)
            surface.blit(label, label.get_rect(center=(rect.centerx, rect.top + 138)))
            summary = card_text_font.render(player_class.summary, True, palette.text)
            surface.blit(summary, summary.get_rect(center=(rect.centerx, rect.top + 186)))
            perk = "耐久更高" if player_class.bonus_hearts else "会护盾" if player_class.shield_charges else "有罗盘"
            self._draw_info_chip(surface, runtime, pygame.Rect(rect.left + 44, rect.bottom - 56, 132, 30), perk)

        preview_rect = pygame.Rect(222, 470, 516, 86)
        pygame.draw.rect(surface, (255, 255, 255), preview_rect, border_radius=22)
        pygame.draw.rect(surface, palette.card_border, preview_rect, width=2, border_radius=22)
        self._draw_preview_strip(surface, runtime, preview_rect)

        footer = body_font.render("方向键选择，回车继续，Esc 返回。", True, palette.text)
        surface.blit(footer, footer.get_rect(center=(width // 2, 596)))

    def _render_difficulty_select(self, surface: pygame.Surface, runtime: Runtime) -> None:
        width = runtime.config.window_width
        palette = runtime.config.palette
        title_font = runtime.assets.font(42, bold=True)
        body_font = runtime.assets.font(24)
        small_font = runtime.assets.font(20)

        self._draw_stage_banner(
            surface,
            runtime,
            title="选择难度",
            subtitle=f"当前角色：{self._player_class.title}，战斗不限时，按自己的节奏答题。",
            rect=pygame.Rect(160, 34, 640, 112),
        )

        for index, difficulty in enumerate(all_difficulties()):
            rect = pygame.Rect(120 + index * 240, 210, 200, 220)
            fill = palette.card_selected if index == self.difficulty_index else palette.card
            pygame.draw.rect(surface, fill, rect, border_radius=24)
            pygame.draw.rect(surface, palette.card_border, rect, width=2, border_radius=24)
            if index == self.difficulty_index:
                pulse = 70 + int(30 * (1 + math.sin(self.animation_time * 4.0 + index)))
                highlight = pygame.Surface((rect.width + 16, rect.height + 16), pygame.SRCALPHA)
                pygame.draw.rect(highlight, (255, 214, 122, pulse), highlight.get_rect(), border_radius=28)
                surface.blit(highlight, (rect.left - 8, rect.top - 8))
            title_surf = body_font.render(difficulty.title, True, palette.text)
            surface.blit(title_surf, title_surf.get_rect(center=(rect.centerx, rect.top + 36)))
            preview_rect = pygame.Rect(rect.left + 54, rect.top + 62, 92, 46)
            self._draw_maze_preview(surface, runtime, preview_rect, difficulty)
            lines = (
                f"迷宫：{difficulty.maze_width}x{difficulty.maze_height}",
                f"敌人：{difficulty.normal_enemy_count + difficulty.elite_enemy_count}",
                f"生命：{difficulty.hearts + self._player_class.bonus_hearts}",
                "战斗：不限时",
            )
            for line_index, line in enumerate(lines):
                text = small_font.render(line, True, palette.text)
                surface.blit(text, text.get_rect(center=(rect.centerx, rect.top + 128 + line_index * 24)))

        tip_card = pygame.Rect(260, 470, 440, 78)
        pygame.draw.rect(surface, (255, 255, 255), tip_card, border_radius=24)
        pygame.draw.rect(surface, palette.card_border, tip_card, width=2, border_radius=24)
        tip = small_font.render("建议先从简单开始熟悉宝箱路线与题目节奏。", True, palette.text)
        surface.blit(tip, tip.get_rect(center=(tip_card.centerx, tip_card.centery - 10)))
        footer = small_font.render("回车进入题目模式选择，Esc 返回上一步。", True, palette.text)
        surface.blit(footer, footer.get_rect(center=(width // 2, 536)))

    def _render_mode_select(self, surface: pygame.Surface, runtime: Runtime) -> None:
        width = runtime.config.window_width
        palette = runtime.config.palette
        body_font = runtime.assets.font(24)
        small_font = runtime.assets.font(20)

        self._draw_stage_banner(
            surface,
            runtime,
            title="选择题目模式",
            subtitle=f"当前难度：{self._difficulty.title}，当前角色：{self._player_class.title}",
            rect=pygame.Rect(144, 34, 672, 112),
        )

        for index, mode in enumerate(QUESTION_MODES):
            rect = pygame.Rect(110, 180 + index * 78, 740, 64)
            fill = palette.card_selected if index == self.question_mode_index else palette.card
            pygame.draw.rect(surface, fill, rect, border_radius=18)
            pygame.draw.rect(surface, palette.card_border, rect, width=2, border_radius=18)
            title = body_font.render(mode.title, True, palette.text)
            summary = small_font.render(mode.summary, True, palette.text)
            surface.blit(title, (rect.left + 18, rect.top + 10))
            surface.blit(summary, (rect.left + 182, rect.top + 16))

        tip = small_font.render("方向键切换模式，回车开始，Esc 返回难度选择。", True, palette.text)
        surface.blit(tip, tip.get_rect(center=(width // 2, 594)))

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
        difficulty_line = hud_font.render(f"难度：{self._difficulty.title}", True, palette.text)
        defeated_line = hud_font.render(f"击败：{len(self.run_state.defeated_enemy_ids)}", True, palette.text)
        hearts_line = hud_font.render(f"生命：{self.run_state.remaining_hearts}", True, palette.text)
        score_line = hud_font.render(f"分数：{self.run_state.score}", True, palette.text)
        hint_line = hud_font.render(f"提示：{self.run_state.hints_remaining}", True, palette.text)
        mode_line = runtime.assets.font(18).render(f"题目模式：{self._question_mode.title}", True, palette.text)
        surface.blit(hero_line, (40, 64))
        surface.blit(difficulty_line, (220, 64))
        surface.blit(defeated_line, (400, 64))
        surface.blit(hearts_line, (540, 64))
        surface.blit(score_line, (680, 64))
        surface.blit(hint_line, (820, 64))
        surface.blit(mode_line, (40, 90))

        minimap_rect = pygame.Rect(width - 170, 18, 140, 36)
        pygame.draw.rect(surface, palette.accent_soft, minimap_rect, border_radius=14)
        pygame.draw.rect(surface, palette.card_border, minimap_rect, width=2, border_radius=14)
        minimap_text = runtime.assets.font(16, bold=True).render("M 小地图(占位)", True, palette.text)
        surface.blit(minimap_text, minimap_text.get_rect(center=minimap_rect.center))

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
        self._draw_fog_of_war(surface, origin_x, origin_y, maze_width, maze_height, player_rect, cell_size)

        footer = hud_font.render(self.feedback_text, True, self._feedback_color(palette))
        surface.blit(footer, footer.get_rect(center=(width // 2, height - 42)))
        controls = runtime.assets.font(18).render(
            "方向键移动，H 获取提示，M 小地图占位，F(中等)切换迷雾，Esc 返回游戏列表。",
            True,
            palette.text,
        )
        surface.blit(controls, controls.get_rect(center=(width // 2, height - 16)))
        if self.victory_glow_timer > 0 and self.run_state.finish_reached:
            glow_alpha = int(90 * (self.victory_glow_timer / 0.9))
            glow = pygame.Surface((maze_width + 64, maze_height + 64), pygame.SRCALPHA)
            pygame.draw.rect(glow, (255, 227, 138, glow_alpha), glow.get_rect(), border_radius=40)
            surface.blit(glow, (origin_x - 32, origin_y - 32))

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

        feedback_line = small_font.render(self.feedback_text, True, self._feedback_color(palette))
        surface.blit(feedback_line, (card_rect.left + 28, card_rect.top + 276))

        if self.current_question.input_mode == "choice":
            for index, choice in enumerate(self.current_question.choices):
                rect = pygame.Rect(card_rect.left + 44, card_rect.top + 316 + index * 48, card_rect.width - 88, 40)
                fill = palette.card_selected if index == self.battle_choice_index else palette.accent_soft
                pygame.draw.rect(surface, fill, rect, border_radius=14)
                pygame.draw.rect(surface, palette.card_border, rect, width=2, border_radius=14)
                label = body_font.render(f"{index + 1}. {choice}", True, palette.text)
                surface.blit(label, (rect.left + 16, rect.top + 6))
        else:
            input_rect = pygame.Rect(card_rect.left + 44, card_rect.top + 324, card_rect.width - 88, 56)
            pygame.draw.rect(surface, palette.accent_soft, input_rect, border_radius=16)
            pygame.draw.rect(surface, palette.card_border, input_rect, width=2, border_radius=16)
            typed = body_font.render(self.battle_text or "请在这里输入...", True, palette.text)
            surface.blit(typed, (input_rect.left + 16, input_rect.top + 14))
            helper = small_font.render("Backspace 删除，回车提交。", True, palette.text)
            surface.blit(helper, (input_rect.left, input_rect.bottom + 14))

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
        ribbon_rect = pygame.Rect(card_rect.left + 84, card_rect.top + 20, card_rect.width - 168, 64)
        self._draw_stage_banner(
            surface,
            runtime,
            title="成功找到宝箱" if success else "冒险结束",
            subtitle="一起看看这次探险成绩吧。",
            rect=ribbon_rect,
            title_size=38,
            subtitle_size=20,
        )

        chest_rect = pygame.Rect(card_rect.centerx - 56, card_rect.top + 94, 112, 112)
        self._draw_shadow(surface, chest_rect, alpha=90)
        self._draw_sprite(surface, runtime, "chest_open" if success else "chest", chest_rect)
        if success:
            self._draw_result_sparkles(surface, chest_rect)

        accuracy = accuracy_percent(self.run_state.correct_count, self.run_state.wrong_count)
        stars = compute_star_rating(self.run_state)
        self._draw_star_row(surface, chest_rect.centerx, chest_rect.bottom + 18, stars)
        lines = (
            f"分数：{self.run_state.score}",
            f"击败敌人数：{len(self.run_state.defeated_enemy_ids)}",
            f"剩余生命：{self.run_state.remaining_hearts}",
            f"答对题数：{self.run_state.correct_count}",
            f"答错题数：{self.run_state.wrong_count}",
            f"正确率：{accuracy}%",
            f"星级：{'★' * stars if stars else '0'}",
        )
        for index, line in enumerate(lines):
            text = body_font.render(line, True, palette.text)
            surface.blit(text, text.get_rect(center=(card_rect.centerx, card_rect.top + 196 + index * 25)))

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
        if alpha < 255:
            fade_progress = max(0.0, min(1.0, alpha / 255.0))
            scale = 0.72 + 0.28 * fade_progress
            scaled_w = max(8, int(sprite_rect.width * scale))
            scaled_h = max(8, int(sprite_rect.height * scale))
            sprite_rect = pygame.Rect(0, 0, scaled_w, scaled_h)
            sprite_rect.center = cell_rect.center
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

    def _draw_scene_flash(self, surface: pygame.Surface) -> None:
        if self.screen_flash_timer <= 0:
            return
        overlay = pygame.Surface(surface.get_size(), pygame.SRCALPHA)
        alpha = int(80 * (self.screen_flash_timer / 0.24))
        overlay.fill((255, 248, 216, max(0, min(alpha, 80))))
        surface.blit(overlay, (0, 0))

    def _draw_fog_of_war(
        self,
        surface: pygame.Surface,
        origin_x: int,
        origin_y: int,
        maze_width: int,
        maze_height: int,
        player_rect: pygame.Rect,
        cell_size: int,
    ) -> None:
        if not self.fog_enabled_for_run:
            return

        fog = pygame.Surface((maze_width, maze_height), pygame.SRCALPHA)
        fog.fill((18, 24, 36, 190))

        center = (player_rect.centerx - origin_x, player_rect.centery - origin_y)
        vision_radius = max(72, cell_size * 2)
        pygame.draw.circle(fog, (0, 0, 0, 0), center, vision_radius)
        pygame.draw.circle(
            fog,
            (18, 24, 36, 110),
            center,
            vision_radius + cell_size // 2,
            width=max(8, cell_size // 3),
        )
        surface.blit(fog, (origin_x, origin_y))

    def _draw_stage_banner(
        self,
        surface: pygame.Surface,
        runtime: Runtime,
        *,
        title: str,
        subtitle: str,
        rect: pygame.Rect,
        title_size: int = 46,
        subtitle_size: int = 24,
    ) -> None:
        palette = runtime.config.palette
        banner = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(banner, (255, 255, 255, 210), banner.get_rect(), border_radius=28)
        pygame.draw.rect(banner, (237, 225, 178, 180), banner.get_rect(), width=3, border_radius=28)
        band = pygame.Rect(18, 18, rect.width - 36, rect.height - 36)
        pygame.draw.rect(banner, (*palette.accent_soft, 160), band, border_radius=24)
        surface.blit(banner, rect.topleft)

        title_surf = runtime.assets.font(title_size, bold=True).render(title, True, palette.text)
        subtitle_surf = runtime.assets.font(subtitle_size).render(subtitle, True, palette.text)
        surface.blit(title_surf, title_surf.get_rect(center=(rect.centerx, rect.top + rect.height // 2 - 18)))
        surface.blit(subtitle_surf, subtitle_surf.get_rect(center=(rect.centerx, rect.top + rect.height // 2 + 20)))

    def _draw_floating_orbs(
        self,
        surface: pygame.Surface,
        rect: pygame.Rect,
        color: tuple[int, int, int],
    ) -> None:
        points = (
            (rect.left + 32, rect.centery - 8, 12),
            (rect.left + 96, rect.top + 22, 9),
            (rect.right - 64, rect.top + 26, 11),
            (rect.right - 122, rect.centery + 12, 8),
        )
        for index, (x, y, radius) in enumerate(points):
            wobble = int(math.sin(self.animation_time * 2.8 + index) * 6)
            pygame.draw.circle(surface, color, (x, y + wobble), radius)
            pygame.draw.circle(surface, (255, 255, 255), (x - radius // 3, y + wobble - radius // 3), max(2, radius // 4))

    def _draw_info_chip(self, surface: pygame.Surface, runtime: Runtime, rect: pygame.Rect, text: str) -> None:
        palette = runtime.config.palette
        pygame.draw.rect(surface, palette.accent_soft, rect, border_radius=14)
        pygame.draw.rect(surface, palette.card_border, rect, width=2, border_radius=14)
        label = runtime.assets.font(18, bold=True).render(text, True, palette.text)
        surface.blit(label, label.get_rect(center=rect.center))

    def _draw_preview_strip(self, surface: pygame.Surface, runtime: Runtime, rect: pygame.Rect) -> None:
        palette = runtime.config.palette
        title = runtime.assets.font(20, bold=True).render("冒险预览", True, palette.text)
        copy = runtime.assets.font(18).render("穿过迷宫、答题击败怪物，最后打开宝箱。", True, palette.text)
        surface.blit(title, (rect.left + 20, rect.top + 14))
        surface.blit(copy, (rect.left + 20, rect.top + 46))
        icons = (
            ("player_warrior", pygame.Rect(rect.right - 194, rect.top + 18, 40, 40)),
            ("enemy_slime", pygame.Rect(rect.right - 132, rect.top + 18, 40, 40)),
            ("chest_open", pygame.Rect(rect.right - 70, rect.top + 18, 40, 40)),
        )
        for sprite_name, icon_rect in icons:
            self._draw_shadow(surface, icon_rect, alpha=60)
            self._draw_sprite(surface, runtime, sprite_name, icon_rect)

    def _draw_maze_preview(
        self,
        surface: pygame.Surface,
        runtime: Runtime,
        rect: pygame.Rect,
        difficulty,
    ) -> None:
        palette = runtime.config.palette
        pygame.draw.rect(surface, (242, 247, 255), rect, border_radius=12)
        pygame.draw.rect(surface, palette.card_border, rect, width=2, border_radius=12)
        inner = rect.inflate(-10, -10)
        cols = 4
        rows = 2
        cell_w = inner.width // cols
        cell_h = inner.height // rows
        for row in range(rows):
            for col in range(cols):
                tile_rect = pygame.Rect(inner.left + col * cell_w, inner.top + row * cell_h, cell_w - 2, cell_h - 2)
                sprite_name = "tile_floor_a" if (row + col) % 2 == 0 else "tile_floor_b"
                self._draw_asset_rect(surface, runtime, sprite_name, tile_rect)
        chest_rect = pygame.Rect(inner.right - 18, inner.bottom - 18, 16, 16)
        enemy_rect = pygame.Rect(inner.left + 4, inner.top + 4, 16, 16)
        self._draw_sprite(surface, runtime, "chest", chest_rect)
        self._draw_sprite(surface, runtime, "enemy_slime" if difficulty.elite_enemy_count == 0 else "enemy_guardian", enemy_rect)

    def _draw_star_row(self, surface: pygame.Surface, center_x: int, y: int, stars: int) -> None:
        filled = max(1, stars) if self.run_state and self.run_state.finish_reached else stars
        for index in range(3):
            radius = 10 if index < filled else 8
            color = (255, 208, 92) if index < filled else (214, 223, 236)
            x = center_x + (index - 1) * 28
            pygame.draw.circle(surface, color, (x, y), radius)
            pygame.draw.circle(surface, (255, 255, 255), (x, y), max(3, radius // 2))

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