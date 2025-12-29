import requests
import json
import time
from urllib.parse import quote_plus, urlparse
import re
from typing import Dict, List, Optional, Tuple
import html

class GoogleSearchAPI:
    """
    Free Google Search API using multiple sources
    - DuckDuckGo Instant Answer
    - Wikipedia
    - Web scraping fallback
    - Multiple search engines
    """
    
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'
        })
        
    def search(self, query: str, max_results: int = 5) -> Dict:
        """
        Main search function that tries multiple sources
        """
        results = {
            'query': query,
            'timestamp': time.time(),
            'sources': [],
            'answers': [],
            'summary': '',
            'links': [],
            'related_queries': []
        }
        
        # Try DuckDuckGo first (fastest and free)
        ddg_result = self._search_duckduckgo(query)
        if ddg_result and 'summary' in ddg_result and ddg_result['summary']:
            results['sources'].append('duckduckgo')
            results['answers'].append({
                'source': 'duckduckgo',
                'content': ddg_result['summary'],
                'url': ddg_result.get('url', '')
            })
            results['summary'] = ddg_result['summary']
            
            if 'related' in ddg_result:
                results['related_queries'].extend(ddg_result['related'][:3])
        
        # Try Wikipedia for factual queries
        if len(results['summary']) < 100 or self._is_factual_query(query):
            wiki_result = self._search_wikipedia(query)
            if wiki_result and 'summary' in wiki_result and wiki_result['summary']:
                results['sources'].append('wikipedia')
                wiki_content = wiki_result['summary'][:500] + '...' if len(wiki_result['summary']) > 500 else wiki_result['summary']
                results['answers'].append({
                    'source': 'wikipedia',
                    'content': wiki_content,
                    'url': wiki_result.get('url', '')
                })
                
                if not results['summary']:
                    results['summary'] = wiki_content
                else:
                    results['summary'] += "\n\n" + wiki_content
        
        # Try web scraping as fallback
        if len(results['summary']) < 100:
            scrape_result = self._search_with_scraping(query, max_results)
            if scrape_result and 'results' in scrape_result and scrape_result['results']:
                results['sources'].append('web_scraping')
                for i, result in enumerate(scrape_result['results'][:2]):
                    results['answers'].append({
                        'source': f'web_result_{i+1}',
                        'content': result.get('snippet', ''),
                        'url': result.get('url', '')
                    })
                    results['links'].append({
                        'title': result.get('title', ''),
                        'url': result.get('url', ''),
                        'snippet': result.get('snippet', '')[:150]
                    })
                
                # Create summary from scraped results
                if not results['summary'] and scrape_result['results']:
                    snippets = [r.get('snippet', '')[:200] for r in scrape_result['results'][:2] if r.get('snippet')]
                    if snippets:
                        results['summary'] = ' '.join(snippets)
        
        # Generate final summary if needed
        if not results['summary'] and results['answers']:
            results['summary'] = self._generate_summary_from_answers(results['answers'])
        
        # Extract links from all answers
        results['links'] = self._extract_links(results['answers'])
        
        return results
    
    def _search_duckduckgo(self, query: str) -> Optional[Dict]:
        """Search using DuckDuckGo Instant Answer API"""
        try:
            url = f"https://api.duckduckgo.com/?q={quote_plus(query)}&format=json&no_html=1&skip_disambig=1"
            
            response = self.session.get(url, timeout=10)
            response.raise_for_status()
            
            data = response.json()
            
            result = {}
            
            # Extract abstract/definition
            if data.get('Abstract'):
                result['summary'] = data['Abstract']
                result['source'] = data.get('AbstractSource', 'DuckDuckGo')
                result['url'] = data.get('AbstractURL', '')
            elif data.get('Definition'):
                result['summary'] = data['Definition']
                result['source'] = data.get('DefinitionSource', 'DuckDuckGo')
                result['url'] = data.get('DefinitionURL', '')
            
            # Extract related topics
            if data.get('RelatedTopics'):
                result['related'] = []
                for topic in data['RelatedTopics'][:5]:
                    if isinstance(topic, dict) and topic.get('Text'):
                        result['related'].append(topic['Text'][:100])
            
            # Extract answer if available
            if data.get('Answer'):
                result['answer'] = data['Answer']
            
            return result if result else None
            
        except Exception as e:
            print(f"DuckDuckGo error: {e}")
            return None
    
    def _search_wikipedia(self, query: str) -> Optional[Dict]:
        """Search Wikipedia API"""
        try:
            # Search for pages
            search_url = f"https://en.wikipedia.org/w/api.php?action=query&list=search&srsearch={quote_plus(query)}&format=json&utf8=1"
            
            response = self.session.get(search_url, timeout=10)
            response.raise_for_status()
            
            data = response.json()
            
            if not data.get('query', {}).get('search'):
                return None
            
            # Get first result
            first_result = data['query']['search'][0]
            page_id = first_result['pageid']
            title = first_result['title']
            
            # Get page summary
            summary_url = f"https://en.wikipedia.org/w/api.php?action=query&prop=extracts&exintro=1&explaintext=1&pageids={page_id}&format=json"
            
            response = self.session.get(summary_url, timeout=10)
            response.raise_for_status()
            
            summary_data = response.json()
            pages = summary_data.get('query', {}).get('pages', {})
            
            if str(page_id) in pages:
                page_data = pages[str(page_id)]
                return {
                    'summary': page_data.get('extract', ''),
                    'title': title,
                    'url': f"https://en.wikipedia.org/wiki/{quote_plus(title.replace(' ', '_'))}",
                    'page_id': page_id
                }
            
            return None
            
        except Exception as e:
            print(f"Wikipedia error: {e}")
            return None
    
    def _search_with_scraping(self, query: str, max_results: int = 3) -> Optional[Dict]:
        """Fallback web scraping search"""
        try:
            # Use DuckDuckGo HTML page as search results
            url = f"https://duckduckgo.com/html/?q={quote_plus(query)}"
            
            response = self.session.get(url, timeout=10)
            response.raise_for_status()
            
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(response.text, 'html.parser')
            
            results = []
            
            # Extract search results
            for result in soup.select('.result__body')[:max_results]:
                title_elem = result.select_one('.result__title')
                link_elem = result.select_one('.result__url')
                snippet_elem = result.select_one('.result__snippet')
                
                if title_elem and link_elem:
                    title = title_elem.get_text(strip=True)
                    url = link_elem.get('href', '')
                    snippet = snippet_elem.get_text(strip=True) if snippet_elem else ''
                    
                    results.append({
                        'title': title,
                        'url': url,
                        'snippet': snippet
                    })
            
            return {'results': results} if results else None
            
        except Exception as e:
            print(f"Web scraping error: {e}")
            return None
    
    def _is_factual_query(self, query: str) -> bool:
        """Check if query is likely factual (Wikipedia would help)"""
        factual_keywords = [
            'what is', 'who is', 'define', 'meaning of', 'definition of',
            'history of', 'explain', 'how does', 'what are', 'when was'
        ]
        query_lower = query.lower()
        return any(keyword in query_lower for keyword in factual_keywords)
    
    def _generate_summary_from_answers(self, answers: List[Dict]) -> str:
        """Generate a summary from multiple answers"""
        if not answers:
            return "No information found."
        
        # Combine first 2 answers
        combined = []
        for answer in answers[:2]:
            if answer.get('content'):
                combined.append(answer['content'][:300])
        
        if combined:
            return ' '.join(combined)
        
        return "Information found but could not be summarized."
    
    def _extract_links(self, answers: List[Dict]) -> List[Dict]:
        """Extract unique links from answers"""
        links = []
        seen_urls = set()
        
        for answer in answers:
            url = answer.get('url', '')
            if url and url not in seen_urls and url.startswith('http'):
                seen_urls.add(url)
                links.append({
                    'title': answer.get('source', 'Source'),
                    'url': url,
                    'snippet': answer.get('content', '')[:150] + '...'
                })
        
        return links[:5]  # Return max 5 links

# Create singleton instance
search_api = GoogleSearchAPI()