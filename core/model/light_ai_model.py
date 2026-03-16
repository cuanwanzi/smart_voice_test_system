# core/light_ai_model.py
import numpy as np
from typing import Dict, List, Any, Optional, Tuple
from collections import Counter
import re
from difflib import SequenceMatcher

class LightAIModel:
    """轻量AI模型 - 快速智能判断，不依赖大模型"""
    
    def __init__(self):
        self.models = {}
        self.vocabularies = {}
        self.embeddings = {}
        self.patterns = {}
        self.thresholds = {
            'similarity': 0.75,
            'confidence': 0.8,
            'intent': 0.7
        }
    
    def load_model(self, model_name: str, model_path: str = None) -> None:
        """加载模型"""
        if model_name == 'intent_classifier':
            self._load_intent_classifier(model_path)
        elif model_name == 'semantic_similarity':
            self._load_semantic_model(model_path)
        elif model_name == 'keyword_matcher':
            self._load_keyword_matcher(model_path)
        elif model_name == 'entity_recognizer':
            self._load_entity_recognizer(model_path)
    
    def _load_intent_classifier(self, model_path: str = None) -> None:
        """加载意图分类器"""
        self.models['intent_classifier'] = {
            'type': 'rule_based',
            'intents': {
                'weather_query': ['天气', '气温', '下雨', '晴天', '温度'],
                'navigation_query': ['导航', '去', '路线', '地图', '怎么走'],
                'music_control': ['音乐', '歌曲', '播放', '暂停', '下一首'],
                'volume_control': ['音量', '大声', '小声', '静音'],
                'air_conditioner': ['空调', '温度', '冷', '热', '通风'],
                'vehicle_status': ['状态', '油耗', '里程', '胎压', '电量']
            }
        }
    
    def _load_semantic_model(self, model_path: str = None) -> None:
        """加载语义相似度模型"""
        self.models['semantic_similarity'] = {
            'type': 'tfidf',
            'corpus': []
        }
    
    def _load_keyword_matcher(self, model_path: str = None) -> None:
        """加载关键词匹配器"""
        self.models['keyword_matcher'] = {
            'type': 'regex',
            'patterns': {}
        }
    
    def _load_entity_recognizer(self, model_path: str = None) -> None:
        """加载实体识别器"""
        self.models['entity_recognizer'] = {
            'type': 'pattern',
            'entities': {
                'city': ['北京', '上海', '广州', '深圳'],
                'number': r'\d+',
                'time': r'今天|明天|后天|现在'
            }
        }
    
    def predict_intent(self, text: str, context: Dict = None) -> Dict[str, float]:
        """预测意图"""
        model = self.models.get('intent_classifier')
        if not model:
            return {}
        
        text = text.lower()
        results = {}
        
        # 基于关键词的简单意图分类
        for intent, keywords in model['intents'].items():
            score = 0
            for keyword in keywords:
                if keyword in text:
                    score += 1
            
            if score > 0:
                results[intent] = min(score / len(keywords), 1.0)
        
        # 考虑上下文
        if context and context.get('last_intent'):
            last_intent = context['last_intent']
            if last_intent in results:
                results[last_intent] = min(results[last_intent] + 0.1, 1.0)
        
        # 归一化
        total = sum(results.values())
        if total > 0:
            results = {k: v/total for k, v in results.items()}
        
        return results
    
    def calculate_similarity(self, text1: str, text2: str) -> float:
        """计算文本相似度"""
        # 使用SequenceMatcher计算相似度
        return SequenceMatcher(None, text1, text2).ratio()
    
    def semantic_similarity(self, text1: str, text2: str) -> float:
        """语义相似度计算"""
        model = self.models.get('semantic_similarity')
        if not model:
            return self.calculate_similarity(text1, text2)
        
        # 简化的语义相似度（基于词重叠）
        words1 = set(text1.split())
        words2 = set(text2.split())
        
        if not words1 or not words2:
            return 0.0
        
        intersection = words1.intersection(words2)
        union = words1.union(words2)
        
        return len(intersection) / len(union)
    
    def extract_keywords(self, text: str, top_k: int = 5) -> List[str]:
        """提取关键词"""
        # 简单的关键词提取（基于词频）
        words = re.findall(r'\w+', text.lower())
        word_freq = Counter(words)
        
        # 过滤停用词
        stop_words = {'的', '了', '在', '是', '和', '与', '这', '那'}
        filtered = {w: f for w, f in word_freq.items() if w not in stop_words}
        
        # 返回频率最高的词
        return [w for w, _ in sorted(filtered.items(), key=lambda x: x[1], reverse=True)[:top_k]]
    
    def recognize_entities(self, text: str) -> Dict[str, List[str]]:
        """识别实体"""
        model = self.models.get('entity_recognizer')
        if not model:
            return {}
        
        entities = {}
        
        for entity_name, pattern in model['entities'].items():
            if isinstance(pattern, list):
                # 列表匹配
                matches = [p for p in pattern if p in text]
                if matches:
                    entities[entity_name] = matches
            else:
                # 正则匹配
                matches = re.findall(pattern, text)
                if matches:
                    entities[entity_name] = list(matches)
        
        return entities
    
    def match_pattern(self, text: str, pattern_name: str) -> bool:
        """匹配预定义模式"""
        model = self.models.get('keyword_matcher')
        if not model:
            return False
        
        pattern = model['patterns'].get(pattern_name)
        if not pattern:
            return False
        
        return bool(re.search(pattern, text, re.IGNORECASE))
    
    def fuzzy_match(self, target: str, candidates: List[str], threshold: float = None) -> List[Tuple[str, float]]:
        """模糊匹配"""
        if threshold is None:
            threshold = self.thresholds['similarity']
        
        results = []
        for candidate in candidates:
            similarity = self.calculate_similarity(target, candidate)
            if similarity >= threshold:
                results.append((candidate, similarity))
        
        return sorted(results, key=lambda x: x[1], reverse=True)
    
    def predict_confidence(self, result: Any, expected: Any) -> float:
        """预测置信度"""
        if isinstance(result, str) and isinstance(expected, str):
            return self.semantic_similarity(result, expected)
        elif isinstance(result, (int, float)) and isinstance(expected, (int, float)):
            # 数值接近度
            if expected == 0:
                return 1.0 if result == 0 else 0.0
            ratio = min(result, expected) / max(result, expected)
            return ratio
        elif isinstance(result, dict) and isinstance(expected, dict):
            # 字典匹配度
            matches = 0
            total = len(expected)
            for key, value in expected.items():
                if key in result and result[key] == value:
                    matches += 1
            return matches / total if total > 0 else 1.0
        
        return 1.0 if result == expected else 0.0
    
    def set_threshold(self, threshold_type: str, value: float) -> None:
        """设置阈值"""
        if threshold_type in self.thresholds:
            self.thresholds[threshold_type] = value
    
    def get_threshold(self, threshold_type: str) -> float:
        """获取阈值"""
        return self.thresholds.get(threshold_type, 0.8)