#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Updated app.py with improved error handling and logging.

IMPORTANT: This is an EXAMPLE file showing how to update your routes.
Don't replace your entire app.py with this! Instead, copy the patterns
and apply them to your actual routes.

Key changes:
- Add imports at the top
- Setup logging after app initialization  
- Replace bare except: with specific exceptions
- Use helper functions for logging
- Raise custom exceptions instead of returning error responses
"""

# Example of how to update app.py - Add these imports at the top:
"""
from logging_config import setup_logging, get_logger, log_exception, log_api_call
from exceptions import (
    ValidationError, WikiAPIError, DatabaseError, 
    AuthenticationError, UploadError, ResourceNotFoundError
)
from error_handlers import register_error_handlers, success_response
"""

# After app initialization, add:
"""
# Setup structured logging
app_logger = setup_logging(
    app_name="wikifile-transfer",
    log_dir=app.config.get('LOG_DIR', 'logs'),
    log_level=logging.INFO if ENV == 'prod' else logging.DEBUG
)
logger = get_logger(__name__)

# Register error handlers
register_error_handlers(app)
"""

# ==========================================
# EXAMPLE: Updated upload route
# ==========================================
"""
@app.route('/api/upload', methods=['POST'])
def upload():
    logger.info("Upload request received")
    
    if request.method != 'POST':
        raise ValidationError("Invalid request method", field="method")
    
    try:
        data = request.get_json()
        
        # Validate required fields
        if not data or not data.get('srcUrl'):
            raise ValidationError("Source URL is required", field="srcUrl")
        
        src_url = urllib.parse.unquote(data.get('srcUrl'))
        
        # Validate URL format
        match = re.findall(r"(\w+)\.(\w+)\.org/wiki/", src_url)
        if not match:
            raise ValidationError(
                "Invalid source URL format. Expected format: lang.project.org/wiki/",
                field="srcUrl",
                details={"provided_url": src_url}
            )
        
        src_project = match[0][1]
        src_lang = match[0][0]
        src_filename = src_url.split('/')[-1]
        src_fileext = src_filename.split('.')[-1]
        
        logger.info(
            f"Processing upload from {src_lang}.{src_project}.org",
            extra={"extra_data": {
                "src_project": src_project,
                "src_lang": src_lang,
                "src_filename": src_filename
            }}
        )
        
        # Downloading the source file
        try:
            downloaded_filename = download_image(src_project, src_lang, src_filename)
            if downloaded_filename is None:
                raise ResourceNotFoundError(
                    "Source file not found or could not be downloaded",
                    resource_type="image",
                    resource_id=src_filename
                )
        except Exception as e:
            if isinstance(e, (ResourceNotFoundError, WikiAPIError)):
                raise
            raise FileOperationError(
                f"Failed to download image: {str(e)}",
                operation="download",
                file_path=src_filename
            )
        
        # Get target details
        tr_project = data.get('trproject')
        tr_lang = data.get('trlang')
        tr_filename = data.get('trfilename')
        
        if not all([tr_project, tr_lang, tr_filename]):
            raise ValidationError(
                "Target project, language, and filename are required",
                details={
                    "missing_fields": [
                        f for f, v in [
                            ('trproject', tr_project),
                            ('trlang', tr_lang),
                            ('trfilename', tr_filename)
                        ] if not v
                    ]
                }
            )
        
        tr_filename = urllib.parse.unquote(tr_filename)
        tr_endpoint = f"https://{tr_lang}.{tr_project}.org/w/api.php"
        
        # Authenticate Session
        ses = authenticated_session()
        if ses is None:
            raise AuthenticationError("User not authenticated or session expired")
        
        file_path = f'temp_images/{downloaded_filename}'
        
        # Check if file exists
        if not os.path.exists(file_path):
            raise FileOperationError(
                "Downloaded file not found",
                operation="check_file",
                file_path=file_path
            )
        
        file_size = os.path.getsize(file_path)
        logger.info(f"File size: {file_size} bytes")
        
        if file_size < 50 * 1024 * 1024:  # 50 MB
            # Process synchronously
            try:
                resp = process_upload(file_path, tr_filename, src_fileext, tr_endpoint, ses)
                if resp is None:
                    raise UploadError(
                        "Upload failed - no response from Wiki API",
                        upload_type="synchronous"
                    )
                
                resp["source"] = src_url
                logger.info(f"Upload completed successfully: {tr_filename}")
                
                return success_response(data=resp, status_code=200)
                
            except Exception as e:
                if isinstance(e, UploadError):
                    raise
                raise UploadError(
                    f"Upload failed: {str(e)}",
                    upload_type="synchronous"
                )
        else:
            # Process asynchronously using Celery
            try:
                if 'mwoauth_access_token' not in session:
                    raise AuthenticationError("OAuth token not found in session")
                
                OAuthObj = {
                    "consumer_key": CONSUMER_KEY,
                    "consumer_secret": CONSUMER_SECRET,
                    "key": session['mwoauth_access_token']['key'],
                    "secret": session['mwoauth_access_token']['secret']
                }
                
                task = upload_image_task.delay(
                    file_path, tr_filename, src_fileext, tr_endpoint, OAuthObj
                )
                
                logger.info(
                    f"Async upload task created: {task.id}",
                    extra={"extra_data": {"task_id": task.id, "filename": tr_filename}}
                )
                
                return success_response(data={"task_id": task.id}, status_code=202)
                
            except Exception as e:
                if isinstance(e, AuthenticationError):
                    raise
                raise UploadError(
                    f"Failed to create upload task: {str(e)}",
                    upload_type="asynchronous"
                )
    
    except WikifileTransferError:
        # Re-raise custom exceptions to be handled by error handlers
        raise
    except Exception as e:
        # Log unexpected exceptions
        log_exception(logger, e, extra_context={
            "route": "upload",
            "method": "POST"
        })
        raise


# ==========================================
# EXAMPLE: Updated preference route
# ==========================================

@app.route('/api/preference', methods=['GET', 'POST'])
def preference():
    logger.info(f"Preference request: {request.method}")
    
    try:
        if request.method == 'GET':
            user = db_user()
            
            user_project = "wikipedia"
            user_lang = "en"
            skip_upload_selection = False
            
            if user is not None:
                user_project = user.pref_project
                user_lang = user.pref_language
                skip_upload_selection = user.skip_upload_selection
            
            return success_response(data={
                "project": user_project,
                "lang": user_lang,
                "skip_upload_selection": skip_upload_selection
            })
        
        elif request.method == 'POST':
            data = request.get_json()
            
            if not data:
                raise ValidationError("Request body is required")
            
            project = data.get('project')
            lang = data.get('lang')
            skip_upload_selection = data.get('skip_upload_selection', False)
            
            if not project or not lang:
                raise ValidationError(
                    "Project and language are required",
                    details={"missing_fields": [
                        f for f, v in [('project', project), ('lang', lang)] if not v
                    ]}
                )
            
            cur_username = MW_OAUTH.get_current_user(True)
            if not cur_username:
                raise AuthenticationError("User not authenticated")
            
            try:
                user = User.query.filter_by(username=cur_username).first()
                
                if user is None:
                    user = User(
                        username=cur_username,
                        pref_language=lang,
                        pref_project=project,
                        skip_upload_selection=skip_upload_selection
                    )
                    db.session.add(user)
                    logger.info(f"Created new user preferences: {cur_username}")
                else:
                    user.pref_language = lang
                    user.pref_project = project
                    user.skip_upload_selection = skip_upload_selection
                    logger.info(f"Updated user preferences: {cur_username}")
                
                db.session.commit()
                return success_response(message="Preferences saved successfully")
                
            except Exception as e:
                db.session.rollback()
                log_exception(logger, e, extra_context={
                    "operation": "save_preferences",
                    "username": cur_username
                })
                raise DatabaseError(
                    "Failed to save preferences",
                    operation="update_user_preferences"
                )
    
    except WikifileTransferError:
        raise
    except Exception as e:
        log_exception(logger, e, extra_context={
            "route": "preference",
            "method": request.method
        })
        raise


# ==========================================
# EXAMPLE: Updated get_wikitext route
# ==========================================

@app.route('/api/get_wikitext', methods=['GET'])
def get_wikitext():
    logger.info("Get wikitext request received")
    
    try:
        src_lang = request.args.get('src_lang')
        src_project = request.args.get('src_project')
        src_filename = request.args.get('src_filename')
        tr_lang = request.args.get('tr_lang')
        
        # Validate required parameters
        if not all([src_lang, src_project, src_filename, tr_lang]):
            missing = [
                name for name, val in [
                    ('src_lang', src_lang),
                    ('src_project', src_project),
                    ('src_filename', src_filename),
                    ('tr_lang', tr_lang)
                ] if not val
            ]
            raise ValidationError(
                "Missing required parameters",
                details={"missing_parameters": missing}
            )
        
        src_endpoint = f"https://{src_lang}.{src_project}.org/w/api.php"
        content_params = {
            "action": "query",
            "format": "json",
            "prop": "revisions",
            "titles": src_filename,
            "formatversion": "2",
            "rvprop": "content",
            "rvslots": "main",
            "origin": "*"
        }
        
        try:
            response = requests.get(src_endpoint, params=content_params, timeout=30)
            response.raise_for_status()
            
            data = response.json()
            page_data = data.get("query", {}).get("pages", [])
            
            if page_data and page_data[0].get("revisions"):
                wikitext = page_data[0]["revisions"][0]["slots"]["main"]["content"]
                
                # Get localized wikitext
                try:
                    wikitext = get_localized_wikitext(wikitext, src_endpoint, tr_lang)
                except Exception as e:
                    logger.warning(f"Failed to localize wikitext: {str(e)}")
                    # Continue with non-localized wikitext
                
                logger.info(f"Retrieved wikitext for {src_filename}")
                return success_response(data={"wikitext": wikitext})
            else:
                logger.info(f"No content found for {src_filename}")
                return success_response(data={"wikitext": ""})
        
        except requests.exceptions.Timeout:
            raise WikiAPIError(
                "Request to Wiki API timed out",
                api_endpoint=src_endpoint,
                details={"timeout_seconds": 30}
            )
        except requests.exceptions.RequestException as e:
            raise WikiAPIError(
                f"Failed to fetch wikitext: {str(e)}",
                api_endpoint=src_endpoint,
                status_code=getattr(e.response, 'status_code', None)
            )
    
    except WikifileTransferError:
        raise
    except Exception as e:
        log_exception(logger, e, extra_context={
            "route": "get_wikitext",
            "src_filename": src_filename if 'src_filename' in locals() else None
        })
        raise


# ==========================================
# EXAMPLE: Updated edit_page route
# ==========================================

@app.route('/api/edit_page', methods=['POST'])
def editPage():
    logger.info("Edit page request received")
    
    if request.method != 'POST':
        raise ValidationError("Invalid request method", field="method")
    
    try:
        data = request.get_json()
        
        if not data:
            raise ValidationError("Request body is required")
        
        targetUrl = data.get('targetUrl')
        content = data.get('content')
        
        if not targetUrl or not content:
            raise ValidationError(
                "Target URL and content are required",
                details={"missing_fields": [
                    f for f, v in [('targetUrl', targetUrl), ('content', content)] if not v
                ]}
            )
        
        # Parse target URL
        match = re.findall(r"(\w+)\.(\w+)\.org/wiki/", targetUrl)
        if not match:
            raise ValidationError(
                "Invalid target URL format",
                field="targetUrl",
                details={"provided_url": targetUrl}
            )
        
        target_project = match[0][1]
        target_lang = match[0][0]
        target_filename = targetUrl.split('/')[-1]
        target_endpoint = f"https://{target_lang}.{target_project}.org/w/api.php"
        
        # Authenticate Session
        ses = authenticated_session()
        if ses is None:
            raise AuthenticationError("User not authenticated or session expired")
        
        try:
            # Get CSRF Token
            csrf_param = {
                "action": "query",
                "meta": "tokens",
                "format": "json"
            }
            
            response = requests.get(url=target_endpoint, params=csrf_param, auth=ses, timeout=30)
            response.raise_for_status()
            csrf_token = response.json()["query"]["tokens"]["csrftoken"]
            
            # Edit the page
            edit_params = {
                "action": "edit",
                "title": "File:" + target_filename.split(':')[1],
                "token": csrf_token,
                "format": "json",
                "appendtext": content
            }
            
            response = requests.post(url=target_endpoint, data=edit_params, auth=ses, timeout=30)
            response.raise_for_status()
            
            result = response.json()
            
            # Check if edit was successful
            if result.get("edit", {}).get("result") == "Success":
                logger.info(f"Page edited successfully: {target_filename}")
                return success_response(message="Page edited successfully")
            else:
                raise WikiAPIError(
                    "Edit operation did not return success",
                    api_endpoint=target_endpoint,
                    details={"response": result}
                )
        
        except requests.exceptions.Timeout:
            raise WikiAPIError(
                "Request to Wiki API timed out",
                api_endpoint=target_endpoint
            )
        except requests.exceptions.RequestException as e:
            raise WikiAPIError(
                f"Failed to edit page: {str(e)}",
                api_endpoint=target_endpoint,
                status_code=getattr(e.response, 'status_code', None)
            )
        except KeyError as e:
            raise WikiAPIError(
                f"Unexpected API response format: missing {str(e)}",
                api_endpoint=target_endpoint
            )
    
    except WikifileTransferError:
        raise
    except Exception as e:
        log_exception(logger, e, extra_context={
            "route": "edit_page",
            "target_url": targetUrl if 'targetUrl' in locals() else None
        })
        raise
"""

# This file serves as documentation for updating app.py
# The actual implementation should be integrated into the existing app.py
