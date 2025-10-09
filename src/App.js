import React, { useState, useRef, useEffect } from 'react';
import axios from 'axios';
import './App.css';

const API_BASE_URL = 'http://localhost:5001';

function App() {
  const [wsConnected, setWsConnected] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [isPlaying, setIsPlaying] = useState(false);
  const [status, setStatus] = useState('Connecting...');
  const [targetLanguage, setTargetLanguage] = useState('en');
  
  const wsRef = useRef(null);
  const mediaRecorderRef = useRef(null);
  const streamRef = useRef(null);
  const audioContextRef = useRef(null);
  const audioSourceRef = useRef(null);
  const isMouseDownRef = useRef(false);
  const isConnectingRef = useRef(false);
  
  // Simple audio system - no queues, no complexity
  const isPlayingRef = useRef(false);

  // Available languages for the assistant
  const languages = [
    { code: 'en', name: 'English' },
    { code: 'es', name: 'Spanish' },
    { code: 'fr', name: 'French' },
    { code: 'de', name: 'German' },
    { code: 'it', name: 'Italian' },
    { code: 'pt', name: 'Portuguese' },
    { code: 'ru', name: 'Russian' },
    { code: 'ja', name: 'Japanese' },
    { code: 'ko', name: 'Korean' },
    { code: 'zh', name: 'Chinese' },
    { code: 'ar', name: 'Arabic' },
    { code: 'hi', name: 'Hindi' }
  ];

  // Initialize audio context for playback
  const initializeAudioContext = () => {
    if (!audioContextRef.current) {
      audioContextRef.current = new (window.AudioContext || window.webkitAudioContext)();
    }
  };

  // Handle language change - simplified approach
  const handleLanguageChange = async (newLanguage) => {
    console.log('Changing language to:', newLanguage, 'from:', targetLanguage);
    
    // Don't change if it's the same language
    if (newLanguage === targetLanguage) {
      console.log('Same language, no change needed');
      return;
    }
    
    // Update the language state
    setTargetLanguage(newLanguage);
    
    // Simply reconnect with new language - let the connection management handle it
    console.log('Reconnecting with new language:', newLanguage);
    initializeAppWithLanguage(newLanguage);
  };

  // Initialize app with specific language - health check and connect WebSocket
  const initializeAppWithLanguage = async (languageToUse) => {
    // Prevent multiple simultaneous connection attempts
    if (isConnectingRef.current) {
      console.log('Already connecting, skipping...');
      return;
    }
    
    isConnectingRef.current = true;
    
    try {
      // Clean up existing connection if any
      if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
        console.log('Closing existing WebSocket connection');
        wsRef.current.close();
      }
      wsRef.current = null;
      
      setStatus('Checking server health...');
      
      // Health check
      const response = await axios.get(`${API_BASE_URL}/health`);
      console.log('Health check:', response.data);
      
      setStatus('Connecting to voice stream...');
      
      // Connect WebSocket
      const ws = new WebSocket(`ws://localhost:5001/voice-stream`);
      wsRef.current = ws;

      ws.onopen = () => {
        console.log('WebSocket connected');
        isConnectingRef.current = false; // Reset connecting flag
        setWsConnected(true);
        setStatus('Starting session...');
        
        // Start session with specific language
        const sessionData = {
          type: 'start_session',
          session_id: `session_${Date.now()}`,
          target_language: languageToUse
        };
        console.log('Starting session with:', sessionData);
        ws.send(JSON.stringify(sessionData));
      };

      ws.onmessage = (event) => {
        const data = JSON.parse(event.data);
        
        // Handle audio response from backend
        if (data.type === 'audio_response' && data.audio) {
          console.log('Received audio response, playing immediately');
          // Play audio immediately - zero latency
          playAudioFromBase64(data.audio);
        }
        
        // Handle session started
        if (data.type === 'session_started') {
          console.log('Session started successfully');
          setStatus('Ready to record');
        }
        
        // Handle interruption
        if (data.type === 'interruption') {
          console.log('Received interruption signal');
          stopAudioPlayback();
        }
        
        // Handle errors from backend
        if (data.type === 'error') {
          console.error('Backend error:', data.message);
          setStatus(`Error: ${data.message}`);
        }
      };

      ws.onclose = (event) => {
        console.log('WebSocket closed:', event.code, event.reason);
        isConnectingRef.current = false; // Reset connecting flag
        setWsConnected(false);
        
        // Only retry for server errors, not manual closes or client errors
        if (event.code === 1006 || event.code >= 1011) {
          console.log('Server error disconnection, retrying in 5 seconds...');
          setStatus('Connection lost - Retrying...');
          setTimeout(() => {
            console.log('Attempting to reconnect...');
            initializeAppWithLanguage(languageToUse);
          }, 5000); // Longer timeout
        } else {
          console.log('Normal or manual disconnection, not retrying');
          setStatus('Disconnected');
        }
      };

      ws.onerror = (error) => {
        console.error('WebSocket error:', error);
        isConnectingRef.current = false; // Reset connecting flag
        setStatus('Connection error');
      };
      
    } catch (error) {
      console.error('Initialization error:', error);
      isConnectingRef.current = false; // Reset connecting flag
      setStatus('Server not available');
    }
  };

  // Initialize app - health check and connect WebSocket
  const initializeApp = async () => {
    return initializeAppWithLanguage(targetLanguage);
  };

  // Optimized base64 to ArrayBuffer conversion
  const base64ToArrayBuffer = (base64) => {
    const binaryString = atob(base64);
    const bytes = new Uint8Array(binaryString.length);
    for (let i = 0; i < binaryString.length; i++) {
      bytes[i] = binaryString.charCodeAt(i);
    }
    return bytes.buffer;
  };

  // Convert PCM16 to Float32Array efficiently with optimized loop
  const convertPCM16ToFloat32 = (arrayBuffer) => {
    const samples = new Int16Array(arrayBuffer);
    const floatSamples = new Float32Array(samples.length);
    const factor = 1 / 32768.0;
    
    // Optimized conversion loop
    for (let i = 0; i < samples.length; i++) {
      floatSamples[i] = samples[i] * factor;
    }
    return floatSamples;
  };

  // Simple, direct audio playback - ZERO LATENCY
  const playAudioFromBase64 = async (base64Audio) => {
    try {
      console.log('Playing audio chunk, length:', base64Audio.length);
      initializeAudioContext();
      
      // Convert base64 to audio data
      const arrayBuffer = base64ToArrayBuffer(base64Audio);
      const floatSamples = convertPCM16ToFloat32(arrayBuffer);
      
      // Create audio buffer
      const audioBuffer = audioContextRef.current.createBuffer(1, floatSamples.length, 24000);
      audioBuffer.copyToChannel(floatSamples, 0);
      
      // Stop any currently playing audio
      if (audioSourceRef.current) {
        try {
          audioSourceRef.current.stop();
        } catch (e) {
          // Ignore errors when stopping
        }
      }
      
      // Create new source and play IMMEDIATELY
      const source = audioContextRef.current.createBufferSource();
      source.buffer = audioBuffer;
      source.connect(audioContextRef.current.destination);
      
      // Store reference
      audioSourceRef.current = source;
      
      // Start playing IMMEDIATELY - no delays, no queues
      source.start();
      
      // Set playing state
      if (!isPlayingRef.current) {
        isPlayingRef.current = true;
        setIsPlaying(true);
        setStatus('Playing response...');
      }
      
      // Handle end of audio
      source.onended = () => {
        isPlayingRef.current = false;
        setIsPlaying(false);
        audioSourceRef.current = null;
        setStatus('Ready to record');
      };
      
      console.log('Audio playing immediately, duration:', audioBuffer.duration);
      
    } catch (error) {
      console.error('Error playing audio:', error);
      isPlayingRef.current = false;
      setIsPlaying(false);
      setStatus('Ready to record');
    }
  };

  // Stop audio playback
  const stopAudioPlayback = () => {
    // Stop any currently playing audio
    if (audioSourceRef.current) {
      try {
        audioSourceRef.current.stop();
      } catch (e) {
        // Ignore errors when stopping
      }
      audioSourceRef.current = null;
    }
    
    // Reset state
    isPlayingRef.current = false;
    setIsPlaying(false);
    setStatus('Ready to record');
  };

  // Start recording
  const startRecording = async () => {
    try {
      console.log('Requesting microphone access...');
      const stream = await navigator.mediaDevices.getUserMedia({ 
        audio: {
          sampleRate: 24000, // Changed to 24kHz to match OpenAI requirements
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true
        } 
      });
      
      console.log('Microphone access granted');
      streamRef.current = stream;
      const mediaRecorder = new MediaRecorder(stream);
      mediaRecorderRef.current = mediaRecorder;
      
      const chunks = [];
      mediaRecorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          chunks.push(event.data);
          console.log('Audio chunk received:', event.data.size, 'bytes');
        }
      };

      mediaRecorder.onstop = () => {
        console.log('MediaRecorder stopped, processing audio...');
        const audioBlob = new Blob(chunks, { type: 'audio/webm' });
        console.log('Audio blob created:', audioBlob.size, 'bytes');
        convertAndSendAudio(audioBlob);
      };

      mediaRecorder.start(100); // Collect data every 100ms
      setIsRecording(true);
      setStatus('Recording...');
      console.log('Recording started successfully');
      
    } catch (error) {
      console.error('Recording error:', error);
      setStatus('Recording error - Check microphone permissions');
    }
  };

  // Stop recording
  const stopRecording = () => {
    console.log('Stop recording called - mediaRecorderRef:', !!mediaRecorderRef.current, 'isRecording:', isRecording);
    if (mediaRecorderRef.current && isRecording) {
      console.log('Stopping MediaRecorder...');
      mediaRecorderRef.current.stop();
      if (streamRef.current) {
        console.log('Stopping media tracks...');
        streamRef.current.getTracks().forEach(track => track.stop());
      }
      setIsRecording(false);
      setStatus('Processing...');
      console.log('Recording stopped, processing audio...');
    } else {
      console.log('Cannot stop recording - conditions not met');
    }
  };

  // Convert WebM audio to PCM16 and send to server
  const convertAndSendAudio = async (audioBlob) => {
    try {
      console.log('Starting audio conversion...');
      setStatus('Converting audio...');
      
      // Create audio context for conversion
      initializeAudioContext();
      
      // Convert blob to ArrayBuffer
      const arrayBuffer = await audioBlob.arrayBuffer();
      console.log('Audio array buffer created:', arrayBuffer.byteLength, 'bytes');
      
      // Decode the audio
      const audioBuffer = await audioContextRef.current.decodeAudioData(arrayBuffer);
      console.log('Audio decoded - duration:', audioBuffer.duration, 'seconds, sample rate:', audioBuffer.sampleRate);
      
      // Convert to PCM16 at 24kHz
      const pcm16Data = convertToPCM16(audioBuffer);
      console.log('Converted to PCM16:', pcm16Data.length, 'samples');
      
      // Convert to base64
      const base64Audio = arrayBufferToBase64(pcm16Data);
      console.log('Base64 audio created:', base64Audio.length, 'characters');
      
      // Send to server
      if (wsRef.current?.readyState === WebSocket.OPEN) {
        console.log('Sending audio to server...');
        const audioData = {
          type: 'audio_data',
          audio: base64Audio,
          timestamp: Date.now()
        };
        wsRef.current.send(JSON.stringify(audioData));
        setStatus('Audio sent');
        console.log('Audio sent successfully');
      } else {
        console.error('WebSocket not connected - cannot send audio');
        setStatus('Error: Not connected to server');
      }
      
    } catch (error) {
      console.error('Audio conversion error:', error);
      setStatus('Audio conversion error');
    }
  };

  // Convert AudioBuffer to PCM16 format
  const convertToPCM16 = (audioBuffer) => {
    const samples = audioBuffer.getChannelData(0); // Get mono channel
    const pcm16 = new Int16Array(samples.length);
    
    // Convert float32 to int16
    for (let i = 0; i < samples.length; i++) {
      const sample = Math.max(-1, Math.min(1, samples[i])); // Clamp to [-1, 1]
      pcm16[i] = sample < 0 ? sample * 0x8000 : sample * 0x7FFF; // Convert to 16-bit
    }
    
    return pcm16;
  };

  // Convert ArrayBuffer to base64
  const arrayBufferToBase64 = (buffer) => {
    let binary = '';
    const bytes = new Uint8Array(buffer);
    for (let i = 0; i < bytes.byteLength; i++) {
      binary += String.fromCharCode(bytes[i]);
    }
    return btoa(binary);
  };

  // Handle mouse/touch events for press and hold
  const handleMouseDown = () => {
    console.log('Mouse down - wsConnected:', wsConnected, 'isRecording:', isRecording, 'isPlaying:', isPlaying);
    isMouseDownRef.current = true;
    if (wsConnected && !isRecording && !isPlaying) {
      console.log('Starting recording...');
      startRecording();
    } else {
      console.log('Cannot start recording - conditions not met');
    }
  };

  const handleMouseUp = () => {
    console.log('Mouse up - isRecording:', isRecording);
    isMouseDownRef.current = false;
    if (isRecording) {
      console.log('Stopping recording...');
      stopRecording();
    }
  };

  // Handle touch events for mobile
  const handleTouchStart = (e) => {
    e.preventDefault();
    handleMouseDown();
  };

  const handleTouchEnd = (e) => {
    e.preventDefault();
    handleMouseUp();
  };

  // Initialize app on mount
  useEffect(() => {
    initializeApp();
    
    // Cleanup on unmount
    return () => {
      if (wsRef.current) {
        wsRef.current.close();
      }
      if (streamRef.current) {
        streamRef.current.getTracks().forEach(track => track.stop());
      }
      if (audioSourceRef.current) {
        audioSourceRef.current.stop();
      }
      if (audioContextRef.current) {
        audioContextRef.current.close();
      }
    };
  }, []);

  return (
    <div className="App">
      <div className="container">
        <h1>Voice Assistant</h1>
        
        {/* Language Selection */}
        <div className="language-selector">
          <label htmlFor="language-select">Response Language:</label>
          <select 
            id="language-select"
            value={targetLanguage} 
            onChange={(e) => handleLanguageChange(e.target.value)}
            disabled={isRecording || isPlaying}
          >
            {languages.map(lang => (
              <option key={lang.code} value={lang.code}>
                {lang.name}
              </option>
            ))}
          </select>
        </div>
        
        <div className="status">{status}</div>
        
        {/* Debug info */}
        <div className="debug-info" style={{fontSize: '0.8rem', opacity: 0.7, marginBottom: '1rem'}}>
          WebSocket: {wsConnected ? '✅ Connected' : '❌ Disconnected'} | 
          Recording: {isRecording ? '🔴 Active' : '⚪ Inactive'} | 
          Playing: {isPlaying ? '🔊 Active' : '⚪ Inactive'} |
          Language: {targetLanguage}
        </div>
        
        <div className="button-container">
          <button
            className={`record-button ${isRecording ? 'recording' : ''} ${isPlaying ? 'playing' : ''}`}
            onMouseDown={handleMouseDown}
            onMouseUp={handleMouseUp}
            onMouseLeave={handleMouseUp}
            onTouchStart={handleTouchStart}
            onTouchEnd={handleTouchEnd}
            disabled={!wsConnected || isPlaying}
          >
            {isRecording ? '🎤' : isPlaying ? '🔊' : '🎤'}
          </button>
          <div className="instruction">
            {isRecording ? 'Release to send' : isPlaying ? 'Playing response...' : 'Hold to record'}
          </div>
        </div>
      </div>
    </div>
  );
}

export default App;