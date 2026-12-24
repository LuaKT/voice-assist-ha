"""What the Dot gets to know about this home, and what it may do in it.

Both follow the Expose page. What is not exposed to Assist is not sent, and
cannot be controlled either, whatever the other end of the link asks for. The
same goes for the entities of the Dot itself, which belong to the config entry
`own`. It has its own volume and timers, and needs no way round to them.
"""

import asyncio
import logging
from typing import Any

from homeassistant.components.homeassistant.exposed_entities import async_should_expose
from homeassistant.const import ENTITY_MATCH_ALL
from homeassistant.core import Context, HomeAssistant, State, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import (
    area_registry as ar,
    device_registry as dr,
    entity_registry as er,
    floor_registry as fr,
    intent,
)
from homeassistant.helpers.json import json_dumps
from homeassistant.helpers.service import async_get_all_descriptions
from homeassistant.helpers.translation import async_get_translations

from .const import ASSISTANT, LINE

_LOGGER = logging.getLogger(__name__)

COMMON = ("device_class", "supported_features", "unit_of_measurement")
# Only what the Dot uses. The rest can be large, and changes often.
ATTRIBUTES = {
    "light": (
        "supported_color_modes", "color_mode", "brightness", "color_temp_kelvin", "rgb_color",
        "min_color_temp_kelvin", "max_color_temp_kelvin", "effect", "effect_list",
    ),
    "climate": (
        "hvac_modes", "preset_modes", "fan_modes", "swing_modes", "hvac_action", "preset_mode",
        "temperature", "target_temp_low", "target_temp_high", "current_temperature",
        "current_humidity", "min_temp", "max_temp",
    ),
    "water_heater": (
        "operation_list", "temperature", "current_temperature", "min_temp", "max_temp",
    ),
    "fan": ("percentage", "preset_mode", "preset_modes"),
    "cover": ("current_position",),
    "valve": ("current_position",),
    "media_player": (
        "source", "source_list", "sound_mode_list", "volume_level", "is_volume_muted",
        "media_title", "media_artist",
    ),
    "humidifier": ("available_modes", "humidity", "current_humidity"),
    "vacuum": ("fan_speed_list", "battery_level"),
    "lawn_mower": ("battery_level",),
    "number": ("min", "max", "step"),
    "input_number": ("min", "max", "step"),
    "select": ("options",),
    "input_select": ("options",),
    # The answer with a forecast has no units, so they come from here.
    "weather": (
        "temperature", "humidity", "wind_speed",
        "temperature_unit", "wind_speed_unit", "precipitation_unit",
    ),
    "calendar": ("message",),
}
SWITCHING = ("turn_on", "turn_off", "toggle")
# These choose targets, which the Dot names on its own and are checked.
TARGETS = {"entity_id", "device_id", "area_id", "floor_id", "label_id"}
# In bytes. What is cut is sent as text, where escapes can double it.
MOST_DATA = 30_000


def _small(value: Any) -> Any:
    if isinstance(value, str):
        return value[:200]
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_small(v) for v in list(value)[:150]]
    return value


def attributes(state: State) -> dict[str, Any]:
    names = COMMON + ATTRIBUTES.get(state.domain, ())
    kept = {n: _small(state.attributes[n]) for n in names if state.attributes.get(n) is not None}
    # A group reports its members under this name.
    members = state.attributes.get("entity_id")
    if isinstance(members, (list, tuple)):
        kept["members"] = _small(members)
    return kept


def exposed(hass: HomeAssistant, own: str, entity_id: str) -> bool:
    entry = er.async_get(hass).async_get(entity_id)
    if entry and entry.config_entry_id == own:
        return False
    return async_should_expose(hass, ASSISTANT, entity_id)


def _line(state: State, message: dict[str, Any]) -> str | None:
    """None if the Dot could not take it. Attributes come from other
    integrations, and one that makes no sense must not end the link."""
    try:
        line = json_dumps(message)
    except (TypeError, ValueError) as error:
        _LOGGER.warning("%s has attributes that cannot be sent to the Dot: %s", state.entity_id, error)
        return None
    if len(line.encode()) > LINE:
        _LOGGER.warning("%s has too many attributes for the Dot", state.entity_id)
        return None
    return line


def update(state: State) -> str | None:
    return _line(state, {
        "type": "state", "id": state.entity_id, "state": state.state[:200], "attrs": attributes(state),
    })


def _names(*names: str | None) -> list[str]:
    """In this order, each once, whatever its case."""
    kept = {}
    for name in names:
        if name and (name := name.strip()[:100]):
            kept.setdefault(name.casefold(), name)
    return list(kept.values())


def describe(hass: HomeAssistant, state: State) -> dict[str, Any]:
    entry = er.async_get(hass).async_get(state.entity_id)
    area = entry.area_id if entry else None
    if entry and area is None and entry.device_id:
        device = dr.async_get(hass).async_get(entry.device_id)
        area = dr.async_get_effective_area_id(hass, device) if device else None
    # The names that Assist goes by. The user can take the usual one out.
    names = intent.async_get_entity_aliases(hass, entry, state=state, allow_empty=False)
    return {
        "type": "device", "id": state.entity_id,
        "names": _names(*names) or [state.entity_id], "area": area,
        "state": state.state[:200], "attrs": attributes(state),
    }


def everything(hass: HomeAssistant, own: str) -> tuple[list[str], set[str]]:
    """The whole list as lines, and the entities in it."""
    lines = ['{"type":"begin"}']
    lines += [
        json_dumps({"type": "floor", "id": f.floor_id, "names": _names(f.name, *sorted(f.aliases)),
                    "level": f.level})
        for f in fr.async_get(hass).async_list_floors()
    ]
    lines += [
        json_dumps({"type": "area", "id": a.id, "names": _names(a.name, *sorted(a.aliases)),
                    "floor": a.floor_id})
        for a in ar.async_get(hass).async_list_areas()
    ]
    known = set()
    for state in hass.states.async_all():
        if not exposed(hass, own, state.entity_id):
            continue
        if line := _line(state, describe(hass, state)):
            known.add(state.entity_id)
            lines.append(line)
    lines.append('{"type":"ready"}')
    return lines, known


def _hidden(hass: HomeAssistant, own: str, value: Any) -> str | None:
    """An entity named inside an action's data that is not exposed."""
    if isinstance(value, dict):
        value = [*value.keys(), *value.values()]
    if isinstance(value, (list, tuple)):
        return next((h for v in value if (h := _hidden(hass, own, v))), None)
    if not isinstance(value, str):
        return None
    # Home Assistant also takes several in one text.
    ids = (part.strip() for part in value.lower().split(","))
    return next((i for i in ids if hass.states.get(i) and not exposed(hass, own, i)), None)


def _everyone(fields: dict[str, Any], data: dict[str, Any]) -> str | None:
    """A field for entities that says "all", which are not only the exposed ones."""
    for name, field in _flat(fields):
        value = data.get(name)
        if isinstance(value, str) and value.strip().lower() == ENTITY_MATCH_ALL:
            if "entity" in (field.get("selector") or {}):
                return name
    return None


def _targets(hass: HomeAssistant, action: dict[str, Any], state: State) -> bool:
    """Whether an action is one for this device."""
    if (target := action.get("target")) is None:
        return False
    filters = (target or {}).get("entity") or []
    if isinstance(filters, dict):
        filters = [filters]
    return not filters or any(_fits(f, state) for f in filters)


def _fits(wanted: dict[str, Any], state: State) -> bool:
    domains = wanted.get("domain") or []
    if isinstance(domains, str):
        domains = [domains]
    if domains and state.domain not in domains:
        return False
    return _able(wanted, state)


def _able(wanted: dict[str, Any], state: State) -> bool:
    has = state.attributes.get("supported_features") or 0
    features = [f for f in wanted.get("supported_features") or [] if isinstance(f, int)]
    return not features or any(has & f == f for f in features)


async def run(hass: HomeAssistant, own: str, step: dict[str, Any]) -> Any:
    """One action on some exposed entities. Returns what it answers with."""
    domain, service, ids = step["domain"], step["service"], step["ids"]
    data = step.get("data") or {}
    if not ids or not isinstance(ids, list):
        raise HomeAssistantError("no device was named")
    for entity_id in ids:
        if not (state := hass.states.get(entity_id)) or not exposed(hass, own, entity_id):
            raise HomeAssistantError("that device is not exposed to Assist")
        if domain != state.domain and not (domain == "homeassistant" and service in SWITCHING):
            raise HomeAssistantError(f"{domain} has no actions for {state.name}")
    if TARGETS & data.keys():
        raise HomeAssistantError("a device cannot be given as a field")
    if hidden := _hidden(hass, own, data):
        raise HomeAssistantError(f"{hidden} is not exposed to Assist")
    if not hass.services.has_service(domain, service):
        raise HomeAssistantError(f"there is no action {domain}.{service}")
    described = (await async_get_all_descriptions(hass)).get(domain, {}).get(service, {})
    if "target" not in described:
        # Such as reloading every script. It would not be about this device.
        raise HomeAssistantError(f"{domain}.{service} is not for one device")
    if name := _everyone(described.get("fields") or {}, data):
        raise HomeAssistantError(f"{name} has to name each device")
    answers = hass.services.supports_response(domain, service) is not SupportsResponse.NONE
    answer = await hass.services.async_call(
        domain, service, {**data, "entity_id": ids},
        blocking=True, context=Context(), return_response=answers,
    )
    if isinstance(answer, dict) and set(answer) == set(ids) and len(ids) == 1:
        return answer[ids[0]]
    return answer


async def run_all(hass: HomeAssistant, own: str, steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Run them together. One that fails does not stop the others."""
    results = await asyncio.gather(*(run(hass, own, s) for s in steps), return_exceptions=True)
    failed = [r for r in results if isinstance(r, BaseException)]
    for error in failed:
        if not isinstance(error, HomeAssistantError):
            _LOGGER.warning("An action from the Dot failed: %r", error)
    if failed:
        why = "; ".join(dict.fromkeys(str(e) or type(e).__name__ for e in failed))
        return {"ok": False, "error": why[:500]}
    data = [r for r in results if r]
    return {"ok": True, "data": _cut(data[0] if len(data) == 1 else data or None)}


def _cut(data: Any) -> Any:
    text = json_dumps(data).encode()
    return data if len(text) <= MOST_DATA else text[:MOST_DATA].decode(errors="ignore")


async def actions(hass: HomeAssistant, own: str, entity_id: str) -> dict[str, Any]:
    """What can be done with one device, in as few words as will do."""
    if not (state := hass.states.get(entity_id)) or not exposed(hass, own, entity_id):
        return {"ok": False, "error": "that device is not exposed to Assist"}
    domain = state.domain
    described = (await async_get_all_descriptions(hass)).get(domain, {})
    texts = await async_get_translations(hass, "en", "services", [domain])
    out = []
    for service, action in described.items():
        if not _targets(hass, action, state):
            continue
        start = f"component.{domain}.services.{service}"
        about = texts.get(f"{start}.description") or action.get("description") or ""
        entry: dict[str, Any] = {"name": service, "does": about[:120]}
        fields = []
        for name, field in _flat(action.get("fields") or {}):
            if not _able(field.get("filter") or {}, state):
                continue
            item: dict[str, Any] = {"name": name}
            if text := texts.get(f"{start}.fields.{name}.description") or field.get("description"):
                item["about"] = text[:100]
            if field.get("required"):
                item["required"] = True
            options = ((field.get("selector") or {}).get("select") or {}).get("options") or []
            if options:
                item["options"] = [o.get("value") if isinstance(o, dict) else o for o in options[:20]]
            elif (example := field.get("example")) is not None:
                item["example"] = str(example)[:60]
            fields.append(item)
        if fields:
            entry["fields"] = fields
        out.append(entry)
    return {"ok": True, "data": _cut(out)}


def _flat(fields: dict[str, Any]) -> list[tuple[str, dict[str, Any]]]:
    """Some fields are folded away under a heading of their own."""
    out = []
    for name, field in fields.items():
        if isinstance(field, dict) and isinstance(field.get("fields"), dict):
            out += _flat(field["fields"])
        else:
            out.append((name, field or {}))
    return out
