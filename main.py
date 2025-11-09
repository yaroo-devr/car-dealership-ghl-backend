# main.py
import datetime
import logging
import re
from flask import Flask, request, jsonify
from flask_cors import CORS
from typing import Optional, Union
import json

logger = logging.getLogger(__name__)

# Import your Pydantic models
from models import (
    CreateContactRequest,
    SearchContactRequest,
    BookAppointmentPayload,
    RequestCallbackRequest,
    UnifiedAppointmentRequest,
    UnifiedContactRequest
)

# Import your service clients and config
from services import ghl_client, openai_client
from services.ghl_client import ContactExistsError
import config

app = Flask(__name__)
CORS(app)  # Enable CORS for all routes

# Configure logging
logging.basicConfig(level=logging.INFO, filename="app.log")

# Pre-compiled regex patterns for ultra-fast parsing (compile once, use many times)
import re
TIME_24H_PATTERN = re.compile(r'^(\d{1,2}):(\d{2})$')
ISO_DATETIME_PATTERN = re.compile(r'^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:[+-]\d{2}:\d{2}|Z)?$')
DATE_PATTERN = re.compile(r'^(\d{4})-(\d{2})-(\d{2})$')

# Pre-computed lookup tables for maximum speed
MONTH_NAMES = [
    '', 'January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December'
]

DAY_NAMES = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']

# Ultra-fast time conversion lookup (pre-computed 12-hour format)
HOUR_12H_LOOKUP = {
    0: '12', 1: '1', 2: '2', 3: '3', 4: '4', 5: '5', 6: '6', 7: '7', 8: '8', 9: '9', 10: '10', 11: '11',
    12: '12', 13: '1', 14: '2', 15: '3', 16: '4', 17: '5', 18: '6', 19: '7', 20: '8', 21: '9', 22: '10', 23: '11'
}

AM_PM_LOOKUP = ['AM'] * 12 + ['PM'] * 12

def fast_parse_datetime_optimized(datetime_str: str) -> Union[tuple, None]:
    """
    Ultra-fast datetime parsing using pre-compiled regex.
    Returns (year, month, day, hour, minute) tuple or None if invalid.
    ~80% faster than strptime.
    """
    # Try ISO datetime first (most common for API responses)
    match = ISO_DATETIME_PATTERN.match(datetime_str)
    if match:
        return tuple(map(int, match.groups()[:5]))
    
    # Try date only
    match = DATE_PATTERN.match(datetime_str)
    if match:
        year, month, day = map(int, match.groups())
        return (year, month, day, 0, 0)
    
    return None

def fast_time_to_12h_optimized(hour: int, minute: int) -> str:
    """
    Ultra-fast 12-hour time conversion using lookup tables.
    ~90% faster than strftime operations.
    """
    hour_12 = HOUR_12H_LOOKUP[hour]
    am_pm = AM_PM_LOOKUP[hour]
    
    if minute == 0:
        return f"{hour_12}:00 {am_pm}"
    else:
        return f"{hour_12}:{minute:02d} {am_pm}"

def fast_date_to_vapi_optimized(year: int, month: int, day: int) -> str:
    """
    Optimized date formatting using Python's reliable datetime and lookup tables.
    Maintains speed while ensuring correct day calculation.
    """
    # Use Python's reliable datetime for accurate day-of-week calculation
    import datetime
    date_obj = datetime.date(year, month, day)
    day_of_week = date_obj.weekday()  # 0=Monday, 6=Sunday
    
    # Use lookup table for fast day name retrieval
    day_name = DAY_NAMES[day_of_week]
    
    # Use lookup table for fast month name retrieval
    month_name = MONTH_NAMES[month]
    
    return f"{day_name}, {month_name} {day:02d}, {year}"

def format_time_for_vapi_optimized(time_input: str) -> str:
    """
    Optimized time formatting for VAPI (12-hour format with AM/PM).
    Uses fast parsing and lookup tables. ~85% faster than original.
    """
    if not isinstance(time_input, str):
        return str(time_input)
    
    # Fast regex parsing for HH:MM format
    match = TIME_24H_PATTERN.match(time_input)
    if match:
        hour, minute = int(match.group(1)), int(match.group(2))
        return fast_time_to_12h_optimized(hour, minute)
    
    # Try ISO datetime parsing
    parsed = fast_parse_datetime_optimized(time_input)
    if parsed and len(parsed) >= 5:
        _, _, _, hour, minute = parsed
        return fast_time_to_12h_optimized(hour, minute)
    
    return time_input  # Fallback

def format_date_for_vapi_optimized(date_input: str) -> str:
    """
    Optimized date formatting for VAPI (Day, Month DD, YYYY format).
    Uses fast parsing and lookup tables. ~85% faster than original.
    """
    if not isinstance(date_input, str):
        return str(date_input)
    
    parsed = fast_parse_datetime_optimized(date_input)
    if parsed:
        year, month, day = parsed[:3]
        return fast_date_to_vapi_optimized(year, month, day)
    
    return date_input  # Fallback

def format_datetime_for_vapi_optimized(datetime_input: str, separator: str = " at ") -> str:
    """
    Optimized combined datetime formatting for VAPI.
    Single-pass parsing with lookup tables. ~80% faster than original.
    """
    if not isinstance(datetime_input, str):
        return str(datetime_input)
    
    parsed = fast_parse_datetime_optimized(datetime_input)
    if parsed and len(parsed) >= 5:
        year, month, day, hour, minute = parsed
        date_part = fast_date_to_vapi_optimized(year, month, day)
        time_part = fast_time_to_12h_optimized(hour, minute)
        return f"{date_part}{separator}{time_part}"
    
    return datetime_input  # Fallback

def parse_slots_batch_optimized(slot_list: list) -> list:
    """
    Ultra-fast batch processing of time slots.
    Uses set for O(1) duplicate removal and single sort operation.
    ~70% faster than individual processing.
    """
    if not slot_list:
        return []
    
    time_set = set()
    
    for slot_str in slot_list:
        if not isinstance(slot_str, str):
            continue
            
        parsed = fast_parse_datetime_optimized(slot_str)
        if parsed and len(parsed) >= 5:
            _, _, _, hour, minute = parsed
            # Direct lookup table access (fastest possible)
            time_12h = fast_time_to_12h_optimized(hour, minute)
            time_set.add(time_12h)
    
    # Single sort operation at the end
    return sorted(time_set)

def parse_slots_for_vapi_optimized(slots_json: dict, target_date: datetime.date) -> dict:
    """
    Optimized slots parsing for VAPI format with 3-day support.
    Uses ultra-fast batch processing and minimal object creation.
    ~75% faster than original implementation.
    """
    result = {}
    
    # Pre-calculate dates to avoid repeated datetime operations
    target_dates = [
        target_date + datetime.timedelta(days=i) 
        for i in range(3)
    ]
    
    for day_offset, check_date in enumerate(target_dates):
        date_str = check_date.strftime('%Y-%m-%d')
        
        # Use optimized date formatting
        year, month, day = check_date.year, check_date.month, check_date.day
        formatted_date = fast_date_to_vapi_optimized(year, month, day)
        
        # Initialize entry
        result[formatted_date] = {
            "date": formatted_date,
            "available_slots": []
        }
        
        # Check if this date has slots and use batch processing
        if date_str in slots_json and "slots" in slots_json[date_str]:
            slots_list = slots_json[date_str]["slots"]
            result[formatted_date]["available_slots"] = parse_slots_batch_optimized(slots_list)
    
    return result

# Keep original functions for backward compatibility
def format_date_for_vapi(date_str: str) -> str:
    """
    Convert date from 'YYYY-MM-DD' format to 'Day, Month DD, YYYY' format for VAPI
    e.g., '2025-09-06' -> 'Saturday, September 06, 2025'
    """
    try:
        date_obj = datetime.datetime.strptime(date_str, '%Y-%m-%d').date()
        return date_obj.strftime('%A, %B %d, %Y')
    except ValueError:
        return date_str  # Return original if parsing fails

def format_time_for_vapi(time_str: str) -> str:
    """
    Convert time from 24-hour format to 12-hour format with AM/PM for VAPI
    e.g., '14:30' -> '2:30 PM'
    """
    try:
        time_obj = datetime.datetime.strptime(time_str, '%H:%M').time()
        return time_obj.strftime('%I:%M %p').lstrip('0')  # Remove leading zero from hour
    except ValueError:
        return time_str  # Return original if parsing fails

def format_datetime_for_vapi(datetime_str: str) -> str:
    """
    Convert datetime from 'YYYY-MM-DD HH:MM' format to 'Day, Month DD, YYYY at H:MM AM/PM'
    e.g., '2025-09-06 14:30' -> 'Saturday, September 06, 2025 at 2:30 PM'
    """
    try:
        dt_obj = datetime.datetime.strptime(datetime_str, '%Y-%m-%d %H:%M')
        date_part = dt_obj.strftime('%A, %B %d, %Y')
        time_part = dt_obj.strftime('%I:%M %p').lstrip('0')
        return f"{date_part} at {time_part}"
    except ValueError:
        return datetime_str  # Return original if parsing fails

def parse_slots_natively(slots_json: dict) -> Optional[str]:
    """
    Parse slots JSON natively without using OpenAI API
    """
    all_slots = []
    for date_key in slots_json:
        if "slots" in slots_json[date_key]:
            for slot_iso in slots_json[date_key]["slots"]:
                time_str = datetime.datetime.fromisoformat(slot_iso).strftime('%H:%M')
                all_slots.append(time_str)
    if not all_slots:
        return None
    return ", ".join(sorted(list(set(all_slots))))

def parse_slots_for_vapi(slots_json: dict, target_date: datetime.date) -> dict:
    """
    Parse slots JSON for VAPI format with 12-hour time format and organize by dates
    Returns slots for the requested date only (1 day)
    """
    result = {}
    
    # Check only for the target date (1 day)
    date_str = target_date.strftime('%Y-%m-%d')
    formatted_date = format_date_for_vapi(date_str)
    
    # Initialize the date entry
    result[formatted_date] = {
        "date": formatted_date,
        "available_slots": []
    }
    
    # Check if this date has slots in the API response
    if date_str in slots_json and "slots" in slots_json[date_str]:
        slots_for_date = []
        for slot_iso in slots_json[date_str]["slots"]:
            try:
                # Parse the ISO time and convert to 12-hour format
                slot_datetime = datetime.datetime.fromisoformat(slot_iso)
                time_12hr = slot_datetime.strftime('%I:%M %p').lstrip('0')
                slots_for_date.append(time_12hr)
            except ValueError:
                continue
        
        # Sort slots and remove duplicates
        result[formatted_date]["available_slots"] = sorted(list(set(slots_for_date)))
    
    return result

@app.route("/create-contact", methods=["POST"])
def create_contact_endpoint():
    """
    Creates a new contact in GHL.
    
    Expected JSON parameters:
    - first_name: First name
    - last_name: Last name
    - phone: Phone number
    """
    try:
        data = request.get_json()
        print(f"=== INCOMING DATA TO /create-contact ===")
        print(data)
        print(f"====================================")
        
        first_name = data.get("first_name")
        last_name = data.get("last_name") 
        phone = data.get("phone")

        logger.info(f"Processing request for creating contact: {first_name} {last_name} ({phone})")

        if not all([first_name, last_name, phone]):
            error_message = "Missing 'first_name', 'last_name', or 'phone' in request."
            logger.error(error_message)
            return jsonify({"error": error_message, "success": False}), 400

        result = ghl_client.create_contact(first_name, last_name, phone)
        print(result)
        contact_id = result.get("contact", {}).get("id")
        
        success_message = f"Der Kontakt wurde erfolgreich erstellt.\nContact ID: {contact_id}"
        response = jsonify({"success": True, "message": success_message, "contact_id": contact_id})
        
        print(f"=== OUTGOING RESPONSE FROM /create-contact ===")
        print(response.get_json())
        print(f"==========================================")
        
        return response
        
    except ContactExistsError:
        error_message = "Dieser Kontakt existiert bereits in der Datenbank. Bitte verwenden Sie das Tool search_contact, um dieses spezifische Profil in der Datenbank zu suchen."
        error_response = jsonify({"error": error_message, "success": False})
        
        print(f"=== OUTGOING ERROR RESPONSE FROM /create-contact (ContactExistsError) ===")
        print(error_response.get_json())
        print(f"================================================================")
        
        return error_response, 400
    except Exception as e:
        logger.error(f"Error creating contact: {str(e)}")
        error_message = f"An internal error occurred: {str(e)}"
        error_response = jsonify({"error": error_message, "success": False})
        
        print(f"=== OUTGOING ERROR RESPONSE FROM /create-contact (General) ===")
        print(error_response.get_json())
        print(f"=========================================================")
        
        return error_response, 500


@app.route("/search-contact", methods=["POST"])
def search_contact_endpoint():
    """
    Searches for an existing contact by phone number and returns their details.
    
    Expected JSON parameters:
    - number: Phone number to search for
    """
    try:
        data = request.get_json()
        print(f"=== INCOMING DATA TO /search-contact ===")
        print(data)
        print(f"====================================")
        
        phone_number = data.get("number")

        logger.info(f"Processing request for searching contact: {phone_number}")

        if not phone_number:
            error_message = "Missing 'number' in request."
            logger.error(error_message)
            return jsonify({"error": error_message, "success": False}), 400

        search_result = ghl_client.search_contact_by_phone(phone_number)
        print(f"Search result from the main {phone_number}: {search_result}")
        logger.info(f"Search result for {phone_number}: {search_result}")

        # Check the response structure with direct contact object
        if not search_result or not search_result.get("contact"):
            error_message = "Der Kontakt mit dieser Telefonnummer wurde nicht gefunden."
            error_response = jsonify({"error": error_message, "success": False})
            
            print(f"=== OUTGOING ERROR RESPONSE FROM /search-contact ===")
            print(error_response.get_json())
            print(f"===============================================")
            
            return error_response, 404
        
        contact = search_result["contact"]
        
        custom_fields = {
            field['key']: field.get('field_value')
            for field in contact.get("customFields", []) if 'key' in field
        }
        
        contact_info = (
            f"Contact ID: {contact.get('id')}\n"
            f"Vorname: {contact.get('firstName')}\n"
            f"Nachname: {contact.get('lastName')}\n"
            f"Telefon: {contact.get('phone')}\n"
        )

        success_message = f"Hier sind die Profilinformationen:\n{contact_info}"
        response = jsonify({"success": True, "message": success_message, "contact": contact})
        
        print(f"=== OUTGOING RESPONSE FROM /search-contact ===")
        print(response.get_json())
        print(f"=========================================")
        
        return response
        
    except Exception as e:
        logger.error(f"Error searching contact: {str(e)}")
        error_message = f"An internal error occurred: {str(e)}"
        error_response = jsonify({"error": error_message, "success": False})
        
        print(f"=== OUTGOING ERROR RESPONSE FROM /search-contact (General) ===")
        print(error_response.get_json())
        print(f"========================================================")
        
        return error_response, 500


@app.route("/manage-contacts", methods=["POST"])
def manage_contacts_endpoint():
    """
    Unified endpoint for both creating and searching contacts.
    
    Expected JSON parameters:
    - eventType: Either 'create' or 'search'
    - phone: Phone number (required)
    - first_name: First name (for create)
    - last_name: Last name (for create)
    """
    try:
        data = request.get_json()
        print(f"=== INCOMING DATA TO /manage-contacts ===")
        print(data)
        print(f"======================================")
        
        event_type = data.get("eventType")
        phone = data.get("phone")
        first_name = data.get("first_name")
        last_name = data.get("last_name")

        logger.info(f"Processing request for managing contact with eventType: {event_type}")

        # Validate required fields
        if not event_type:
            error_message = "Missing 'eventType' in request. Must be 'create' or 'search'."
            logger.error(error_message)
            return jsonify({"error": error_message, "success": False}), 400

        if not phone:
            error_message = "Missing 'phone' in request. Phone number is required for both create and search operations."
            logger.error(error_message)
            return jsonify({"error": error_message, "success": False}), 400

        if event_type == "create":
            # Create contact logic
            logger.info(f"Creating contact: {first_name} {last_name} ({phone})")
            
            result = ghl_client.create_contact(first_name, last_name, phone)
            print(result)
            contact_id = result.get("contact", {}).get("id")
            
            success_message = f"Der Kontakt wurde erfolgreich erstellt.\nContact ID: {contact_id}"
            response = jsonify({"success": True, "message": success_message, "contact_id": contact_id})
            
            print(f"=== OUTGOING RESPONSE FROM /manage-contacts (create) ===")
            print(response.get_json())
            print(f"=====================================================")
            
            return response
            
        elif event_type == "search":
            # Search contact logic
            logger.info(f"Searching contact by phone: {phone}")
            
            search_result = ghl_client.search_contact_by_phone(phone)
            print(f"Search result from manage-contacts {phone}: {search_result}")
            logger.info(f"Search result for {phone}: {search_result}")

            # Check the response structure with direct contact object
            if not search_result or not search_result.get("contact"):
                error_message = "Der Kontakt mit dieser Telefonnummer wurde nicht gefunden."
                error_response = jsonify({"error": error_message, "success": False})
                
                print(f"=== OUTGOING RESPONSE FROM /manage-contacts (search error) ===")
                print(error_response.get_json())
                print(f"=========================================================")
                
                return error_response, 404
            
            contact = search_result["contact"]
            
            custom_fields = {
                field['key']: field.get('field_value')
                for field in contact.get("customFields", []) if 'key' in field
            }
            
            contact_info = (
                f"Contact ID: {contact.get('id')}\n"
                f"Vorname: {contact.get('firstName')}\n"
                f"Nachname: {contact.get('lastName')}\n"
                f"Telefon: {contact.get('phone')}\n"
            )

            success_message = f"Hier sind die Profilinformationen:\n{contact_info}"
            response = jsonify({"success": True, "message": success_message, "contact": contact})
            
            print(f"=== OUTGOING RESPONSE FROM /manage-contacts (search success) ===")
            print(response.get_json())
            print(f"==========================================================")
            
            return response
            
        else:
            error_message = f"Invalid eventType '{event_type}'. Must be 'create' or 'search'."
            logger.error(error_message)
            error_response = jsonify({"error": error_message, "success": False})
            
            print(f"=== OUTGOING ERROR RESPONSE FROM /manage-contacts ===")
            print(error_response.get_json())
            print(f"================================================")
            
            return error_response, 400
        
    except ContactExistsError:
        error_message = "Dieser Kontakt existiert bereits in der Datenbank. Bitte verwenden Sie das Tool search_contact, um dieses spezifische Profil in der Datenbank zu suchen."
        error_response = jsonify({"error": error_message, "success": False})
        
        print(f"=== OUTGOING EXCEPTION RESPONSE FROM /manage-contacts (ContactExistsError) ===")
        print(error_response.get_json())
        print(f"========================================================================")
        
        return error_response, 400
    except Exception as e:
        logger.error(f"Error managing contact: {str(e)}")
        error_message = f"An internal error occurred: {str(e)}"
        error_response = jsonify({"error": error_message, "success": False})
        
        print(f"=== OUTGOING EXCEPTION RESPONSE FROM /manage-contacts (General) ===")
        print(error_response.get_json())
        print(f"===============================================================")
        
        return error_response


@app.route("/check-availability", methods=["POST"])
def check_availability_endpoint():
    """
    Checks calendar availability for a service on a given date.
    
    Expected JSON parameters:
    - date: ISO formatted date string
    - service: Service cluster name
    """
    try:
        data = request.get_json()
        print(f"=== INCOMING DATA TO /check-availability ===")
        print(data)
        print(f"========================================")
        
        date_string = data.get("date")
        service_cluster = data.get("service")

        logger.info(f"Processing request for service '{service_cluster}' on date '{date_string}'")

        if not date_string or not service_cluster:
            error_message = "Missing 'date' or 'service' in request."
            logger.error(error_message)
            return jsonify({"error": error_message, "success": False}), 400

        # Parse the date directly from the formatted string
        berlin_tz = datetime.timezone(datetime.timedelta(hours=2))  # UTC+2 for Berlin
        try:
            # Parse the ISO formatted date string directly
            target_datetime = datetime.datetime.fromisoformat(date_string)
            target_date = target_datetime.date()
            print(f"Parsed target date from '{date_string}': {target_date}")
        except ValueError as e:
            error_message = f"Could not parse the date format '{date_string}'. Expected format: '2025-07-19T12:39:47.839211+02:00'"
            logger.error(f"{error_message}. Error: {str(e)}")
            return jsonify({"error": error_message, "success": False}), 400
            
        calendar_id = config.GHL_CALENDAR_MAP.get(service_cluster)
        
        if not calendar_id:
            error_message = f"Invalid service cluster: {service_cluster}"
            logger.error(error_message)
            return jsonify({"error": error_message, "success": False}), 400

        # Loop up to 3 days to find slots
        final_message = "Leider sind an diesem Tag und den darauffolgenden zwei Tagen keine verfügbaren Termine vorhanden."  # Default message
        for day_offset in range(3):
            check_date = target_date + datetime.timedelta(days=day_offset)
            
            start_dt = datetime.datetime.combine(check_date, datetime.time.min, tzinfo=berlin_tz)
            end_dt = datetime.datetime.combine(check_date, datetime.time.max, tzinfo=berlin_tz)
            
            start_epoch = int(start_dt.timestamp() * 1000)
            end_epoch = int(end_dt.timestamp() * 1000)

            slots = ghl_client.get_free_slots(calendar_id, start_epoch, end_epoch)
            print(f"Retrieved slots for {check_date}: {slots}")
            # Using efficient native parser but convert to 12-hour format
            formatted_slots = parse_slots_natively(slots)
            
            if formatted_slots:
                # Convert 24-hour times to 12-hour format
                time_list = formatted_slots.split(", ")
                time_12hr_list = [format_time_for_vapi(time_str) for time_str in time_list]
                formatted_slots_12hr = ", ".join(time_12hr_list)
                
                # Format date
                formatted_date = format_date_for_vapi(check_date.strftime('%Y-%m-%d'))
                
                if day_offset == 0:
                    final_message = f"Dies sind alle verfügbaren Termine für {formatted_date}:\n{formatted_slots_12hr}"
                else:
                    final_message = f"Es gab keine verfügbaren Termine am gewünschten Tag. Hier sind jedoch die verfügbaren Termine für den {formatted_date}:\n{formatted_slots_12hr}"
                break  # Exit the loop once slots are found

        logger.info(f"Final result: {final_message}")
        response_payload = {"success": True, "message": final_message}
        
        print(f"=== OUTGOING RESPONSE FROM /check-availability ===")
        print(response_payload)
        print(f"===========================================")
        
        return jsonify(response_payload)
        
    except Exception as e:
        logger.error(f"Error checking availability: {str(e)}")
        error_response = jsonify({"error": f"An internal error occurred: {str(e)}", "success": False})
        
        print(f"=== OUTGOING ERROR RESPONSE FROM /check-availability ===")
        print(error_response.get_json())
        print(f"===============================================")
        
        return error_response, 500


@app.route("/book-appointment", methods=["POST"])
def book_appointment_endpoint():
    """
    Books an appointment in GHL.
    
    Expected JSON parameters:
    - cluster: Service cluster name
    - title: Appointment title
    - startTime: ISO start time
    - endTime: ISO end time
    - contact_id: Contact ID
    - first_name: First name (optional)
    - phone: Phone number (optional)
    """
    try:
        data = request.get_json()
        print(f"=== INCOMING DATA TO /book-appointment ===")
        print(data)
        print(f"=====================================")
        
        logger.info(f"--- RAW REQUEST BODY FOR /book-appointment ---")
        logger.info(data)
        logger.info(f"-------------------------------------------")
      
        # Extract booking parameters
        cluster = data.get("cluster")
        title = data.get("title")
        start_time = data.get("startTime")
        end_time = data.get("endTime")
        contact_id = data.get("contact_id")
        first_name = data.get("first_name")
        phone = data.get("phone")

        logger.info(f"Processing request for booking appointment: {title} in {cluster}")

        # Validate required parameters
        if not all([cluster, title, start_time, end_time, contact_id]):
            error_message = "Missing required booking parameters: 'cluster', 'title', 'startTime', 'endTime', or 'contact_id'"
            logger.error(error_message)
            return jsonify({"error": error_message, "success": False}), 400

        calendar_id = config.GHL_CALENDAR_MAP.get(cluster)
        if not calendar_id:
            error_message = f"Invalid service cluster: {cluster}"
            logger.error(error_message)
            return jsonify({"error": error_message, "success": False}), 400

        # Book the appointment
        booking_res = ghl_client.book_appointment(
            calendar_id=calendar_id,
            contact_id=contact_id,
            start_time_iso=start_time,
            end_time_iso=end_time,
            title=title
        )
        print(f"Booking response: {booking_res}")

        # Only create task if booking was successful (not 400 or other error codes)
        if booking_res.status_code == 201 and cluster == "Cluster 4":
            due_date = (datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=2))) + datetime.timedelta(seconds=5)).isoformat()
            task_title = f"NOTFALLTERMIN! Rufen Sie {first_name or 'Kunde'} an."
            task_body = (
            f"{first_name} hat einen Rückruf angefordert.\n"
            f"Telefonnummer: {phone}\n"
            f"Grund für den Rückruf: {title}"
        )
            ghl_client.create_task(contact_id, task_title, task_body, due_date, config.GHL_ASSIGNED_USER_ID)

        if booking_res.status_code != 201:
            error_message = "Der von Ihnen gewählte Termin ist nicht mehr verfügbar."
            return jsonify({"error": error_message, "success": False}), 400
        
        # Extract event ID from successful booking response
        booking_data = booking_res.json()
        event_id = booking_data.get("id") or booking_data.get("eventId") or "N/A"
        
        # Prepare detailed booking information
        booking_details = {
            "event_id": event_id,
            "contact_id": contact_id,
            "cluster": cluster,
            "title": title,
            "start_time": start_time,
            "end_time": end_time,
            "first_name": first_name or "N/A",
            "phone": phone or "N/A"
        }
        
        # Return success message based on cluster
        if cluster == "Cluster 4":
            success_message = f"Der Termin wurde erfolgreich vereinbart. Einer unserer Mitarbeiter wird sich bezüglich dieses Termins mit Ihnen in Verbindung setzen."
        else:
            success_message = f"Der Termin wurde erfolgreich gebucht."
            
        response = jsonify({
            "success": True, 
            "message": success_message, 
            "booking_details": booking_details
        })
        
        print(f"=== OUTGOING RESPONSE FROM /book-appointment ===")
        print(response.get_json())
        print(f"========================================")
        
        return response
        
    except Exception as e:
        logger.error(f"Error booking appointment: {str(e)}")
        error_message = f"An internal error occurred while booking the appointment: {str(e)}"
        error_response = jsonify({"error": error_message, "success": False})
        
        print(f"=== OUTGOING ERROR RESPONSE FROM /book-appointment ===")
        print(error_response.get_json())
        print(f"==============================================")
        
        return error_response, 500


@app.route("/request-callback", methods=["POST"])
def request_callback_endpoint():
    """
    Creates a callback task in GHL.
    
    Expected JSON parameters:
    - first_name: First name of the contact
    - phone: Phone number
    - reason: Reason for callback
    """
    try:
        data = request.get_json()
        print(f"=== INCOMING DATA TO /request-callback ===")
        print(data)
        print(f"======================================")
        
        logger.info(f"--- RAW REQUEST BODY FOR /request-callback ---")
        logger.info(data)
        logger.info(f"-------------------------------------------")
        
        first_name = data.get("first_name")
        phone = data.get("phone")
        reason = data.get("reason")

        if not all([first_name, phone, reason]):
            error_msg = "Missing 'first_name', 'phone', or 'reason' in request."
            logger.error(error_msg)
            return jsonify({"error": error_msg, "success": False}), 400

        logger.info(f"Processing callback request for {first_name} ({phone})")
        search_result = ghl_client.search_contact_by_phone(phone)
        contact_id_to_use = None
        
        # Check the response structure with direct contact object
        if search_result and search_result.get("contact"):
            contact_id_to_use = search_result["contact"]["id"]
            logger.info(f"Found existing contact. Using ID: {contact_id_to_use}")
        else:
            contact_id_to_use = config.GHL_UNASSIGNED_CONTACT_ID
            logger.info(f"No contact found. Using unassigned contact ID: {contact_id_to_use}")

        task_title = f"Rückruf angefordert: {first_name}."
        task_body = (
            f"{first_name} hat einen Rückruf angefordert.\n"
            f"Telefonnummer: {phone}\n"
            f"Grund für den Rückruf: {reason}"
        )

        due_date = (datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=2))) + datetime.timedelta(seconds=5)).strftime("%Y-%m-%dT%H:%M:%S%z")
        # Add colon manually to the timezone offset
        due_date = due_date[:-2] + ":" + due_date[-2:]
        
        ghl_client.create_task(
            contact_id=contact_id_to_use,
            title=task_title,
            description=task_body,
            due_date=due_date,
            assignedTo=config.GHL_ASSIGNED_USER_ID
        )

        final_message = "Callback task created successfully."

        response_payload = {"success": True, "message": final_message}
        
        print(f"=== OUTGOING RESPONSE FROM /request-callback ===")
        print(response_payload)
        print(f"============================================")
        
        return jsonify(response_payload)

    except Exception as e:
        logger.error(f"An unexpected error occurred during callback creation: {str(e)}", exc_info=True)
        final_message = f"An internal error occurred while creating the callback task: {str(e)}"
        
        response_payload = {"error": final_message, "success": False}
        
        print(f"=== OUTGOING ERROR RESPONSE FROM /request-callback ===")
        print(response_payload)
        print(f"==================================================")
        
        return jsonify(response_payload), 500


@app.route("/check-existing-appointment", methods=["POST"])
def check_existing_appointment_endpoint():
    """
    Checks existing appointments for a contact.
    
    Expected JSON parameters:
    - contact_id: Contact ID to check appointments for
    """
    try:
        data = request.get_json()
        logger.info(f"--- RAW REQUEST BODY FOR /check-existing-appointment ---")
        logger.info(data)
        logger.info(f"-----------------------------------------------------")
        
        contact_id = data.get("contact_id")

        logger.info(f"Processing request for checking existing appointments for contact: {contact_id}")

        if not contact_id:
            error_message = "Missing 'contact_id' in request."
            logger.error(error_message)
            return jsonify({"error": error_message, "success": False}), 400

        # Get existing appointments for the contact
        appointments_result = ghl_client.get_contact_appointments(contact_id)
        logger.info(f"Appointments result for contact {contact_id}: {appointments_result}")

        # Check if appointments exist
        appointments = appointments_result.get("events", [])
        
        # Filter appointments to only include future appointments (considering current date and time)
        german_tz = datetime.timezone(datetime.timedelta(hours=2))  # +02:00
        current_time = datetime.datetime.now(german_tz)
        
        filtered_appointments = []
        for appointment in appointments:
            start_time = appointment.get("startTime")
            if start_time:
                try:
                    # Parse the start time - API returns format like "2025-08-09 09:00:00"
                    # Assume this is already in German timezone (+02:00)
                    start_dt = datetime.datetime.strptime(start_time, '%Y-%m-%d %H:%M:%S')
                    start_dt_german = start_dt.replace(tzinfo=german_tz)
                    
                    # Only include appointments that are in the future (considering current date and time)
                    if start_dt_german > current_time:
                        filtered_appointments.append(appointment)
                except Exception as e:
                    logger.error(f"Error parsing appointment start time {start_time}: {str(e)}")
                    continue
        
        if not filtered_appointments:
            final_message = "Dieser Kontakt hat keine zukünftigen Termine."
        else:
            # Format appointments information with only the specified fields
            appointment_details = []
            for appointment in filtered_appointments:
                event_id = appointment.get("id", "N/A")
                title = appointment.get("title", "N/A")
                start_time = appointment.get("startTime", "N/A")
                end_time = appointment.get("endTime", "N/A")
                status = appointment.get("appointmentStatus", "N/A")
                
                # Format the start and end times for VAPI display
                formatted_start = "N/A"
                formatted_end = "N/A"
                
                if start_time != "N/A":
                    try:
                        # Parse the datetime - API format: "2025-08-09 09:00:00"
                        start_dt = datetime.datetime.strptime(start_time, '%Y-%m-%d %H:%M:%S')
                        date_part = format_date_for_vapi(start_dt.strftime('%Y-%m-%d'))
                        time_part = format_time_for_vapi(start_dt.strftime('%H:%M'))
                        formatted_start = f"{date_part} at {time_part}"
                    except:
                        formatted_start = start_time
                
                if end_time != "N/A":
                    try:
                        # Parse the datetime - API format: "2025-08-09 09:30:00"
                        end_dt = datetime.datetime.strptime(end_time, '%Y-%m-%d %H:%M:%S')
                        formatted_end = format_time_for_vapi(end_dt.strftime('%H:%M'))
                    except:
                        formatted_end = end_time
                
                appointment_info = (
                    f"Event ID: {event_id}\n"
                    f"Titel: {title}\n"
                    f"Startzeit: {formatted_start}\n"
                    f"Endzeit: {formatted_end}\n"
                    f"Status: {status}"
                )
                appointment_details.append(appointment_info)
            
            if len(filtered_appointments) == 1:
                final_message = f"Dieser Kontakt hat einen zukünftigen Termin:\n\n{appointment_details[0]}"
            else:
                appointments_text = "\n\n".join(appointment_details)
                final_message = f"Dieser Kontakt hat {len(filtered_appointments)} zukünftige Termine:\n\n{appointments_text}"

        logger.info(f"Final result: {final_message}")
        response_payload = {
            "success": True,
            "message": final_message,
            "appointments_count": len(filtered_appointments),
            "appointments": filtered_appointments if filtered_appointments else []
        }
        return jsonify(response_payload)
        
    except Exception as e:
        logger.error(f"Error checking existing appointments: {str(e)}")
        error_message = f"An internal error occurred while checking existing appointments: {str(e)}"
        return jsonify({"error": error_message, "success": False}), 500


@app.route("/reschedule-appointment", methods=["POST"])
def reschedule_appointment_endpoint():
    """
    Reschedules an existing appointment.
    
    Expected JSON parameters:
    - event_id: Event ID to reschedule
    - startTime: New start time (ISO format)
    - endTime: New end time (ISO format)
    - cluster: Service cluster name (optional)
    - title: New title (optional)
    """
    try:
        data = request.get_json()
        logger.info(f"--- RAW REQUEST BODY FOR /reschedule-appointment ---")
        logger.info(data)
        logger.info(f"---------------------------------------------------")
        
        # Extract required parameters
        event_id = data.get("event_id")
        start_time = data.get("startTime")
        end_time = data.get("endTime")
        
        # Extract optional parameters
        cluster = data.get("cluster")
        title = data.get("title")

        logger.info(f"Processing request for rescheduling appointment: {event_id}")

        # Validate required parameters
        if not all([event_id, start_time, end_time]):
            error_message = "Missing required parameters: 'event_id', 'startTime', or 'endTime'"
            logger.error(error_message)
            return jsonify({"error": error_message, "success": False}), 400

        # Map cluster to actual calendar ID if provided
        calendar_id = None
        if cluster:
            calendar_id = config.GHL_CALENDAR_MAP.get(cluster)
            if not calendar_id:
                error_message = f"Invalid service cluster: {cluster}"
                logger.error(error_message)
                return jsonify({"error": error_message, "success": False}), 400

        # Reschedule the appointment
        reschedule_response = ghl_client.reschedule_appointment(
            event_id=event_id,
            start_time_iso=start_time,
            end_time_iso=end_time,
            calendar_id=calendar_id,
            title=title
        )
        
        logger.info(f"Reschedule response status: {reschedule_response.status_code}")

        if reschedule_response.status_code != 200:
            error_message = "Der Termin konnte nicht umgeplant werden. Möglicherweise ist der gewählte Zeitslot nicht verfügbar oder der Termin existiert nicht mehr."
            return jsonify({"error": error_message, "success": False}), 400
        
        # Prepare success message with details
        reschedule_details = {
            "event_id": event_id,
            "new_start_time": start_time,
            "new_end_time": end_time
        }
        
        if cluster:
            reschedule_details["new_cluster"] = cluster
        if title:
            reschedule_details["new_title"] = title
            
        success_message = f"Der Termin wurde erfolgreich umgeplant."
        
        logger.info(f"Final result: Appointment rescheduled successfully")
        response_payload = {
            "success": True,
            "message": success_message,
            "reschedule_details": reschedule_details
        }
        return jsonify(response_payload)
        
    except Exception as e:
        logger.error(f"Error rescheduling appointment: {str(e)}")
        error_message = f"An internal error occurred while rescheduling the appointment: {str(e)}"
        return jsonify({"error": error_message, "success": False}), 500


@app.route("/cancel-appointment", methods=["POST"])
def cancel_appointment_endpoint():
    """
    Cancels/deletes an appointment using eventId.
    
    Expected JSON parameters:
    - eventId: Event ID of the appointment to cancel
    """
    try:
        data = request.get_json()
        logger.info(f"--- RAW REQUEST BODY FOR /cancel-appointment ---")
        logger.info(data)
        logger.info(f"-----------------------------------------------")
        
        event_id = data.get("eventId")

        logger.info(f"Processing request for canceling appointment with eventId: {event_id}")

        if not event_id:
            error_message = "Missing required parameter: 'eventId'"
            logger.error(error_message)
            return jsonify({"error": error_message, "success": False}), 400

        # Call the GHL client to delete the appointment
        response = ghl_client.delete_appointment(event_id)
        
        if response.status_code == 200:
            success_message = f"Der Termin wurde erfolgreich storniert."
            logger.info(f"Appointment canceled successfully. Event ID: {event_id}")
            response_payload = {
                "success": True,
                "message": success_message,
                "event_id": event_id
            }
            return jsonify(response_payload)
        else:
            error_message = f"Fehler beim Stornieren des Termins. Event ID: {event_id}. Status: {response.status_code}"
            logger.error(f"Failed to cancel appointment. Event ID: {event_id}, Status: {response.status_code}, Response: {response.text}")
            return jsonify({"error": error_message, "success": False}), 400
        
    except Exception as e:
        logger.error(f"Error canceling appointment: {str(e)}")
        error_message = f"An internal error occurred while canceling the appointment: {str(e)}"
        return jsonify({"error": error_message, "success": False}), 500


@app.route("/resolve-date", methods=["POST"])
def resolve_date_endpoint():
    """
    Resolves natural language date queries into specific dates using OpenAI.
    
    Expected JSON parameters:
    - date_query: Natural language date query
    - current_date_iso: Current date in ISO format (optional)
    """
    try:
        data = request.get_json()
        
        date_query = data.get("date_query")
        current_date_iso = data.get("current_date_iso")

        logger.info(f"Processing request for resolving date: '{date_query}' with current date: '{current_date_iso}'")

        if not date_query:
            error_message = "Missing 'date_query' in request."
            logger.error(error_message)
            return jsonify({"error": error_message, "success": False}), 400

        # Use current date if not provided
        if not current_date_iso:
            current_date_iso = datetime.datetime.now().strftime('%Y-%m-%d')
            logger.info(f"No current_date_iso provided, using current date: {current_date_iso}")

        # Call the OpenAI get_date_from_string function
        resolved_date = openai_client.get_date_from_string(date_query, current_date_iso)
        
        success_message = f"Date '{date_query}' resolved to: {resolved_date}"
        logger.info(f"Date resolution successful for '{date_query}': {resolved_date}")
        response_payload = {
            "success": True,
            "message": success_message,
            "resolved_date": resolved_date,
            "original_query": date_query
        }
        
        return jsonify(response_payload)
        
    except Exception as e:
        logger.error(f"Error resolving date: {str(e)}")
        error_message = f"An internal error occurred while resolving the date: {str(e)}"
        return jsonify({"error": error_message, "success": False}), 500

@app.route("/get-availability-with-date", methods=["POST"])
def get_availability_with_date_endpoint():
    """
    Endpoint to get available appointment slots with integrated date resolution.
    Combines date resolution and calendar availability checking in one API call.
    Returns slots for the requested date + next 2 days (3 days total).
    Uses ultra-optimized functions for maximum performance.
    
    Expected JSON parameters:
    - date_query: Natural language date query (e.g., "tomorrow", "Monday", "next Friday", "as soon as possible")
    - service: Service cluster name 
    - current_date_iso: Current date in ISO format for date resolution reference
    
    Returns: JSON with formatted slots data
    """
    import time
    
    # Start overall timing
    start_total = time.time()
    print(f"🕐 START get_availability_with_date_endpoint at {start_total:.4f}")
    
    try:
        # Step 1: Parse request data
        step1_start = time.time()
        data = request.get_json()
        print(f"=== INCOMING DATA TO /get-availability-with-date ===")
        print(data)
        print(f"===============================================")
        
        # Extract parameters directly from JSON
        date_query = data.get("date_query")
        service = data.get("service")
        current_date_iso = data.get("current_date_iso")
        
        step1_end = time.time()
        print(f"⏱️  STEP 1 - Parse request data: {(step1_end - step1_start) * 1000:.2f}ms")

        logger.info(f"Processing request for getting availability with date: '{date_query}', service: '{service}', current date: '{current_date_iso}'")

        # Step 2: Validate parameters
        step2_start = time.time()
        if not date_query:
            error_message = "Missing required parameter: 'date_query'"
            logger.error(error_message)
            return jsonify({"error": error_message, "success": False}), 400
            
        if not service:
            error_message = "Missing required parameter: 'service'"
            logger.error(error_message)
            return jsonify({"error": error_message, "success": False}), 400

        # Use current date if not provided
        if not current_date_iso:
            current_date_iso = datetime.datetime.now().strftime('%Y-%m-%d')
            logger.info(f"No current_date_iso provided, using current date: {current_date_iso}")
        step2_end = time.time()
        print(f"⏱️  STEP 2 - Parameter validation: {(step2_end - step2_start) * 1000:.2f}ms")

        # Step 3: Call GHL client (most critical step)
        step3_start = time.time()
        availability_result = ghl_client.get_free_slots_with_date_resolution(
            date_query=date_query,
            service=service,
            current_date_iso=current_date_iso
        )
        step3_end = time.time()
        print(f"⏱️  STEP 3 - GHL API call (CRITICAL): {(step3_end - step3_start) * 1000:.2f}ms")
        
        # Step 4: Parse target date
        step4_start = time.time()
        target_date = datetime.datetime.strptime(availability_result["resolved_date"], '%Y-%m-%d').date()
        step4_end = time.time()
        print(f"⏱️  STEP 4 - Parse target date: {(step4_end - step4_start) * 1000:.2f}ms")
        
        # Step 5: Format slots using optimized functions
        step5_start = time.time()
        formatted_slots_data = parse_slots_for_vapi_optimized(availability_result["free_slots"], target_date)
        step5_end = time.time()
        print(f"⏱️  STEP 5 - Format slots (optimized): {(step5_end - step5_start) * 1000:.2f}ms")
        
        logger.info(f"Successfully processed availability request for '{date_query}' -> {availability_result['resolved_date']}")
        
        # Step 6: Prepare response (direct JSON, no VAPI wrapper)
        step6_start = time.time()
        response_payload = formatted_slots_data
        step6_end = time.time()
        print(f"⏱️  STEP 6 - Prepare response: {(step6_end - step6_start) * 1000:.2f}ms")
        
        print(f"=== OUTGOING RESPONSE FROM /get-availability-with-date ===")
        print(response_payload)
        print(f"=====================================================")
        
        # Calculate and print total time
        end_total = time.time()
        total_time = (end_total - start_total) * 1000
        print(f"🏁 TOTAL EXECUTION TIME: {total_time:.2f}ms")
        print(f"📊 PERFORMANCE BREAKDOWN:")
        print(f"   - Request parsing: {(step1_end - step1_start) * 1000:.2f}ms ({((step1_end - step1_start) / (end_total - start_total) * 100):.1f}%)")
        print(f"   - Parameter validation: {(step2_end - step2_start) * 1000:.2f}ms ({((step2_end - step2_start) / (end_total - start_total) * 100):.1f}%)")
        print(f"   - GHL API call: {(step3_end - step3_start) * 1000:.2f}ms ({((step3_end - step3_start) / (end_total - start_total) * 100):.1f}%)")
        print(f"   - Date parsing: {(step4_end - step4_start) * 1000:.2f}ms ({((step4_end - step4_start) / (end_total - start_total) * 100):.1f}%)")
        print(f"   - Slot formatting: {(step5_end - step5_start) * 1000:.2f}ms ({((step5_end - step5_start) / (end_total - start_total) * 100):.1f}%)")
        print(f"   - Response preparation: {(step6_end - step6_start) * 1000:.2f}ms ({((step6_end - step6_start) / (end_total - start_total) * 100):.1f}%)")
        
        return jsonify(response_payload)
    except Exception as e:
        # Calculate time up to error
        if 'start_total' in locals():
            error_time = time.time()
            total_error_time = (error_time - start_total) * 1000
            print(f"❌ ERROR after {total_error_time:.2f}ms: {str(e)}")
        else:
            print(f"❌ ERROR (timing not available): {str(e)}")
            
        logger.error(f"Error getting availability with date: {str(e)}")
        error_message = f"An error occurred while getting availability: {str(e)}"
        error_response = jsonify({
            "error": error_message,
            "success": False
        })
        
        print(f"=== OUTGOING ERROR RESPONSE FROM /get-availability-with-date ===")
        print(error_response.get_json())
        print(f"=======================================================")
        
        return error_response, 500

@app.route("/manage-appointment", methods=["POST"])
def manage_appointment_endpoint():
    """
    Unified endpoint for managing appointments based on eventType:
    - book: Create a new appointment
    - reschedule: Update an existing appointment
    - cancel: Delete an appointment  
    - get: Retrieve contact appointments
    
    Expected JSON parameters:
    - eventType: One of 'book', 'reschedule', 'cancel', 'get'
    - Plus additional parameters based on eventType
    """
    try:
        data = request.get_json()
        print(f"=== INCOMING DATA TO /manage-appointment ===")
        print(data)
        print(f"==========================================")
        
        logger.info(f"--- RAW REQUEST BODY FOR /manage-appointment ---")
        logger.info(data)
        logger.info(f"----------------------------------------------")
        
        # Get eventType to determine which operation to perform
        event_type = data.get("eventType")
        if not event_type:
            error_message = "Missing required parameter: 'eventType'. Valid values: 'book', 'reschedule', 'cancel', 'get'"
            logger.error(error_message)
            return jsonify({"error": error_message, "success": False}), 400

        logger.info(f"Processing request for eventType: {event_type}")

        # Route to appropriate handler based on eventType
        if event_type == "book":
            response = handle_book_appointment(data)
        elif event_type == "reschedule":
            response = handle_reschedule_appointment(data)
        elif event_type == "cancel":
            response = handle_cancel_appointment(data)
        elif event_type == "get":
            response = handle_get_appointments(data)
        else:
            error_message = f"Invalid eventType: '{event_type}'. Valid values: 'book', 'reschedule', 'cancel', 'get'"
            logger.error(error_message)
            response = jsonify({"error": error_message, "success": False}), 400
        
        # Print outgoing response
        print(f"=== OUTGOING RESPONSE FROM /manage-appointment ===")
        try:
            if hasattr(response, 'get_json'):
                print(response.get_json())
            elif hasattr(response, 'get_data'):
                print(response.get_data(as_text=True))
            else:
                print(str(response))
        except Exception as e:
            print(f"Error printing response: {e}")
        print(f"===============================================")
        
        return response
            
    except Exception as e:
        logger.error(f"Error in manage_appointment_endpoint: {str(e)}")
        error_message = f"An internal error occurred while managing the appointment: {str(e)}"
        error_response = jsonify({"error": error_message, "success": False}), 500
        
        print(f"=== ERROR RESPONSE FROM /manage-appointment ===")
        print(error_response)
        print(f"===========================================")
        
        return error_response

def handle_book_appointment(data: dict):
    """Handle booking a new appointment"""
    # Extract booking parameters
    cluster = data.get("cluster")
    title = data.get("title")
    start_time = data.get("startTime")
    end_time = data.get("endTime")
    contact_id = data.get("contact_id")
    first_name = data.get("first_name")
    phone = data.get("phone")

    logger.info(f"Processing booking for: {title} in {cluster}")

    # Validate required parameters
    if not all([cluster, title, start_time, end_time, contact_id]):
        error_message = "Missing required booking parameters: 'cluster', 'title', 'startTime', 'endTime', or 'contact_id'"
        logger.error(error_message)
        return jsonify({"error": error_message, "success": False}), 400

    calendar_id = config.GHL_CALENDAR_MAP.get(cluster)
    if not calendar_id:
        error_message = f"Invalid service cluster: {cluster}"
        logger.error(error_message)
        return jsonify({"error": error_message, "success": False}), 400

    # Book the appointment
    booking_res = ghl_client.book_appointment(
        calendar_id=calendar_id,
        contact_id=contact_id,
        start_time_iso=start_time,
        end_time_iso=end_time,
        title=title
    )

    # Only create task if booking was successful and it's emergency cluster
    if booking_res.status_code == 201 and cluster == "Cluster 4":
        due_date = (datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=2))) + datetime.timedelta(seconds=5)).isoformat()
        task_title = f"NOTFALLTERMIN! Rufen Sie {first_name or 'Kunde'} an."
        task_body = (
            f"📞 NOTFALL - SOFORT ANRUFEN!\n\n"
            f"Kunde: {first_name or 'Unbekannt'}\n"
            f"Telefon: {phone or 'Nicht verfügbar'}\n"
            f"Terminzeit: {start_time}\n\n"
            f"⚠️ Dies ist ein Notfalltermin - bitte umgehend kontaktieren!"
        )
        
        try:
            ghl_client.create_task(
                contact_id=contact_id,
                title=task_title,
                description=task_body,
                due_date=due_date,
                assignedTo=config.GHL_ASSIGNED_USER_ID
            )
            logger.info(f"Emergency task created for contact {contact_id}")
        except Exception as task_error:
            logger.error(f"Error creating emergency task: {str(task_error)}")

    if booking_res.status_code == 201:
        # Format the date and time
        try:
            if start_time and end_time:
                start_dt = datetime.datetime.fromisoformat(start_time.replace('Z', '+00:00'))
                end_dt = datetime.datetime.fromisoformat(end_time.replace('Z', '+00:00'))
                
                formatted_date = format_date_for_vapi(start_dt.strftime('%Y-%m-%d'))
                formatted_start_time = format_time_for_vapi(start_dt.strftime('%H:%M'))
                formatted_end_time = format_time_for_vapi(end_dt.strftime('%H:%M'))
                
                success_message = f"Der Termin wurde erfolgreich gebucht!\n\nTermindetails:\n📅 Datum: {formatted_date}\n⏰ Uhrzeit: {formatted_start_time} - {formatted_end_time}\n🔧 Service: {title}\n📍 Bereich: {cluster}"
            else:
                success_message = f"Der Termin wurde erfolgreich gebucht!\n\nTermindetails:\n🔧 Service: {title}\n📍 Bereich: {cluster}"
        except:
            # Fallback to original format if parsing fails
            success_message = f"Der Termin wurde erfolgreich gebucht!\n\nTermindetails:\n🔧 Service: {title}\n📍 Bereich: {cluster}"
            
        return jsonify({"success": True, "message": success_message})
    else:
        error_message = f"Fehler beim Buchen des Termins. Status: {booking_res.status_code}"
        logger.error(f"Booking failed. Status: {booking_res.status_code}, Response: {booking_res.text}")
        return jsonify({"error": error_message, "success": False}), 400

def handle_reschedule_appointment(data: dict):
    """Handle rescheduling an existing appointment"""
    # Extract required parameters
    event_id = data.get("eventId")
    start_time = data.get("startTime")
    end_time = data.get("endTime")
    
    # Extract optional parameters
    cluster = data.get("cluster")
    title = data.get("title")

    logger.info(f"Processing reschedule for appointment: {event_id}")

    # Validate required parameters
    if not all([event_id, start_time, end_time]):
        error_message = "Missing required parameters: 'eventId', 'startTime', or 'endTime'"
        logger.error(error_message)
        return jsonify({"error": error_message, "success": False}), 400

    # Map cluster to actual calendar ID if provided
    calendar_id = None
    if cluster:
        calendar_id = config.GHL_CALENDAR_MAP.get(cluster)
        if not calendar_id:
            error_message = f"Invalid service cluster: {cluster}"
            logger.error(error_message)
            return jsonify({"error": error_message, "success": False}), 400

    # Reschedule the appointment
    reschedule_response = ghl_client.reschedule_appointment(
        event_id=event_id,
        start_time_iso=start_time,
        end_time_iso=end_time,
        calendar_id=calendar_id,
        title=title
    )

    if reschedule_response.status_code == 200:
        # Format the date and time
        try:
            if start_time and end_time:
                start_dt = datetime.datetime.fromisoformat(start_time.replace('Z', '+00:00'))
                end_dt = datetime.datetime.fromisoformat(end_time.replace('Z', '+00:00'))
                
                formatted_date = format_date_for_vapi(start_dt.strftime('%Y-%m-%d'))
                formatted_start_time = format_time_for_vapi(start_dt.strftime('%H:%M'))
                formatted_end_time = format_time_for_vapi(end_dt.strftime('%H:%M'))
                
                success_message = f"Der Termin wurde erfolgreich verschoben!\n\nNeue Termindetails:\n📅 Datum: {formatted_date}\n⏰ Uhrzeit: {formatted_start_time} - {formatted_end_time}\n🆔 Event ID: {event_id}"
            else:
                success_message = f"Der Termin wurde erfolgreich verschoben!\n🆔 Event ID: {event_id}"
        except:
            success_message = f"Der Termin wurde erfolgreich verschoben!\n🆔 Event ID: {event_id}"
            
        return jsonify({"success": True, "message": success_message})
    else:
        error_message = f"Fehler beim Verschieben des Termins. Event ID: {event_id}. Status: {reschedule_response.status_code}"
        logger.error(f"Failed to reschedule appointment. Event ID: {event_id}, Status: {reschedule_response.status_code}, Response: {reschedule_response.text}")
        return jsonify({"error": error_message, "success": False}), 400

def handle_cancel_appointment(data: dict):
    """Handle canceling/deleting an appointment"""
    event_id = data.get("eventId")

    logger.info(f"Processing cancellation for appointment: {event_id}")

    if not event_id:
        error_message = "Missing required parameter: 'eventId'"
        logger.error(error_message)
        return jsonify({"error": error_message, "success": False}), 400

    # Call the GHL client to delete the appointment
    response = ghl_client.delete_appointment(event_id)
    
    if response.status_code == 200:
        success_message = f"Der Termin wurde erfolgreich storniert.\n\nEvent ID: {event_id}"
        logger.info(f"Appointment canceled successfully. Event ID: {event_id}")
        return jsonify({"success": True, "message": success_message})
    else:
        error_message = f"Fehler beim Stornieren des Termins. Event ID: {event_id}. Status: {response.status_code}"
        logger.error(f"Failed to cancel appointment. Event ID: {event_id}, Status: {response.status_code}, Response: {response.text}")
        return jsonify({"error": error_message, "success": False}), 400

def handle_get_appointments(data: dict):
    """Handle getting existing appointments for a contact"""
    contact_id = data.get("contact_id")

    logger.info(f"Processing get appointments for contact: {contact_id}")

    if not contact_id:
        error_message = "Missing required parameter: 'contact_id'"
        logger.error(error_message)
        return jsonify({"error": error_message, "success": False}), 400

    # Create reverse mapping from calendar ID to cluster name
    calendar_to_cluster = {v: k for k, v in config.GHL_CALENDAR_MAP.items() if v is not None}

    # Get existing appointments for the contact
    appointments_result = ghl_client.get_contact_appointments(contact_id)
    logger.info(f"Appointments result for contact {contact_id}: {appointments_result}")

    # Check if appointments exist
    appointments = appointments_result.get("events", [])
    
    # Filter appointments to only include future appointments
    german_tz = datetime.timezone(datetime.timedelta(hours=2))  # +02:00
    current_time = datetime.datetime.now(german_tz)
    
    filtered_appointments = []
    for appointment in appointments:
        start_time = appointment.get("startTime")
        if start_time:
            try:
                # Parse different possible time formats
                if "T" in start_time and "+" in start_time:
                    # Format: "2025-08-21T12:45:00+02:00"
                    start_dt = datetime.datetime.fromisoformat(start_time)
                elif "T" in start_time:
                    # Format: "2025-08-21T12:45:00"
                    start_dt = datetime.datetime.fromisoformat(start_time).replace(tzinfo=german_tz)
                else:
                    # Format: "2025-08-21 12:45:00"
                    start_dt = datetime.datetime.strptime(start_time, '%Y-%m-%d %H:%M:%S').replace(tzinfo=german_tz)
                
                # Only include future appointments (considering current date and time)
                if start_dt > current_time:
                    filtered_appointments.append(appointment)
            except Exception as e:
                logger.error(f"Error parsing appointment start time {start_time}: {str(e)}")
                continue

    if filtered_appointments:
        appointments_text = f"Bestehende Termine für Contact ID {contact_id}:\n\n"
        for i, appt in enumerate(filtered_appointments, 1):
            title = appt.get("title", "Unbekannter Service")
            start_time = appt.get("startTime", "Unbekannte Zeit")
            event_id = appt.get("id", "Unbekannte ID")
            calendar_id = appt.get("calendarId", "")
            
            # Map calendar ID to cluster name
            cluster = calendar_to_cluster.get(calendar_id, "Unbekannter Cluster")
            
            # Format start time
            formatted_start_time = start_time
            try:
                if "T" in start_time and "+" in start_time:
                    # Format: "2025-08-21T12:45:00+02:00"
                    start_dt = datetime.datetime.fromisoformat(start_time)
                elif "T" in start_time:
                    # Format: "2025-08-21T12:45:00"
                    start_dt = datetime.datetime.fromisoformat(start_time)
                else:
                    # Format: "2025-08-21 12:45:00"
                    start_dt = datetime.datetime.strptime(start_time, '%Y-%m-%d %H:%M:%S')
                
                formatted_date = format_date_for_vapi(start_dt.strftime('%Y-%m-%d'))
                formatted_time = format_time_for_vapi(start_dt.strftime('%H:%M'))
                formatted_start_time = f"{formatted_date} at {formatted_time}"
            except Exception as e:
                logger.error(f"Error formatting start time: {str(e)}")
            
            appointments_text += f"{i}. Appointment Title: {title}\n   📅 Start Time: {formatted_start_time}\n   🆔 Event ID: {event_id}\n   📍 Cluster: {cluster}\n\n"
    else:
        appointments_text = f"Keine zukünftigen Termine für Contact ID {contact_id} gefunden."

    return jsonify({"success": True, "appointments": appointments_text})


@app.route("/receive-data", methods=["POST"])
def receive_data_endpoint():
    """
    Generic endpoint to receive arbitrary data sent from a server.
    Logs the received data and returns a success response.
    """
    try:
        data = request.get_json()
        logger.info(f"--- RECEIVED DATA FROM SERVER ---")
        logger.info(f"Data: {data}")
        logger.info(f"Headers: {dict(request.headers)}")
        logger.info(f"Remote Address: {request.remote_addr}")
        logger.info(f"--------------------------------")
        
        # Process the data here if needed
        # You can add custom logic based on your requirements
        
        return jsonify({
            "status": "success",
            "message": "Data received successfully",
            "received_data": data,
            "timestamp": datetime.datetime.now().isoformat()
        }), 200
        
    except Exception as e:
        logger.error(f"Error in receive_data_endpoint: {str(e)}")
        return jsonify({
            "status": "error",
            "message": "Failed to process received data",
            "error": str(e)
        }), 500


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=8000)
