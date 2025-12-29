from flask import Flask, request, jsonify, make_response
from flask_cors import CORS
import time
import hashlib
from functools import wraps
import json
from datetime import datetime, timedelta

from config import Config
from search.google_search import search_api
from search.summarizer import TextSummarizer

app = Flask(__name__)
CORS(app, origins=Config.CORS_ORIGINS)

# Simple in-memory cache
cache = {}

def rate_limit(max_per_minute=60):
    """Simple rate limiting decorator"""
    from collections import defaultdict
    from datetime import datetime, timedelta
    
    requests = defaultdict(list)
    
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            # Get client IP
            client_ip = request.remote_addr
            
            # Clean old requests
            now = datetime.now()
            requests[client_ip] = [
                req_time for req_time in requests[client_ip]
                if now - req_time < timedelta(minutes=1)
            ]
            
            # Check rate limit
            if len(requests[client_ip]) >= max_per_minute:
                return jsonify({
                    'error': 'Rate limit exceeded',
                    'message': 'Please try again in a minute'
                }), 429
            
            # Add current request
            requests[client_ip].append(now)
            
            return f(*args, **kwargs)
        return wrapped
    return decorator

def cache_response(seconds=3600):
    """Cache decorator for API responses"""
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            # Generate cache key from request
            cache_key = hashlib.md5(
                (request.path + request.query_string.decode() + str(request.json or {})).encode()
            ).hexdigest()
            
            # Check cache
            if cache_key in cache:
                cached_data, timestamp = cache[cache_key]
                if time.time() - timestamp < seconds:
                    print(f"Cache hit for {cache_key}")
                    return jsonify(cached_data)
            
            # Execute function
            result = f(*args, **kwargs)
            
            # Cache the result
            if isinstance(result, tuple) and len(result) == 2:
                response_data, status_code = result
                if status_code == 200:
                    try:
                        cache[cache_key] = (json.loads(response_data.get_data()), time.time())
                    except:
                        pass
            else:
                try:
                    cache[cache_key] = (json.loads(result.get_data()), time.time())
                except:
                    pass
            
            return result
        return wrapped
    return decorator

@app.route('/')
def home():
    return jsonify({
        'name': 'AI Companion Search API',
        'version': '1.0.0',
        'endpoints': {
            '/api/search': 'POST - Search with summarization',
            '/api/search/simple': 'GET - Simple search with query parameter',
            '/api/search/batch': 'POST - Batch search',
            '/api/health': 'GET - Health check',
            '/api/status': 'GET - API status'
        },
        'usage': {
            'example': 'curl -X POST http://localhost:5000/api/search -H "Content-Type: application/json" -d \'{"query": "artificial intelligence"}\''
        }
    })

@app.route('/api/health')
def health_check():
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'cache_size': len(cache)
    })

@app.route('/api/status')
def api_status():
    return jsonify({
        'status': 'operational',
        'uptime': '24/7',
        'version': '1.0.0',
        'features': ['search', 'summarization', 'caching', 'rate_limiting']
    })

@app.route('/api/search/simple', methods=['GET'])
@rate_limit(max_per_minute=Config.RATE_LIMIT_PER_MINUTE)
@cache_response(seconds=Config.CACHE_DURATION)
def simple_search():
    """Simple search endpoint with GET"""
    query = request.args.get('q', '')
    
    if not query or len(query.strip()) < 2:
        return jsonify({
            'error': 'Invalid query',
            'message': 'Query must be at least 2 characters long'
        }), 400
    
    query = query.strip()
    print(f"Searching for: {query}")
    
    try:
        # Perform search
        search_results = search_api.search(query, max_results=Config.MAX_RESULTS)
        
        # Generate summary
        if search_results['answers']:
            contents = [answer['content'] for answer in search_results['answers'] if answer.get('content')]
            if contents:
                summary = TextSummarizer.combine_summaries(contents, max_length=500)
            else:
                summary = "No detailed information found."
        else:
            summary = "No information found for this query."
        
        # Extract key points
        key_points = TextSummarizer.extract_key_points(summary, max_points=3)
        
        response = {
            'query': query,
            'summary': summary,
            'key_points': key_points,
            'sources': search_results['sources'],
            'links': search_results['links'][:3],  # Top 3 links
            'timestamp': datetime.now().isoformat(),
            'response_time': None  # Will be calculated by frontend
        }
        
        return jsonify(response)
        
    except Exception as e:
        print(f"Search error: {e}")
        return jsonify({
            'error': 'Search failed',
            'message': str(e),
            'query': query
        }), 500

@app.route('/api/search', methods=['POST'])
@rate_limit(max_per_minute=Config.RATE_LIMIT_PER_MINUTE)
@cache_response(seconds=Config.CACHE_DURATION)
def search():
    """Main search endpoint with POST"""
    try:
        data = request.get_json()
        
        if not data or 'query' not in data:
            return jsonify({
                'error': 'Invalid request',
                'message': 'Query parameter is required'
            }), 400
        
        query = data['query'].strip()
        
        if len(query) < 2:
            return jsonify({
                'error': 'Invalid query',
                'message': 'Query must be at least 2 characters long'
            }), 400
        
        print(f"Searching for: {query}")
        start_time = time.time()
        
        # Get additional parameters
        max_results = data.get('max_results', Config.MAX_RESULTS)
        detailed = data.get('detailed', False)
        
        # Perform search
        search_results = search_api.search(query, max_results=max_results)
        
        # Generate response
        response_time = time.time() - start_time
        
        if detailed:
            # Detailed response
            response = {
                'query': query,
                'summary': search_results['summary'],
                'answers': search_results['answers'],
                'sources': search_results['sources'],
                'links': search_results['links'],
                'related_queries': search_results['related_queries'][:5],
                'timestamp': datetime.now().isoformat(),
                'response_time': round(response_time, 2)
            }
        else:
            # Simplified response
            contents = [answer['content'] for answer in search_results['answers'] if answer.get('content')]
            if contents:
                summary = TextSummarizer.combine_summaries(contents, max_length=500)
            else:
                summary = search_results['summary']
            
            key_points = TextSummarizer.extract_key_points(summary, max_points=3)
            
            response = {
                'query': query,
                'summary': summary,
                'key_points': key_points,
                'sources': search_results['sources'],
                'links': search_results['links'][:3],
                'timestamp': datetime.now().isoformat(),
                'response_time': round(response_time, 2)
            }
        
        return jsonify(response)
        
    except Exception as e:
        print(f"Search error: {e}")
        return jsonify({
            'error': 'Search failed',
            'message': str(e)
        }), 500

@app.route('/api/search/batch', methods=['POST'])
@rate_limit(max_per_minute=Config.RATE_LIMIT_PER_MINUTE)
def batch_search():
    """Batch search endpoint for multiple queries"""
    try:
        data = request.get_json()
        
        if not data or 'queries' not in data:
            return jsonify({
                'error': 'Invalid request',
                'message': 'Queries array is required'
            }), 400
        
        queries = data['queries']
        
        if not isinstance(queries, list) or len(queries) > 10:
            return jsonify({
                'error': 'Invalid queries',
                'message': 'Queries must be an array with max 10 items'
            }), 400
        
        results = []
        for query in queries[:10]:
            if isinstance(query, str) and len(query.strip()) >= 2:
                try:
                    search_results = search_api.search(query.strip(), max_results=3)
                    
                    # Generate simple summary
                    contents = [answer['content'] for answer in search_results['answers'] if answer.get('content')]
                    if contents:
                        summary = TextSummarizer.combine_summaries(contents, max_length=300)
                    else:
                        summary = search_results['summary']
                    
                    results.append({
                        'query': query,
                        'summary': summary[:200] + '...' if len(summary) > 200 else summary,
                        'sources': search_results['sources']
                    })
                    
                except Exception as e:
                    print(f"Batch search error for '{query}': {e}")
                    results.append({
                        'query': query,
                        'error': str(e),
                        'summary': 'Search failed'
                    })
        
        return jsonify({
            'count': len(results),
            'results': results,
            'timestamp': datetime.now().isoformat()
        })
        
    except Exception as e:
        print(f"Batch search error: {e}")
        return jsonify({
            'error': 'Batch search failed',
            'message': str(e)
        }), 500

@app.route('/api/search/test', methods=['GET'])
def test_search():
    """Test endpoint to verify search is working"""
    test_queries = [
        "artificial intelligence",
        "climate change",
        "python programming"
    ]
    
    results = []
    for query in test_queries:
        try:
            search_results = search_api.search(query, max_results=2)
            results.append({
                'query': query,
                'success': True,
                'sources': search_results['sources'],
                'summary_length': len(search_results.get('summary', ''))
            })
        except Exception as e:
            results.append({
                'query': query,
                'success': False,
                'error': str(e)
            })
    
    return jsonify({
        'test_results': results,
        'status': 'all_tests_passed' if all(r['success'] for r in results if 'success' in r) else 'some_tests_failed'
    })

# Error handlers
@app.errorhandler(404)
def not_found(error):
    return jsonify({
        'error': 'Not found',
        'message': 'The requested endpoint does not exist'
    }), 404

@app.errorhandler(429)
def rate_limit_exceeded(error):
    return jsonify({
        'error': 'Rate limit exceeded',
        'message': 'Please wait a minute before making more requests'
    }), 429

@app.errorhandler(500)
def internal_error(error):
    return jsonify({
        'error': 'Internal server error',
        'message': 'Something went wrong on our end'
    }), 500

if __name__ == '__main__':
    print(f"Starting AI Companion Search API on {Config.HOST}:{Config.PORT}")
    print(f"Debug mode: {Config.DEBUG}")
    print("\nAvailable endpoints:")
    print(f"  http://{Config.HOST}:{Config.PORT}/")
    print(f"  http://{Config.HOST}:{Config.PORT}/api/search")
    print(f"  http://{Config.HOST}:{Config.PORT}/api/search/simple?q=your+query")
    print(f"  http://{Config.HOST}:{Config.PORT}/api/health")
    print("\nExample usage:")
    print('  curl "http://localhost:5000/api/search/simple?q=artificial+intelligence"')
    
    app.run(
        host=Config.HOST,
        port=Config.PORT,
        debug=Config.DEBUG,
        threaded=True
    )