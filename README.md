# Plumbing GHL Backend - Flask Version

This is a Flask-based backend that replicates n8n workflows for a conversational AI system. It has been converted from FastAPI to Flask while maintaining all the same endpoints and functionality.

## Changes Made

### Framework Migration

- **FastAPI → Flask**: Complete conversion from FastAPI to Flask framework
- **Uvicorn → Flask Dev Server**: Replaced Uvicorn ASGI server with Flask's built-in development server
- **HTTPException → Flask Error Handling**: Converted FastAPI's HTTPException to Flask's error handling with jsonify responses
- **Request/Response Handling**: Updated to use Flask's request object and jsonify for responses

### Dependencies Updated

- Removed: `fastapi`, `uvicorn[standard]`
- Added: `flask`, `flask-cors`
- Kept: `pydantic`, `requests`, `openai`, `python-dotenv`

### File Structure

```
├── main.py                    # Main Flask application (converted from FastAPI)
├── main_fastapi_backup.py     # Backup of original FastAPI version
├── run_server.py              # Flask server runner script
├── models.py                  # Pydantic models (unchanged)
├── config.py                  # Configuration (unchanged)
├── requirements.txt           # Updated dependencies
├── Dockerfile                 # Docker configuration for Flask
├── services/                  # Service modules (unchanged)
│   ├── __init__.py
│   ├── ghl_client.py
│   ├── openai_client.py
│   └── utils.py
└── README.md                  # This file
```

## API Endpoints

All endpoints maintain the same functionality and request/response formats:

1. **POST /create-contact** - Create a new contact
2. **POST /search-contact** - Search for existing contact by phone
3. **POST /check-availability** - Check appointment availability
4. **POST /book-appointment** - Book an appointment
5. **POST /request-callback** - Request a callback

## Running the Application

### Method 1: Using the Runner Script (Recommended)

```bash
python run_server.py
```

### Method 2: Direct Flask Run

```bash
python -m flask --app main run --host 0.0.0.0 --port 8000 --debug
```

### Method 3: Docker

```bash
# Build the image
docker build -t plumbing-ghl-backend .

# Run the container
docker run -p 8000:8000 --env-file .env plumbing-ghl-backend
```

## Environment Variables

The application supports the following environment variables:

- `FLASK_HOST` - Host to bind to (default: 0.0.0.0)
- `FLASK_PORT` - Port to listen on (default: 8000)
- `FLASK_DEBUG` - Enable debug mode (default: True)

Plus all the existing GHL and OpenAI configuration variables.

## Installation

1. Install dependencies:

```bash
pip install -r requirements.txt
```

2. Set up your environment variables in a `.env` file
3. Run the application using one of the methods above

## Key Differences from FastAPI Version

1. **Error Handling**: Flask uses tuple returns for status codes instead of raising HTTPException
2. **Request Parsing**: Uses `request.get_json()` instead of automatic Pydantic parsing
3. **Response Format**: Uses `jsonify()` for JSON responses
4. **CORS**: Explicitly enabled using flask-cors
5. **Server**: Uses Flask's development server instead of Uvicorn

## Validation

The application still uses Pydantic models for request validation, but the validation is now done manually in each endpoint by creating Pydantic model instances from the request JSON.

## Testing

All endpoints can be tested using the same request formats as the original FastAPI version. The API contracts remain unchanged.
