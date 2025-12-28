import logging

class IncidentView:
    def __init__(self):
        self.logger = logging.getLogger(__name__)

    def print_ai_message(self, text: str):
        self.logger.info(f"AI: {text}")

    def print_debug(self, message: str):
        self.logger.debug(f"DEBUG: {message}")