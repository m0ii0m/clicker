import time
from flask import Blueprint, current_app, g, jsonify, request
from config import DEFAULT_STATE
from services.limiter import limiter
from services.redis_service import redis_service
from services.validation import clean_state, is_valid_user_id

game_bp = Blueprint('game', __name__)


def _get_user_id():
    user_id = request.headers.get('X-User-ID')
    if not user_id:
        return None, (jsonify({"error": "User ID missing"}), 400)
    if not is_valid_user_id(user_id):
        return None, (jsonify({"error": "Invalid user ID"}), 400)
    return user_id, None


def _limit(name):
    return current_app.config['RATE_LIMITS'][name]


def _is_new_save():
    if 'is_new_save' not in g:
        user_id = request.headers.get('X-User-ID')
        g.is_new_save = is_valid_user_id(user_id) and not redis_service.exists(user_id)
    return g.is_new_save


def _log_global_breach(request_limit):
    current_app.logger.warning("Limite globale de nouvelles sauvegardes atteinte (%s)", request_limit.limit)


@game_bp.route('/api/state', methods=['GET'])
@limiter.limit(lambda: _limit('state'))
def get_state():
    user_id, error = _get_user_id()
    if error:
        return error

    state = redis_service.get_game(user_id)

    last_saved = state.pop('last_saved', None)
    if last_saved is not None:
        state['offline_seconds'] = max(0, time.time() - last_saved)

    return jsonify(state)


@game_bp.route('/api/save', methods=['POST'])
@limiter.limit(lambda: _limit('save'))
@limiter.shared_limit(lambda: _limit('new_save'), scope='new_save', exempt_when=lambda: not _is_new_save())
@limiter.shared_limit(lambda: _limit('new_save_global'), scope='new_save_global',
                      key_func=lambda: 'global',
                      exempt_when=lambda: not _is_new_save(),
                      deduct_when=lambda response: response.status_code == 200,
                      on_breach=_log_global_breach)
def save_state():
    user_id, error = _get_user_id()
    if error:
        return error

    try:
        state = clean_state(request.get_json(silent=True))
    except ValueError as e:
        return jsonify({"error": f"Invalid game state: {e}"}), 400

    max_keys = current_app.config['MAX_DB_KEYS']
    if _is_new_save() and redis_service.count() >= max_keys:
        current_app.logger.warning("Redis plein (%s clés) : nouvelle sauvegarde refusée", max_keys)
        return jsonify({"error": "Storage unavailable"}), 503

    redis_service.save_game(user_id, state)
    return jsonify({"status": "success", "state": state})


@game_bp.route('/api/reset', methods=['DELETE'])
@limiter.limit(lambda: _limit('reset'))
def reset_state():
    user_id, error = _get_user_id()
    if error:
        return error

    redis_service.delete_game(user_id)
    return jsonify(DEFAULT_STATE)
