"""Presets as a to-do list: add, edit, tick off (switch off) and reorder from the dashboard."""

from __future__ import annotations

from homeassistant.components.todo import (
    TodoItem,
    TodoItemStatus,
    TodoListEntity,
    TodoListEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import InkbirdConfigEntry, InkbirdRuntime
from .const import DEFAULT_PRESETS, DOMAIN, OPT_PRESETS
from .entity import InkbirdEntity
from .presets import is_valid, join_lines, parse_presets, preset_lines

PARALLEL_UPDATES = 0  # data comes from the coordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: InkbirdConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([PresetsTodo(entry.runtime_data)])


class PresetsTodo(InkbirdEntity, TodoListEntity):
    """One preset per item, "Name: pit / core" in °C. Ticked off = switched off."""

    _attr_translation_key = "presets"
    _attr_supported_features = (
        TodoListEntityFeature.CREATE_TODO_ITEM
        | TodoListEntityFeature.UPDATE_TODO_ITEM
        | TodoListEntityFeature.DELETE_TODO_ITEM
        | TodoListEntityFeature.MOVE_TODO_ITEM
    )

    def __init__(self, rt: InkbirdRuntime) -> None:
        super().__init__(rt, "presets")

    @property
    def available(self) -> bool:
        return True

    def _lines(self) -> list[tuple[str, bool]]:
        return preset_lines(self.runtime.entry.options.get(OPT_PRESETS, DEFAULT_PRESETS))

    @property
    def todo_items(self) -> list[TodoItem]:
        return [
            TodoItem(
                summary=text,
                uid=str(i),
                status=TodoItemStatus.NEEDS_ACTION if on else TodoItemStatus.COMPLETED,
            )
            for i, (text, on) in enumerate(self._lines())
        ]

    def _save(self, lines: list[tuple[str, bool]]) -> None:
        text = join_lines(lines)
        if not parse_presets(text):
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="last_preset")
        self.runtime.update_options(self.hass, **{OPT_PRESETS: text})

    @staticmethod
    def _check(summary: str | None) -> str:
        line = (summary or "").strip()
        if not is_valid(line):
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="invalid_preset")
        return line

    async def async_create_todo_item(self, item: TodoItem) -> None:
        self._save([*self._lines(), (self._check(item.summary), True)])

    async def async_update_todo_item(self, item: TodoItem) -> None:
        lines = self._lines()
        i = int(item.uid or -1)
        if not 0 <= i < len(lines):
            return
        lines[i] = (self._check(item.summary), item.status != TodoItemStatus.COMPLETED)
        self._save(lines)

    async def async_delete_todo_items(self, uids: list[str]) -> None:
        drop = {int(u) for u in uids}
        self._save([line for i, line in enumerate(self._lines()) if i not in drop])

    async def async_move_todo_item(self, uid: str, previous_uid: str | None = None) -> None:
        lines = self._lines()
        line = lines.pop(int(uid))
        if previous_uid is None:
            lines.insert(0, line)
        else:
            # right after previous_uid, counted in the list without the moved line
            prev = int(previous_uid)
            lines.insert(prev - (prev > int(uid)) + 1, line)
        self._save(lines)
