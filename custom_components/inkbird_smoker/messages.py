"""Alert texts, in the language Home Assistant is set to (English as fallback)."""

from __future__ import annotations

from typing import Any

TEXTS: dict[str, dict[str, str]] = {
    "en": {
        "near_title": "⏳ Probe {n} almost done",
        "near_msg": "{temp} °C, target {target} °C",
        "near_eta": ", expected done at {eta}",
        "done_title": "🔥 Probe {n} is done!",
        "done_msg": "{temp} °C – target {target} °C reached.",
        "stall_title": "🐢 Probe {n} is in the stall",
        "stall_msg": "{temp} °C and hardly rising for 30 min (since {since}). Time to wrap?",
        "stall_end_title": "📈 Probe {n} out of the stall",
        "stall_end_msg": "{temp} °C and rising again. Stall took {minutes} min.",
        "pit_title": "⚠️ Pit temperature off target",
        "pit_msg": "Pit {temp} °C, target {target} °C",
        "offline_title": "📡 Inkbird offline",
        "offline_msg": "The controller has been unreachable for {minutes} minutes.",
        "cook_title": "📒 Cook finished",
        "cook_lid": "lid opened {count}×",
        "seen": "Seen",
        "pit": "Pit",
        "ble_auto": "Find it by its Bluetooth name",
        "wireless": "wireless",
        "probes": "probes",
        "tested": "✅ tested",
        "experimental": "🧪 experimental",
    },
    "nl": {
        "near_title": "⏳ Probe {n} bijna klaar",
        "near_msg": "{temp} °C, doel {target} °C",
        "near_eta": ", verwacht klaar om {eta}",
        "done_title": "🔥 Probe {n} is klaar!",
        "done_msg": "{temp} °C – doel {target} °C bereikt.",
        "stall_title": "🐢 Probe {n} zit in de stall",
        "stall_msg": "{temp} °C en al 30 min nauwelijks stijgend (sinds {since}). Tijd om in te pakken?",
        "stall_end_title": "📈 Probe {n} uit de stall",
        "stall_end_msg": "{temp} °C en stijgt weer. De stall duurde {minutes} min.",
        "pit_title": "⚠️ Grilltemperatuur wijkt af",
        "pit_msg": "Grill {temp} °C, doel {target} °C",
        "offline_title": "📡 Inkbird offline",
        "offline_msg": "De controller is al {minutes} minuten niet bereikbaar.",
        "cook_title": "📒 Cook klaar",
        "cook_lid": "deksel {count}× open",
        "seen": "Gezien",
        "pit": "Grill",
        "ble_auto": "Zoeken op Bluetooth-naam",
        "wireless": "draadloos",
        "probes": "probes",
        "tested": "✅ getest",
        "experimental": "🧪 experimenteel",
    },
    "de": {
        "near_title": "⏳ Fühler {n} fast fertig",
        "near_msg": "{temp} °C, Ziel {target} °C",
        "near_eta": ", voraussichtlich fertig um {eta}",
        "done_title": "🔥 Fühler {n} ist fertig!",
        "done_msg": "{temp} °C – Ziel {target} °C erreicht.",
        "stall_title": "🐢 Fühler {n} ist im Stall",
        "stall_msg": "{temp} °C und seit 30 min kaum gestiegen (seit {since}). Zeit zum Einwickeln?",
        "stall_end_title": "📈 Fühler {n} aus dem Stall",
        "stall_end_msg": "{temp} °C und steigt wieder. Der Stall dauerte {minutes} min.",
        "pit_title": "⚠️ Garraumtemperatur weicht ab",
        "pit_msg": "Garraum {temp} °C, Ziel {target} °C",
        "offline_title": "📡 Inkbird offline",
        "offline_msg": "Der Controller ist seit {minutes} Minuten nicht erreichbar.",
        "cook_title": "📒 Grillen beendet",
        "cook_lid": "Deckel {count}× geöffnet",
        "seen": "Gesehen",
        "pit": "Garraum",
        "ble_auto": "Über den Bluetooth-Namen finden",
        "wireless": "kabellos",
        "probes": "Fühler",
        "tested": "✅ getestet",
        "experimental": "🧪 experimentell",
    },
    "fr": {
        "near_title": "⏳ Sonde {n} presque prête",
        "near_msg": "{temp} °C, cible {target} °C",
        "near_eta": ", prête vers {eta}",
        "done_title": "🔥 La sonde {n} est prête !",
        "done_msg": "{temp} °C – cible de {target} °C atteinte.",
        "stall_title": "🐢 La sonde {n} est dans le stall",
        "stall_msg": "{temp} °C et presque plus de montée depuis 30 min (depuis {since}). L'heure d'emballer ?",
        "stall_end_title": "📈 La sonde {n} sort du stall",
        "stall_end_msg": "{temp} °C et ça remonte. Le stall a duré {minutes} min.",
        "pit_title": "⚠️ Température de l'enceinte hors consigne",
        "pit_msg": "Enceinte {temp} °C, consigne {target} °C",
        "offline_title": "📡 Inkbird hors ligne",
        "offline_msg": "Le contrôleur est injoignable depuis {minutes} minutes.",
        "cook_title": "📒 Cuisson terminée",
        "cook_lid": "couvercle ouvert {count}×",
        "seen": "Vu",
        "pit": "Enceinte",
        "ble_auto": "Le trouver par son nom Bluetooth",
        "wireless": "sans fil",
        "probes": "sondes",
        "tested": "✅ testé",
        "experimental": "🧪 expérimental",
    },
}


def text(language: str | None, key: str, **values: Any) -> str:
    """Text for `key` in `language` (e.g. "nl", "nl-NL"), English if not translated."""
    lang = (language or "en").split("-")[0].lower()
    table = TEXTS.get(lang, TEXTS["en"])
    return table.get(key, TEXTS["en"][key]).format(**values)


def model_label(language: str | None, model: Any) -> str:
    """Short one-line label: "ISC-029BW · Bluetooth + Wi-Fi · 4 probes (2 wireless) · ✅ tested"."""
    conn = "Bluetooth + Wi-Fi" if model.wifi else "Bluetooth"
    probes = f"{model.meat_probes} {text(language, 'probes')}"
    if model.wireless:
        probes += f" ({len(model.wireless)} {text(language, 'wireless')})"
    status = text(language, "experimental" if model.experimental else "tested")
    return f"{model.name} · {conn} · {probes} · {status}"
