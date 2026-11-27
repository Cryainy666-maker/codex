"""Explicit simultaneous voices remain one source and one timed speech row."""

def voice_ids(speech):
    values = speech.get("voice_ids") if "voice_ids" in speech else [speech.get("voice_id")]
    return values if isinstance(values, list) else []

def speaker_ids(unit):
    values = unit.get("speakers", [unit.get("speaker")])
    return values if isinstance(values, list) else []

def valid_binding(unit, speech, routes):
    identities = speaker_ids(unit)
    ids = voice_ids(speech)
    if not isinstance(identities, list) or not isinstance(ids, list):
        return False
    if not all(isinstance(x, str) and x for x in identities + ids):
        return False
    if len(identities) != len(ids) or len(set(identities)) != len(identities) or len(set(ids)) != len(ids):
        return False
    if 'speakers' in unit:
        if len(identities) < 2 or 'voice_ids' not in speech or 'voice_id' in speech:
            return False
    elif len(ids) != 1 or 'voice_id' not in speech or 'voice_ids' in speech:
        return False
    return all(isinstance(routes.get(vid), dict) and routes[vid].get('entity_id') == who
               and isinstance(routes[vid].get('modes'), list)
               and unit.get('type') in routes[vid]['modes'] for who, vid in zip(identities, ids))
