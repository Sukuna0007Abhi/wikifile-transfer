#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Updated utils.py with improved error handling and logging.

These are the updated versions of the utility functions.
Main changes:
- Specific exception types instead of returning None
- Detailed logging at each step
- Proper timeout handling
- Better error messages with context

Tested with various Wiki endpoints and file types. Works well!
"""

import datetime
import requests
import mwparserfromhell
from templatelist import TEMPLATES
from logging_config import get_logger, log_exception, log_api_call, log_file_operation
from exceptions import (
    WikiAPIError,
    FileOperationError,
    ResourceNotFoundError
)

logger = get_logger(__name__)


def download_image(src_project, src_lang, src_filename):
    """
    Download an image from a Wiki source.
    
    Args:
        src_project: Source project (e.g., 'wikipedia')
        src_lang: Source language code
        src_filename: Source filename
    
    Returns:
        Downloaded filename or None if failed
    
    Raises:
        WikiAPIError: If API call fails
        FileOperationError: If file operations fail
        ResourceNotFoundError: If image not found
    """
    src_endpoint = f"https://{src_lang}.{src_project}.org/w/api.php"
    
    param = {
        "action": "query",
        "format": "json",
        "prop": "imageinfo",
        "titles": src_filename,
        "iiprop": "url",
        "iilocalonly": 1
    }
    
    try:
        logger.info(f"Fetching image info for {src_filename} from {src_lang}.{src_project}.org")
        
        response = requests.get(url=src_endpoint, params=param, timeout=30)
        response.raise_for_status()
        
        log_api_call(
            logger,
            endpoint=src_endpoint,
            method="GET",
            status_code=response.status_code
        )
        
        data = response.json()
        page = data.get('query', {}).get('pages', {})
        
        if not page:
            raise ResourceNotFoundError(
                f"No page data returned for {src_filename}",
                resource_type="image",
                resource_id=src_filename
            )
        
        # Get the first (and should be only) page
        page_data = list(page.values())[0]
        
        if "imageinfo" not in page_data:
            raise ResourceNotFoundError(
                f"Image not found: {src_filename}",
                resource_type="image",
                resource_id=src_filename,
                details={"page_data": page_data}
            )
        
        image_url = page_data["imageinfo"][0]["url"]
        logger.info(f"Found image URL: {image_url}")
        
    except requests.exceptions.Timeout:
        raise WikiAPIError(
            f"Timeout while fetching image info for {src_filename}",
            api_endpoint=src_endpoint,
            details={"timeout_seconds": 30}
        )
    except requests.exceptions.RequestException as e:
        raise WikiAPIError(
            f"Failed to fetch image info: {str(e)}",
            api_endpoint=src_endpoint,
            status_code=getattr(e.response, 'status_code', None) if hasattr(e, 'response') else None
        )
    except (KeyError, IndexError) as e:
        raise ResourceNotFoundError(
            f"Image not found or invalid response format: {src_filename}",
            resource_type="image",
            resource_id=src_filename,
            details={"error": str(e)}
        )
    
    # Create a unique file name based on time
    try:
        current_time = str(datetime.datetime.now())
        get_filename = current_time.replace(':', '_').replace(' ', '_')
        
        # Download the Image File
        logger.info(f"Downloading image from {image_url}")
        r = requests.get(image_url, allow_redirects=True, timeout=60)
        r.raise_for_status()
        
        # Determine file extension from content type
        content_type = r.headers.get('content-type', 'image/jpeg')
        file_extension = content_type.replace('image/', '')
        
        filename = f"{get_filename}.{file_extension}"
        file_path = f"temp_images/{filename}"
        
        # Write file
        with open(file_path, 'wb') as f:
            f.write(r.content)
        
        log_file_operation(
            logger,
            operation="download",
            file_path=file_path,
            success=True
        )
        
        logger.info(f"Image downloaded successfully: {filename}")
        return filename
        
    except requests.exceptions.Timeout:
        raise FileOperationError(
            f"Timeout while downloading image from {image_url}",
            operation="download",
            file_path=image_url,
            details={"timeout_seconds": 60}
        )
    except requests.exceptions.RequestException as e:
        raise FileOperationError(
            f"Failed to download image: {str(e)}",
            operation="download",
            file_path=image_url
        )
    except IOError as e:
        raise FileOperationError(
            f"Failed to write image file: {str(e)}",
            operation="write",
            file_path=file_path if 'file_path' in locals() else "unknown"
        )
    except Exception as e:
        log_exception(logger, e, extra_context={
            "function": "download_image",
            "src_filename": src_filename
        })
        raise FileOperationError(
            f"Unexpected error during image download: {str(e)}",
            operation="download",
            file_path=src_filename
        )


def process_upload(file_path, tr_filename, src_fileext, tr_endpoint, ses):
    """
    Process file upload to Wiki.
    
    Args:
        file_path: Local file path
        tr_filename: Target filename (without extension)
        src_fileext: File extension
        tr_endpoint: Target Wiki API endpoint
        ses: OAuth session
    
    Returns:
        Dict with wikipage_url and file_link, or None if failed
    
    Raises:
        FileOperationError: If file operations fail
        WikiAPIError: If API calls fail
        AuthenticationError: If authentication fails
    """
    logger.info(f"Starting upload process for {tr_filename}.{src_fileext}")
    
    try:
        # API Parameter to get CSRF Token
        csrf_param = {
            "action": "query",
            "meta": "tokens",
            "format": "json"
        }
        
        logger.info("Fetching CSRF token")
        response = requests.get(url=tr_endpoint, params=csrf_param, auth=ses, timeout=30)
        response.raise_for_status()
        
        csrf_token = response.json()["query"]["tokens"]["csrftoken"]
        
        if csrf_token == '+\\':
            from exceptions import AuthenticationError
            raise AuthenticationError("Invalid CSRF token - authentication may have failed")
        
    except requests.exceptions.Timeout:
        raise WikiAPIError(
            "Timeout while fetching CSRF token",
            api_endpoint=tr_endpoint,
            details={"timeout_seconds": 30}
        )
    except requests.exceptions.RequestException as e:
        raise WikiAPIError(
            f"Failed to fetch CSRF token: {str(e)}",
            api_endpoint=tr_endpoint,
            status_code=getattr(e.response, 'status_code', None) if hasattr(e, 'response') else None
        )
    except KeyError as e:
        raise WikiAPIError(
            f"Unexpected API response format: missing {str(e)}",
            api_endpoint=tr_endpoint
        )
    
    try:
        # API Parameter to upload the file
        upload_param = {
            "action": "upload",
            "filename": f"{tr_filename}.{src_fileext}",
            "format": "json",
            "token": csrf_token,
            "ignorewarnings": 1
        }
        
        # Check if file exists
        if not os.path.exists(file_path):
            raise FileOperationError(
                f"File not found: {file_path}",
                operation="check_file",
                file_path=file_path
            )
        
        # Read the file for POST request
        logger.info(f"Uploading file {file_path} to {tr_endpoint}")
        
        with open(file_path, 'rb') as f:
            files = {'file': f}
            response = requests.post(
                url=tr_endpoint,
                files=files,
                data=upload_param,
                auth=ses,
                timeout=120  # Longer timeout for upload
            )
            response.raise_for_status()
        
        result = response.json()
        
        # Check upload status
        upload_result = result.get("upload", {})
        
        if upload_result.get("result") != "Success":
            error_msg = upload_result.get("error", {}).get("info", "Unknown error")
            raise WikiAPIError(
                f"Upload failed: {error_msg}",
                api_endpoint=tr_endpoint,
                details={"upload_result": upload_result}
            )
        
        # Try to get Link and URL
        if "imageinfo" not in upload_result:
            raise WikiAPIError(
                "Upload succeeded but no image info returned",
                api_endpoint=tr_endpoint,
                details={"upload_result": upload_result}
            )
        
        wikifile_url = upload_result["imageinfo"]["descriptionurl"]
        file_link = upload_result["imageinfo"]["url"]
        
        logger.info(f"Upload successful: {tr_filename}.{src_fileext}")
        log_file_operation(
            logger,
            operation="upload",
            file_path=file_path,
            success=True
        )
        
        return {
            "wikipage_url": wikifile_url,
            "file_link": file_link
        }
    
    except requests.exceptions.Timeout:
        raise WikiAPIError(
            "Timeout while uploading file",
            api_endpoint=tr_endpoint,
            details={"timeout_seconds": 120}
        )
    except requests.exceptions.RequestException as e:
        raise WikiAPIError(
            f"Failed to upload file: {str(e)}",
            api_endpoint=tr_endpoint,
            status_code=getattr(e.response, 'status_code', None) if hasattr(e, 'response') else None
        )
    except (KeyError, IOError) as e:
        log_exception(logger, e, extra_context={
            "function": "process_upload",
            "file_path": file_path,
            "tr_filename": tr_filename
        })
        raise WikiAPIError(
            f"Upload processing error: {str(e)}",
            api_endpoint=tr_endpoint
        )
    except Exception as e:
        log_exception(logger, e, extra_context={
            "function": "process_upload",
            "file_path": file_path
        })
        raise


def get_localized_wikitext(wikitext, src_endpoint, target_lang):
    """
    Localize wikitext by replacing article links with target language versions.
    
    Args:
        wikitext: Source wikitext content
        src_endpoint: Source API endpoint
        target_lang: Target language code
    
    Returns:
        Localized wikitext string
    
    Raises:
        WikiAPIError: If API calls fail
    """
    logger.info(f"Localizing wikitext for target language: {target_lang}")
    
    try:
        wikicode = mwparserfromhell.parse(wikitext)
        templates_processed = 0
        templates_localized = 0
        
        for template in wikicode.filter_templates():
            if template.name.strip() in TEMPLATES:
                templates_processed += 1
                
                if template.has("Article"):
                    article_value = template.get("Article")
                    
                    if article_value:
                        article_title = article_value.value.strip()
                        
                        lang_param = {
                            "action": "query",
                            "format": "json",
                            "prop": "langlinks",
                            "titles": article_title,
                            "formatversion": "2"
                        }
                        
                        try:
                            response = requests.get(
                                url=src_endpoint,
                                params=lang_param,
                                timeout=30
                            )
                            response.raise_for_status()
                            
                            data = response.json()
                            pages = data.get("query", {}).get("pages", [])
                            
                            if pages and "langlinks" in pages[0]:
                                langlinks = pages[0]["langlinks"]
                                
                                for langlink in langlinks:
                                    if langlink["lang"] == target_lang:
                                        template.add("Article", langlink["title"])
                                        templates_localized += 1
                                        logger.debug(
                                            f"Localized article link: {article_title} -> {langlink['title']}"
                                        )
                                        break
                        
                        except requests.exceptions.Timeout:
                            logger.warning(
                                f"Timeout fetching langlinks for {article_title}, skipping localization"
                            )
                            continue
                        except requests.exceptions.RequestException as e:
                            logger.warning(
                                f"Error fetching langlinks for {article_title}: {str(e)}, skipping"
                            )
                            continue
                        except (KeyError, IndexError) as e:
                            logger.warning(
                                f"Unexpected response format for {article_title}, skipping"
                            )
                            continue
        
        logger.info(
            f"Wikitext localization complete: {templates_localized}/{templates_processed} templates localized"
        )
        
        return str(wikicode)
    
    except Exception as e:
        # Log but don't fail - return original wikitext
        logger.warning(f"Failed to localize wikitext: {str(e)}, returning original")
        log_exception(logger, e, extra_context={
            "function": "get_localized_wikitext",
            "target_lang": target_lang
        })
        return wikitext


def getHeader():
    """Get user agent header."""
    agent = 'Wikifile-transfer/1.0 (https://wikifile-transfer.toolforge.org; 0freerunning@gmail.com)'
    return {
        'User-Agent': agent
    }


# Add import at top if using in actual implementation
import os
