# main.py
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
logging.basicConfig(level=logging.INFO, filename="app.log")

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
        req = VapiToolCallRequest(**data)
        
        # Extract tool call details from the Vapi payload
        if not req.message.toolCalls:
            return jsonify({"results": [{"toolCallId": "unknown", "result": "Error: No tool calls found in the request."}]}), 400

        tool_call = req.message.toolCalls[0]
        tool_call_id = tool_call.id
        arguments = tool_call.function.arguments
        
        first_name = arguments.get("first_name")
        last_name = arguments.get("last_name") 
        phone = arguments.get("phone")

        logger.info(f"Processing tool call '{tool_call_id}' for creating contact: {first_name} {last_name} ({phone})")

        if not all([first_name, last_name, phone]):
            error_message = "Missing 'first_name', 'last_name', or 'phone' in tool call arguments."
            logger.error(error_message)
            return jsonify({
                "results": [{
                    "toolCallId": tool_call_id,
                    "result": f"Error: {error_message}"
                }]
            })

        result = ghl_client.create_contact(first_name, last_name, phone)
        print(result)
        contact_id = result.get("contact", {}).get("id")
        
        success_message = f"Der Kontakt wurde erfolgreich erstellt.\nContact ID: {contact_id}"
        return jsonify({
            "results": [{
                "toolCallId": tool_call_id,
                "result": success_message
            }]
        })
        
    except ContactExistsError:
        error_message = "Dieser Kontakt existiert bereits in der Datenbank. Bitte verwenden Sie das Tool search_contact, um dieses spezifische Profil in der Datenbank zu suchen."
        return jsonify({
            "results": [{
                "toolCallId": tool_call_id if 'tool_call_id' in locals() else "unknown",
                "result": error_message
            }]
        })
    except Exception as e:
        logger.error(f"Error creating contact: {str(e)}")
        error_message = "An internal error occurred."
        return jsonify({
            "results": [{
                "toolCallId": tool_call_id if 'tool_call_id' in locals() else "unknown",
                "result": error_message
            }]
        })


@app.route("/search-contact", methods=["POST"])
def search_contact_endpoint():
    """
    Searches for an existing contact by phone number and returns their details.
    Updated to handle Vapi tool call format.
    """
    try:
        data = request.get_json()
        req = VapiToolCallRequest(**data)
        
        # Extract tool call details from the Vapi payload
        if not req.message.toolCalls:
            return jsonify({"results": [{"toolCallId": "unknown", "result": "Error: No tool calls found in the request."}]}), 400

        tool_call = req.message.toolCalls[0]
        tool_call_id = tool_call.id
        arguments = tool_call.function.arguments
        
        phone_number = arguments.get("number")

        logger.info(f"Processing tool call '{tool_call_id}' for searching contact: {phone_number}")

        if not phone_number:
            error_message = "Missing 'number' in tool call arguments."
            logger.error(error_message)
            return jsonify({
                "results": [{
                    "toolCallId": tool_call_id,
                    "result": f"Error: {error_message}"
                }]
            })

        search_result = ghl_client.search_contact_by_phone(phone_number)
        print(f"Search result from the main {phone_number}: {search_result}")
        logger.info(f"Search result for {phone_number}: {search_result}")

        # Check the new response structure with direct contact object
        if not search_result or not search_result.get("contact"):
            error_message = "Der Kontakt mit dieser Telefonnummer wurde nicht gefunden."
            return jsonify({
                "results": [{
                    "toolCallId": tool_call_id,
                    "result": error_message
                }]
            })
        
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
        return jsonify({
            "results": [{
                "toolCallId": tool_call_id,
                "result": success_message
            }]
        })
        
    except Exception as e:
        logger.error(f"Error searching contact: {str(e)}")
        error_message = "An internal error occurred."
        return jsonify({
            "results": [{
                "toolCallId": tool_call_id if 'tool_call_id' in locals() else "unknown",
                "result": error_message
            }]
        })


@app.route("/check-availability", methods=["POST"])
def check_availability_endpoint():
    """
    Receives a tool call from Vapi, checks for available slots,
    and returns the result in the format Vapi expects.
    """
    try:
        data = request.get_json()
        req = VapiToolCallRequest(**data)
        
        if not req.message.toolCalls:
            return jsonify({"detail": "No tool calls found in the request."}), 400

        tool_call = req.message.toolCalls[0]
        tool_call_id = tool_call.id
        arguments = tool_call.function.arguments
        
        date_string = arguments.get("date")
        service_cluster = arguments.get("service")

        logger.info(f"Processing tool call '{tool_call_id}' for service '{service_cluster}' on date '{date_string}'")

        if not date_string or not service_cluster:
            error_message = "Missing 'date' or 'service' in tool call arguments."
            logger.error(error_message)
            return jsonify({
                "results": [{
                    "toolCallId": tool_call_id,
                    "result": f"Error: {error_message}"
                }]
            })

        # 2. Parse the date directly from the formatted string
        berlin_tz = ZoneInfo("Europe/Berlin")
        try:
            # Parse the ISO formatted date string directly
            target_datetime = datetime.datetime.fromisoformat(date_string)
            target_date = target_datetime.date()
            print(f"Parsed target date from '{date_string}': {target_date}")
        except ValueError as e:
            error_message = f"Could not parse the date format '{date_string}'. Expected format: '2025-07-19T12:39:47.839211+02:00'"
            logger.error(f"{error_message}. Error: {str(e)}")
            return jsonify({
                "results": [{
                    "toolCallId": tool_call_id,
                    "result": f"Error: {error_message}"
                }]
            })
        calendar_id = config.GHL_CALENDAR_MAP.get(service_cluster)
        
        if not calendar_id:
            error_message = f"Invalid service cluster: {service_cluster}"
            logger.error(error_message)
            return jsonify({
                "results": [{
                    "toolCallId": tool_call_id,
                    "result": f"Error: {error_message}"
                }]
            })

        # 3. Loop up to 3 days to find slots (your existing logic is perfect)
        final_message = "Leider sind an diesem Tag und den darauffolgenden zwei Tagen keine verfügbaren Termine vorhanden."  # Default message
        for day_offset in range(3):
            check_date = target_date + datetime.timedelta(days=day_offset)
            
            start_dt = datetime.datetime.combine(check_date, datetime.time.min, tzinfo=berlin_tz)
            end_dt = datetime.datetime.combine(check_date, datetime.time.max, tzinfo=berlin_tz)
            
            start_epoch = int(start_dt.timestamp() * 1000)
            end_epoch = int(end_dt.timestamp() * 1000)

            slots = ghl_client.get_free_slots(calendar_id, start_epoch, end_epoch)
            print(f"Retrieved slots for {check_date}: {slots}")
            # Using your efficient native parser instead of an extra OpenAI call
            formatted_slots = parse_slots_natively(slots)
            
            if formatted_slots:
                if day_offset == 0:
                    final_message = f"Dies sind alle verfügbaren Termine für {check_date.strftime('%Y-%m-%d')}:\n{formatted_slots}"
                else:
                    final_message = f"Es gab keine verfügbaren Termine am gewünschten Tag. Hier sind jedoch die verfügbaren Termine für den {check_date.strftime('%Y-%m-%d')}:\n{formatted_slots}"
                break  # Exit the loop once slots are found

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
        return jsonify(response_payload)
        
    except Exception as e:
        logger.error(f"Error checking availability: {str(e)}")
        return jsonify({"detail": "An internal error occurred."}), 500


@app.route("/book-appointment", methods=["POST"])
def book_appointment_endpoint():
    try:
        data = request.get_json()
        logger.info(f"--- RAW VAPI REQUEST BODY FOR /book-appointment ---")
        logger.info(data)
        logger.info(f"----------------------------------------------------")
      
        req = VapiToolCallRequest(**data)
        # Extract tool call details from the Vapi payload
        if not req.message.toolCalls:
            return jsonify({"results": [{"toolCallId": "unknown", "result": "Error: No tool calls found in the request."}]}), 400

        tool_call = req.message.toolCalls[0]
        tool_call_id = tool_call.id
        arguments = tool_call.function.arguments
        
        # Extract booking parameters from arguments
        cluster = arguments.get("cluster")
        title = arguments.get("title")
        start_time = arguments.get("startTime")
        end_time = arguments.get("endTime")
        contact_id = arguments.get("contact_id")
        first_name = arguments.get("first_name")
        phone = arguments.get("phone")

        logger.info(f"Processing tool call '{tool_call_id}' for booking appointment: {title} in {cluster}")

        # Validate required parameters
        if not all([cluster, title, start_time, end_time, contact_id]):
            error_message = "Missing required booking parameters: 'cluster', 'title', 'startTime', 'endTime', or 'contact_id'"
            logger.error(error_message)
            return jsonify({
                "results": [{
                    "toolCallId": tool_call_id,
                    "result": f"Error: {error_message}"
                }]
            })

        calendar_id = config.GHL_CALENDAR_MAP.get(cluster)
        if not calendar_id:
            error_message = f"Invalid service cluster: {cluster}"
            logger.error(error_message)
            return jsonify({
                "results": [{
                    "toolCallId": tool_call_id,
                    "result": f"Error: {error_message}"
                }]
            })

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
            due_date = (datetime.datetime.now(ZoneInfo("Europe/Berlin")) + datetime.timedelta(seconds=5)).isoformat()
            task_title = f"NOTFALLTERMIN! Rufen Sie {first_name or 'Kunde'} an."
            task_body = (
            f"{first_name} hat einen Rückruf angefordert.\n"
            f"Telefonnummer: {phone}\n"
            f"Grund für den Rückruf: {title}"
        )
            ghl_client.create_task(contact_id, task_title, task_body, due_date, config.GHL_ASSIGNED_USER_ID)

        if booking_res.status_code != 201:
            error_message = "Der von Ihnen gewählte Termin ist nicht mehr verfügbar."
            return jsonify({
                "results": [{
                    "toolCallId": tool_call_id,
                    "result": error_message
                }]
            })
        
        # Extract event ID from successful booking response
        booking_data = booking_res.json()
        event_id = booking_data.get("id") or booking_data.get("eventId") or "N/A"
        
        # Prepare detailed booking information
        booking_details = (
            f"Event ID: {event_id}\n"
            f"Contact ID: {contact_id}\n"
            f"Cluster: {cluster}\n"
            f"Title: {title}\n"
            f"Start Time: {start_time}\n"
            f"End Time: {end_time}\n"
            f"First Name: {first_name or 'N/A'}\n"
            f"Phone: {phone or 'N/A'}"
        )
        
        # Return success message based on cluster with all booking details
        if cluster == "Cluster 4":
            success_message = f"Der Termin wurde erfolgreich vereinbart. Einer unserer Mitarbeiter wird sich bezüglich dieses Termins mit Ihnen in Verbindung setzen.\n\nBooking Details:\n{booking_details}"
        else:
            success_message = f"Der Termin wurde erfolgreich gebucht.\n\nBooking Details:\n{booking_details}"
            
        return jsonify({
            "results": [{
                "toolCallId": tool_call_id,
                "result": success_message
            }]
        })
        
    except Exception as e:
        logger.error(f"Error booking appointment: {str(e)}")
        error_message = "An internal error occurred while booking the appointment."
        return jsonify({
            "results": [{
                "toolCallId": tool_call_id if 'tool_call_id' in locals() else "unknown",
                "result": error_message
            }]
        })


@app.route("/request-callback", methods=["POST"])
def request_callback_endpoint():
    """
    Receives a tool call from Vapi to create a callback task.
    This version is updated to handle the new direct response from the GHL client.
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
        
        # Check the new response structure with direct contact object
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


@app.route("/check-existing-appointment", methods=["POST"])
def check_existing_appointment_endpoint():
    """
    Receives a tool call from Vapi to check existing appointments for a contact.
    Returns the appointment details in the format Vapi expects.
    """
    try:
        data = request.get_json()
        logger.info(f"--- RAW VAPI REQUEST BODY FOR /check-existing-appointment ---")
        logger.info(data)
        logger.info(f"----------------------------------------------------")
        
        req = VapiToolCallRequest(**data)
        
        # Extract tool call details from the Vapi payload
        if not req.message.toolCalls:
            return jsonify({"results": [{"toolCallId": "unknown", "result": "Error: No tool calls found in the request."}]}), 400

        tool_call = req.message.toolCalls[0]
        tool_call_id = tool_call.id
        arguments = tool_call.function.arguments
        
        contact_id = arguments.get("contact_id")

        logger.info(f"Processing tool call '{tool_call_id}' for checking existing appointments for contact: {contact_id}")

        if not contact_id:
            error_message = "Missing 'contact_id' in tool call arguments."
            logger.error(error_message)
            return jsonify({
                "results": [{
                    "toolCallId": tool_call_id,
                    "result": f"Error: {error_message}"
                }]
            })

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
                
                # Format the start and end times for display
                formatted_start = "N/A"
                formatted_end = "N/A"
                
                if start_time != "N/A":
                    try:
                        # Parse the datetime - API format: "2025-08-09 09:00:00"
                        start_dt = datetime.datetime.strptime(start_time, '%Y-%m-%d %H:%M:%S')
                        formatted_start = start_dt.strftime('%Y-%m-%d %H:%M')
                    except:
                        formatted_start = start_time
                
                if end_time != "N/A":
                    try:
                        # Parse the datetime - API format: "2025-08-09 09:30:00"
                        end_dt = datetime.datetime.strptime(end_time, '%Y-%m-%d %H:%M:%S')
                        formatted_end = end_dt.strftime('%Y-%m-%d %H:%M')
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

        logger.info(f"Final result for tool call '{tool_call_id}': {final_message}")
        response_payload = {
            "results": [
                {
                    "toolCallId": tool_call_id,
                    "result": final_message
                }
            ]
        }
        return jsonify(response_payload)
        
    except Exception as e:
        logger.error(f"Error checking existing appointments: {str(e)}")
        error_message = "An internal error occurred while checking existing appointments."
        return jsonify({
            "results": [{
                "toolCallId": tool_call_id if 'tool_call_id' in locals() else "unknown",
                "result": error_message
            }]
        })


@app.route("/reschedule-appointment", methods=["POST"])
def reschedule_appointment_endpoint():
    """
    Receives a tool call from Vapi to reschedule an existing appointment.
    Returns the result in the format Vapi expects.
    """
    try:
        data = request.get_json()
        logger.info(f"--- RAW VAPI REQUEST BODY FOR /reschedule-appointment ---")
        logger.info(data)
        logger.info(f"----------------------------------------------------")
        
        req = VapiToolCallRequest(**data)
        
        # Extract tool call details from the Vapi payload
        if not req.message.toolCalls:
            return jsonify({"results": [{"toolCallId": "unknown", "result": "Error: No tool calls found in the request."}]}), 400

        tool_call = req.message.toolCalls[0]
        tool_call_id = tool_call.id
        arguments = tool_call.function.arguments
        
        # Extract required parameters
        event_id = arguments.get("event_id")
        start_time = arguments.get("startTime")
        end_time = arguments.get("endTime")
        
        # Extract optional parameters
        cluster = arguments.get("cluster")  # This comes as cluster name like "Cluster 1"
        title = arguments.get("title")

        logger.info(f"Processing tool call '{tool_call_id}' for rescheduling appointment: {event_id}")

        # Validate required parameters
        if not all([event_id, start_time, end_time]):
            error_message = "Missing required parameters: 'event_id', 'startTime', or 'endTime'"
            logger.error(error_message)
            return jsonify({
                "results": [{
                    "toolCallId": tool_call_id,
                    "result": f"Error: {error_message}"
                }]
            })

        # Map cluster to actual calendar ID if provided
        calendar_id = None
        if cluster:
            calendar_id = config.GHL_CALENDAR_MAP.get(cluster)
            if not calendar_id:
                error_message = f"Invalid service cluster: {cluster}"
                logger.error(error_message)
                return jsonify({
                    "results": [{
                        "toolCallId": tool_call_id,
                        "result": f"Error: {error_message}"
                    }]
                })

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
            return jsonify({
                "results": [{
                    "toolCallId": tool_call_id,
                    "result": error_message
                }]
            })
        
        # Prepare success message with details
        reschedule_details = (
            f"Event ID: {event_id}\n"
            f"Neue Startzeit: {start_time}\n"
            f"Neue Endzeit: {end_time}"
        )
        
        if cluster:
            reschedule_details += f"\nNeuer Cluster: {cluster}"
        if title:
            reschedule_details += f"\nNeuer Titel: {title}"
            
        success_message = f"Der Termin wurde erfolgreich umgeplant.\n\nDetails:\n{reschedule_details}"
        
        logger.info(f"Final result for tool call '{tool_call_id}': Appointment rescheduled successfully")
        response_payload = {
            "results": [
                {
                    "toolCallId": tool_call_id,
                    "result": success_message
                }
            ]
        }
        return jsonify(response_payload)
        
    except Exception as e:
        logger.error(f"Error rescheduling appointment: {str(e)}")
        error_message = "An internal error occurred while rescheduling the appointment."
        return jsonify({
            "results": [{
                "toolCallId": tool_call_id if 'tool_call_id' in locals() else "unknown",
                "result": error_message
            }]
        })


@app.route("/cancel-appointment", methods=["POST"])
def cancel_appointment_endpoint():
    """
    Endpoint to cancel/delete an appointment using eventId.
    Expects a VAPI tool call request with eventId argument.
    """
    try:
        data = request.get_json()
        logger.info(f"--- RAW VAPI REQUEST BODY FOR /cancel-appointment ---")
        logger.info(data)
        logger.info(f"------------------------------------------------------")
        
        req = VapiToolCallRequest(**data)
        
        # Extract tool call details from the Vapi payload
        if not req.message.toolCalls:
            return jsonify({"results": [{"toolCallId": "unknown", "result": "Error: No tool calls found in the request."}]}), 400

        tool_call = req.message.toolCalls[0]
        tool_call_id = tool_call.id
        arguments = tool_call.function.arguments
        
        event_id = arguments.get("eventId")

        logger.info(f"Processing tool call '{tool_call_id}' for canceling appointment with eventId: {event_id}")

        if not event_id:
            error_message = "Missing required parameter: 'eventId'"
            logger.error(error_message)
            return jsonify({
                "results": [{
                    "toolCallId": tool_call_id,
                    "result": error_message
                }]
            }), 400

        # Call the GHL client to delete the appointment
        response = ghl_client.delete_appointment(event_id)
        
        if response.status_code == 200:
            success_message = f"Der Termin wurde erfolgreich storniert.\n\nEvent ID: {event_id}"
            logger.info(f"Appointment canceled successfully. Event ID: {event_id}")
            response_payload = {
                "results": [
                    {
                        "toolCallId": tool_call_id,
                        "result": success_message
                    }
                ]
            }
            return jsonify(response_payload)
        else:
            error_message = f"Fehler beim Stornieren des Termins. Event ID: {event_id}. Status: {response.status_code}"
            logger.error(f"Failed to cancel appointment. Event ID: {event_id}, Status: {response.status_code}, Response: {response.text}")
            return jsonify({
                "results": [{
                    "toolCallId": tool_call_id,
                    "result": error_message
                }]
            }), 400
        
    except Exception as e:
        logger.error(f"Error canceling appointment: {str(e)}")
        error_message = "An internal error occurred while canceling the appointment."
        return jsonify({
            "results": [{
                "toolCallId": tool_call_id if 'tool_call_id' in locals() else "unknown",
                "result": error_message
            }]
        })


@app.route("/resolve-date", methods=["POST"])
def resolve_date_endpoint():
    """
    Endpoint to resolve natural language date queries into specific dates using OpenAI.
    Expects a VAPI tool call request with date_query and current_date_iso arguments.
    Uses the get_date_from_string function from openai_client.py for date parsing.
    """
    try:
        data = request.get_json()
        req = VapiToolCallRequest(**data)
        
        # Extract tool call details from the Vapi payload
        if not req.message.toolCalls:
            return jsonify({"results": [{"toolCallId": "unknown", "result": "Error: No tool calls found in the request."}]}), 400

        tool_call = req.message.toolCalls[0]
        tool_call_id = tool_call.id
        arguments = tool_call.function.arguments
        
        date_query = arguments.get("date_query")
        current_date_iso = arguments.get("current_date_iso")

        logger.info(f"Processing tool call '{tool_call_id}' for resolving date: '{date_query}' with current date: '{current_date_iso}'")

        if not date_query:
            error_message = "Missing 'date_query' in tool call arguments."
            logger.error(error_message)
            return jsonify({
                "results": [{
                    "toolCallId": tool_call_id,
                    "result": error_message
                }]
            }), 400

        # Use current date if not provided
        if not current_date_iso:
            current_date_iso = datetime.datetime.now().strftime('%Y-%m-%d')
            logger.info(f"No current_date_iso provided, using current date: {current_date_iso}")

        # Call the OpenAI get_date_from_string function
        resolved_date = openai_client.get_date_from_string(date_query, current_date_iso)
        
        success_message = f"Date '{date_query}' resolved to: {resolved_date}"
        logger.info(f"Date resolution successful for '{date_query}': {resolved_date}")
        response_payload = {
            "results": [
                {
                    "toolCallId": tool_call_id,
                    "result": success_message
                }
            ]
        }
        
        return jsonify(response_payload)
        
    except Exception as e:
        logger.error(f"Error resolving date: {str(e)}")
        error_message = "An internal error occurred while resolving the date."
        return jsonify({
            "results": [{
                "toolCallId": tool_call_id if 'tool_call_id' in locals() else "unknown",
                "result": error_message
            }]
        })


if __name__ == "__main__":
    app.run(debug=True, host="0.0.0.0", port=8000)
