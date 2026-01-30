# Wikifile-Transfer Error Handling & Logging Implementation Guide

## Overview

So... the current code has this annoying habit of swallowing errors with bare `except:` blocks everywhere. I spent way too much time tracking down a bug that turned out to be a silent failure, which is what inspired this whole thing.

**What we're doing:**
- Adding proper exception types so you know WHAT failed, not just "something went wrong"
- Setting up structured logging (because grepping through plain text logs at 3am sucks)
- Making API errors consistent (frontend devs will thank you)
- Actually tracking when Celery tasks fail (revolutionary, I know)

Basically: no more silent failures. Everything gets logged, everything gets reported properly.

## Table of Contents

1. [Installation](#installation)
2. [Configuration](#configuration)
3. [Integration Steps](#integration-steps)
4. [Usage Examples](#usage-examples)
5. [Testing](#testing)
6. [Maintenance](#maintenance)
7. [Troubleshooting](#troubleshooting)

---

## Setup

Good news! We're not adding any new dependencies. Everything uses Python's built-in logging module.

If you're setting up locally for the first time:
```bash
pip install -r requirements.txt
```

(Tested with Python 3.8+, might work on 3.7 but haven't tried)

**Files you'll be adding:**
```
wikifile-transfer/
├── exceptions.py           # Custom exception classes
├── logging_config.py      # Logging configuration
├── error_handlers.py      # Error response handlers
├── logs/                  # Log directory (auto-created)
```

**Logging config** - Add this to `config.yaml` (create it if it doesn't exist):

```yaml
# Logging stuff
LOG_DIR: 'logs'  # or wherever you want logs
LOG_LEVEL: 'INFO'  # use DEBUG when things break
LOG_MAX_BYTES: 10485760  # 10MB - adjust if you're logging A LOT
LOG_BACKUP_COUNT: 5  # keeps 5 old logs before deleting
```

**Dev vs Production:**

Development:
- Logs go to console + files
- Use DEBUG level (you'll see everything)
- Error messages include stack traces

**Production:**
- Files only (don't spam console)
- INFO level (or WARNING if you're getting too many logs)
- Sanitized errors - NEVER log passwords, tokens, etc.

*Pro tip: I usually keep DEBUG on in dev even when it's noisy, better safe than sorry*

---

## Integration

**1. Copy the new files** into your project root:
- `exceptions.py`
- `logging_config.py` 
- `error_handlers.py`

The `logs/` folder will be created automatically when you run the app.

**2. Update app.py** - Add these imports at the top:

```python
from logging_config import setup_logging, get_logger, log_exception, log_api_call
from exceptions import (
    ValidationError, WikiAPIError, DatabaseError, 
    AuthenticationError, UploadError, ResourceNotFoundError
)
from error_handlers import register_error_handlers, success_response
```

After Flask app initialization:

```python
# Setup structured logging
app_logger = setup_logging(
    app_name="wikifile-transfer",
    log_dir=app.config.get('LOG_DIR', 'logs'),
    log_level=logging.INFO if ENV == 'prod' else logging.DEBUG
)
logger = get_logger(__name__)

# Register error handlers
register_error_handlers(app)

logger.info(f"Application started in {ENV} mode")
```

**3. Fix your route handlers**

Time to replace those nasty bare `except:` blocks. Check `app_updates_example.py` for more examples.

**Before (the bad old days):**
```python
@app.route('/api/upload', methods=['POST'])
def upload():
    try:
        # ... code ...
        return jsonify({"success": True, "data": resp, "errors": []}), 200
    except:  # <-- this is evil, catches EVERYTHING including KeyboardInterrupt
        return jsonify({"success": False, "data": {}, "errors": ["Upload failed"]}), 500
```

**After:**
```python
@app.route('/api/upload', methods=['POST'])
def upload():
    logger.info("Upload request received")
    
    try:
        # ... code with specific error raising ...
        
        if not downloaded_filename:
            raise ResourceNotFoundError(
                "Source file not found",
                resource_type="image",
                resource_id=src_filename
            )
        
        # ... rest of code ...
        
        logger.info(f"Upload completed successfully: {tr_filename}")
        return success_response(data=resp, status_code=200)
        
    except WikifileTransferError:
        # Re-raise to be handled by error handlers
        raise
    except Exception as e:
        # Log unexpected exceptions
        log_exception(logger, e, extra_context={
            "route": "upload",
            "method": "POST"
        })
        raise
```

**4. Update utils.py** - Replace utility functions with versions from `utils_updated.py` (adds proper error handling and logging)

**5. Update tasks.py** - Use version from `tasks_updated.py` (adds retry logic, error handling, progress tracking)

**6. Test it**

Run the application and verify:

1. Logs are being created in the `logs/` directory
2. Error responses have consistent format
3. No silent failures
4. Task errors are logged

---

## Usage Examples

**Raising exceptions:**

```python
# Validation error
if not src_url:
    raise ValidationError("Source URL is required", field="srcUrl")

# Wiki API error
if response.status_code != 200:
    raise WikiAPIError(
        "Failed to fetch data from Wiki API",
        api_endpoint=endpoint,
        status_code=response.status_code
    )

# File operation error
if not os.path.exists(file_path):
    raise FileOperationError(
        "File not found",
        operation="check_file",
        file_path=file_path
    )

# Database error
try:
    db.session.commit()
except Exception as e:
    db.session.rollback()
    raise DatabaseError(
        "Failed to save data",
        operation="commit"
    )

# Authentication error
if not ses:
    raise AuthenticationError("User not authenticated")
```

### Logging Examples

```python
# Basic logging
logger.info("Processing upload request")
logger.warning("File size exceeds recommended limit")
logger.error("Upload failed")

# With extra context
logger.info(
    f"Upload started for {filename}",
    extra={"extra_data": {
        "filename": filename,
        "size": file_size,
        "user": username
    }}
)

# Logging exceptions
try:
    # ... code ...
except Exception as e:
    log_exception(logger, e, extra_context={
        "function": "upload",
        "file": filename
    })
    raise

# Logging API calls
log_api_call(
    logger,
    endpoint="https://en.wikipedia.org/w/api.php",
    method="GET",
    status_code=200,
    duration=0.5
)

# Logging file operations
log_file_operation(
    logger,
    operation="download",
    file_path="/path/to/file",
    success=True
)

# Logging task events
log_task_event(
    logger,
    task_id="abc-123",
    task_name="upload_image",
    status="completed",
    progress={"current": 100, "total": 100}
)
```

**Success responses:**

```python
from error_handlers import success_response

# Simple success
return success_response(data={"id": 123})

# With message
return success_response(
    data={"user": user_data},
    message="User created successfully",
    status_code=201
)
```

**Error format** (all errors automatically use this):

```json
{
  "success": false,
  "data": {},
  "errors": ["Human-readable error message"],
  "error_details": {
    "code": "VALIDATION_ERROR",
    "message": "Source URL is required",
    "details": {
      "field": "srcUrl"
    }
  }
}
```

---

## Testing

Create `tests/test_error_handling.py`:

```python
import pytest
from exceptions import ValidationError, WikiAPIError
from app import app

@pytest.fixture
def client():
    app.config['TESTING'] = True
    with app.test_client() as client:
        yield client

def test_validation_error_response(client):
    """Test validation error returns correct format"""
    response = client.post('/api/upload', json={})
    assert response.status_code == 400
    data = response.get_json()
    assert data['success'] is False
    assert 'error_details' in data
    assert data['error_details']['code'] == 'VALIDATION_ERROR'

def test_wiki_api_error_handling():
    """Test WikiAPIError exception"""
    error = WikiAPIError(
        "API call failed",
        api_endpoint="https://test.org/api",
        status_code=502
    )
    assert error.error_code == "WIKI_API_ERROR"
    assert error.details['status_code'] == 502
```

**Integration tests:**

```python
def test_upload_with_invalid_url(client):
    """Test upload with invalid source URL"""
    response = client.post('/api/upload', json={
        'srcUrl': 'invalid-url'
    })
    assert response.status_code == 400
    data = response.get_json()
    assert 'error_details' in data

def test_upload_with_missing_auth(client):
    """Test upload without authentication"""
    response = client.post('/api/upload', json={
        'srcUrl': 'https://en.wikipedia.org/wiki/File:Test.jpg',
        'trproject': 'commons',
        'trlang': 'en',
        'trfilename': 'Test'
    })
    assert response.status_code == 401
```

**Manual testing checklist:**

1. Test validation errors - submit incomplete forms
2. **Test API errors**: Use invalid Wiki URLs  
3. **Test file errors**: Try non-existent files
4. **Test auth errors**: Access protected routes without login
5. **Check logs**: Verify all operations are logged

> Pro tip: Keep `tail -f logs/wikifile-transfer.log` running in a separate terminal while testing. You'll see everything in real-time!

---

## Maintenance

**Log rotation:**

Logs automatically rotate at 10MB (keeps 5 old ones). If you're hitting that limit fast, either:
a) Your app is super busy (nice!)
b) You're logging too much (dial it back)

To change it, edit `logging_config.py`:

```python
general_handler = logging.handlers.RotatingFileHandler(
    filename=os.path.join(log_dir, f"{app_name}.log"),
    maxBytes=20 * 1024 * 1024,  # bump to 20MB if needed
    backupCount=10,  # or however many you want
    encoding='utf-8'
)
```

*I once set backupCount=100 by mistake and filled up the disk. Learn from my stupidity.*

**Analyzing logs:**

View recent errors:

```bash
tail -f logs/wikifile-transfer-error.log

# Search for specific errors
grep "UPLOAD_ERROR" logs/wikifile-transfer.log
```

Parse JSON logs:

```python
import json

with open('logs/wikifile-transfer-structured.json') as f:
    for line in f:
        log = json.loads(line)
        if log['level'] == 'ERROR':
            print(f"{log['timestamp']}: {log['message']}")

# Check log sizes
ls -lh logs/
```

**Adding new exception types:**

1. Create new exception class in `exceptions.py`:

```python
class CustomError(WikifileTransferError):
    """Raised when custom condition fails."""
    
    def __init__(self, message, custom_field=None, details=None):
        error_details = details or {}
        if custom_field:
            error_details["custom_field"] = custom_field
        super().__init__(
            message=message,
            error_code="CUSTOM_ERROR",
            details=error_details
        )
```

2. Create handler in `error_handlers.py`:

```python
def handle_custom_error(error):
    """Handle custom errors."""
    logger.error(f"Custom error: {error.message}", extra={"extra_data": error.details})
    return create_error_response(
        error_code=error.error_code,
        message=error.message,
        details=error.details,
        status_code=400  # Or appropriate code
    )
```

3. Register in `register_error_handlers()`:

```python
app.register_error_handler(CustomError, handle_custom_error)
```

---

## Troubleshooting

**Logs not showing up?**

**Check these:**
```bash
ls -la logs/  # does the folder exist? can you write to it?
df -h  # are you out of disk space?
```

Also make sure `LOG_DIR` in config.yaml points to the right place.

**Getting duplicate log entries?**

Yeah, this one got me too. Make sure you're only calling `setup_logging()` ONCE at app startup.

If you're still seeing doubles:
```python
logger.handlers.clear()  # nuclear option, clears all handlers
```

Usually happens when `setup_logging()` is in a module that gets imported multiple times. Move it to app.py startup.

**Logs missing exception details?**

Use `log_exception()` instead of regular `logger.error()`. Or at least add `exc_info=True`:
```python
logger.error("Something broke", exc_info=True)  # includes stack trace
```

### Issue: Logs missing exception details

**Solution:**
- Use `log_exception()` helper function
- Ensure `exc_info=True` in logger.error() calls
- Check logger level (should be INFO or DEBUG)

### Issue: Error responses not standardized

**Solution:**
- Verify `register_error_handlers()` is called
- Ensure routes raise custom exceptions (not returning errors)
- Check exception inheritance (must extend WikifileTransferError)

### Issue: Silent failures still occurring

**Solution:**
- Search for bare `except:` clauses: `grep -r "except:" *.py`
- Replace with specific exception handling
- Add logging to all exception blocks
- Use `try/except/finally` for cleanup code

---

## Best Practices

**1. Use specific exceptions:**

❌ **Bad:**
```python
raise Exception("Something went wrong")  # Too generic!
```

✅ **Good:**
```python
raise ValidationError("Invalid input format", field="email")
```

Why? Because when debugging at 2 AM, you'll thank yourself for the specific error type!

**2. Log before raising:**
```python
logger.error(f"Failed to process {filename}")
raise FileOperationError("Processing failed", file_path=filename)
```

**3. Provide context:**

```python
raise WikiAPIError(
    "Failed to fetch data",
    api_endpoint=endpoint,
    status_code=502,
    details={"retry_count": 3}
```

**4. Don't be that person who logs passwords:**

❌ **Please don't:**
```python
logger.error(f"Auth failed: {password}")  # SECURITY REVIEW WILL DESTROY YOU
```

✅ **Do this:**
```python
logger.error(f"Auth failed for user: {username}")
```

Seriously, I've seen production logs with API keys in them. Don't do that.

### 5. Use The Helper Functions (I Made Them For A Reason)

```python
# These exist so you don't have to remember the format:
log_exception(logger, e, extra_context={"route": "upload"})
log_api_call(logger, endpoint, "POST", status_code=200)
log_file_operation(logger, "download", file_path, success=True)
```

---

## Summary

TL;DR - what you get:

✅ Specific exceptions so you know WHAT broke
✅ Consistent error responses (frontend devs won't hate you)
✅ Everything gets logged - no more "wait, what happened?"
✅ Easy to debug - structured logs with actual context
✅ Production-ready - rotates logs, tracks errors, doesn't explode

---

**Still confused?** Check the [Meta page](https://meta.wikimedia.org/wiki/Indic-TechCom/Tools/Wikifile-transfer) or ask on [Phabricator](https://phabricator.wikimedia.org/tag/indic-techcom/).

Or just... try it? The example files show pretty much everything. Copy-paste is your friend.
