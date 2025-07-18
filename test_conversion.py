#!/usr/bin/env python3
"""
Test script to verify the Flask application structure
"""

import sys
import os

def test_imports():
    """Test that all required modules can be imported"""
    try:
        # Test core imports
        import datetime
        import logging
        from zoneinfo import ZoneInfo
        from flask import Flask, request, jsonify
        from typing import Optional
        import json
        
        print("✓ Core imports successful")
        
        # Test pydantic models
        from models import (
            CreateContactRequest,
            SearchContactRequest,
            VapiToolCallRequest,
            BookAppointmentPayload,
            RequestCallbackRequest
        )
        print("✓ Pydantic models imported successfully")
        
        # Test service imports
        from services import ghl_client, openai_client
        from services.ghl_client import ContactExistsError
        import config
        print("✓ Service modules imported successfully")
        
        return True
        
    except ImportError as e:
        print(f"✗ Import error: {e}")
        return False
    except Exception as e:
        print(f"✗ Unexpected error: {e}")
        return False

def test_flask_app():
    """Test that the Flask app can be created"""
    try:
        import sys
        # Import without flask-cors first
        sys.path.insert(0, os.getcwd())
        
        # Mock flask-cors if not available
        if 'flask_cors' not in sys.modules:
            class MockCORS:
                def __init__(self, app): pass
            sys.modules['flask_cors'] = type('MockModule', (), {'CORS': MockCORS})()
        
        from main import app
        print("✓ Flask app created successfully")
        
        # Test that routes are registered
        routes = [rule.rule for rule in app.url_map.iter_rules()]
        expected_routes = [
            '/create-contact',
            '/search-contact', 
            '/check-availability',
            '/book-appointment',
            '/request-callback'
        ]
        
        for route in expected_routes:
            if route in routes:
                print(f"✓ Route {route} registered")
            else:
                print(f"✗ Route {route} missing")
                return False
                
        return True
        
    except Exception as e:
        print(f"✗ Flask app error: {e}")
        return False

if __name__ == "__main__":
    print("Testing Flask Application Conversion...")
    print("=" * 50)
    
    success = True
    
    print("\n1. Testing imports...")
    if not test_imports():
        success = False
    
    print("\n2. Testing Flask app...")
    if not test_flask_app():
        success = False
    
    print("\n" + "=" * 50)
    if success:
        print("✓ All tests passed! Flask conversion successful.")
        print("\nTo run the application:")
        print("1. Install dependencies: pip install -r requirements.txt")
        print("2. Run server: python run_server.py")
    else:
        print("✗ Some tests failed. Please check the errors above.")
        sys.exit(1)
