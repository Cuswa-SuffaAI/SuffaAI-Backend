import os
import logging
from flask import Flask, jsonify, request
from flask_cors import CORS
from api.routes import routes
from api.chat_routes import chat_routes
from api.hadith_routes import hadith_routes
import threading

# Configure logging BEFORE Flask app initialization
logging.basicConfig(
    level=logging.DEBUG,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler()]
)

logger = logging.getLogger(__name__)

app = Flask(__name__)
app.logger.setLevel(logging.DEBUG)
app.register_blueprint(routes)
app.register_blueprint(chat_routes)
app.register_blueprint(hadith_routes)

# Pre-load embedding model in background so Flask starts immediately
def _preload_embedding_model():
    try:
        logger.info("Pre-loading embedding model in background...")
        from common.embeddings import EmbeddingGenerator
        EmbeddingGenerator()
        logger.info("Embedding model loaded successfully.")
    except Exception as e:
        logger.warning(f"Failed to pre-load embedding model: {e}")

threading.Thread(target=_preload_embedding_model, daemon=True).start()

CORS(app) 
chat_history = []

@app.route('/')
def home():
    return "Hello from Flask Backend!"

# TODO to be reviewed
@app.route('/api/history', methods=['GET'])
def get_history():
    return jsonify({'history': chat_history})

@app.route('/api/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({'error': 'No file part'}), 400
    
    file = request.files['file']
    user_message = request.form.get('message', '') # Get accompanying message
    ai_provider = request.form.get('ai_provider', 'default_provider') # Get selected provider

    if file.filename == '':
        return jsonify({'error': 'No selected file'}), 400
    
    if file:
        print(f"Received file: {file.filename} with message: '{user_message}' for AI provider: {ai_provider}")
        ai_response = f"File '{file.filename}' received and processed by {ai_provider}. Your message was: '{user_message}'"
        return jsonify({'message': ai_response, 'filename': file.filename})

    return jsonify({'error': 'File processing failed'}), 500


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5001)