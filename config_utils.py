import json
import os

CONFIG_DIR = 'config'


def _guild_path(guild_id):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    return os.path.join(CONFIG_DIR, f'{guild_id}.json')


def load_guild_config(guild_id):
    path = _guild_path(guild_id)
    if not os.path.exists(path):
        return {"telegram_channels": {}, "gmm": {"active": False, "channel_id": None, "month": None, "entries": []}}
    with open(path) as f:
        return json.load(f)


def save_guild_config(guild_id, data):
    path = _guild_path(guild_id)
    with open(path, 'w') as f:
        json.dump(data, f, indent=2)


def iter_all_configs():
    if not os.path.isdir(CONFIG_DIR):
        return
    for name in sorted(os.listdir(CONFIG_DIR)):
        if name.endswith('.json'):
            guild_id = name[:-5]
            try:
                int(guild_id)
            except ValueError:
                continue
            path = os.path.join(CONFIG_DIR, name)
            with open(path) as f:
                yield int(guild_id), json.load(f)
