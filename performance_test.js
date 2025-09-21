// performance-tests.js - K6 Performance Tests for Legal Document Analyzer
import http from 'k6/http';
import { check, group, sleep } from 'k6';
import { Rate, Trend, Counter } from 'k6/metrics';

// Custom metrics
const errorRate = new Rate('errors');
const responseTime = new Trend('response_time');
const documentUploads = new Counter('document_uploads');
const successfulAnalyses = new Counter('successful_analyses');

// Test configuration
export const options = {
  stages: [
    // Warm-up
    { duration: '2m', target: 10 },
    // Normal load
    { duration: '5m', target: 50 },
    // Peak load
    { duration: '2m', target: 100 },
    // Scale down
    { duration: '2m', target: 50 },
    // Cool down
    { duration: '1m', target: 0 },
  ],
  thresholds: {
    http_req_duration: ['p(95)<5000'], // 95% of requests should be under 5s
    http_req_failed: ['rate<0.1'], // Error rate should be less than 10%
    errors: ['rate<0.1'],
  },
};

// Test data
const testDocuments = {
  small: {
    name: 'small_contract.txt',
    content: 'Sample legal contract with basic terms and conditions. Rent: $1200/month. Late fee: $50.',
    size: 'small'
  },
  medium: {
    name: 'medium_agreement.txt',
    content: `
      RENTAL AGREEMENT
      
      This agreement is between Landlord and Tenant.
      
      Terms:
      1. Monthly rent: $1,500
      2. Security deposit: $3,000 (non-refundable)
      3. Late fee: $75 after 5 days
      4. Automatic renewal clause
      5. Pet policy: No pets without written consent
      6. Maintenance responsibilities defined
      7. Early termination penalties apply
      
      Governing law: State regulations apply.
    `,
    size: 'medium'
  },
  large: {
    name: 'large_contract.txt',
    content: `
      COMPREHENSIVE LEGAL AGREEMENT
      
      This extensive legal document contains multiple sections...
      
      [This would be a much larger document in practice]
      
      SECTION 1: PARTIES
      SECTION 2: TERMS AND CONDITIONS  
      SECTION 3: FINANCIAL OBLIGATIONS
      SECTION 4: RISK FACTORS
      SECTION 5: TERMINATION CLAUSES
      SECTION 6: GOVERNING LAW
      
      [Document continues for several pages...]
    `.repeat(10),
    size: 'large'
  }
};

const questions = [
  "What is the monthly rent?",
  "Are there any penalty fees?",
  "What are the termination conditions?",
  "Who are the parties involved?",
  "What are the risk factors?",
  "Is there an automatic renewal clause?",
  "What is the security deposit amount?",
  "Are pets allowed?"
];

// Get base URL from environment or default
const BASE_URL = __ENV.BASE_URL || 'http://localhost:8080';

export default function () {
  // Health check test
  group('Health Check', () => {
    const response = http.get(`${BASE_URL}/health`);
    
    check(response, {
      'health check status is 200': (r) => r.status === 200,
      'health check response time < 500ms': (r) => r.timings.duration < 500,
      'health status is healthy': (r) => {
        try {
          return JSON.parse(r.body).status === 'healthy';
        } catch {
          return false;
        }
      }
    });
    
    errorRate.add(response.status !== 200);
    responseTime.add(response.timings.duration);
  });

  // Document upload and analysis flow
  group('Document Processing Flow', () => {
    // Select random document size for variety
    const docTypes = Object.keys(testDocuments);
    const selectedDoc = testDocuments[docTypes[Math.floor(Math.random() * docTypes.length)]];
    
    // Step 1: Upload document
    const uploadPayload = {
      file: http.file(selectedDoc.content, selectedDoc.name, 'text/plain')
    };
    
    const uploadResponse = http.post(`${BASE_URL}/upload-document`, uploadPayload);
    
    const uploadSuccess = check(uploadResponse, {
      'upload status is 200': (r) => r.status === 200,
      'upload response time < 10s': (r) => r.timings.duration < 10000,
      'upload returns document_id': (r) => {
        try {
          return JSON.parse(r.body).document_id !== undefined;
        } catch {
          return false;
        }
      }
    });
    
    errorRate.add(!uploadSuccess);
    responseTime.add(uploadResponse.timings.duration);
    
    if (uploadSuccess) {
      documentUploads.add(1);
      
      let documentId;
      try {
        documentId = JSON.parse(uploadResponse.body).document_id;
      } catch {
        return; // Skip if can't parse response
      }
      
      // Step 2: Wait for processing (simulate realistic delay)
      sleep(Math.random() * 5 + 2); // 2-7 seconds
      
      // Step 3: Get analysis results
      const analysisPayload = JSON.stringify({ document_id: documentId });
      const analysisParams = {
        headers: { 'Content-Type': 'application/json' }
      };
      
      const analysisResponse = http.post(`${BASE_URL}/analyze-document`, analysisPayload, analysisParams);
      
      const analysisSuccess = check(analysisResponse, {
        'analysis status is 200 or 202': (r) => r.status === 200 || r.status === 202,
        'analysis response time < 15s': (r) => r.timings.duration < 15000,
        'analysis contains results': (r) => {
          try {
            const body = JSON.parse(r.body);
            return body.document_id && (body.status === 'completed' || body.status === 'processing');
          } catch {
            return false;
          }
        }
      });
      
      errorRate.add(!analysisSuccess);
      responseTime.add(analysisResponse.timings.duration);
      
      if (analysisSuccess) {
        try {
          const analysisBody = JSON.parse(analysisResponse.body);
          if (analysisBody.status === 'completed') {
            successfulAnalyses.add(1);
            
            // Step 4: Ask a question (if analysis is complete)
            const randomQuestion = questions[Math.floor(Math.random() * questions.length)];
            const questionPayload = JSON.stringify({
              document_id: documentId,
              question: randomQuestion
            });
            
            const questionResponse = http.post(`${BASE_URL}/ask-question`, questionPayload, analysisParams);
            
            check(questionResponse, {
              'question status is 200': (r) => r.status === 200,
              'question response time < 10s': (r) => r.timings.duration < 10000,
              'question returns answer': (r) => {
                try {
                  return JSON.parse(r.body).answer !== undefined;
                } catch {
                  return false;
                }
              }
            });
            
            errorRate.add(questionResponse.status !== 200);
            responseTime.add(questionResponse.timings.duration);
          }
        } catch {
          // Continue if parsing fails
        }
      }
    }
  });

  // Analytics endpoint test
  group('Analytics', () => {
    const analyticsResponse = http.get(`${BASE_URL}/analytics?days=7`);
    
    check(analyticsResponse, {
      'analytics status is 200': (r) => r.status === 200,
      'analytics response time < 2s': (r) => r.timings.duration < 2000,
      'analytics contains data': (r) => {
        try {
          const body = JSON.parse(r.body);
          return body.total_documents_processed !== undefined;
        } catch {
          return false;
        }
      }
    });
    
    errorRate.add(analyticsResponse.status !== 200);
    responseTime.add(analyticsResponse.timings.duration);
  });

  // User documents test
  group('User Documents', () => {
    const documentsResponse = http.get(`${BASE_URL}/user-documents?limit=10`);
    
    check(documentsResponse, {
      'documents status is 200': (r) => r.status === 200,
      'documents response time < 3s': (r) => r.timings.duration < 3000,
      'documents returns array': (r) => {
        try {
          const body = JSON.parse(r.body);
          return Array.isArray(body.documents);
        } catch {
          return false;
        }
      }
    });
    
    errorRate.add(documentsResponse.status !== 200);
    responseTime.add(documentsResponse.timings.duration);
  });

  // Random sleep between iterations (1-3 seconds)
  sleep(Math.random() * 2 + 1);
}

// Setup function (runs once before test starts)
export function setup() {
  console.log(`Starting performance tests against: ${BASE_URL}`);
  
  // Verify API is accessible
  const healthCheck = http.get(`${BASE_URL}/health`);
  
  if (healthCheck.status !== 200) {
    throw new Error(`API not accessible at ${BASE_URL}. Health check failed with status: ${healthCheck.status}`);
  }
  
  console.log('API health check passed. Starting load test...');
  
  return { baseUrl: BASE_URL };
}

// Teardown function (runs once after test ends)
export function teardown(data) {
  console.log('Performance test completed');
  console.log(`Test ran against: ${data.baseUrl}`);
}

// Export test scenarios for different load patterns
export const scenarios = {
  // Smoke test - basic functionality
  smoke: {
    executor: 'constant-vus',
    vus: 1,
    duration: '1m',
  },
  
  // Load test - normal usage
  load: {
    executor: 'ramping-vus',
    stages: [
      { duration: '5m', target: 20 },
      { duration: '10m', target: 20 },
      { duration: '5m', target: 0 },
    ],
  },
  
  // Stress test - high load
  stress: {
    executor: 'ramping-vus',
    stages: [
      { duration: '2m', target: 10 },
      { duration: '5m', target: 50 },
      { duration: '2m', target: 100 },
      { duration: '5m', target: 100 },
      { duration: '2m', target: 50 },
      { duration: '3m', target: 0 },
    ],
  },
  
  // Spike test - sudden load increase  
  spike: {
    executor: 'ramping-vus',
    stages: [
      { duration: '10s', target: 10 },
      { duration: '1m', target: 100 },
      { duration: '10s', target: 10 },
    ],
  }
};