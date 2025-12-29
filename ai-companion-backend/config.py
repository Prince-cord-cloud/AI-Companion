import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    # API Configuration
    DEBUG = os.getenv('DEBUG', 'False').lower() == 'true'
    PORT = int(os.getenv('PORT', 5000))
    HOST = os.getenv('HOST', '0.0.0.0')
    
    # Search Configuration
    SEARCH_TIMEOUT = 10
    MAX_RESULTS = 5
    CACHE_DURATION = 3600  # 1 hour
    
    # API Keys (Optional - for enhanced features)
    OPENAI_API_KEY = os.getenv('OPENAI_API_KEY', '')
    SERPAPI_KEY = os.getenv('SERPAPI_KEY', '')
    BING_API_KEY = os.getenv('BING_API_KEY', '')
    
    # Rate Limiting
    RATE_LIMIT_PER_MINUTE = 60
    
    # CORS Configuration
    CORS_ORIGINS = os.getenv('CORS_ORIGINS', '*').split(',')