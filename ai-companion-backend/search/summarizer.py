import re
from typing import List, Dict

class TextSummarizer:
    """
    Simple text summarizer for search results
    """
    
    @staticmethod
    def summarize(text: str, max_length: int = 500) -> str:
        """Summarize text to specified length"""
        if not text:
            return ""
        
        # Clean the text
        text = re.sub(r'\s+', ' ', text).strip()
        
        # If text is already short enough, return as is
        if len(text) <= max_length:
            return text
        
        # Try to cut at sentence boundary
        sentences = re.split(r'[.!?]+', text)
        
        summary = ""
        for sentence in sentences:
            if len(summary) + len(sentence) <= max_length:
                summary += sentence + '. '
            else:
                break
        
        # If no complete sentences fit, truncate
        if not summary:
            summary = text[:max_length-3] + '...'
        
        return summary.strip()
    
    @staticmethod
    def combine_summaries(summaries: List[str], max_length: int = 500) -> str:
        """Combine multiple summaries into one"""
        if not summaries:
            return "No information available."
        
        # Remove empty summaries
        valid_summaries = [s for s in summaries if s]
        
        if not valid_summaries:
            return "No information available."
        
        # If only one summary, return it (truncated if needed)
        if len(valid_summaries) == 1:
            return TextSummarizer.summarize(valid_summaries[0], max_length)
        
        # Combine and summarize
        combined = " ".join(valid_summaries)
        return TextSummarizer.summarize(combined, max_length)
    
    @staticmethod
    def extract_key_points(text: str, max_points: int = 3) -> List[str]:
        """Extract key points from text"""
        if not text:
            return []
        
        # Split into sentences
        sentences = re.split(r'[.!?]+', text)
        
        # Filter and clean sentences
        key_points = []
        for sentence in sentences:
            sentence = sentence.strip()
            if (len(sentence) > 20 and  # Not too short
                not sentence.startswith('According to') and
                not sentence.startswith('Source:') and
                len(key_points) < max_points):
                key_points.append(sentence + '.')
        
        return key_points[:max_points]