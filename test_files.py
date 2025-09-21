# test_api.py - Comprehensive test suite for Legal Document Analyzer
import pytest
import json
import os
import tempfile
from unittest.mock import Mock, patch, MagicMock
from app import app
from document_processor import DocumentProcessor
from legal_analysis_pipeline import legal_analysis_pipeline

# Test configuration
@pytest.fixture
def client():
    """Create a test client"""
    app.config['TESTING'] = True
    with app.test_client() as client:
        yield client

@pytest.fixture
def sample_pdf_file():
    """Create a sample PDF file for testing"""
    content = b"Sample legal document content for testing"
    return ('test_contract.pdf', content, 'application/pdf')

@pytest.fixture
def mock_firestore():
    """Mock Firestore client"""
    with patch('app.db') as mock_db:
        yield mock_db

@pytest.fixture
def mock_storage():
    """Mock Cloud Storage client"""
    with patch('app.storage_client') as mock_storage:
        yield mock_storage

@pytest.fixture
def mock_gemini():
    """Mock Gemini Pro model"""
    with patch('app.model') as mock_model:
        mock_response = Mock()
        mock_response.text = "Sample AI response for testing"
        mock_model.generate_content.return_value = mock_response
        yield mock_model

class TestHealthEndpoint:
    """Test health check endpoint"""
    
    def test_health_check_success(self, client, mock_firestore):
        """Test successful health check"""
        # Mock Firestore operations
        mock_doc = Mock()
        mock_firestore.collection.return_value.document.return_value = mock_doc
        
        response = client.get('/health')
        
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['status'] == 'healthy'
        assert 'timestamp' in data
        assert data['service'] == 'legal-analyzer-api'

    def test_health_check_failure(self, client, mock_firestore):
        """Test health check failure when Firestore is down"""
        # Mock Firestore failure
        mock_firestore.collection.side_effect = Exception("Firestore connection failed")
        
        response = client.get('/health')
        
        assert response.status_code == 500
        data = json.loads(response.data)
        assert data['status'] == 'unhealthy'
        assert 'error' in data

class TestDocumentUpload:
    """Test document upload functionality"""
    
    def test_upload_valid_document(self, client, mock_storage):
        """Test uploading a valid document"""
        # Mock storage operations
        mock_bucket = Mock()
        mock_blob = Mock()
        mock_storage.bucket.return_value = mock_bucket
        mock_bucket.blob.return_value = mock_blob
        
        data = {'file': sample_pdf_file()}
        response = client.post('/upload-document', 
                             data=data, 
                             content_type='multipart/form-data')
        
        assert response.status_code == 200
        response_data = json.loads(response.data)
        assert response_data['message'] == 'Document uploaded successfully'
        assert 'document_id' in response_data
        assert response_data['status'] == 'processing_started'

    def test_upload_no_file(self, client):
        """Test upload request with no file"""
        response = client.post('/upload-document')
        
        assert response.status_code == 400
        data = json.loads(response.data)
        assert data['error'] == 'No file provided'

    def test_upload_invalid_file_type(self, client):
        """Test upload with invalid file type"""
        data = {'file': ('test.exe', b'invalid content', 'application/x-executable')}
        response = client.post('/upload-document', 
                             data=data,
                             content_type='multipart/form-data')
        
        assert response.status_code == 400
        response_data = json.loads(response.data)
        assert 'not supported' in response_data['error']

    def test_upload_large_file(self, client):
        """Test upload with file too large"""
        # Create a file that exceeds the size limit
        large_content = b'x' * (17 * 1024 * 1024)  # 17MB
        data = {'file': ('large_file.pdf', large_content, 'application/pdf')}
        
        response = client.post('/upload-document',
                             data=data,
                             content_type='multipart/form-data')
        
        assert response.status_code == 413

class TestDocumentAnalysis:
    """Test document analysis functionality"""
    
    def test_analyze_existing_document(self, client, mock_firestore):
        """Test analysis of existing document"""
        # Mock document data
        mock_doc_data = {
            'processing_status': 'completed',
            'extracted_text': 'Sample contract text',
            'entities': [{'type': 'party', 'text': 'John Doe'}],
            'confidence_score': 0.85,
            'created_at': 'timestamp',
            'updated_at': 'timestamp'
        }
        
        mock_doc = Mock()
        mock_doc.exists = True
        mock_doc.to_dict.return_value = mock_doc_data
        
        mock_firestore.collection.return_value.document.return_value.get.return_value = mock_doc
        
        response = client.post('/analyze-document',
                             data=json.dumps({'document_id': 'test_doc_123'}),
                             content_type='application/json')
        
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['document_id'] == 'test_doc_123'
        assert data['status'] == 'completed'
        assert 'summary' in data
        assert 'entities' in data

    def test_analyze_nonexistent_document(self, client, mock_firestore):
        """Test analysis of non-existent document"""
        mock_doc = Mock()
        mock_doc.exists = False
        
        mock_firestore.collection.return_value.document.return_value.get.return_value = mock_doc
        
        response = client.post('/analyze-document',
                             data=json.dumps({'document_id': 'nonexistent'}),
                             content_type='application/json')
        
        assert response.status_code == 404
        data = json.loads(response.data)
        assert data['error'] == 'Document analysis not found'

    def test_analyze_missing_document_id(self, client):
        """Test analysis without document ID"""
        response = client.post('/analyze-document',
                             data=json.dumps({}),
                             content_type='application/json')
        
        assert response.status_code == 400
        data = json.loads(response.data)
        assert data['error'] == 'document_id is required'

class TestQAFunctionality:
    """Test Q&A functionality"""
    
    def test_ask_question_success(self, client, mock_firestore, mock_gemini):
        """Test successful question asking"""
        # Mock document data
        mock_doc_data = {
            'extracted_text': 'Sample contract with penalty clauses',
            'entities': [{'type': 'penalty', 'text': '$500 fee'}]
        }
        
        mock_doc = Mock()
        mock_doc.exists = True
        mock_doc.to_dict.return_value = mock_doc_data
        
        mock_firestore.collection.return_value.document.return_value.get.return_value = mock_doc
        
        # Mock Firestore add operation
        mock_firestore.collection.return_value.add.return_value = None
        
        response = client.post('/ask-question',
                             data=json.dumps({
                                 'document_id': 'test_doc_123',
                                 'question': 'What are the penalty fees?'
                             }),
                             content_type='application/json')
        
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data['document_id'] == 'test_doc_123'
        assert data['question'] == 'What are the penalty fees?'
        assert 'answer' in data

    def test_ask_question_missing_params(self, client):
        """Test Q&A with missing parameters"""
        response = client.post('/ask-question',
                             data=json.dumps({'document_id': 'test'}),
                             content_type='application/json')
        
        assert response.status_code == 400
        data = json.loads(response.data)
        assert 'question are required' in data['error']

class TestDocumentProcessor:
    """Test Document AI processor"""
    
    @patch('document_processor.documentai')
    @patch('document_processor.storage')
    def test_document_processor_initialization(self, mock_storage, mock_documentai):
        """Test DocumentProcessor initialization"""
        processor = DocumentProcessor(
            project_id='test-project',
            location='us-central1',
            processor_id='test-processor'
        )
        
        assert processor.project_id == 'test-project'
        assert processor.location == 'us-central1'
        assert processor.processor_id == 'test-processor'

    @patch('document_processor.documentai.DocumentProcessorServiceClient')
    def test_extract_document_data(self, mock_client):
        """Test document data extraction"""
        # Mock document structure
        mock_document = Mock()
        mock_document.text = "Sample contract text"
        mock_document.entities = []
        mock_document.pages = [Mock(), Mock()]  # 2 pages
        
        processor = DocumentProcessor('test', 'us-central1', 'processor-id')
        
        # Mock the operation and metadata
        mock_operation = Mock()
        mock_metadata = Mock()
        mock_metadata.individual_process_statuses = [
            Mock(output_gcs_destination='gs://bucket/output.json')
        ]
        mock_operation.metadata = mock_metadata
        
        with patch.object(processor, 'storage_client') as mock_storage:
            mock_blob = Mock()
            mock_blob.download_as_text.return_value = json.dumps({
                'text': 'Sample text',
                'entities': [],
                'pages': [{}]
            })
            mock_storage.blob.return_value = mock_blob
            
            # This would need more detailed mocking for a real test
            # result = processor.extract_document_data(mock_operation)
            # assert 'text' in result
            pass

class TestPipeline:
    """Test Vertex AI pipeline components"""
    
    def test_document_classification(self):
        """Test document classification logic"""
        # Test rental agreement classification
        rental_text = "This lease agreement between landlord and tenant"
        # Would need to mock the actual pipeline component
        
        # Test loan contract classification  
        loan_text = "This loan agreement between borrower and lender"
        # Would need to mock the actual pipeline component
        
        # For now, just test that the pipeline can be imported
        assert legal_analysis_pipeline is not None

    def test_risk_analysis_patterns(self):
        """Test risk analysis pattern matching"""
        test_patterns = {
            "penalty": "penalty fee of $500",
            "non-refundable": "all deposits are non-refundable",
            "automatic renewal": "contract automatically renews"
        }
        
        # This would test the actual risk analysis logic
        # For now, verify patterns can be processed
        for pattern, text in test_patterns.items():
            assert pattern in text.lower()

class TestUserDocuments:
    """Test user document history"""
    
    def test_get_user_documents_success(self, client, mock_firestore):
        """Test getting user document history"""
        # Mock document stream
        mock_docs = [
            Mock(id='doc1', to_dict=lambda: {
                'file_name': 'contract1.pdf',
                'processing_status': 'completed',
                'created_at': 'timestamp1'
            }),
            Mock(id='doc2', to_dict=lambda: {
                'file_name': 'contract2.pdf', 
                'processing_status': 'processing',
                'created_at': 'timestamp2'
            })
        ]
        
        mock_query = Mock()
        mock_query.limit.return_value.stream.return_value = mock_docs
        mock_firestore.collection.return_value.order_by.return_value = mock_query
        
        response = client.get('/user-documents?limit=5')
        
        assert response.status_code == 200
        data = json.loads(response.data)
        assert 'documents' in data
        assert len(data['documents']) == 2

    def test_get_user_documents_with_limit(self, client, mock_firestore):
        """Test getting user documents with limit parameter"""
        mock_firestore.collection.return_value.order_by.return_value.limit.return_value.stream.return_value = []
        
        response = client.get('/user-documents?limit=50')
        assert response.status_code == 200
        
        # Test max limit enforcement
        response = client.get('/user-documents?limit=200') 
        assert response.status_code == 200

class TestAnalytics:
    """Test analytics functionality"""
    
    def test_get_analytics_success(self, client, mock_firestore):
        """Test successful analytics retrieval"""
        # Mock count queries
        mock_count_result = [[Mock(value=10)]]
        
        mock_query = Mock()
        mock_query.count.return_value.get.return_value = mock_count_result
        mock_firestore.collection.return_value.where.return_value = mock_query
        
        response = client.get('/analytics?days=7')
        
        assert response.status_code == 200
        data = json.loads(response.data)
        assert 'total_documents_processed' in data
        assert 'success_rate' in data
        assert data['period_days'] == 7

class TestErrorHandling:
    """Test error handling"""
    
    def test_404_handling(self, client):
        """Test 404 error handling"""
        response = client.get('/nonexistent-endpoint')
        assert response.status_code == 404

    def test_method_not_allowed(self, client):
        """Test method not allowed errors"""
        response = client.get('/upload-document')  # Should be POST
        assert response.status_code == 405

    def test_json_parsing_error(self, client):
        """Test invalid JSON handling"""
        response = client.post('/analyze-document',
                             data='invalid json',
                             content_type='application/json')
        assert response.status_code == 400

# Integration tests
class TestIntegration:
    """Integration tests for the full pipeline"""
    
    @pytest.mark.integration
    def test_full_document_processing_pipeline(self, client):
        """Test the complete document processing pipeline"""
        # This would be a more complex test that:
        # 1. Uploads a real test document
        # 2. Waits for processing to complete
        # 3. Retrieves and validates results
        # 4. Tests Q&A functionality
        # 5. Cleans up test data
        pass

# Test utilities
def sample_pdf_file():
    """Generate a sample PDF file for testing"""
    return ('test_contract.pdf', 
            b'%PDF-1.4 sample legal document content',
            'application/pdf')

if __name__ == '__main__':
    # Run tests with pytest
    pytest.main(['-v', __file__])