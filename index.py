import json
import boto3
import os
from datetime import datetime
from urllib.parse import unquote_plus

# Initialize AWS clients
s3_client = boto3.client('s3')
translate_client = boto3.client('translate')

# Terraform-managed S3 buckets
REQUEST_BUCKET = os.environ.get('REQUEST_BUCKET')
RESPONSE_BUCKET = os.environ.get('RESPONSE_BUCKET')
ENVIRONMENT = os.environ.get('ENVIRONMENT', 'dev')
PROJECT_NAME = os.environ.get('PROJECT_NAME', 'fafalingo')

def lambda_handler(event, context):
    """Main Lambda handler - routes to appropriate handler based on event type"""
    
    # Validate Terraform-managed environment variables
    if not RESPONSE_BUCKET:
        return {
            'statusCode': 500,
            'headers': get_cors_headers(),
            'body': json.dumps({
                'error': 'RESPONSE_BUCKET environment variable not configured (should be set by Terraform)'
            })
        }
    
    # Handle API Gateway requests
    if 'httpMethod' in event:
        return handle_api_request(event, context)
    
    # Handle S3 events
    if 'Records' in event:
        return handle_s3_event(event, context)
    
    # Default response
    return {
        'statusCode': 200,
        'headers': get_cors_headers(),
        'body': json.dumps({
            'message': 'FafaLingo Translation Service',
            'status': 'active',
            'environment': ENVIRONMENT,
            'buckets': {
                'request_bucket': REQUEST_BUCKET,
                'response_bucket': RESPONSE_BUCKET
            }
        })
    }

def get_cors_headers():
    """Return CORS headers for all API responses"""
    return {
        'Content-Type': 'application/json',
        'Access-Control-Allow-Origin': '*',
        'Access-Control-Allow-Methods': 'GET, POST, OPTIONS',
        'Access-Control-Allow-Headers': 'Content-Type, Authorization, X-Requested-With'
    }

def handle_api_request(event, context):
    """Handle API Gateway HTTP requests"""
    method = event['httpMethod']
    path = event['path']
    
    print(f"API Request: {method} {path}")
    
    # Handle preflight OPTIONS requests for CORS
    if method == 'OPTIONS':
        return {
            'statusCode': 200,
            'headers': get_cors_headers(),
            'body': ''
        }
    
    # Health check endpoint
    if path == '/health' and method == 'GET':
        return {
            'statusCode': 200,
            'headers': get_cors_headers(),
            'body': json.dumps({
                'status': 'healthy',
                'timestamp': datetime.utcnow().isoformat(),
                'service': 'FafaLingo',
                'environment': ENVIRONMENT,
                'version': '1.0.0'
            })
        }
    
    # Root endpoint
    if path == '/' and method == 'GET':
        return {
            'statusCode': 200,
            'headers': get_cors_headers(),
            'body': json.dumps({
                'message': 'FafaLingo Translation API',
                'version': '1.0.0',
                'endpoints': {
                    'health': '/health',
                    'translate': '/translate',
                    'languages': '/languages',
                    'process_s3': '/process_s3'
                },
                'documentation': 'Visit /docs for API documentation'
            })
        }
    
    # Translation endpoint
    if path == '/translate' and method == 'POST':
        try:
            # Parse request body
            if not event.get('body'):
                return {
                    'statusCode': 400,
                    'headers': get_cors_headers(),
                    'body': json.dumps({'error': 'Request body is required'})
                }
            
            body = json.loads(event['body'])
            print(f"Translation request: {body}")
            
            # Validate request
            validation_error = validate_translation_request(body)
            if validation_error:
                return {
                    'statusCode': 400,
                    'headers': get_cors_headers(),
                    'body': json.dumps({'error': validation_error})
                }
            
            # Perform translation
            result = perform_translation(body)
            
            return {
                'statusCode': 200,
                'headers': get_cors_headers(),
                'body': json.dumps(result)
            }
            
        except json.JSONDecodeError:
            return {
                'statusCode': 400,
                'headers': get_cors_headers(),
                'body': json.dumps({'error': 'Invalid JSON in request body'})
            }
        except Exception as e:
            print(f"Translation error: {str(e)}")
            return {
                'statusCode': 500,
                'headers': get_cors_headers(),
                'body': json.dumps({'error': f'Translation failed: {str(e)}'})
            }
    
    # Languages endpoint
    if path == '/languages' and method == 'GET':
        try:
            languages = get_supported_languages()
            return {
                'statusCode': 200,
                'headers': get_cors_headers(),
                'body': json.dumps({
                    'total_languages': len(languages),
                    'languages': languages[:20]  # Return first 20 for demo
                })
            }
        except Exception as e:
            return {
                'statusCode': 500,
                'headers': get_cors_headers(),
                'body': json.dumps({'error': f'Failed to get languages: {str(e)}'})
            }
    
    # S3 Event Processing endpoint
    if path == '/process_s3' and method == 'POST':
        try:
            # Parse request body
            if not event.get('body'):
                return {
                    'statusCode': 400,
                    'headers': get_cors_headers(),
                    'body': json.dumps({'error': 'Request body is required'})
                }
            
            body = json.loads(event['body'])
            print(f"S3 processing request: {body}")
            
            # Validate S3 processing request
            validation_error = validate_s3_processing_request(body)
            if validation_error:
                return {
                    'statusCode': 400,
                    'headers': get_cors_headers(),
                    'body': json.dumps({'error': validation_error})
                }
            
            # Process the S3 event simulation
            result = process_s3_simulation(body)
            
            return {
                'statusCode': 200,
                'headers': get_cors_headers(),
                'body': json.dumps(result)
            }
            
        except json.JSONDecodeError:
            return {
                'statusCode': 400,
                'headers': get_cors_headers(),
                'body': json.dumps({'error': 'Invalid JSON in request body'})
            }
        except Exception as e:
            print(f"S3 processing error: {str(e)}")
            return {
                'statusCode': 500,
                'headers': get_cors_headers(),
                'body': json.dumps({'error': f'S3 processing failed: {str(e)}'})
            }
    
    # 404 for unknown endpoints
    return {
        'statusCode': 404,
        'headers': get_cors_headers(),
        'body': json.dumps({
            'error': 'Endpoint not found',
            'path': path,
            'method': method
        })
    }

def validate_translation_request(request):
    """Validate translation request structure - supports multiple formats"""
    
    if not isinstance(request, dict):
        return "Request must be a JSON object"
    
    # Check if texts field exists
    if 'texts' not in request:
        return "Missing required field: texts"
    
    if not isinstance(request['texts'], list):
        return "'texts' field must be an array"
    
    if not request['texts']:
        return "'texts' array cannot be empty"
    
    if len(request['texts']) > 100:
        return "Maximum 100 texts per request"
    
    # Determine format: simple array vs object array
    first_text = request['texts'][0]
    is_object_format = isinstance(first_text, dict)
    
    if is_object_format:
        # Format: [{"text": "Hello", "source_language": "en", "target_language": "es"}, ...]
        return validate_object_format(request)
    else:
        # Format: {"texts": ["Hello"], "source_language": "en", "target_language": "es"}
        return validate_simple_format(request)

def validate_simple_format(request):
    """Validate simple format with single source/target language for all texts"""
    
    required_fields = ['source_language', 'target_language']
    
    for field in required_fields:
        if field not in request:
            return f"Missing required field: {field}"
    
    if not request['source_language'] or not request['target_language']:
        return "Language codes cannot be empty"
    
    # Check total character count
    total_chars = sum(len(str(text)) for text in request['texts'])
    if total_chars > 50000:
        return f"Total text size too large: {total_chars} characters (limit: 50,000)"
    
    return None

def validate_object_format(request):
    """Validate object format with per-item language specification"""
    
    total_chars = 0
    
    for i, item in enumerate(request['texts']):
        if not isinstance(item, dict):
            return f"Text item at index {i} must be an object with 'text', 'source_language', and 'target_language' fields"
        
        # Check required fields for each item
        required_item_fields = ['text', 'source_language', 'target_language']
        for field in required_item_fields:
            if field not in item:
                return f"Missing required field '{field}' in text item at index {i}"
        
        # Validate field values
        if not isinstance(item['text'], str) or not item['text'].strip():
            return f"Text at index {i} must be a non-empty string"
        
        if not item['source_language'] or not item['target_language']:
            return f"Language codes cannot be empty for text item at index {i}"
        
        # Validate language codes (basic format check)
        for lang_field in ['source_language', 'target_language']:
            lang_code = item[lang_field]
            if not validate_language_code(lang_code):
                return f"Invalid {lang_field} code '{lang_code}' for text item at index {i}"
        
        total_chars += len(item['text'])
    
    if total_chars > 50000:
        return f"Total text size too large: {total_chars} characters (limit: 50,000)"
    
    return None

def validate_language_code(lang_code):
    """Basic validation for language codes"""
    
    if not lang_code or not isinstance(lang_code, str):
        return False
    
    # Basic format check (2-5 characters, letters and hyphens)
    if len(lang_code) < 2 or len(lang_code) > 5:
        return False
    
    # Check for valid characters
    valid_chars = set('abcdefghijklmnopqrstuvwxyz-')
    return all(c in valid_chars for c in lang_code.lower())

def perform_translation(request):
    """Perform translation using AWS Translate service - supports multiple formats"""
    
    texts = request['texts']
    is_object_format = isinstance(texts[0], dict) if texts else False
    
    print(f"Translating {len(texts)} text(s) using {'object' if is_object_format else 'simple'} format")
    
    translations = []
    
    for i, text_item in enumerate(texts):
        try:
            # Extract text and language info based on format
            if is_object_format:
                # Object format: {"text": "Hello", "source_language": "en", "target_language": "es"}
                text_str = text_item['text']
                source_lang = text_item['source_language'].lower().strip()
                target_lang = text_item['target_language'].lower().strip()
                original_text = text_item.get('text', '')
            else:
                # Simple format: use common source/target languages
                text_str = str(text_item)
                source_lang = request['source_language'].lower().strip()
                target_lang = request['target_language'].lower().strip()
                original_text = text_item
            
            print(f"Processing text {i+1}: {source_lang} -> {target_lang}")
            
            if not text_str or not text_str.strip():
                print(f"Skipping empty text at index {i}")
                translations.append({
                    'index': i,
                    'original_text': original_text,
                    'translated_text': '',
                    'status': 'skipped',
                    'reason': 'Empty text',
                    'source_language': source_lang,
                    'target_language': target_lang
                })
                continue
            
            # Check length and truncate if necessary
            text_str = text_str.strip()
            if len(text_str) > 5000:
                text_str = text_str[:5000]
                print(f"Truncated text {i} to 5000 characters")
            
            # Call AWS Translate
            response = translate_client.translate_text(
                Text=text_str,
                SourceLanguageCode=source_lang,
                TargetLanguageCode=target_lang
            )
            
            translations.append({
                'index': i,
                'original_text': original_text,
                'translated_text': response['TranslatedText'],
                'status': 'success',
                'source_language': response.get('SourceLanguageCode', source_lang),
                'target_language': response.get('TargetLanguageCode', target_lang),
                'character_count': len(text_str)
            })
            
            print(f"Successfully translated text {i+1}/{len(texts)}")
            
        except Exception as e:
            print(f"Failed to translate text at index {i}: {str(e)}")
            # Handle error case for both formats
            if is_object_format:
                error_source_lang = text_item.get('source_language', 'unknown')
                error_target_lang = text_item.get('target_language', 'unknown')
                error_original_text = text_item.get('text', '')
            else:
                error_source_lang = request.get('source_language', 'unknown')
                error_target_lang = request.get('target_language', 'unknown')
                error_original_text = text_item
            
            translations.append({
                'index': i,
                'original_text': error_original_text,
                'translated_text': '',
                'status': 'error',
                'error': str(e),
                'source_language': error_source_lang,
                'target_language': error_target_lang
            })
    
    # Calculate summary statistics
    successful_count = len([t for t in translations if t['status'] == 'success'])
    failed_count = len([t for t in translations if t['status'] == 'error'])
    skipped_count = len([t for t in translations if t['status'] == 'skipped'])
    total_chars = sum(t.get('character_count', 0) for t in translations if t['status'] == 'success')
    
    # Collect unique language pairs for metadata
    language_pairs = set()
    for t in translations:
        if t.get('source_language') and t.get('target_language'):
            language_pairs.add(f"{t['source_language']} -> {t['target_language']}")
    
    result = {
        'request_metadata': {
            'format': 'object_format' if is_object_format else 'simple_format',
            'language_pairs': list(language_pairs) if is_object_format else [f"{request.get('source_language', 'unknown')} -> {request.get('target_language', 'unknown')}"],
            'total_texts': len(texts),
            'processing_timestamp': datetime.utcnow().isoformat(),
            'processor': f'FafaLingo Lambda v1.0 ({ENVIRONMENT})',
            'aws_region': os.environ.get('AWS_REGION', 'unknown')
        },
        'translations': translations,
        'summary': {
            'successful': successful_count,
            'failed': failed_count,
            'skipped': skipped_count,
            'total_characters_translated': total_chars,
            'success_rate': round((successful_count / len(texts)) * 100, 2) if texts else 0,
            'unique_language_pairs': len(language_pairs)
        }
    }
    
    # Include original metadata if present
    if 'metadata' in request and request['metadata']:
        result['original_request_metadata'] = request['metadata']
    
    print(f"Translation completed: {successful_count}/{len(texts)} successful across {len(language_pairs)} language pairs")
    return result

def get_supported_languages():
    """Get list of supported languages from AWS Translate"""
    try:
        response = translate_client.list_languages()
        return response.get('Languages', [])
    except Exception as e:
        print(f"Could not fetch supported languages: {str(e)}")
        # Return a basic list as fallback
        return [
            {'LanguageCode': 'en', 'LanguageName': 'English'},
            {'LanguageCode': 'es', 'LanguageName': 'Spanish'},
            {'LanguageCode': 'fr', 'LanguageName': 'French'},
            {'LanguageCode': 'de', 'LanguageName': 'German'},
            {'LanguageCode': 'it', 'LanguageName': 'Italian'},
            {'LanguageCode': 'pt', 'LanguageName': 'Portuguese'},
            {'LanguageCode': 'ja', 'LanguageName': 'Japanese'},
            {'LanguageCode': 'ko', 'LanguageName': 'Korean'},
            {'LanguageCode': 'zh', 'LanguageName': 'Chinese'},
            {'LanguageCode': 'ar', 'LanguageName': 'Arabic'}
        ]

def validate_s3_processing_request(request):
    """Validate S3 processing request structure"""
    
    if not isinstance(request, dict):
        return "Request must be a JSON object"
    
    # Check for either file_content or s3_info
    if 'file_content' not in request and 's3_info' not in request:
        return "Either 'file_content' (JSON content) or 's3_info' (bucket/key) must be provided"
    
    # If s3_info is provided, validate it
    if 's3_info' in request:
        s3_info = request['s3_info']
        if not isinstance(s3_info, dict):
            return "'s3_info' must be an object"
        
        # Only object_key is required from user input
        if 'object_key' not in s3_info:
            return "Missing required field in s3_info: object_key"
        
        # bucket_name is optional - will use Terraform-managed REQUEST_BUCKET if not provided
        if 'bucket_name' not in s3_info or not s3_info['bucket_name']:
            if not REQUEST_BUCKET:
                return "REQUEST_BUCKET environment variable not configured (should be set by Terraform)"
            s3_info['bucket_name'] = REQUEST_BUCKET
    
    # If file_content is provided, validate translation request structure
    if 'file_content' in request:
        content = request['file_content']
        if not isinstance(content, dict):
            return "'file_content' must be a JSON object"
        
        # Use existing validation for translation requests
        return validate_translation_request(content)
    
    return None

def process_s3_simulation(request):
    """Process S3 event simulation via REST API"""
    
    start_time = datetime.utcnow()
    
    # If file_content is provided directly
    if 'file_content' in request:
        print("Processing direct file content - simulating full S3 workflow")
        translation_request = request['file_content']
        
        # Step 1: Save input file to REQUEST_BUCKET (simulate file upload)
        timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
        input_key = f"api_simulation_{timestamp}.json"
        
        try:
            # Save the input request to REQUEST_BUCKET
            if REQUEST_BUCKET:
                s3_client.put_object(
                    Bucket=REQUEST_BUCKET,
                    Key=input_key,
                    Body=json.dumps(translation_request, indent=2),
                    ContentType='application/json',
                    ServerSideEncryption='AES256',
                    Metadata={
                        'source': 'api_simulation',
                        'timestamp': start_time.isoformat(),
                        'format': 'object_format' if isinstance(translation_request.get('texts', [{}])[0], dict) else 'simple_format'
                    }
                )
                print(f"Saved input file to s3://{REQUEST_BUCKET}/{input_key}")
            
            # Step 2: Perform translation
            translation_result = perform_translation(translation_request)
            
            # Step 3: Save response to RESPONSE_BUCKET
            output_key = f"api_simulation_{timestamp}_translated.json"
            
            s3_client.put_object(
                Bucket=RESPONSE_BUCKET,
                Key=output_key,
                Body=json.dumps(translation_result, indent=2),
                ContentType='application/json',
                ServerSideEncryption='AES256',
                Metadata={
                    'source': 'api_simulation',
                    'input_file': f"s3://{REQUEST_BUCKET}/{input_key}",
                    'processing_timestamp': translation_result['request_metadata']['processing_timestamp'],
                    'successful_translations': str(translation_result['summary']['successful'])
                }
            )
            print(f"Saved translation result to s3://{RESPONSE_BUCKET}/{output_key}")
            
            return {
                'processing_method': 'direct_content_full_s3_simulation',
                'processing_timestamp': start_time.isoformat(),
                'status': 'success',
                'input_file': {
                    'bucket': REQUEST_BUCKET,
                    'key': input_key,
                    'url': f"s3://{REQUEST_BUCKET}/{input_key}",
                    'size': len(json.dumps(translation_request))
                },
                'output_file': {
                    'bucket': RESPONSE_BUCKET,
                    'key': output_key,
                    'url': f"s3://{RESPONSE_BUCKET}/{output_key}",
                    'status': 'uploaded'
                },
                'translation_result': translation_result,
                'summary': {
                    'total_texts': len(translation_result['translations']),
                    'successful': translation_result['summary']['successful'],
                    'failed': translation_result['summary']['failed'],
                    'success_rate': translation_result['summary']['success_rate']
                }
            }
            
        except Exception as e:
            print(f"Error in S3 simulation: {str(e)}")
            return {
                'processing_method': 'direct_content_full_s3_simulation',
                'processing_timestamp': start_time.isoformat(),
                'status': 'error',
                'error': f"S3 simulation failed: {str(e)}",
                'input_file': {
                    'bucket': REQUEST_BUCKET,
                    'key': input_key,
                    'status': 'upload_attempted'
                }
            }
    
    # If S3 info is provided, process existing S3 file
    elif 's3_info' in request:
        s3_info = request['s3_info']
        bucket_name = s3_info['bucket_name']
        object_key = s3_info['object_key']
        
        print(f"Processing existing S3 file: s3://{bucket_name}/{object_key}")
        
        try:
            # Step 1: Download and parse the JSON file from REQUEST_BUCKET
            response = s3_client.get_object(Bucket=bucket_name, Key=object_key)
            content = response['Body'].read().decode('utf-8')
            translation_request = json.loads(content)
            
            print(f"Downloaded file from s3://{bucket_name}/{object_key} ({len(content)} bytes)")
            
            # Validate the request
            validation_error = validate_translation_request(translation_request)
            if validation_error:
                raise ValueError(f"Invalid request format: {validation_error}")
            
            # Step 2: Perform translation
            translation_result = perform_translation(translation_request)
            
            # Step 3: Upload result to RESPONSE_BUCKET (unless simulate_only is true)
            timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
            base_name = object_key.rsplit('.', 1)[0].split('/')[-1]
            output_key = f"{base_name}_translated_{timestamp}.json"
            
            if not request.get('simulate_only', False):
                s3_client.put_object(
                    Bucket=RESPONSE_BUCKET,
                    Key=output_key,
                    Body=json.dumps(translation_result, indent=2),
                    ContentType='application/json',
                    ServerSideEncryption='AES256',
                    Metadata={
                        'source': 's3_file_processing',
                        'input_file': f"s3://{bucket_name}/{object_key}",
                        'processing_timestamp': translation_result['request_metadata']['processing_timestamp'],
                        'successful_translations': str(translation_result['summary']['successful'])
                    }
                )
                upload_status = 'uploaded'
                print(f"Saved translation result to s3://{RESPONSE_BUCKET}/{output_key}")
            else:
                upload_status = 'simulated_only'
                print(f"Simulation mode: would save to s3://{RESPONSE_BUCKET}/{output_key}")
            
            return {
                'processing_method': 's3_file_processing',
                'processing_timestamp': start_time.isoformat(),
                'input_file': {
                    'bucket': bucket_name,
                    'key': object_key,
                    'url': f"s3://{bucket_name}/{object_key}",
                    'size': len(content)
                },
                'output_file': {
                    'bucket': RESPONSE_BUCKET,
                    'key': output_key,
                    'url': f"s3://{RESPONSE_BUCKET}/{output_key}",
                    'status': upload_status
                },
                'status': 'success',
                'translation_result': translation_result,
                'summary': {
                    'total_texts': len(translation_result['translations']),
                    'successful': translation_result['summary']['successful'],
                    'failed': translation_result['summary']['failed'],
                    'success_rate': translation_result['summary']['success_rate']
                }
            }
            
        except Exception as e:
            print(f"Error processing S3 file: {str(e)}")
            return {
                'processing_method': 's3_file_processing',
                'processing_timestamp': start_time.isoformat(),
                'input_file': {
                    'bucket': bucket_name,
                    'key': object_key,
                    'url': f"s3://{bucket_name}/{object_key}"
                },
                'status': 'error',
                'error': str(e)
            }
    
    return {
        'status': 'error',
        'error': 'Invalid request format'
    }

def handle_s3_event(event, context):
    """Handle S3 bucket events for file-based translation"""
    
    print(f"S3 event received: {len(event.get('Records', []))} records")
    
    results = []
    
    for record in event.get('Records', []):
        if record['eventSource'] == 'aws:s3':
            bucket_name = record['s3']['bucket']['name']
            object_key = unquote_plus(record['s3']['object']['key'])
            
            print(f"Processing S3 file: s3://{bucket_name}/{object_key}")
            
            try:
                # Download and parse the JSON file
                response = s3_client.get_object(Bucket=bucket_name, Key=object_key)
                content = response['Body'].read().decode('utf-8')
                request_data = json.loads(content)
                
                # Validate and translate
                validation_error = validate_translation_request(request_data)
                if validation_error:
                    raise ValueError(f"Invalid request format: {validation_error}")
                
                translation_result = perform_translation(request_data)
                
                # Upload result to response bucket
                timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
                base_name = object_key.rsplit('.', 1)[0].split('/')[-1]
                output_key = f"{base_name}_translated_{timestamp}.json"
                
                s3_client.put_object(
                    Bucket=RESPONSE_BUCKET,
                    Key=output_key,
                    Body=json.dumps(translation_result, indent=2),
                    ContentType='application/json',
                    ServerSideEncryption='AES256'
                )
                
                results.append({
                    'input_file': object_key,
                    'output_file': output_key,
                    'status': 'success',
                    'translations_count': len(translation_result.get('translations', []))
                })
                
                print(f"Successfully processed {object_key} -> {output_key}")
                
            except Exception as e:
                print(f"Error processing {object_key}: {str(e)}")
                results.append({
                    'input_file': object_key,
                    'status': 'error',
                    'error': str(e)
                })
    
    return {
        'statusCode': 200,
        'body': json.dumps({
            'message': 'S3 event processing completed',
            'results': results
        })
    }