# NeuraChat Architecture Diagram

## System Overview

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           NEURACHAT APPLICATION                             │
│                    Real-Time AI Chat with LLaMA 3.1                          │
└─────────────────────────────────────────────────────────────────────────────┘
```

## High-Level Architecture

```
┌──────────────────┐         WebSocket         ┌──────────────────────────────┐
│   Client Browser │◄────────────────────────►│   Flask + SocketIO Server     │
│                  │      (Socket.IO)          │                              │
│  ┌────────────┐  │                           │  ┌────────────────────────┐  │
│  │ index.html │  │                           │  │   app.py               │  │
│  │  (UI/CSS)  │  │                           │  │   - Flask routes       │  │
│  │  Socket.IO │  │                           │  │   - SocketIO handlers  │  │
│  │  Client    │  │                           │  │   - Conversation state │  │
│  └────────────┘  │                           │  └──────────┬─────────────┘  │
└──────────────────┘                           │             │                │
                                              │             │                │
                                              │             ▼                │
                                              │  ┌────────────────────────┐  │
                                              │  │   Groq API Client      │  │
                                              │  │   (LLaMA 3.1 Model)    │  │
                                              │  └────────────────────────┘  │
                                              └──────────────────────────────┘
```

## Data Flow Diagram

```
USER SENDS MESSAGE:
┌──────────────┐
│ User types   │
│ message in   │
│ browser UI   │
└──────┬───────┘
       │
       ▼
┌──────────────┐
│ Socket.IO    │
│ emit:        │
│ user_message │
│ (username,   │
│  message)    │
└──────┬───────┘
       │
       ▼ WebSocket
┌──────────────────────────────────────┐
│ Flask-SocketIO Server (app.py)       │
│                                      │
│ handle_message(data):                │
│ 1. Validate message                  │
│ 2. Append to conversation_history[]  │
│ 3. Broadcast to all clients          │
│ 4. Call Groq API for AI response    │
└──────┬───────────────────────────────┘
       │
       ├──────────────────────────────────┐
       │                                  │
       ▼                                  ▼
┌──────────────────┐           ┌──────────────────────┐
│ Broadcast to     │           │ Groq API Call        │
│ all clients      │           │ client.chat.completions│
│ (user_message)   │           │ .create()            │
└──────────────────┘           │ - model: llama-3.3   │
                              │ - history context    │
                              │ - max_tokens: 500    │
                              └──────────┬───────────┘
                                         │
                                         ▼
                              ┌──────────────────────┐
                              │ AI Response          │
                              │ (LLaMA 3.1)          │
                              └──────────┬───────────┘
                                         │
                                         ▼
                              ┌──────────────────────┐
                              │ Append AI reply to   │
                              │ conversation_history │
                              │ (keep last 20)       │
                              └──────────┬───────────┘
                                         │
                                         ▼
                              ┌──────────────────────┐
                              │ Broadcast to all     │
                              │ clients (ai_message) │
                              └──────────────────────┘
```

## Component Breakdown

### Backend (app.py)

```
┌─────────────────────────────────────────────────────────────┐
│                    Flask Application                         │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  Dependencies:                                              │
│  - Flask 3.0.3 (Web framework)                             │
│  - Flask-SocketIO 5.3.6 (WebSocket support)                 │
│  - Groq 0.9.0 (AI API client)                               │
│  - python-dotenv 1.0.1 (Environment variables)              │
│  - eventlet 0.36.1 (Async support)                          │
│                                                             │
├─────────────────────────────────────────────────────────────┤
│  Global State:                                              │
│  - conversation_history[] (List of dicts, max 20 messages)  │
│  - Groq client (API connection)                             │
│                                                             │
├─────────────────────────────────────────────────────────────┤
│  Routes:                                                    │
│  GET / → render_template('index.html')                      │
│                                                             │
├─────────────────────────────────────────────────────────────┤
│  SocketIO Events:                                           │
│                                                             │
│  'connect' → handle_connect()                               │
│    - Logs connection                                        │
│    - Emits status: "Connected to server!"                   │
│                                                             │
│  'disconnect' → handle_disconnect()                         │
│    - Logs disconnection                                     │
│                                                             │
│  'user_message' → handle_message(data)                      │
│    Input: {username, message}                               │
│    Flow:                                                     │
│      1. Validate message                                    │
│      2. Add to conversation_history                         │
│      3. Broadcast user_message to all clients               │
│      4. Call Groq API with conversation context              │
│      5. Append AI response to history                       │
│      6. Trim history to 20 messages                         │
│      7. Broadcast ai_message to all clients                 │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

### Frontend (index.html)

```
┌─────────────────────────────────────────────────────────────┐
│                    Single Page Application                    │
├─────────────────────────────────────────────────────────────┤
│                                                             │
│  Technologies:                                              │
│  - HTML5 (Structure)                                        │
│  - CSS3 (Styling - Dark theme)                              │
│  - Vanilla JavaScript (Logic)                               │
│  - Socket.IO Client 4.7.2 (WebSocket)                       │
│                                                             │
├─────────────────────────────────────────────────────────────┤
│  UI Components:                                            │
│                                                             │
│  ┌─────────────┐  ┌──────────────────────────────────────┐ │
│  │   Sidebar   │  │          Main Chat Area              │ │
│  │             │  │                                      │ │
│  │ - Logo      │  │  ┌──────────────────────────────┐   │ │
│  │ - Rooms     │  │  │ Chat Header                  │   │ │
│  │ - User      │  │  │ - AI Avatar                  │   │ │
│  │   Profile   │  │  │ - Status indicator           │   │ │
│  └─────────────┘  │  │ - Clear button               │   │ │
│                   │  └──────────────────────────────┘   │ │
│                   │                                      │ │
│                   │  ┌──────────────────────────────┐   │ │
│                   │  │ Messages Container          │   │ │
│                   │  │ - User messages (right)     │   │ │
│                   │  │ - AI messages (left)         │   │ │
│                   │  │ - Typing indicator           │   │ │
│                   │  └──────────────────────────────┘   │ │
│                   │                                      │ │
│                   │  ┌──────────────────────────────┐   │ │
│                   │  │ Input Area                   │   │ │
│                   │  │ - Username field             │   │ │
│                   │  │ - Message textarea           │   │ │
│                   │  │ - Send button                │   │ │
│                   │  │ - Connection badge           │   │ │
│                   │  └──────────────────────────────┘   │ │
│                   └──────────────────────────────────────┘ │
│                                                             │
├─────────────────────────────────────────────────────────────┤
│  JavaScript Functions:                                      │
│                                                             │
│  - socket = io()                    // Initialize Socket.IO │
│  - sendMessage()                    // Send user message    │
│  - addMessage(sender, text, type)   // Render message       │
│  - getTime()                        // Get timestamp        │
│  - getInitial(name)                 // Get avatar initial   │
│  - scrollBottom()                   // Auto-scroll chat     │
│  - clearChat()                      // Clear chat history   │
│                                                             │
├─────────────────────────────────────────────────────────────┤
│  Socket Event Listeners:                                    │
│                                                             │
│  socket.on('connect')              // Update UI: Online    │
│  socket.on('disconnect')           // Update UI: Offline    │
│  socket.on('user_message')         // Render user message   │
│  socket.on('ai_message')           // Render AI response    │
│  socket.on('status')               // Show status message  │
│                                                             │
└─────────────────────────────────────────────────────────────┘
```

## Message Lifecycle

```
┌─────────────────────────────────────────────────────────────────┐
│                    MESSAGE LIFECYCLE                            │
└─────────────────────────────────────────────────────────────────┘

1. USER ACTION
   User types message → Presses Enter → sendMessage() called

2. CLIENT SIDE
   ┌─────────────────────────────────────────────────────┐
   │ • Show typing indicator                             │
   │ • socket.emit('user_message', {username, message})  │
   │ • Clear input field                                  │
   │ • Disable send button (1s cooldown)                 │
   └─────────────────────────────────────────────────────┘

3. SERVER SIDE (handle_message)
   ┌─────────────────────────────────────────────────────┐
   │ • Extract username & message                        │
   │ • Validate message not empty                        │
   │ • Append to conversation_history:                   │
   │   {'role': 'user', 'content': 'User: hello'}        │
   │ • Broadcast to all clients:                         │
   │   emit('user_message', {username, message})        │
   └─────────────────────────────────────────────────────┘

4. AI PROCESSING
   ┌─────────────────────────────────────────────────────┐
   │ • Build messages array:                             │
   │   [system_prompt, *conversation_history]           │
   │ • Call Groq API:                                    │
   │   client.chat.completions.create(                   │
   │     model='llama-3.3-70b-versatile',               │
   │     messages=messages,                              │
   │     max_tokens=500,                                 │
   │     temperature=0.7                                 │
   │   )                                                  │
   │ • Extract AI response                               │
   │ • Append to conversation_history:                   │
   │   {'role': 'assistant', 'content': 'AI reply'}     │
   │ • Trim history to 20 messages                       │
   └─────────────────────────────────────────────────────┘

5. BROADCAST AI RESPONSE
   ┌─────────────────────────────────────────────────────┐
   │ • emit('ai_message', {message: ai_reply})          │
   │ • Broadcast to all connected clients                │
   └─────────────────────────────────────────────────────┘

6. CLIENT SIDE (RECEIVE)
   ┌─────────────────────────────────────────────────────┐
   │ • Hide typing indicator                             │
   │ • addMessage('AI Assistant', ai_reply, 'ai')       │
   │ • Auto-scroll to bottom                             │
   └─────────────────────────────────────────────────────┘
```

## State Management

```
┌─────────────────────────────────────────────────────────────┐
│                     STATE MANAGEMENT                         │
└─────────────────────────────────────────────────────────────┘

SERVER-SIDE STATE (app.py):
┌─────────────────────────────────────────────────────────────┐
│ conversation_history: List[Dict]                            │
│   [                                                         │
│     {role: 'user', content: 'User: hello'},               │
│     {role: 'assistant', content: 'Hi there!'},              │
│     {role: 'user', content: 'User: how are you?'},         │
│     ...                                                     │
│   ]                                                         │
│   - Maintains last 20 messages for context                 │
│   - Shared across all connected clients                    │
│   - Provides conversation context to AI                     │
└─────────────────────────────────────────────────────────────┘

CLIENT-SIDE STATE (index.html):
┌─────────────────────────────────────────────────────────────┐
│ DOM Elements:                                               │
│   - messages container (chat history)                      │
│   - usernameInput (current user name)                      │
│   - msgInput (current message being typed)                 │
│   - typingWrap (typing indicator visibility)               │
│   - statusDot, statusText (connection status)              │
│                                                             │
│ Transient State:                                            │
│   - Current username (from input field)                     │
│   - Connection status (connected/disconnected)              │
│   - Send button state (enabled/disabled)                    │
└─────────────────────────────────────────────────────────────┘
```

## Deployment Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    DEPLOYMENT (Render)                       │
└─────────────────────────────────────────────────────────────┘

┌──────────────────┐
│   Render.com     │
│   Cloud Platform │
└────────┬─────────┘
         │
         ▼
┌──────────────────────────────────────┐
│ Web Service                          │
│ - Runtime: Python                    │
│ - Build command: pip install -r      │
│   requirements.txt                   │
│ - Start command: gunicorn app:app     │
│   (from Procfile)                    │
└──────────────┬───────────────────────┘
               │
               ▼
┌──────────────────────────────────────┐
│ Environment Variables:               │
│ - GROQ_API_KEY (Groq API key)        │
│ - GROQ_MODEL (AI model name)         │
│ - PORT (Server port, default 5000)   │
│ - SECRET_KEY (Flask secret)          │
└──────────────────────────────────────┘
```

## Key Features Implementation

```
┌─────────────────────────────────────────────────────────────┐
│                  FEATURE IMPLEMENTATION                      │
└─────────────────────────────────────────────────────────────┘

REAL-TIME MESSAGING:
  • Socket.IO WebSocket connection
  • Broadcast to all connected clients
  • Instant message delivery

AI INTEGRATION:
  • Groq API with LLaMA 3.1 model
  • Conversation context (last 20 messages)
  • System prompt for AI personality
  • Error handling with fallback messages

MULTI-USER SUPPORT:
  • Username input for identification
  • Broadcast to all clients
  • Multiple browser tabs = multiple users
  • User avatars with initials

CONVERSATION MEMORY:
  • Server-side conversation_history list
  • Maintains last 20 messages
  • Provides context to AI for coherent responses
  • FIFO queue (pop oldest when > 20)

TYPING INDICATOR:
  • Shown when user sends message
  • Hidden when AI response received
  • Animated bouncing dots
  • AI avatar displayed

CONNECTION STATUS:
  • Green dot when connected
  • Red dot when disconnected
  • Status text updates
  • Send button disabled when offline

DARK UI:
  • CSS custom properties for theming
  • Gradient backgrounds
  • Smooth animations
  • Responsive design
```

## File Structure

```
ai-chat-app/
├── app.py                  # Flask + SocketIO backend (60 lines)
├── requirements.txt        # Python dependencies (7 packages)
├── render.yaml            # Render deployment configuration
├── Procfile               # Process start command for Render
├── .env                   # Environment variables (not in git)
├── .gitignore             # Ignores venv/ and .env
├── write_html.py          # Helper script (if used)
└── templates/
    └── index.html         # Frontend chat UI (150 lines, single file)
```

## Technology Stack Summary

| Layer | Technology | Purpose |
|-------|-----------|---------|
| Backend | Python 3.10+ | Server-side logic |
| Web Framework | Flask 3.0.3 | HTTP routing & templating |
| Real-Time | Flask-SocketIO 5.3.6 | WebSocket support |
| Async | eventlet 0.36.1 | Async WebSocket handling |
| AI | Groq API 0.9.0 | LLaMA 3.1 model access |
| Config | python-dotenv 1.0.1 | Environment variables |
| Frontend | HTML5/CSS3/JS | UI & client logic |
| WebSocket Client | Socket.IO 4.7.2 | Browser WebSocket |
| Deployment | Render | Cloud hosting platform |
