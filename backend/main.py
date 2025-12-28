import os
import logging
from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from incident_pilot.model import IncidentModel
from incident_pilot.view import IncidentView
from incident_pilot.controller import IncidentController

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = FastAPI(title="Incident Management API")

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify exact origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Store active sessions
active_sessions = {}


@app.get("/")
async def root():
    return {
        "message": "Incident Management API",
        "status": "online",
        "endpoints": {
            "websocket": "/ws",
            "health": "/health"
        }
    }


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "active_sessions": len(active_sessions)
    }


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """
    WebSocket endpoint for real-time audio streaming with Gemini API
    
    Flow:
    1. Frontend connects
    2. Backend establishes Gemini Live session
    3. Frontend sends audio chunks
    4. Backend forwards to Gemini
    5. Gemini responses (audio/text) sent back to frontend
    """
    await websocket.accept()
    session_id = id(websocket)
    
    logger.info(f"WebSocket connection established: {session_id}")
    
    # Initialize MVC components for this session
    model = IncidentModel()
    view = IncidentView()
    controller = IncidentController(model, view)
    
    active_sessions[session_id] = controller
    
    try:
        # Start Gemini Live session
        session_started = await controller.start_session(websocket)
        
        if not session_started:
            await websocket.send_json({
                "type": "error",
                "content": "Failed to start Gemini session"
            })
            await websocket.close()
            return
        
        # Send connection success message
        await websocket.send_json({
            "type": "connected",
            "content": "Incident Pilot is ready. Start speaking to report an incident."
        })
        
        # Main loop: receive audio from frontend
        while True:
            try:
                # Receive message from frontend
                message = await websocket.receive()
                
                if "bytes" in message:
                    # Audio data received
                    audio_data = message["bytes"]
                    logger.debug(f"Received audio chunk: {len(audio_data)} bytes")
                    
                    # Send to Gemini API
                    await controller.send_audio_to_api(audio_data)
                
                elif "text" in message:
                    # Text message received (could be commands or text input)
                    import json
                    try:
                        data = json.loads(message["text"])
                        
                        if data.get("type") == "text":
                            # User sent text message
                            await controller.send_text_to_api(data.get("content", ""))
                        
                        elif data.get("type") == "stop":
                            # User requested to stop
                            logger.info("Stop requested by user")
                            break
                    
                    except json.JSONDecodeError:
                        # Plain text message
                        await controller.send_text_to_api(message["text"])
            
            except WebSocketDisconnect:
                logger.info(f"WebSocket disconnected: {session_id}")
                break
            
            except Exception as e:
                logger.error(f"Error in WebSocket loop: {e}")
                await websocket.send_json({
                    "type": "error",
                    "content": str(e)
                })
    
    except Exception as e:
        logger.error(f"WebSocket error: {e}")
        try:
            await websocket.send_json({
                "type": "error",
                "content": str(e)
            })
        except:
            pass
    
    finally:
        # Cleanup
        logger.info(f"Cleaning up session: {session_id}")
        await controller.stop_session()
        if session_id in active_sessions:
            del active_sessions[session_id]
        
        try:
            await websocket.close()
        except:
            pass


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )