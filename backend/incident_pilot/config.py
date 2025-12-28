import os
from dotenv import load_dotenv

load_dotenv()

# --- Configuration ---
CHANNELS = int(os.environ.get("CHANNELS", 1))
SEND_SAMPLE_RATE = int(os.environ.get("SEND_SAMPLE_RATE", 16000))
RECEIVE_SAMPLE_RATE = int(os.environ.get("RECEIVE_SAMPLE_RATE", 24000))
CHUNK_SIZE = int(os.environ.get("CHUNK_SIZE", 1024))
MODEL = os.environ.get("MODEL", "gemini-2.5-flash-native-audio-preview-12-2025")
CSV_FILENAME = os.environ.get("CSV_FILENAME", "incidents.csv")


def get_system_instruction():
    system_instruction_file = os.environ.get("SYSTEM_INSTRUCTION_FILE", "system_instruction.txt")
    with open(system_instruction_file, "r") as f:
        return f.read()
