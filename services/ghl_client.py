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
        "locationId": GHL_LOCATION_ID
    }
    
    try:
        response = requests.post(url, headers=HEADERS, json=payload)
        
        if response.status_code == 201:
            logger.info(f"Contact created successfully: {first_name} {last_name}")
            return response.json()
        elif response.status_code == 400 and "contact with this phone already exists" in response.text.lower():
            logger.warning(f"Contact already exists: {phone}")
            raise ContactExistsError("Contact already exists.")
        else:
            response.raise_for_status()  # Raise for other HTTP errors
            
    except requests.exceptions.RequestException as e:
        logger.error(f"Error creating contact: {str(e)}")
        raise
    
def search_contact_by_phone(phone: str) -> Optional[Dict[str, Any]]:
    """Search for existing contacts by phone number using the /lookup endpoint."""
    

    url = f"https://rest.gohighlevel.com/v1/contacts/lookup?phone={phone}"
    payload = {}
    headers = {
  'Authorization': 'Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJsb2NhdGlvbl9pZCI6ImRNRWNEM0Z3SGpFTnRrYVB6MmRFIiwidmVyc2lvbiI6MSwiaWF0IjoxNzM5ODM3OTI3NjY3LCJzdWIiOiJqSFljQ0RrNjJUS0lDZGNMbXJ2aiJ9.7Qhp8OY97D-ERPbWZE2ecjyYf4DShFI8jQ4B1-62qk8'
    }
    # print(url , headers)
    try:
        response = requests.request("GET", url, headers=headers, data=payload)
        # print(response)
        
        # The lookup endpoint correctly returns a 404 Not Found if the contact doesn't exist.
        if response.status_code == 404:
            logger.warning(f"Contact not found for phone: {phone}")
            return None # Return None to indicate not found, which main.py handles.
        # response.raise_for_status()
        
        result = response.json()
        # print(result)
        logger.info(f"Contact lookup successful for phone: {phone}")
        return result
        # The structure returned by /lookup is already what you need.
        # This reshaping ensures compatibility with your endpoint logic
    except requests.exceptions.RequestException as e:
        logger.error(f"Error looking up contact by phone: {str(e)}")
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
    
def book_appointment(calendar_id: str, contact_id: str, start_time_iso: str, title: str) -> requests.Response:
    """Book an appointment using ISO 8601 time string."""
    # Calculate end_time, assuming a 1-hour appointment
    start_dt = datetime.datetime.fromisoformat(start_time_iso)
    end_dt = start_dt + datetime.timedelta(hours=1)
    end_time_iso = end_dt.isoformat()
    
    url = f"{BASE_URL}/calendars/{calendar_id}/appointments"
    
    # Use different API version for calendar requests
    calendar_headers = HEADERS.copy()
    calendar_headers["Version"] = "2021-04-15"  # Calendar API uses different version
    
    payload = {
        "calendarId": calendar_id,
        "contactId": contact_id,
        "startTime": start_time_iso,
        "endTime": end_time_iso, # Add the end time
        "title": title,
        "appointmentStatus": "confirmed"
    }
    
    try:
        response = requests.post(url, headers=calendar_headers, json=payload)
        logger.info(f"Appointment booking response status: {response.status_code}")
        if response.status_code == 201:
            logger.info(f"Appointment booked for contact {contact_id}: {title}")
        return response  # Return the response object so we can check status_code
    except requests.exceptions.RequestException as e:
        logger.error(f"Error booking appointment: {str(e)}")
        raise