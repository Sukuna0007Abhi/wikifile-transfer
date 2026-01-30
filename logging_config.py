#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Logging configuration for wikifile-transfer application.

Sets up proper logging with rotation (so we don't fill up disk space!),
JSON formatting for easy parsing, and separate files for errors.

Tested with Python 3.8+ but should work with 3.6+

TODO: Maybe add Syslog handler for production? Works fine without it though.
"""

import logging
import logging.handlers
import os
import json
from datetime import datetime


class JSONFormatter(logging.Formatter):
    """Custom JSON formatter for structured logging."""
    
    def format(self, record):
        log_data = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }
        
        # Add exception information if present
        if record.exc_info:
            log_data["exception"] = {
                "type": record.exc_info[0].__name__,
                "message": str(record.exc_info[1]),
                "traceback": self.formatException(record.exc_info)
            }
        
        # Add extra fields if present
        if hasattr(record, "extra_data"):
            log_data["extra"] = record.extra_data
        
        return json.dumps(log_data)


class ContextFilter(logging.Filter):
    """Add contextual information to log records."""
    
    def filter(self, record):
        # You can add request ID, user info, etc. here
        if not hasattr(record, "extra_data"):
            record.extra_data = {}
        return True


def setup_logging(app_name="wikifile-transfer", log_dir="logs", log_level=logging.INFO):
    """
    Setup structured logging with file rotation.
    
    Call this once at app startup. Creates 3 log files:
    - General log (everything INFO and above)
    - Error log (only errors, easier to monitor)
    - JSON log (for parsing with log analysis tools)
    
    Args:
        app_name: Application name for log files
        log_dir: Directory to store log files (created if doesn't exist)
        log_level: Minimum log level to capture (default: INFO)
    
    Returns:
        Configured logger instance
    """
    # Create logs directory if it doesn't exist
    if not os.path.exists(log_dir):
        os.makedirs(log_dir)
    
    # Create logger
    logger = logging.getLogger(app_name)
    logger.setLevel(log_level)
    
    # Remove existing handlers to avoid duplicates
    logger.handlers.clear()
    
    # Add context filter
    context_filter = ContextFilter()
    logger.addFilter(context_filter)
    
    # === File Handlers with Rotation ===
    
    # 1. General application log (INFO and above)
    # This gets pretty much everything - requests, processing steps, etc.
    # Rotates at 10MB which seems reasonable. Adjust if needed!
    general_handler = logging.handlers.RotatingFileHandler(
        filename=os.path.join(log_dir, f"{app_name}.log"),
        maxBytes=10 * 1024 * 1024,  # 10 MB
        backupCount=5,
        encoding='utf-8'
    )
    general_handler.setLevel(logging.INFO)
    general_formatter = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(module)s:%(funcName)s:%(lineno)d - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    general_handler.setFormatter(general_formatter)
    logger.addHandler(general_handler)
    
    # 2. Error log (ERROR and CRITICAL only)
    error_handler = logging.handlers.RotatingFileHandler(
        filename=os.path.join(log_dir, f"{app_name}-error.log"),
        maxBytes=10 * 1024 * 1024,  # 10 MB
        backupCount=10,
        encoding='utf-8'
    )
    error_handler.setLevel(logging.ERROR)
    error_handler.setFormatter(general_formatter)
    logger.addHandler(error_handler)
    
    # 3. JSON structured log for easy parsing
    # Super useful if you want to analyze logs programmatically
    # or send them to a log aggregation service like ELK stack
    json_handler = logging.handlers.RotatingFileHandler(
        filename=os.path.join(log_dir, f"{app_name}-structured.json"),
        maxBytes=10 * 1024 * 1024,  # 10 MB
        backupCount=5,
        encoding='utf-8'
    )
    json_handler.setLevel(logging.INFO)
    json_handler.setFormatter(JSONFormatter())
    logger.addHandler(json_handler)
    
    # 4. Console handler for development
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_formatter = logging.Formatter(
        '%(asctime)s - %(levelname)s - %(module)s - %(message)s',
        datefmt='%H:%M:%S'
    )
    console_handler.setFormatter(console_formatter)
    logger.addHandler(console_handler)
    
    logger.info(f"Logging configured for {app_name}")
    return logger


def get_logger(name=None):
    """
    Get a logger instance.
    
    Args:
        name: Logger name (module name typically)
    
    Returns:
        Logger instance
    """
    if name:
        return logging.getLogger(f"wikifile-transfer.{name}")
    return logging.getLogger("wikifile-transfer")


def log_exception(logger, exception, extra_context=None):
    """
    Log an exception with additional context.
    
    Args:
        logger: Logger instance
        exception: Exception to log
        extra_context: Additional contextual information (dict)
    """
    extra_data = {
        "exception_type": type(exception).__name__,
        "exception_message": str(exception),
    }
    
    if extra_context:
        extra_data.update(extra_context)
    
    logger.error(
        f"Exception occurred: {type(exception).__name__}: {str(exception)}",
        exc_info=True,
        extra={"extra_data": extra_data}
    )


def log_api_call(logger, endpoint, method, status_code=None, duration=None, error=None):
    """
    Log API call information.
    
    Args:
        logger: Logger instance
        endpoint: API endpoint called
        method: HTTP method
        status_code: Response status code
        duration: Request duration in seconds
        error: Error message if failed
    """
    extra_data = {
        "endpoint": endpoint,
        "method": method,
        "status_code": status_code,
        "duration_seconds": duration,
    }
    
    if error:
        extra_data["error"] = error
        logger.error(
            f"API call failed: {method} {endpoint} - {error}",
            extra={"extra_data": extra_data}
        )
    else:
        logger.info(
            f"API call: {method} {endpoint} - Status: {status_code}",
            extra={"extra_data": extra_data}
        )


def log_file_operation(logger, operation, file_path, success=True, error=None):
    """
    Log file operation.
    
    Args:
        logger: Logger instance
        operation: Operation type (download, upload, delete, etc.)
        file_path: File path
        success: Whether operation succeeded
        error: Error message if failed
    """
    extra_data = {
        "operation": operation,
        "file_path": file_path,
        "success": success,
    }
    
    if not success and error:
        extra_data["error"] = error
        logger.error(
            f"File operation failed: {operation} - {file_path} - {error}",
            extra={"extra_data": extra_data}
        )
    else:
        logger.info(
            f"File operation: {operation} - {file_path}",
            extra={"extra_data": extra_data}
        )


def log_task_event(logger, task_id, task_name, status, error=None, progress=None):
    """
    Log async task event.
    
    Args:
        logger: Logger instance
        task_id: Task ID
        task_name: Task name
        status: Task status
        error: Error message if failed
        progress: Progress information
    """
    extra_data = {
        "task_id": task_id,
        "task_name": task_name,
        "status": status,
    }
    
    if progress:
        extra_data["progress"] = progress
    
    if error:
        extra_data["error"] = error
        logger.error(
            f"Task failed: {task_name} [{task_id}] - {error}",
            extra={"extra_data": extra_data}
        )
    else:
        logger.info(
            f"Task event: {task_name} [{task_id}] - {status}",
            extra={"extra_data": extra_data}
        )
