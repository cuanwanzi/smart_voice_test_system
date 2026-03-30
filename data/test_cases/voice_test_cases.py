import pandas as pd
import json
import re
import os
from typing import List, Dict, Any, Optional


class TestCaseConverter:
    """测试用例转换器，将Excel测试用例转换为JSON格式"""
    
    def __init__(self, excel_path: str, sheet_name: str = None):
        """
        初始化转换器
        
        Args:
            excel_path: Excel文件路径
            sheet_name: 工作表名称，如果为None则读取第一个工作表
        """
        self.excel_path = excel_path
        self.sheet_name = sheet_name
        self.df = None
        self.test_cases = {}
        
        # 获取当前.py文件所在目录
        self.current_dir = os.path.dirname(os.path.abspath(__file__))
        
        # 中文标点符号到英文标点符号的映射
        self.punctuation_map = {
            '，': ',',
            '。': '.',
            '！': '!',
            '？': '?',
            '：': ':',
            '；': ';',
            '“': '"',
            '”': '"',
            '‘': "'",
            '’': "'",
            '《': '<',
            '》': '>',
            '【': '[',
            '】': ']',
            '（': '(',
            '）': ')',
            '、': ',',
            '～': '~',
            '…': '...',
            '—': '-',
            '·': '`',
        }
        
    def load_excel(self) -> None:
        """加载Excel文件"""
        try:
            # 构建完整的Excel文件路径
            if not os.path.isabs(self.excel_path):
                self.excel_path = os.path.join(self.current_dir, self.excel_path)
            
            if self.sheet_name:
                self.df = pd.read_excel(self.excel_path, sheet_name=self.sheet_name)
            else:
                self.df = pd.read_excel(self.excel_path)
        except Exception as e:
            raise e
    
    def clean_data(self) -> None:
        """清洗数据，去除空行和无效数据"""
        # 去除全为NaN的行
        self.df = self.df.dropna(how='all')
        
        # 填充NaN为空字符串
        self.df = self.df.fillna('')
        
        # 重置索引
        self.df = self.df.reset_index(drop=True)
    
    def convert_punctuation(self, text: str) -> str:
        """
        将中文标点符号转换为英文标点符号
        
        Args:
            text: 输入文本
            
        Returns:
            转换后的文本
        """
        if not text or text == '':
            return ''
        
        text = str(text)
        
        # 应用标点符号映射
        for chinese, english in self.punctuation_map.items():
            text = text.replace(chinese, english)
        
        return text
    
    def extract_quoted_content(self, text: str) -> str:
        """
        提取文本中双引号或单引号内的内容，但保持原始格式
        
        Args:
            text: 输入文本
            
        Returns:
            提取的内容，如果没有引号则返回原文本
        """
        if not text or text == '':
            return ''
        
        text = str(text)
        
        # 匹配双引号内的内容
        double_quoted = re.search(r'[“"]([^”"]*)[”"]', text)
        if double_quoted:
            content = double_quoted.group(1).strip()
            # 转换内容中的标点符号
            return self.convert_punctuation(content)
        
        # 匹配单引号内的内容
        single_quoted = re.search(r"'([^']*)'", text)
        if single_quoted:
            content = single_quoted.group(1).strip()
            # 转换内容中的标点符号
            return self.convert_punctuation(content)
        
        return self.convert_punctuation(text)
    
    def split_preconditions(self, text: str) -> List[str]:
        """
        分割前置条件，按数字序号分割
        
        Args:
            text: 前置条件文本
            
        Returns:
            分割后的前置条件列表
        """
        if not text or text == '':
            return []
        
        text = str(text)
        
        # 先转换标点符号
        text = self.convert_punctuation(text)
        
        # 按数字序号分割（1. xxx 2. xxx）
        pattern = r'(\d+\..*?)(?=\d+\.|$)'
        matches = re.findall(pattern, text, re.DOTALL)
        
        if matches:
            return [match.strip() for match in matches if match.strip()]
        
        # 如果没有数字序号，按换行分割
        lines = text.split('\n')
        return [line.strip() for line in lines if line.strip()]
    
    def split_test_steps(self, text: str) -> List[str]:
        """
        分割测试步骤，提取引号内容并保持顺序
        
        Args:
            text: 测试步骤文本
            
        Returns:
            分割后的测试步骤列表
        """
        if not text or text == '':
            return []
        
        text = str(text)
        
        # 提取所有引号内的内容，保持顺序
        quoted_contents = re.findall(r'[“"]([^”"]*)[”"]', text)
        
        if quoted_contents:
            # 转换每个提取内容中的标点符号
            return [self.convert_punctuation(content.strip()) for content in quoted_contents if content.strip()]
        
        # 如果没有引号内容，按数字序号分割
        steps = []
        # 匹配 1.xxx 2.xxx 格式
        pattern = r'\d+[\.、]\s*([^。\n]+)'
        matches = re.findall(pattern, text)
        
        if matches:
            # 转换每个步骤中的标点符号
            return [self.convert_punctuation(match.strip()) for match in matches if match.strip()]
        
        # 如果都没有，返回原文本作为单个步骤（并转换标点符号）
        return [self.convert_punctuation(text.strip())] if text.strip() else []
    
    def split_expected_results(self, text: str) -> List[str]:
        """
        分割预期结果，保持|分隔符不变，按数字序号分割
        
        Args:
            text: 预期结果文本
            
        Returns:
            分割后的预期结果列表
        """
        if not text or text == '':
            return []
        
        text = str(text)
        
        # 先转换标点符号，但保留|分隔符
        # 注意：不转换|符号
        temp_map = self.punctuation_map.copy()
        if '|' in temp_map:
            del temp_map['|']
        
        for chinese, english in temp_map.items():
            text = text.replace(chinese, english)
        
        # 按数字序号分割（1. xxx 2. xxx）
        results = []
        
        # 匹配 1.xxx 2.xxx 格式，保留原始文本
        pattern = r'(\d+\..*?)(?=\d+\.|$)'
        matches = re.findall(pattern, text, re.DOTALL)
        
        if matches:
            results = [match.strip() for match in matches if match.strip()]
        else:
            # 如果没有数字序号，按换行分割
            results = [line.strip() for line in text.split('\n') if line.strip()]
        
        # 处理每个结果，确保|分隔符保持不变
        processed_results = []
        for result in results:
            # 移除多余的空格，但保留|分隔符
            result = re.sub(r'\s+', ' ', result)
            processed_results.append(result)
        
        return processed_results
    
    def parse_test_case(self, row: pd.Series) -> Optional[Dict[str, Any]]:
        """
        解析单行测试用例
        
        Args:
            row: 一行数据
            
        Returns:
            测试用例字典，如果无效则返回None
        """
        # 如果用例名称为空，跳过
        case_name = row.get('用例名称', '')
        if not case_name or pd.isna(case_name):
            return None
        
        # 处理用例名称（转换标点符号）
        case_name = self.convert_punctuation(str(case_name).strip())
        
        # 处理前置条件
        preconditions_text = str(row.get('前置条件', ''))
        preconditions = self.split_preconditions(preconditions_text)
        
        # 处理测试步骤
        steps_text = str(row.get('操作步骤', ''))
        test_steps = self.split_test_steps(steps_text)
        
        # 处理预期结果
        results_text = str(row.get('预期结果', ''))
        expected_results = self.split_expected_results(results_text)
        
        # 清理每个字段
        test_case = {
            "用例名称": case_name,
            "前置条件": [p for p in preconditions if p],
            "测试步骤": [s for s in test_steps if s],
            "预期结果": [r for r in expected_results if r]
        }
        
        return test_case
    
    def convert(self) -> Dict[str, Any]:
        """
        执行转换
        
        Returns:
            转换后的测试用例字典
        """
        self.load_excel()
        self.clean_data()
        
        case_counter = 1
        
        for index, row in self.df.iterrows():
            # 跳过分类标题行（如"电台"、"车辆控制"等）
            if pd.isna(row.get('用例编号', '')) and not pd.isna(row.get('用例名称', '')):
                continue
            
            test_case = self.parse_test_case(row)
            
            if test_case and test_case['用例名称']:  # 确保用例名称不为空
                # 生成用例编号
                case_key = f"testcase_{case_counter:02d}"
                self.test_cases[case_key] = test_case
                case_counter += 1
        
        return self.test_cases
    
    def save_to_json(self, output_path: str, indent: int = 4, ensure_ascii: bool = False) -> None:
        """
        保存为JSON文件
        
        Args:
            output_path: 输出文件路径
            indent: 缩进空格数
            ensure_ascii: 是否确保ASCII编码
        """
        if not self.test_cases:
            return
        
        try:
            # 如果输出路径是相对路径，则拼接当前目录
            if not os.path.isabs(output_path):
                output_path = os.path.join(self.current_dir, output_path)
            
            # 确保输出目录存在
            output_dir = os.path.dirname(output_path)
            if output_dir and not os.path.exists(output_dir):
                os.makedirs(output_dir)
            
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(self.test_cases, f, indent=indent, ensure_ascii=ensure_ascii)
        except Exception as e:
            raise e


class TestCaseProcessor:
    """测试用例处理主类，协调整个转换流程"""
    
    def __init__(self):
        self.converter = None
    
    def process(self, excel_path: str, output_path: str, sheet_name: str = None) -> None:
        """
        处理测试用例转换
        
        Args:
            excel_path: Excel文件路径
            output_path: 输出JSON文件路径
            sheet_name: 工作表名称
        """
        try:
            # 创建转换器
            self.converter = TestCaseConverter(excel_path, sheet_name)
            
            # 执行转换
            self.converter.convert()
            
            # 保存JSON
            self.converter.save_to_json(output_path)
            
        except Exception as e:
            raise e


# def main():
#     """主函数"""
#     # 配置参数 - 使用相对路径
#     excel_file = "M4PHEV语音测试.xlsx"  # Excel文件路径
#     output_file = "test_cases.json"      # 输出JSON文件路径
#     sheet_name = "Sheet2"                 # 工作表名称
    
#     # 创建处理器并执行
#     processor = TestCaseProcessor()
#     processor.process(excel_file, output_file, sheet_name)


# if __name__ == "__main__":
#     main()