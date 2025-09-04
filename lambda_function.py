import json
import boto3
import os
import logging
from datetime import datetime
from typing import Dict, List, Any
from urllib.parse import unquote_plus

# Configure logging
logger = logging.getLogger()
log_level = os.environ.get('LOG_LEVEL', 'INFO')
logger.setLevel(getattr(logging, log_level))

# Initialize AWS clients
s3_client = boto3.client('s3')
translate_client = boto3.client('translate')

# Environment variables
RESPONSE_BUCKET = os.environ.get('RESPONSE_BUCKET', 'fafalingo-response-bucket')
ENVIRONMENT = os.environ.get('ENVIRONMENT', 'dev')
PROJECT_NAME = os.environ.get('PROJECT_NAME', 'fafalingo')

def lambda_handler(event: Dict[str, Any], context: Any) -> Dict[str, Any]:
    """
    AWS Lambda handler for processing translation requests.
    
    Triggered by S3 ObjectCreated events, processes JSON files containing
    text to be translated, performs translation using AWS Translate,
    and stores results in the response bucket.
    
    Args:
        event: S3 event data containing bucket and object information
        context: Lambda context object
        
    Returns:
        Dict containing response status and results
    """
    
    try:
        logger.info(f"Received event with {len(event.get('Records', []))} records")
        logger.debug(f"Full event: {json.dumps(event, indent=2)}")
        
        # Process each record in the event
        results = []
        for record in event.get('Records', []):
            if record['eventSource'] == 'aws:s3':
                result = process_s3_record(record)
                results.append(result)
        
        # Log summary
        successful = len([r for r in results if r.get('status') == 'success'])
        failed = len([r for r in results if r.get('status') == 'error'])
        
        logger.info(f"Processing completed: {successful} successful, {failed} failed")
        
        return {
            'statusCode': 200,
            'body': json.dumps({
                'message': 'Translation processing completed',
                'summary': {
                    'total_files': len(results),
                    'successful': successful,
                    'failed': failed
                },
                'results': results
            }),
            'headers': {
                'Content-Type': 'application/json'
            }
        }
        
    except Exception as e:
        logger.error(f"Error processing event: {str(e)}", exc_info=True)
        return {
            'statusCode': 500,
            'body': json.dumps({
                'error': str(e),
                'message': 'Translation processing failed'
            }),
            'headers': {
                'Content-Type': 'application/json'
            }
        }

def process_s3_record(record: Dict[str, Any]) -> Dict[str, Any]:
    """
    Process a single S3 record from the event.
    
    Args:
        record: S3 event record containing bucket and object info
        
    Returns:
        Dict containing processing results
    """
    
    # Extract S3 object information
    bucket_name = record['s3']['bucket']['name']
    object_key = unquote_plus(record['s3']['object']['key'])
    object_size = record['s3']['object'].get('size', 0)
    
    logger.info(f"Processing file: {object_key} ({object_size} bytes) from bucket: {bucket_name}")
    
    try:
        # Download and parse the JSON file
        translation_request = download_and_parse_json(bucket_name, object_key)
        
        # Validate the translation request
        validate_translation_request(translation_request)
        
        # Perform translation
        translation_result = perform_translation(translation_request)
        
        # Upload result to response bucket
        output_key = generate_output_key(object_key)
        upload_translation_result(translation_result, output_key)
        
        return {
            'input_file': object_key,
            'input_bucket': bucket_name,
            'output_file': output_key,
            'output_bucket': RESPONSE_BUCKET,
            'status': 'success',
            'translations_count': len(translation_result.get('translations', [])),
            'successful_translations': translation_result.get('summary', {}).get('successful', 0),
            'processing_time': translation_result['request_metadata']['processing_timestamp']
        }
        
    except Exception as e:
        logger.error(f"Error processing {object_key}: {str(e)}", exc_info=True)
        return {
            'input_file': object_key,
            'input_bucket': bucket_name,
            'status': 'error',
            'error': str(e)
        }

def download_and_parse_json(bucket_name: str, object_key: str) -> Dict[str, Any]:
    """
    Download and parse JSON file from S3.
    
    Args:
        bucket_name: S3 bucket name
        object_key: S3 object key
        
    Returns:
        Parsed JSON data as dictionary
        
    Raises:
        Exception: If download or parsing fails
    """
    
    try:
        logger.debug(f"Downloading s3://{bucket_name}/{object_key}")
        response = s3_client.get_object(Bucket=bucket_name, Key=object_key)
        content = response['Body'].read().decode('utf-8')
        
        logger.debug(f"File content length: {len(content)} characters")
        return json.loads(content)
        
    except json.JSONDecodeError as e:
        raise Exception(f"Invalid JSON format in file {object_key}: {str(e)}")
    except Exception as e:
        raise Exception(f"Failed to download or parse JSON file {object_key}: {str(e)}")

def validate_translation_request(request: Dict[str, Any]) -> None:
    """
    Validate the structure of translation request.
    
    Args:
        request: Translation request dictionary
        
    Raises:
        ValueError: If validation fails
    """
    
    required_fields = ['texts', 'source_language', 'target_language']
    
    for field in required_fields:
        if field not in request:
            raise ValueError(f"Missing required field: {field}")
    
    if not isinstance(request['texts'], list):
        raise ValueError("'texts' field must be a list")
    
    if not request['texts']:
        raise ValueError("'texts' list cannot be empty")
    
    # Validate language codes (basic validation)
    if not request['source_language'] or not request['target_language']:
        raise ValueError("Language codes cannot be empty")
    
    # Check for reasonable limits (AWS Translate limits)
    if len(request['texts']) > 1000:
        raise ValueError("Too many texts to translate (limit: 1000)")
    
    total_chars = sum(len(str(text)) for text in request['texts'])
    if total_chars > 100000:  # 100KB limit for practical purposes
        raise ValueError(f"Total text size too large: {total_chars} characters (limit: 100,000)")
    
    logger.debug(f"Validation passed: {len(request['texts'])} texts, {total_chars} total characters")

def perform_translation(request: Dict[str, Any]) -> Dict[str, Any]:
    """
    Perform translation using AWS Translate service.
    
    Args:
        request: Translation request containing texts and language codes
        
    Returns:
        Dictionary containing translation results and metadata
    """
    
    source_lang = request['source_language']
    target_lang = request['target_language']
    texts = request['texts']
    
    logger.info(f"Translating {len(texts)} text(s) from {source_lang} to {target_lang}")
    
    translations = []
    
    for i, text in enumerate(texts):
        try:
            if not text or not str(text).strip():
                logger.warning(f"Skipping empty text at index {i}")
                translations.append({
                    'index': i,
                    'original_text': text,
                    'translated_text': '',
                    'status': 'skipped',
                    'reason': 'Empty text'
                })
                continue
            
            # Convert to string and check length
            text_str = str(text)
            if len(text_str) > 5000:  # AWS Translate limit per request
                logger.warning(f"Text at index {i} too long ({len(text_str)} chars), truncating")
                text_str = text_str[:5000]
            
            # Call AWS Translate
            logger.debug(f"Translating text {i+1}/{len(texts)}: '{text_str[:50]}...'")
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
            
            logger.debug(f"Successfully translated text {i+1}/{len(texts)}")
            
        except Exception as e:
            logger.error(f"Failed to translate text at index {i}: {str(e)}")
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
    
    # Prepare result
    result = {
        'request_metadata': {
            'source_language': source_lang,
            'target_language': target_lang,
            'total_texts': len(texts),
            'processing_timestamp': datetime.utcnow().isoformat(),
            'processor': f'FafaLingo Lambda v1.0 ({ENVIRONMENT})',
            'aws_region': os.environ.get('AWS_REGION', 'unknown'),
            'lambda_function': os.environ.get('AWS_LAMBDA_FUNCTION_NAME', 'unknown')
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
    
    # Include original request metadata if present
    if 'metadata' in request:
        result['original_request_metadata'] = request['metadata']
    
    logger.info(f"Translation completed: {successful_count}/{len(texts)} successful")
    return result

def generate_output_key(input_key: str) -> str:
    """
    Generate output file key based on input key.
    
    Args:
        input_key: Original S3 object key
        
    Returns:
        Generated output key with timestamp and path
    """
    
    # Remove .json extension and add timestamp
    base_name = input_key.rsplit('.', 1)[0] if '.' in input_key else input_key
    
    # Remove any existing path prefix for the base name
    base_name = base_name.split('/')[-1]
    
    timestamp = datetime.utcnow().strftime('%Y%m%d_%H%M%S')
    
    output_key = f"translated/{base_name}_translated_{timestamp}.json"
    logger.debug(f"Generated output key: {output_key}")
    
    return output_key

def upload_translation_result(result: Dict[str, Any], output_key: str) -> None:
    """
    Upload translation result to S3 response bucket.
    
    Args:
        result: Translation result dictionary
        output_key: S3 object key for the output file
        
    Raises:
        Exception: If upload fails
    """
    
    try:
        result_json = json.dumps(result, indent=2, ensure_ascii=False)
        
        # Create metadata for the S3 object
        metadata = {
            'processor': 'FafaLingo',
            'processing-time': datetime.utcnow().isoformat(),
            'translations-count': str(len(result.get('translations', []))),
            'successful-translations': str(result.get('summary', {}).get('successful', 0)),
            'source-language': result.get('request_metadata', {}).get('source_language', ''),
            'target-language': result.get('request_metadata', {}).get('target_language', ''),
            'environment': ENVIRONMENT,
            'project': PROJECT_NAME
        }
        
        # Upload to S3
        s3_client.put_object(
            Bucket=RESPONSE_BUCKET,
            Key=output_key,
            Body=result_json.encode('utf-8'),
            ContentType='application/json',
            ContentEncoding='utf-8',
            Metadata=metadata,
            ServerSideEncryption='AES256'
        )
        
        logger.info(f"Successfully uploaded result to s3://{RESPONSE_BUCKET}/{output_key}")
        logger.debug(f"Result size: {len(result_json)} bytes")
        
    except Exception as e:
        raise Exception(f"Failed to upload translation result to s3://{RESPONSE_BUCKET}/{output_key}: {str(e)}")

def get_supported_languages() -> List[Dict[str, str]]:
    """
    Get list of supported languages from AWS Translate.
    
    Returns:
        List of supported language dictionaries
    """
    
    try:
        response = translate_client.list_languages()
        return response.get('Languages', [])
    except Exception as e:
        logger.warning(f"Could not fetch supported languages: {str(e)}")
        return []

def create_sample_request(texts: List[str], source_lang: str, target_lang: str, 
                         metadata: Dict[str, Any] = None) -> Dict[str, Any]:
    """
    Create a sample translation request for testing.
    
    Args:
        texts: List of texts to translate
        source_lang: Source language code
        target_lang: Target language code
        metadata: Optional metadata dictionary
        
    Returns:
        Translation request dictionary
    """
    
    request = {
        'texts': texts,
        'source_language': source_lang,
        'target_language': target_lang
    }
    
    if metadata:
        request['metadata'] = metadata
    
    return request

def validate_language_code(lang_code: str) -> bool:
    """
    Basic validation for language codes.
    
    Args:
        lang_code: Language code to validate
        
    Returns:
        True if valid, False otherwise
    """
    
    if not lang_code or not isinstance(lang_code, str):
        return False
    
    # Basic format check (2-5 characters, letters and hyphens)
    if len(lang_code) < 2 or len(lang_code) > 5:
        return False
    
    # Check for valid characters
    valid_chars = set('abcdefghijklmnopqrstuvwxyz-')
    return all(c in valid_chars for c in lang_code.lower())

# Health check function for direct Lambda testing
def health_check() -> Dict[str, Any]:
    """
    Perform a health check of the Lambda function and its dependencies.
    
    Returns:
        Health check results
    """
    
    health_status = {
        'status': 'healthy',
        'timestamp': datetime.utcnow().isoformat(),
        'checks': {}
    }
    
    try:
        # Check S3 access
        s3_client.head_bucket(Bucket=RESPONSE_BUCKET)
        health_status['checks']['s3_access'] = 'ok'
    except Exception as e:
        health_status['checks']['s3_access'] = f'error: {str(e)}'
        health_status['status'] = 'unhealthy'
    
    try:
        # Check AWS Translate access
        translate_client.list_languages()
        health_status['checks']['translate_access'] = 'ok'
    except Exception as e:
        health_status['checks']['translate_access'] = f'error: {str(e)}'
        health_status['status'] = 'unhealthy'
    
    return health_status

# Entry point for testing
if __name__ == "__main__":
    # Test function locally (this won't run in Lambda environment)
    print("FafaLingo Lambda Function")
    print("=========================")
    
    print("\nEnvironment Variables:")
    print(f"  RESPONSE_BUCKET: {RESPONSE_BUCKET}")
    print(f"  ENVIRONMENT: {ENVIRONMENT}")
    print(f"  PROJECT_NAME: {PROJECT_NAME}")
    print(f"  LOG_LEVEL: {log_level}")
    
    print("\nSample request format:")
    sample = create_sample_request(
        texts=["Hello, world!", "How are you today?"],
        source_lang="en",
        target_lang="es",
        metadata={"user": "test", "project": "fafalingo"}
    )
    print(json.dumps(sample, indent=2))
    
    print("\nHealth Check:")
    health = health_check()
    print(json.dumps(health, indent=2))
    
    print("\nFunction loaded successfully!")