# main.py
import datetime
import logging
from zoneinfo import ZoneInfo # Recommended for Python 3.9+
# from pytz import timezone # Use for Python < 3.9
from fastapi import FastAPI, Response, status, HTTPException
from typing import Optional

from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)

# Import your Pydantic models
from models import (
    CreateContactRequest,
    SearchContactRequest,
    VapiToolCallRequest, # <-- ADD THIS IMPORT
    BookAppointmentPayload,
    RequestCallbackRequest
)

# Import your service clients and config
from services import ghl_client, openai_client
from services.ghl_client import ContactExistsError
import config

app = FastAPI(
    title="Plumbing GHL Backend",
    description="A Python-based backend replicating n8n workflows for a conversational AI.",
    version="1.0.0"
)

def parse_slots_natively(slots_json: dict) -> Optional[str]:
    """
    Parse slots JSON natively without using OpenAI API
    """
    all_slots = []
    for date_key in slots_json:
        if "slots" in slots_json[date_key]:
            for slot_iso in slots_json[date_key]["slots"]:
                # Extract HH:MM
                time_str = datetime.datetime.fromisoformat(slot_iso).strftime('%H:%M')
                all_slots.append(time_str)
    if not all_slots:
        return None
    return ", ".join(sorted(list(set(all_slots))))

# --- Endpoint 1: Create New Contact ---
@app.post("/create-contact", summary="1. Create New Contact")
def create_contact_endpoint(req: CreateContactRequest):
    """
    Creates a new contact in GoHighLevel.
    Handles conflicts if the contact already exists.
    """
    try:
        result = ghl_client.create_contact(req.first_name, req.last_name, req.phone)
        contact_id = result.get("contact", {}).get("id")
        return {"message": f"Der Kontakt wurde erfolgreich erstellt.\nContact ID: {contact_id}"}
    except ContactExistsError:
        raise HTTPException(status_code=409, detail="Dieser Kontakt existiert bereits in der Datenbank. Bitte verwenden Sie das Tool search_contact, um dieses spezifische Profil in der Datenbank zu suchen.")
    except Exception as e:
        logger.error(f"Error creating contact: {str(e)}")
        raise HTTPException(status_code=500, detail="An internal error occurred.")

# --- Endpoint 2: Search for Existing Contact ---
@app.post("/search-contact", summary="2. Search Existing Contact")
def search_contact_endpoint(req: SearchContactRequest):
    """
    Searches for an existing contact by phone number and returns their details,
    including parsed custom fields.
    """
    search_result = ghl_client.search_contact_by_phone(req.phone)

    if not search_result or search_result.get("total", 0) == 0:
        raise HTTPException(status_code=404, detail="Der Kontakt mit dieser Telefonnummer wurde nicht gefunden.")
    
    contact = search_result["contacts"][0]
    
    # Parse custom fields from an array of objects into a simple dict
    custom_fields = {
        field['key']: field.get('field_value')
        for field in contact.get("customFields", []) if 'key' in field
    }
    
    contact_info = (
        f"Contact ID: {contact.get('id')}\n"
        f"Vorname: {contact.get('firstName')}\n"
        f"Gerätehersteller: {custom_fields.get('device_manufacturer', 'N/A')}\n"
        f"Gerätetyp: {custom_fields.get('device_type', 'N/A')}"
    )

    return {"message": f"Hier sind die Profilinformationen:\n{contact_info}"}

# --- Endpoint 3: Check Availability ---
@app.post("/check-availability", summary="3. Check Availability")
def check_availability_endpoint(req: VapiToolCallRequest):
    """
    Receives a tool call from Vapi, checks for available slots,
    and returns the result in the format Vapi expects.
    """
    # 1. Extract tool call details from the Vapi payload
    # We'll process the first tool call in the list.
    if not req.message.toolCalls:
        raise HTTPException(status_code=400, detail="No tool calls found in the request.")

    tool_call = req.message.toolCalls[0]
    tool_call_id = tool_call.id
    arguments = tool_call.function.arguments
    
    day_string = arguments.get("day")
    service_cluster = arguments.get("service")

    logger.info(f"Processing tool call '{tool_call_id}' for service '{service_cluster}' on day '{day_string}'")

    if not day_string or not service_cluster:
        error_message = "Missing 'day' or 'service' in tool call arguments."
        logger.error(error_message)
        return {
            "results": [{
                "toolCallId": tool_call_id,
                "result": f"Error: {error_message}"
            }]
        }

    # 2. Get the target date using your existing logic
    berlin_tz = ZoneInfo("Europe/Berlin")
    today_str = datetime.datetime.now(berlin_tz).isoformat()
    target_date_str = openai_client.get_date_from_string(day_string, today_str)
    
    if not target_date_str:
        error_message = f"Could not determine a valid date from the input '{day_string}'."
        logger.error(error_message)
        return {
            "results": [{
                "toolCallId": tool_call_id,
                "result": f"Error: {error_message}"
            }]
            }

    target_date = datetime.datetime.fromisoformat(target_date_str).date()
    calendar_id = config.GHL_CALENDAR_MAP.get(service_cluster)
    
    if not calendar_id:
        error_message = f"Invalid service cluster: {service_cluster}"
        logger.error(error_message)
        return {
            "results": [{
                "toolCallId": tool_call_id,
                "result": f"Error: {error_message}"
            }]
        }

    # 3. Loop up to 3 days to find slots (your existing logic is perfect)
    final_message = "Leider sind an diesem Tag und den darauffolgenden zwei Tagen keine verfügbaren Termine vorhanden." # Default message
    for day_offset in range(3):
        check_date = target_date + datetime.timedelta(days=day_offset)
        
        start_dt = datetime.datetime.combine(check_date, datetime.time.min, tzinfo=berlin_tz)
        end_dt = datetime.datetime.combine(check_date, datetime.time.max, tzinfo=berlin_tz)
        
        start_epoch = int(start_dt.timestamp() * 1000)
        end_epoch = int(end_dt.timestamp() * 1000)

        slots = ghl_client.get_free_slots(calendar_id, start_epoch, end_epoch)
        # Using your efficient native parser instead of an extra OpenAI call
        formatted_slots = parse_slots_natively(slots)
        
        if formatted_slots:
            if day_offset == 0:
                final_message = f"Dies sind alle verfügbaren Termine für {check_date.strftime('%Y-%m-%d')}:\n{formatted_slots}"
            else:
                final_message = f"Es gab keine verfügbaren Termine am gewünschten Tag. Hier sind jedoch die verfügbaren Termine für den {check_date.strftime('%Y-%m-%d')}:\n{formatted_slots}"
            break # Exit the loop once slots are found

    # 4. Format the response exactly as Vapi expects
    logger.info(f"Final result for tool call '{tool_call_id}': {final_message}")
    response_payload = {
        "results": [
            {
                "toolCallId": tool_call_id,
                "result": final_message
            }
        ]
    }
    return JSONResponse(content=response_payload)

# --- Endpoint 4: Book Appointment ---
@app.post("/book-appointment", summary="4. Book Appointment")
def book_appointment_endpoint(payload: BookAppointmentPayload):
    """
    Books an appointment, updates contact custom fields, and creates
    a high-priority task for emergency appointments.
    """
    args = payload.args
    
    # 1. Get a detailed appointment title from the transcript
    appointment_title = openai_client.get_appointment_title_from_transcript(payload.call.transcript)
    
    # 2. Handle emergency case (Cluster 4)
    if args.cluster == "Cluster 4":
        due_date = (datetime.datetime.now(ZoneInfo("Europe/Berlin")) + datetime.timedelta(seconds=5)).isoformat()
        task_title = f"NOTFALLTERMIN! Rufen Sie {args.first_name} an."
        task_body = f"Der Kunde hat einen Notfalltermin gebucht für: {appointment_title}"
        ghl_client.create_task(args.contact_id, task_title, task_body, due_date, config.GHL_ASSIGNED_USER_ID)

    # 3. Update device information if provided
    custom_fields_to_update = {}
    if args.device_type:
        custom_fields_to_update["device_type"] = args.device_type
    if args.device_manufacturer:
        custom_fields_to_update["device_manufacturer"] = args.device_manufacturer
    
    if custom_fields_to_update:
        ghl_client.update_contact_custom_fields(args.contact_id, custom_fields_to_update)

    # 4. Book the actual appointment
    calendar_id = config.GHL_CALENDAR_MAP.get(args.cluster)
    booking_res = ghl_client.book_appointment(
    calendar_id=calendar_id,
    contact_id=args.contact_id,
    start_time_iso=args.date_and_time, # Pass the string directly
    title=appointment_title
)

    if booking_res.status_code != 201:
        # The slot might have been taken
        return {"message": "Der von Ihnen gewählte Termin ist nicht mehr verfügbar."}
    
    if args.cluster == "Cluster 4":
        return {"message": "Der Termin wurde erfolgreich vereinbart. Einer unserer Mitarbeiter wird sich bezüglich dieses Termins mit Ihnen in Verbindung setzen."}
    else:
        return {"message": "Der Termin wurde erfolgreich gebucht."}

# --- Endpoint 5: Request Callback ---
@app.post("/request-callback", summary="5. Request a Callback")
def request_callback_endpoint(req: RequestCallbackRequest):
    """
    Creates a callback task. Assigns it to the contact if found,
    otherwise assigns it to a generic system contact.
    """
    contact_id_to_use = None
    search_result = ghl_client.search_contact_by_phone(req.phone)

    if search_result and search_result.get("total", 0) > 0:
        contact_id_to_use = search_result["contacts"][0]["id"]
    else:
        contact_id_to_use = config.GHL_UNASSIGNED_CONTACT_ID

    task_title = f"Rückruf angefordert: {req.first_name}."
    task_body = (
        f"{req.first_name} hat einen Rückruf angefordert.\n"
        f"Telefonnummer: {req.phone}\n"
        f"Grund für den Rückruf: {req.reason}"
    )
    due_date = (datetime.datetime.now(ZoneInfo("Europe/Berlin")) + datetime.timedelta(seconds=5)).isoformat()
    
    ghl_client.create_task(
        contact_id=contact_id_to_use,
        title=task_title,
        body=task_body,
        due_date=due_date,
        assigned_to_id=config.GHL_ASSIGNED_USER_ID
    )

    return {"message": "Callback task created successfully."}