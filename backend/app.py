from flask import Flask, jsonify
from redis.exceptions import RedisError
from werkzeug.middleware.proxy_fix import ProxyFix
from config import MAX_CONTENT_LENGTH, MAX_DB_KEYS, PROXY_COUNT, RATE_LIMITS, REDIS_HOST, REDIS_PORT
from routes.game import game_bp
from services.limiter import limiter


def create_app(test_config=None):
    app = Flask(__name__)
    app.config['MAX_CONTENT_LENGTH'] = MAX_CONTENT_LENGTH
    app.config['RATELIMIT_STORAGE_URI'] = f"redis://{REDIS_HOST}:{REDIS_PORT}/1"
    app.config['PROXY_COUNT'] = PROXY_COUNT
    app.config['RATE_LIMITS'] = RATE_LIMITS
    app.config['MAX_DB_KEYS'] = MAX_DB_KEYS
    app.config['RATELIMIT_ENABLED'] = True
    if test_config:
        app.config.update(test_config)

    if app.config['PROXY_COUNT'] > 0:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=app.config['PROXY_COUNT'])

    limiter.init_app(app)
    app.register_blueprint(game_bp)

    @app.errorhandler(413)
    def payload_too_large(_):
        return jsonify({"error": "Payload too large"}), 413

    @app.errorhandler(429)
    def too_many_requests(_):
        return jsonify({"error": "Too many requests"}), 429

    @app.errorhandler(RedisError)
    def storage_unavailable(e):
        app.logger.error("Erreur Redis : %s", e)
        return jsonify({"error": "Storage unavailable"}), 503

    return app


if __name__ == '__main__':
    app = create_app()
    app.run(host='0.0.0.0', port=5000)
