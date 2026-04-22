import os
from dotenv import load_dotenv

load_dotenv()

# GHL Configuration
GHL_API_KEY = os.getenv("GHL_API_KEY")
GHL_LOCATION_ID = os.getenv("GHL_LOCATION_ID")
GHL_ASSIGNED_USER_ID = os.getenv("GHL_ASSIGNED_USER_ID")
GHL_UNASSIGNED_CONTACT_ID = os.getenv("GHL_UNASSIGNED_CONTACT_ID")

# OpenAI Configuration
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

# Single GHL Calendar ID used for all appointment operations
GHL_CALENDAR_ID = os.getenv("GHL_CALENDAR_ID")