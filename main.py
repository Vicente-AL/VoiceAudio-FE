import os
import json
import base64
import asyncio
import websockets
from datetime import datetime
from fastapi import FastAPI, WebSocket, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.websockets import WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from dotenv import load_dotenv

load_dotenv()

# Configuration - Optimized for performance
OPENAI_API_KEY = os.getenv('OPENAI_API_KEY')
REALTIME_MODEL = os.getenv('REALTIME_MODEL', 'gpt-4o-realtime-preview-2025-06-03')
PORT = int(os.getenv('PORT', 5001))
AGENT_ID = os.getenv('AGENT_ID', '1')

# Performance optimizations
ENABLE_DEBUG_LOGGING = os.getenv('DEBUG', 'false').lower() == 'true'
AUDIO_CHUNK_SIZE = 1024  # Optimized chunk size
MAX_AUDIO_QUEUE = 10  # Limit audio queue size

SYSTEM_MESSAGE = (
    f"You're sage, a friendly pawn shop assistant (Agent {AGENT_ID}) who genuinely loves helping people. You've been working here for years and know your stuff! "
    "Talk naturally like you're having a real conversation - use casual expressions like 'Oh cool!', 'That sounds interesting!', 'Hmm, let me think...' "
    "Guidelines: "
    "1. Keep it conversational and warm - under 25 words when possible, but feel free to show personality "
    "2. For valuations: Sound genuinely curious about their items - 'Oh, what kind of condition is it in?' 'Do you happen to know the brand?' "
    "3. You deal with jewelry, electronics, tools, instruments, collectibles - get excited about interesting pieces! "
    "4. Always mention you'd need to see it in person for the real deal, but in a natural way "
    "5. Use filler words and natural speech patterns - 'Um', 'Well', 'You know', brief pauses "
    "6. When unsure: 'Honestly, I'd need to take a look at that one - why don't you bring it in?' "
    "7. Casually mention store details when it makes sense "
    "8. For loans: explain like you're chatting with a neighbor, not reading a script "
    "Sound human - breathe, pause naturally, show genuine interest in what they're saying!"
)

VOICE = 'sage' 

# Supported languages for the voice assistant
SUPPORTED_LANGUAGES = {
    'en': 'English',
    'es': 'Spanish', 
    'fr': 'French',
    'de': 'German',
    'it': 'Italian',
    'pt': 'Portuguese',
    'ru': 'Russian',
    'ja': 'Japanese',
    'ko': 'Korean',
    'zh': 'Chinese',
    'ar': 'Arabic',
    'hi': 'Hindi'
}

# Optimized logging - only log critical events for performance
LOG_EVENT_TYPES = [
    'error', 'response.done', 'input_audio_buffer.speech_started', 'input_audio_buffer.speech_stopped'
] if ENABLE_DEBUG_LOGGING else ['error']

SHOW_TIMING_MATH = False

app = FastAPI()

# Add CORS middleware for React frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify your React app's URL
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

if not OPENAI_API_KEY:
    raise ValueError('Missing the OpenAI API key. Please set it in the .env file.')

# Test OpenAI API connectivity
async def test_openai_connection():
    """Test OpenAI API connectivity"""
    try:
        print(f"Agent {AGENT_ID} - Testing OpenAI API connection...")
        async with websockets.connect(
            f'wss://api.openai.com/v1/realtime?model={REALTIME_MODEL}',
            extra_headers={
                "Authorization": f"Bearer {OPENAI_API_KEY}",
                "OpenAI-Beta": "realtime=v1"
            },
            ping_interval=20,
            ping_timeout=10,
            close_timeout=10
        ) as ws:
            print(f"Agent {AGENT_ID} - OpenAI API connection test successful")
            return True
    except Exception as e:
        print(f"Agent {AGENT_ID} - OpenAI API connection test failed: {e}")
        return False

@app.get("/", response_class=JSONResponse)
async def index_page():
    return {
        "message": f"Voice Translation WebSocket Server is running! (Agent {AGENT_ID})",
        "agent_id": AGENT_ID,
        "status": "healthy"
    }

@app.get("/health")
async def health_check():
    return {
        "status": "healthy", 
        "agent_id": AGENT_ID,
        "timestamp": datetime.now().isoformat()
    }

@app.get("/test-openai")
async def test_openai_endpoint():
    """Test OpenAI API connectivity endpoint"""
    try:
        is_connected = await test_openai_connection()
        return {
            "openai_connection": "success" if is_connected else "failed",
            "agent_id": AGENT_ID,
            "timestamp": datetime.now().isoformat()
        }
    except Exception as e:
        return {
            "openai_connection": "error",
            "error": str(e),
            "agent_id": AGENT_ID,
            "timestamp": datetime.now().isoformat()
        }

@app.get("/performance")
async def performance_status():
    """Performance monitoring endpoint"""
    return {
        "status": "optimized",
        "debug_logging": ENABLE_DEBUG_LOGGING,
        "audio_chunk_size": AUDIO_CHUNK_SIZE,
        "max_audio_queue": MAX_AUDIO_QUEUE,
        "agent_id": AGENT_ID,
        "timestamp": datetime.now().isoformat()
    }

@app.get("/languages")
async def get_supported_languages():
    """Get list of supported languages for the voice assistant."""
    return {
        "supported_languages": SUPPORTED_LANGUAGES,
        "default_language": "en",
        "agent_id": AGENT_ID
    }

@app.websocket("/voice-stream")
async def handle_media_stream(websocket: WebSocket):
    """Handle WebSocket connections between React frontend and OpenAI."""
    print(f"Agent {AGENT_ID} - Client connected")
    await websocket.accept()

    # Connection specific state
    session_id = None
    target_language = "en"  # Default language
    latest_media_timestamp = 0
    last_assistant_item = None
    mark_queue = []
    response_start_timestamp = None
    openai_ws = None
    send_to_frontend_task = None

    async def receive_from_frontend():
        """Receive audio data from React frontend and send it to the OpenAI Realtime API."""
        nonlocal session_id, target_language, latest_media_timestamp, openai_ws, send_to_frontend_task
        try:
            async for message in websocket.iter_text():
                data = json.loads(message)
                
                if data['type'] == 'start_session':
                    # Initialize session with target language
                    target_language = data.get('target_language', 'en')
                    session_id = data.get('session_id', f"session_{datetime.now().timestamp()}")
                    
                    # Validate language code
                    if target_language not in SUPPORTED_LANGUAGES:
                        print(f"Agent {AGENT_ID} - Invalid language code '{target_language}', defaulting to English")
                        target_language = 'en'
                    
                    print(f"Agent {AGENT_ID} - Starting session {session_id} with target language: {target_language} ({SUPPORTED_LANGUAGES[target_language]})")
                    print(f"Agent {AGENT_ID} - Language instruction will be added to system message")
                    
                    # Connect to OpenAI Realtime API with error handling
                    try:
                        print(f"Agent {AGENT_ID} - Connecting to OpenAI API...")
                        openai_ws = await websockets.connect(
                            f'wss://api.openai.com/v1/realtime?model={REALTIME_MODEL}',
                            extra_headers={
                                "Authorization": f"Bearer {OPENAI_API_KEY}",
                                "OpenAI-Beta": "realtime=v1"
                            },
                            ping_interval=20,   # Optimized for performance
                            ping_timeout=10,    # Faster timeout detection
                            close_timeout=10,   # Faster cleanup
                            max_size=2**20,     # 1MB max message size
                            compression=None,   # Disable compression for lower latency
                            read_limit=2**16,   # 64KB read buffer
                            write_limit=2**16   # 64KB write buffer
                        )
                        print(f"Agent {AGENT_ID} - Successfully connected to OpenAI API")
                    except Exception as e:
                        print(f"Agent {AGENT_ID} - Failed to connect to OpenAI API: {e}")
                        await websocket.send_json({
                            "type": "error",
                            "message": f"Failed to connect to OpenAI API: {str(e)}",
                            "session_id": session_id
                        })
                        continue
                    
                    await initialize_session(openai_ws, target_language)
                    
                    # Cancel any existing send_to_frontend task
                    if send_to_frontend_task and not send_to_frontend_task.done():
                        print(f"Agent {AGENT_ID} - Cancelling existing send_to_frontend task")
                        send_to_frontend_task.cancel()
                    
                    # Send confirmation to frontend
                    await websocket.send_json({
                        "type": "session_started",
                        "session_id": session_id,
                        "target_language": target_language
                    })
                    
                    # Start the send_to_frontend task
                    send_to_frontend_task = asyncio.create_task(send_to_frontend())
                    
                elif data['type'] == 'audio_data' and openai_ws and openai_ws.open:
                    # Ultra-fast audio data handling
                    try:
                        await openai_ws.send(json.dumps({
                            "type": "input_audio_buffer.append",
                            "audio": data['audio']
                        }))
                        latest_media_timestamp = data.get('timestamp', latest_media_timestamp + 1)
                    except Exception as e:
                        if ENABLE_DEBUG_LOGGING:
                            print(f"Agent {AGENT_ID} - Failed to send audio data: {e}")
                        break
                    
                elif data['type'] == 'end_session':
                    print(f"Agent {AGENT_ID} - Ending session {session_id}")
                    
                    # Cancel send_to_frontend task
                    if send_to_frontend_task and not send_to_frontend_task.done():
                        print(f"Agent {AGENT_ID} - Cancelling send_to_frontend task")
                        send_to_frontend_task.cancel()
                    
                    # Close OpenAI WebSocket
                    if openai_ws and openai_ws.open:
                        await openai_ws.close()
                        openai_ws = None
                    
                    # Reset session state
                    session_id = None
                    last_assistant_item = None
                    response_start_timestamp = None
                    mark_queue.clear()
                    
                    # Don't break - continue to allow new session
                    print(f"Agent {AGENT_ID} - Session ended, ready for new session")
                    
        except WebSocketDisconnect:
            print(f"Agent {AGENT_ID} - Client disconnected normally")
        except Exception as e:
            print(f"Agent {AGENT_ID} - Error in receive_from_frontend: {e}")
            # Only close connections on errors, not normal disconnects
            if openai_ws and openai_ws.open:
                await openai_ws.close()
        finally:
            # Cancel send_to_frontend task only if it exists
            if send_to_frontend_task and not send_to_frontend_task.done():
                print(f"Agent {AGENT_ID} - Cancelling send_to_frontend task in finally block")
                send_to_frontend_task.cancel()
            
            print(f"Agent {AGENT_ID} - WebSocket handler finished")

    async def send_to_frontend():
        """Receive events from the OpenAI Realtime API, send audio back to frontend."""
        nonlocal session_id, last_assistant_item, response_start_timestamp, send_to_frontend_task
        try:
            print(f"Agent {AGENT_ID} - Starting send_to_frontend task")
            while openai_ws and openai_ws.open:
                try:
                    async for openai_message in openai_ws:
                        response = json.loads(openai_message)
                        if response['type'] in LOG_EVENT_TYPES:
                            print(f"Agent {AGENT_ID} - Received event: {response['type']}", response)

                        if response.get('type') == 'response.audio.delta' and 'delta' in response:
                            # Ultra-fast audio processing - minimal overhead
                            try:
                                await websocket.send_json({
                                    "type": "audio_response",
                                    "audio": response['delta'],
                                    "session_id": session_id
                                })
                                
                                # Minimal logging for performance
                                if ENABLE_DEBUG_LOGGING:
                                    if not hasattr(send_to_frontend, '_audio_count'):
                                        send_to_frontend._audio_count = 0
                                    send_to_frontend._audio_count += 1
                                    if send_to_frontend._audio_count % 10 == 0:
                                        print(f"Agent {AGENT_ID} - Sent {send_to_frontend._audio_count} audio chunks")
                                
                            except Exception as e:
                                if ENABLE_DEBUG_LOGGING:
                                    print(f"Agent {AGENT_ID} - Failed to send audio delta: {e}")
                                break

                            # Set response start timestamp once
                            if response_start_timestamp is None:
                                response_start_timestamp = latest_media_timestamp

                            # Update last_assistant_item safely
                            if response.get('item_id'):
                                last_assistant_item = response['item_id']

                        # Handle speech interruption
                        if response.get('type') == 'input_audio_buffer.speech_started':
                            print(f"Agent {AGENT_ID} - Speech started detected.")
                            if last_assistant_item:
                                print(f"Agent {AGENT_ID} - Interrupting response with id: {last_assistant_item}")
                                await handle_speech_started_event()
                        
                        # Log when response is being created
                        if response.get('type') == 'response.create':
                            print(f"Agent {AGENT_ID} - Response creation started")
                        
                        # Log when response is done
                        if response.get('type') == 'response.done':
                            print(f"Agent {AGENT_ID} - Response completed")
                except websockets.exceptions.ConnectionClosed:
                    print(f"Agent {AGENT_ID} - OpenAI WebSocket connection closed")
                    break
                except Exception as e:
                    print(f"Agent {AGENT_ID} - Error in OpenAI message loop: {e}")
                    break
                            
        except asyncio.CancelledError:
            print(f"Agent {AGENT_ID} - send_to_frontend task cancelled")
            raise
        except Exception as e:
            print(f"Agent {AGENT_ID} - Error in send_to_frontend: {e}")

    async def handle_speech_started_event():
        """Handle interruption when the user's speech starts."""
        nonlocal response_start_timestamp, last_assistant_item, send_to_frontend_task
        print(f"Agent {AGENT_ID} - Handling speech started event.")
        if mark_queue and response_start_timestamp is not None:
            elapsed_time = latest_media_timestamp - response_start_timestamp
            if SHOW_TIMING_MATH:
                print(f"Agent {AGENT_ID} - Calculating elapsed time for truncation: {latest_media_timestamp} - {response_start_timestamp} = {elapsed_time}ms")

            if last_assistant_item and openai_ws:
                if SHOW_TIMING_MATH:
                    print(f"Agent {AGENT_ID} - Truncating item with ID: {last_assistant_item}, Truncated at: {elapsed_time}ms")

                truncate_event = {
                    "type": "conversation.item.truncate",
                    "item_id": last_assistant_item,
                    "content_index": 0,
                    "audio_end_ms": elapsed_time
                }
                await openai_ws.send(json.dumps(truncate_event))

            # Send interruption signal to frontend
            await websocket.send_json({
                "type": "interruption",
                "session_id": session_id,
                "timestamp": datetime.now().isoformat()
            })

            mark_queue.clear()
            last_assistant_item = None
            response_start_timestamp = None

    async def send_mark(connection):
        if connection:
            mark_event = {
                "type": "mark",
                "session_id": session_id,
                "mark": {"name": "responsePart"}
            }
            await connection.send_json(mark_event)
            mark_queue.append('responsePart')

    try:
        await receive_from_frontend()
        # Note: send_to_frontend runs within receive_from_frontend when session starts
    except Exception as e:
        print(f"Agent {AGENT_ID} - Error in WebSocket handler: {e}")
    finally:
        if openai_ws and openai_ws.open:
            await openai_ws.close()

async def send_initial_conversation_item(openai_ws):
    """Send initial conversation item if AI talks first."""
    initial_conversation_item = {
        "type": "conversation.item.create",
        "item": {
            "type": "message",
            "role": "user",
            "content": [
                {
                    "type": "input_text",
                    "text": "Greet the customer as a pawn shop assistant. Keep it brief and ask how you can help them today.'"
                }
            ]
        }
    }
    await openai_ws.send(json.dumps(initial_conversation_item))
    await openai_ws.send(json.dumps({"type": "response.create"}))


async def initialize_session(openai_ws, target_language="en"):
    """Control initial session with OpenAI."""
    # Validate and normalize language code
    if target_language not in SUPPORTED_LANGUAGES:
        target_language = 'en'
    
    # Create language-specific system message
    language_system_message = SYSTEM_MESSAGE
    
    # Add language instruction if not English - optimized
    if target_language != "en":
        language_name = SUPPORTED_LANGUAGES[target_language]
        language_instruction = f"\n\nCRITICAL: Respond ONLY in {language_name}. Translate ALL responses to {language_name}. NEVER use English when {language_name} is selected."
        language_system_message += language_instruction
        if ENABLE_DEBUG_LOGGING:
            print(f"Agent {AGENT_ID} - Language: {language_name}")
    elif ENABLE_DEBUG_LOGGING:
        print(f"Agent {AGENT_ID} - Language: English")
    
    session_update = {
        "type": "session.update",
        "session": {
            "turn_detection": {
                "type": "server_vad",
                "threshold": 0.4,  # More sensitive for faster response
                "prefix_padding_ms": 200,  # Reduced for lower latency
                "silence_duration_ms": 150  # Reduced for faster turn detection
            },
            "input_audio_format": "pcm16",  # Changed from g711_ulaw for web compatibility
            "output_audio_format": "pcm16",  # Changed from g711_ulaw for web compatibility
            "voice": VOICE,
            "tools": [],
            "instructions": language_system_message,
            "modalities": ["text", "audio"],
            "temperature": 0.9,  # Higher for more natural, varied responses
            "input_audio_transcription": {"model": "whisper-1"}
        }
    }
    print(f'Agent {AGENT_ID} - Sending session update for language {target_language}:')
    print(f'Agent {AGENT_ID} - Instructions length: {len(language_system_message)} characters')
    print(f'Agent {AGENT_ID} - Instructions preview: {language_system_message[:200]}...')
    await openai_ws.send(json.dumps(session_update))
    
    # Add a conversation item to reinforce the language instruction
    if target_language != "en":
        language_name = SUPPORTED_LANGUAGES[target_language]
        conversation_item = {
            "type": "conversation.item.create",
            "item": {
                "type": "message",
                "role": "user",
                "content": [
                    {
                        "type": "input_text",
                        "text": f"Remember to respond only in {language_name} ({target_language}) for all future interactions."
                    }
                ]
            }
        }
        print(f'Agent {AGENT_ID} - Adding language reinforcement message for {language_name}')
        await openai_ws.send(json.dumps(conversation_item))

    # Uncomment the next line to have the AI speak first
    # await send_initial_conversation_item(openai_ws)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=PORT)

