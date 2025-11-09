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
    import time
    
    # Start timing for the create contact API call
    api_start = time.time()
    print(f"🔗 START GHL Create Contact API call for {first_name} {last_name}")
    
    url = f"{BASE_URL}/contacts/"
    
    payload = {
        "firstName": first_name,
        "lastName": last_name,
        "phone": phone,
        "locationId": str(GHL_LOCATION_ID)  # Ensure locationId is a string
    }
    print(payload)
    try:
        # Time the actual HTTP request
        request_start = time.time()
        response = requests.post(url, headers=HEADERS, json=payload)
        request_end = time.time()
        print(f"⏱️  HTTP REQUEST to GHL Create Contact: {(request_end - request_start) * 1000:.2f}ms")
        
        print(response.status_code)
        print(response.text)  # Print the actual response text to debug
        
        # Time the response processing
        process_start = time.time()
        if response.status_code == 201:
            result = response.json()
            process_end = time.time()
            print(f"⏱️  Response processing: {(process_end - process_start) * 1000:.2f}ms")
            
            # Calculate total API call time
            api_end = time.time()
            total_api_time = (api_end - api_start) * 1000
            print(f"🔗 TOTAL GHL CREATE CONTACT API CALL TIME: {total_api_time:.2f}ms")
            
            logger.info(f"Contact created successfully: {first_name} {last_name}")
            return result
        elif response.status_code == 400:
            # Check for various possible error messages indicating contact exists
            response_text = response.text.lower()
            if ("already exists" in response_text or 
                "duplicate" in response_text or 
                "contact with this phone" in response_text or
                "phone already exists" in response_text):
                
                # Calculate time up to error
                api_error_time = time.time()
                total_error_time = (api_error_time - api_start) * 1000
                print(f"❌ GHL CREATE CONTACT ERROR (Contact Exists) after {total_error_time:.2f}ms")
                
                logger.warning(f"Contact already exists: {phone}")
                raise ContactExistsError("Contact already exists.")
            else:
                # Calculate time up to error
                api_error_time = time.time()
                total_error_time = (api_error_time - api_start) * 1000
                print(f"❌ GHL CREATE CONTACT ERROR (400) after {total_error_time:.2f}ms: {response.text}")
                
                # Log the actual error message for debugging
                logger.error(f"400 error creating contact: {response.text}")
                raise ContactExistsError(f"Contact creation failed: {response.text}")
        else:
            # Calculate time up to error
            api_error_time = time.time()
            total_error_time = (api_error_time - api_start) * 1000
            print(f"❌ GHL CREATE CONTACT ERROR ({response.status_code}) after {total_error_time:.2f}ms")
            
            response.raise_for_status()  # Raise for other HTTP errors
            
    except requests.exceptions.RequestException as e:
        # Calculate time up to error
        if 'api_start' in locals():
            api_error_time = time.time()
            total_error_time = (api_error_time - api_start) * 1000
            print(f"❌ GHL CREATE CONTACT REQUEST ERROR after {total_error_time:.2f}ms: {str(e)}")
        else:
            print(f"❌ GHL CREATE CONTACT REQUEST ERROR (timing not available): {str(e)}")
            
        logger.error(f"Error creating contact: {str(e)}")
        raise
    
def search_contact_by_phone(number: str) -> Optional[Dict[str, Any]]:
    """Search for existing contacts by phone number."""
    import time
    
    # Start timing for the search contact API call
    api_start = time.time()
    print(f"🔍 START GHL Search Contact API call for {number}")
    
    url = f"{BASE_URL}/contacts/search/duplicate"
    params = {
        "locationId": GHL_LOCATION_ID,
        "number": number
    }
    # if email:
    #     params["email"] = email
    # print(params)
    
    try:
        # Time the actual HTTP request
        request_start = time.time()
        response = requests.get(url, headers=HEADERS, params=params)
        request_end = time.time()
        print(f"⏱️  HTTP REQUEST to GHL Search Contact: {(request_end - request_start) * 1000:.2f}ms")
        
        # Time the response processing
        process_start = time.time()
        # response.raise_for_status()
        result = response.json()
        process_end = time.time()
        print(f"⏱️  Response processing: {(process_end - process_start) * 1000:.2f}ms")
        
        # Calculate total API call time
        api_end = time.time()
        total_api_time = (api_end - api_start) * 1000
        print(f"🔍 TOTAL GHL SEARCH CONTACT API CALL TIME: {total_api_time:.2f}ms")
        
        # print(result)
        logger.info(f"Contact search completed for phone: {number}")
        return result
    except requests.exceptions.RequestException as e:
        # Calculate time up to error
        if 'api_start' in locals():
            api_error_time = time.time()
            total_error_time = (api_error_time - api_start) * 1000
            print(f"❌ GHL SEARCH CONTACT ERROR after {total_error_time:.2f}ms: {str(e)}")
        else:
            print(f"❌ GHL SEARCH CONTACT ERROR (timing not available): {str(e)}")
            
        logger.error(f"Error searching contact by phone: {str(e)}")
        raise

def create_task(contact_id: str, title: str, description: str, due_date: str, assignedTo: str) -> Dict[str, Any]:
    """
    Create a task for a contact
    POST /contacts/{contact_id}/tasks
    """
    import time
    
    # Start timing for the create task API call
    api_start = time.time()
    print(f"📋 START GHL Create Task API call for contact {contact_id}")
    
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
        # Time the actual HTTP request
        request_start = time.time()
        response = requests.post(url, json=payload, headers=HEADERS)
        request_end = time.time()
        print(f"⏱️  HTTP REQUEST to GHL Create Task: {(request_end - request_start) * 1000:.2f}ms")
        
        # Time the response processing
        process_start = time.time()
        result = response.json()
        print(result)
        process_end = time.time()
        print(f"⏱️  Response processing: {(process_end - process_start) * 1000:.2f}ms")
        
        # Calculate total API call time
        api_end = time.time()
        total_api_time = (api_end - api_start) * 1000
        print(f"📋 TOTAL GHL CREATE TASK API CALL TIME: {total_api_time:.2f}ms")
        
        # response.raise_for_status()
        logger.info(f"Task created for contact {contact_id}: {title}")
        return result
    except requests.exceptions.RequestException as e:
        # Calculate time up to error
        if 'api_start' in locals():
            api_error_time = time.time()
            total_error_time = (api_error_time - api_start) * 1000
            print(f"❌ GHL CREATE TASK ERROR after {total_error_time:.2f}ms: {str(e)}")
        else:
            print(f"❌ GHL CREATE TASK ERROR (timing not available): {str(e)}")
            
        logger.error(f"Error creating task: {str(e)}")
        raise
    
def update_contact_custom_fields(contact_id: str, fields: dict) -> Dict[str, Any]:
    """
    Update contact's custom fields
    PUT /contacts/{contact_id}
    """
    import time
    
    # Start timing for the update contact custom fields API call
    api_start = time.time()
    print(f"🔄 START GHL Update Contact Custom Fields API call for contact {contact_id}")
    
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
        # Time the actual HTTP request
        request_start = time.time()
        response = requests.put(url, headers=HEADERS, json=payload)
        request_end = time.time()
        print(f"⏱️  HTTP REQUEST to GHL Update Custom Fields: {(request_end - request_start) * 1000:.2f}ms")
        
        response.raise_for_status()
        
        # Time the response processing
        process_start = time.time()
        result = response.json()
        process_end = time.time()
        print(f"⏱️  Response processing: {(process_end - process_start) * 1000:.2f}ms")
        
        # Calculate total API call time
        api_end = time.time()
        total_api_time = (api_end - api_start) * 1000
        print(f"🔄 TOTAL GHL UPDATE CUSTOM FIELDS API CALL TIME: {total_api_time:.2f}ms")
        
        logger.info(f"Custom fields updated for contact {contact_id}")
        return result
    except requests.exceptions.RequestException as e:
        # Calculate time up to error
        if 'api_start' in locals():
            api_error_time = time.time()
            total_error_time = (api_error_time - api_start) * 1000
            print(f"❌ GHL UPDATE CUSTOM FIELDS ERROR after {total_error_time:.2f}ms: {str(e)}")
        else:
            print(f"❌ GHL UPDATE CUSTOM FIELDS ERROR (timing not available): {str(e)}")
            
        logger.error(f"Error updating custom fields: {str(e)}")
        raise
    
def get_free_slots(calendar_id: str, start_date: int, end_date: int) -> Dict[str, Any]:
    """
    Get available appointment slots for a calendar
    GET /calendars/{calendar_id}/free-slots
    Note: Uses different API version for calendar requests
    """
    import time
    
    # Start timing for the core API call
    api_start = time.time()
    print(f"🔗 START GHL Calendar API call for calendar {calendar_id}")
    
    url = f"{BASE_URL}/calendars/{calendar_id}/free-slots"
    
    # Use different API version for calendar requests
    calendar_headers = HEADERS.copy()
    calendar_headers["Version"] = "2021-04-15"  # Calendar API uses different version
    
    params = {
        "startDate": start_date,
        "endDate": end_date
    }
    
    try:
        # Time the actual HTTP request
        request_start = time.time()
        response = requests.get(url, headers=calendar_headers, params=params)
        request_end = time.time()
        print(f"⏱️  HTTP REQUEST to GHL: {(request_end - request_start) * 1000:.2f}ms")
        
        # Time the response processing
        process_start = time.time()
        response.raise_for_status()
        result = response.json()
        process_end = time.time()
        print(f"⏱️  Response processing: {(process_end - process_start) * 1000:.2f}ms")
        
        # Calculate total API call time
        api_end = time.time()
        total_api_time = (api_end - api_start) * 1000
        print(f"🔗 TOTAL GHL API CALL TIME: {total_api_time:.2f}ms")
        
        logger.info(f"Retrieved free slots for calendar {calendar_id}")
        return result
    except requests.exceptions.RequestException as e:
        # Calculate time up to error
        api_error_time = time.time()
        total_error_time = (api_error_time - api_start) * 1000
        print(f"❌ GHL API ERROR after {total_error_time:.2f}ms: {str(e)}")
        
        logger.error(f"Error getting free slots: {str(e)}")
        raise
    
def book_appointment(calendar_id: str, contact_id: str, start_time_iso: str, end_time_iso: str, title: str) -> requests.Response:
    """Book an appointment using ISO 8601 time strings for both start and end times."""
    import time
    
    # Start timing for the book appointment API call
    api_start = time.time()
    print(f"📅 START GHL Book Appointment API call for contact {contact_id}")
    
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
        # Time the actual HTTP request
        request_start = time.time()
        response = requests.post(url, headers=calendar_headers, json=payload)
        request_end = time.time()
        print(f"⏱️  HTTP REQUEST to GHL Book Appointment: {(request_end - request_start) * 1000:.2f}ms")
        
        # Calculate total API call time
        api_end = time.time()
        total_api_time = (api_end - api_start) * 1000
        print(f"📅 TOTAL GHL BOOK APPOINTMENT API CALL TIME: {total_api_time:.2f}ms")
        
        logger.info(f"Appointment booking response status: {response.status_code}")
        logger.info(f"Appointment booking response body: {response.text}")
        if response.status_code == 201:
            logger.info(f"Appointment booked for contact {contact_id}: {title}")
        else:
            logger.error(f"Failed to book appointment. Status: {response.status_code}, Response: {response.text}")
        return response  # Return the response object so we can check status_code
    except requests.exceptions.RequestException as e:
        # Calculate time up to error
        if 'api_start' in locals():
            api_error_time = time.time()
            total_error_time = (api_error_time - api_start) * 1000
            print(f"❌ GHL BOOK APPOINTMENT ERROR after {total_error_time:.2f}ms: {str(e)}")
        else:
            print(f"❌ GHL BOOK APPOINTMENT ERROR (timing not available): {str(e)}")
            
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
    import time
    
    # Start timing for the reschedule appointment API call
    api_start = time.time()
    print(f"📅🔄 START GHL Reschedule Appointment API call for event {event_id}")
    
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
        # Time the actual HTTP request
        request_start = time.time()
        response = requests.put(url, headers=calendar_headers, json=payload)
        request_end = time.time()
        print(f"⏱️  HTTP REQUEST to GHL Reschedule Appointment: {(request_end - request_start) * 1000:.2f}ms")
        
        # Calculate total API call time
        api_end = time.time()
        total_api_time = (api_end - api_start) * 1000
        print(f"📅🔄 TOTAL GHL RESCHEDULE APPOINTMENT API CALL TIME: {total_api_time:.2f}ms")
        
        logger.info(f"Appointment reschedule response status: {response.status_code}")
        logger.info(f"Appointment reschedule response body: {response.text}")
        
        if response.status_code == 200:
            logger.info(f"Appointment {event_id} rescheduled successfully")
        else:
            logger.error(f"Failed to reschedule appointment. Status: {response.status_code}, Response: {response.text}")
        
        return response
    except requests.exceptions.RequestException as e:
        # Calculate time up to error
        if 'api_start' in locals():
            api_error_time = time.time()
            total_error_time = (api_error_time - api_start) * 1000
            print(f"❌ GHL RESCHEDULE APPOINTMENT ERROR after {total_error_time:.2f}ms: {str(e)}")
        else:
            print(f"❌ GHL RESCHEDULE APPOINTMENT ERROR (timing not available): {str(e)}")
            
        logger.error(f"Error rescheduling appointment: {str(e)}")
        raise

def get_contact_appointments(contact_id: str) -> Dict[str, Any]:
    """
    Get existing appointments for a contact
    GET /contacts/{contactId}/appointments
    """
    import time
    
    # Start timing for the get contact appointments API call
    api_start = time.time()
    print(f"📋📅 START GHL Get Contact Appointments API call for contact {contact_id}")
    
    url = f"{BASE_URL}/contacts/{contact_id}/appointments"
    
    try:
        # Time the actual HTTP request
        request_start = time.time()
        response = requests.get(url, headers=HEADERS)
        request_end = time.time()
        print(f"⏱️  HTTP REQUEST to GHL Get Contact Appointments: {(request_end - request_start) * 1000:.2f}ms")
        
        response.raise_for_status()
        
        # Time the response processing
        process_start = time.time()
        result = response.json()
        process_end = time.time()
        print(f"⏱️  Response processing: {(process_end - process_start) * 1000:.2f}ms")
        
        # Calculate total API call time
        api_end = time.time()
        total_api_time = (api_end - api_start) * 1000
        print(f"📋📅 TOTAL GHL GET CONTACT APPOINTMENTS API CALL TIME: {total_api_time:.2f}ms")
        
        logger.info(f"Retrieved appointments for contact {contact_id}")
        return result
    except requests.exceptions.RequestException as e:
        # Calculate time up to error
        if 'api_start' in locals():
            api_error_time = time.time()
            total_error_time = (api_error_time - api_start) * 1000
            print(f"❌ GHL GET CONTACT APPOINTMENTS ERROR after {total_error_time:.2f}ms: {str(e)}")
        else:
            print(f"❌ GHL GET CONTACT APPOINTMENTS ERROR (timing not available): {str(e)}")
            
        logger.error(f"Error getting contact appointments: {str(e)}")
        raise

def delete_appointment(event_id: str) -> requests.Response:
    """
    Delete/Cancel an appointment using eventId
    DELETE /calendars/events/{eventId}
    """
    import time
    
    # Start timing for the delete appointment API call
    api_start = time.time()
    print(f"🗑️📅 START GHL Delete Appointment API call for event {event_id}")
    
    url = f"{BASE_URL}/calendars/events/{event_id}"
    
    # Use specific headers for delete operation with correct version
    delete_headers = {
        "Authorization": f"Bearer {GHL_API_KEY}",
        "Version": "2021-04-15",  # Using the version from your curl command
        "Accept": "application/json"
    }
    
    try:
        # Time the actual HTTP request
        request_start = time.time()
        response = requests.delete(url, headers=delete_headers)
        request_end = time.time()
        print(f"⏱️  HTTP REQUEST to GHL Delete Appointment: {(request_end - request_start) * 1000:.2f}ms")
        
        # Calculate total API call time
        api_end = time.time()
        total_api_time = (api_end - api_start) * 1000
        print(f"🗑️📅 TOTAL GHL DELETE APPOINTMENT API CALL TIME: {total_api_time:.2f}ms")
        
        if response.status_code == 200:
            logger.info(f"Appointment deleted successfully. Event ID: {event_id}")
        else:
            logger.error(f"Failed to delete appointment. Status: {response.status_code}, Response: {response.text}")
        
        return response
    except requests.exceptions.RequestException as e:
        # Calculate time up to error
        if 'api_start' in locals():
            api_error_time = time.time()
            total_error_time = (api_error_time - api_start) * 1000
            print(f"❌ GHL DELETE APPOINTMENT ERROR after {total_error_time:.2f}ms: {str(e)}")
        else:
            print(f"❌ GHL DELETE APPOINTMENT ERROR (timing not available): {str(e)}")
            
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
    import time
    from services import openai_client
    import config
    
    # Start overall timing for the GHL function
    start_total = time.time()
    print(f"🔍 START get_free_slots_with_date_resolution at {start_total:.4f}")
    
    try:
        # Step 1: Resolve the date query using OpenAI (CRITICAL - External API)
        step1_start = time.time()
        logger.info(f"Resolving date query: '{date_query}' with current date: '{current_date_iso}'")
        resolved_date_str = openai_client.get_date_from_string(date_query, current_date_iso)
        step1_end = time.time()
        print(f"⏱️  GHL STEP 1 - OpenAI date resolution (CRITICAL): {(step1_end - step1_start) * 1000:.2f}ms")
        
        # Step 2: Parse the resolved date
        step2_start = time.time()
        resolved_date = datetime.datetime.strptime(resolved_date_str, '%Y-%m-%d').date()
        day_name = resolved_date.strftime('%A')  # Get day name (Monday, Tuesday, etc.)
        step2_end = time.time()
        print(f"⏱️  GHL STEP 2 - Parse resolved date: {(step2_end - step2_start) * 1000:.2f}ms")
        
        # Step 3: Get calendar ID from service cluster
        step3_start = time.time()
        calendar_id = config.GHL_CALENDAR_MAP.get(service)
        if not calendar_id:
            raise ValueError(f"Invalid service cluster: {service}")
        step3_end = time.time()
        print(f"⏱️  GHL STEP 3 - Get calendar ID: {(step3_end - step3_start) * 1000:.2f}ms")
        
        # Step 4: Prepare start and end timestamps for 3 days (target date + next 2 days)
        step4_start = time.time()
        berlin_tz = datetime.timezone(datetime.timedelta(hours=2))  # UTC+2 for Berlin
        start_dt = datetime.datetime.combine(resolved_date, datetime.time.min, tzinfo=berlin_tz)
        
        # End date is 2 days after the resolved date (total 3 days)
        end_date = resolved_date + datetime.timedelta(days=2)
        end_dt = datetime.datetime.combine(end_date, datetime.time.max, tzinfo=berlin_tz)
        
        # Convert to epoch milliseconds (GHL API expects milliseconds)
        start_epoch = int(start_dt.timestamp() * 1000)
        end_epoch = int(end_dt.timestamp() * 1000)
        step4_end = time.time()
        print(f"⏱️  GHL STEP 4 - Calculate 3-day timestamps: {(step4_end - step4_start) * 1000:.2f}ms")
        
        # Step 5: Get free slots from GHL API for the 3-day period (CRITICAL - External API)
        step5_start = time.time()
        logger.info(f"Getting free slots for calendar {calendar_id} from {resolved_date_str} to {end_date.strftime('%Y-%m-%d')} (3 days)")
        free_slots = get_free_slots(calendar_id, start_epoch, end_epoch)
        step5_end = time.time()
        print(f"⏱️  GHL STEP 5 - GHL Calendar API call (CRITICAL): {(step5_end - step5_start) * 1000:.2f}ms")
        
        # Step 6: Prepare the combined response
        step6_start = time.time()
        response = {
            "free_slots": free_slots,
            "resolved_date": resolved_date_str,
            "day_name": day_name
        }
        step6_end = time.time()
        print(f"⏱️  GHL STEP 6 - Prepare response: {(step6_end - step6_start) * 1000:.2f}ms")
        
        # Calculate and print total time for GHL function
        end_total = time.time()
        total_time = (end_total - start_total) * 1000
        print(f"🏁 GHL FUNCTION TOTAL TIME: {total_time:.2f}ms")
        print(f"📊 GHL PERFORMANCE BREAKDOWN:")
        print(f"   - OpenAI date resolution: {(step1_end - step1_start) * 1000:.2f}ms ({((step1_end - step1_start) / (end_total - start_total) * 100):.1f}%)")
        print(f"   - Parse resolved date: {(step2_end - step2_start) * 1000:.2f}ms ({((step2_end - step2_start) / (end_total - start_total) * 100):.1f}%)")
        print(f"   - Get calendar ID: {(step3_end - step3_start) * 1000:.2f}ms ({((step3_end - step3_start) / (end_total - start_total) * 100):.1f}%)")
        print(f"   - Calculate timestamps: {(step4_end - step4_start) * 1000:.2f}ms ({((step4_end - step4_start) / (end_total - start_total) * 100):.1f}%)")
        print(f"   - GHL Calendar API: {(step5_end - step5_start) * 1000:.2f}ms ({((step5_end - step5_start) / (end_total - start_total) * 100):.1f}%)")
        print(f"   - Prepare response: {(step6_end - step6_start) * 1000:.2f}ms ({((step6_end - step6_start) / (end_total - start_total) * 100):.1f}%)")
        
        logger.info(f"Successfully retrieved free slots for {resolved_date_str} ({day_name}) + next 2 days - Service: {service}")
        return response
        
    except Exception as e:
        # Calculate time up to error
        if 'start_total' in locals():
            error_time = time.time()
            total_error_time = (error_time - start_total) * 1000
            print(f"❌ GHL ERROR after {total_error_time:.2f}ms: {str(e)}")
        else:
            print(f"❌ GHL ERROR (timing not available): {str(e)}")
            
        logger.error(f"Error in get_free_slots_with_date_resolution: {str(e)}")
        raise