from flask import Flask, render_template, request, jsonify, send_file
from flask_socketio import SocketIO, emit
from openai import OpenAI
from groq import Groq
from anthropic import Anthropic
from dotenv import load_dotenv
import os
import sqlite3
import json
import base64
import io
import re
import subprocess
import tempfile
from datetime import datetime
from PIL import Image
import PyPDF2
from docx import Document
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import SimpleDocTemplate, Paragraph
import markdown
import requests
from bs4 import BeautifulSoup

# Gemini is optional — only imported/used if a key is configured
try:
    import google.generativeai as genai
except ImportError:
    genai = None

load_dotenv()

app = Flask(__name__, template_folder=os.path.join(os.path.dirname(__file__), 'templates'))
app.config['SECRET_KEY'] = os.getenv('SECRET_KEY', 'dev-key-change-in-production')
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size
# Enable automatic template reloading during development so UI edits appear
app.config['TEMPLATES_AUTO_RELOAD'] = True
# Ensure Jinja environment picks up changes
app.jinja_env.auto_reload = True
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0

@app.after_request
def add_no_store_headers(response):
    response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, max-age=0'
    response.headers['Pragma'] = 'no-cache'
    response.headers['Expires'] = '0'
    return response

socketio = SocketIO(app, cors_allowed_origins='*', async_mode='threading')

# Initialize AI clients
groq_client = Groq(api_key=os.getenv('GROQ_API_KEY')) if os.getenv('GROQ_API_KEY') else None
openai_client = OpenAI(api_key=os.getenv('OPENAI_API_KEY')) if os.getenv('OPENAI_API_KEY') else None
OPENAI_MODEL = os.getenv('OPENAI_MODEL', 'gpt-4o')
anthropic_client = Anthropic(api_key=os.getenv('ANTHROPIC_API_KEY')) if os.getenv('ANTHROPIC_API_KEY') else None

# Gemini client (free tier, used mainly as a vision fallback so image uploads
# don't require a paid OpenAI key)
gemini_model = None
if genai and os.getenv('GEMINI_API_KEY'):
    genai.configure(api_key=os.getenv('GEMINI_API_KEY'))
    gemini_model = genai.GenerativeModel(os.getenv('GEMINI_MODEL', 'gemini-2.5-flash'))

# Database setup
DB_PATH = os.path.join(os.path.dirname(__file__), 'chat_history.db')

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            username TEXT,
            role TEXT NOT NULL,
            content TEXT NOT NULL,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
            metadata TEXT
        )
    ''')
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS user_profiles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            preferences TEXT,
            created_at DATETIME DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

init_db()

# In-memory conversation cache for active sessions
active_sessions = {}

OPENAI_MODEL_OPTIONS = ['gpt-4o', 'gpt-4o-mini']
# 'gemini' is now a selectable model alongside 'groq' and the OpenAI options
ALL_MODEL_OPTIONS = OPENAI_MODEL_OPTIONS + ['groq', 'gemini']


def is_openai_quota_error(exc):
    if exc is None:
        return False
    message = str(exc).lower()
    if any(keyword in message for keyword in ['quota', 'rate limit', 'insufficient_quota', '429', 'rate_limit', 'quota_exceeded']):
        return True
    if hasattr(exc, 'code') and exc.code in ('insufficient_quota', 'rate_limit', 'quota_exceeded'):
        return True
    if hasattr(exc, 'status_code') and exc.status_code == 429:
        return True
    if hasattr(exc, 'error') and isinstance(exc.error, dict):
        code = exc.error.get('code')
        message = str(exc.error.get('message', '')).lower()
        if code in ('insufficient_quota', 'rate_limit', 'quota_exceeded'):
            return True
        if any(keyword in message for keyword in ['quota', 'rate limit', 'insufficient_quota', '429', 'rate_limit', 'quota_exceeded']):
            return True
    return False

@app.route('/')
def index():
    try:
        # Debug: show which template file is being used
        src = app.jinja_loader.get_source(app.jinja_env, 'index.html')
        template_path = src[1]
        print(f"Rendering template file: {template_path}")
    except Exception as _:
        template_path = 'unknown'
    return render_template('index.html')


@app.route('/debug/raw')
def debug_raw():
    try:
        path = os.path.join(os.path.dirname(__file__), 'templates', 'index.html')
        with open(path, 'r', encoding='utf-8') as f:
            data = f.read()
        return data, 200, {'Content-Type': 'text/html; charset=utf-8'}
    except Exception as e:
        return f'Error: {str(e)}', 500

@app.route('/api/upload', methods=['POST'])
def upload_file():
    if 'file' not in request.files:
        return jsonify({'error': 'No file uploaded'}), 400
    
    file = request.files['file']
    if file.filename == '':
        return jsonify({'error': 'No file selected'}), 400
    
    try:
        filename = file.filename
        file_ext = filename.rsplit('.', 1)[1].lower() if '.' in filename else ''
        
        if file_ext in ['png', 'jpg', 'jpeg', 'gif', 'webp']:
            # Process image
            image = Image.open(file)
            buffered = io.BytesIO()
            image.save(buffered, format='PNG')
            img_str = base64.b64encode(buffered.getvalue()).decode()
            return jsonify({'type': 'image', 'data': img_str, 'filename': filename})
        
        elif file_ext == 'pdf':
            # Process PDF
            pdf_reader = PyPDF2.PdfReader(file)
            text = ''
            for page in pdf_reader.pages:
                text += page.extract_text()
            return jsonify({'type': 'document', 'data': text, 'filename': filename})
        
        elif file_ext in ['txt', 'md']:
            # Process text file
            text = file.read().decode('utf-8')
            return jsonify({'type': 'document', 'data': text, 'filename': filename})
        
        elif file_ext == 'docx':
            # Process Word document
            doc = Document(file)
            text = '\n'.join([paragraph.text for paragraph in doc.paragraphs])
            return jsonify({'type': 'document', 'data': text, 'filename': filename})
        
        else:
            return jsonify({'error': 'Unsupported file type'}), 400
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/export/<format>', methods=['POST'])
def export_conversation(format):
    try:
        data = request.json
        session_id = data.get('session_id', 'default')
        messages = data.get('messages', [])
        
        if format == 'markdown':
            md_content = '# Chat Export\n\n'
            md_content += f'Exported on {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}\n\n'
            for msg in messages:
                role = msg.get('role', 'unknown')
                content = msg.get('content', '')
                md_content += f'## {role.upper()}\n\n{content}\n\n---\n\n'
            
            buffer = io.BytesIO()
            buffer.write(md_content.encode('utf-8'))
            buffer.seek(0)
            return send_file(buffer, mimetype='text/markdown', as_attachment=True, 
                           download_name=f'chat_export_{datetime.now().strftime("%Y%m%d_%H%M%S")}.md')
        
        elif format == 'pdf':
            buffer = io.BytesIO()
            doc = SimpleDocTemplate(buffer, pagesize=letter)
            styles = getSampleStyleSheet()
            story = []
            
            story.append(Paragraph(f"Chat Export - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", styles['Title']))
            story.append(Paragraph("<br/>", styles['Normal']))
            
            for msg in messages:
                role = msg.get('role', 'unknown')
                content = msg.get('content', '')
                story.append(Paragraph(f"<b>{role.upper()}:</b>", styles['Heading2']))
                story.append(Paragraph(content.replace('\n', '<br/>'), styles['Normal']))
                story.append(Paragraph("<br/>", styles['Normal']))
            
            doc.build(story)
            buffer.seek(0)
            return send_file(buffer, mimetype='application/pdf', as_attachment=True,
                           download_name=f'chat_export_{datetime.now().strftime("%Y%m%d_%H%M%S")}.pdf')
        
        else:
            return jsonify({'error': 'Unsupported format'}), 400
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@socketio.on('connect')
def handle_connect():
    print('Client connected')
    session_id = request.sid
    active_sessions[session_id] = {'conversation_history': []}
    emit('status', {'msg': 'Connected to server!', 'session_id': session_id})

@socketio.on('disconnect')
def handle_disconnect():
    print('Client disconnected')
    session_id = request.sid
    if session_id in active_sessions:
        del active_sessions[session_id]

def save_to_db(session_id, username, role, content, metadata=None):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO conversations (session_id, username, role, content, metadata)
        VALUES (?, ?, ?, ?, ?)
    ''', (session_id, username, role, content, json.dumps(metadata) if metadata else None))
    conn.commit()
    conn.close()

def get_conversation_history(session_id, limit=50):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        SELECT role, content FROM conversations 
        WHERE session_id = ? 
        ORDER BY timestamp DESC 
        LIMIT ?
    ''', (session_id, limit))
    rows = cursor.fetchall()
    conn.close()
    return [{'role': row[0], 'content': row[1]} for row in reversed(rows)]

def web_search(query):
    """Perform web search using DuckDuckGo"""
    try:
        url = f"https://duckduckgo.com/html/?q={query}"
        headers = {'User-Agent': 'Mozilla/5.0'}
        response = requests.get(url, headers=headers, timeout=10)
        soup = BeautifulSoup(response.text, 'html.parser')
        results = []
        for result in soup.find_all('a', class_='result__a', limit=5):
            results.append({
                'title': result.get_text(),
                'url': result.get('href')
            })
        return json.dumps(results[:3])
    except Exception as e:
        return json.dumps([{'error': str(e)}])

def execute_code(code):
    """Safely execute Python code"""
    try:
        # Create a temporary file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.py', delete=False) as f:
            f.write(code)
            temp_file = f.name
        
        # Execute with timeout
        result = subprocess.run(
            ['python', temp_file],
            capture_output=True,
            text=True,
            timeout=10
        )
        
        # Clean up
        os.unlink(temp_file)
        
        output = result.stdout if result.stdout else result.stderr
        return output[:2000]  # Limit output
    except subprocess.TimeoutExpired:
        os.unlink(temp_file)
        return "Execution timed out (10s limit)"
    except Exception as e:
        return f"Error: {str(e)}"


def run_gemini(session_id, user_message, image_b64=None):
    """
    Stream a response from Gemini (free tier). Used both as the primary
    handler when the user explicitly picks 'gemini' and as the automatic
    fallback for image attachments when no OpenAI key is configured.
    Emits the same ai_thinking / ai_stream / ai_complete events as the
    Groq and OpenAI paths so the frontend doesn't need to know which
    provider answered.
    """
    emit('ai_thinking', {'message': 'Using Gemini (free)...'}, broadcast=True)

    history = active_sessions[session_id]['conversation_history'][-20:]
    # Gemini's SDK wants its own role labels ('user' / 'model')
    gemini_history = []
    for msg in history[:-1]:  # everything except the message we're answering now
        role = 'model' if msg['role'] == 'assistant' else 'user'
        gemini_history.append({'role': role, 'parts': [msg['content']]})

    parts = [user_message]
    if image_b64:
        parts.append({
            'mime_type': 'image/png',
            'data': base64.b64decode(image_b64)
        })

    chat = gemini_model.start_chat(history=gemini_history)
    response = chat.send_message(parts, stream=True)

    full_response = ""
    for chunk in response:
        if chunk.text:
            full_response += chunk.text
            emit('ai_stream', {'content': chunk.text}, broadcast=True)

    active_sessions[session_id]['conversation_history'].append({
        'role': 'assistant',
        'content': full_response
    })
    save_to_db(session_id, 'AI (Gemini)', 'assistant', full_response)
    emit('ai_complete', {'message': full_response}, broadcast=True)


@socketio.on('user_message')
def handle_message(data):
    session_id = request.sid
    user_message = data.get('message', '').strip()
    username = data.get('username', 'User').strip()
    attachments = data.get('attachments', [])
    
    if not user_message and not attachments:
        return
    
    # Build message content with attachments
    full_message = user_message
    if attachments:
        for att in attachments:
            if att['type'] == 'image':
                full_message += f" [Image: {att['filename']}]"
            elif att['type'] == 'document':
                full_message += f"\n[Document: {att['filename']}]\n{att['content'][:500]}..."
    
    requested_model = (data.get('model') or 'groq').strip().lower()
    if requested_model not in ALL_MODEL_OPTIONS:
        requested_model = 'groq'

    # Update conversation history
    if session_id not in active_sessions:
        active_sessions[session_id] = {'conversation_history': []}
    
    active_sessions[session_id]['conversation_history'].append({
        'role': 'user', 
        'content': full_message
    })
    
    # Save to database
    save_to_db(session_id, username, 'user', full_message)
    
    emit('user_message', {'username': username, 'message': user_message}, broadcast=True)
    
    # Determine which backend to use.
    # Keep Groq as the default for normal chat and coding prompts.
    needs_openai = False
    needs_tools = False
    image_content = None
    
    for att in attachments:
        if att['type'] == 'image':
            image_content = att['data']
            # Prefer the free Gemini vision path; only fall back to OpenAI
            # vision if Gemini isn't configured.
            if not gemini_model:
                needs_openai = True
            break
    
    search_keywords = ['search', 'find', 'latest', 'current', 'news', 'weather', 'price', 'stock']
    code_keywords = ['calculate', 'compute', 'run', 'execute', 'python', 'code', 'math']
    message_lower = user_message.lower()
    
    if any(keyword in message_lower for keyword in search_keywords):
        needs_tools = True
        if openai_client:
            needs_openai = True

    # Coding prompts should stay on Groq by default unless the user explicitly chooses an OpenAI model.
    if any(keyword in message_lower for keyword in code_keywords):
        needs_tools = True
        needs_openai = False

    use_openai = False
    use_gemini = False

    if requested_model == 'gemini':
        if gemini_model:
            use_gemini = True
        else:
            emit('ai_message', {'message': 'Gemini API key is not configured; using Groq fallback instead.'}, broadcast=True)
    elif requested_model == 'groq':
        use_openai = False
    elif requested_model in OPENAI_MODEL_OPTIONS:
        if openai_client:
            use_openai = True
        else:
            emit('ai_message', {'message': 'OpenAI key is not configured; using Groq fallback instead.'}, broadcast=True)
            use_openai = False
    elif needs_openai and openai_client:
        use_openai = True
    elif image_content and gemini_model and not use_openai:
        # Automatic free vision fallback
        use_gemini = True

    # Pre-flight check: if the user explicitly picked an OpenAI model,
    # quickly verify there's quota before committing to that path, so a
    # dead OpenAI billing account doesn't surface a raw 429 to the chat.
    if use_openai and openai_client:
        try:
            openai_client.models.list()
        except Exception as e_preflight:
            if is_openai_quota_error(e_preflight):
                emit('ai_message', {'message': 'OpenAI quota is exhausted; switching to Groq (free) for this message.'}, broadcast=True)
                use_openai = False

    print(f"[AI ROUTE] requested_model={requested_model}, needs_openai={needs_openai}, use_openai={use_openai}, use_gemini={use_gemini}, openai_key_set={bool(openai_client)}, gemini_set={bool(gemini_model)}")

    try:
        if use_gemini:
            run_gemini(session_id, user_message, image_b64=image_content)
            return

        if use_openai and openai_client:
            chosen_model = requested_model or os.getenv('OPENAI_MODEL', 'gpt-4o')
            if chosen_model not in OPENAI_MODEL_OPTIONS:
                chosen_model = os.getenv('OPENAI_MODEL', 'gpt-4o')
            emit('ai_thinking', {'message': f'Using OpenAI model {chosen_model}...'}, broadcast=True)
            
            messages = [
                {
                    'role': 'system', 
                    'content': '''You are an advanced AI assistant with multiple capabilities:
- You can help with coding, analysis, writing, and research
- You can perform web searches when needed
- You can execute Python code for calculations
- You can analyze uploaded images and documents
- Provide detailed, helpful responses with proper formatting
- Use markdown for code blocks, lists, and emphasis
- Be conversational but thorough in your explanations'''
                }
            ]
            
            history = active_sessions[session_id]['conversation_history'][-20:]
            messages.extend(history)
            
            tools = [
                {
                    "type": "function",
                    "function": {
                        "name": "web_search",
                        "description": "Search the web for current information",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "query": {"type": "string", "description": "Search query"}
                            },
                            "required": ["query"]
                        }
                    }
                },
                {
                    "type": "function",
                    "function": {
                        "name": "execute_code",
                        "description": "Execute Python code for calculations or data analysis",
                        "parameters": {
                            "type": "object",
                            "properties": {
                                "code": {"type": "string", "description": "Python code to execute"}
                            },
                            "required": ["code"]
                        }
                    }
                }
            ]
            
            model_name = chosen_model
            
            if image_content:
                messages[-1]['content'] = [
                    {"type": "text", "text": user_message},
                    {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_content}"}}
                ]
            
            try:
                response = openai_client.chat.completions.create(
                    model=model_name,
                    messages=messages,
                    tools=tools,
                    tool_choice="auto",
                    max_tokens=2000,
                    temperature=0.7,
                    stream=True
                )
                
                full_response = ""
                tool_calls = None
                
                for chunk in response:
                    if chunk.choices[0].delta.content:
                        content = chunk.choices[0].delta.content
                        full_response += content
                        emit('ai_stream', {'content': content}, broadcast=True)
                    elif chunk.choices[0].delta.tool_calls:
                        if not tool_calls:
                            tool_calls = chunk.choices[0].delta.tool_calls
                        else:
                            tool_calls[0].function.arguments += chunk.choices[0].delta.tool_calls[0].function.arguments
            except Exception as e_openai:
                if is_openai_quota_error(e_openai) and groq_client:
                    emit('ai_thinking', {'message': 'OpenAI quota or rate limit hit; switching to Groq fallback...'}, broadcast=True)
                    messages = [
                        {
                            'role': 'system',
                            'content': '''You are a helpful and friendly AI assistant. 
- Provide clear, concise, and helpful responses
- Use markdown formatting for code blocks and lists
- Be conversational and engaging
- If you need current information or need to perform calculations, mention that the user can enable advanced features'''
                        }
                    ]
                    history = active_sessions[session_id]['conversation_history'][-20:]
                    messages.extend(history)
                    fallback_response = groq_client.chat.completions.create(
                        model=os.getenv('GROQ_MODEL', 'openai/gpt-oss-120b'),
                        messages=messages,
                        max_tokens=2000,
                        temperature=0.7,
                        stream=True
                    )
                    full_response = ""
                    for chunk in fallback_response:
                        if chunk.choices[0].delta.content:
                            content = chunk.choices[0].delta.content
                            full_response += content
                            emit('ai_stream', {'content': content}, broadcast=True)
                    active_sessions[session_id]['conversation_history'].append({
                        'role': 'assistant',
                        'content': full_response
                    })
                    save_to_db(session_id, 'AI (Groq fallback)', 'assistant', full_response)
                    emit('ai_complete', {'message': full_response}, broadcast=True)
                    return
                raise
            
            if tool_calls:
                tool_call = tool_calls[0]
                function_name = tool_call.function.name
                function_args = json.loads(tool_call.function.arguments)
                
                emit('ai_thinking', {'message': f'Using tool: {function_name}'}, broadcast=True)
                
                if function_name == 'web_search':
                    result = web_search(function_args['query'])
                elif function_name == 'execute_code':
                    result = execute_code(function_args['code'])
                else:
                    result = "Unknown function"
                
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "name": function_name,
                    "content": result
                })
                
                try:
                    followup_response = openai_client.chat.completions.create(
                        model=model_name,
                        messages=messages,
                        max_tokens=2000,
                        temperature=0.7,
                        stream=True
                    )

                    for chunk in followup_response:
                        if chunk.choices[0].delta.content:
                            content = chunk.choices[0].delta.content
                            full_response += content
                            emit('ai_stream', {'content': content}, broadcast=True)
                except Exception as e_followup:
                    if is_openai_quota_error(e_followup) and groq_client:
                        emit('ai_thinking', {'message': 'OpenAI quota hit during tool follow-up; switching to Groq...'}, broadcast=True)
                        groq_messages = [
                            {'role': 'system', 'content': 'You are a helpful and friendly AI assistant. Use markdown formatting for code blocks and lists.'}
                        ]
                        groq_messages.extend(active_sessions[session_id]['conversation_history'][-20:])
                        groq_messages.append({'role': 'user', 'content': f'(Tool result: {result})'})
                        fallback_response = groq_client.chat.completions.create(
                            model=os.getenv('GROQ_MODEL', 'openai/gpt-oss-120b'),
                            messages=groq_messages,
                            max_tokens=2000,
                            temperature=0.7,
                            stream=True
                        )
                        for chunk in fallback_response:
                            if chunk.choices[0].delta.content:
                                content = chunk.choices[0].delta.content
                                full_response += content
                                emit('ai_stream', {'content': content}, broadcast=True)
                    else:
                        raise
            
            active_sessions[session_id]['conversation_history'].append({
                'role': 'assistant',
                'content': full_response
            })
            save_to_db(session_id, f'AI ({model_name})', 'assistant', full_response)
            emit('ai_complete', {'message': full_response}, broadcast=True)
            
        else:
            # Use Groq for free basic chat
            emit('ai_thinking', {'message': 'Using Groq (free)...'}, broadcast=True)
            
            messages = [
                {
                    'role': 'system',
                    'content': '''You are a helpful and friendly AI assistant. 
- Provide clear, concise, and helpful responses
- Use markdown formatting for code blocks and lists
- Be conversational and engaging
- If you need current information or need to perform calculations, mention that the user can enable advanced features'''
                }
            ]
            
            history = active_sessions[session_id]['conversation_history'][-20:]
            messages.extend(history)
            
            model_name = os.getenv('GROQ_MODEL', 'openai/gpt-oss-120b')
            
            response = groq_client.chat.completions.create(
                model=model_name,
                messages=messages,
                max_tokens=2000,
                temperature=0.7,
                stream=True
            )
            
            full_response = ""
            
            for chunk in response:
                if chunk.choices[0].delta.content:
                    content = chunk.choices[0].delta.content
                    full_response += content
                    emit('ai_stream', {'content': content}, broadcast=True)
            
            active_sessions[session_id]['conversation_history'].append({
                'role': 'assistant',
                'content': full_response
            })
            save_to_db(session_id, 'AI (Groq)', 'assistant', full_response)
            emit('ai_complete', {'message': full_response}, broadcast=True)
    
    except Exception as e:
        if is_openai_quota_error(e) and groq_client:
            try:
                emit('ai_thinking', {'message': 'OpenAI quota hit; switching to Groq...'}, broadcast=True)
                groq_messages = [
                    {'role': 'system', 'content': 'You are a helpful and friendly AI assistant. Use markdown formatting for code blocks and lists.'}
                ]
                groq_messages.extend(active_sessions[session_id]['conversation_history'][-20:])
                fallback_response = groq_client.chat.completions.create(
                    model=os.getenv('GROQ_MODEL', 'openai/gpt-oss-120b'),
                    messages=groq_messages,
                    max_tokens=2000,
                    temperature=0.7,
                    stream=True
                )
                full_response = ""
                for chunk in fallback_response:
                    if chunk.choices[0].delta.content:
                        content = chunk.choices[0].delta.content
                        full_response += content
                        emit('ai_stream', {'content': content}, broadcast=True)
                active_sessions[session_id]['conversation_history'].append({
                    'role': 'assistant',
                    'content': full_response
                })
                save_to_db(session_id, 'AI (Groq fallback)', 'assistant', full_response)
                emit('ai_complete', {'message': full_response}, broadcast=True)
                return
            except Exception as e_groq:
                error_msg = f'Sorry, I ran into an error: {str(e_groq)}'
                emit('ai_message', {'message': error_msg}, broadcast=True)
                save_to_db(session_id, 'AI', 'assistant', error_msg)
                return
        error_msg = f'Sorry, I ran into an error: {str(e)}'
        emit('ai_message', {'message': error_msg}, broadcast=True)
        save_to_db(session_id, 'AI', 'assistant', error_msg)

if __name__ == '__main__':
    print('Server running on http://localhost:5000')
    print('AI Models: Groq (free, default) | Gemini (free, vision fallback) | GPT-4o (paid, optional)')
    print('Advanced features: Image analysis, web search, code execution')
    socketio.run(app, debug=False, host='0.0.0.0', port=int(os.environ.get('PORT', 5000)))