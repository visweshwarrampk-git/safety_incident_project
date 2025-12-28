import os
import json
import csv
import datetime
from .config import CSV_FILENAME

class IncidentModel:
    def __init__(self, csv_filename=CSV_FILENAME):
        self.csv_filename = csv_filename

    async def save_to_csv_tool(self, details_json: str):
        """Saves incident details to a CSV file."""
        try:
            details = json.loads(details_json)
            file_exists = os.path.isfile(self.csv_filename)
            fields = [
                "timestamp", "reporter_name", "reporter_role", "victim_name", 
                "date", "time", "location", "severity", "victim_condition", 
                "responder_condition", "incident_type", "no_of_people"
            ]
            
            with open(self.csv_filename, mode='a', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=fields)
                if not file_exists:
                    writer.writeheader()
                
                data = {field: details.get(field, "N/A") for field in fields}
                data["timestamp"] = datetime.datetime.now().isoformat()
                writer.writerow(data)
            return "Incident saved to CSV successfully."
        except Exception as e:
            return f"Error saving to CSV: {str(e)}"
    
    @property
    def save_to_csv_tool_declaration(self):
        """Returns the tool declaration for Gemini API"""
        return {
            "name": "save_to_csv_tool",
            "description": "Saves incident details to a CSV file after user confirms all information is correct.",
            "parameters": {
                "type": "object",
                "properties": {
                    "details_json": {
                        "type": "string",
                        "description": "JSON string containing incident details with fields: reporter_name, reporter_role, victim_name, date, time, location, severity, victim_condition, responder_condition, incident_type, no_of_people"
                    }
                },
                "required": ["details_json"]
            }
        }