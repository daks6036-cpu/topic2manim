from flask import Flask, render_template, request, jsonify, send_from_directory
from flask_cors import CORS
import os
import sys
from pathlib import Path

# Add parent directory to path to enable imports
sys.path.insert(0, str(Path(__file__).parent))

from video_generator import start_video_generation, get_job_status
from llm_providers import get_config_state, setup_llm_client

# Get absolute path to frontend directory
FRONTEND_DIR = Path(__file__).parent / 'frontend'

app = Flask(__name__, 
            static_folder=str(FRONTEND_DIR),
            static_url_path='/static')
CORS(app)

# Ensure media directory exists (at project root level)
PROJECT_ROOT = Path(__file__).parent.parent
MEDIA_DIR = PROJECT_ROOT / 'media'
os.makedirs(MEDIA_DIR, exist_ok=True)


@app.route('/')
def index():
    """Serve the main HTML page"""
    return send_from_directory(FRONTEND_DIR, 'index.html')


ENV_KEYS = ['TTS_MODEL', 'VOICE']


def _read_env_file(env_path):
    """Read KEY=VALUE pairs from a .env file, preserving comment lines"""
    lines = []
    if env_path.exists():
        lines = env_path.read_text(encoding='utf-8').splitlines()
    values = {}
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith('#') and '=' in stripped:
            key, _, value = stripped.partition('=')
            values[key.strip()] = value.strip()
    return lines, values


def _write_env_file(env_path, lines, values):
    """Rewrite .env with updated values, keeping original comments/order"""
    out = []
    seen = set()
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith('#') and '=' in stripped:
            key = stripped.split('=', 1)[0].strip()
            if key in values:
                out.append(f"{key}={values[key]}")
                seen.add(key)
                continue
        out.append(line)
    for key, value in values.items():
        if key not in seen:
            out.append(f"{key}={value}")
    env_path.write_text('\n'.join(out) + '\n', encoding='utf-8')


@app.route('/api/config', methods=['GET'])
def get_config():
    """Report which providers/models are configured (never returns secrets)"""
    return jsonify(get_config_state())


@app.route('/api/config', methods=['POST'])
def set_config():
    """Update API keys / models: persisted to .env and applied to this process.

    Semantics:
      *_API_KEY fields: empty/missing value -> keep existing key (never cleared
      accidentally); a non-empty value sets/updates the key.
      *_MODEL, TTS_MODEL, VOICE: value -> set; empty value -> clear override
      (provider falls back to its default model).
    """
    try:
        from llm_providers import KEY_ENVS, MODEL_ENVS
        data = request.get_json() or {}
        env_path = PROJECT_ROOT / '.env'
        lines, values = _read_env_file(env_path)

        updated, cleared = [], []
        for key, raw in data.items():
            key = str(key).strip()
            value = str(raw or '').strip()
            if key in KEY_ENVS:
                # API keys: only set when a non-empty value is provided
                if value:
                    values[key] = value
                    os.environ[key] = value
                    updated.append(key)
            elif key in MODEL_ENVS or key in ENV_KEYS:
                if value:
                    values[key] = value
                    os.environ[key] = value
                    updated.append(key)
                else:
                    values.pop(key, None)
                    os.environ.pop(key, None)
                    cleared.append(key)
            # unknown keys are ignored

        _write_env_file(env_path, lines, values)

        return jsonify({
            'status': 'ok',
            'updated': updated,
            'cleared': cleared,
            **{k: v for k, v in get_config_state().items()
               if k in ('providers', 'tts_available')},
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/generate', methods=['POST'])
def generate_video():
    """Start video generation"""
    try:
        data = request.get_json()
        
        topic = data.get('topic')
        if not topic:
            return jsonify({'error': 'Topic is required'}), 400
        
        llm_provider = data.get('llm_provider', 'auto')
        enable_tts = data.get('enable_tts', True)
        
        # Fail fast if the requested provider has no API key configured
        # (the background thread would otherwise queue a doomed job)
        setup_llm_client(llm_provider)
        
        # Start video generation
        job_id = start_video_generation(topic, enable_tts, llm_provider)
        
        return jsonify({
            'job_id': job_id,
            'status': 'queued',
            'message': 'Video generation started'
        }), 202
        
    except ValueError as e:
        # e.g. no API key configured for the requested provider
        return jsonify({'error': str(e)}), 400
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/api/progress/<job_id>', methods=['GET'])
def get_progress(job_id):
    """Get video generation progress"""
    job = get_job_status(job_id)
    
    if not job:
        return jsonify({'error': 'Job not found'}), 404
    
    return jsonify(job)


@app.route('/media/<path:filename>')
def serve_media(filename):
    """Serve generated media files"""
    return send_from_directory(MEDIA_DIR, filename)


@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'service': 'Topic2Manim API'
    })


if __name__ == '__main__':
    port = int(os.getenv('PORT', '5000'))
    print("=" * 80)
    print("Topic2Manim Server")
    print("=" * 80)
    print("Starting Flask server...")
    print(f"Access the web interface at: http://localhost:{port}")
    print("=" * 80)
    print("\nNOTE: Auto-reload is disabled to prevent job state loss during video generation")
    print("      Restart the server manually if you make code changes.\n")
    
    app.run(
        host='0.0.0.0',
        port=port,
        debug=False,
        use_reloader=False,  # Disable auto-reload to prevent losing job state
        threaded=True
    )
