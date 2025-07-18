# main_fastapi_backup_fixed.py - Properly converted Flask version
import datetime
import logging
from zoneinfo import ZoneInfo
from flask import Flask, request, jsonify
from flask_cors import CORS
from typing import Optional
import json

logger = logging.getLogger(__name__)

# Import your Pydantic models
from models import (
    CreateContactRequest,
    SearchContactRequest,
    VapiToolCallRequest,
    BookAppointmentPayload,
    RequestCallbackRequest
)

# Import your service clients and config
from services import ghl_client, openai_client
from services.ghl_client import ContactExistsError
import config

app = Flask(__name__)
CORS(app)  # Enable CORS for all routes

# Configure logging
logging.basicConfig(level=logging.INFO)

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

@app.route("/create-contact", methods=["POST"])
def create_contact_endpoint():
    try:
        data = request.get_json()
        req = CreateContactRequest(**data)
        result = ghl_client.create_contact(req.first_name, req.last_name, req.phone)
        contact_id = result.get("contact", {}).get("id")
        return jsonify({"message": f"Der Kontakt wurde erfolgreich erstellt.\nContact ID: {contact_id}"})
    except ContactExistsError:
        return jsonify({"detail": "Dieser Kontakt existiert bereits in der Datenbank. Bitte verwenden Sie das Tool search_contact, um dieses spezifische Profil in der Datenbank zu suchen."}), 409
    except Exception as e:
        logger.error(f"Error creating contact: {str(e)}")
        return jsonify({"detail": "An internal error occurred."}), 500


@app.route("/search-contact", methods=["POST"])
def search_contact_endpoint():
    """
    Searches for an existing contact by phone number and returns their details.
    This version is updated to handle the new direct response from the GHL client.
    """
    try:
        data = request.get_json()
        req = SearchContactRequest(**data)
        search_result = ghl_client.search_contact_by_phone(req.phone)
        logger.info(f"Search result for {req.phone}: {search_result}")

        # This new condition correctly checks the direct response from the lookup API.
        if not search_result or not search_result.get("contacts"):
            return jsonify({"detail": "Der Kontakt mit dieser Telefonnummer wurde nicht gefunden."}), 404
        
        contact = search_result["contacts"][0]
        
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

        return jsonify({"message": f"Hier sind die Profilinformationen:\n{contact_info}"})
    except Exception as e:
        logger.error(f"Error searching contact: {str(e)}")
        return jsonify({"detail": "An internal error occurred."}), 500


@app.route("/check-availability", methods=["POST"])
def check_availability_endpoint():
    try:
        data = request.get_json()
        req = VapiToolCallRequest(**data)
        
        if not req.message.toolCalls:
            return jsonify({"detail": "No tool calls found in the request."}), 400

        tool_call = req.message.toolCalls[0]
        tool_call_id = tool_call.id
        arguments = tool_call.function.arguments
        day_string = arguments.get("day")
        service_cluster = arguments.get("service")

        if not day_string or not service_cluster:
            error_message = "Missing 'day' or 'service' in tool call arguments."
            return jsonify({"results": [{"toolCallId": tool_call_id, "result": f"Error: {error_message}"}]})

        berlin_tz = ZoneInfo("Europe/Berlin")
        today_str = datetime.datetime.now(berlin_tz).isoformat()
        target_date_str = openai_client.get_date_from_string(day_string, today_str)
        
        if not target_date_str:
            error_message = f"Could not determine a valid date from the input '{day_string}'."
            return jsonify({"results": [{"toolCallId": tool_call_id, "result": f"Error: {error_message}"}]})

        target_date = datetime.datetime.fromisoformat(target_date_str).date()
        calendar_id = config.GHL_CALENDAR_MAP.get(service_cluster)
        
        if not calendar_id:
            error_message = f"Invalid service cluster: {service_cluster}"
            return jsonify({"results": [{"toolCallId": tool_call_id, "result": f"Error: {error_message}"}]})

        final_message = "Leider sind an diesem Tag und den darauffolgenden zwei Tagen keine verfügbaren Termine vorhanden."
        for day_offset in range(3):
            check_date = target_date + datetime.timedelta(days=day_offset)
            start_dt = datetime.datetime.combine(check_date, datetime.time.min, tzinfo=berlin_tz)
            end_dt = datetime.datetime.combine(check_date, datetime.time.max, tzinfo=berlin_tz)
            start_epoch = int(start_dt.timestamp() * 1000)
            end_epoch = int(end_dt.timestamp() * 1000)
            slots = ghl_client.get_free_slots(calendar_id, start_epoch, end_epoch)
            formatted_slots = parse_slots_natively(slots)
            if formatted_slots:
                if day_offset == 0:
                    final_message = f"Dies sind alle verfügbaren Termine für {check_date.strftime('%Y-%m-%d')}:\n{formatted_slots}"
                else:
                    final_message = f"Es gab keine verfügbaren Termine am gewünschten Tag. Hier sind jedoch die verfügbaren Termine für den {check_date.strftime('%Y-%m-%d')}:\n{formatted_slots}"
                break
                
        response_payload = {"results": [{"toolCallId": tool_call_id, "result": final_message}]}
        return jsonify(response_payload)
    except Exception as e:
        logger.error(f"Error checking availability: {str(e)}")
        return jsonify({"detail": "An internal error occurred."}), 500


@app.route("/book-appointment", methods=["POST"])
def book_appointment_endpoint():
    """Book an appointment - Flask version"""
    try:
        data = request.get_json()
        payload = BookAppointmentPayload(**data)
        
        args = payload.args
        appointment_title = openai_client.get_appointment_title_from_transcript(payload.call.transcript)
        
        if args.cluster == "Cluster 4":
            due_date = (datetime.datetime.now(ZoneInfo("Europe/Berlin")) + datetime.timedelta(seconds=5)).isoformat()
            task_title = f"NOTFALLTERMIN! Rufen Sie {args.first_name} an."
            task_body = f"Der Kunde hat einen Notfalltermin gebucht für: {appointment_title}"
            ghl_client.create_task(args.contact_id, task_title, task_body, due_date, config.GHL_ASSIGNED_USER_ID)

        custom_fields_to_update = {}
        if args.device_type:
            custom_fields_to_update["device_type"] = args.device_type
        if args.device_manufacturer:
            custom_fields_to_update["device_manufacturer"] = args.device_manufacturer
        
        if custom_fields_to_update:
            ghl_client.update_contact_custom_fields(args.contact_id, custom_fields_to_update)

        calendar_id = config.GHL_CALENDAR_MAP.get(args.cluster)
        booking_res = ghl_client.book_appointment(
            calendar_id=calendar_id,
            contact_id=args.contact_id,
            start_time_iso=args.date_and_time,
            title=appointment_title
        )

        if booking_res.status_code != 201:
            return jsonify({"message": "Der von Ihnen gewählte Termin ist nicht mehr verfügbar."})
        
        if args.cluster == "Cluster 4":
            return jsonify({"message": "Der Termin wurde erfolgreich vereinbart. Einer unserer Mitarbeiter wird sich bezüglich dieses Termins mit Ihnen in Verbindung setzen."})
        else:
            return jsonify({"message": "Der Termin wurde erfolgreich gebucht."})
    except Exception as e:
        logger.error(f"Error booking appointment: {str(e)}")
        return jsonify({"detail": "An internal error occurred."}), 500


@app.route("/request-callback", methods=["POST"])
def request_callback_endpoint():
    """
    Receives a tool call from Vapi to create a callback task.
    Flask version - converted from FastAPI async patterns.
    """
    try:
        data = request.get_json()
        logger.info(f"--- RAW VAPI REQUEST BODY FOR /request-callback ---")
        logger.info(data)
        logger.info(f"----------------------------------------------------")
        
        req = VapiToolCallRequest(**data)
        tool_call = req.message.toolCalls[0]
        tool_call_id = tool_call.id
        arguments = tool_call.function.arguments
        first_name = arguments.get("first_name")
        phone = arguments.get("phone")
        reason = arguments.get("reason")

        if not all([first_name, phone, reason]):
            error_msg = "Missing 'first_name', 'phone', or 'reason' in arguments."
            logger.error(error_msg)
            return jsonify({"results": [{"toolCallId": tool_call_id, "result": f"Error: {error_msg}"}]}), 400

        logger.info(f"Processing parsed callback request '{tool_call_id}' for {first_name} ({phone})")
        search_result = ghl_client.search_contact_by_phone(phone)
        contact_id_to_use = None
        
        # This new condition correctly checks the direct response from the lookup API.
        if search_result and search_result.get("contacts"):
            contact_id_to_use = search_result["contacts"][0]["id"]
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

        due_date = (datetime.datetime.now(ZoneInfo("Europe/Berlin")) + datetime.timedelta(seconds=5)).strftime("%Y-%m-%dT%H:%M:%S%z")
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

        response_payload = {
            "results": [{"toolCallId": tool_call_id, "result": final_message}]
        }
        return jsonify(response_payload)

    except Exception as e:
        logger.error(f"An unexpected error occurred during callback creation: {str(e)}", exc_info=True)
        final_message = "An internal error occurred while creating the callback task."
        
        # Try to get tool_call_id if possible
        try:
            data = request.get_json()
            req = VapiToolCallRequest(**data)
            tool_call_id = req.message.toolCalls[0].id
        except:
            tool_call_id = "unknown"
        
        response_payload = {
            "results": [{"toolCallId": tool_call_id, "result": final_message}]
        }
        return jsonify(response_payload)


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=8000)
