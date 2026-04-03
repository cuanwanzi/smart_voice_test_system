from typing import Dict, List, Any, Optional, Tuple
import json
import asyncio
from datetime import datetime

from .deepseek_client import DeepSeekClient

class DeepSeekAIModel:
    """基于DeepSeek API的轻量AI模型"""
    
    def __init__(self, config: Dict):
        self.client = DeepSeekClient(config)
        self.model_name = config.get('model', 'deepseek-chat')
        
        # 提示词模板 - 移除语音助手相关模板
        self.prompt_templates = self._load_prompt_templates()
        
        # 系统角色设定 - 移除语音助手相关角色
        self.system_roles = {
            'intent_classifier': "你是一个意图分类器。请分析用户输入，返回最可能的意图类别。",
            'semantic_analyzer': "你是一个语义分析专家，需要判断两段文本是否表达相同含义。",
            'entity_extractor': "你是一个实体提取器，从用户输入中提取关键信息。",
            'test_validator': "你是一个测试结果验证专家，需要判断测试结果是否符合预期。",
            'dialogue_understander': "你是一个对话理解专家，需要理解多轮对话的上下文含义。"
        }
        
        # 性能统计
        self.stats = {
            'total_calls': 0,
            'total_tokens': 0,
            'average_latency': 0,
            'cache_hits': 0
        }
    
    def _load_prompt_templates(self) -> Dict:
        """加载提示词模板 - 移除语音助手相关模板"""
        return {
            'intent_classification': """
            请分析以下用户输入，判断其意图类别。
            
            用户输入: {user_input}
            
            上下文信息: {context}
            
            可能的意图类别:
            - weather_query: 查询天气
            - navigation_query: 导航/路线查询
            - music_control: 音乐控制（播放、暂停、切换等）
            - volume_control: 音量控制
            - air_conditioner: 空调控制
            - vehicle_status: 车辆状态查询
            - phone_call: 电话相关
            - message: 消息相关
            - general_knowledge: 一般知识问答
            - chitchat: 闲聊
            - command: 系统命令
            - other: 其他
            
            请以JSON格式返回，包含意图类别和置信度。
            """,
            
            'semantic_similarity': """
            请判断以下两段文本是否表达相同或相似的含义。
            
            文本1: {text1}
            文本2: {text2}
            
            请考虑语义层面的相似度，而不仅仅是字面匹配。
            
            请以JSON格式返回相似度分数(0-1之间)和判断理由。
            """,
            
            'entity_extraction': """
            请从以下文本中提取关键实体信息。
            
            文本: {text}
            
            需要提取的实体类型: {entity_types}
            
            请以JSON格式返回提取的实体。
            """,
            
            'test_result_validation': """
            你是一个测试结果验证专家，需要判断测试结果是否符合预期。
            
            测试步骤: {step_description}
            预期结果: {expected}
            实际结果: {actual}
            
            设备状态: {device_state}
            车辆数据: {vehicle_data}
            
            请分析实际结果是否满足预期，考虑语义层面的符合度。
            
            请以JSON格式返回验证结果，包含:
            - passed: true/false
            - confidence: 置信度(0-1)
            - reason: 判断理由
            - suggestions: 改进建议(如果有)
            """,
            
            'dialogue_understanding': """
            请理解以下多轮对话的含义和用户意图。
            
            对话历史:
            {dialogue_history}
            
            当前用户输入: {current_input}
            
            请分析:
            1. 用户在当前轮次的意图
            2. 对话的上下文关联
            3. 需要执行的操作
            
            请以JSON格式返回分析结果。
            """
        }
    
    async def predict_intent(self, text: str, context: Dict = None) -> Dict[str, float]:
        """预测意图"""
        self.stats['total_calls'] += 1
        start_time = datetime.now()
        
        # 构建消息
        messages = [
            {"role": "system", "content": self.system_roles['intent_classifier']},
            {"role": "user", "content": self.prompt_templates['intent_classification'].format(
                user_input=text,
                context=json.dumps(context, ensure_ascii=False) if context else "无"
            )}
        ]
        
        try:
            # 调用DeepSeek API
            response = await self.client.chat_completion(
                messages=messages,
                temperature=0.3,
                max_tokens=500
            )
            
            # 解析结果
            content = response['choices'][0]['message']['content']
            
            # 提取JSON
            intent_result = self._extract_json(content)
            
            if not intent_result:
                # 默认返回
                intent_result = {'intent': 'other', 'confidence': 0.5}
            
            # 更新统计
            latency = (datetime.now() - start_time).total_seconds()
            self._update_stats(latency, response.get('usage', {}))
            
            return intent_result
            
        except Exception as e:
            print(f"意图预测失败: {e}")
            return {'intent': 'error', 'confidence': 0, 'error': str(e)}
    
    async def semantic_similarity(self, text1: str, text2: str) -> float:
        """计算语义相似度"""
        messages = [
            {"role": "system", "content": self.system_roles['semantic_analyzer']},
            {"role": "user", "content": self.prompt_templates['semantic_similarity'].format(
                text1=text1,
                text2=text2
            )}
        ]
        
        try:
            response = await self.client.chat_completion(
                messages=messages,
                temperature=0.2,
                max_tokens=300
            )
            
            content = response['choices'][0]['message']['content']
            result = self._extract_json(content)
            
            if result and 'similarity' in result:
                return float(result['similarity'])
            
        except Exception as e:
            print(f"语义相似度计算失败: {e}")
        
        return 0.0
    
    async def extract_entities(self, text: str, entity_types: List[str]) -> Dict[str, List[str]]:
        """提取实体"""
        messages = [
            {"role": "system", "content": self.system_roles['entity_extractor']},
            {"role": "user", "content": self.prompt_templates['entity_extraction'].format(
                text=text,
                entity_types=json.dumps(entity_types, ensure_ascii=False)
            )}
        ]
        
        try:
            response = await self.client.chat_completion(
                messages=messages,
                temperature=0.3,
                max_tokens=400
            )
            
            content = response['choices'][0]['message']['content']
            result = self._extract_json(content)
            
            return result or {}
            
        except Exception as e:
            print(f"实体提取失败: {e}")
            return {}
    
    async def validate_test_result(self, 
                                   step_description: str,
                                   expected: Any,
                                   actual: Any,
                                   device_state: Dict = None,
                                   vehicle_data: Dict = None) -> Dict:
        """验证测试结果"""
        messages = [
            {"role": "system", "content": self.system_roles['test_validator']},
            {"role": "user", "content": self.prompt_templates['test_result_validation'].format(
                step_description=step_description,
                expected=json.dumps(expected, ensure_ascii=False),
                actual=json.dumps(actual, ensure_ascii=False),
                device_state=json.dumps(device_state, ensure_ascii=False) if device_state else "{}",
                vehicle_data=json.dumps(vehicle_data, ensure_ascii=False) if vehicle_data else "{}"
            )}
        ]
        
        try:
            response = await self.client.chat_completion(
                messages=messages,
                temperature=0.2,
                max_tokens=600
            )
            
            content = response['choices'][0]['message']['content']
            result = self._extract_json(content)
            
            return result or {
                'passed': False,
                'confidence': 0,
                'reason': '解析失败',
                'suggestions': []
            }
            
        except Exception as e:
            print(f"结果验证失败: {e}")
            return {
                'passed': False,
                'confidence': 0,
                'reason': f'AI验证出错: {str(e)}',
                'suggestions': []
            }
    
    async def understand_dialogue(self, dialogue_history: List[Dict], current_input: str) -> Dict:
        """理解对话上下文"""
        messages = [
            {"role": "system", "content": self.system_roles['dialogue_understander']},
            {"role": "user", "content": self.prompt_templates['dialogue_understanding'].format(
                dialogue_history=json.dumps(dialogue_history, ensure_ascii=False),
                current_input=current_input
            )}
        ]
        
        try:
            response = await self.client.chat_completion(
                messages=messages,
                temperature=0.3,
                max_tokens=500
            )
            
            content = response['choices'][0]['message']['content']
            result = self._extract_json(content)
            
            return result or {
                'intent': 'unknown',
                'context_related': False,
                'action': None
            }
            
        except Exception as e:
            print(f"对话理解失败: {e}")
            return {
                'intent': 'unknown',
                'context_related': False,
                'action': None,
                'error': str(e)
            }
    
    # 移除 generate_response 方法
    
    async def batch_validate(self, test_results: List[Dict]) -> List[Dict]:
        """批量验证测试结果"""
        inputs = []
        for result in test_results:
            inputs.append({
                'messages': [
                    {"role": "system", "content": self.system_roles['test_validator']},
                    {"role": "user", "content": self.prompt_templates['test_result_validation'].format(
                        step_description=result.get('description', ''),
                        expected=json.dumps(result.get('expected', {}), ensure_ascii=False),
                        actual=json.dumps(result.get('actual', {}), ensure_ascii=False),
                        device_state=json.dumps(result.get('device_state', {}), ensure_ascii=False),
                        vehicle_data=json.dumps(result.get('vehicle_data', {}), ensure_ascii=False)
                    )}
                ],
                'temperature': 0.2,
                'max_tokens': 600
            })
        
        responses = await self.client.batch_process(inputs, batch_size=3)
        
        results = []
        for response in responses:
            if 'error' in response:
                results.append({'passed': False, 'error': response['error']})
            else:
                content = response.get('choices', [{}])[0].get('message', {}).get('content', '{}')
                results.append(self._extract_json(content) or {'passed': False})
        
        return results
    
    def _extract_json(self, text: str) -> Optional[Dict]:
        """从文本中提取JSON"""
        import re
        
        # 查找JSON代码块
        json_pattern = r'```json\s*([\s\S]*?)\s*```'
        matches = re.findall(json_pattern, text)
        
        if matches:
            try:
                return json.loads(matches[0])
            except:
                pass
        
        # 查找大括号包围的内容
        brace_pattern = r'\{[\s\S]*\}'
        matches = re.findall(brace_pattern, text)
        
        for match in matches:
            try:
                return json.loads(match)
            except:
                continue
        
        return None
    
    def _update_stats(self, latency: float, usage: Dict) -> None:
        """更新统计信息"""
        self.stats['total_tokens'] += usage.get('total_tokens', 0)
        
        # 更新平均延迟
        total_calls = self.stats['total_calls']
        avg = self.stats['average_latency']
        self.stats['average_latency'] = (avg * (total_calls - 1) + latency) / total_calls
    
    def get_stats(self) -> Dict:
        """获取统计信息"""
        return {
            **self.stats,
            'cost_info': self.client.get_cost_info()
        }
    
    def clear_cache(self) -> None:
        """清除缓存"""
        self.client.clear_cache()