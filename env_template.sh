# .env.template
# Copy this file to .env and fill in your actual values

# Google Cloud Project Configuration
GCP_PROJECT=your-project-id
LOCATION=us-central1
REGION=us-central1

# Document AI Configuration
PROCESSOR_ID=your-document-ai-processor-id

# Cloud Storage Buckets
DOCUMENTS_BUCKET=${GCP_PROJECT}-legal-documents
PROCESSED_BUCKET=${GCP_PROJECT}-processed-docs
PIPELINE_BUCKET=${GCP_PROJECT}-pipeline-artifacts
PIPELINE_ROOT_BUCKET=${GCP_PROJECT}-pipeline-root

# Firestore Configuration
FIRESTORE_DATABASE=(default)

# API Configuration
API_PORT=8080
API_HOST=0.0.0.0
FLASK_ENV=development
FLASK_DEBUG=true

# Security Configuration
SECRET_KEY=your-secret-key-here
JWT_SECRET_KEY=your-jwt-secret-key

# Rate Limiting
RATE_LIMIT_PER_MINUTE=60
RATE_LIMIT_PER_HOUR=1000

# File Upload Limits
MAX_FILE_SIZE_MB=16
ALLOWED_EXTENSIONS=pdf,doc,docx,txt

# AI Model Configuration
GEMINI_MODEL=gemini-pro
VERTEX_AI_ENDPOINT=us-central1-aiplatform.googleapis.com

# Monitoring and Logging
LOG_LEVEL=INFO
ENABLE_METRICS=true

# Frontend Configuration
REACT_APP_API_BASE_URL=http://localhost:8080
REACT_APP_FIREBASE_API_KEY=your-firebase-api-key
REACT_APP_FIREBASE_AUTH_DOMAIN=your-project.firebaseapp.com
REACT_APP_FIREBASE_PROJECT_ID=your-project-id
REACT_APP_FIREBASE_STORAGE_BUCKET=your-project.appspot.com
REACT_APP_FIREBASE_MESSAGING_SENDER_ID=your-sender-id
REACT_APP_FIREBASE_APP_ID=your-app-id

# Development Settings
ENABLE_CORS=true
DEBUG_MODE=true
DEV_MODE=true

# Production Settings (uncomment for production)
# FLASK_ENV=production
# FLASK_DEBUG=false
# DEBUG_MODE=false
# LOG_LEVEL=WARNING

# Cloud Run Configuration
PORT=8080
TIMEOUT=3600
MAX_INSTANCES=100
CONCURRENCY=80
CPU=2
MEMORY=2Gi

# Cloud Function Configuration
FUNCTION_TIMEOUT=540
FUNCTION_MEMORY=2048MB
FUNCTION_MAX_INSTANCES=10

# Vertex AI Pipeline Configuration
PIPELINE_TIMEOUT=3600
PIPELINE_SERVICE_ACCOUNT=${GCP_PROJECT}@appspot.gserviceaccount.com

# Email Configuration (for notifications)
SMTP_SERVER=smtp.gmail.com
SMTP_PORT=587
EMAIL_USER=your-email@gmail.com
EMAIL_PASSWORD=your-app-password

# Monitoring Configuration
SLACK_WEBHOOK_URL=https://hooks.slack.com/your-webhook
ALERT_EMAIL=admin@yourcompany.com

# Database Configuration (if using Cloud SQL)
# DATABASE_URL=postgresql://user:password@host:port/database
# DB_HOST=your-sql-instance
# DB_NAME=legal_analyzer
# DB_USER=your-db-user  
# DB_PASSWORD=your-db-password
# DB_PORT=5432

# Cache Configuration (if using Redis)
# REDIS_URL=redis://localhost:6379/0
# CACHE_TIMEOUT=3600