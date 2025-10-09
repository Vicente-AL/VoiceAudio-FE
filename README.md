# FastAPI React Demo

A simple React frontend for testing your FastAPI voice streaming backend.

## Features

- **Basic Endpoint Testing**: Test `/health` and `/` endpoints
- **WebSocket Voice Stream**: Connect to `/voice-stream` WebSocket endpoint
- **Audio Recording**: Record and send audio data to the backend
- **Real-time Messages**: View WebSocket messages and responses
- **Multi-language Support**: Test different target languages
- **Modern UI**: Beautiful, responsive interface

## Quick Start

### 1. Install Dependencies

```bash
npm install
```

### 2. Start the React App

```bash
npm start
```

The app will open at `http://localhost:3000`

### 3. Make Sure Your FastAPI Backend is Running

Your FastAPI backend should be running on `http://localhost:5000`

```bash
python main.py
```

## Usage

### Testing Basic Endpoints

1. Click **"Test /health"** to check server health
2. Click **"Test /"** to get server information

### Testing WebSocket Voice Stream

1. Select a target language (English, Spanish, French, German)
2. Click **"Connect WebSocket"** to establish connection
3. Click **"Start Recording"** to begin audio recording
4. Speak into your microphone
5. Click **"Stop Recording"** to send audio to the server
6. View real-time WebSocket messages in the messages panel

## Configuration

- **API Base URL**: Set in `src/App.js` (default: `http://localhost:5000`)
- **WebSocket URL**: Automatically uses the same base URL with `/voice-stream` endpoint
- **Audio Settings**: Configured for 16kHz sample rate, mono channel

## Browser Compatibility

- Chrome (recommended)
- Firefox
- Safari (with some limitations)
- Edge

**Note**: Audio recording requires HTTPS in production environments.

## Troubleshooting

### CORS Issues
Make sure your FastAPI backend has CORS middleware configured (already included in your backend).

### Audio Recording Issues
- Ensure microphone permissions are granted
- Use HTTPS in production
- Check browser compatibility

### WebSocket Connection Issues
- Verify FastAPI backend is running on port 5000
- Check firewall settings
- Ensure WebSocket endpoint is accessible

## Project Structure

```
├── public/
│   └── index.html
├── src/
│   ├── App.js          # Main application component
│   ├── App.css         # Styling
│   ├── index.js        # React entry point
│   └── index.css       # Global styles
├── package.json        # Dependencies and scripts
└── README.md          # This file
```
