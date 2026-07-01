# NeuraChat Pro - Advanced AI Chat Application

![Python](https://img.shields.io/badge/Python-3.10+-blue?style=flat-square&logo=python)
![Flask](https://img.shields.io/badge/Flask-3.0.3-black?style=flat-square&logo=flask)
![SocketIO](https://img.shields.io/badge/Socket.IO-4.7-white?style=flat-square&logo=socket.io)
![OpenAI](https://img.shields.io/badge/OpenAI-GPT--4o-green?style=flat-square&logo=openai)
![License](https://img.shields.io/badge/License-MIT-green?style=flat-square)

A full-featured real-time AI chat application powered by GPT-4o with advanced capabilities including streaming responses, function calling, code execution, web search, file analysis, voice input, and conversation export.

---

## Features

### Core AI Capabilities
- **GPT-4o Integration**: State-of-the-art AI model with superior reasoning and multi-modal support
- **Streaming Responses**: Real-time token-by-token output for instant feedback
- **Function Calling**: AI can autonomously use tools for web search and code execution
- **Long-term Memory**: SQLite database stores conversation history across sessions
- **Multi-modal Support**: Analyze uploaded images, PDFs, documents, and text files

### Advanced Features
- **Web Search**: AI can search the web for current information using DuckDuckGo
- **Code Execution**: Safely execute Python code in a sandboxed environment for calculations
- **File Analysis**: Upload and analyze images, PDFs, Word documents, and text files
- **Voice Input**: Use Web Speech API for voice-to-text input (Chrome/Edge)
- **Conversation Export**: Export chats as Markdown or PDF files
- **Markdown Rendering**: Rich text formatting with syntax highlighting for code blocks
- **Real-time Collaboration**: Multiple users can chat simultaneously

### UI/UX
- Modern dark theme with smooth animations
- Typing indicators and thinking status
- File attachment previews
- Responsive design
- Connection status monitoring

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python, Flask |
| Real-Time | Flask-SocketIO, Socket.IO |
| AI Model | OpenAI GPT-4o (with streaming & function calling) |
| Database | SQLite (conversation history) |
| File Processing | Pillow, PyPDF2, python-docx |
| Export | ReportLab (PDF), Markdown |
| Web Scraping | BeautifulSoup4, Requests |
| Frontend | HTML, CSS, Vanilla JavaScript |
| Markdown | Marked.js, Highlight.js |
| Voice | Web Speech API |
| Config | python-dotenv |
| Deployment | Render |

---

## Project Structure

```
ai-chat-app/
├── app.py                  # Flask + SocketIO backend with AI integration
├── requirements.txt        # Python dependencies
├── render.yaml             # Render deployment config
├── Procfile                # Process start command
├── .env                    # API keys (not pushed to GitHub)
├── .gitignore              # Ignores venv, .env, and database
├── chat_history.db         # SQLite database (auto-created)
└── templates/
    └── index.html          # Frontend chat UI with markdown rendering
```

---

## Setup Instructions

### Prerequisites
- Python 3.10 or higher
- OpenAI API key ([Get one here](https://platform.openai.com/api-keys))
- (Optional) Anthropic API key for Claude support

### Installation

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd Real-Time Chat Application with AI Integration/ai-chat-app
   ```

2. **Create a virtual environment**
   ```bash
   python -m venv venv
   # Windows
   venv\Scripts\activate
   # Mac/Linux
   source venv/bin/activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure environment variables**
   Create a `.env` file in the `ai-chat-app` directory:
   ```env
   OPENAI_API_KEY=your_openai_api_key_here
   OPENAI_MODEL=gpt-4o
   ANTHROPIC_API_KEY=your_anthropic_api_key_here  # Optional
   ```

5. **Run the application**
   ```bash
   python app.py
   ```

6. **Open in browser**
   Navigate to `http://localhost:5000`

---

## Usage Guide

### Basic Chat
- Type your message and press Enter to send
- AI responds in real-time with streaming output
- Supports markdown formatting (code blocks, lists, etc.)

### File Upload
- Click the 📎 button to upload files
- Supported formats: Images (PNG, JPG, GIF, WebP), PDF, TXT, MD, DOCX
- Images are analyzed using GPT-4o's vision capabilities
- Documents are extracted and analyzed as text

### Voice Input
- Click the 🎤 button to start voice recording
- Speak your message (works in Chrome/Edge)
- Click again to stop recording

### Web Search
- Ask questions that require current information
- AI will automatically search the web when needed
- Example: "What's the latest news about AI?"

### Code Execution
- Ask AI to perform calculations or data analysis
- AI can execute Python code in a sandboxed environment
- Example: "Calculate the fibonacci sequence up to 100"

### Export Conversations
- Click the 📥 button in the header
- Choose "Export as Markdown" or "Export as PDF"
- Downloaded file includes full conversation history

---

## API Endpoints

### POST `/api/upload`
Upload files for analysis.
- **Body**: multipart/form-data with `file` field
- **Returns**: JSON with file data (base64 for images, text for documents)

### POST `/api/export/<format>`
Export conversation history.
- **Formats**: `markdown`, `pdf`
- **Body**: JSON with `session_id` and `messages` array
- **Returns**: File download

---

## WebSocket Events

### Client → Server
- `connect`: Establish connection
- `disconnect`: Close connection
- `user_message`: Send message with attachments

### Server → Client
- `status`: Connection status with session ID
- `user_message`: Broadcast user message
- `ai_stream`: Streaming AI response chunks
- `ai_thinking`: AI tool usage indicator
- `ai_complete`: Final AI response
- `ai_message`: Fallback AI message

---

## Deployment

### Render
1. Push code to GitHub
2. Create new web service on Render
3. Add environment variables in Render dashboard
4. Deploy

### Environment Variables for Production
```
OPENAI_API_KEY=your_production_key
OPENAI_MODEL=gpt-4o
PORT=5000
```

---

## Security Notes

- API keys are stored in `.env` and never committed to Git
- File uploads are limited to 16MB
- Code execution has a 10-second timeout
- All file processing happens server-side
- Database is SQLite (consider PostgreSQL for production)

---

## Troubleshooting

### AI not responding
- Check your OpenAI API key is valid
- Verify you have API credits available
- Check browser console for errors

### File upload failing
- Ensure file is under 16MB
- Check file format is supported
- Verify server has write permissions

### Voice input not working
- Use Chrome or Edge browser
- Ensure microphone permissions are granted
- Check browser supports Web Speech API

---

## Future Enhancements

- [ ] Add user authentication
- [ ] Implement conversation branching
- [ ] Add vector embeddings for semantic search
- [ ] Support for more file formats
- [ ] Voice output (text-to-speech)
- [ ] Mobile app version
- [ ] Plugin system for custom tools

---

## License

MIT License - feel free to use this project for personal or commercial purposes.