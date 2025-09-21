# main.py (Cloud Function)
import functions_framework
from google.cloud import firestore
from google.cloud import storage
from google.cloud import aiplatform
import json
import logging
import os
from datetime import datetime

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize clients
db = firestore.Client()
storage_client = storage.Client()

# Configuration
PROJECT_ID = os.environ.get('GCP_PROJECT', 'your-project-id')
LOCATION = os.environ.get('LOCATION', 'us-central1')
PROCESSOR_ID = os.environ.get('PROCESSOR_ID', 'your-processor-id')

@functions_framework.cloud_event
def process_legal_document(cloud_event):
    """
    Triggered when a document is uploaded to Cloud Storage.
    Orchestrates the complete document processing pipeline.
    """
    
    # Get file information from the cloud event
    file_data = cloud_event.data
    bucket_name = file_data['bucket']
    file_name = file_data['name']
    content_type = file_data.get('contentType', 'application/pdf')
    
    logger.info(f"Processing document: gs://{bucket_name}/{file_name}")
    
    # Skip processing if it's not a legal document
    if not _is_legal_document(file_name, content_type):
        logger.info(f"Skipping non-legal document: {file_name}")
        return
    
    try:
        # Create document analysis record
        doc_id = _generate_document_id(file_name)
        analysis_doc = {
            "document_id": doc_id,
            "original_file": f"gs://{bucket_name}/{file_name}",
            "file_name": file_name,
            "content_type": content_type,
            "processing_status": "started",
            "created_at": firestore.SERVER_TIMESTAMP,
            "updated_at": firestore.SERVER_TIMESTAMP
        }
        
        # Save initial record to Firestore
        doc_ref = db.collection('document_analyses').document(doc_id)
        doc_ref.set(analysis_doc)
        
        # Step 1: Process document with Document AI
        logger.info(f"Step 1: Processing document with Document AI")
        document_data = _process_with_document_ai(bucket_name, file_name)
        
        # Update status
        doc_ref.update({
            "processing_status": "document_ai_completed",
            "extracted_text_length": len(document_data.get("text", "")),
            "entities_count": len(document_data.get("entities", [])),
            "updated_at": firestore.SERVER_TIMESTAMP
        })
        
        # Step 2: Run Vertex AI pipeline for analysis
        logger.info(f"Step 2: Running Vertex AI analysis pipeline")
        pipeline_job = _run_analysis_pipeline(document_data["text"], doc_id)
        
        # Update with pipeline information
        doc_ref.update({
            "processing_status": "ai_analysis_started",
            "pipeline_job_id": pipeline_job.resource_name if pipeline_job else None,
            "updated_at": firestore.SERVER_TIMESTAMP
        })
        
        # Step 3: Store extracted data
        logger.info(f"Step 3: Storing extracted document data")
        doc_ref.update({
            "extracted_text": document_data.get("text", "")[:5000],  # First 5000 chars
            "entities": document_data.get("entities", [])[:20],  # First 20 entities
            "tables": document_data.get("tables", []),
            "confidence_score": document_data.get("confidence", 0.0),
            "processing_status": "completed" if not pipeline_job else "ai_analysis_running",
            "updated_at": firestore.SERVER_TIMESTAMP
        })
        
        logger.info(f"Document processing completed successfully for {doc_id}")
        
    except Exception as e:
        logger.error(f"Error processing document {file_name}: {str(e)}")
        
        # Log error to Firestore
        error_doc = {
            "file": f"gs://{bucket_name}/{file_name}",
            "error_message": str(e),
            "error_type": type(e).__name__,
            "timestamp": firestore.SERVER_TIMESTAMP
        }
        
        db.collection('processing_errors').add(error_doc)
        
        # Update document status if doc_id exists
        try:
            if 'doc_id' in locals():
                db.collection('document_analyses').document(doc_id).update({
                    "processing_status": "failed",
                    "error_message": str(e),
                    "updated_at": firestore.SERVER_TIMESTAMP
                })
        except:
            pass  # Don't fail on cleanup

def _is_legal_document(file_name, content_type):
    """Check if the uploaded file is a legal document"""
    
    # Check file extension
    legal_extensions = ['.pdf', '.doc', '.docx', '.txt']
    if not any(file_name.lower().endswith(ext) for ext in legal_extensions):
        return False
    
    # Check content type
    legal_content_types = [
        'application/pdf',
        'application/msword',
        'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
        'text/plain'
    ]
    
    return content_type in legal_content_types

def _generate_document_id(file_name):
    """Generate a unique document ID"""
    # Remove extension and special characters
    base_name = os.path.splitext(file_name)[0]
    base_name = base_name.replace('/', '_').replace(' ', '_')
    
    # Add timestamp for uniqueness
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    
    return f"{base_name}_{timestamp}"

def _process_with_document_ai(bucket_name, file_name):
    """Process document using Document AI"""
    
    try:
        from document_processor import DocumentProcessor
        
        processor = DocumentProcessor(
            project_id=PROJECT_ID,
            location=LOCATION,
            processor_id=PROCESSOR_ID
        )
        
        gcs_uri = f"gs://{bucket_name}/{file_name}"
        document_data = processor.process_document(gcs_uri)
        
        return document_data
        
    except Exception as e:
        logger.error(f"Document AI processing failed: {str(e)}")
        
        # Return minimal data structure to allow pipeline to continue
        return {
            "text": "",
            "entities": [],
            "tables": [],
            "confidence": 0.0,
            "error": str(e)
        }

def _run_analysis_pipeline(document_text, doc_id):
    """Run the Vertex AI analysis pipeline"""
    
    if not document_text or len(document_text.strip()) < 100:
        logger.warning(f"Document text too short for analysis: {doc_id}")
        return None
    
    try:
        from legal_analysis_pipeline import run_legal_pipeline
        
        # Run the pipeline
        pipeline_job = run_legal_pipeline(document_text)
        
        # Store pipeline job reference for later retrieval
        if pipeline_job:
            db.collection('pipeline_jobs').document(doc_id).set({
                "document_id": doc_id,
                "job_resource_name": pipeline_job.resource_name,
                "status": "running",
                "created_at": firestore.SERVER_TIMESTAMP
            })
        
        return pipeline_job
        
    except Exception as e:
        logger.error(f"Pipeline execution failed for {doc_id}: {str(e)}")
        return None

@functions_framework.http
def check_pipeline_status(request):
    """HTTP endpoint to check pipeline status and update results"""
    
    request_json = request.get_json(silent=True)
    
    if not request_json or 'document_id' not in request_json:
        return {'error': 'document_id is required'}, 400
    
    doc_id = request_json['document_id']
    
    try:
        # Get pipeline job info
        pipeline_doc = db.collection('pipeline_jobs').document(doc_id).get()
        
        if not pipeline_doc.exists:
            return {'error': 'Pipeline job not found'}, 404
        
        job_info = pipeline_doc.to_dict()
        job_resource_name = job_info['job_resource_name']
        
        # Check pipeline status
        job = aiplatform.PipelineJob.get(job_resource_name)
        
        if job.state == aiplatform.gapic.PipelineState.PIPELINE_STATE_SUCCEEDED:
            # Pipeline completed, extract results
            _extract_pipeline_results(doc_id, job)
            
            # Update document status
            db.collection('document_analyses').document(doc_id).update({
                "processing_status": "completed",
                "updated_at": firestore.SERVER_TIMESTAMP
            })
            
            return {'status': 'completed', 'document_id': doc_id}
            
        elif job.state == aiplatform.gapic.PipelineState.PIPELINE_STATE_FAILED:
            # Pipeline failed
            db.collection('document_analyses').document(doc_id).update({
                "processing_status": "failed",
                "error_message": "AI analysis pipeline failed",
                "updated_at": firestore.SERVER_TIMESTAMP
            })
            
            return {'status': 'failed', 'document_id': doc_id}
        
        else:
            return {'status': 'running', 'document_id': doc_id}
    
    except Exception as e:
        logger.error(f"Error checking pipeline status: {str(e)}")
        return {'error': str(e)}, 500

def _extract_pipeline_results(doc_id, pipeline_job):
    """Extract and store results from completed pipeline"""
    
    try:
        # Get pipeline task details
        task_details = pipeline_job.task_details
        
        # Extract results from pipeline artifacts
        # This is a simplified version - actual implementation would parse
        # the pipeline artifacts more thoroughly
        
        results = {
            "analysis_completed": True,
            "pipeline_job_id": pipeline_job.resource_name,
            "completion_time": firestore.SERVER_TIMESTAMP
        }
        
        # Update document analysis with results
        db.collection('document_analyses').document(doc_id).update(results)
        
        logger.info(f"Pipeline results extracted for document {doc_id}")
        
    except Exception as e:
        logger.error(f"Failed to extract pipeline results: {str(e)}")

# Additional utility functions for monitoring and maintenance

@functions_framework.http
def cleanup_old_documents(request):
    """HTTP endpoint to clean up old processed documents"""
    
    try:
        # Delete documents older than 30 days
        cutoff_date = datetime.now().timestamp() - (30 * 24 * 60 * 60)
        
        old_docs = db.collection('document_analyses').where(
            'created_at', '<', cutoff_date
        ).limit(100).stream()
        
        deleted_count = 0
        for doc in old_docs:
            doc.reference.delete()
            deleted_count += 1
        
        return {'message': f'Cleaned up {deleted_count} old documents'}
        
    except Exception as e:
        logger.error(f"Cleanup failed: {str(e)}")
        return {'error': str(e)}, 500

@functions_framework.http  
def health_check(request):
    """Health check endpoint"""
    
    try:
        # Test Firestore connection
        test_doc = db.collection('health_checks').document('test')
        test_doc.set({'timestamp': firestore.SERVER_TIMESTAMP})
        
        return {'status': 'healthy', 'timestamp': datetime.now().isoformat()}
        
    except Exception as e:
        return {'status': 'unhealthy', 'error': str(e)}, 500