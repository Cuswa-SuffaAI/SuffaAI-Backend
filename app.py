import os
from flask import Flask, jsonify, request
from flask_cors import CORS 
from api.routes import routes
from api.chat_routes import chat_routes
from api.test_routes import test_routes
import common.parsers.dummy_demo_data
import common.vectorstore
import threading

app = Flask(__name__)
app.register_blueprint(routes)
app.register_blueprint(chat_routes)
app.register_blueprint(test_routes)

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

def start_fetch_and_store():
    common.parsers.dummy_demo_data.demo_setup()
    common.vectorstore.fetch_and_store()
    #pass

if __name__ == '__main__':
    # if os.environ.get('WERKZEUG_RUN_MAIN') == 'true':
    #     threading.Thread(target=start_fetch_and_store, daemon=True).start()
    app.run(debug=True, host='0.0.0.0', port=5001)