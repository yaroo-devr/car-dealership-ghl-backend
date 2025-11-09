from openai import OpenAI
from config import OPENAI_API_KEY, GHL_CALENDAR_MAP
import logging
from typing import Dict, Any

logger = logging.getLogger(__name__)

client = OpenAI(api_key=OPENAI_API_KEY)

def get_date_from_string(day_string: str, current_date: str) -> str:
    """
    Convert natural language day to YYYY-MM-DD format
    Replicates "Convert To YYYY-MM-DD Format" node
    """
    import time
    
    # Start timing for the OpenAI API call
    api_start = time.time()
    print(f"🤖 START OpenAI Date Parsing API call for '{day_string}'")
    
    system_prompt = """You are a date parser. Your task is to convert natural language day expressions into YYYY-MM-DD format.

Rules:
- Return ONLY the date in YYYY-MM-DD format
- Use the provided current date as reference
- Handle German day names (Montag, Dienstag, Mittwoch, Donnerstag, Freitag, Samstag, Sonntag)
- Handle English day names (Monday, Tuesday, Wednesday, Thursday, Friday, Saturday, Sunday)
- Handle relative expressions like "today", "tomorrow", "next Monday", "this Friday"
- If the input is unclear or invalid, return the current date

Examples:
- "Montag" -> next Monday's date
- "tomorrow" -> tomorrow's date
- "Friday" -> next Friday's date
- "today" -> current date"""

    user_prompt = f"Current date: {current_date}\nDay string: {day_string}"
    
    try:
        # Time the actual OpenAI API request
        request_start = time.time()
        response = client.chat.completions.create(
            model="gpt-4.1",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            max_tokens=20,
            temperature=0.1
        )
        request_end = time.time()
        print(f"⏱️  HTTP REQUEST to OpenAI: {(request_end - request_start) * 1000:.2f}ms")
        
        # Time the response processing
        process_start = time.time()
        parsed_date = response.choices[0].message.content.strip()
        process_end = time.time()
        print(f"⏱️  Response processing: {(process_end - process_start) * 1000:.2f}ms")
        
        # Calculate total API call time
        api_end = time.time()
        total_api_time = (api_end - api_start) * 1000
        print(f"🤖 TOTAL OPENAI DATE PARSING API CALL TIME: {total_api_time:.2f}ms")
        
        logger.info(f"Parsed date '{day_string}' to '{parsed_date}'")
        return parsed_date
        
    except Exception as e:
        # Calculate time up to error
        if 'api_start' in locals():
            api_error_time = time.time()
            total_error_time = (api_error_time - api_start) * 1000
            print(f"❌ OPENAI DATE PARSING ERROR after {total_error_time:.2f}ms: {str(e)}")
        else:
            print(f"❌ OPENAI DATE PARSING ERROR (timing not available): {str(e)}")
            
        logger.error(f"Error parsing date: {str(e)}")
        return current_date  # Fallback to current date
    
def get_appointment_title_from_transcript(transcript: str) -> str:
    """
    Extract specific plumbing service from conversation transcript
    Replicates "Determine Specific Service (German)" node
    """
    import time
    
    # Start timing for the OpenAI API call
    api_start = time.time()
    print(f"🤖📋 START OpenAI Service Title Extraction API call")
    
    system_prompt = """You are a plumbing service specialist analyzing customer conversations. Your task is to determine the specific plumbing service needed based on the conversation transcript.

Extract the most specific and detailed service description from the conversation. Focus on:
- Type of plumbing issue (leak, blockage, installation, repair, etc.)
- Specific location/fixture (toilet, sink, bathtub, pipe, water heater, etc.)
- Brand/manufacturer if mentioned
- Urgency level if indicated

Return a clear, professional appointment title that a plumber would understand. Use German terms if the conversation is in German, English if in English.

Examples:
- "Toilet repair - Geberit system blockage"
- "Kitchen sink leak repair - urgent"
- "Water heater installation - Vaillant"
- "Bathroom drain cleaning"
- "Emergency pipe burst repair"

If the service is unclear from the transcript, return "General plumbing consultation"."""

    user_prompt = f"Conversation transcript:\n{transcript}"
    
    try:
        # Time the actual OpenAI API request
        request_start = time.time()
        response = client.chat.completions.create(
            model="gpt-4o",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            max_tokens=100,
            temperature=0.3
        )
        request_end = time.time()
        print(f"⏱️  HTTP REQUEST to OpenAI Service Title: {(request_end - request_start) * 1000:.2f}ms")
        
        # Time the response processing
        process_start = time.time()
        service_title = response.choices[0].message.content.strip()
        process_end = time.time()
        print(f"⏱️  Response processing: {(process_end - process_start) * 1000:.2f}ms")
        
        # Calculate total API call time
        api_end = time.time()
        total_api_time = (api_end - api_start) * 1000
        print(f"🤖📋 TOTAL OPENAI SERVICE TITLE API CALL TIME: {total_api_time:.2f}ms")
        
        logger.info(f"Extracted service title: {service_title}")
        return service_title
        
    except Exception as e:
        # Calculate time up to error
        if 'api_start' in locals():
            api_error_time = time.time()
            total_error_time = (api_error_time - api_start) * 1000
            print(f"❌ OPENAI SERVICE TITLE ERROR after {total_error_time:.2f}ms: {str(e)}")
        else:
            print(f"❌ OPENAI SERVICE TITLE ERROR (timing not available): {str(e)}")
            
        logger.error(f"Error extracting service title: {str(e)}")
        return "General plumbing consultation"  # Fallback
    
def format_availability(slots_json: Dict[str, Any]) -> str:
    """
    Format free slots JSON into comma-separated time list or "null"
    Replicates "Format Free Slots" node
    """
    import time
    
    # Start timing for the OpenAI API call
    api_start = time.time()
    print(f"🤖⏰ START OpenAI Format Availability API call")
    
    system_prompt = """You are a scheduling assistant. Your task is to format available appointment slots into a clean, readable format.

Input: JSON data containing available time slots
Output: Either a comma-separated list of times in HH:MM format, or "null" if no slots available

Rules:
- Extract time slots from the JSON data
- Convert to HH:MM format (24-hour)
- Sort chronologically
- Return comma-separated list (e.g., "09:00, 10:30, 14:00, 16:15")
- If no slots available, return exactly "null"
- Remove any duplicate times

Examples:
- Available slots -> "09:00, 10:30, 14:00"
- No slots -> "null"
- Single slot -> "10:00"
"""

    user_prompt = f"Available slots JSON:\n{slots_json}"
    
    try:
        # Time the actual OpenAI API request
        request_start = time.time()
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            max_tokens=150,
            temperature=0.1
        )
        request_end = time.time()
        print(f"⏱️  HTTP REQUEST to OpenAI Format Availability: {(request_end - request_start) * 1000:.2f}ms")
        
        # Time the response processing
        process_start = time.time()
        formatted_slots = response.choices[0].message.content.strip()
        process_end = time.time()
        print(f"⏱️  Response processing: {(process_end - process_start) * 1000:.2f}ms")
        
        # Calculate total API call time
        api_end = time.time()
        total_api_time = (api_end - api_start) * 1000
        print(f"🤖⏰ TOTAL OPENAI FORMAT AVAILABILITY API CALL TIME: {total_api_time:.2f}ms")
        
        logger.info(f"Formatted availability: {formatted_slots}")
        return formatted_slots
        
    except Exception as e:
        # Calculate time up to error
        if 'api_start' in locals():
            api_error_time = time.time()
            total_error_time = (api_error_time - api_start) * 1000
            print(f"❌ OPENAI FORMAT AVAILABILITY ERROR after {total_error_time:.2f}ms: {str(e)}")
        else:
            print(f"❌ OPENAI FORMAT AVAILABILITY ERROR (timing not available): {str(e)}")
            
        logger.error(f"Error formatting availability: {str(e)}")
        return "null"  # Fallback

def get_calendar_id_from_cluster(service_cluster: str) -> str:
    """
    Map service cluster to corresponding GHL Calendar ID
    Acts as logical router for different service types
    """
    # Use the calendar mapping from config
    calendar_id = GHL_CALENDAR_MAP.get(service_cluster, GHL_CALENDAR_MAP.get("Cluster 1"))
    
    if calendar_id:
        logger.info(f"Mapped cluster '{service_cluster}' to calendar '{calendar_id}'")
        return calendar_id
    
    # Fallback to OpenAI if mapping not found in config
    import time
    
    # Start timing for the OpenAI API call
    api_start = time.time()
    print(f"🤖📍 START OpenAI Calendar ID Mapping API call for '{service_cluster}'")
    
    system_prompt = f"""You are a service routing assistant for a plumbing company. Your task is to map service clusters to the appropriate calendar IDs.

Service Clusters and their Calendar IDs:
{GHL_CALENDAR_MAP}

Return ONLY the calendar ID string for the given cluster.
If cluster is not recognized, return "{GHL_CALENDAR_MAP.get('Cluster 1', 'cal_regular_123456')}" as default.
"""

    user_prompt = f"Service cluster: {service_cluster}"
    
    try:
        # Time the actual OpenAI API request
        request_start = time.time()
        response = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            max_tokens=50,
            temperature=0.1
        )
        request_end = time.time()
        print(f"⏱️  HTTP REQUEST to OpenAI Calendar Mapping: {(request_end - request_start) * 1000:.2f}ms")
        
        # Time the response processing
        process_start = time.time()
        calendar_id = response.choices[0].message.content.strip()
        process_end = time.time()
        print(f"⏱️  Response processing: {(process_end - process_start) * 1000:.2f}ms")
        
        # Calculate total API call time
        api_end = time.time()
        total_api_time = (api_end - api_start) * 1000
        print(f"🤖📍 TOTAL OPENAI CALENDAR MAPPING API CALL TIME: {total_api_time:.2f}ms")
        
        logger.info(f"AI mapped cluster '{service_cluster}' to calendar '{calendar_id}'")
        return calendar_id
        
    except Exception as e:
        # Calculate time up to error
        if 'api_start' in locals():
            api_error_time = time.time()
            total_error_time = (api_error_time - api_start) * 1000
            print(f"❌ OPENAI CALENDAR MAPPING ERROR after {total_error_time:.2f}ms: {str(e)}")
        else:
            print(f"❌ OPENAI CALENDAR MAPPING ERROR (timing not available): {str(e)}")
            
        logger.error(f"Error mapping cluster to calendar: {str(e)}")
        return GHL_CALENDAR_MAP.get("Cluster 1", "cal_regular_123456")  # Default fallback