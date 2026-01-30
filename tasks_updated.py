#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Updated tasks.py with improved error handling and logging for Celery tasks.
This shows the improvements - integrate with existing tasks.py.
"""

from celeryWorker import app
import requests
import requests_oauthlib
import os
from logging_config import get_logger, log_exception, log_task_event
from exceptions import (
    WikiAPIError,
    FileOperationError,
    AuthenticationError,
    UploadError
)

logger = get_logger(__name__)


@app.task(bind=True, max_retries=3, default_retry_delay=60)
def upload_image_task(self, file_path, tr_filename, src_fileext, tr_endpoint, OAuthObj):
    """
    Asynchronous task to upload an image to Wiki.
    
    Args:
        self: Celery task instance
        file_path: Local file path
        tr_filename: Target filename (without extension)
        src_fileext: File extension
        tr_endpoint: Target Wiki API endpoint
        OAuthObj: OAuth credentials dictionary
    
    Returns:
        Dict with wikipage_url and file_link on success
        
    Raises:
        UploadError: If upload fails after retries
    """
    task_id = self.request.id
    full_filename = f"{tr_filename}.{src_fileext}"
    
    logger.info(f"Starting async upload task {task_id} for {full_filename}")
    log_task_event(
        logger,
        task_id=task_id,
        task_name="upload_image_task",
        status="started",
        progress={"filename": full_filename, "endpoint": tr_endpoint}
    )
    
    try:
        # Validate OAuth credentials
        required_keys = ["consumer_key", "consumer_secret", "key", "secret"]
        missing_keys = [key for key in required_keys if key not in OAuthObj]
        
        if missing_keys:
            error_msg = f"Missing OAuth credentials: {', '.join(missing_keys)}"
            logger.error(f"Task {task_id}: {error_msg}")
            log_task_event(
                logger,
                task_id=task_id,
                task_name="upload_image_task",
                status="failed",
                error=error_msg
            )
            return {
                "success": False,
                "data": {},
                "errors": [error_msg]
            }
        
        # Create OAuth session
        try:
            ses = requests_oauthlib.OAuth1(
                client_key=OAuthObj["consumer_key"],
                client_secret=OAuthObj["consumer_secret"],
                resource_owner_key=OAuthObj["key"],
                resource_owner_secret=OAuthObj["secret"]
            )
            logger.info(f"Task {task_id}: OAuth session created")
        except Exception as e:
            error_msg = f"Failed to create OAuth session: {str(e)}"
            logger.error(f"Task {task_id}: {error_msg}")
            log_exception(logger, e, extra_context={
                "task_id": task_id,
                "step": "create_oauth_session"
            })
            log_task_event(
                logger,
                task_id=task_id,
                task_name="upload_image_task",
                status="failed",
                error=error_msg
            )
            return {
                "success": False,
                "data": {},
                "errors": [error_msg]
            }
        
        # Update progress
        self.update_state(state='PROGRESS', meta={'current': 0, 'total': 100, 'status': 'Initializing'})
        
        # === Step 1: Get CSRF Token ===
        try:
            logger.info(f"Task {task_id}: Fetching CSRF token")
            csrf_param = {
                "action": "query",
                "meta": "tokens",
                "format": "json"
            }
            
            response = requests.get(url=tr_endpoint, params=csrf_param, auth=ses, timeout=30)
            response.raise_for_status()
            
            csrf_token = response.json()["query"]["tokens"]["csrftoken"]
            
            if csrf_token == '+\\':
                raise AuthenticationError("Invalid CSRF token - authentication failed")
            
            logger.info(f"Task {task_id}: CSRF token obtained")
            self.update_state(state='PROGRESS', meta={'current': 25, 'total': 100, 'status': 'Token obtained'})
            
        except requests.exceptions.Timeout:
            error_msg = "Timeout while fetching CSRF token"
            logger.error(f"Task {task_id}: {error_msg}")
            
            # Retry on timeout
            if self.request.retries < self.max_retries:
                logger.info(f"Task {task_id}: Retrying ({self.request.retries + 1}/{self.max_retries})")
                raise self.retry(exc=Exception(error_msg))
            
            log_task_event(logger, task_id=task_id, task_name="upload_image_task", status="failed", error=error_msg)
            return {"success": False, "data": {}, "errors": [error_msg]}
            
        except requests.exceptions.RequestException as e:
            error_msg = f"Failed to fetch CSRF token: {str(e)}"
            logger.error(f"Task {task_id}: {error_msg}")
            log_exception(logger, e, extra_context={
                "task_id": task_id,
                "step": "fetch_csrf_token"
            })
            
            # Retry on network errors
            if self.request.retries < self.max_retries:
                logger.info(f"Task {task_id}: Retrying ({self.request.retries + 1}/{self.max_retries})")
                raise self.retry(exc=e)
            
            log_task_event(logger, task_id=task_id, task_name="upload_image_task", status="failed", error=error_msg)
            return {"success": False, "data": {}, "errors": [error_msg]}
            
        except KeyError as e:
            error_msg = f"Unexpected API response format: missing {str(e)}"
            logger.error(f"Task {task_id}: {error_msg}")
            log_task_event(logger, task_id=task_id, task_name="upload_image_task", status="failed", error=error_msg)
            return {"success": False, "data": {}, "errors": [error_msg]}
        
        # === Step 2: Upload File ===
        try:
            # Check if file exists
            if not os.path.exists(file_path):
                error_msg = f"File not found: {file_path}"
                logger.error(f"Task {task_id}: {error_msg}")
                log_task_event(logger, task_id=task_id, task_name="upload_image_task", status="failed", error=error_msg)
                return {"success": False, "data": {}, "errors": [error_msg]}
            
            # Get file size for logging
            file_size = os.path.getsize(file_path)
            logger.info(f"Task {task_id}: Uploading file {file_path} ({file_size} bytes)")
            
            upload_param = {
                "action": "upload",
                "filename": full_filename,
                "format": "json",
                "token": csrf_token,
                "ignorewarnings": 1
            }
            
            # Read and upload the file
            with open(file_path, 'rb') as f:
                files = {'file': f}
                
                self.update_state(state='PROGRESS', meta={'current': 50, 'total': 100, 'status': 'Uploading file'})
                
                response = requests.post(
                    url=tr_endpoint,
                    files=files,
                    data=upload_param,
                    auth=ses,
                    timeout=180  # 3 minutes for large files
                )
                response.raise_for_status()
            
            result = response.json()
            
            self.update_state(state='PROGRESS', meta={'current': 75, 'total': 100, 'status': 'Processing upload'})
            
        except IOError as e:
            error_msg = f"Failed to read file: {str(e)}"
            logger.error(f"Task {task_id}: {error_msg}")
            log_exception(logger, e, extra_context={
                "task_id": task_id,
                "step": "read_file",
                "file_path": file_path
            })
            log_task_event(logger, task_id=task_id, task_name="upload_image_task", status="failed", error=error_msg)
            return {"success": False, "data": {}, "errors": [error_msg]}
            
        except requests.exceptions.Timeout:
            error_msg = "Timeout while uploading file"
            logger.error(f"Task {task_id}: {error_msg}")
            
            # Retry on timeout
            if self.request.retries < self.max_retries:
                logger.info(f"Task {task_id}: Retrying ({self.request.retries + 1}/{self.max_retries})")
                raise self.retry(exc=Exception(error_msg))
            
            log_task_event(logger, task_id=task_id, task_name="upload_image_task", status="failed", error=error_msg)
            return {"success": False, "data": {}, "errors": [error_msg]}
            
        except requests.exceptions.RequestException as e:
            error_msg = f"Failed to upload file: {str(e)}"
            logger.error(f"Task {task_id}: {error_msg}")
            log_exception(logger, e, extra_context={
                "task_id": task_id,
                "step": "upload_file"
            })
            
            # Retry on network errors
            if self.request.retries < self.max_retries:
                logger.info(f"Task {task_id}: Retrying ({self.request.retries + 1}/{self.max_retries})")
                raise self.retry(exc=e)
            
            log_task_event(logger, task_id=task_id, task_name="upload_image_task", status="failed", error=error_msg)
            return {"success": False, "data": {}, "errors": [error_msg]}
        
        # === Step 3: Validate Upload Result ===
        try:
            upload_result = result.get("upload", {})
            
            if upload_result.get("result") != "Success":
                error_info = upload_result.get("error", {})
                error_msg = error_info.get("info", "Unknown error")
                error_code = error_info.get("code", "unknown")
                
                logger.error(f"Task {task_id}: Upload failed - {error_code}: {error_msg}")
                log_task_event(
                    logger,
                    task_id=task_id,
                    task_name="upload_image_task",
                    status="failed",
                    error=f"{error_code}: {error_msg}"
                )
                
                return {
                    "success": False,
                    "data": {},
                    "errors": [f"Upload failed: {error_msg}"]
                }
            
            # Check for imageinfo
            if "imageinfo" not in upload_result:
                error_msg = "Upload succeeded but no image info returned"
                logger.error(f"Task {task_id}: {error_msg}")
                log_task_event(logger, task_id=task_id, task_name="upload_image_task", status="failed", error=error_msg)
                return {"success": False, "data": {}, "errors": [error_msg]}
            
            # Extract URLs
            wikifile_url = upload_result["imageinfo"]["descriptionurl"]
            file_link = upload_result["imageinfo"]["url"]
            
            logger.info(f"Task {task_id}: Upload successful - {full_filename}")
            logger.info(f"Task {task_id}: Wiki page: {wikifile_url}")
            logger.info(f"Task {task_id}: File link: {file_link}")
            
            self.update_state(state='PROGRESS', meta={'current': 100, 'total': 100, 'status': 'Complete'})
            
            log_task_event(
                logger,
                task_id=task_id,
                task_name="upload_image_task",
                status="completed",
                progress={
                    "filename": full_filename,
                    "wikipage_url": wikifile_url
                }
            )
            
            return {
                "success": True,
                "wikipage_url": wikifile_url,
                "file_link": file_link
            }
            
        except KeyError as e:
            error_msg = f"Unexpected API response format: missing {str(e)}"
            logger.error(f"Task {task_id}: {error_msg}")
            log_exception(logger, e, extra_context={
                "task_id": task_id,
                "step": "parse_result",
                "response": result
            })
            log_task_event(logger, task_id=task_id, task_name="upload_image_task", status="failed", error=error_msg)
            return {"success": False, "data": {}, "errors": [error_msg]}
    
    except Exception as e:
        # Catch-all for unexpected errors
        error_msg = f"Unexpected error in upload task: {str(e)}"
        logger.error(f"Task {task_id}: {error_msg}")
        log_exception(logger, e, extra_context={
            "task_id": task_id,
            "filename": full_filename
        })
        log_task_event(logger, task_id=task_id, task_name="upload_image_task", status="failed", error=error_msg)
        
        return {
            "success": False,
            "data": {},
            "errors": [error_msg]
        }
