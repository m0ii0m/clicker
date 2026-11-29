from flask import Flask, jsonify
from config import MAX_CONTENT_LENGTH
from routes.game import game_bp


def create_app():
    app = Flask(__name__)
    app.config['MAX_CONTENT_LENGTH'] = MAX_CONTENT_LENGTH
    app.register_blueprint(game_bp)

    @app.errorhandler(413)
    def payload_too_large(_):
        return jsonify({"error": "Payload too large"}), 413

    return app


if __name__ == '__main__':
    app = create_app()
    app.run(host='0.0.0.0', port=5000)