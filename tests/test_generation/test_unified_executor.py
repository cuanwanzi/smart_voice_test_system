"""
tests/test_generation/test_unified_executor.py
测试统一执行器 - 放在 test_generation 目录下
"""

import sys
import os
from pathlib import Path

# 获取项目根目录（smart_voice_test_system）
# 当前文件: smart_voice_test_system/tests/test_generation/test_unified_executor.py
# 项目根目录: smart_voice_test_system/
current_file = Path(__file__).resolve()
project_root = current_file.parent.parent.parent  # 向上3级到项目根目录

# 添加项目根目录到 Python 路径
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))
    print(f"✓ 添加项目路径: {project_root}")

import pytest
import asyncio
from datetime import datetime
from typing import Dict, Any

# 导入被测试的模块
try:
    from core.unified_test_executor import (
        UnifiedTestExecutor,
        TestCaseResult,
        StepResult,
        ExecutionStatus,
        StepStatus
    )
    print("✓ 成功导入 UnifiedTestExecutor")
except ImportError as e:
    print(f"✗ 导入失败: {e}")
    print(f"\n请检查:")
    print(f"  1. core/unified_test_executor.py 文件是否存在")
    print(f"  2. 文件路径: {project_root / 'core' / 'unified_test_executor.py'}")
    raise


# ============== 测试夹具 ==============
@pytest.fixture
def executor():
    """创建执行器实例"""
    return UnifiedTestExecutor()


@pytest.fixture
def sample_voice_case():
    """示例语音测试用例"""
    return {
        "case_id": "VOICE_TEST_001",
        "name": "语音控制空调测试",
        "description": "测试语音控制空调开关功能",
        "priority": "high",
        "tags": ["voice", "ac", "smoke"],
        "timeout": 60,
        "preconditions": [
            {
                "type": "check",
                "name": "检查语音服务",
                "action": "check_voice_service",
                "params": {"timeout": 5},
                "description": "确保语音服务可用"
            },
            {
                "type": "check",
                "name": "检查车辆状态",
                "action": "check_vehicle_state",
                "params": {"state": "ready"},
                "description": "确保车辆状态正常"
            }
        ],
        "steps": [
            {
                "type": "voice_action",
                "name": "唤醒语音助手",
                "action": "wakeup",
                "description": "你好小深",
                "params": {"timeout": 3}
            },
            {
                "type": "voice_action",
                "name": "打开空调",
                "action": "voice_command",
                "description": "打开空调",
                "params": {"temperature": 24},
                "assertions": [
                    {"type": "is_true", "actual": "success", "message": "语音命令执行成功"}
                ]
            },
            {
                "type": "wait",
                "name": "等待空调响应",
                "action": "wait",
                "params": {"time": 2},
                "description": "等待空调状态变化"
            },
            {
                "type": "check",
                "name": "验证空调状态",
                "action": "check",
                "condition": "ac_status == on",
                "assertions": [
                    {"type": "equals", "actual": "ac_status", "expected": "on", "message": "空调应该处于打开状态"}
                ]
            }
        ],
        "expected_results": [
            {
                "type": "state",
                "description": "空调应该打开",
                "state": "ac_status",
                "expect": "on"
            },
            {
                "type": "state",
                "description": "温度应该设置为24度",
                "state": "ac_temperature",
                "expect": 24
            }
        ]
    }


@pytest.fixture
def sample_batch_cases():
    """示例批量测试用例"""
    cases = []
    for i in range(5):
        cases.append({
            "case_id": f"BATCH_{i+1:03d}",
            "name": f"批量测试用例{i+1}",
            "steps": [
                {
                    "type": "wait",
                    "name": f"等待{i+1}秒",
                    "action": "wait",
                    "params": {"time": 0.2}
                }
            ]
        })
    return cases


# ============== 单元测试 ==============
class TestDataModels:
    """测试数据模型"""
    
    def test_step_result_creation(self):
        """测试步骤结果创建"""
        step = StepResult(
            step_id=1,
            step_name="测试步骤",
            step_type="action",
            action="click",
            status=StepStatus.SUCCESS,
            start_time=datetime.now(),
            end_time=datetime.now(),
            duration=1.5,
            input_data={"key": "value"},
            output_data={"success": True}
        )
        
        assert step.step_id == 1
        assert step.step_name == "测试步骤"
        assert step.status == StepStatus.SUCCESS
        assert step.duration == 1.5
        
        # 测试转换为字典
        step_dict = step.to_dict()
        assert step_dict['step_id'] == 1
        assert step_dict['status'] == 'success'
    
    def test_test_case_result_creation(self):
        """测试用例结果创建"""
        result = TestCaseResult(
            case_id="TC_001",
            case_name="测试用例",
            status=ExecutionStatus.RUNNING,
            start_time=datetime.now(),
            end_time=datetime.now(),
            duration=0
        )
        
        result.total_steps = 5
        result.success_steps = 3
        result.failed_steps = 2
        
        assert result.case_id == "TC_001"
        assert result.total_steps == 5
        assert not result.is_success()
        
        # 测试摘要
        summary = result.get_summary()
        assert "TC_001" in summary
        assert "3/5" in summary
        
        # 测试转换为JSON
        result.status = ExecutionStatus.SUCCESS
        json_str = result.to_json()
        assert isinstance(json_str, str)
        assert "TC_001" in json_str


class TestUnifiedTestExecutor:
    """测试统一执行器"""
    
    def test_executor_creation(self, executor):
        """测试执行器创建"""
        assert executor is not None
        assert isinstance(executor, UnifiedTestExecutor)
        assert executor.config['timeout'] == 300
        assert executor.config['stop_on_failure'] is True
        assert executor.config['enable_learning'] is True
    
    def test_configure(self, executor):
        """测试配置更新"""
        executor.configure(
            timeout=100,
            stop_on_failure=False,
            enable_learning=False,
            max_concurrent=10,
            save_results=False
        )
        
        assert executor.config['timeout'] == 100
        assert executor.config['stop_on_failure'] is False
        assert executor.config['enable_learning'] is False
        assert executor.config['max_concurrent'] == 10
    
    def test_parse_test_case_from_string(self, executor):
        """测试从字符串解析测试用例"""
        import json
        case_json = json.dumps({
            "case_id": "TC_001",
            "name": "测试用例",
            "steps": [{"type": "wait", "action": "wait"}]
        })
        
        result = executor._parse_test_case(case_json)
        assert result['case_id'] == "TC_001"
        assert result['name'] == "测试用例"
        assert len(result['steps']) == 1
    
    def test_parse_test_case_from_dict(self, executor):
        """测试从字典解析测试用例"""
        case_dict = {
            "case_id": "TC_002",
            "name": "测试用例2",
            "steps": []
        }
        
        result = executor._parse_test_case(case_dict)
        assert result['case_id'] == "TC_002"
    
    def test_parse_test_case_missing_fields(self, executor):
        """测试缺少字段时自动补全"""
        case_dict = {"steps": []}
        
        result = executor._parse_test_case(case_dict)
        assert result['case_id'] is not None
        assert result['name'] == "未命名用例"
    
    def test_assert_methods(self, executor):
        """测试断言方法"""
        # 相等断言
        assert executor._assert('equals', 1, 1) is True
        assert executor._assert('equals', 1, 2) is False
        
        # 不等断言
        assert executor._assert('not_equals', 1, 2) is True
        assert executor._assert('not_equals', 1, 1) is False
        
        # 大于断言
        assert executor._assert('greater_than', 5, 3) is True
        assert executor._assert('greater_than', 3, 5) is False
        
        # 包含断言
        assert executor._assert('contains', "hello world", "world") is True
        assert executor._assert('contains', "hello", "world") is False
        
        # 正则断言
        assert executor._assert('regex', "abc123", r"\d+") is True
        assert executor._assert('regex', "abc", r"\d+") is False

    def test_flexible_text_match_short_variation(self, executor):
        """测试短文本相似度匹配"""
        matched, info = executor._flexible_text_match("来了", "来啦", fuzzy=True, threshold=0.7)
        assert matched is True
        assert info['match_type'] == 'short_edit_distance'

        matched, info = executor._flexible_text_match("你好，风行", "你好风行", fuzzy=True, threshold=0.7)
        assert matched is True
        assert info['match_type'] in {'cleaned', 'exact', 'similarity'}

        matched, info = executor._flexible_text_match("在那", "来啦", fuzzy=True, threshold=0.7)
        assert matched is False
    
    def test_hook_registration(self, executor):
        """测试钩子注册"""
        def test_hook(data):
            pass
        
        executor.register_hook('after_case', test_hook)
        assert test_hook in executor.hooks['after_case']
    
    def test_statistics_update(self, executor):
        """测试统计更新"""
        result = TestCaseResult(
            case_id="TC_001",
            case_name="测试",
            status=ExecutionStatus.SUCCESS,
            start_time=datetime.now(),
            end_time=datetime.now(),
            duration=5.0
        )
        
        executor._update_stats(result)
        
        assert executor.stats['total_cases'] == 1
        assert executor.stats['success_cases'] == 1
        assert executor.stats['total_duration'] == 5.0
    
    def test_clear_history(self, executor):
        """测试清除历史"""
        result = TestCaseResult(
            case_id="HISTORY",
            case_name="历史",
            status=ExecutionStatus.SUCCESS,
            start_time=datetime.now(),
            end_time=datetime.now(),
            duration=1.0
        )
        executor.execution_history.append(result)
        
        assert len(executor.execution_history) == 1
        
        executor.clear_history()
        
        assert len(executor.execution_history) == 0
    
    def test_get_execution_history(self, executor):
        """测试获取执行历史"""
        # 添加测试数据
        for i in range(3):
            result = TestCaseResult(
                case_id=f"TC_{i}",
                case_name=f"测试{i}",
                status=ExecutionStatus.SUCCESS,
                start_time=datetime.now(),
                end_time=datetime.now(),
                duration=1.0
            )
            executor.execution_history.append(result)
        
        history = executor.get_execution_history(limit=2)
        assert len(history) == 2
    
    def test_generate_report_json(self, executor):
        """测试生成JSON报告"""
        result = TestCaseResult(
            case_id="TC_001",
            case_name="测试",
            status=ExecutionStatus.SUCCESS,
            start_time=datetime.now(),
            end_time=datetime.now(),
            duration=1.0
        )
        executor.execution_history.append(result)
        executor.stats['total_cases'] = 1
        executor.stats['success_cases'] = 1
        
        report = executor.generate_report('json')
        
        assert isinstance(report, dict)
        assert 'summary' in report
        assert 'history' in report
        assert report['summary']['total_cases'] == 1
    
    def test_generate_report_text(self, executor):
        """测试生成文本报告"""
        executor.stats['total_cases'] = 10
        executor.stats['success_cases'] = 8
        executor.stats['failed_cases'] = 2
        
        report = executor.generate_report('text')
        
        assert isinstance(report, str)
        assert "总用例数: 10" in report
        assert "成功: 8" in report
        assert "80.00%" in report


# ============== 异步测试 ==============
@pytest.mark.asyncio
class TestAsyncExecutor:
    """异步测试执行器功能"""
    
    async def test_simple_case_execution(self, executor):
        """测试简单用例执行"""
        test_case = {
            "case_id": "ASYNC_001",
            "name": "异步测试",
            "steps": [
                {"type": "wait", "action": "wait", "params": {"time": 0.1}}
            ]
        }
        
        result = await executor.execute(test_case)
        
        assert result.case_id == "ASYNC_001"
        assert result.status == ExecutionStatus.SUCCESS
        assert result.total_steps == 1
        assert result.success_steps == 1
    
    async def test_case_with_preconditions(self, executor):
        """测试带前提条件的用例"""
        test_case = {
            "case_id": "ASYNC_002",
            "name": "前提条件测试",
            "preconditions": [
                {
                    "type": "check",
                    "name": "环境检查",
                    "action": "check",
                    "params": {"condition": "ready"}
                }
            ],
            "steps": [
                {"type": "wait", "action": "wait", "params": {"time": 0.1}}
            ]
        }
        
        result = await executor.execute(test_case)
        
        assert result.status == ExecutionStatus.SUCCESS
        assert len(result.precondition_results) == 1
        assert result.precondition_results[0].status == StepStatus.SUCCESS
    
    async def test_case_with_assertions(self, executor):
        """测试带断言的用例"""
        test_case = {
            "case_id": "ASYNC_003",
            "name": "断言测试",
            "steps": [
                {
                    "type": "action",
                    "name": "验证步骤",
                    "action": "verify",
                    "assertions": [
                        {"type": "is_true", "actual": "success", "message": "验证通过"}
                    ]
                }
            ]
        }
        
        result = await executor.execute(test_case)
        
        assert result.status == ExecutionStatus.SUCCESS
        assert len(result.step_results[0].assertion_results) == 1
        assert result.step_results[0].assertion_results[0]['passed'] is True
    
    async def test_failed_case(self, executor):
        """测试失败用例"""
        test_case = {
            "case_id": "ASYNC_004",
            "name": "失败测试",
            "steps": [
                {
                    "type": "action",
                    "name": "失败步骤",
                    "action": "fail",
                    "assertions": [
                        {"type": "equals", "actual": "fail", "expected": "success"}
                    ]
                }
            ]
        }
        
        result = await executor.execute(test_case)
        
        assert result.status == ExecutionStatus.FAILED
        assert result.failed_steps == 1
    
    async def test_skip_step(self, executor):
        """测试跳过步骤"""
        test_case = {
            "case_id": "ASYNC_005",
            "name": "跳过测试",
            "steps": [
                {"type": "action", "name": "跳过步骤", "action": "skip", "skip": True},
                {"type": "wait", "action": "wait", "params": {"time": 0.1}}
            ]
        }
        
        result = await executor.execute(test_case)
        
        assert result.skipped_steps == 1
        assert result.success_steps == 1
    
    async def test_voice_case_execution(self, executor, sample_voice_case):
        """测试语音用例执行"""
        # 注意：这里需要模拟语音服务
        # 如果语音服务不可用，这个测试可能会失败
        executor.configure(enable_learning=False)
        
        result = await executor.execute(sample_voice_case)
        
        # 验证结果结构
        assert result.case_id == "VOICE_TEST_001"
        assert result.total_steps == 4
        assert len(result.step_results) == 4
    
    async def test_batch_execution(self, executor, sample_batch_cases):
        """测试批量执行"""
        results = await executor.execute_batch(sample_batch_cases, max_concurrent=3)
        
        assert len(results) == 5
        for result in results:
            assert result.status == ExecutionStatus.SUCCESS
    
    async def test_hook_execution(self, executor):
        """测试钩子执行"""
        hook_called = []
        
        def test_hook(result):
            hook_called.append(result.case_id)
        
        executor.register_hook('after_case', test_hook)
        
        test_case = {"case_id": "HOOK_TEST", "name": "钩子测试", "steps": []}
        result = await executor.execute(test_case)
        
        assert len(hook_called) == 1
        assert hook_called[0] == "HOOK_TEST"
    
    async def test_decision_making(self, executor):
        """测试决策逻辑"""
        # 测试确定性操作
        step = {"type": "adb_command", "action": "adb shell"}
        decision = await executor._make_decision(step, {}, {})
        assert decision['mode'] == 'rule'
        
        # 测试AI操作
        step = {"type": "voice_action", "action": "voice"}
        decision = await executor._make_decision(step, {}, {})
        assert decision['mode'] == 'light_ai'
        
        # 测试默认模式
        step = {"type": "unknown", "action": "unknown"}
        decision = await executor._make_decision(step, {}, {})
        assert decision['mode'] == executor.config['default_decision_mode']
    
    async def test_timeout_handling(self, executor):
        """测试超时处理"""
        executor.configure(timeout=1)
        
        test_case = {
            "case_id": "TIMEOUT_TEST",
            "name": "超时测试",
            "steps": [
                {"type": "wait", "action": "wait", "params": {"time": 5}}
            ]
        }
        
        result = await executor.execute(test_case)
        
        assert result.status == ExecutionStatus.TIMEOUT
        assert len(result.errors) > 0
        assert 'timeout' in str(result.errors[0]['type']).lower()


# ============== 集成测试 ==============
@pytest.mark.asyncio
class TestIntegration:
    """集成测试"""
    
    async def test_complete_workflow(self, executor, sample_voice_case):
        """测试完整工作流"""
        # 1. 执行测试
        result = await executor.execute(sample_voice_case)
        
        # 2. 验证结果
        assert isinstance(result, TestCaseResult)
        
        # 3. 获取统计
        stats = executor.get_statistics()
        assert stats['total_cases'] >= 1
        
        # 4. 生成报告
        report = executor.generate_report('json')
        assert 'summary' in report
        assert 'history' in report
        
        # 5. 获取历史
        history = executor.get_execution_history()
        assert len(history) >= 1
    
    async def test_batch_workflow(self, executor, sample_batch_cases):
        """测试批量工作流"""
        # 1. 批量执行
        results = await executor.execute_batch(sample_batch_cases, max_concurrent=2)
        
        # 2. 验证结果
        assert len(results) == 5
        success_count = sum(1 for r in results if r.is_success())
        assert success_count == 5
        
        # 3. 验证统计
        stats = executor.get_statistics()
        assert stats['total_cases'] == 5
        assert stats['success_cases'] == 5
        
        # 4. 检查每个结果
        for result in results:
            assert result.execution_id is not None
            assert result.duration >= 0
            assert result.total_steps == 1


# ============== 性能测试 ==============
@pytest.mark.asyncio
class TestPerformance:
    """性能测试"""
    
    async def test_concurrent_execution(self, executor):
        """测试并发执行性能"""
        import time
        
        # 创建测试用例
        cases = []
        for i in range(10):
            cases.append({
                "case_id": f"PERF_{i}",
                "name": f"性能测试{i}",
                "steps": [
                    {"type": "wait", "action": "wait", "params": {"time": 0.1}}
                ]
            })
        
        start_time = time.time()
        results = await executor.execute_batch(cases, max_concurrent=5)
        end_time = time.time()
        
        duration = end_time - start_time
        
        assert len(results) == 10
        assert all(r.is_success() for r in results)
        
        # 打印性能信息（仅在需要时）
        print(f"\n性能测试结果: {duration:.2f}秒 for 10个用例")
        print(f"平均每个用例: {duration/10:.2f}秒")


# ============== 规则学习测试 ==============
@pytest.mark.asyncio
class TestRuleLearning:
    """规则学习功能测试"""
    
    async def test_learning_configuration(self, executor):
        """测试学习配置"""
        executor.configure(enable_learning=True)
        assert executor.config['enable_learning'] is True
        
        executor.configure(enable_learning=False)
        assert executor.config['enable_learning'] is False
    
    async def test_learning_stats(self, executor):
        """测试学习统计"""
        executor.configure(enable_learning=True)
        
        # 执行一个成功的用例
        test_case = {
            "case_id": "LEARN_TEST",
            "name": "学习测试",
            "steps": [
                {
                    "type": "voice_action",
                    "name": "语音命令",
                    "action": "voice",
                    "description": "打开空调"
                }
            ]
        }
        
        result = await executor.execute(test_case)
        
        # 验证学习统计存在
        result_dict = result.to_dict()
        assert 'learning_stats' in result_dict


# ============== 错误处理测试 ==============
@pytest.mark.asyncio
class TestErrorHandling:
    """错误处理测试"""
    
    async def test_invalid_json_input(self, executor):
        """测试无效JSON输入"""
        with pytest.raises(ValueError):
            await executor.execute("invalid json")
    
    async def test_missing_steps(self, executor):
        """测试缺少步骤"""
        test_case = {
            "case_id": "NO_STEPS",
            "name": "无步骤用例"
        }
        
        result = await executor.execute(test_case)
        
        assert result.status == ExecutionStatus.SUCCESS
        assert result.total_steps == 0
    
    async def test_execution_with_error(self, executor):
        """测试执行错误"""
        test_case = {
            "case_id": "ERROR_TEST",
            "name": "错误测试",
            "steps": [
                {
                    "type": "action",
                    "name": "错误步骤",
                    "action": "error",
                    "assertions": [
                        {"type": "is_true", "actual": "error"}
                    ]
                }
            ]
        }
        
        result = await executor.execute(test_case)
        
        assert result.status == ExecutionStatus.FAILED
        assert result.failed_steps == 1


# ============== 运行测试 ==============
if __name__ == "__main__":
    # 运行测试
    pytest.main([__file__, "-v", "--asyncio-mode=auto", "--tb=short"])