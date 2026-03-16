# core/models.py
from dataclasses import dataclass, field
from typing import Dict, List, Any, Optional, Union
from enum import Enum
from datetime import datetime
import uuid

# 状态枚举
class ExecutionStatus(Enum):
    PENDING = "pending"
    INITIALIZING = "initializing"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    TIMEOUT = "timeout"
    SKIPPED = "skipped"

class StepType(Enum):
    VOICE_ACTION = "voice_action"
    ADB_COMMAND = "adb_command"
    CANOE_COMMAND = "canoe_command"
    CHECK = "check"
    WAIT = "wait"
    CONDITION = "condition"
    SCRIPT = "script"

class DecisionMode(Enum):
    RULE = "rule"
    LIGHT_AI = "light_ai"
    HEAVY_AI = "heavy_ai"
    HYBRID = "hybrid"

# 测试用例模型
@dataclass
class TestCase:
    case_id: str
    name: str
    priority: str
    preconditions: List[Dict[str, Any]]
    steps: List[Dict[str, Any]]
    expected_results: List[Dict[str, Any]]
    tags: List[str] = field(default_factory=list)
    timeout: int = 300
    retry_count: int = 0
    created_at: datetime = field(default_factory=datetime.now)

# 执行上下文
@dataclass
class ExecutionContext:
    case_id: str
    execution_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    status: ExecutionStatus = ExecutionStatus.PENDING
    current_step: int = 0
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    
    # 设备状态
    device_state: Dict[str, Any] = field(default_factory=dict)
    vehicle_data: Dict[str, Any] = field(default_factory=dict)
    
    # 执行历史
    step_results: List[Dict[str, Any]] = field(default_factory=list)
    errors: List[Dict[str, Any]] = field(default_factory=list)
    
    # 临时存储
    variables: Dict[str, Any] = field(default_factory=dict)
    environment: Dict[str, Any] = field(default_factory=dict)

# 执行结果
@dataclass
class StepResult:
    step_id: int
    step_type: str
    action: str
    status: ExecutionStatus
    start_time: datetime
    end_time: datetime
    duration: float
    input_data: Dict[str, Any]
    output_data: Optional[Dict[str, Any]] = None
    error_message: Optional[str] = None
    decision_mode: Optional[DecisionMode] = None
    ai_confidence: Optional[float] = None
    assertions: List[Dict[str, Any]] = field(default_factory=list)

# 决策结果
@dataclass
class Decision:
    mode: DecisionMode
    processor: Any
    confidence: float = 1.0
    reason: str = ""
    alternative_modes: List[DecisionMode] = field(default_factory=list)