import os
import traceback
from flask import Flask, request, jsonify
from game_engine import logger
from page_routes import page_bp
from game_routes import game_bp

app = Flask(__name__)

app.register_blueprint(page_bp)
app.register_blueprint(game_bp)


@app.errorhandler(404)
def handle_404(e):
    logger.warning(f"404 Not Found: {request.path}")
    return jsonify({'error': f'Route {request.path} not found'}), 404


@app.errorhandler(Exception)
def handle_exception(e):
    err_trace = traceback.format_exc()
    logger.error(f"Server Error: {err_trace}")
    return jsonify({'error': str(e), 'trace': err_trace}), 500


if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)
