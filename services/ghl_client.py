import json
import requests
import datetime
from config import GHL_API_KEY, GHL_LOCATION_ID
from typing import Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)

class ContactExistsError(Exception):
    """Raised when trying to create a contact that already exists"""
    pass

BASE_URL = "https://services.leadconnectorhq.com"
HEADERS = {
    "Authorization": f"Bearer {GHL_API_KEY}",
    "Version": "2021-07-28",  # <-- THIS LINE IS CRITICAL
    "Content-Type": "application/json",
    "Accept": "application/json" # Good practice to also include Accept header
}

def create_contact(first_name: str, last_name: str, phone: str) -> Dict[str, Any]:
    """
    Create a new contact in GoHighLevel CRM
    POST /contacts/
    """
    url = f"{BASE_URL}/contacts/"
    
    payload = {
        "firstName": first_name,
        "lastName": last_name,
        "phone": phone,
        "locationId": str(GHL_LOCATION_ID)  # Ensure locationId is a string
    }
    print(payload)
    try:
        response = requests.post(url, headers=HEADERS, json=payload)
        print(response.status_code)
        print(response.text)  # Print the actual response text to debug
        
        if response.status_code == 201:
            logger.info(f"Contact created successfully: {first_name} {last_name}")
            return response.json()
        elif response.status_code == 400:
            # Check for various possible error messages indicating contact exists
            response_text = response.text.lower()
            if ("already exists" in response_text or 
                "duplicate" in response_text or 
                "contact with this phone" in response_text or
                "phone already exists" in response_text):
                logger.warning(f"Contact already exists: {phone}")
                raise ContactExistsError("Contact already exists.")
            else:
                # Log the actual error message for debugging
                logger.error(f"400 error creating contact: {response.text}")
                raise ContactExistsError(f"Contact creation failed: {response.text}")
        else:
            response.raise_for_status()  # Raise for other HTTP errors
            
    except requests.exceptions.RequestException as e:
        logger.error(f"Error creating contact: {str(e)}")
        raise
    
def search_contact_by_phone(number: str) -> Optional[Dict[str, Any]]:
    """Search for existing contacts by phone number."""
    url = f"{BASE_URL}/contacts/search/duplicate"
    params = {
        "locationId": GHL_LOCATION_ID,
        "number": number
    }
    # if email:
    #     params["email"] = email
    # print(params)
    
    try:
        response = requests.get(url, headers=HEADERS, params=params)
        # response.raise_for_status()
        result = response.json()
        # print(result)
        logger.info(f"Contact search completed for phone: {number}")
        return result
    except requests.exceptions.RequestException as e:
        logger.error(f"Error searching contact by phone: {str(e)}")
        raise

def create_task(contact_id: str, title: str, description: str, due_date: str, assignedTo: str) -> Dict[str, Any]:
    """
    Create a task for a contact
    POST /contacts/{contact_id}/tasks
    """
    url = f"{BASE_URL}/contacts/{contact_id}/tasks"
    
    payload = {
        "title": title,
        "body": description,
        "dueDate": due_date,
        "assignedTo": assignedTo,
        "completed": False
    }

    # payload = json.dumps({
    # "title": title,
    # "dueDate": due_date,
    # "description": description,
    # "assignedTo": assignedTo
    # })
    print(payload)
    print(url)
    
    try:
        response = requests.post(url, json=payload, headers=HEADERS)
        print(response.json())
        # response.raise_for_status()
        logger.info(f"Task created for contact {contact_id}: {title}")
        return response.json()
    except requests.exceptions.RequestException as e:
        logger.error(f"Error creating task: {str(e)}")
        raise
    
def update_contact_custom_fields(contact_id: str, fields: dict) -> Dict[str, Any]:
    """
    Update contact's custom fields
    PUT /contacts/{contact_id}
    """
    url = f"{BASE_URL}/contacts/{contact_id}"
    
    # Construct the custom fields payload correctly
    custom_fields = []
    for field_key, field_value in fields.items():
        custom_fields.append({
            "key": field_key,
            "field_value": field_value
        })
    
    payload = {
        "customFields": custom_fields
    }
    
    try:
        response = requests.put(url, headers=HEADERS, json=payload)
        response.raise_for_status()
        logger.info(f"Custom fields updated for contact {contact_id}")
        return response.json()
    except requests.exceptions.RequestException as e:
        logger.error(f"Error updating custom fields: {str(e)}")
        raise
    
def get_free_slots(calendar_id: str, start_date: int, end_date: int) -> Dict[str, Any]:
    """
    Get available appointment slots for a calendar
    GET /calendars/{calendar_id}/free-slots
    Note: Uses different API version for calendar requests
    """
    url = f"{BASE_URL}/calendars/{calendar_id}/free-slots"
    
    # Use different API version for calendar requests
    calendar_headers = HEADERS.copy()
    calendar_headers["Version"] = "2021-04-15"  # Calendar API uses different version
    
    params = {
        "startDate": start_date,
        "endDate": end_date
    }
    
    try:
        response = requests.get(url, headers=calendar_headers, params=params)
        response.raise_for_status()
        result = response.json()
        logger.info(f"Retrieved free slots for calendar {calendar_id}")
        return result
    except requests.exceptions.RequestException as e:
        logger.error(f"Error getting free slots: {str(e)}")
        raise
    
def book_appointment(calendar_id: str, contact_id: str, start_time_iso: str, end_time_iso: str, title: str) -> requests.Response:
    """Book an appointment using ISO 8601 time strings for both start and end times."""
    
    url = f"{BASE_URL}/calendars/events/appointments"
    logger.info(f"Booking appointment with calendar_id: {calendar_id}, contact_id: {contact_id}")
    logger.info(f"URL: {url}")
    
    # Use different API version for calendar requests
    calendar_headers = HEADERS.copy()
    calendar_headers["Version"] = "2021-04-15"  # Calendar API uses different version
    
    payload = {
        "calendarId": calendar_id,
        "contactId": contact_id,
        "locationId": str(GHL_LOCATION_ID),  # Add location ID as string
        "startTime": start_time_iso,
        "endTime": end_time_iso,
        "title": title,
        "appointmentStatus": "confirmed"
    }
    logger.info(f"Booking payload: {payload}")
    
    try:
        response = requests.post(url, headers=calendar_headers, json=payload)
        logger.info(f"Appointment booking response status: {response.status_code}")
        logger.info(f"Appointment booking response body: {response.text}")
        if response.status_code == 201:
            logger.info(f"Appointment booked for contact {contact_id}: {title}")
        else:
            logger.error(f"Failed to book appointment. Status: {response.status_code}, Response: {response.text}")
        return response  # Return the response object so we can check status_code
    except requests.exceptions.RequestException as e:
        logger.error(f"Error booking appointment: {str(e)}")
        raise
def reschedule_appointment(event_id: str, start_time_iso: str, end_time_iso: str, calendar_id: Optional[str] = None, title: Optional[str] = None) -> requests.Response:
    """
    Reschedule an existing appointment by updating its start and end times.
    PUT /calendars/events/appointments/{eventId}
    
    Args:
        event_id: The ID of the appointment/event to reschedule
        start_time_iso: New start time in ISO 8601 format
        end_time_iso: New end time in ISO 8601 format
        calendar_id: Optional calendar ID (if changing calendar)
        title: Optional new title for the appointment
    """
    url = f"{BASE_URL}/calendars/events/appointments/{event_id}"
    logger.info(f"Rescheduling appointment with event_id: {event_id}")
    logger.info(f"URL: {url}")
    
    # Use calendar API version for appointment updates
    calendar_headers = HEADERS.copy()
    calendar_headers["Version"] = "2021-04-15"  # Calendar API uses different version
    
    # Build payload with required fields
    payload = {
        "startTime": start_time_iso,
        "endTime": end_time_iso
    }
    
    # Add optional fields if provided
    if calendar_id:
        payload["calendarId"] = calendar_id
    if title:
        payload["title"] = title
    
    logger.info(f"Reschedule payload: {payload}")
    
    try:
        response = requests.put(url, headers=calendar_headers, json=payload)
        logger.info(f"Appointment reschedule response status: {response.status_code}")
        logger.info(f"Appointment reschedule response body: {response.text}")
        
        if response.status_code == 200:
            logger.info(f"Appointment {event_id} rescheduled successfully")
        else:
            logger.error(f"Failed to reschedule appointment. Status: {response.status_code}, Response: {response.text}")
        
        return response
    except requests.exceptions.RequestException as e:
        logger.error(f"Error rescheduling appointment: {str(e)}")
        raise

def get_contact_appointments(contact_id: str) -> Dict[str, Any]:
    """
    Get existing appointments for a contact
    GET /contacts/{contactId}/appointments
    """
    url = f"{BASE_URL}/contacts/{contact_id}/appointments"
    
    try:
        response = requests.get(url, headers=HEADERS)
        response.raise_for_status()
        result = response.json()
        logger.info(f"Retrieved appointments for contact {contact_id}")
        return result
    except requests.exceptions.RequestException as e:
        logger.error(f"Error getting contact appointments: {str(e)}")
        raise

def delete_appointment(event_id: str) -> requests.Response:
    """
    Delete/Cancel an appointment using eventId
    DELETE /calendars/events/{eventId}
    """
    url = f"{BASE_URL}/calendars/events/{event_id}"
    
    # Use specific headers for delete operation with correct version
    delete_headers = {
        "Authorization": f"Bearer {GHL_API_KEY}",
        "Version": "2021-04-15",  # Using the version from your curl command
        "Accept": "application/json"
    }
    
    try:
        response = requests.delete(url, headers=delete_headers)
        
        if response.status_code == 200:
            logger.info(f"Appointment deleted successfully. Event ID: {event_id}")
        else:
            logger.error(f"Failed to delete appointment. Status: {response.status_code}, Response: {response.text}")
        
        return response
    except requests.exceptions.RequestException as e:
        logger.error(f"Error deleting appointment: {str(e)}")
        raise

def get_free_slots_with_date_resolution(date_query: str, service: str, current_date_iso: str) -> Dict[str, Any]:
    """
    Get available appointment slots for a calendar with date resolution
    This function combines date resolution with calendar availability checking.
    Returns slots for the target date + next 2 days (3 days total) in single API call.
    
    Args:
        date_query: Natural language date query (e.g., "tomorrow", "Monday", "next Friday")
        service: Service cluster name to get the calendar ID from config
        current_date_iso: Current date in ISO format for date resolution reference
    
    Returns:
        Dict containing:
        - free_slots: Available time slots from the calendar API for 3 days
        - resolved_date: The resolved date in YYYY-MM-DD format
        - day_name: Day name of the resolved date
        - service: The service cluster name
        - calendar_id: The calendar ID used
    """
    from services import openai_client
    import config
    
    try:
        # Step 1: Resolve the date query using OpenAI
        logger.info(f"Resolving date query: '{date_query}' with current date: '{current_date_iso}'")
        resolved_date_str = openai_client.get_date_from_string(date_query, current_date_iso)
        
        # Step 2: Parse the resolved date
        resolved_date = datetime.datetime.strptime(resolved_date_str, '%Y-%m-%d').date()
        day_name = resolved_date.strftime('%A')  # Get day name (Monday, Tuesday, etc.)
        
        # Step 3: Get calendar ID from service cluster
        calendar_id = config.GHL_CALENDAR_MAP.get(service)
        if not calendar_id:
            raise ValueError(f"Invalid service cluster: {service}")
        
        # Step 4: Prepare start and end timestamps for 3 days (target date + next 2 days)
        berlin_tz = datetime.timezone(datetime.timedelta(hours=2))  # UTC+2 for Berlin
        start_dt = datetime.datetime.combine(resolved_date, datetime.time.min, tzinfo=berlin_tz)
        
        # End date is 2 days after the resolved date (total 3 days)
        end_date = resolved_date + datetime.timedelta(days=2)
        end_dt = datetime.datetime.combine(end_date, datetime.time.max, tzinfo=berlin_tz)
        
        # Convert to epoch milliseconds (GHL API expects milliseconds)
        start_epoch = int(start_dt.timestamp() * 1000)
        end_epoch = int(end_dt.timestamp() * 1000)
        
        # Step 5: Get free slots from GHL API for the 3-day period (single API call)
        logger.info(f"Getting free slots for calendar {calendar_id} from {resolved_date_str} to {end_date.strftime('%Y-%m-%d')} (3 days)")
        free_slots = get_free_slots(calendar_id, start_epoch, end_epoch)
        
        # Step 6: Prepare the combined response
        response = {
            "free_slots": free_slots,
            "resolved_date": resolved_date_str,
            "day_name": day_name
        }
        
        logger.info(f"Successfully retrieved free slots for {resolved_date_str} ({day_name}) + next 2 days - Service: {service}")
        return response
        
    except Exception as e:
        logger.error(f"Error in get_free_slots_with_date_resolution: {str(e)}")
        raise