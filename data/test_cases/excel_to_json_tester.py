"""
Excel转JSON转换器 - 语音测试用例

核心逻辑：
- "语音输入'XXX'" 操作 -> voice_output (TTS播报模拟用户输入)
- 自动生成对应的验证步骤
- 支持免唤醒测试场景
- 当一个步骤对应多个预期结果时，自动合并所有验证点
- 区分验证类型：
  - tts_callback: 验证TTS播报后的回调（验证播报文本）
  - tts_asr_verify: 录制系统TTS播报，通过ASR识别验证
"""

import json
import argparse
import sys
import re
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional, Tuple
import pandas as pd


class StepWithValidation:
    """带验证的步骤"""
    
    def __init__(self, step_index: int, step_text: str, expected_result: str = None):
        self.index = step_index
        self.step_text = step_text
        self.expected_result = expected_result
        self.step_type = self._detect_type()
        self.step_data = self._parse_step_data()
    
    def _detect_type(self) -> str:
        """检测步骤类型"""
        text = self.step_text
        
        if any(kw in text for kw in ['语音输入', '唤醒', '免唤醒', '说', '输入']):
            return 'voice_output'  # TTS播报模拟用户输入
        
        if any(kw in text for kw in ['播报', 'TTS', '语音输出', '系统说', '提示', '反馈']):
            return 'voice_verify'
        
        if '等待' in text:
            return 'wait'
        
        if any(kw in text for kw in ['检查', '验证', '确认']):
            return 'check'
        
        if any(kw in text for kw in ['点击', '打开', '关闭']):
            return 'action'
        
        return 'action'
    
    def _parse_step_data(self) -> Dict:
        """解析步骤数据"""
        data = {'description': self.step_text}
        
        if self.step_type == 'voice_output':
            tts_text = self._extract_tts_text(self.step_text)
            data.update({
                'tts_text': tts_text,
                'tts_voice': 'xiaoyun',
                'wait_for_complete': True,
                'wait_for_response': 3.0,
                'response_duration': 5.0
            })
        elif self.step_type == 'voice_verify':
            data.update({
                'expected_text': self._extract_expected_text(self.step_text),
                'confidence_threshold': 0.7,
                'duration': 5.0
            })
        elif self.step_type == 'wait':
            data['time'] = self._extract_wait_time(self.step_text)
        elif self.step_type == 'check':
            data['condition'] = self._extract_condition(self.step_text)
        else:
            data['action'] = self._extract_action(self.step_text)
        
        return data
    
    def _extract_tts_text(self, text: str) -> str:
        """提取TTS播报文本（模拟用户输入的内容）"""
        quoted = re.findall(r'[‘“"](.+?)[’”"]', text)
        if quoted:
            return quoted[0]
        
        match = re.search(r'输入[\'"]?([^\'"]+)[\'"]?', text)
        if match:
            return match.group(1)
        
        match = re.search(r'说[\'"]?([^\'"]+)[\'"]?', text)
        if match:
            return match.group(1)
        
        match = re.search(r'唤醒[\'"]?([^\'"]+)[\'"]?', text)
        if match:
            return match.group(1)
        
        cleaned = re.sub(r'^(语音输入|唤醒|免唤醒|说|输入)', '', text)
        return cleaned.strip()[:50]
    
    def _extract_expected_text(self, text: str) -> str:
        """提取期望的响应文本"""
        quoted = re.findall(r'[‘“"](.+?)[’”"]', text)
        if len(quoted) > 1:
            return quoted[1]
        if quoted:
            return quoted[0]
        
        match = re.search(r'播报[\'"]?([^\'"]+)[\'"]?', text)
        if match:
            return match.group(1)
        
        match = re.search(r'TTS[\'"]?([^\'"]+)[\'"]?', text)
        if match:
            return match.group(1)
        
        return ""
    
    def _extract_wait_time(self, text: str) -> float:
        """提取等待时间"""
        match = re.search(r'(\d+(?:\.\d+)?)\s*秒', text)
        if match:
            return float(match.group(1))
        match = re.search(r'等待(\d+)', text)
        if match:
            return float(match.group(1))
        return 1.0
    
    def _extract_condition(self, text: str) -> str:
        """提取检查条件"""
        cleaned = re.sub(r'^(检查|验证|确认)', '', text)
        return cleaned.strip()
    
    def _extract_action(self, text: str) -> str:
        """提取动作"""
        cleaned = re.sub(r'^语音输入[\'"]?', '', text)
        cleaned = cleaned.strip()
        return cleaned[:50] if cleaned else text[:50]
    
    def to_dict(self) -> Dict:
        return {
            'step_index': self.index,
            'name': f'步骤{self.index + 1}',
            'type': self.step_type,
            **self.step_data
        }


class StepValidationPair:
    """步骤-验证对"""
    
    def __init__(self, step: StepWithValidation, validation: Dict = None):
        self.step = step
        self.validation = validation or {}
    
    def to_dict(self) -> Dict:
        result = {'step': self.step.to_dict()}
        if self.validation:
            result['validation'] = self.validation
        return result


class OptimizedTestCase:
    """优化版测试用例"""
    
    def __init__(
        self,
        case_id: str,
        name: str,
        category: str,
        priority: str,
        step_validation_pairs: List[StepValidationPair],
        preconditions: List[Dict] = None,
        test_env: str = '实车',
        timeout: int = 60,
        retry_count: int = 1
    ):
        self.case_id = case_id
        self.name = name
        self.category = category
        self.priority = priority
        self.step_validation_pairs = step_validation_pairs
        self.preconditions = preconditions or []
        self.test_env = test_env
        self.timeout = timeout
        self.retry_count = retry_count
        self.created_time = datetime.now().isoformat()
    
    def to_dict(self) -> Dict:
        return {
            'case_id': self.case_id,
            'name': self.name,
            'description': self.name,
            'category': self.category,
            'priority': self.priority,
            'preconditions': self.preconditions,
            'step_validation_pairs': [pair.to_dict() for pair in self.step_validation_pairs],
            'test_env': self.test_env,
            'timeout': self.timeout,
            'retry_count': self.retry_count,
            'voice_enabled': self._has_voice_steps(),
            'tags': self._generate_tags(),
            'created_time': self.created_time
        }
    
    def _has_voice_steps(self) -> bool:
        for pair in self.step_validation_pairs:
            if pair.step.step_type.startswith('voice'):
                return True
        return False
    
    def _generate_tags(self) -> List[str]:
        tags = [self.category, self.priority]
        if self._has_voice_steps():
            tags.append('voice_test')
        return tags


class OptimizedExcelConverter:
    """Excel转JSON转换器"""
    
    def __init__(self, excel_path: str, sheet_name: int = 0):
        self.excel_path = Path(excel_path)
        self.sheet_name = sheet_name
        self.df = None
        self.column_mapping = {}
        
    def load_excel(self) -> bool:
        try:
            print(f"📂 加载Excel: {self.excel_path}")
            self.df = pd.read_excel(self.excel_path, sheet_name=self.sheet_name)
            self.df.columns = [str(col).strip() for col in self.df.columns]
            self._auto_detect_columns()
            print(f"✅ 加载成功，共 {len(self.df)} 行")
            return True
        except Exception as e:
            print(f"❌ 加载失败: {e}")
            return False
    
    def _auto_detect_columns(self):
        column_mapping = {
            'case_id': ['用例编号', '编号', 'ID', 'case_id'],
            'name': ['用例名称', '名称', '标题', 'name'],
            'category': ['分类', '类别', '模块', 'category'],
            'priority': ['优先级', 'priority', 'P级'],
            'preconditions': ['前置条件', '前提条件', 'precondition'],
            'steps': ['操作步骤', '测试步骤', '步骤', 'steps'],
            'expected_results': ['预期结果', '期望结果', '预期', 'expected'],
            'test_env': ['测试环境', '环境', 'env']
        }
        
        for key, possible_names in column_mapping.items():
            for col in self.df.columns:
                if col in possible_names:
                    self.column_mapping[key] = col
                    print(f"  识别列: {key} -> {col}")
                    break
    
    def _parse_preconditions(self, text: str) -> List[Dict]:
        if pd.isna(text) or not text:
            return []
        
        preconditions = []
        lines = str(text).replace('\r\n', '\n').replace('\r', '\n').split('\n')
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            cleaned = re.sub(r'^\d+[\.、]\s*', '', line)
            preconditions.append({
                'type': 'precondition',
                'name': cleaned[:50],
                'description': cleaned,
                'action': 'check'
            })
        
        return preconditions
    
    def _parse_steps_list(self, text: str) -> List[str]:
        if pd.isna(text) or not text:
            return []
        
        steps = []
        lines = str(text).replace('\r\n', '\n').replace('\r', '\n').split('\n')
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            cleaned = re.sub(r'^\d+[\.、]\s*', '', line)
            if cleaned:
                steps.append(cleaned)
            elif line:
                steps.append(line)
        
        return steps
    
    def _parse_expected_list(self, text: str) -> List[str]:
        if pd.isna(text) or not text:
            return []
        
        expectations = []
        lines = str(text).replace('\r\n', '\n').replace('\r', '\n').split('\n')
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            cleaned = re.sub(r'^\d+[\.、]\s*', '', line)
            if cleaned:
                expectations.append(cleaned)
            elif line:
                expectations.append(line)
        
        return expectations
    
    def _split_validation_points(self, expected_text: str) -> List[Dict]:
        """
        将预期结果拆分为多个验证点
        
        返回格式: [{'type': 'tts_callback', 'text': '...'}, {'type': 'tts_asr_verify', 'text': '...'}]
        
        验证类型说明：
        - tts_callback: TTS播报后的回调验证（验证系统播报的文本是否正确）
        - tts_asr_verify: 录制系统TTS播报，通过ASR识别验证内容
        """
        if not expected_text:
            return []
        
        validation_points = []
        
        # 按分号分割
        if '；' in expected_text or ';' in expected_text:
            raw_parts = re.split(r'[；;]', expected_text)
        else:
            parts_by_num = re.split(r'\d+[\.、]\s*', expected_text)
            if len(parts_by_num) > 1:
                raw_parts = parts_by_num
            else:
                raw_parts = expected_text.split('\n')
        
        for part in raw_parts:
            part = part.strip()
            if not part:
                continue
            
            point_type = self._detect_validation_point_type(part)
            validation_points.append({
                'type': point_type,
                'text': part
            })
        
        if not validation_points:
            validation_points.append({
                'type': 'state_verify',
                'text': expected_text
            })
        
        return validation_points
    
    def _detect_validation_point_type(self, text: str) -> str:
        """
        检测验证点类型
        
        - tts_callback: 包含"识别语述"、"正确识别"等关键词 → 验证TTS播出的内容是否正确
        - tts_asr_verify: 包含"播报"、"TTS"、"语音输出"等关键词 → 录制音频通过ASR验证
        - ui_verify: 界面验证
        - state_verify: 状态验证
        """
        # TTS回调验证：验证系统播报的内容（通过回调获取）
        callback_keywords = ['识别语述', '正确识别', '识别到', '语述']
        for kw in callback_keywords:
            if kw in text:
                return 'tts_callback'
        
        # TTS ASR验证：需要录制系统播报并通过ASR识别验证
        asr_verify_keywords = ['播报', 'TTS', '语音输出', '伴有语音', '系统说', '反馈说', '聆听界面']
        for kw in asr_verify_keywords:
            if kw in text:
                return 'tts_asr_verify'
        
        # UI验证
        ui_keywords = ['界面', '页面', '跳转', '显示', '打开', '关闭', '窗口', '进入']
        for kw in ui_keywords:
            if kw in text:
                return 'ui_verify'
        
        return 'state_verify'
    
    def _extract_quoted_text(self, text: str) -> str:
        """提取引号内的文本"""
        quoted = re.findall(r'[‘“"](.+?)[’”"]', text)
        if quoted:
            return quoted[0]
        return ""
    
    def _extract_tts_parts(self, text: str) -> Dict:
        """
        从文本中提取TTS播报内容，支持分隔符
        
        例如: "在那 | 来啦 | 有什么可以帮您 | 请吩咐" -> {'parts': ['在那', '来啦', ...], 'match_mode': 'any_part'}
        """
        # 查找引号内的TTS内容
        tts_text = self._extract_quoted_text(text)
        if not tts_text:
            # 直接查找TTS关键词后的内容
            patterns = [
                r'TTS[\'‘“](.+?)[\'’”]',
                r'语音TTS[\'‘“](.+?)[\'’”]',
                r'伴有语音TTS[\'‘“](.+?)[\'’”]',
                r'播报[\'‘“]?(.+?)[\'’”]?(?=[，。；]|$)',
            ]
            for pattern in patterns:
                match = re.search(pattern, text)
                if match:
                    tts_text = match.group(1).strip()
                    tts_text = re.sub(r'[。，、；]$', '', tts_text)
                    break
        
        if not tts_text:
            return None
        
        # 处理分隔符
        if '|' in tts_text:
            parts = [p.strip() for p in tts_text.split('|')]
            return {
                'original': tts_text,
                'parts': parts,
                'match_mode': 'any_part',
                'min_matches': 1
            }
        
        separators = ['，', '、', '；', ' ', ',']
        for sep in separators:
            if sep in tts_text:
                parts = [p.strip() for p in tts_text.split(sep)]
                if len(parts) >= 2:
                    return {
                        'original': tts_text,
                        'parts': parts,
                        'match_mode': 'any_part',
                        'min_matches': 1
                    }
        
        return {
            'original': tts_text,
            'parts': [tts_text],
            'match_mode': 'exact'
        }
    
    def _extract_callback_text(self, text: str) -> str:
        """提取TTS回调验证的期望文本"""
        # 查找引号内的内容
        quoted = self._extract_quoted_text(text)
        if quoted:
            return quoted
        
        # 查找"语述"后面的内容
        match = re.search(r'语述[\'‘“]?(.+?)[\'’”]?(?=[，。；]|$)', text)
        if match:
            return match.group(1).strip()
        
        return ""
    
    def _create_validation_for_step(self, step_text: str, expected_text: str) -> Dict:
        """
        为步骤创建验证对象
        
        根据验证点类型创建不同的验证配置：
        - tts_callback: 验证TTS播报回调（比较播报文本）
        - tts_asr_verify: 录制系统音频，通过ASR识别验证
        """
        if pd.isna(expected_text) or not expected_text:
            return {}
        
        # 拆分验证点
        validation_points = self._split_validation_points(expected_text)
        
        # 分类验证点
        tts_callback_points = [p for p in validation_points if p['type'] == 'tts_callback']
        tts_asr_points = [p for p in validation_points if p['type'] == 'tts_asr_verify']
        ui_points = [p for p in validation_points if p['type'] == 'ui_verify']
        state_points = [p for p in validation_points if p['type'] == 'state_verify']
        
        # 构建验证对象
        validation = {
            'type': 'multi_verify' if len(validation_points) > 1 else validation_points[0]['type'] if validation_points else 'state',
            'description': expected_text,
            'validation_points': validation_points,
            'assertions': [
                {'type': 'is_true', 'actual': 'success', 'message': p['text'][:100]}
                for p in validation_points
            ]
        }
        
        # 处理TTS回调验证（验证TTS播出的文本）
        if tts_callback_points:
            callback_texts = []
            for point in tts_callback_points:
                text = self._extract_callback_text(point['text'])
                if text:
                    callback_texts.append(text)
            
            if callback_texts:
                validation['tts_callback_verify'] = {
                    'enabled': True,
                    'verify_type': 'tts_callback',
                    'description': '验证TTS播报回调内容',
                    'expected_texts': callback_texts,
                    'match_mode': 'contains',
                    'confidence_threshold': 0.7
                }
                print(f"      🔔 TTS回调验证: 期望播报 {callback_texts}")
        
        # 处理TTS ASR验证（录制音频识别验证）
        if tts_asr_points:
            tts_configs = []
            for point in tts_asr_points:
                tts_parts = self._extract_tts_parts(point['text'])
                if tts_parts:
                    tts_configs.append(tts_parts)
            
            if tts_configs:
                validation['tts_asr_verify'] = {
                    'enabled': True,
                    'verify_type': 'tts_asr_verify',
                    'description': '录制系统TTS播报并通过ASR识别验证',
                    'expected_tts': tts_configs[0] if len(tts_configs) == 1 else tts_configs,
                    'confidence_threshold': 0.7,
                    'wait_for_tts': False,
                    'max_wait_time': 0.5,
                    'recording_duration': 5.0,
                    'match_any_part': True,
                    'min_matches': 1
                }
                tts_parts = tts_configs[0].get('parts', []) if tts_configs else []
                print(f"      🎤 TTS ASR验证: 期望识别到 {tts_parts}")
        
        return validation
    
    def _parse_step_validation_pairs(self, steps_text: str, expected_text: str) -> List[StepValidationPair]:
        """解析步骤和预期结果"""
        steps = self._parse_steps_list(steps_text)
        expectations = self._parse_expected_list(expected_text)
        
        pairs = []
        
        if not steps:
            return pairs
        
        print(f"  步骤数: {len(steps)}, 预期结果数: {len(expectations)}")
        
        # 步骤数为1但预期结果数大于1时合并
        if len(steps) == 1 and len(expectations) > 1:
            merged_expectation = "；".join(expectations)
            expectations = [merged_expectation]
            print(f"    合并预期结果: {merged_expectation[:100]}...")
        
        for step_idx, step in enumerate(steps):
            exp = expectations[step_idx] if step_idx < len(expectations) else ""
            
            step_obj = StepWithValidation(step_idx, step, exp)
            validation = self._create_validation_for_step(step, exp)
            
            pairs.append(StepValidationPair(step_obj, validation))
            
            # 打印调试信息
            print(f"    步骤{step_idx+1}: [{step_obj.step_type}] {step[:40]}...")
            if validation:
                print(f"      验证类型: {validation.get('type')}")
                if validation.get('tts_callback_verify'):
                    print(f"        🔔 TTS回调: {validation['tts_callback_verify'].get('expected_texts')}")
                if validation.get('tts_asr_verify'):
                    tts_parts = validation['tts_asr_verify'].get('expected_tts', {}).get('parts', [])
                    print(f"        🎤 TTS ASR: {tts_parts}")
        
        return pairs
    
    def _safe_get(self, row, key: str, default: Any) -> Any:
        if key not in self.column_mapping:
            return default
        col = self.column_mapping[key]
        if col not in row:
            return default
        value = row[col]
        if pd.isna(value):
            return default
        return value
    
    def convert(self) -> List[Dict]:
        if self.df is None:
            raise ValueError("请先调用 load_excel()")
        
        test_cases = []
        skipped = 0
        
        for idx, row in self.df.iterrows():
            name_col = self.column_mapping.get('name')
            if name_col is None or name_col not in row or pd.isna(row[name_col]):
                skipped += 1
                continue
            
            case_id = self._safe_get(row, 'case_id', f'TC_{idx+1:04d}')
            name = self._safe_get(row, 'name', f'测试用例{idx+1}')
            category = self._safe_get(row, 'category', '未分类')
            priority = self._safe_get(row, 'priority', 'P2')
            preconditions_text = self._safe_get(row, 'preconditions', '')
            steps_text = self._safe_get(row, 'steps', '')
            expected_text = self._safe_get(row, 'expected_results', '')
            test_env = self._safe_get(row, 'test_env', '实车')
            
            if not steps_text or pd.isna(steps_text):
                print(f"⚠️ 跳过 {case_id}: 没有操作步骤")
                skipped += 1
                continue
            
            preconditions = self._parse_preconditions(preconditions_text)
            step_validation_pairs = self._parse_step_validation_pairs(steps_text, expected_text)
            
            if not step_validation_pairs:
                print(f"⚠️ 跳过 {case_id}: 解析步骤失败")
                skipped += 1
                continue
            
            test_case = OptimizedTestCase(
                case_id=case_id,
                name=name,
                category=category,
                priority=priority,
                step_validation_pairs=step_validation_pairs,
                preconditions=preconditions,
                test_env=test_env
            )
            
            test_cases.append(test_case.to_dict())
        
        print(f"✅ 转换完成: {len(test_cases)} 个测试用例 (跳过 {skipped} 行)")
        return test_cases
    
    def save_to_json(self, output_dir: str = None) -> str:
        test_cases = self.convert()
        
        if not test_cases:
            raise Exception("没有有效的测试用例")
        
        output_path = Path(output_dir) if output_dir else self.excel_path.parent
        output_path.mkdir(parents=True, exist_ok=True)
        
        json_file = output_path / f"{self.excel_path.stem}.json"
        
        with open(json_file, 'w', encoding='utf-8') as f:
            json.dump(test_cases, f, ensure_ascii=False, indent=2, default=str)
        
        print(f"💾 保存: {json_file}")
        print(f"📊 共 {len(test_cases)} 个测试用例")
        
        # 统计
        voice_cases = sum(1 for tc in test_cases if tc.get('voice_enabled'))
        total_steps = sum(len(tc.get('step_validation_pairs', [])) for tc in test_cases)
        
        step_types = {}
        tts_callback_count = 0
        tts_asr_count = 0
        
        for tc in test_cases:
            for pair in tc.get('step_validation_pairs', []):
                step_type = pair.get('step', {}).get('type', 'unknown')
                step_types[step_type] = step_types.get(step_type, 0) + 1
                
                validation = pair.get('validation', {})
                if validation.get('tts_callback_verify'):
                    tts_callback_count += 1
                if validation.get('tts_asr_verify'):
                    tts_asr_count += 1
        
        print(f"\n📊 统计:")
        print(f"  语音用例: {voice_cases}/{len(test_cases)}")
        print(f"  总步骤数: {total_steps}")
        print(f"  步骤类型分布: {step_types}")
        if tts_callback_count > 0:
            print(f"  TTS回调验证数: {tts_callback_count}")
        if tts_asr_count > 0:
            print(f"  TTS ASR验证数: {tts_asr_count}")
        
        return str(json_file)


def main():
    parser = argparse.ArgumentParser(description='Excel转JSON转换器')
    parser.add_argument('input', nargs='?', help='Excel文件路径')
    parser.add_argument('-d', '--directory', help='批量转换目录')
    parser.add_argument('-o', '--output', help='输出目录')
    parser.add_argument('-v', '--verbose', action='store_true', help='详细输出')
    
    args = parser.parse_args()
    
    if not args.input and not args.directory:
        parser.print_help()
        return
    
    if args.directory:
        input_dir = Path(args.directory)
        output_dir = args.output or args.directory
        
        excel_files = list(input_dir.glob("*.xlsx")) + list(input_dir.glob("*.xls"))
        if not excel_files:
            print(f"❌ 未找到Excel文件: {input_dir}")
            return
        
        for excel_file in excel_files:
            print(f"\n{'='*50}")
            print(f"处理: {excel_file.name}")
            try:
                converter = OptimizedExcelConverter(str(excel_file))
                if converter.load_excel():
                    converter.save_to_json(output_dir)
            except Exception as e:
                print(f"❌ 处理失败: {e}")
                if args.verbose:
                    import traceback
                    traceback.print_exc()
    else:
        try:
            converter = OptimizedExcelConverter(args.input)
            if converter.load_excel():
                converter.save_to_json(args.output)
        except Exception as e:
            print(f"❌ 转换失败: {e}")
            if args.verbose:
                import traceback
                traceback.print_exc()
            sys.exit(1)


if __name__ == "__main__":
    main()