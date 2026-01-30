#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Centralized error handlers for wikifile-transfer API.

Instead of handling errors in every route, we register these handlers
with Flask and they automatically format error responses consistently.

Just raise the appropriate exception and Flask will call the right handler!
No more manual jsonify() everywhere.
"""

from flask import jsonify
from werkzeug.exceptions import HTTPException
from exceptions import (
    WikifileTransferError,
    ValidationError,
    WikiAPIError,
    FileOperationError,
    DatabaseError,
    AuthenticationError,
    UploadError,
    ConfigurationError,
    TaskError,
    ResourceNotFoundError
)
from logging_config import get_logger

logger = get_logger(__name__)


def create_error_response(error_code, message, details=None, status_code=500):
    """
    Create a standardized error response.
    
    Args:
        error_code: Error code identifier
        message: Human-readable error message
        details: Additional error details (dict)
        status_code: HTTP status code
    
    Returns:
        Flask JSON response tuple (response, status_code)
    """
    response = {
        "success": False,
        "data": {},
        "errors": [message],
        "error_details": {
            "code": error_code,
            "message": message,
        }
    }
    
    if details:
        response["error_details"]["details"] = details
    
    return jsonify(response), status_code


def handle_validation_error(error):
    """Handle validation errors."""
    logger.warning(f"Validation error: {error.message}", extra={"extra_data": error.details})
    return create_error_response(
        error_code=error.error_code,
        message=error.message,
        details=error.details,
        status_code=400
    )


def handle_wiki_api_error(error):
    """Handle Wiki API errors."""
    logger.error(f"Wiki API error: {error.message}", extra={"extra_data": error.details})
    return create_error_response(
        error_code=error.error_code,
        message=error.message,
        details=error.details,
        status_code=502  # Bad Gateway
    )


def handle_file_operation_error(error):
    """Handle file operation errors."""
    logger.error(f"File operation error: {error.message}", extra={"extra_data": error.details})
    return create_error_response(
        error_code=error.error_code,
        message=error.message,
        details=error.details,
        status_code=500
    )


def handle_database_error(error):
    """Handle database errors."""
    logger.error(f"Database error: {error.message}", extra={"extra_data": error.details}, exc_info=True)
    
    # Don't expose internal DB details to users - security consideration!
    return create_error_response(
        error_code=error.error_code,
        message="A database error occurred. Please try again later.",
        details={"operation": error.details.get("operation")},  # Don't expose sensitive DB details
        status_code=500
    )


def handle_authentication_error(error):
    """Handle authentication errors."""
    logger.warning(f"Authentication error: {error.message}", extra={"extra_data": error.details})
    return create_error_response(
        error_code=error.error_code,
        message=error.message,
        details=error.details,
        status_code=401
    )


def handle_upload_error(error):
    """Handle upload errors."""
    logger.error(f"Upload error: {error.message}", extra={"extra_data": error.details})
    return create_error_response(
        error_code=error.error_code,
        message=error.message,
        details=error.details,
        status_code=500
    )


def handle_configuration_error(error):
    """Handle configuration errors."""
    logger.critical(f"Configuration error: {error.message}", extra={"extra_data": error.details})
    return create_error_response(
        error_code=error.error_code,
        message="A configuration error occurred. Please contact the administrator.",
        details={},  # Don't expose config details
        status_code=500
    )


def handle_task_error(error):
    """Handle async task errors."""
    logger.error(f"Task error: {error.message}", extra={"extra_data": error.details})
    return create_error_response(
        error_code=error.error_code,
        message=error.message,
        details=error.details,
        status_code=500
    )


def handle_resource_not_found_error(error):
    """Handle resource not found errors."""
    logger.info(f"Resource not found: {error.message}", extra={"extra_data": error.details})
    return create_error_response(
        error_code=error.error_code,
        message=error.message,
        details=error.details,
        status_code=404
    )


def handle_generic_exception(error):
    """Handle unexpected exceptions."""
    logger.error(f"Unexpected error: {str(error)}", exc_info=True)
    return create_error_response(
        error_code="INTERNAL_SERVER_ERROR",
        message="An unexpected error occurred. Please try again later.",
        details={},
        status_code=500
    )


def handle_http_exception(error):
    """Handle Werkzeug HTTP exceptions."""
    logger.warning(f"HTTP exception: {error.code} - {error.description}")
    return create_error_response(
        error_code=f"HTTP_{error.code}",
        message=error.description,
        details={},
        status_code=error.code
    )


def register_error_handlers(app):
    """
    Register all error handlers with the Flask app.
    
    Args:
        app: Flask application instance
    """
    # Custom application exceptions
    app.register_error_handler(ValidationError, handle_validation_error)
    app.register_error_handler(WikiAPIError, handle_wiki_api_error)
    app.register_error_handler(FileOperationError, handle_file_operation_error)
    app.register_error_handler(DatabaseError, handle_database_error)
    app.register_error_handler(AuthenticationError, handle_authentication_error)
    app.register_error_handler(UploadError, handle_upload_error)
    app.register_error_handler(ConfigurationError, handle_configuration_error)
    app.register_error_handler(TaskError, handle_task_error)
    app.register_error_handler(ResourceNotFoundError, handle_resource_not_found_error)
    
    # HTTP exceptions
    app.register_error_handler(HTTPException, handle_http_exception)
    
    # Generic exceptions (catch-all)
    app.register_error_handler(Exception, handle_generic_exception)
    
    logger.info("Error handlers registered successfully")


# Helper function for routes to return success responses
def success_response(data=None, message=None, status_code=200):
    """
    Create a standardized success response.
    
    Args:
        data: Response data
        message: Optional success message
        status_code: HTTP status code (default 200)
    
    Returns:
        Flask JSON response tuple (response, status_code)
    """
    response = {
        "success": True,
        "data": data or {},
        "errors": []
    }
    
    if message:
        response["message"] = message
    
    return jsonify(response), status_code
