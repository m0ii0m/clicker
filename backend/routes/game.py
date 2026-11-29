import time
from flask import Blueprint, jsonify, request
from config import DEFAULT_STATE, RATE_LIMITS
from services.limiter import limiter
from services.redis_service import redis_service
from services.validation import clean_state, is_valid_user_id

game_bp = Blueprint('game', __name__)


def _get_user_id():
    """Extrait et vérifie le X-User-ID du header.

    Renvoie (user_id, None) ou (None, réponse d'erreur).
    """
    user_id = request.headers.get('X-User-ID')
    if not user_id:
        return None, (jsonify({"error": "User ID missing"}), 400)
    if not is_valid_user_id(user_id):
        return None, (jsonify({"error": "Invalid user ID"}), 400)
    return user_id, None


@game_bp.route('/api/state', methods=['GET'])
@limiter.limit(RATE_LIMITS['state'])
def get_state():
    user_id, error = _get_user_id()
    if error:
        return error

    state = redis_service.get_game(user_id)

    # Temps écoulé depuis la dernière sauvegarde, calculé avec l'horloge du serveur
    # pour que le client puisse appliquer la production hors ligne
    last_saved = state.pop('last_saved', None)
    if last_saved is not None:
        state['offline_seconds'] = max(0, time.time() - last_saved)

    return jsonify(state)


@game_bp.route('/api/save', methods=['POST'])
@limiter.limit(RATE_LIMITS['save'])
def save_state():
    user_id, error = _get_user_id()
    if error:
        return error

    try:
        state = clean_state(request.get_json(silent=True))
    except ValueError as e:
        return jsonify({"error": f"Invalid game state: {e}"}), 400

    redis_service.save_game(user_id, state)
    return jsonify({"status": "success", "state": state})


@game_bp.route('/api/reset', methods=['DELETE'])
@limiter.limit(RATE_LIMITS['reset'])
def reset_state():
    user_id, error = _get_user_id()
    if error:
        return error

    redis_service.delete_game(user_id)
    return jsonify(DEFAULT_STATE)
