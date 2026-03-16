import aiohttp
import asyncio
from typing import Dict, List, Any, Optional, AsyncGenerator
from datetime import datetime
import json
import hashlib

class DeepSeekClient:
    """DeepSeek API客户端 - 封装API调用"""
    
    def __init__(self, config: Dict):
        self.api_key = config.get('api_key')
        self.base_url = config.get('base_url', 'https://api.deepseek.com')
        self.model = config.get('model', 'deepseek-chat')
        self.timeout = config.get('timeout', 30)
        self.max_retries = config.get('max_retries', 3)
        self.cache_enabled = config.get('cache_enabled', True)
        self.cache = {}
        
        # 成本控制
        self.cost_config = {
            'max_tokens_per_request': config.get('max_tokens', 2000),
            'cost_per_1k_tokens': config.get('cost_per_1k_tokens', 0.001),
            'daily_budget': config.get('daily_budget', 10.0),
            'current_cost': 0.0
        }
        
    async def chat_completion(self, 
                              messages: List[Dict], 
                              temperature: float = 0.7,
                              max_tokens: int = 1000,
                              stream: bool = False) -> Dict:
        """聊天补全接口"""
        
        # 检查缓存
        cache_key = self._generate_cache_key(messages, temperature, max_tokens)
        if self.cache_enabled and cache_key in self.cache:
            return self.cache[cache_key]
        
        # 准备请求
        headers = {
            'Authorization': f'Bearer {self.api_key}',
            'Content-Type': 'application/json'
        }
        
        payload = {
            'model': self.model,
            'messages': messages,
            'temperature': temperature,
            'max_tokens': max_tokens,
            'stream': stream
        }
        
        # 执行请求（带重试）
        for attempt in range(self.max_retries):
            try:
                async with aiohttp.ClientSession() as session:
                    async with session.post(
                        f'{self.base_url}/chat/completions',
                        headers=headers,
                        json=payload,
                        timeout=self.timeout
                    ) as response:
                        
                        if response.status == 200:
                            result = await response.json()
                            
                            # 更新成本
                            self._update_cost(result)
                            
                            # 缓存结果
                            if self.cache_enabled:
                                self.cache[cache_key] = result
                            
                            return result
                        else:
                            error_text = await response.text()
                            if attempt < self.max_retries - 1:
                                await asyncio.sleep(2 ** attempt)  # 指数退避
                                continue
                            raise Exception(f"API调用失败: {response.status} - {error_text}")
                            
            except Exception as e:
                if attempt < self.max_retries - 1:
                    await asyncio.sleep(2 ** attempt)
                else:
                    raise e
    
    async def stream_chat(self, 
                          messages: List[Dict],
                          temperature: float = 0.7) -> AsyncGenerator[str, None]:
        """流式聊天接口"""
        
        headers = {
            'Authorization': f'Bearer {self.api_key}',
            'Content-Type': 'application/json'
        }
        
        payload = {
            'model': self.model,
            'messages': messages,
            'temperature': temperature,
            'stream': True
        }
        
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f'{self.base_url}/chat/completions',
                headers=headers,
                json=payload,
                timeout=self.timeout
            ) as response:
                
                async for line in response.content:
                    if line:
                        line = line.decode('utf-8').strip()
                        if line.startswith('data: '):
                            data = line[6:]
                            if data != '[DONE]':
                                try:
                                    chunk = json.loads(data)
                                    if chunk.get('choices'):
                                        delta = chunk['choices'][0].get('delta', {})
                                        if 'content' in delta:
                                            yield delta['content']
                                except:
                                    pass
    
    async def batch_process(self, 
                           inputs: List[Dict],
                           batch_size: int = 5) -> List[Dict]:
        """批量处理多个请求"""
        results = []
        
        # 分批处理
        for i in range(0, len(inputs), batch_size):
            batch = inputs[i:i+batch_size]
            batch_tasks = []
            
            for input_data in batch:
                task = self.chat_completion(
                    messages=input_data.get('messages', []),
                    temperature=input_data.get('temperature', 0.7),
                    max_tokens=input_data.get('max_tokens', 1000)
                )
                batch_tasks.append(task)
            
            # 并发执行批次
            batch_results = await asyncio.gather(*batch_tasks, return_exceptions=True)
            
            # 处理结果
            for j, result in enumerate(batch_results):
                if isinstance(result, Exception):
                    results.append({'error': str(result)})
                else:
                    results.append(result)
            
            # 批次间隔
            if i + batch_size < len(inputs):
                await asyncio.sleep(0.5)
        
        return results
    
    def _generate_cache_key(self, messages: List[Dict], temperature: float, max_tokens: int) -> str:
        """生成缓存键"""
        content = json.dumps(messages, sort_keys=True) + f"{temperature}_{max_tokens}"
        return hashlib.md5(content.encode()).hexdigest()
    
    def _update_cost(self, result: Dict) -> None:
        """更新成本统计"""
        if 'usage' in result:
            total_tokens = result['usage'].get('total_tokens', 0)
            cost = (total_tokens / 1000) * self.cost_config['cost_per_1k_tokens']
            self.cost_config['current_cost'] += cost
    
    def get_cost_info(self) -> Dict:
        """获取成本信息"""
        return {
            'current_cost': round(self.cost_config['current_cost'], 4),
            'daily_budget': self.cost_config['daily_budget'],
            'remaining_budget': round(self.cost_config['daily_budget'] - self.cost_config['current_cost'], 4),
            'cache_size': len(self.cache)
        }
    
    def clear_cache(self) -> None:
        """清除缓存"""
        self.cache.clear()