import json
import os
from typing import List, Dict

GENRE_REF = {
    'hip_hop_rap': {
        'keywords': ['rap', 'hip hop', 'hiphop', 'mc', 'flow', 'verse', 'bars', 'beat', 'rhyme'],
        'tempo_range': (70, 120),
        'words_per_sec_range': (3.0, 8.0)
    },
    'pop': {
        'keywords': ['pop', 'catchy', 'hook', 'chorus', 'melody'],
        'tempo_range': (100, 140),
        'words_per_sec_range': (2.0, 5.0)
    },
    'rock': {
        'keywords': ['rock', 'guitar', 'drums', 'electric', 'band'],
        'tempo_range': (100, 160),
        'words_per_sec_range': (2.0, 6.0)
    },
    'edm_dance': {
        'keywords': ['dance', 'edm', 'electronic', 'beat', 'drop', 'bass'],
        'tempo_range': (120, 150),
        'words_per_sec_range': (1.0, 4.0)
    },
    'rb_soul': {
        'keywords': ['soul', 'r&b', 'rnb', 'smooth', 'groove'],
        'tempo_range': (70, 100),
        'words_per_sec_range': (2.0, 5.0)
    },
    'spoken_word': {
        'keywords': ['spoken', 'poetry', 'narrative', 'story'],
        'tempo_range': (60, 100),
        'words_per_sec_range': (2.0, 4.0)
    }
}

def load_keywords() -> Dict:
    keywords_path = os.path.join(os.path.dirname(__file__), 'keywords.json')
    with open(keywords_path, 'r') as f:
        return json.load(f)

def infer_genre(lyrics: str, tempo_bpm: float, words_per_sec: float) -> str:
    lyrics_lower = lyrics.lower()
    
    scores = {}
    for genre, criteria in GENRE_REF.items():
        score = 0.0
        
        keyword_matches = sum(1 for kw in criteria['keywords'] if kw in lyrics_lower)
        score += keyword_matches * 0.4
        
        tempo_min, tempo_max = criteria['tempo_range']
        if tempo_min <= tempo_bpm <= tempo_max:
            score += 0.3
        
        wps_min, wps_max = criteria['words_per_sec_range']
        if wps_min <= words_per_sec <= wps_max:
            score += 0.3
        
        scores[genre] = score
    
    if not scores or max(scores.values()) == 0:
        return 'pop'
    
    return max(scores, key=scores.get)

def extract_mood(lyrics: str) -> List[str]:
    keywords_data = load_keywords()
    mood_keywords = keywords_data.get('mood_keywords', {})
    
    lyrics_lower = lyrics.lower()
    mood_scores = {}
    
    for mood, keywords in mood_keywords.items():
        matches = sum(1 for kw in keywords if kw in lyrics_lower)
        if matches > 0:
            mood_scores[mood] = matches
    
    if not mood_scores:
        return ['neutral']
    
    sorted_moods = sorted(mood_scores.items(), key=lambda x: x[1], reverse=True)
    return [mood for mood, _ in sorted_moods[:3]]

def extract_themes(lyrics: str) -> List[str]:
    keywords_data = load_keywords()
    theme_keywords = keywords_data.get('theme_keywords', {})
    
    lyrics_lower = lyrics.lower()
    theme_scores = {}
    
    for theme, keywords in theme_keywords.items():
        matches = sum(1 for kw in keywords if kw in lyrics_lower)
        if matches > 0:
            theme_scores[theme] = matches
    
    if not theme_scores:
        return []
    
    sorted_themes = sorted(theme_scores.items(), key=lambda x: x[1], reverse=True)
    return [theme for theme, _ in sorted_themes[:5]]

def detect_narrative_pov(lyrics: str) -> str:
    lyrics_lower = lyrics.lower()
    
    first_person = ['i ', 'i\'m', 'i\'ve', 'i\'ll', 'me ', 'my ', 'myself', 'we ', 'we\'re', 'us ', 'our ']
    second_person = ['you ', 'you\'re', 'you\'ve', 'you\'ll', 'your ', 'yourself', 'yours']
    third_person = ['he ', 'she ', 'they ', 'him ', 'her ', 'them ', 'his ', 'hers ', 'their ']
    
    first_count = sum(1 for word in first_person if word in lyrics_lower)
    second_count = sum(1 for word in second_person if word in lyrics_lower)
    third_count = sum(1 for word in third_person if word in lyrics_lower)
    
    if first_count > second_count and first_count > third_count:
        return 'first person'
    elif second_count > first_count and second_count > third_count:
        return 'second person'
    elif third_count > first_count and third_count > second_count:
        return 'third person'
    else:
        return 'mixed'

