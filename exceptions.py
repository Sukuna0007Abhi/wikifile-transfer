#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Custom exception hierarchy for wikifile-transfer application.

Provides specific exception types for different error scenarios.
Instead of catching everything with bare except:, we can now
raise specific exceptions that make debugging way easier.

Note: All custom exceptions inherit from WikifileTransferError so we can
catch them all if needed, but still have granular error handling.
"""


class WikifileTransferError(Exception):
    """Base exception class for all application errors.
    
    All our custom exceptions inherit from this, which makes it easy to
    catch "any app error" vs "any Python error". Pretty handy!
    """
    
    def __init__(self, message, error_code=None, details=None):
        self.message = message
        self.error_code = error_code or "GENERAL_ERROR"
        self.details = details or {}
        super().__init__(self.message)
    
    def to_dict(self):
        """Convert exception to dictionary format for API responses."""
        return {
            "error_code": self.error_code,
            "message": self.message,
            "details": self.details
        }


class ValidationError(WikifileTransferError):
    """Raised when input validation fails."""
    
    def __init__(self, message, field=None, details=None):
        error_details = details or {}
        if field:
            error_details["field"] = field
        super().__init__(
            message=message,
            error_code="VALIDATION_ERROR",
            details=error_details
        )


class WikiAPIError(WikifileTransferError):
    """Raised when Wiki API calls fail."""
    
    def __init__(self, message, api_endpoint=None, status_code=None, details=None):
        error_details = details or {}
        if api_endpoint:
            error_details["api_endpoint"] = api_endpoint
        if status_code:
            error_details["status_code"] = status_code
        super().__init__(
            message=message,
            error_code="WIKI_API_ERROR",
            details=error_details
        )


class FileOperationError(WikifileTransferError):
    """Raised when file operations fail."""
    
    def __init__(self, message, operation=None, file_path=None, details=None):
        error_details = details or {}
        if operation:
            error_details["operation"] = operation
        if file_path:
            error_details["file_path"] = file_path
        super().__init__(
            message=message,
            error_code="FILE_OPERATION_ERROR",
            details=error_details
        )


class DatabaseError(WikifileTransferError):
    """Raised when database operations fail."""
    
    def __init__(self, message, operation=None, details=None):
        error_details = details or {}
        if operation:
            error_details["operation"] = operation
        super().__init__(
            message=message,
            error_code="DATABASE_ERROR",
            details=error_details
        )


class AuthenticationError(WikifileTransferError):
    """Raised when authentication fails."""
    
    def __init__(self, message, details=None):
        super().__init__(
            message=message,
            error_code="AUTHENTICATION_ERROR",
            details=details or {}
        )


class UploadError(WikifileTransferError):
    """Raised when file upload fails."""
    
    def __init__(self, message, upload_type=None, details=None):
        error_details = details or {}
        if upload_type:
            error_details["upload_type"] = upload_type
        super().__init__(
            message=message,
            error_code="UPLOAD_ERROR",
            details=error_details
        )


class ConfigurationError(WikifileTransferError):
    """Raised when configuration is invalid or missing."""
    
    def __init__(self, message, config_key=None, details=None):
        error_details = details or {}
        if config_key:
            error_details["config_key"] = config_key
        super().__init__(
            message=message,
            error_code="CONFIGURATION_ERROR",
            details=error_details
        )


class TaskError(WikifileTransferError):
    """Raised when async task execution fails."""
    
    def __init__(self, message, task_id=None, details=None):
        error_details = details or {}
        if task_id:
            error_details["task_id"] = task_id
        super().__init__(
            message=message,
            error_code="TASK_ERROR",
            details=error_details
        )


class ResourceNotFoundError(WikifileTransferError):
    """Raised when a requested resource is not found."""
    
    def __init__(self, message, resource_type=None, resource_id=None, details=None):
        error_details = details or {}
        if resource_type:
            error_details["resource_type"] = resource_type
        if resource_id:
            error_details["resource_id"] = resource_id
        super().__init__(
            message=message,
            error_code="RESOURCE_NOT_FOUND",
            details=error_details
        )
