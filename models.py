# models.py
from pydantic import BaseModel
from typing import Optional, List, Dict, Any

# --- Vapi Specific Models for Tool Calling ---

class FunctionCall(BaseModel):
    """Models the 'function' object within a tool call."""
    name: str
    arguments: Dict[str, Any]

class ToolCall(BaseModel):
    """Models a single tool call from Vapi."""
    id: str
    type: str
    function: FunctionCall

class VapiMessage(BaseModel):
    """Models the 'message' object that contains the list of tool calls."""
    toolCalls: List[ToolCall]

class VapiToolCallRequest(BaseModel):
    """The top-level request model for an incoming tool call from Vapi."""
    message: VapiMessage

# --- Existing Models for Other Endpoints (Keep them as they are) ---

class CreateContactRequest(BaseModel):
    first_name: str
    last_name: str
    phone: str

class SearchContactRequest(BaseModel):
    number: str

class BookAppointmentArgs(BaseModel):
    contact_id: str
    cluster: str
    startTime: str
    endTime: str
    first_name: str
    title: str  # Title for the appointment
    # device_type: Optional[str] = None
    # device_manufacturer: Optional[str] = None

class CallPayload(BaseModel):
    transcript: str

class BookAppointmentPayload(BaseModel):
    cluster: str
    title: str
    startTime: str
    endTime: str
    contact_id: str
    first_name: Optional[str] = None
    phone: Optional[str] = None
    reason: Optional[str] = None
    # device_type: Optional[str] = None
    # device_manufacturer: Optional[str] = None

class RequestCallbackRequest(BaseModel):
    first_name: str
    phone: str
    reason: str

class UnifiedContactRequest(BaseModel):
    """Unified model for contact operations (create, search)"""
    eventType: str  # "create", "search"
    
    # Required for both operations
    phone: str
    
    # Optional for create, not used for search
    first_name: Optional[str] = None
    last_name: Optional[str] = None

class UnifiedAppointmentRequest(BaseModel):
    """Unified model for all appointment operations (book, reschedule, cancel, get)"""
    eventType: str  # "book", "reschedule", "cancel", "get"
    
    # Booking parameters
    cluster: Optional[str] = None
    title: Optional[str] = None
    startTime: Optional[str] = None
    endTime: Optional[str] = None
    contact_id: Optional[str] = None
    first_name: Optional[str] = None
    phone: Optional[str] = None
    
    # Reschedule/Cancel parameters
    eventId: Optional[str] = None  # Event ID for reschedule/cancel operations