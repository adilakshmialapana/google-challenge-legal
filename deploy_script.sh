#!/bin/bash

# deploy.sh - Complete deployment script for Legal Document Analyzer
set -e

# Color codes for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Function to print colored output
print_status() {
    echo -e "${BLUE}[INFO]${NC} $1"
}

print_success() {
    echo -e "${GREEN}[SUCCESS]${NC} $1"
}

print_warning() {
    echo -e "${YELLOW}[WARNING]${NC} $1"
}

print_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Configuration
PROJECT_ID=""
REGION="us-central1"
BILLING_ACCOUNT=""

# Function to check if required tools are installed
check_prerequisites() {
    print_status "Checking prerequisites..."
    
    # Check for gcloud
    if ! command -v gcloud &> /dev/null; then
        print_error "Google Cloud CLI is not installed. Please install it first."
        exit 1
    fi
    
    # Check for docker
    if ! command -v docker &> /dev/null; then
        print_error "Docker is not installed. Please install it first."
        exit 1
    fi
    
    # Check for python
    if ! command -v python3 &> /dev/null; then
        print_error "Python 3 is not installed. Please install it first."
        exit 1
    fi
    
    print_success "All prerequisites found."
}

# Function to get user configuration
get_configuration() {
    print_status "Getting deployment configuration..."
    
    # Get project ID
    if [ -z "$PROJECT_ID" ]; then
        read -p "Enter your Google Cloud Project ID: " PROJECT_ID
    fi
    
    # Validate project exists
    if ! gcloud projects describe "$PROJECT_ID" &> /dev/null; then
        print_error "Project $PROJECT_ID does not exist or you don't have access."
        exit 1
    fi
    
    # Set project
    gcloud config set project "$PROJECT_ID"
    
    print_success "Using project: $PROJECT_ID"
}

# Function to enable required APIs
enable_apis() {
    print_status "Enabling required Google Cloud APIs..."
    
    local apis=(
        "aiplatform.googleapis.com"
        "documentai.googleapis.com"
        "cloudfunctions.googleapis.com"
        "cloudbuild.googleapis.com"
        "run.googleapis.com"
        "storage.googleapis.com"
        "firestore.googleapis.com"
        "secretmanager.googleapis.com"
    )
    
    for api in "${apis[@]}"; do
        print_status "Enabling $api..."
        gcloud services enable "$api" --project="$PROJECT_ID"
    done
    
    print_success "All APIs enabled."
}

# Function to create Document AI processor
create_document_processor() {
    print_status "Creating Document AI processor..."
    
    # Check if processor already exists
    local existing_processor=$(gcloud ai document-processors list --location="$REGION" --filter="displayName:legal-doc-processor" --format="value(name)" 2>/dev/null || true)
    
    if [ -n "$existing_processor" ]; then
        print_warning "Document AI processor already exists: $existing_processor"
        PROCESSOR_ID=$(basename "$existing_processor")
    else
        print_status "Creating new Document AI processor..."
        local processor_output=$(gcloud ai document-processors create \
            --location="$REGION" \
            --display-name="legal-doc-processor" \
            --type="FORM_PARSER_PROCESSOR" \
            --format="value(name)")
        
        PROCESSOR_ID=$(basename "$processor_output")
        print_success "Created Document AI processor: $PROCESSOR_ID"
    fi
}

# Function to create storage buckets
create_storage_buckets() {
    print_status "Creating Cloud Storage buckets..."
    
    local buckets=(
        "$PROJECT_ID-legal-documents"
        "$PROJECT_ID-processed-docs" 
        "$PROJECT_ID-pipeline-artifacts"
        "$PROJECT_ID-pipeline-root"
        "$PROJECT_ID-build-logs"
    )
    
    for bucket in "${buckets[@]}"; do
        if ! gsutil ls -b "gs://$bucket" &> /dev/null; then
            print_status "Creating bucket: $bucket"
            gsutil mb -p "$PROJECT_ID" -l "$REGION" "gs://$bucket"
        else
            print_warning "Bucket already exists: $bucket"
        fi
    done
    
    print_success "Storage buckets ready."
}

# Function to set up Firestore
setup_firestore() {
    print_status "Setting up Firestore..."
    
    # Check if Firestore is already initialized
    if gcloud firestore databases describe --database="(default)" &> /dev/null; then
        print_warning "Firestore already initialized."
    else
        print_status "Creating Firestore database..."
        gcloud firestore databases create --location="$REGION" --database="(default)"
        print_success "Firestore database created."
    fi
}

# Function to create service accounts and set permissions
setup_service_accounts() {
    print_status "Setting up service accounts..."
    
    local service_accounts=(
        "legal-analyzer-api:Legal Document Analyzer API Service Account"
        "legal-analyzer-pipeline:Legal Document Analyzer Pipeline Service Account"
    )
    
    for sa_info in "${service_accounts[@]}"; do
        local sa_name="${sa_info%%:*}"
        local sa_description="${sa_info##*:}"
        local sa_email="$sa_name@$PROJECT_ID.iam.gserviceaccount.com"
        
        # Create service account if it doesn't exist
        if ! gcloud iam service-accounts describe "$sa_email" &> /dev/null; then
            print_status "Creating service account: $sa_name"
            gcloud iam service-accounts create "$sa_name" \
                --display-name="$sa_description" \
                --description="$sa_description"
        else
            print_warning "Service account already exists: $sa_name"
        fi
        
        # Grant necessary roles
        local roles=(
            "roles/aiplatform.user"
            "roles/documentai.apiUser"
            "roles/storage.admin"
            "roles/datastore.user"
            "roles/cloudsql.client"
        )
        
        for role in "${roles[@]}"; do
            gcloud projects add-iam-policy-binding "$PROJECT_ID" \
                --member="serviceAccount:$sa_email" \
                --role="$role" \
                --quiet
        done
    done
    
    print_success "Service accounts configured."
}

# Function to build and deploy the application
deploy_application() {
    print_status "Building and deploying application..."
    
    # Update cloudbuild.yaml with actual processor ID
    if [ -f "cloudbuild.yaml" ]; then
        sed -i.bak "s/your-document-ai-processor-id/$PROCESSOR_ID/g" cloudbuild.yaml
        print_status "Updated cloudbuild.yaml with processor ID: $PROCESSOR_ID"
    fi
    
    # Trigger Cloud Build
    print_status "Starting Cloud Build deployment..."
    gcloud builds submit \
        --config=cloudbuild.yaml \
        --substitutions=_PROCESSOR_ID="$PROCESSOR_ID" \
        --timeout=20m
    
    print_success "Application deployed successfully!"
}

# Function to set up monitoring and alerting
setup_monitoring() {
    print_status "Setting up monitoring..."
    
    # Create notification channel (email)
    read -p "Enter email for alerts (optional): " alert_email
    
    if [ -n "$alert_email" ]; then
        print_status "Creating notification channel for: $alert_email"
        
        # Create notification channel
        cat > notification-channel.json << EOF
{
  "type": "email",
  "displayName": "Legal Analyzer Alerts",
  "description": "Email notifications for Legal Document Analyzer",
  "labels": {
    "email_address": "$alert_email"
  }
}
EOF
        
        gcloud alpha monitoring channels create --channel-content-from-file=notification-channel.json
        rm notification-channel.json
        
        print_success "Monitoring configured."
    else
        print_warning "Skipping monitoring setup."
    fi
}

# Function to run post-deployment tests
run_tests() {
    print_status "Running post-deployment tests..."
    
    # Get the Cloud Run service URL
    local service_url=$(gcloud run services describe legal-analyzer-api \
        --platform managed \
        --region "$REGION" \
        --format="value(status.url)")
    
    if [ -n "$service_url" ]; then
        # Test health endpoint
        print_status "Testing health endpoint..."
        if curl -s -f "$service_url/health" > /dev/null; then
            print_success "Health check passed: $service_url/health"
        else
            print_error "Health check failed"
        fi
    else
        print_error "Could not determine service URL"
    fi
}

# Function to display deployment summary
show_deployment_summary() {
    print_success "Deployment completed successfully!"
    echo
    echo "=========================================="
    echo "         DEPLOYMENT SUMMARY"
    echo "=========================================="
    echo "Project ID: $PROJECT_ID"
    echo "Region: $REGION"
    echo "Document AI Processor ID: $PROCESSOR_ID"
    echo
    echo "Cloud Run Services:"
    gcloud run services list --platform=managed --format="table(SERVICE,URL,LAST DEPLOYED BY,LAST DEPLOYED AT)"
    echo
    echo "Cloud Functions:"
    gcloud functions list --format="table(NAME,STATUS,TRIGGER,RUNTIME)"
    echo
    echo "Storage Buckets:"
    gsutil ls -p "$PROJECT_ID" | grep "gs://$PROJECT_ID-"
    echo
    echo "Next Steps:"
    echo "1. Test the API using the Cloud Run URL above"
    echo "2. Upload a test document to verify the pipeline"
    echo "3. Monitor logs in Cloud Console"
    echo "4. Set up custom domain (optional)"
    echo
    echo "=========================================="
}

# Main deployment function
main() {
    echo "============================================"
    echo "  Legal Document Analyzer Deployment"
    echo "============================================"
    echo
    
    check_prerequisites
    get_configuration
    enable_apis
    create_document_processor
    create_storage_buckets
    setup_firestore
    setup_service_accounts
    deploy_application
    setup_monitoring
    run_tests
    show_deployment_summary
}

# Parse command line arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --project-id)
            PROJECT_ID="$2"
            shift 2
            ;;
        --region)
            REGION="$2"
            shift 2
            ;;
        --help)
            echo "Usage: $0 [--project-id PROJECT_ID] [--region REGION]"
            echo "  --project-id: Google Cloud Project ID"
            echo "  --region: Deployment region (default: us-central1)"
            echo "  --help: Show this help message"
            exit 0
            ;;
        *)
            print_error "Unknown option: $1"
            exit 1
            ;;
    esac
done

# Run main deployment
main