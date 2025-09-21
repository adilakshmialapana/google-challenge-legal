// DocumentAnalyzer.jsx
import React, { useState, useCallback, useEffect } from 'react';
import { 
  Upload, 
  FileText, 
  AlertTriangle, 
  CheckCircle, 
  MessageCircle,
  Loader,
  Download,
  Eye
} from 'lucide-react';

const DocumentAnalyzer = () => {
  const [file, setFile] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [loading, setLoading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [question, setQuestion] = useState('');
  const [answer, setAnswer] = useState('');
  const [qaLoading, setQaLoading] = useState(false);
  const [error, setError] = useState(null);
  const [documentHistory, setDocumentHistory] = useState([]);

  // Fetch user's document history on component mount
  useEffect(() => {
    fetchDocumentHistory();
  }, []);

  const fetchDocumentHistory = async () => {
    try {
      const response = await fetch('/api/user-documents?limit=10');
      const data = await response.json();
      setDocumentHistory(data.documents || []);
    } catch (error) {
      console.error('Failed to fetch document history:', error);
    }
  };

  const handleFileUpload = useCallback(async (event) => {
    const selectedFile = event.target.files[0];
    if (!selectedFile) return;

    // Validate file type
    const allowedTypes = [
      'application/pdf',
      'application/msword',
      'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
      'text/plain'
    ];

    if (!allowedTypes.includes(selectedFile.type)) {
      setError('Please upload a PDF, DOC, DOCX, or TXT file');
      return;
    }

    // Validate file size (16MB limit)
    if (selectedFile.size > 16 * 1024 * 1024) {
      setError('File size must be less than 16MB');
      return;
    }

    setFile(selectedFile);
    setLoading(true);
    setError(null);
    setUploadProgress(0);

    try {
      // Upload file
      const formData = new FormData();
      formData.append('file', selectedFile);

      const uploadResponse = await fetch('/api/upload-document', {
        method: 'POST',
        body: formData,
      });

      const uploadResult = await uploadResponse.json();

      if (!uploadResponse.ok) {
        throw new Error(uploadResult.error || 'Upload failed');
      }

      const documentId = uploadResult.document_id;
      setUploadProgress(50);

      // Poll for analysis completion
      await pollForAnalysis(documentId);

    } catch (error) {
      console.error('Upload failed:', error);
      setError(error.message);
      setLoading(false);
    }
  }, []);

  const pollForAnalysis = async (documentId) => {
    const maxAttempts = 30; // Poll for up to 5 minutes
    let attempts = 0;

    const poll = async () => {
      try {
        const response = await fetch('/api/analyze-document', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ document_id: documentId })
        });

        const analysisData = await response.json();

        if (analysisData.status === 'completed') {
          setAnalysis(analysisData);
          setLoading(false);
          setUploadProgress(100);
          fetchDocumentHistory(); // Refresh history
          return;
        }

        if (analysisData.status === 'failed') {
          throw new Error('Document analysis failed');
        }

        // Still processing
        attempts++;
        setUploadProgress(50 + (attempts / maxAttempts) * 40);

        if (attempts < maxAttempts) {
          setTimeout(poll, 10000); // Poll every 10 seconds
        } else {
          throw new Error('Analysis timeout - please try again');
        }

      } catch (error) {
        console.error('Analysis polling failed:', error);
        setError(error.message);
        setLoading(false);
      }
    };

    poll();
  };

  const askQuestion = async () => {
    if (!question.trim() || !analysis) return;

    setQaLoading(true);
    try {
      const response = await fetch('/api/ask-question', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          document_id: analysis.document_id,
          question: question.trim()
        })
      });

      const result = await response.json();

      if (!response.ok) {
        throw new Error(result.error || 'Question failed');
      }

      setAnswer(result.answer);
      setQuestion(''); // Clear question after successful submission
    } catch (error) {
      console.error('Question failed:', error);
      setError(error.message);
    } finally {
      setQaLoading(false);
    }
  };

  const getRiskColor = (severity) => {
    switch (severity) {
      case 'high': return 'text-red-600 bg-red-50 border-red-200';
      case 'medium': return 'text-yellow-600 bg-yellow-50 border-yellow-200';
      default: return 'text-green-600 bg-green-50 border-green-200';
    }
  };

  const loadPreviousAnalysis = async (documentId) => {
    setLoading(true);
    try {
      const response = await fetch('/api/analyze-document', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ document_id: documentId })
      });

      const analysisData = await response.json();

      if (response.ok) {
        setAnalysis(analysisData);
        setAnswer(''); // Clear previous Q&A
      } else {
        setError(analysisData.error);
      }
    } catch (error) {
      setError(error.message);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="max-w-6xl mx-auto p-6 bg-white">
      <div className="mb-8">
        <h1 className="text-3xl font-bold text-gray-900 mb-2">
          Legal Document Analyzer
        </h1>
        <p className="text-gray-600">
          Upload your legal documents to get plain-English explanations and identify potential risks
        </p>
      </div>

      {error && (
        <div className="mb-6 p-4 bg-red-50 border border-red-200 rounded-lg">
          <div className="flex items-center">
            <AlertTriangle className="w-5 h-5 text-red-600 mr-2" />
            <p className="text-red-700">{error}</p>
          </div>
          <button 
            onClick={() => setError(null)}
            className="mt-2 text-sm text-red-600 hover:text-red-800"
          >
            Dismiss
          </button>
        </div>
      )}

      <div className="grid md:grid-cols-3 gap-6">
        {/* Left Column - Upload and History */}
        <div className="space-y-6">
          {/* File Upload Section */}
          <div className="border-2 border-dashed border-gray-300 rounded-lg p-6 text-center hover:border-blue-400 transition-colors">
            <input
              type="file"
              id="file-upload"
              accept=".pdf,.doc,.docx,.txt"
              onChange={handleFileUpload}
              className="hidden"
            />
            <label
              htmlFor="file-upload"
              className="cursor-pointer flex flex-col items-center"
            >
              <Upload className="w-12 h-12 text-gray-400 mb-4" />
              <p className="text-lg font-medium text-gray-900 mb-2">
                Upload Document
              </p>
              <p className="text-sm text-gray-500 mb-4">
                PDF, DOC, DOCX, or TXT files up to 16MB
              </p>
              <button
                type="button"
                className="bg-blue-600 text-white px-6 py-2 rounded-lg hover:bg-blue-700 transition-colors"
              >
                Choose File
              </button>
            </label>
          </div>

          {/* Upload Progress */}
          {loading && (
            <div className="bg-gray-50 rounded-lg p-4">
              <div className="flex items-center mb-2">
                <Loader className="w-5 h-5 text-blue-600 mr-2 animate-spin" />
                <span className="text-sm font-medium">Processing...</span>
              </div>
              <div className="w-full bg-gray-200 rounded-full h-2">
                <div 
                  className="bg-blue-600 h-2 rounded-full transition-all duration-300"
                  style={{ width: `${uploadProgress}%` }}
                />
              </div>
              <p className="text-xs text-gray-500 mt-1">{uploadProgress}% complete</p>
            </div>
          )}

          {/* Document History */}
          <div className="bg-gray-50 rounded-lg p-4">
            <h3 className="font-medium text-gray-900 mb-3 flex items-center">
              <FileText className="w-4 h-4 mr-2" />
              Recent Documents
            </h3>
            <div className="space-y-2">
              {documentHistory.length > 0 ? (
                documentHistory.slice(0, 5).map((doc) => (
                  <div
                    key={doc.document_id}
                    className="flex items-center justify-between p-2 bg-white rounded border text-sm cursor-pointer hover:bg-gray-50"
                    onClick={() => loadPreviousAnalysis(doc.document_id)}
                  >
                    <div className="flex-1">
                      <p className="font-medium text-gray-900 truncate">
                        {doc.filename}
                      </p>
                      <p className="text-gray-500 capitalize">
                        {doc.status.replace('_', ' ')}
                      </p>
                    </div>
                    <Eye className="w-4 h-4 text-gray-400" />
                  </div>
                ))
              ) : (
                <p className="text-gray-500 text-sm">No documents yet</p>
              )}
            </div>
          </div>
        </div>

        {/* Middle Column - Analysis Results */}
        <div className="md:col-span-2 space-y-6">
          {analysis && (
            <>
              {/* Summary Section */}
              <div className="bg-white border rounded-lg p-6">
                <div className="flex items-center justify-between mb-4">
                  <h2 className="text-xl font-semibold text-gray-900">
                    Analysis Results
                  </h2>
                  <div className="flex items-center">
                    <CheckCircle className="w-5 h-5 text-green-600 mr-2" />
                    <span className="text-sm text-green-600 font-medium">
                      Analysis Complete
                    </span>
                  </div>
                </div>

                {/* Document Summary */}
                <div className="mb-6">
                  <h3 className="text-lg font-medium text-gray-900 mb-2">
                    Document Summary
                  </h3>
                  <p className="text-gray-700 leading-relaxed">
                    {analysis.summary || 'No summary available'}
                  </p>
                </div>

                {/* Confidence Score */}
                {analysis.confidence_score > 0 && (
                  <div className="mb-6">
                    <h3 className="text-sm font-medium text-gray-700 mb-2">
                      Analysis Confidence
                    </h3>
                    <div className="w-full bg-gray-200 rounded-full h-2">
                      <div
                        className="bg-blue-600 h-2 rounded-full"
                        style={{ width: `${analysis.confidence_score * 100}%` }}
                      />
                    </div>
                    <p className="text-xs text-gray-500 mt-1">
                      {Math.round(analysis.confidence_score * 100)}% confidence
                    </p>
                  </div>
                )}
              </div>

              {/* Risk Factors */}
              {analysis.risk_factors && analysis.risk_factors.length > 0 && (
                <div className="bg-white border rounded-lg p-6">
                  <h3 className="text-lg font-medium text-gray-900 mb-4 flex items-center">
                    <AlertTriangle className="w-5 h-5 text-orange-600 mr-2" />
                    Risk Factors Identified
                  </h3>
                  <div className="space-y-3">
                    {analysis.risk_factors.map((risk, index) => (
                      <div
                        key={index}
                        className={`p-3 border rounded-lg ${getRiskColor(risk.severity)}`}
                      >
                        <div className="flex items-center justify-between">
                          <h4 className="font-medium capitalize">
                            {risk.type.replace('_', ' ')}
                          </h4>
                          <span className={`text-xs px-2 py-1 rounded-full font-medium ${
                            risk.severity === 'high' ? 'bg-red-100 text-red-800' :
                            risk.severity === 'medium' ? 'bg-yellow-100 text-yellow-800' :
                            'bg-green-100 text-green-800'
                          }`}>
                            {risk.severity} risk
                          </span>
                        </div>
                        <p className="text-sm mt-1">
                          {risk.description}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Key Entities */}
              {analysis.entities && analysis.entities.length > 0 && (
                <div className="bg-white border rounded-lg p-6">
                  <h3 className="text-lg font-medium text-gray-900 mb-4">
                    Key Information Found
                  </h3>
                  <div className="grid sm:grid-cols-2 gap-4">
                    {analysis.entities.slice(0, 8).map((entity, index) => (
                      <div
                        key={index}
                        className="bg-gray-50 rounded-lg p-3"
                      >
                        <h4 className="font-medium text-gray-900 capitalize text-sm">
                          {entity.type.replace('_', ' ')}
                        </h4>
                        <p className="text-gray-700 text-sm mt-1">
                          {entity.text}
                        </p>
                        {entity.confidence && (
                          <p className="text-xs text-gray-500 mt-1">
                            {Math.round(entity.confidence * 100)}% confidence
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Q&A Section */}
              <div className="bg-white border rounded-lg p-6">
                <h3 className="text-lg font-medium text-gray-900 mb-4 flex items-center">
                  <MessageCircle className="w-5 h-5 text-blue-600 mr-2" />
                  Ask Questions About This Document
                </h3>
                
                <div className="space-y-4">
                  <div className="flex space-x-2">
                    <input
                      type="text"
                      value={question}
                      onChange={(e) => setQuestion(e.target.value)}
                      onKeyPress={(e) => e.key === 'Enter' && !qaLoading && askQuestion()}
                      placeholder="e.g., What are the penalty fees? Who are the parties involved?"
                      className="flex-1 px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-blue-500 focus:border-transparent"
                      disabled={qaLoading}
                    />
                    <button
                      onClick={askQuestion}
                      disabled={qaLoading || !question.trim()}
                      className="bg-blue-600 text-white px-6 py-2 rounded-lg hover:bg-blue-700 disabled:bg-gray-400 disabled:cursor-not-allowed transition-colors"
                    >
                      {qaLoading ? (
                        <Loader className="w-4 h-4 animate-spin" />
                      ) : (
                        'Ask'
                      )}
                    </button>
                  </div>

                  {answer && (
                    <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
                      <h4 className="font-medium text-blue-900 mb-2">Answer:</h4>
                      <p className="text-blue-800 leading-relaxed whitespace-pre-wrap">
                        {answer}
                      </p>
                    </div>
                  )}
                </div>
              </div>
            </>
          )}

          {/* Empty State */}
          {!analysis && !loading && (
            <div className="text-center py-12">
              <FileText className="w-16 h-16 text-gray-300 mx-auto mb-4" />
              <h3 className="text-lg font-medium text-gray-900 mb-2">
                No Document Selected
              </h3>
              <p className="text-gray-500">
                Upload a legal document to get started with analysis
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};

export default DocumentAnalyzer;