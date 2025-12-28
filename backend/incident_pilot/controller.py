import os
import asyncio
import traceback
from google import genai
from google.genai import types
from .config import MODEL, get_system_instruction
from .model import IncidentModel
from .view import IncidentView

class IncidentController:
    def __init__(self, model: IncidentModel, view: IncidentView):
        self.model = model
        self.view = view
        self.stop_event = asyncio.Event()
        self.audio_in_queue = asyncio.Queue()
        self.out_queue = asyncio.Queue(maxsize=5)
        
        self.client = genai.Client(
            http_options={"api_version": "v1beta"},
            api_key=os.environ.get("GEMINI_API_KEY"),
        )
        
        self.config = types.LiveConnectConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Zephyr")
                )
            ),
            system_instruction=get_system_instruction(),
            thinking_config=types.ThinkingConfig(include_thoughts=False, thinking_budget=0),
            tools=[
                types.Tool(
                    function_declarations=[
                        types.FunctionDeclaration(
                            name="save_to_csv_tool",
                            description="Saves incident details to a CSV file after user confirms all information is correct.",
                            parameters={
                                "type": "object",
                                "properties": {
                                    "details_json": {
                                        "type": "string",
                                        "description": "JSON string containing incident details with fields: reporter_name, reporter_role, victim_name, date, time, location, severity, victim_condition, responder_condition, incident_type, no_of_people"
                                    }
                                },
                                "required": ["details_json"]
                            }
                        )
                    ]
                )
            ]
        )
        self.session = None

    async def send_audio_to_api(self, audio_data: bytes):
        """Send audio data from frontend to Gemini API"""
        await self.out_queue.put({"data": audio_data, "mime_type": "audio/pcm"})

    async def send_text_to_api(self, text: str):
        """Send text message to Gemini API"""
        if self.session:
            self.view.print_debug(f"Sending text: '{text}'")
            await self.session.send_client_content(
                turns=[types.Content(parts=[types.Part(text=text)])],
                turn_complete=True
            )

    async def send_realtime_to_api(self):
        """Forward audio from queue to Gemini API"""
        while not self.stop_event.is_set():
            try:
                msg = await asyncio.wait_for(self.out_queue.get(), timeout=1.0)
                await self.session.send_realtime_input(
                    audio=types.Blob(data=msg["data"], mime_type=msg["mime_type"])
                )
            except asyncio.TimeoutError:
                continue

    async def handle_api_responses(self, websocket=None):
        """Handle responses from Gemini API and send to frontend via WebSocket"""
        self.view.print_debug("handle_api_responses loop started")
        while not self.stop_event.is_set():
            try:
                async for response in self.session.receive():
                    if self.stop_event.is_set():
                        break
                    
                    # Handle tool calls
                    if response.tool_call:
                        for call in response.tool_call.function_calls:
                            self.view.print_debug(f"Executing tool: {call.name}")
                            result = "Tool not found"
                            if call.name == "save_to_csv_tool":
                                result = await self.model.save_to_csv_tool(**call.args)
                            
                            self.view.print_debug(f"Tool result: {result}")
                            await self.session.send_tool_response(
                                tool_response=types.ToolResponse(
                                    function_responses=[
                                        types.FunctionResponse(
                                            name=call.name,
                                            id=call.id,
                                            response={"result": result},
                                        )
                                    ],
                                )
                            )

                    # Handle server content (audio and text responses)
                    if response.server_content and response.server_content.model_turn:
                        for part in response.server_content.model_turn.parts:
                            if part.inline_data:
                                # Send audio to frontend via WebSocket
                                self.audio_in_queue.put_nowait(part.inline_data.data)
                                if websocket:
                                    await websocket.send_bytes(part.inline_data.data)
                            if part.text:
                                self.view.print_ai_message(part.text)
                                # Send text to frontend via WebSocket
                                if websocket:
                                    await websocket.send_json({
                                        "type": "text",
                                        "content": part.text
                                    })
            except Exception as e:
                if not self.stop_event.is_set():
                    self.view.print_debug(f"Error in handle_api_responses: {e}")
                    await asyncio.sleep(1)

    async def start_session(self, websocket=None):
        """Start a Gemini Live session"""
        try:
            self.session = await self.client.aio.live.connect(model=MODEL, config=self.config).__aenter__()
            self.view.print_debug("Gemini session started")
            
            # Start background tasks
            self.api_sender_task = asyncio.create_task(self.send_realtime_to_api())
            self.api_response_task = asyncio.create_task(self.handle_api_responses(websocket))
            
            return True
        except Exception as e:
            self.view.print_debug(f"Error starting session: {e}")
            traceback.print_exc()
            return False

    async def stop_session(self):
        """Stop the Gemini Live session"""
        self.stop_event.set()
        
        if hasattr(self, 'api_sender_task'):
            self.api_sender_task.cancel()
        if hasattr(self, 'api_response_task'):
            self.api_response_task.cancel()
        
        if self.session:
            try:
                await self.session.__aexit__(None, None, None)
            except:
                pass
        
        self.view.print_debug("Session stopped")