// Configuration
const WS_URL = "ws://localhost:8000/ws";
const SAMPLE_RATE = 16000;
const CHANNELS = 1;

// Global state
let websocket = null;
let audioContext = null;
let mediaStream = null;
let scriptProcessor = null;
let isRecording = false;
let isConnected = false;

// DOM Elements
const recordButton = document.getElementById("recordButton");
const stopButton = document.getElementById("stopButton");
const disconnectButton = document.getElementById("disconnectButton");
const recordButtonText = document.getElementById("recordButtonText");
const statusIndicator = document.getElementById("statusIndicator");
const statusText = document.getElementById("statusText");
const transcript = document.getElementById("transcript");
const audioVisualizer = document.getElementById("audioVisualizer");

// Audio playback queue
const audioQueue = [];
let isPlayingAudio = false;

// Initialize on page load
document.addEventListener("DOMContentLoaded", () => {
  connectWebSocket();
  setupEventListeners();
});

// Setup event listeners
function setupEventListeners() {
  recordButton.addEventListener("click", startRecording);
  stopButton.addEventListener("click", stopRecording);
  disconnectButton.addEventListener("click", disconnect);
}

// Connect to WebSocket
function connectWebSocket() {
  updateStatus("Connecting...", false);
  addMessage("system", "Connecting to Incident Pilot server...");

  try {
    websocket = new WebSocket(WS_URL);

    websocket.onopen = () => {
      updateStatus("Connected", true);
      isConnected = true;
      recordButton.disabled = false;
      disconnectButton.style.display = "inline-flex";
      addMessage(
        "system",
        'Connected to Incident Pilot. Click "Start Recording" to report an incident.'
      );
    };

    websocket.onmessage = async (event) => {
      if (event.data instanceof Blob) {
        // Audio data received
        handleAudioResponse(event.data);
      } else {
        // JSON message received
        try {
          const data = JSON.parse(event.data);
          handleJsonMessage(data);
        } catch (e) {
          console.error("Error parsing message:", e);
        }
      }
    };

    websocket.onerror = (error) => {
      console.error("WebSocket error:", error);
      addMessage(
        "error",
        "Connection error occurred. Please refresh the page."
      );
    };

    websocket.onclose = () => {
      updateStatus("Disconnected", false);
      isConnected = false;
      recordButton.disabled = true;
      disconnectButton.style.display = "none";
      addMessage(
        "system",
        "Disconnected from server. Refresh the page to reconnect."
      );

      if (isRecording) {
        stopRecording();
      }
    };
  } catch (error) {
    console.error("Error connecting to WebSocket:", error);
    addMessage(
      "error",
      "Failed to connect to server. Please check if the backend is running."
    );
  }
}

// Handle JSON messages
function handleJsonMessage(data) {
  switch (data.type) {
    case "connected":
      addMessage("system", data.content);
      break;
    case "text":
      addMessage("ai", data.content);
      break;
    case "error":
      addMessage("error", data.content);
      break;
    default:
      console.log("Unknown message type:", data);
  }
}

// Handle audio response
async function handleAudioResponse(blob) {
  try {
    const arrayBuffer = await blob.arrayBuffer();
    audioQueue.push(arrayBuffer);
    playNextAudio();
  } catch (error) {
    console.error("Error handling audio response:", error);
  }
}

// Play audio from queue
async function playNextAudio() {
  if (isPlayingAudio || audioQueue.length === 0) {
    return;
  }

  isPlayingAudio = true;
  const audioData = audioQueue.shift();

  try {
    if (!audioContext) {
      audioContext = new (window.AudioContext || window.webkitAudioContext)({
        sampleRate: 24000,
      });
    }

    // Convert PCM to AudioBuffer
    const audioBuffer = audioContext.createBuffer(
      1, // mono
      audioData.byteLength / 2, // 16-bit samples
      24000 // sample rate
    );

    const channelData = audioBuffer.getChannelData(0);
    const view = new DataView(audioData);

    for (let i = 0; i < channelData.length; i++) {
      const int16 = view.getInt16(i * 2, true);
      channelData[i] = int16 / 32768.0;
    }

    const source = audioContext.createBufferSource();
    source.buffer = audioBuffer;
    source.connect(audioContext.destination);

    source.onended = () => {
      isPlayingAudio = false;
      playNextAudio();
    };

    source.start();
  } catch (error) {
    console.error("Error playing audio:", error);
    isPlayingAudio = false;
    playNextAudio();
  }
}

// Start recording
async function startRecording() {
  if (!isConnected) {
    addMessage("error", "Not connected to server");
    return;
  }

  try {
    // Initialize audio context
    if (!audioContext) {
      audioContext = new (window.AudioContext || window.webkitAudioContext)({
        sampleRate: SAMPLE_RATE,
      });
    }

    // Get microphone access
    mediaStream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: CHANNELS,
        sampleRate: SAMPLE_RATE,
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      },
    });

    const source = audioContext.createMediaStreamSource(mediaStream);

    // Create script processor for audio processing
    const bufferSize = 4096;
    scriptProcessor = audioContext.createScriptProcessor(
      bufferSize,
      CHANNELS,
      CHANNELS
    );

    scriptProcessor.onaudioprocess = (event) => {
      if (
        !isRecording ||
        !websocket ||
        websocket.readyState !== WebSocket.OPEN
      ) {
        return;
      }

      const inputData = event.inputBuffer.getChannelData(0);
      const pcmData = convertFloat32ToInt16(inputData);

      // Send to backend via WebSocket
      websocket.send(pcmData.buffer);
    };

    source.connect(scriptProcessor);
    scriptProcessor.connect(audioContext.destination);

    isRecording = true;
    recordButton.classList.add("recording");
    recordButtonText.textContent = "Recording...";
    stopButton.style.display = "inline-flex";
    recordButton.style.display = "none";
    audioVisualizer.style.display = "block";

    addMessage("user", "Started recording. Speak now to report the incident.");
  } catch (error) {
    console.error("Error starting recording:", error);
    addMessage(
      "error",
      "Failed to access microphone. Please grant microphone permissions."
    );
  }
}

// Stop recording
function stopRecording() {
  isRecording = false;

  if (scriptProcessor) {
    scriptProcessor.disconnect();
    scriptProcessor = null;
  }

  if (mediaStream) {
    mediaStream.getTracks().forEach((track) => track.stop());
    mediaStream = null;
  }

  recordButton.classList.remove("recording");
  recordButtonText.textContent = "Start Recording";
  stopButton.style.display = "none";
  recordButton.style.display = "inline-flex";
  audioVisualizer.style.display = "none";

  addMessage("user", "Stopped recording.");
}

// Disconnect from server
function disconnect() {
  if (isRecording) {
    stopRecording();
  }

  if (websocket) {
    websocket.send(JSON.stringify({ type: "stop" }));
    websocket.close();
  }

  addMessage("system", "Disconnected from server.");
}

// Convert Float32Array to Int16Array (PCM)
function convertFloat32ToInt16(float32Array) {
  const int16Array = new Int16Array(float32Array.length);
  for (let i = 0; i < float32Array.length; i++) {
    const s = Math.max(-1, Math.min(1, float32Array[i]));
    int16Array[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
  }
  return int16Array;
}

// Update connection status
function updateStatus(text, connected) {
  statusText.textContent = text;
  if (connected) {
    statusIndicator.classList.add("connected");
  } else {
    statusIndicator.classList.remove("connected");
  }
}

// Add message to transcript
function addMessage(type, content) {
  const messageDiv = document.createElement("div");
  messageDiv.className = `message ${type}-message`;

  let prefix = "";
  switch (type) {
    case "system":
      prefix = "<strong>System:</strong> ";
      break;
    case "ai":
      prefix = "<strong>AI Pilot:</strong> ";
      break;
    case "user":
      prefix = "<strong>You:</strong> ";
      break;
    case "error":
      prefix = "<strong>Error:</strong> ";
      break;
  }

  messageDiv.innerHTML = prefix + escapeHtml(content);
  transcript.appendChild(messageDiv);
  transcript.scrollTop = transcript.scrollHeight;
}

// Escape HTML to prevent XSS
function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text;
  return div.innerHTML;
}

// Handle page unload
window.addEventListener("beforeunload", () => {
  if (isRecording) {
    stopRecording();
  }
  if (websocket) {
    websocket.close();
  }
});
