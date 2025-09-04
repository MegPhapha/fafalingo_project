import json
import boto3
import os
from datetime import datetime
from urllib.parse import unquote_plus

# Initialize AWS clients
s3_client = boto3.client('s3')
translate_client = boto3.client('translate')

RESPONSE_BUCKET = os.environ.get('RESPONSE_BUCKET')
ENVIRONMENT = os.environ.get('ENVIRONMENT', 'dev')
PROJECT_NAME = os.environ.get('PROJECT_NAME', 'fafalingo')

def lambda_handler(event, context):
    """Main Lambda handler - routes to appropriate handler based on event type"""
    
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
            'environment': ENVIRONMENT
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
                    'languages': '/languages'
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
    """Validate translation request structure"""
    
    if not isinstance(request, dict):
        return "Request must be a JSON object"
    
    required_fields = ['texts', 'source_language', 'target_language']
    
    for field in required_fields:
        if field not in request:
            return f"Missing required field: {field}"
    
    if not isinstance(request['texts'], list):
        return "'texts' field must be an array"
    
    if not request['texts']:
        return "'texts' array cannot be empty"
    
    if len(request['texts']) > 100:
        return "Maximum 100 texts per request"
    
    if not request['source_language'] or not request['target_language']:
        return "Language codes cannot be empty"
    
    # Check total character count
    total_chars = sum(len(str(text)) for text in request['texts'])
    if total_chars > 50000:
        return f"Total text size too large: {total_chars} characters (limit: 50,000)"
    
    return None

def perform_translation(request):
    """Perform translation using AWS Translate service"""
    
    source_lang = request['source_language'].lower().strip()
    target_lang = request['target_language'].lower().strip()
    texts = request['texts']
    
    print(f"Translating {len(texts)} text(s) from {source_lang} to {target_lang}")
    
    translations = []
    
    for i, text in enumerate(texts):
        try:
            if not text or not str(text).strip():
                translations.append({
                    'index': i,
                    'original_text': text,
                    'translated_text': '',
                    'status': 'skipped',
                    'reason': 'Empty text'
                })
                continue
            
            # Convert to string and limit length
            text_str = str(text).strip()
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
                'original_text': text,
                'translated_text': response['TranslatedText'],
                'status': 'success',
                'source_language': response.get('SourceLanguageCode', source_lang),
                'target_language': response.get('TargetLanguageCode', target_lang),
                'character_count': len(text_str)
            })
            
            print(f"Successfully translated text {i+1}/{len(texts)}")
            
        except Exception as e:
            print(f"Failed to translate text at index {i}: {str(e)}")
            translations.append({
                'index': i,
                'original_text': text,
                'translated_text': '',
                'status': 'error',
                'error': str(e)
            })
    
    # Calculate summary statistics
    successful_count = len([t for t in translations if t['status'] == 'success'])
    failed_count = len([t for t in translations if t['status'] == 'error'])
    skipped_count = len([t for t in translations if t['status'] == 'skipped'])
    total_chars = sum(t.get('character_count', 0) for t in translations if t['status'] == 'success')
    
    result = {
        'request_metadata': {
            'source_language': source_lang,
            'target_language': target_lang,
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
            'success_rate': round((successful_count / len(texts)) * 100, 2) if texts else 0
        }
    }
    
    # Include original metadata if present
    if 'metadata' in request and request['metadata']:
        result['original_request_metadata'] = request['metadata']
    
    print(f"Translation completed: {successful_count}/{len(texts)} successful")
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
                output_key = f"translated/{base_name}_translated_{timestamp}.json"
                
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