# legal_analysis_pipeline.py
from google.cloud import aiplatform
from kfp.v2 import dsl
from kfp.v2.dsl import component, Input, Output, Artifact, Dataset
import json
import re
from typing import Dict, List

# Initialize Vertex AI
aiplatform.init(project="your-project-id", location="us-central1")

@component(
    base_image="python:3.9",
    packages_to_install=["google-cloud-aiplatform", "pandas", "scikit-learn"]
)
def classify_document(
    document_text: str,
    classified_type: Output[str]
):
    """Classify legal document type using AutoML or custom model"""
    from google.cloud import aiplatform
    import re
    
    # Simple rule-based classification for demo
    # In production, use trained AutoML model
    text_lower = document_text.lower()
    
    if any(term in text_lower for term in ['lease', 'tenant', 'landlord', 'rent']):
        doc_type = "rental_agreement"
    elif any(term in text_lower for term in ['loan', 'borrower', 'lender', 'interest']):
        doc_type = "loan_contract"
    elif any(term in text_lower for term in ['terms of service', 'privacy policy', 'user agreement']):
        doc_type = "terms_of_service"
    elif any(term in text_lower for term in ['employment', 'employee', 'employer', 'salary']):
        doc_type = "employment_contract"
    else:
        doc_type = "general_contract"
    
    # Save classification result
    with open(classified_type.path, 'w') as f:
        f.write(doc_type)
    
    print(f"Document classified as: {doc_type}")
    return doc_type

@component(
    base_image="python:3.9",
    packages_to_install=["google-cloud-aiplatform", "pandas"]
)
def extract_legal_entities(
    document_text: str,
    entities: Output[Dataset]
):
    """Extract legal entities from document"""
    import re
    import json
    import pandas as pd
    
    # Define patterns for legal entities
    entity_patterns = {
        'party_names': r'\b[A-Z][a-z]+ [A-Z][a-z]+\b',
        'dates': r'\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b|\b\w+ \d{1,2}, \d{4}\b',
        'monetary_amounts': r'\$[\d,]+\.?\d*',
        'addresses': r'\d+\s+[A-Za-z\s]+(?:Street|St|Avenue|Ave|Road|Rd|Drive|Dr|Lane|Ln)',
        'legal_terms': r'\b(?:indemnification|liability|breach|default|termination|amendment)\b'
    }
    
    extracted_entities = []
    
    for entity_type, pattern in entity_patterns.items():
        matches = re.findall(pattern, document_text, re.IGNORECASE)
        for match in matches:
            extracted_entities.append({
                'type': entity_type,
                'text': match,
                'confidence': 0.8  # Mock confidence
            })
    
    # Save entities as dataset
    df = pd.DataFrame(extracted_entities)
    df.to_csv(entities.path, index=False)
    
    print(f"Extracted {len(extracted_entities)} entities")
    return extracted_entities

@component(
    base_image="python:3.9",
    packages_to_install=["google-cloud-aiplatform"]
)
def analyze_risk(
    document_text: str,
    document_type: str,
    risk_assessment: Output[Dataset]
):
    """Analyze legal document for risks"""
    import re
    import json
    import pandas as pd
    
    # Define risk patterns for different document types
    risk_patterns = {
        "rental_agreement": {
            r"non-refundable": {"level": "high", "description": "Non-refundable fees"},
            r"penalty.*\$\d+": {"level": "high", "description": "Monetary penalties"},
            r"automatic.*renewal": {"level": "medium", "description": "Automatic renewal clause"},
            r"waive.*rights": {"level": "high", "description": "Rights waiver"},
            r"liquidated.*damages": {"level": "high", "description": "Liquidated damages clause"}
        },
        "loan_contract": {
            r"variable.*rate": {"level": "medium", "description": "Variable interest rate"},
            r"prepayment.*penalty": {"level": "high", "description": "Prepayment penalties"},
            r"personal.*guarantee": {"level": "high", "description": "Personal guarantee required"},
            r"acceleration.*clause": {"level": "high", "description": "Loan acceleration clause"},
            r"cross.*default": {"level": "high", "description": "Cross-default provision"}
        },
        "terms_of_service": {
            r"binding.*arbitration": {"level": "medium", "description": "Mandatory arbitration"},
            r"waive.*class.*action": {"level": "high", "description": "Class action waiver"},
            r"unlimited.*liability": {"level": "high", "description": "Unlimited liability"},
            r"terminate.*without.*notice": {"level": "medium", "description": "Termination without notice"}
        }
    }
    
    risks = []
    patterns = risk_patterns.get(document_type, {})
    
    for pattern, risk_info in patterns.items():
        matches = re.findall(pattern, document_text, re.IGNORECASE)
        if matches:
            for match in matches:
                risks.append({
                    "pattern": pattern,
                    "match": match,
                    "risk_level": risk_info["level"],
                    "description": risk_info["description"],
                    "severity_score": 3 if risk_info["level"] == "high" else 2
                })
    
    # Calculate overall risk score
    total_risk_score = sum(risk["severity_score"] for risk in risks)
    
    risk_data = {
        "risks": risks, 
        "total_risk_score": total_risk_score,
        "risk_category": "high" if total_risk_score > 6 else "medium" if total_risk_score > 3 else "low"
    }
    
    # Save as dataset
    df = pd.DataFrame(risks)
    df.to_csv(risk_assessment.path, index=False)
    
    print(f"Identified {len(risks)} risk factors with total score: {total_risk_score}")
    return risk_data

@component(
    base_image="python:3.9",
    packages_to_install=["google-cloud-aiplatform"]
)
def simplify_legal_text(
    document_text: str,
    document_type: str,
    risk_data: str,
    simplified_text: Output[Artifact]
):
    """Simplify legal text using Gemini Pro"""
    from google.cloud import aiplatform
    import vertexai.generative_models as genai
    
    # Initialize Gemini Pro
    genai.init(project="your-project-id", location="us-central1")
    model = genai.GenerativeModel('gemini-pro')
    
    # Create comprehensive prompt for legal simplification
    prompt = f"""
    You are an expert legal document simplifier. Your task is to translate complex legal language 
    into clear, simple English that anyone can understand.
    
    Document Type: {document_type}
    Original Legal Text (first 2000 characters):
    {document_text[:2000]}
    
    Risk Information: {risk_data}
    
    Please provide a simplified explanation that includes:
    
    1. DOCUMENT SUMMARY (2-3 sentences explaining what this document is)
    
    2. KEY PARTIES (Who is involved and their roles)
    
    3. MAIN OBLIGATIONS (What each party must do, in simple terms)
    
    4. IMPORTANT TERMS (Key dates, amounts, conditions explained simply)
    
    5. RISKS & CONCERNS (Highlighted potential problems or unfavorable terms)
    
    6. PLAIN ENGLISH TRANSLATION (Simplified version of complex clauses)
    
    Guidelines:
    - Use 8th-grade reading level language
    - Explain legal jargon in parentheses
    - Use bullet points for clarity
    - Highlight concerning clauses
    - Be accurate but accessible
    - Include specific examples where helpful
    
    Simplified Explanation:
    """
    
    try:
        # Generate simplified explanation
        response = model.generate_content(prompt)
        simplified = response.text
        
        # Add document metadata
        full_response = {
            "document_type": document_type,
            "simplified_explanation": simplified,
            "original_length": len(document_text),
            "simplified_length": len(simplified),
            "readability_improvement": "Improved to 8th grade level",
            "timestamp": "2024-01-01"  # In real implementation, use actual timestamp
        }
        
        # Save simplified text
        with open(simplified_text.path, 'w') as f:
            json.dump(full_response, f, indent=2)
        
        print("Legal text successfully simplified")
        return simplified
        
    except Exception as e:
        print(f"Text simplification failed: {str(e)}")
        # Fallback simplified text
        fallback = f"This is a {document_type} document. Please review carefully with legal counsel."
        
        with open(simplified_text.path, 'w') as f:
            json.dump({"simplified_explanation": fallback, "error": str(e)}, f)
        
        return fallback

@dsl.pipeline(
    name="legal-document-analysis-pipeline",
    description="End-to-end legal document analysis and simplification pipeline"
)
def legal_analysis_pipeline(
    document_text: str,
    pipeline_root: str = "gs://your-project-pipeline-root"
):
    """Main pipeline for comprehensive legal document analysis"""
    
    # Step 1: Classify document type
    classification_task = classify_document(document_text=document_text)
    
    # Step 2: Extract legal entities in parallel with classification
    entity_extraction_task = extract_legal_entities(document_text=document_text)
    
    # Step 3: Analyze risks (depends on classification)
    risk_analysis_task = analyze_risk(
        document_text=document_text,
        document_type=classification_task.outputs["classified_type"]
    )
    
    # Step 4: Simplify legal text (depends on classification and risk analysis)
    simplification_task = simplify_legal_text(
        document_text=document_text,
        document_type=classification_task.outputs["classified_type"],
        risk_data=risk_analysis_task.outputs["risk_assessment"]
    )
    
    # Return final results
    return {
        "document_type": classification_task.outputs["classified_type"],
        "entities": entity_extraction_task.outputs["entities"],
        "risk_assessment": risk_analysis_task.outputs["risk_assessment"],
        "simplified_text": simplification_task.outputs["simplified_text"]
    }

def compile_pipeline():
    """Compile the pipeline for deployment"""
    from kfp.v2 import compiler
    
    compiler.Compiler().compile(
        pipeline_func=legal_analysis_pipeline,
        package_path="legal_analysis_pipeline.json"
    )
    print("Pipeline compiled successfully to legal_analysis_pipeline.json")

def run_legal_pipeline(document_text: str, experiment_name: str = "legal-doc-analysis"):
    """Execute the legal analysis pipeline"""
    
    try:
        # Create pipeline job
        job = aiplatform.PipelineJob(
            display_name=f"legal-doc-analysis-{hash(document_text[:100])}", 
            template_path="legal_analysis_pipeline.json",
            parameter_values={
                "document_text": document_text
            },
            pipeline_root=f"gs://your-project-pipeline-root/{experiment_name}"
        )
        
        # Run pipeline
        job.run(
            service_account="your-pipeline-service-account@your-project.iam.gserviceaccount.com",
            sync=False  # Run asynchronously
        )
        
        print(f"Pipeline job started: {job.resource_name}")
        return job
        
    except Exception as e:
        print(f"Pipeline execution failed: {str(e)}")
        raise

def get_pipeline_results(job_resource_name: str):
    """Retrieve results from completed pipeline job"""
    
    job = aiplatform.PipelineJob.get(job_resource_name)
    
    if job.state == aiplatform.gapic.PipelineState.PIPELINE_STATE_SUCCEEDED:
        print("Pipeline completed successfully")
        return job.task_details
    elif job.state == aiplatform.gapic.PipelineState.PIPELINE_STATE_FAILED:
        print("Pipeline failed")
        return None
    else:
        print(f"Pipeline state: {job.state}")
        return None

if __name__ == "__main__":
    # Compile pipeline when script is run directly
    compile_pipeline()