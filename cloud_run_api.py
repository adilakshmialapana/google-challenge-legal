# app.py (Cloud Run API Service)
from flask import Flask, request, jsonify, cors
from flask_cors import CORS
from google.cloud import firestore
from google.cloud import storage
from google.cloud import aiplatform
import vertexai.generative_models as genai
import json
import logging
import os
from datetime import datetime, timedelta
from werkzeug.exceptions import RequestEntityTooLarge

# Initialize Flask app
app = Flask(__name__)
CORS(app)  # Enable CORS for all routes

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize Google Cloud clients
db = firestore.Client()
storage_client = storage.Client()

# Configuration
PROJECT_ID = os.environ.get('GCP_PROJECT', 'your-project-id')
LOCATION = os.environ.get('LOCATION', 'us-central1')

# Initialize Gemini Pro
genai.init(project=PROJECT_ID, location=LOCATION)
model = genai.GenerativeModel('gemini-pro')

# File upload configuration
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

@app.errorhandler(RequestEntityTooLarge)
def handle_file_too_large(e):
    return jsonify({'error': 'File too large. Maximum size is 16MB'}), 413

@app.errorhandler(Exception)
def handle_exception(e):
    logger.error(f"Unhandled exception: {str(e)}")
    return jsonify({'error': 'Internal server error'}), 500

# Health check endpoint
@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    try:
        # Test Firestore connection
        test_doc = db.collection('health_checks').document('api_test')
        test_doc.set({'timestamp': firestore.SERVER_TIMESTAMP})
        
        return jsonify({
            'status': 'healthy',
            'timestamp': datetime.now().isoformat(),
            'service': 'legal-analyzer-api'
        })
    except Exception as e:
        return jsonify({
            'status': 'unhealthy', 
            'error': str(e)
        }), 500

# Document upload endpoint
@app.route('/upload-document', methods=['POST'])
def upload_document():
    """Upload and trigger processing of legal document"""
    
    try:
        if 'file' not in request.files:
            return jsonify({'error': 'No file provided'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400
        
        # Validate file type
        allowed_extensions = {'.pdf', '.doc', '.docx', '.txt'}
        file_extension = os.path.splitext(file.filename)[1].lower()
        
        if file_extension not in allowed_extensions:
            return jsonify({'error': f'File type {file_extension} not supported'}), 400
        
        # Generate unique filename
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        unique_filename = f"{timestamp}_{file.filename}"
        
        # Upload to Cloud Storage (this will trigger the Cloud Function)
        bucket_name = f"{PROJECT_ID}-legal-documents"
        bucket = storage_client.bucket(bucket_name)
        blob = bucket.blob(unique_filename)
        
        blob.upload_from_file(
            file.stream,
            content_type=file.content_type or 'application/pdf'
        )
        
        # Generate document ID
        doc_id = unique_filename.replace('.', '_').replace('/', '_')
        
        return jsonify({
            'message': 'Document uploaded successfully',
            'document_id': doc_id,
            'filename': unique_filename,
            'status': 'processing_started'
        })
        
    except Exception as e:
        logger.error(f"Document upload failed: {str(e)}")
        return jsonify({'error': f'Upload failed: {str(e)}'}), 500

# Get document analysis results
@app.route('/analyze-document', methods=['POST'])
def analyze_document():
    """Get analysis results for a document"""
    
    try:
        data = request.get_json()
        if not data or 'document_id' not in data:
            return jsonify({'error': 'document_id is required'}), 400
        
        document_id = data['document_id']
        
        # Get analysis from Firestore
        doc_ref = db.collection('document_analyses').document(document_id)
        doc = doc_ref.get()
        
        if not doc.exists:
            return jsonify({'error': 'Document analysis not found'}), 404
        
        analysis_data = doc.to_dict()
        
        # Format response
        response = {
            'document_id': document_id,
            'status': analysis_data.get('processing_status', 'unknown'),
            'summary': _generate_summary(analysis_data),
            'entities': analysis_data.get('entities', [])[:10],  # Limit to 10 entities
            'risk_factors': _extract_risks(analysis_data),
            'confidence_score': analysis_data.get('confidence_score', 0.0),
            'created_at': analysis_data.get('created_at'),
            'updated_at': analysis_data.get('updated_at')
        }
        
        # Add detailed analysis if available
        if analysis_data.get('processing_status') == 'completed':
            response['detailed_analysis'] = _get_detailed_analysis(document_id)
        
        return jsonify(response)
        
    except Exception as e:
        logger.error(f"Analysis retrieval failed: {str(e)}")
        return jsonify({'error': str(e)}), 500

# Q&A endpoint
@app.route('/ask-question', methods=['POST'])
def ask_question():
    """Answer questions about a specific document"""
    
    try:
        data = request.get_json()
        document_id = data.get('document_id')
        question = data.get('question')
        
        if not document_id or not question:
            return jsonify({'error': 'document_id and question are required'}), 400
        
        # Get document analysis
        doc_ref = db.collection('document_analyses').document(document_id)
        doc = doc_ref.get()
        
        if not doc.exists:
            return jsonify({'error': 'Document not found'}), 404
        
        doc_data = doc.to_dict()
        
        # Create context-aware prompt for Gemini Pro
        context = _build_qa_context(doc_data, question)
        
        # Generate response using Gemini Pro
        response = model.generate_content(context)
        answer = response.text
        
        # Store Q&A for learning and analytics
        qa_record = {
            'document_id': document_id,
            'question': question,
            'answer': answer,
            'timestamp': firestore.SERVER_TIMESTAMP,
            'confidence': getattr(response, 'confidence', 0.0)
        }
        
        db.collection('document_qas').add(qa_record)
        
        return jsonify({
            'document_id': document_id,
            'question': question,
            'answer': answer,
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Q&A failed: {str(e)}")
        return jsonify({'error': f'Question processing failed: {str(e)}'}), 500

# Compare documents endpoint
@app.route('/compare-documents', methods=['POST'])
def compare_documents():
    """Compare two documents for differences"""
    
    try:
        data = request.get_json()
        doc_id_1 = data.get('document_id_1')
        doc_id_2 = data.get('document_id_2')
        
        if not doc_id_1 or not doc_id_2:
            return jsonify({'error': 'Both document_id_1 and document_id_2 are required'}), 400
        
        # Get both documents
        doc1_ref = db.collection('document_analyses').document(doc_id_1)
        doc2_ref = db.collection('document_analyses').document(doc_id_2)
        
        doc1 = doc1_ref.get()
        doc2 = doc2_ref.get()
        
        if not doc1.exists or not doc2.exists:
            return jsonify({'error': 'One or both documents not found'}), 404
        
        doc1_data = doc1.to_dict()
        doc2_data = doc2.to_dict()
        
        # Generate comparison using AI
        comparison = _compare_documents_ai(doc1_data, doc2_data)
        
        return jsonify({
            'document_1': doc_id_1,
            'document_2': doc_id_2,
            'comparison': comparison,
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Document comparison failed: {str(e)}")
        return jsonify({'error': str(e)}), 500

# Get user's document history
@app.route('/user-documents', methods=['GET'])
def get_user_documents():
    """Get list of user's analyzed documents"""
    
    try:
        # In a real implementation, you'd filter by user ID
        # For now, getting recent documents
        
        limit = request.args.get('limit', 10, type=int)
        limit = min(limit, 100)  # Cap at 100
        
        docs = db.collection('document_analyses')\
                .order_by('created_at', direction=firestore.Query.DESCENDING)\
                .limit(limit)\
                .stream()
        
        documents = []
        for doc in docs:
            doc_data = doc.to_dict()
            documents.append({
                'document_id': doc.id,
                'filename': doc_data.get('file_name', 'Unknown'),
                'status': doc_data.get('processing_status', 'unknown'),
                'created_at': doc_data.get('created_at'),
                'summary': _generate_summary(doc_data)[:200] + '...' if _generate_summary(doc_data) else None
            })
        
        return jsonify({
            'documents': documents,
            'count': len(documents)
        })
        
    except Exception as e:
        logger.error(f"Failed to get user documents: {str(e)}")
        return jsonify({'error': str(e)}), 500

# Analytics endpoint
@app.route('/analytics', methods=['GET'])
def get_analytics():
    """Get system analytics and statistics"""
    
    try:
        # Get date range (default to last 30 days)
        days = request.args.get('days', 30, type=int)
        start_date = datetime.now() - timedelta(days=days)
        
        # Query analytics data
        total_docs = db.collection('document_analyses')\
                      .where('created_at', '>=', start_date)\
                      .count().get()
        
        completed_docs = db.collection('document_analyses')\
                          .where('created_at', '>=', start_date)\
                          .where('processing_status', '==', 'completed')\
                          .count().get()
        
        total_questions = db.collection('document_qas')\
                           .where('timestamp', '>=', start_date)\
                           .count().get()
        
        return jsonify({
            'period_days': days,
            'total_documents_processed': total_docs[0][0].value,
            'completed_analyses': completed_docs[0][0].value,
            'total_questions_asked': total_questions[0][0].value,
            'success_rate': (completed_docs[0][0].value / max(total_docs[0][0].value, 1)) * 100,
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        logger.error(f"Analytics query failed: {str(e)}")
        return jsonify({'error': str(e)}), 500

# Helper functions
def _generate_summary(analysis_data):
    """Generate document summary using AI or rules"""
    
    extracted_text = analysis_data.get('extracted_text', '')
    entities = analysis_data.get('entities', [])
    
    if not extracted_text:
        return "Document processing incomplete"
    
    # Use Gemini Pro for summary if text is available
    try:
        prompt = f"""
        Summarize this legal document in 2-3 sentences for a general audience:
        
        Document text (first 1000 characters): {extracted_text[:1000]}
        Key entities: {entities[:5] if entities else 'None found'}
        
        Provide a clear, concise summary highlighting the main purpose and key parties.
        """
        
        response = model.generate_content(prompt)
        return response.text
        
    except Exception as e:
        logger.warning(f"AI summary failed, using fallback: {str(e)}")
        
        # Fallback to rule-based summary
        doc_type = "legal document"
        if any("rent" in str(e).lower() for e in entities):
            doc_type = "rental agreement"
        elif any("loan" in str(e).lower() for e in entities):
            doc_type = "loan contract"
        
        return f"This appears to be a {doc_type}. Analysis contains {len(entities)} identified entities."

def _extract_risks(analysis_data):
    """Extract and format risk factors from analysis"""
    
    entities = analysis_data.get('entities', [])
    extracted_text = analysis_data.get('extracted_text', '').lower()
    
    risks = []
    risk_keywords = {
        'penalty': 'Penalty clauses found',
        'forfeit': 'Forfeiture terms present', 
        'liable': 'Liability provisions',
        'breach': 'Breach conditions specified',
        'non-refundable': 'Non-refundable terms',
        'waive': 'Rights waiver clauses'
    }
    
    for keyword, description in risk_keywords.items():
        if keyword in extracted_text:
            risks.append({
                'type': keyword,
                'description': description,
                'severity': 'high' if keyword in ['penalty', 'forfeit', 'liable'] else 'medium'
            })
    
    return risks[:5]  # Limit to top 5 risks

def _get_detailed_analysis(document_id):
    """Get detailed analysis results if available"""
    
    try:
        # Check for pipeline results or detailed analysis
        pipeline_doc = db.collection('pipeline_jobs').document(document_id).get()
        
        if pipeline_doc.exists:
            return {
                'pipeline_completed': True,
                'analysis_type': 'ai_powered',
                'processing_time': 'varies'
            }
        
        return {
            'analysis_type': 'basic',
            'pipeline_completed': False
        }
        
    except Exception:
        return {'analysis_type': 'basic'}

def _build_qa_context(doc_data, question):
    """Build context for Q&A prompt"""
    
    extracted_text = doc_data.get('extracted_text', '')
    entities = doc_data.get('entities', [])
    
    context = f"""
    You are an expert legal assistant helping users understand their legal documents.
    
    Document Information:
    - Status: {doc_data.get('processing_status', 'unknown')}
    - Text excerpt: {extracted_text[:1500] if extracted_text else 'No text available'}
    - Key entities found: {entities[:8] if entities else 'None'}
    
    User Question: {question}
    
    Please provide a helpful, accurate answer based on this specific document.
    - Be specific and cite parts of the document when possible
    - Explain legal terms in simple language
    - If the document doesn't contain enough information to answer, say so
    - Do not provide general legal advice, focus on this specific document
    
    Answer:
    """
    
    return context

def _compare_documents_ai(doc1_data, doc2_data):
    """Use AI to compare two documents"""
    
    try:
        doc1_text = doc1_data.get('extracted_text', '')[:1000]
        doc2_text = doc2_data.get('extracted_text', '')[:1000]
        
        prompt = f"""
        Compare these two legal documents and highlight key differences:
        
        Document 1: {doc1_text}
        
        Document 2: {doc2_text}
        
        Please identify:
        1. Main differences in terms and conditions
        2. Different parties or entities involved
        3. Varying financial terms or obligations
        4. Different risk levels or concerning clauses
        
        Provide a concise comparison in bullet points.
        """
        
        response = model.generate_content(prompt)
        return response.text
        
    except Exception as e:
        logger.error(f"AI comparison failed: {str(e)}")
        return "Comparison temporarily unavailable due to processing error."

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 8080))
    app.run(debug=False, host='0.0.0.0', port=port)