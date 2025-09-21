#!/bin/bash

# setup-dev.sh - Development environment setup script
set -e

# Color codes for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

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

print_status "Setting up Legal Document Analyzer development environment..."

# Check if running on supported OS
if [[ "$OSTYPE" == "linux-gnu"* ]]; then
    OS="linux"
elif [[ "$OSTYPE" == "darwin"* ]]; then
    OS="macos"
elif [[ "$OSTYPE" == "msys" || "$OSTYPE" == "win32" ]]; then
    OS="windows"
else
    print_error "Unsupported operating system: $OSTYPE"
    exit 1
fi

print_status "Detected OS: $OS"

# Function to check if command exists
command_exists() {
    command -v "$1" >/dev/null 2>&1
}

# Check prerequisites
check_prerequisites() {
    print_status "Checking prerequisites..."
    
    local missing_deps=()
    
    if ! command_exists python3; then
        missing_deps+=("python3")
    fi
    
    if ! command_exists node; then
        missing_deps+=("node")
    fi
    
    if ! command_exists docker; then
        missing_deps+=("docker")
    fi
    
    if ! command_exists git; then
        missing_deps+=("git")
    fi
    
    if [ ${#missing_deps[@]} -ne 0 ]; then
        print_error "Missing required dependencies: ${missing_deps[*]}"
        print_error "Please install the missing dependencies and run this script again."
        exit 1
    fi
    
    print_success "All prerequisites found."
}

# Setup Python environment
setup_python_env() {
    print_status "Setting up Python environment..."
    
    # Check Python version
    python_version=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
    if [[ "$python_version" < "3.9" ]]; then
        print_error "Python 3.9+ is required. Found: $python_version"
        exit 1
    fi
    
    # Create virtual environment if it doesn't exist
    if [ ! -d "venv" ]; then
        print_status "Creating Python virtual environment..."
        python3 -m venv venv
    fi
    
    # Activate virtual environment
    source venv/bin/activate
    
    # Upgrade pip
    pip install --upgrade pip
    
    # Install Python dependencies
    print_status "Installing Python dependencies..."
    pip install -r requirements.txt
    
    # Install development dependencies
    pip install pytest pytest-cov black flake8 mypy pre-commit
    
    print_success "Python environment setup complete."
}

# Setup Node.js environment
setup_node_env() {
    print_status "Setting up Node.js environment..."
    
    # Check Node version
    node_version=$(node -v | cut -d'v' -f2 | cut -d'.' -f1)
    if [ "$node_version" -lt 16 ]; then
        print_error "Node.js 16+ is required. Found: $(node -v)"
        exit 1
    fi
    
    # Install Node dependencies
    if [ -f "package.json" ]; then
        print_status "Installing Node.js dependencies..."
        npm install
    fi
    
    print_success "Node.js environment setup complete."
}

# Setup Docker environment
setup_docker_env() {
    print_status "Setting up Docker environment..."
    
    # Check if Docker is running
    if ! docker info > /dev/null 2>&1; then
        print_error "Docker is not running. Please start Docker and run this script again."
        exit 1
    fi
    
    # Build development images
    print_status "Building Docker images..."
    docker-compose build
    
    print_success "Docker environment setup complete."
}

# Setup environment variables
setup_env_vars() {
    print_status "Setting up environment variables..."
    
    if [ ! -f ".env" ]; then
        if [ -f ".env.template" ]; then
            print_status "Creating .env file from template..."
            cp .env.template .env
            print_warning "Please edit .env file with your actual configuration values."
        else
            print_warning ".env.template not found. Creating basic .env file..."
            cat > .env << EOF
# Basic configuration
GCP_PROJECT=your-project-id
LOCATION=us-central1
PROCESSOR_ID=your-processor-id

# Development settings
FLASK_ENV=development
FLASK_DEBUG=true
API_PORT=8080
EOF
        fi
    else
        print_success ".env file already exists."
    fi
}

# Setup pre-commit hooks
setup_pre_commit() {
    print_status "Setting up pre-commit hooks..."
    
    if [ -f ".pre-commit-config.yaml" ]; then
        source venv/bin/activate
        pre-commit install
        print_success "Pre-commit hooks installed."
    else
        print_status "Creating pre-commit configuration..."
        cat > .pre-commit-config.yaml << EOF
repos:
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v4.4.0
    hooks:
      - id: trailing-whitespace
      - id: end-of-file-fixer
      - id: check-yaml
      - id: check-added-large-files
      - id: check-json
  - repo: https://github.com/psf/black
    rev: 23.11.0
    hooks:
      - id: black
  - repo: https://github.com/pycqa/flake8
    rev: 6.1.0
    hooks:
      - id: flake8
EOF
        source venv/bin/activate
        pre-commit install
        print_success "Pre-commit hooks created and installed."
    fi
}

# Setup development database
setup_dev_database() {
    print_status "Setting up development database..."
    
    # Start Firestore emulator and other services
    print_status "Starting development services..."
    docker-compose up -d firestore storage redis
    
    # Wait for services to be ready
    print_status "Waiting for services to be ready..."
    sleep 10
    
    # Test Firestore connection
    if curl -s -f http://localhost:8081 > /dev/null; then
        print_success "Firestore emulator is running on port 8081"
    else
        print_warning "Firestore emulator may not be ready yet"
    fi
    
    # Test Storage emulator
    if curl -s -f http://localhost:9023 > /dev/null; then
        print_success "Storage emulator is running on port 9023"
    else
        print_warning "Storage emulator may not be ready yet"
    fi
}

# Create sample data
create_sample_data() {
    print_status "Creating sample data for development..."
    
    # Create sample documents directory
    mkdir -p sample-documents
    
    # Create sample legal document
    cat > sample-documents/sample_contract.txt << EOF
SAMPLE LEGAL CONTRACT

This Agreement is entered into between Party A ("Tenant") and Party B ("Landlord").

TERMS AND CONDITIONS:
1. Rent: \$1,200 per month, due on the 1st of each month
2. Late Fee: \$50 penalty for payments received after the 5th
3. Security Deposit: \$2,400 (non-refundable cleaning fee of \$200)
4. Lease Term: 12 months with automatic renewal
5. Pet Policy: No pets allowed without written consent
6. Maintenance: Tenant responsible for all repairs under \$100

TERMINATION:
Either party may terminate with 30 days written notice.
Early termination results in forfeiture of security deposit.

This agreement shall be governed by the laws of [State].

Signed: _________________
Date: ___________________
EOF
    
    print_success "Sample contract created in sample-documents/"
}

# Setup IDE configuration
setup_ide_config() {
    print_status "Setting up IDE configuration..."
    
    # VS Code settings
    mkdir -p .vscode
    cat > .vscode/settings.json << EOF
{
    "python.defaultInterpreterPath": "./venv/bin/python",
    "python.formatting.provider": "black",
    "python.linting.enabled": true,
    "python.linting.flake8Enabled": true,
    "python.testing.pytestEnabled": true,
    "python.testing.unittestEnabled": false,
    "python.testing.pytestArgs": ["."],
    "files.exclude": {
        "**/__pycache__": true,
        "**/.pytest_cache": true,
        "**/node_modules": true
    },
    "editor.formatOnSave": true,
    "editor.codeActionsOnSave": {
        "source.organizeImports": true
    }
}
EOF
    
    cat > .vscode/extensions.json << EOF
{
    "recommendations": [
        "ms-python.python",
        "ms-python.black-formatter",
        "ms-python.flake8",
        "ms-vscode.vscode-json",
        "redhat.vscode-yaml",
        "ms-vscode.docker",
        "bradlc.vscode-tailwindcss"
    ]
}
EOF
    
    print_success "VS Code configuration created."
}

# Run tests
run_tests() {
    print_status "Running initial tests..."
    
    source venv/bin/activate
    
    # Python tests
    if [ -f "test_api.py" ]; then
        python -m pytest test_api.py -v
    fi
    
    # JavaScript tests (if applicable)
    if [ -f "package.json" ] && npm run | grep -q "test"; then
        npm test -- --watchAll=false
    fi
    
    print_success "Tests completed."
}

# Display setup summary
show_summary() {
    print_success "Development environment setup completed!"
    echo
    echo "=========================================="
    echo "         DEVELOPMENT SETUP SUMMARY"
    echo "=========================================="
    echo "Python Virtual Environment: venv/"
    echo "Environment File: .env"
    echo "Sample Documents: sample-documents/"
    echo
    echo "Development Services:"
    echo "- Firestore Emulator: http://localhost:8081"
    echo "- Storage Emulator: http://localhost:9023"
    echo "- API Server: http://localhost:8080"
    echo "- Frontend: http://localhost:3000"
    echo
    echo "Next Steps:"
    echo "1. Edit .env file with your configuration"
    echo "2. Start development servers: docker-compose up"
    echo "3. Run API: source venv/bin/activate && python app.py"
    echo "4. Run frontend: npm start"
    echo
    echo "Useful Commands:"
    echo "- Run tests: pytest"
    echo "- Format code: black ."
    echo "- Lint code: flake8 ."
    echo "- Type check: mypy app.py"
    echo
    echo "=========================================="
}

# Main setup function
main() {
    echo "============================================"
    echo "  Legal Document Analyzer Dev Setup"
    echo "============================================"
    echo
    
    check_prerequisites
    setup_env_vars
    setup_python_env
    setup_node_env
    setup_docker_env
    setup_pre_commit
    setup_dev_database
    create_sample_data
    setup_ide_config
    
    if [[ "${SKIP_TESTS:-false}" != "true" ]]; then
        run_tests
    fi
    
    show_summary
}

# Parse command line arguments
while [[ $# -gt 0 ]]; do
    case $1 in
        --skip-tests)
            export SKIP_TESTS=true
            shift
            ;;
        --help)
            echo "Usage: $0 [--skip-tests] [--help]"
            echo "  --skip-tests: Skip running tests during setup"
            echo "  --help: Show this help message"
            exit 0
            ;;
        *)
            print_error "Unknown option: $1"
            exit 1
            ;;
    esac
done

# Run main setup
main