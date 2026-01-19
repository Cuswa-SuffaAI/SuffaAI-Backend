from flask import Blueprint, jsonify
import os, sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "../..")))
from config import CHAT_MODELS, AGENTS

routes = Blueprint('routes', __name__)

@routes.route('/api/models', methods=['GET'])
def get_models():
    return jsonify(CHAT_MODELS)

@routes.route('/api/agents', methods=['GET'])
def get_agents():
    return jsonify(AGENTS)
