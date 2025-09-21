# document_processor.py
from google.cloud import documentai_v1 as documentai
from google.cloud import storage
import json
import logging

class DocumentProcessor:
    def __init__(self, project_id, location, processor_id):
        self.project_id = project_id
        self.location = location
        self.processor_id = processor_id
        self.client = documentai.DocumentProcessorServiceClient()
        self.storage_client = storage.Client()
        self.logger = logging.getLogger(__name__)

    def process_document(self, gcs_uri, mime_type="application/pdf"):
        """Process document using Document AI"""
        
        try:
            # Configure the process request
            name = self.client.processor_path(
                self.project_id, self.location, self.processor_id
            )
            
            # Read document from Cloud Storage
            gcs_document = documentai.GcsDocument(
                gcs_uri=gcs_uri, mime_type=mime_type
            )
            
            # Configure input source
            gcs_documents = documentai.GcsDocuments(documents=[gcs_document])
            input_config = documentai.BatchDocumentsInputConfig(gcs_documents=gcs_documents)
            
            # Configure output destination  
            output_config = documentai.DocumentOutputConfig(
                gcs_output_config=documentai.GcsOutputConfig(
                    gcs_uri=f"gs://{self.project_id}-processed-docs/"
                )
            )
            
            # Process the document
            request = documentai.BatchProcessRequest(
                name=name,
                input_documents=input_config,
                document_output_config=output_config,
            )
            
            operation = self.client.batch_process_documents(request=request)
            operation.result(timeout=300)
            
            return self.extract_document_data(operation)
            
        except Exception as e:
            self.logger.error(f"Document processing failed: {str(e)}")
            raise
    
    def extract_document_data(self, operation):
        """Extract structured data from processed document"""
        
        try:
            # Get the output location from operation metadata
            metadata = documentai.BatchProcessMetadata(operation.metadata)
            output_gcs_uri = metadata.individual_process_statuses[0].output_gcs_destination
            
            # Download processed document
            blob = self.storage_client.blob(output_gcs_uri)
            document_json = blob.download_as_text()
            document = documentai.Document.from_json(document_json)
            
            # Extract text and entities
            extracted_data = {
                "text": document.text,
                "entities": [],
                "tables": [],
                "pages": len(document.pages),
                "confidence": 0.0
            }
            
            # Extract entities (parties, dates, amounts)
            for entity in document.entities:
                extracted_data["entities"].append({
                    "type": entity.type_,
                    "text": entity.text_anchor.content if entity.text_anchor else "",
                    "confidence": entity.confidence,
                    "page_refs": [
                        page_ref.page for page_ref in entity.page_anchor.page_refs
                    ] if entity.page_anchor else []
                })
            
            # Extract tables
            for page in document.pages:
                for table in page.tables:
                    table_data = {
                        "headers": [],
                        "rows": [],
                        "page": page.page_number
                    }
                    
                    # Extract table headers and rows
                    for row in table.header_rows:
                        header_row = []
                        for cell in row.cells:
                            header_row.append(cell.layout.text_anchor.content)
                        table_data["headers"].append(header_row)
                    
                    for row in table.body_rows:
                        body_row = []
                        for cell in row.cells:
                            body_row.append(cell.layout.text_anchor.content)
                        table_data["rows"].append(body_row)
                    
                    extracted_data["tables"].append(table_data)
            
            # Calculate overall confidence
            if extracted_data["entities"]:
                avg_confidence = sum(e["confidence"] for e in extracted_data["entities"]) / len(extracted_data["entities"])
                extracted_data["confidence"] = avg_confidence
            
            return extracted_data
            
        except Exception as e:
            self.logger.error(f"Data extraction failed: {str(e)}")
            raise
    
    def process_single_document(self, file_content, mime_type="application/pdf"):
        """Process a single document from memory"""
        
        try:
            name = self.client.processor_path(
                self.project_id, self.location, self.processor_id
            )
            
            # Create document from raw content
            raw_document = documentai.RawDocument(
                content=file_content, mime_type=mime_type
            )
            
            # Process request
            request = documentai.ProcessRequest(
                name=name, raw_document=raw_document
            )
            
            result = self.client.process_document(request=request)
            document = result.document
            
            # Extract data similar to batch processing
            extracted_data = {
                "text": document.text,
                "entities": [],
                "tables": [],
                "pages": len(document.pages),
                "confidence": 0.0
            }
            
            # Extract entities
            for entity in document.entities:
                extracted_data["entities"].append({
                    "type": entity.type_,
                    "text": entity.mention_text,
                    "confidence": entity.confidence
                })
            
            return extracted_data
            
        except Exception as e:
            self.logger.error(f"Single document processing failed: {str(e)}")
            raise