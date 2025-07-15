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

# Calendar mapping for different service clusters
GHL_CALENDAR_MAP = {
    "Cluster 1": os.getenv("GHL_CALENDAR_CLUSTER_1"),
    "Cluster 2": os.getenv("GHL_CALENDAR_CLUSTER_2"),
    "Cluster 3": os.getenv("GHL_CALENDAR_CLUSTER_3"),
    "Cluster 4": os.getenv("GHL_CALENDAR_CLUSTER_4"),
}