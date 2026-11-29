import math
import re

# Identifiants d'upgrades et de bonus (ex: "zone", "boost_usine")
GAME_ID_PATTERN = re.compile(r'[a-z0-9_]{1,64}')

# Identifiant joueur (anciens IDs "user_xxxxxxxxx" et nouveaux IDs hexadécimaux)
USER_ID_PATTERN = re.compile(r'[A-Za-z0-9_-]{1,64}')

MAX_UPGRADE_TYPES = 50
MAX_UPGRADE_COUNT = 1_000_000
MAX_BONUSES = 100


def _is_number(value):
    # bool est une sous-classe de int en Python : on l'exclut explicitement
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_valid_user_id(user_id):
    return bool(user_id) and USER_ID_PATTERN.fullmatch(user_id) is not None


def clean_state(data):
    """Vérifie la forme d'un état de jeu envoyé par le client.

    Renvoie un état ne contenant que les champs connus, ou lève ValueError.
    Ne vérifie pas la cohérence avec les règles du jeu (coûts, gains).
    """
    if not isinstance(data, dict):
        raise ValueError("game state must be an object")

    trombones = data.get('trombones', 0)
    if not _is_number(trombones) or not math.isfinite(trombones) or trombones < 0:
        raise ValueError("trombones must be a non-negative number")

    upgrades = data.get('upgrades', {})
    if not isinstance(upgrades, dict) or len(upgrades) > MAX_UPGRADE_TYPES:
        raise ValueError("invalid upgrades")
    for upgrade_id, count in upgrades.items():
        if not GAME_ID_PATTERN.fullmatch(upgrade_id):
            raise ValueError("invalid upgrade id")
        if not isinstance(count, int) or isinstance(count, bool) or not 0 <= count <= MAX_UPGRADE_COUNT:
            raise ValueError("invalid upgrade count")

    bonuses = data.get('bonuses', [])
    if not isinstance(bonuses, list) or len(bonuses) > MAX_BONUSES:
        raise ValueError("invalid bonuses")
    for bonus_id in bonuses:
        if not isinstance(bonus_id, str) or not GAME_ID_PATTERN.fullmatch(bonus_id):
            raise ValueError("invalid bonus id")

    return {
        "trombones": trombones,
        "upgrades": upgrades,
        "bonuses": list(dict.fromkeys(bonuses))  # dédoublonne en gardant l'ordre
    }
